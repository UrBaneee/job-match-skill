#!/usr/bin/env python3
"""jobmatch harvest: scan every board in tools/roster.json plus tools/roster_extended.json, keep postings whose title matches your role families (profile.json),
are in the US, were first published on/after --since, and are not already in seen.tsv.

Usage:  python3 tools/harvest.py --since 2026-11-18 --out /path/to/outdir
Your situation lives in tools/profile.json (copy tools/profile.template.json, or tools/profile.example-ai.json for the AI/data setup):
title words to keep and drop, whether to exclude citizenship/clearance and required-PhD postings, US-only or not, optional AI-forward Data Analyst family.
Output: <out>/candidates.json  (full JD text under "jd"; Greenhouse reqs confirmed via first_published)
        <out>/candidates.tsv   (index, date, company, title, location; freshest first)
        <out>/auto_rejected.tsv (hard-exclusion rejects; append these rows to seen.tsv as they are, no need to read them)
Date rules: Ashby publishedAt, Lever createdAt, Greenhouse first_published (single-job endpoint).
Greenhouse reqs whose updated_at is in the window but first_published is older go to 'refreshed' (not new).
"""
import json, re, time, urllib.request, urllib.error, urllib.parse, html, argparse, os, concurrent.futures as cf
from datetime import datetime, timezone

ap = argparse.ArgumentParser()
ap.add_argument("--since", required=True, help="window start date YYYY-MM-DD (UTC)")
ap.add_argument("--out", required=True)
ap.add_argument("--roster", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "roster.json"))
ap.add_argument("--profile", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "profile.json"), help="your situation: title words, exclusions, status (see profile.template.json)")
ap.add_argument("--no-extended", action="store_true", help="skip tools/roster_extended.json")
ap.add_argument("--seen", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "seen.tsv"))
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)
WS = datetime.strptime(args.since, "%Y-%m-%d").replace(tzinfo=timezone.utc)
_R = json.load(open(args.roster))
if not args.no_extended:
    _E = json.load(open(os.path.join(os.path.dirname(os.path.abspath(args.roster)), "roster_extended.json")))
    for _k in ("greenhouse", "ashby", "lever", "workable"): _R[_k] = sorted(set(_R[_k]) | set(_E.get(_k, [])))
GH, ASHBY, LEVER, WORKABLE = _R["greenhouse"], _R["ashby"], _R["lever"], _R["workable"]
WORKDAY, ORACLE = _R.get("workday", []), _R.get("oracle", [])   # lists of dicts, see tools/roster.json
UA = {"User-Agent": "Mozilla/5.0 jobmatch"}

# ---------------- profile: everything about YOUR situation (see tools/profile.template.json) ----------------
if not os.path.exists(args.profile):
    raise SystemExit(f"profile not found: {args.profile}\nCopy tools/profile.template.json (blank) or tools/profile.example-ai.json to tools/profile.json and edit it, or pass --profile.")
PROF = json.load(open(args.profile))
def _rx(k, default=""):
    v = PROF.get(k) or default
    return re.compile(v, re.I) if v else None
TITLE_CORE = _rx("title_include")
if TITLE_CORE is None: raise SystemExit("profile: title_include is empty; fill in the job-title words for the roles you want.")
NOT = _rx("title_exclude") or re.compile(r"(?!x)x")        # matches nothing
BADT = _rx("auto_reject_title") or re.compile(r"(?!x)x")
LOOSE = _rx("title_include_loose")                           # optional extra title pattern for Workday boards (their titles are less standard)
_da = PROF.get("da_family") or {}
DA_ON = bool(_da.get("enabled") and _da.get("title"))
DA_TITLE = re.compile(_da["title"], re.I) if DA_ON else re.compile(r"(?!x)x")
AI_JD = re.compile(_da.get("jd_terms") or r".", re.I)       # DA family: JD must match these terms or the role is auto-rejected
TITLE = re.compile(TITLE_CORE.pattern + ("|" + DA_TITLE.pattern if DA_ON else ""), re.I)
US_ONLY = PROF.get("us_only", True)
X_CLR, X_PHD, X_STAFF = (PROF.get("exclude_citizenship_or_clearance", False), PROF.get("exclude_phd_required", False), PROF.get("exclude_staffing_reposts", True))

