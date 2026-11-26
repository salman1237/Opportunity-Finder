# Architecture

**Read when:** changing how data flows between adapters, the DB, Campus365, or the two frontends.

## Ingestion pipeline (the core loop)

```
adapter.fetch(since) -> list[Normalized]        # app/ingest/*.py
        │
        ▼
crud.upsert(session, normalized)                # app/crud.py — the ONLY writer
        │   dedup key: (source, external_id)
        │   change detection: content_hash() over (title, org, description, deadline, url)
        ▼
Opportunity row (Postgres)                        # app/models.py
```

`app/ingest/runner.py::run_ingestion()` drives one `IngestionRun` row per
adapter per night (started/finished/fetched/created/updated/status), isolates
each adapter in its own try/except so one broken source never blocks the
others, then runs `crud.deactivate_expired()` — a nightly sweep that flips
`is_active=False` on anything past its deadline, or with no deadline that's
over 365 days old.

Adapters never touch the DB. They only produce `Normalized` dataclass
instances (`app/ingest/base.py`). `crud.to_dict()` decides which fields are
writable and computes `content_hash`.

## Campus365 sync (one-way, separate pipeline)

Runs after ingestion (03:00 UTC vs. ingest's 02:07 UTC), reads `Opportunity`
rows directly — it does **not** go through the adapters again.

```
Opportunity row --campus365.build()--> Campus365 payload --POST/PUT--> Campus365 API
                                              │
                                   campus365.payload_hash()
                                              │
                                   Campus365Sync row (opp_id, uid, content_hash)
```

`app/campus365.py::build()` is the *only* place with per-source formatting
logic (how to turn raw job fields into a human-readable `details` body). This
is deliberate — adapters stay dumb/normalized, and all source-specific
Campus365 presentation lives in one file. See `docs/Rules.md` for what you
must update there when adding a source.

Three independent tables track state, never conflated:
- `ingestion_runs` — per-adapter nightly run log (ingestion side)
- `campus365_sync` — which opportunities are pushed, their Campus365 uid + hash
- `campus365_sync_logs` — per-run summary counts (ingestion → Campus365 side)

## Scheduler

`app/scheduler.py` runs APScheduler **inside the FastAPI process** (no
external cron, no Dokploy "Schedules" feature) — if the backend container
isn't running, nothing fires. Five jobs, all UTC:
ingest (default 02:07) → daily digest (00:00) → deadline alerts (00:00) →
saved-search alerts (01:00) → Campus365 sync (03:00). Order matters: sync
depends on that night's ingest having already run.

## Frontend

Next.js 16 App Router, no server-side data fetching — every page is a client
component hitting the FastAPI backend directly via `frontend/lib/api.ts`
(axios, JWT from localStorage). `/browse`, `/opportunities`, `/admin` all
read `/opportunities`, `/opportunities/types`, `/stats` — all three are
**source-agnostic**: they group by whatever `source`/`type` strings exist in
the DB. Adding a new ingestion source requires **zero frontend changes** —
new sources just show up in the filter dropdowns and stats once ingested.

## Deploy path (Dokploy, not GitHub Actions)

No CI/CD pipeline in `.github/workflows` actually deploys anything — Dokploy
builds from this repo on its own. The real flow, used every time a backend
change needs to go live:
1. `git commit` + `git push origin main` (repo has moved to
   `github.com/salman1237/Opportunity-Finder`, but the old remote URL still
   redirects — pushes to the current `origin` succeed)
2. Trigger a Dokploy redeploy via its REST API
   (`POST /api/application.deploy` with the app's `applicationId`, header
   `x-api-key`) — there is no git-push-triggered auto-deploy configured
3. Poll `GET /api/deployment.all?applicationId=...` until status is `done`
4. For ingestion changes: hit `POST /admin/ingest` (header `admin-key: <ADMIN_API_KEY>`)
   to backfill immediately instead of waiting for the next 02:07 UTC cron
