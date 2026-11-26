# Sources Research

**Read before adding any new ingestion source.** This is a running log —
extend it, don't replace it, when researching the next source. Each entry:
what was tried, what was found, and the decision + reasoning.

---

## Already-integrated sources (for reference/consistency)

| source | method | notes |
|---|---|---|
| `opportunitydesk`, `opp4youth`, `opp4africans`, `uri_fellowships` | WordPress `wp-json/wp/v2` REST, paginated by category | `app/ingest/wordpress.py` — one shared adapter, 4 configs |
| `bdjobs` | Unofficial JSON search endpoint (`api.bdjobs.com/.../GetJobSearch`) | No auth; URL format changed twice in production (see git history) — always verify current URL pattern against a few live DB rows before trusting an adapter's hardcoded format |
| `shomvob` | Official-ish JSON endpoint, needs a bearer token (`shomvob_token` env var) | Returns *all* active jobs in one POST, no pagination |

---

## Requested sources (this session)

### 1. Teletalk Alljobs — `alljobs.teletalk.com.bd/jobs/government` → **integrated**

- **No official API docs.** The site is a React SPA (Vite build);
  `wp-json`-style discovery doesn't apply.
- Method: downloaded the SPA's main JS bundle and its lazy-loaded route
  chunks (`/assets/*.js`), grepped for axios URL templates. Found the
  government-jobs feature's own chunk (`govt-jobs-*.js`) containing the
  real REST calls, separate from the bundle's main chunk.
- **Public, unauthenticated, working endpoints** (base
  `https://alljobs.teletalk.com.bd/api/v1/govt-jobs`):
  - `GET /org-list?page=N&limit=100` → paginated list of hiring
    organisations, each with a nested (partial) job list
  - `GET /list?orgId=<id>&skipLimit=YES` → that org's full job list with
    `deadline_date`, `vacancy`, `application_site` (the real apply link),
    `published_date`
  - `GET /public-details?id=<job_id>` → richer per-job fields (age limits,
    gender, advertisement PDF, advertisement number) — **not used**, to
    keep request volume low (one call per org instead of one per job)
- Public details page route (confirmed in the router config inside the
  bundle): `/jobs/government/{organization_id}?jobId={govt_job_id}` — this
  is the `url` the adapter links to, matching the format the user gave.
- At research time: 46 organisations, 109 open government job postings.
- **Decision: integrated.** `app/ingest/teletalk_govt.py`, source
  `teletalk_govt`. Verified live via `scripts/verify_adapters.py
  teletalk_govt` — 109 fetched, clean sample.
- No rate-limiting or blocking observed during research (an org-list page
  + ~46 per-org calls, well-spaced via `request_with_retry`'s existing
  backoff).

### 2. bdgovtjob.net → **integrated, with caveats**

- It's WordPress, so the obvious move was reusing
  `app/ingest/wordpress.py`. **Its `/wp-json/` REST API returns HTTP 406**
  on every path tried (`/types`, `/categories`, `/posts`) — including a
  request that had succeeded minutes earlier with a *different* query
  string. This points to a security plugin (common on shared cPanel
  hosting) blocking the REST API specifically, not a transient rate limit:
  `robots.txt`, the sitemap, and normal article pages all kept returning
  200 throughout, only `/wp-json/*` was blocked, from both a residential
  and the production VPS IP.
- **Fallback: XML sitemap + HTML scrape**, same spirit as
  `app/ingest/wordpress.py`'s own regex-based field extraction (no `bs4`
  dependency in this project; stayed consistent with that).
  - `sitemap_index.xml` → `post-sitemap{1,2}.xml` → standard
    `<url><loc>...</loc><lastmod>...</lastmod></url>` entries. ~1,001 post
    URLs at research time, each with a `lastmod` usable for incremental
    fetch (`since` filter).
  - Article pages are plain server-rendered HTML (no JS needed). Clean,
    regex-friendly structure:
    - Title: `<h1 class="entry-title">`
    - Body: `<div class="entry-content">` (strip tags, same helper as the
      WordPress adapter — `app/ingest/wordpress.py::strip_html`)
    - **Deadline**: a structured widget, `<li class="is-green"
      data-end="1797937200" ...>` — `data-end` is a Unix timestamp. Far
      more reliable than regexing free text for "Deadline: ...", which is
      what the WordPress adapter has to do for its four sources.
    - Organisation: best-effort from the title's English segment (titles
      follow `<Bangla text> - <English Org Name> Job Circular <year>`) —
      heuristic, same quality bar as the WordPress adapter's own
      organisation/location regexes.
