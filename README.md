# jobmatch

> **Other tools match the keywords and title-eligibility on your resume. This skill matches what you've actually done and can prove, your real ability and level: neither scared off by seniority labels nor fooled by them.**
>
> *别的工具匹配你简历上的关键词和 title 资格；这个 skill 匹配你真实做过、能拿证据的能力和水平——既不被职级字眼吓退，也不被它蒙骗。*

An [Agent Skill](https://docs.claude.com/en/docs/claude-code/skills) (a `SKILL.md` folder; built and tested on Claude Code, and the same format is supported by [Codex](https://developers.openai.com/codex/skills)) for daily, brutally strict job-hunt matching. It searches multiple job platforms for openings, evaluates each one against your own evidence-backed "facts ledger" (not vibes, not the job title), and reports back **every** posting that genuinely clears the bar, with no artificial cap and no padding.

## Who this is for

Anyone who job-hunts in the US and can describe what they have actually done. The matching engine (facts ledger, requirement mapping, tiers, freshness windows) does not care about your field, your status, or your degree: citizens, green-card holders and visa holders, people with or without a PhD, nurses, accountants and ML engineers all go through the same rubric. Everything about your situation lives in two files you own: `facts.md` and `tools/profile.json`.

**It is friendliest to AI and data roles out of the box.** The example profile, the keyword examples, the Data Analyst fallback path and most of the shipped company list are AI/tech. For any other field, swap the profile and the company list; nothing else changes.

**What it can and cannot reach.** It searches employers that post on a public job-board system: Greenhouse, Ashby, Lever, Workable, Workday, Oracle HCM (and USAJobs with your own free API key). It cannot see postings that exist only on LinkedIn or Indeed, or on a self-built career site with no public feed (TikTok is an example). Many retail, restaurant and shift-work employers use iCIMS, Taleo or their own site, which only web search reaches, with patchier coverage. Outside the US you would need to change the location filter and rebuild the company list. If a job needs a license you lack, it is found but honestly rejected, not hidden.

### What a new user needs to provide

| What | Why |
|---|---|
| Work authorization and where you can work | decides which postings are excluded (citizenship-only, clearance, location) |
| The kinds of roles you want, with the real titles employers use | becomes the title filter and `JD_KEYWORDS.md` |
| Your industry | decides which job-board systems and company list to use |
| Degrees, licenses, certificates you hold or lack | hard exclusions |
| Your resume, plus what you have actually done that is not on it | the evidence for your facts ledger (every entry confirmed by you, never invented) |
| Optional: companies you want, run frequency, resume variants | roster and report details |

On first run the skill interviews you for these and drafts the ledger and profile for you to confirm.

## What's new

**2026-11-21**
- **A fixed scanner, configured by `tools/profile.json`** so it is not tied to one field or status: title words, exclusions, US-only, optional Data Analyst family. Tested on the same roster with the AI example profile (same 40 survivors as the original hard-coded version) and with a non-AI profile (accountant, nurse, teacher titles). `tools/harvest.py` replaces throwaway scripts. One command scans about 8,000 boards (Greenhouse, Ashby, Lever, Workable, plus Workday tenants and Oracle HCM boards), filters by title, US location and true post date, dedupes against `seen.tsv`, and auto-rejects hard-exclusion rows (citizenship or clearance, required PhD, sales or intern titles, non-US, staffing reposts). In one test it read 247,108 postings in about 3 minutes and left 18 for a 2-day window.
- **Roster grew from ~140 to ~8,000 boards.** `tools/roster.json` (~1,000 boards, 48 Workday tenants, JPMorgan via Oracle) and `tools/roster_extended.json` (7,173 live boards filtered from [Riley-Dorrington/job-board-aggregator](https://github.com/Riley-Dorrington/job-board-aggregator), MIT, see [NOTICE](NOTICE)). The goal is not a few hits a day; it is that a posting that appears today on any board in the list does not get missed.
- **More sources, with the gotchas written down.** VC portfolios (a16z, Sequoia) and the YC hiring dataset as roster sources; Oracle HCM public API; Workday at scale (strict rate limits, site names that cannot be guessed); why JS-only sites like TikTok need a manual pass. All in the [search playbook](references/search-playbook.md).
- **Slug collisions found.** About 100 YC probes and 107 VC probes matched a board slug that belonged to a different company. The method now verifies the company name before adding a board.
- **Stricter verdict.** Three or more required items that are only partial, each resting on professional track record the candidate lacks, now count as REJECT.
- **First-run onboarding.** If your ledger or profile is missing, the skill interviews you (status, location, target roles, industry, hard limits, resume) and drafts a ledger you confirm entry by entry.
- **Optional AI-forward Data Analyst family** (rubric Step C2): DA titles are kept only if the JD itself asks for AI, with a human check that AI is real work and not a slogan.

**2026-08-10**
- **Time windows.** Pass `24h`, `7d`, `30d`, or `all` to control how far back the search looks. Defaults to the gap since your last run.
- **Works outside tech.** Added a per-industry ATS guide (Workday, USAJobs, iCIMS/Taleo) and a verified Workday recipe, since the shipped example roster only covers tech and AI employers.
- **Roster correction.** Found that a "company not found" (404) usually meant a wrong slug or the wrong ATS, not that the company stopped hiring. Roughly 70% of previously written-off companies were alive under a different one. The bulk-probe method now documented in the playbook fixed this and nearly doubled the example roster.
- **Search-term correction.** Pass-rate analysis of 197 evaluated postings found that ambiguous role titles matter a lot: "Sales Engineer" and "Pre-Sales" postings cleared the bar far less often than functionally identical, client-facing technical work titled "Applied AI Architect", "Deployment Strategist", or "Forward Deployed Engineer" (see § What makes this different for the numbers). If your candidate is a lateral mover without a professional sales career, favor the builder-titled search terms.

## What makes this different

Most "find me jobs" prompting either dumps a wall of loosely-relevant listings or arbitrarily caps the output at a round number (10 jobs, whether 3 or 30 actually qualify). Neither is useful when you're job-hunting. You want *every* opening you can honestly apply to, ranked by how fresh it is, with an honest gap list, not a curated highlight reel.

**Evidence you can audit, not a match score.** Every "you're qualified for this" statement cites an ID from your own facts ledger. You can check each one. The skill structurally cannot invent a qualification for you: no fact ID, no credit.

**It ignores the theater.** Job titles and "5+ years required" get recorded but never filter. A "Senior Engineer" posting whose real requirements you meet is in scope. A "Junior" posting that quietly demands 8 years of domain experience is not.

**No output cap, no padding.** If 6 jobs qualify, you get 6. If 40 qualify, you get 40. The strictness lives in the evaluation, never in a quota.

**The reject log becomes a targeting map, not a study list.** Every posting evaluated, including the ones thrown out, is logged with why. Run it for a while and a pattern shows up: the same underlying work, titled differently, passes at wildly different rates. One real example from 197 evaluations: postings titled "Sales Engineer" or "Pre-Sales" cleared the bar 14% of the time (5 of 36); the same client-facing, technical work titled "Applied AI Architect" or "Deployment Strategist" cleared 50% (9 of 18); titled "Forward Deployed Engineer", 77% (20 of 26). The first requires a professional sales career history no project can substitute for. The other two get scored on builder ability. Be honest about the limits here: most rejection reasons (people-management experience, a specific industry vertical, a professional sales background) require *already having a different job*, not studying harder. What the log is actually good for is telling you where to aim your applications, not what to go learn.

**Every match ships with its gap.** Each recommendation names the one thing to prepare before the interview, not just a yes.

**It never applies for you.** Read-only by design: it searches, reads, and evaluates. No auto-apply, no accounts created, no resume uploaded anywhere.

## Choosing a time window

Pass the window as an argument (Claude Code syntax shown; in Codex write `$jobmatch 24h`):

```
/jobmatch 24h     last 24 hours, for a daily run
/jobmatch 7d      last week, the common case
/jobmatch 30d     catching up after a break
/jobmatch all     exhaustive audit
```

With no argument it infers the window from your last run recorded in `seen.tsv`, so a daily user gets 24h and someone returning after 8 days gets 8d. The window used is printed at the top of every report.

Two things worth knowing:

- **A tight window runs faster, not slower.** The date filter is applied at the job-board list stage, before the expensive full-JD fetches, so a daily 24h sweep is cheap to run.
- **A quiet day is a real answer.** Strict scoring plus a 24-hour window will sometimes return 0 to 3 jobs. The skill reports that number honestly instead of loosening the bar, and when a window yields fewer than 5 it appends a clearly separated "just outside your window" section so you can still see what's nearby.

## Cost, and choosing a model

Reading full job descriptions into context to evaluate them is the expensive part of a run, not the searching. Two levers matter more than which model you run it with:

1. **Window size.** A `24h` run might evaluate 5 to 15 candidates; an `all` run can hit 100+. Pick the narrowest window that fits how often you actually run it.
2. **Requirements-only extraction.** When a run needs to triage a large batch before full evaluation, pulling just the requirements section out of each JD (not the whole page, careers boilerplate included) cuts what gets read by 60 to 75% with no loss to evaluation quality.

**On splitting models**: a single invocation runs end to end on one model, there's no built-in way to run the search on a cheap model and the evaluation on an expensive one within the same command. If you want that split, do it manually: switch to a cheaper model, let it run the search step (mostly executing scripts and producing a candidate list, not judgment calls), then switch to a stronger model before evaluation begins.

Whichever way you run it, don't run the *evaluation* step on a weak model to save cost. The whole point of this skill is that "you qualify" is a claim someone can rely on. A weaker model is more likely to award credit for a "close enough" skill the ledger doesn't actually support, or to misread a borderline exclusion. Two real examples from actual runs: a green-card holder reads differently under an export-control clause than under a citizenship requirement, and a job's location field split across a primary field and a secondary-locations field needs an actual check, not a guess from the primary field alone. Getting either wrong, in either direction, costs more than running slowly.

## How it works

1. **Load your ground truth**: reads your facts ledger (skills, projects, experience, work-authorization status) and your role-keyword list.
2. **Search broadly**: hits ATS APIs (Greenhouse/Lever/Ashby) directly for full JD text, plus web search and aggregator discovery for companies you don't already track. See [`references/search-playbook.md`](references/search-playbook.md).
3. **Evaluate strictly**: every posting gets the full rubric in [`references/evaluation-rubric.md`](references/evaluation-rubric.md). Hard exclusions come first (location, work authorization, staleness), then a requirement-by-requirement mapping against your ledger (hit / partial / missing), then a tier verdict.
4. **Report everything that qualifies**: one table, freshest first, both tiers included, no cap.
5. **Log** every evaluated posting (including rejects) to a dedupe ledger, so nothing gets re-recommended.

## Scope: what ships configured, and what you swap

The **evaluation engine is field-agnostic**: a facts ledger, requirement-by-requirement mapping, tier verdicts, and freshness windows all work the same for a nurse, an accountant, or an ML engineer. What is *not* field-agnostic is where it looks for jobs.

**What ships configured**: an AI/tech roster (about 1,000 boards in `tools/roster.json`, about 7,200 more in `tools/roster_extended.json`, plus a set of Workday tenants). If you are hunting AI/tech roles, it works out of the box.

**If you are not in tech, you must swap the sources.** Measured 2026-08-10: of 14 major non-tech employers (Mayo Clinic, Kaiser, JPMorgan, Goldman, Target, Walmart, McKinsey, Deloitte, Boeing, Harvard, Red Cross, Pfizer, NY Times, Cleveland Clinic), **zero** are reachable on Greenhouse/Ashby/Lever. Those three cover tech startups and little else. Your industry's employers are most likely on **Workday** (healthcare, finance, retail, manufacturing, education), **USAJobs** (US government), or iCIMS/Taleo.

[`references/search-playbook.md`](references/search-playbook.md) opens with a per-industry ATS table, a verified Workday recipe (including how to parse its dates into the freshness window), and a bulk-probe method for building your own roster of 100+ employers in a few minutes. Swap the roster and rewrite `JD_KEYWORDS.md` with your own role titles, and the rest of the machinery carries over unchanged.

## Setup

This is a template. `tools/harvest.py` needs only Python 3 (standard library) and reads your situation from `tools/profile.json`: copy `tools/profile.template.json` (blank) or `tools/profile.example-ai.json` (the AI/data setup) and edit it. Set the exclude flags to match your own status (a US citizen turns off the citizenship exclusion; someone with a PhD turns off the PhD exclusion).

It also references placeholder paths you need to fill in for your own use:

- A **facts ledger** (`facts.md`): a personal file where every skill/project/experience claim has a stable ID (e.g. `PROJ-01`, `SK-03`) that you can cite as evidence. This is the single source of truth the skill is not allowed to go beyond. If a requirement isn't backed by an ID in this file, it's scored as missing.
- A **role-keywords file** (`JD_KEYWORDS.md`): your target role families and the actual job-title strings recruiters use for each, so search terms aren't guessed from scratch every run.
- A **workspace** for `seen.tsv` (dedupe ledger) and `reports/YYYY-MM-DD.md` (daily output).

Update the `Fixed paths` section in [`SKILL.md`](SKILL.md) to point at your own files, then invoke the skill from an agent session with file access to those paths.

### Install

| Agent | Put the folder here | Invoke |
|---|---|---|
| Claude Code | `~/.claude/skills/jobmatch/` | `/jobmatch 24h` |
| Codex | `~/.codex/skills/jobmatch/` (or `.agents/skills/jobmatch/` inside a repo), then restart Codex | `$jobmatch 24h`, or `/skills` |

The folder is this repository's contents (`SKILL.md`, `references/`, `tools/`).

**Compatibility, honestly:** developed and tested on Claude Code only. Codex supports the same `SKILL.md` format, so it should load and run, but I have not tested it there. The skill's text names Claude Code tools (`WebSearch`, `WebFetch`, the browser pane) in a few places; in another agent, use its equivalent web search, page fetch and browser tool. `tools/harvest.py` is plain Python 3 and runs anywhere, but it needs **network access**: in Codex's default sandbox, enable network access for the session or the scan will fail to reach any job board.

## Guardrails

- Read-only toward the outside world: searches and fetches job postings, never applies on your behalf or uploads your resume/personal data anywhere.
- Every claim traces to a fact ID; unconfirmed ledger entries are never used as evidence.
- Honesty over padding. Gaps are reported plainly, and a sub-bar match is never inflated to pad the count.

## License

MIT, see [LICENSE](LICENSE).
