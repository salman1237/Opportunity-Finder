# Technical Requirements

**Read when:** adding a dependency, touching deploy config, or wondering why
there's no `make test`.

## Stack
- Backend: Python 3.11, FastAPI, SQLAlchemy 2.0 (async), `asyncpg`, Alembic,
  APScheduler (in-process, not external cron), `httpx` for outbound
  requests, `python-jose` for JWT, `argon2-cffi` for password hashing.
- DB: PostgreSQL (16 locally per `docker-compose`-less dev, **18** in
  production — `opportunity-db-j6tzl9` on the shared VPS).
- Frontend: Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS v4,
  axios, `framer-motion`, `lucide-react`.
- No Redis, no task queue — ingestion and email jobs run synchronously
  inside the scheduled APScheduler job.

## Verification — there is no test suite yet
This is a known, current gap, not a secret. `pytest` is not in
`requirements.txt`, there's no `tests/` directory, no `ruff`/`mypy` config.
Until that changes, the closest thing to a verification command for
ingestion code is:
```
python scripts/verify_adapters.py [source_name]
```
It dry-runs the real adapter(s) against the live source (no DB writes, no
Campus365 calls), prints a count + one sample record, and flags zero
results or missing title/url. Treat a clean run of this script as the
minimum bar before deploying any adapter change — it is not a substitute
for an eventual real test suite, which would be a reasonable next
investment (see `docs/Non_Functional_Requirements.md`).

For anything touching `app/campus365.py::build()`, there's no live-call
equivalent (it would require real Campus365 credentials) — sanity-check it
by constructing a synthetic row dict and calling `build()` / `payload_hash()`
directly in a throwaway script, the way this session did when wiring in two
new job sources.

## Local environment gap
The committed `.venv` in this repo is missing `python-jose` (and possibly
other `requirements.txt` entries) — `import app.main` fails locally with
`ModuleNotFoundError: No module named 'jose'`. This does **not** affect
production (the Docker image installs fresh from `requirements.txt` every
build). If you need the full app importable locally, `pip install -r
requirements.txt` into the venv first.

## Deployment
- Dokploy (self-hosted PaaS, `dokploy/dokploy:v0.30.2`) on a single shared
  VPS running dozens of unrelated projects. Backend + frontend are two
  separate Dokploy "applications" (`opportunity-backend`,
  `opportunity-frontend`) in the `opportunity-finder` project, each built
  from this repo's `Dockerfile` / `frontend/Dockerfile`.
- No GitHub Actions deploy step — `.github/workflows/` exists but doesn't
  wire into Dokploy. Deploys are triggered manually via Dokploy's REST API
  (see `docs/Architecture.md` for the exact call sequence).
- Production DB access: `ssh myvps` (configured in `~/.ssh/config`) then
  `docker exec <container> psql -U opportunity -d opportunity`.

## Environment variables (see `app/config.py` for the authoritative list)
Secrets live in `.env` locally / Dokploy's env panel in production. Of note
for ingestion work: `shomvob_token` (Shomvob needs a bearer token; bdjobs,
Teletalk, and bdgovtjob.net need none). `admin_api_key` gates
`/admin/ingest` and `/admin/campus365-sync` for cron-style calls without a
user JWT.
