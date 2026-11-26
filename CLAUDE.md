# CLAUDE.md

## Goal
Reliable, verified ingestion over speed. Every new source must survive a
production night without breaking the other seven, without getting our VPS
IP blocked, and without corrupting Campus365 sync.

## Project Overview
FastAPI (Python 3.11, async SQLAlchemy 2.0) backend + Next.js 16 frontend.
Aggregates jobs/scholarships/fellowships/grants from multiple sources into
one Postgres table, lets users browse/search/get AI-ranked recommendations,
and one-way-syncs active listings to a partner platform (Campus365).
Full narrative in [README.md](README.md). This file + `docs/` are the
agent-facing map; README is the human-facing one — don't duplicate, link.

Live: backend `api-opportunity.salmandev.io`, frontend `opportunity.salmandev.io`,
both Dokploy-managed Docker apps on one shared VPS (see `docs/Architecture.md`
for the deploy path).

## Quick Start
This project has no Makefile (Windows-first dev, no `make` in the loop) and
no test suite yet (see `docs/Technical_Requirements.md` for why). Real
commands:
- Install: `pip install -r requirements.txt` (backend), `cd frontend && yarn` (frontend)
- Run backend locally: `uvicorn app.main:app --reload`
- Run frontend locally: `cd frontend && yarn dev`
- DB migration: `alembic revision --autogenerate -m "..."` then `alembic upgrade head` — never hand-edit `alembic/versions/*`
- **Verify ingestion code** (closest thing to a test suite): `python scripts/verify_adapters.py [source_name]` — dry-runs adapters against the real source, no DB writes

## Start
Read `PROGRESS.md` first, then `DECISIONS.md` for why things are the way they are.

## End
Update `PROGRESS.md` (what changed, what's next) and `feature_list.json`
(state per item) before ending a session. If you touched DB-affecting code,
re-run `scripts/verify_adapters.py` and note the result.

## Hard Constraints
- Every adapter subclasses `Adapter` (`app/ingest/base.py`), implements
  `async fetch(since) -> list[Normalized]`, and **never writes to the DB
  itself** — `app/crud.py::upsert` is the only writer.
- `source` is a stable slug and half of the dedup unique key
  (`UNIQUE(source, external_id)` in `app/models.py`). Never rename a live
  source string — it silently orphans every existing row and re-creates
  duplicates.
- A new adapter must be registered in **three** places or it silently
  breaks Campus365 sync: `app/ingest/runner.py::all_adapters()`,
  `app/campus365.py::SRC` (display name), and — if `type == "job"` — the
  `if t == "job":` branch in `app/campus365.py::build()` (or its body/details
  end up empty). See `docs/Rules.md`.
- Be polite to third-party sites: reuse `app/ingest/http.py`
  (`make_client`/`request_with_retry`, shared UA, backoff). If a source
  starts returning 406/429 mid-run, back off — don't retry harder. One
  source (`bdgovtjob.net`) has already shown WAF sensitivity; see
  `docs/Sources_Research.md`.
- One adapter failing must never stop the others — `run_ingestion()` in
  `app/ingest/runner.py` already isolates each adapter in its own
  try/except; don't break that isolation.
- All secrets (DB URL, API keys, SMTP, Campus365 creds) come from `.env`
  locally / Dokploy env vars in prod. Never hardcode, never commit `.env`.
- No automated destructive VPS/DB actions without explicit confirmation —
  see root-level agent conventions already in effect this session.

## Topic Docs
- Architecture (`docs/Architecture.md`) — read when changing how data flows between adapters, DB, Campus365, or the two frontends
- Rules (`docs/Rules.md`) — read before writing or wiring any new adapter
- Technical Requirements (`docs/Technical_Requirements.md`) — read when adding a dependency or touching deploy/scheduler config
- Functional Requirements (`docs/Functional_Requirements.md`) — read when scoping a new feature or source
- Non-Functional Requirements (`docs/Non_Functional_Requirements.md`) — read when changing ingestion rate, reliability, or sync timing
- Sources Research (`docs/Sources_Research.md`) — **read before adding any new ingestion source.** Full research notes on every source considered so far (live + deferred), including what was tried, what worked, and why some were rejected. Extend this file, don't re-research from scratch.