def get(url):
    for _ in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            time.sleep(1)
    return None

def pdt(s):
    try:
        s = str(s).replace("Z", "+00:00"); d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None

def gh(co):
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{co}/jobs")
    if not d: return None
    return [dict(co=co, ats="gh", id=str(j["id"]), title=j["title"], loc=(j.get("location") or {}).get("name", ""),
                 updated=j.get("updated_at"), published=None, url=j.get("absolute_url")) for j in d.get("jobs", [])]

def ashby(co):
    d = get(f"https://api.ashbyhq.com/posting-api/job-board/{co}?includeCompensation=false")
    if not d: return None
    rows = []
    for j in d.get("jobs", []):
        sec = " | ".join(s.get("location", "") if isinstance(s, dict) else str(s) for s in (j.get("secondaryLocations") or []))
        loc = (j.get("location") or "") + (" | " + sec if sec else "") + (" | REMOTE" if j.get("isRemote") else "")
        country = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry", "")
        rows.append(dict(co=co, ats="ashby", id=j.get("id"), title=j.get("title"), loc=loc + (" | " + country if country else ""),
                         published=j.get("publishedAt"), updated=None, url=j.get("jobUrl") or j.get("applyUrl"), desc=j.get("descriptionPlain")))
    return rows

def lever(co):
    d = get(f"https://api.lever.co/v0/postings/{co}?mode=json")
    if not isinstance(d, list): return None
    rows = []
    for j in d:
        c = j.get("categories") or {}
        ts = j.get("createdAt")
        pub = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat() if ts else None
        loc = (c.get("location") or "") + " | " + " ; ".join(c.get("allLocations") or []) + " | " + (j.get("workplaceType") or "") + " | " + (j.get("country") or "")
        lists = " ".join(re.sub(r"<[^>]+>", " ", l.get("content", "")) for l in j.get("lists", []))
        rows.append(dict(co=co, ats="lever", id=j.get("id"), title=j.get("text"), loc=loc, published=pub, updated=None,
                         url=j.get("hostedUrl"), desc=(j.get("descriptionPlain") or "") + "\n" + lists))
    return rows

def workable(co):
    d = get(f"https://apply.workable.com/api/v1/widget/accounts/{co}")
    if not d: return None
    return [dict(co=co, ats="workable", id=j.get("shortcode"), title=j.get("title"),
                 loc=", ".join(x for x in [j.get("city"), j.get("state"), j.get("country")] if x),
                 published=j.get("published_on") or j.get("created_at"), updated=None, url=j.get("url")) for j in d.get("jobs", [])]

tasks = [(gh, c) for c in GH] + [(ashby, c) for c in ASHBY] + [(lever, c) for c in LEVER] + [(workable, c) for c in WORKABLE]
allrows, ok = [], 0
with cf.ThreadPoolExecutor(20) as ex:
    for r in ex.map(lambda t: t[0](t[1]), tasks):
        if r: ok += 1; allrows.extend(r)
print("boards ok", ok, "rows", len(allrows))


FOREIGN = re.compile(r"(london|\buk\b|united kingdom|dublin|ireland|berlin|munich|germany|paris|france|amsterdam|netherlands|zurich|switzerland|toronto|canada|vancouver|montreal|india|bangalore|bengaluru|hyderabad|mumbai|pune|singapore|tokyo|japan|seoul|korea|sydney|australia|melbourne|israel|tel aviv|warsaw|poland|spain|madrid|barcelona|lisbon|portugal|stockholm|sweden|copenhagen|denmark|oslo|norway|helsinki|finland|brazil|sao paulo|mexico|colombia|argentina|china|beijing|shanghai|hong kong|taiwan|dubai|uae|latam|europe|czech|prague|romania|manila|philippines|nigeria|kenya|south africa|new zealand|peru|chile|m[áa]laga|bolivia|ecuador|uruguay|costa rica|venezuela)", re.I)
def is_us(l):
    if not US_ONLY or not l: return True
    if re.search(r"united states|\busa\b|\bu\.s\.", l, re.I): return True
    if FOREIGN.search(l) and not re.search(r"remote.*\bus\b|\bus\b", l, re.I): return False
    return True


