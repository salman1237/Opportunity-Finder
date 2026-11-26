# Functional Requirements

**Read when:** scoping a new feature or ingestion source.

## Existing (shipped)
- FR-1 User can browse, search (full-text, OR-logic across tokens), filter
  (type/source/country/active) and sort all aggregated opportunities
- FR-2 User can upload a PDF CV; it's parsed and used to generate AI-ranked
  recommendations (0–100 match score + reason), cached per user
- FR-3 User can save a search (keywords/type/country) and receive a daily
  email alert when new matching opportunities appear
- FR-4 User receives a daily digest email and deadline-approaching alerts
- FR-5 Active opportunities sync one-way to Campus365 for a configured
  institution; expired/deactivated ones are marked EXPIRED there too
- FR-6 Admin dashboard shows ingestion run history, email logs, Campus365
  sync logs/stats, and can manually trigger ingest/sync/email jobs

## New — "Govt Jobs" and "Remote Jobs" category expansion
Requested: add Bangladeshi government job sources and a remote-jobs source,
on top of the existing scholarship/fellowship/job sources.

- **FR-7 (shipped this session)** Platform ingests Bangladeshi government
  job circulars from **Teletalk Alljobs** (`alljobs.teletalk.com.bd`) via
  its public JSON API — org list, per-org job list, deadline, vacancy count,
  apply link. Source: `teletalk_govt`.
- **FR-8 (shipped this session)** Platform ingests Bangladeshi government
  job circulars from **bdgovtjob.net** via sitemap + HTML scrape (its
  REST API is blocked by host-side WAF — see `docs/Sources_Research.md`).
  Source: `bdgovtjob_net`.
- **FR-9 (deferred — blocked)** Platform ingests from **jobs.gov.bd**
  (National Job Portal, `uat.jobs.gov.bd`). Its public-facing circular-list
  API requires an authenticated session (401 to anonymous requests, no
  public read-only endpoint found). Not attempted further — see
  `docs/Sources_Research.md` for what would be needed to unblock this
  (official API access / partnership, or a logged-in session the user
  explicitly authorizes and provides credentials for).
- **FR-10 (deferred — blocked)** Platform ingests remote jobs from
  **FlexJobs** (`flexjobs.com/remote-jobs`). The site did not respond
  (TLS connection timeout) from either the dev machine or the production
  VPS — likely bot/geo defense at the edge. FlexJobs also gates full
  listing details behind a paid account by design. Recommend skipping
  unless FlexJobs offers an official job-feed/partner API — see
  `docs/Sources_Research.md`.
- **FR-11 (shipped this session)** Platform ingests remote jobs from the
  **Himalayas Remote Jobs API** (`himalayas.app/api`) — official, free,
  documented, no key required. Source: `himalayas`. This is what actually
  populates the "Remote Jobs" category, since FlexJobs (FR-10) is blocked.
  **ToS caveat**: Himalayas' terms restrict re-syndicating job data to
  other job boards/aggregators; this project's Campus365 sync does exactly
  that regardless of source, and the project owner explicitly chose to
  include Himalayas in that sync anyway after being told of the conflict
  — see `docs/Sources_Research.md` #5 and `DECISIONS.md` for the full
  reasoning on both sides.

Both Bangladeshi govt-job sources are tagged `"Government"` and typed
`job`/`country: Bangladesh`; Himalayas is typed `job` with
`location`/`country` derived from its `locationRestrictions` field — all
consistent with existing job-type sources. No new `Opportunity` type or
DB column was needed for any of the three.
