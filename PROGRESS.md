# PROGRESS.md

Session log. Newest entry first. Read this + `DECISIONS.md` at the start of
every session; update both at the end.

---

## 2026-11-26 (later) — Himalayas remote-jobs source

**Done:**
- Researched `himalayas.app/api` on request. Official, free, documented
  JSON API — best source quality seen so far (117k+ open listings
  worldwide, no key required). Full writeup:
  `docs/Sources_Research.md` #5.
- Surfaced a real ToS conflict before building anything: Himalayas' terms
  forbid re-syndicating job data to other job boards/aggregators, and this
  project's Campus365 sync pushes every active opportunity to exactly
  such a third party, regardless of source. Recommended excluding
  Himalayas from that sync (or getting written permission first).
- Owner reviewed the argument, pushed back once (Campus365 redirects the
  apply click to the source), I held my position (that satisfies a
  *different* clause than the no-redistribution one), and the owner then
  explicitly chose to include Himalayas in Campus365 sync anyway, knowingly
  accepting the risk. Recorded in full in `DECISIONS.md` — not re-raising
  this unless asked again or Himalayas' terms change.
- Built `app/ingest/himalayas.py` (cursor-paginated, newest-first, stops at
  the `since` watermark, capped at 1000 jobs on a cold run), wired into
  `app/ingest/runner.py`, extended `app/campus365.py` (SRC name, job
  payload branch, category tags). **No Campus365 exclusion filter added**,
  per the decision above.
- Verified via `scripts/verify_adapters.py himalayas` (1000 fetched, clean
  sample) and a synthetic-row `build()`/`payload_hash()` smoke test.
- Deployed (push → Dokploy redeploy → `done`), ran `run_ingestion()`
  directly in the prod container: all 9 adapters succeeded, 0 errors,
  `himalayas` created=1000. Confirmed via DB query and public `/stats`.
- F07 marked `passing` in `feature_list.json`.

**Next steps:** none pending for this source. It'll pick up new postings
incrementally every night via the existing ingest cron; Campus365 sync
will push it starting with tonight's 03:00 UTC run (no code change needed
there, by design — see decision above).

---

## 2026-11-26 — Harness docs + two new govt-job sources

**Done:**
- Set up the full harness doc set: this file, `DECISIONS.md`,
  `feature_list.json`, root `CLAUDE.md`, and `docs/{Architecture,Rules,
  Technical_Requirements,Functional_Requirements,Non_Functional_Requirements,
  Sources_Research}.md`.
- Researched all 4 user-requested sources (see `docs/Sources_Research.md`
  for full detail):
  - **Teletalk Alljobs** — public JSON API discovered by reverse-engineering
    the SPA bundle. Integrated as `app/ingest/teletalk_govt.py`
    (`teletalk_govt`). Verified: 109 jobs, 46 orgs.
  - **bdgovtjob.net** — its `/wp-json/` REST API is blocked (406) by a
    security plugin; built a sitemap + HTML-scrape fallback instead,
    deliberately throttled (30/run, 1.5s delay, stops on 406). Integrated
    as `app/ingest/bdgovtjob.py` (`bdgovtjob_net`). Verified: 30 jobs/run.
  - **jobs.gov.bd** — blocked. Every circular-list endpoint returns 401 to
    anonymous requests; no public read path exists. Did not attempt auth
    bypass. Deferred (feature F04).
  - **FlexJobs** — blocked. Site doesn't respond (TLS hang) from either
    network tested; also paywalls full listing data. Deferred (F05).
- Wired both new adapters into `app/ingest/runner.py::all_adapters()`.
- Updated `app/campus365.py`: added `SRC` display names for both new
  sources, added a `teletalk_govt`-specific body-builder branch and a
  generic scraped-source branch (was previously `if/else` shomvob/bdjobs
  only — anything else fell into the bdjobs branch and silently produced
  no `details` body), added a `"Government"` tag for both.
- Added `scripts/verify_adapters.py` — a dry-run harness for ingestion code
  (no test suite exists yet in this repo; see
  `docs/Technical_Requirements.md`). Used it to verify both new adapters
  live, and a throwaway synthetic-row script to verify `campus365.build()`
  doesn't crash on the new sources.
- `python -m py_compile` on all changed modules — clean. Full `app.main`
  import fails locally only due to a pre-existing local venv gap (missing
  `python-jose`), unrelated to this change — confirmed production's Docker
  build installs fresh from `requirements.txt` so this doesn't affect prod.

**Deployed and backfilled, same session:**
- Pushed to `origin main` (`26b9ffe`), redeployed `opportunity-backend` via
  Dokploy (confirmed `status: done`).
- Ran `run_ingestion()` directly inside the production container (not via
  `/admin/ingest`, to avoid needing to read the `admin_api_key` secret out
  of the environment for a one-off call) — all 8 adapters succeeded,
  0 errors: `teletalk_govt` created=109, `bdgovtjob_net` created=30.
- Confirmed in the production DB (`SELECT source, count(*) ... GROUP BY
  source`) and via the public `GET /stats` endpoint — both new sources show
  up with correct active counts and a `last_success` timestamp. No
  frontend changes or redeploy were needed; `/browse`'s source filter reads
  `/stats` dynamically.
- F06 marked `passing` in `feature_list.json`.

**Next steps:**
1. (Not started, flagged for whoever picks this up next) If "Remote Jobs"
   as a category is still wanted, research RemoteOK / We Work Remotely /
   Remotive — all reportedly have public JSON/RSS APIs, unlike FlexJobs.
   Not yet verified for this project — see the pointer in
   `docs/Sources_Research.md`'s summary table.
