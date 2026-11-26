# DECISIONS.md

One entry per non-obvious call. Newest first.

---

## 2026-11-26 — Himalayas included in Campus365 sync against my recommendation

Himalayas' API terms (clause 113c) restrict passing their job data on to
other job boards/aggregators "including through feeds" — and Campus365
sync is exactly that: a feed of every active `Opportunity` row, regardless
of source, pushed to a separate third-party platform. I flagged this
explicitly before building anything and recommended either (a) excluding
`himalayas` from Campus365 sync at the query level, or (b) emailing
`hi@himalayas.app` to get explicit permission for the redirect-based
model first.

**The project owner's counter-argument**: Campus365 doesn't host/list the
job itself — it redirects the user to apply through the original source
portal, so it's "promoting Himalayas to their learner base" rather than
competing with it. I pushed back once (clause (a), "apply must use
applicationLink," and clause (c), "don't pass data to other
aggregators/feeds," are independent conditions — satisfying the apply-link
one doesn't satisfy the no-redistribution one), then the owner explicitly
chose "include it anyway," accepting the risk knowingly.

**What I did as a result**: built the adapter and the Campus365 payload
support as requested, with **no code-level exclusion** — Himalayas rows
flow into Campus365 sync exactly like every other source. I did not
re-litigate the decision a second time once it was made explicitly, and I
did not quietly add a safety exclusion the owner didn't ask for. The full
reasoning on both sides is preserved in `docs/Sources_Research.md` #5.

**Why record this at all**: this is a real ToS risk the project owner is
carrying, knowingly — if Himalayas ever flags/revokes access over it, this
entry plus `docs/Sources_Research.md` #5 is the paper trail for why, and
the one-line fix (`~Opportunity.source.in_({"himalayas"})` in
`campus365_service.py`'s `new_opps_q`) if the decision needs to be
reversed later.

**How to apply**: don't re-raise this objection on every future session
start — the decision is made. Do surface it again only if asked directly
"is this compliant," or if Himalayas' terms visibly change.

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