- **Decision: integrated, but deliberately throttled.** The 406s during
  research happened after only a handful of rapid API calls, which is
  reason enough to treat this host as WAF-sensitive generally, not just on
  `/wp-json/`. `app/ingest/bdgovtjob.py` therefore:
  - caps article fetches to `MAX_PER_RUN = 30` per nightly run (picks the
    newest-`lastmod` ones first)
  - sleeps 1.5s between article requests
  - on a 406 mid-run, stops immediately and returns whatever was already
    collected — never retries harder
  - does **not** use `request_with_retry` for the per-article fetch (that
    helper retries 5xx/429 with backoff, which is the wrong response to a
    WAF 406 — retrying would look more like an attack, not less)
- **Consequence, stated plainly**: a full backfill of the ~1,000 existing
  posts will take roughly `1000 / 30 ≈ 33` nightly runs (about a month) at
  this cap, via the `since`/`lastmod` filter naturally catching up. This is
  an intentional trade-off (safety over backfill speed) — raise
  `MAX_PER_RUN` only after confirming in production logs that this host
  tolerates a higher steady-state rate.
- Verified live via `scripts/verify_adapters.py bdgovtjob_net` — 30
  fetched, correct title/org/deadline extraction, no 406 that run.

### 3. jobs.gov.bd (National Job Portal, `uat.jobs.gov.bd`) → **blocked, not integrated**

- React SPA again; same JS-bundle-reverse-engineering approach as Teletalk.
  Bundle is large (~4.6 MB) but yielded a clear API map: base paths
  `https://uat.jobs.gov.bd/aplcnt` and `.../mnt`, with a `jobservice`
  prefix for job-circular endpoints (`get-all-published-circular-list`,
  `get-searchable-circular-list`, `job-post-by-circular-id-without-pagination`,
  `get-all-approved-notices-recent-all`, etc.) — these look exactly like
  what we'd want.
- **Every one of these returned HTTP 401 Unauthorized to a plain anonymous
  GET**, from the production VPS, with no query params/headers beyond a
  normal browser `User-Agent`. The bundle's own code sets
  `Authorization: Bearer <token from localStorage>` globally on its axios
  instance before any request — i.e. the SPA itself requires a logged-in
  session (applicant or admin) even to list public circulars. No separate
  "guest"/public read path was found in the bundle.
- **I deliberately stopped here and did not attempt to craft or guess an
  Authorization header to get past the 401** — that would be an
  authentication-bypass attempt against a government system, which is out
  of scope regardless of autonomy granted for this task. Flagging this
  explicitly rather than quietly skipping it.
- **What would unblock this, if wanted**: (a) an official data-sharing
  agreement / API key from the National Job Portal's operators, or (b) the
  user obtaining and explicitly handing over real applicant credentials
  for a session-based scrape they're authorized to perform (still not
  guaranteed to be within the portal's terms of use — would need the
  user's explicit sign-off before building it even then).
- **Decision: deferred (FR-9), not integrated.**

### 4. FlexJobs (`flexjobs.com/remote-jobs`) → **blocked, not integrated**

- Every connection attempt (realistic desktop `User-Agent`, from both the
  dev machine and the production VPS, over several minutes of research)
  resulted in a **TLS connection that completed the handshake but then
  hung until timeout** — no HTTP response at all, not even an error page.
  This is characteristic of an edge-level bot/geo defense (e.g. Akamai/
  Cloudflare-style challenge that never resolves for a non-browser client)
  rather than a simple IP ban.
- Separately, even if reachable: FlexJobs' business model gates full job
  details (company name, direct apply link) behind a **paid subscription**
  by design — a scraper would at best get truncated public teaser listings,
  which is low-value for this platform's "apply now" use case, and scraping
  around a paywall is the kind of thing that crosses from "aggregation" into
  "circumventing a commercial access control," which this project should
  not do without an explicit license/partner agreement.
- **Decision: deferred (FR-10), not integrated.** Recommend only revisiting
  if FlexJobs offers an official partner/job-feed API (several job boards
  do, for aggregators, under a commercial agreement) — that would also
  solve the paywall problem since partner feeds typically include full
  listing data.