# ---------------- Workday and Oracle HCM boards  ----------------
import threading
_rl = threading.Lock(); _last = {}; _hl = {}
def polite(gap=0.35, url=""):
    # rate-limit per host: different tenants can be scanned in parallel, each host still gets one request per `gap` seconds
    host = urllib.parse.urlparse(url).netloc
    with _rl: lk = _hl.setdefault(host, threading.Lock())
    with lk:
        d = time.time() - _last.get(host, 0.0)
        if d < gap: time.sleep(gap - d)
        _last[host] = time.time()

def jpost(url, body, tries=3, fast=False):
    for k in range(tries):
        polite(1.3, url)   # Workday rate-limits hard (429 after ~3 quick calls); stay slow
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"User-Agent": "Mozilla/5.0 jobmatch", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r: return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and not fast: time.sleep(20 * (k + 1)); continue
            return None
        except Exception: time.sleep(2)
    return None

def jget(url, tries=3, gap=0.35):
    for k in range(tries):
        polite(gap, url)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 jobmatch"}), timeout=30) as r: return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(20 * (k + 1)); continue
            return None
        except Exception: time.sleep(2)
    return None

def wd_age(txt):
    t = (txt or "").lower()
    if "today" in t: return 0
    if "yesterday" in t: return 1
    m = re.search(r"(\d+)\+? days", t)
    return int(m.group(1)) if m else 999

def workday_board(sp):
    base = f"https://{sp['host']}/wday/cxs/{sp['tenant']}/{sp['site']}"
    maxd = (datetime.now(timezone.utc) - WS).days + 1
    rows, off, old_pages = [], 0, 0
    while off < 6000 and time.time() < _wd_deadline:
        d = jpost(base + "/jobs", {"appliedFacets": {}, "limit": 20, "offset": off, "searchText": ""})
        if not d or not d.get("jobPostings"): break
        recent = [j for j in d["jobPostings"] if wd_age(j.get("postedOn")) <= maxd]
        old_pages = 0 if recent else old_pages + 1
        for j in recent:
            if not TITLE.search(j.get("title") or "") or NOT.search(j.get("title") or ""): continue
            rows.append(dict(co=sp["co"], ats="workday", id=j["externalPath"], title=j["title"], loc=j.get("locationsText", ""), published=None,
                             updated=None, url=f"https://{sp['host']}/{sp['site']}{j['externalPath']}", _base=base, _path=j["externalPath"]))
        if old_pages >= 1: break   # Workday lists newest first
        off += 20
    for r in rows:   # detail: exact start date, country, full JD
        dd = jget(r["_base"] + r["_path"], gap=1.3)
        if dd:
            ji = dd.get("jobPostingInfo", {})
            r["published"] = ji.get("startDate"); r["loc"] = (ji.get("location") or r["loc"]) + " | " + ((ji.get("country") or {}).get("descriptor") or "")
            r["desc"] = ji.get("jobDescription"); r["url"] = ji.get("externalUrl") or r["url"]
    return [r for r in rows if r.get("published")]

