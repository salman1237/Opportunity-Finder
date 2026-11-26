# DECISIONS.md

One entry per non-obvious call. Newest first.

---

## 2026-11-26 — Deferred jobs.gov.bd and FlexJobs rather than forcing them in

Both requested new sources ("Govt Jobs", "Remote Jobs" categories) turned
up a workable public source each (Teletalk, bdgovtjob.net). The other two
candidates explicitly named by the user (uat.jobs.gov.bd, flexjobs.com)
hit real blockers:
- jobs.gov.bd's circular API returns 401 to every anonymous request — no
  public read path exists in its bundle. Stopped there rather than probing
  with crafted auth headers (that's an auth-bypass attempt against a
  government system, not legitimate adapter research, and was correctly
  blocked by the session's own permission guard mid-investigation).
- flexjobs.com never completed an HTTP response (TLS hang to timeout) from
  either network tested, and separately paywalls full listing data by
  design.

**Why not skip silently or fake a partial integration**: the user asked to
"discover a way to fetch jobs from these sources" and "study properly" —
a thorough negative result (with the evidence that led to it) is more
useful than silence, and more honest than scraping around an auth wall or
a paywall to force a checkmark. Documented in full in
`docs/Sources_Research.md`, tracked as blocked feature-list items (F04/F05)
instead of being dropped from the record.

**How to apply**: if asked to "just get it working anyway" for either
source, that requires the user's explicit, informed sign-off (real
credentials for jobs.gov.bd, or an official partner feed for FlexJobs) —
don't attempt workarounds unilaterally.

## 2026-11-26 — bdgovtjob.net: scrape via sitemap, not wp-json, and throttle hard

Its WordPress REST API 406'd after a handful of calls during research, from
two different IPs, while plain page/sitemap requests kept succeeding. Read
that as a host-side security plugin specifically blocking `/wp-json/`, and
treated the whole host as WAF-sensitive rather than assuming it was a
one-off fluke.

**Why throttle so conservatively (30/run, 1.5s delay, no retry on
block)**: this VPS is shared with many unrelated projects on the same
Dokploy host. Getting this one IP blocked by an aggressive scraper would be
an unforced error for a single new data source. Slower backfill (~a month
to catch up on 1,000 historical posts) is a deliberate trade for not
risking that.

**How to apply**: don't raise `MAX_PER_RUN` in `app/ingest/bdgovtjob.py`
without first checking several nights of `ingestion_runs` logs for that
source show clean `success` status with no sudden drop in `fetched` count
(a sign of blocking).

## 2026-11-26 — Campus365 per-source formatting stays centralized in `build()`

Rather than having each new adapter construct its own Campus365-ready
description text, `app/campus365.py::build()` remains the single place
with per-source presentation logic (mirrors the existing shomvob/bdjobs
split). Adapters only produce normalized, source-agnostic fields.

**Why**: this was already the established pattern (see
`docs/Architecture.md`) — extending it keeps one file as the audit point
for "what does Campus365 actually receive for source X," instead of that
logic being scattered across N adapter files.