### 5. Himalayas Remote Jobs API (`himalayas.app/api`) → **integrated**

- **Official, free, publicly documented API** — the best source by far.
  OpenAPI 3.1 spec at `himalayas.app/docs/openapi.json`. No API key
  required (anonymous rate limit is plenty for ~50 requests/night); a free
  key just raises limits to 60/min, 10k/day.
- Three endpoints: `GET /jobs/api` (browse, cursor-paginated, newest-first,
  ~117k open listings at research time), `GET /jobs/api/search` (keyword/
  country/seniority/etc. filters), `GET
  /jobs/api/companies/:company/jobs/:slug` (check one job is still open).
  We only use the browse endpoint — simplest, and sufficient for a daily
  incremental pull.
- Clean, well-typed JSON: `guid` (stable canonical URL, used as our
  `external_id`/`url`), `applicationLink` (same page with `?utm_source=api`
  — **must** be the Apply target per their terms, not a direct employer
  link), `pubDate`/`expiryDate` as Unix timestamps (consistently a 60-day
  listing window), salary/seniority/employment type/categories, and
  `locationRestrictions` (a list of country names, or empty for
  worldwide-remote roles).
- **Scale handling**: the feed is huge and growing, so
  `app/ingest/himalayas.py` pages forward (cursor) only until it hits a job
  published before `since` (the last successful run), capped at
  `MAX_PAGES_PER_RUN = 50` (1,000 jobs) even on a cold first run — this is
  a deliberate "seed with the newest batch, then stay incremental" choice,
  not a research-time limitation like `bdgovtjob.net`'s cap. No rate-limit
  or blocking issues observed; this is a well-behaved, aggregator-friendly
  API by design.

**ToS discussion — important, read before touching Campus365 sync for this
source.** Himalayas' Terms and Conditions, "Terms and Conditions for API
Users" (clause 113), item (c):
> "Show the jobs only on sites and apps you operate. Do not pass them on to
> third parties, such as other job boards, aggregators, job search engines,
> Google Jobs or LinkedIn Jobs, including through feeds or JobPosting
> structured data."

This project's Campus365 sync pushes every active `Opportunity` row,
regardless of source, to a separate third-party platform (Campus365) via
feed/API — which is exactly what clause (c) describes. Clause (a) ("every
Apply action must use `applicationLink`") is satisfied regardless, because
Campus365 redirects the final apply click back to the original source —
but (a) and (c) are independent conditions in the same clause, and
satisfying one doesn't satisfy the other. My reading is that routing
Himalayas-sourced jobs through Campus365's personalized matching to its
own learner base is exactly the kind of redistribution-to-another-platform
clause (c) exists to prevent, regardless of where the final "Apply" click
lands.

I raised this explicitly rather than deciding unilaterally either way
(it's a real interpretation question about someone else's ToS, touching
both a legal relationship and a live partner integration). **The project
owner reviewed this and explicitly chose to include Himalayas in Campus365
sync anyway**, accepting the risk knowingly. No code-level exclusion was
added as a result — `app/services/campus365_service.py`'s "push new
opportunities" query has no source-based filter, so Himalayas rows flow
into Campus365 sync exactly like every other source.

**If this decision is ever revisited**: the fix is a one-line addition to
`new_opps_q` in `app/services/campus365_service.py`
(`~Opportunity.source.in_({"himalayas"})`), or reaching out to
`hi@himalayas.app` for explicit written permission for this specific
redirect-based model — clause 113(f) invites exactly this kind of contact.

---

## Summary for this session

| Requested source | Result | Source slug |
|---|---|---|
| bdgovtjob.net | ✅ integrated (throttled scrape) | `bdgovtjob_net` |
| alljobs.teletalk.com.bd (govt jobs) | ✅ integrated (public API) | `teletalk_govt` |
| uat.jobs.gov.bd | ❌ blocked — requires authenticated session | — |
| flexjobs.com/remote-jobs | ❌ blocked — unreachable + paywalled | — |
| himalayas.app/api | ✅ integrated (official API; ToS caveat re: Campus365, see #5) | `himalayas` |

"Remote Jobs" as a platform category **is now populated** via Himalayas
(1,000+ listings, growing incrementally) — it ended up being a much
stronger candidate than FlexJobs, which remains blocked (see #4).