def oracle_board(sp):
    base = f"https://{sp['host']}/hcmRestApi/resources/latest"
    rows, off = [], 0
    while off < 12000:
        d = jget(base + f"/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={sp['site']},facetsList=LOCATIONS%3BCATEGORIES,limit=200,offset={off},sortBy=POSTING_DATES_DESC")
        lst = ((d or {}).get("items") or [{}])[0].get("requisitionList", [])
        if not lst: break
        for j in lst:
            if (j.get("PostedDate") or "") < WS.strftime("%Y-%m-%d"): off = 10**9; continue
            if j.get("PrimaryLocationCountry") != "US": continue
            t = j.get("Title") or ""
            if not TITLE.search(t) and not (LOOSE and LOOSE.search(t)): continue
            if NOT.search(t): continue
            rows.append(dict(co=sp["co"], ats="oracle", id=str(j["Id"]), title=t, loc=j.get("PrimaryLocation", ""), published=j.get("PostedDate"), updated=None,
                             url=f"https://{sp['host']}/hcmUI/CandidateExperience/en/sites/{sp['site']}/job/{j['Id']}", _base=base, _site=sp["site"]))
        off += 200
    for r in rows:
        dd = jget(r["_base"] + '/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id=%22' + r["id"] + '%22,siteNumber=' + r["_site"])
        if dd: r["desc"] = (dd.get("items") or [{}])[0].get("ExternalDescriptionStr")
    return rows

_xrows, _bad = [], []
_wd_deadline = time.time() + 900   # total Workday budget; tenants are scanned in parallel (each host rate-limited separately), 48 tenants in the shipped roster
def _wd_one(_sp):
    if time.time() > _wd_deadline: return _sp["co"], None, "time budget"
    _probe = jpost(f"https://{_sp['host']}/wday/cxs/{_sp['tenant']}/{_sp['site']}/jobs", {"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}, tries=1, fast=True)
    if not _probe: return _sp["co"], None, "unreachable"
    _t0 = time.time(); _r = workday_board(_sp)
    if time.time() > _wd_deadline: return _sp["co"], _r, "partial (time budget)"
    return _sp["co"], _r, None
with cf.ThreadPoolExecutor(6) as _ex:
    for _co, _r, _why in _ex.map(_wd_one, WORKDAY):
        if _r: _xrows += _r
        if _why: _bad.append("workday:" + _co + "(" + _why + ")")
for _sp in ORACLE:
    _xrows += oracle_board(_sp)
if _bad: print("workday boards not reachable this run (429 or wrong site name):", ", ".join(_bad))
allrows += _xrows
print("workday+oracle rows after title filter", len(_xrows), "from", len(WORKDAY), "workday and", len(ORACLE), "oracle boards")

seen_ids, seen_ct = set(), set()
for line in open(args.seen):
    p = line.rstrip("\n").split("\t")
    if len(p) < 4: continue
    for m in re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f-]{27}|\b\d{6,}\b", p[3]): seen_ids.add(m.lower())
    seen_ct.add((p[1].lower().strip(), p[2].lower().strip()))

cands = []
stats = dict(total=len(allrows), title=0, us=0, date=0, new=0)
for r in allrows:
    t = r["title"] or ""
    if not TITLE.search(t) or NOT.search(t): continue
    stats["title"] += 1
    if not is_us(r.get("loc", "")): continue
    stats["us"] += 1
    if r["ats"] == "gh":
        u = pdt(r.get("updated"))
        if not u or u < WS: continue
    else:
        p = pdt(r.get("published"))
        if not p or p < WS: continue
    stats["date"] += 1
    if str(r["id"]).lower() in seen_ids or (r["co"].lower(), t.lower().strip()) in seen_ct: continue
    stats["new"] += 1
    cands.append(r)
print(stats)

def one(r):
    if r["ats"] != "gh": return r
    for _ in range(3):
        d = get(f"https://boards-api.greenhouse.io/v1/boards/{r['co']}/jobs/{r['id']}")
        if d:
            r["published"] = d.get("first_published"); r["updated"] = d.get("updated_at")
            r["loc"] = (d.get("location") or {}).get("name", r["loc"]); r["url"] = d.get("absolute_url") or r["url"]
            r["desc"] = d.get("content"); return r
        time.sleep(1)
    r["published"] = "ERR"; return r
with cf.ThreadPoolExecutor(12) as ex: cands = list(ex.map(one, cands))
fresh, refreshed = [], []
for r in cands:
    if r["ats"] == "gh":
        p = pdt(r["published"]) if r["published"] != "ERR" else None
        if p and p >= WS: fresh.append(r)
        else: refreshed.append(r)
    else: fresh.append(r)
print("fresh", len(fresh), "refreshed-not-new", len(refreshed))

def clean(h):
    h = html.unescape(h or "")
    h = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", h, flags=re.I)
    h = re.sub(r"<li[^>]*>", "- ", h, flags=re.I); h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", h)).strip()
fresh.sort(key=lambda r: (r.get("published") or "")[:10], reverse=True)
for i, r in enumerate(fresh):
    r["i"] = i; r["jd"] = clean(r.get("desc"))
# ---- hard-exclusion auto screen (rubric Step A + staffing/aggregators). Rejected rows go to auto_rejected.tsv, NOT to candidates.
CLR = re.compile(r"u\.?s\.? citizen(ship)?\s*(is\s*)?(required|only)|must be a u\.?s\.? citizen|citizens?\b[^.]{0,60}(clearance|secret)|u\.?s\.? citizens? with|citizenship (is )?required|security clearance|ts/sci|active (dow |dod )?(secret|top secret)|clearable|eligible (for|to obtain) a? ?(secret|clearance)", re.I)
PHD = re.compile(r"ph\.?d\.?[^.]{0,40}(is )?(required|must)|requires? (a )?ph\.?d|ph\.?d\.? (in|degree)[^.]{0,30}required", re.I)
NONUS = re.compile(r"latvia|noida|montr|latin america|latam|india|bangalore|brazil|mexico|canada|toronto|london|\buk\b|europe|emea|philippines|poland|portugal|spain|germany|berlin|sydney|singapore|israel|colombia|argentina|costa rica|belgium|austria|greece|bulgaria|egypt|cairo|malaysia|cape ?town|frankfurt|peru|chile|m[áa]laga|bolivia|ecuador|uruguay|venezuela", re.I)
STAFF = re.compile(r"jobgether|cariad|distantjob|\bitd\b|staffing|1099|c2c|corp[- ]to[- ]corp|\bcontract\b", re.I)
survivors, rejected, seen_ct2 = [], [], set()
for r in fresh:
    t = (r["title"] or "").strip(); jd = r.get("desc") or ""; loc = r.get("loc") or ""; why = None
    if X_CLR and CLR.search(jd): why = "requires US citizenship / security clearance"
    elif X_PHD and PHD.search(jd): why = "PhD required"
    elif BADT.search(t): why = "sales / management / pre-sales / recruiting / intern title"
    elif DA_ON and DA_TITLE.search(t) and not TITLE_CORE.search(t) and not AI_JD.search(jd): why = "data-analyst title but the JD never mentions AI (only AI-forward DA roles kept)"
    elif US_ONLY and NONUS.search(loc) and not re.search(r"united states|\busa\b|\bus\b", loc, re.I): why = "non-US location"
    elif X_STAFF and (STAFF.search(r["co"]) or STAFF.search(t)): why = "aggregator / staffing / contract repost"
    elif (r["co"], t.lower()) in seen_ct2: why = "duplicate: same company and title already listed"
    seen_ct2.add((r["co"], t.lower()))
    (rejected if why else survivors).append((r, why))
fresh = [r for r, _ in survivors]
for i, r in enumerate(fresh): r["i"] = i
with open(os.path.join(args.out, "auto_rejected.tsv"), "w") as f:
    for r, why in rejected:
        f.write("\t".join([datetime.now().strftime("%Y-%m-%d"), r["co"], (r["title"] or "").strip(), r["url"] or "", "REJECT", why + " (auto-rejected by harvest.py, not individually evaluated)"]) + "\n")
print("auto-rejected", len(rejected), "survivors to evaluate", len(fresh))
json.dump(dict(fresh=fresh, refreshed=[dict(co=r["co"], title=r["title"]) for r in refreshed]), open(os.path.join(args.out,"candidates.json"), "w"))
with open(os.path.join(args.out,"candidates.tsv"), "w") as f:
    for r in fresh:
        f.write(f"{r['i']}\t{(r.get('published') or '')[:10]}\t{r['co']}\t{r['title']}\t{(r['loc'] or '')[:55]}\n")
