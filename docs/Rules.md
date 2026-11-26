# Rules

**Read when:** writing or wiring any new ingestion adapter.

## Adding a source — the checklist

Every new source touches up to **five** files. Missing any of the last three
doesn't crash the ingest run (it's isolated per-adapter) — it silently
degrades Campus365 or the dashboard instead, which is worse because nothing
alerts you.

1. **`app/ingest/<source>.py`** — subclass `Adapter`, implement
   `async fetch(self, since: datetime | None) -> list[Normalized]`. Never
   call `crud.upsert` or touch a DB session from here.
2. **`app/ingest/runner.py`** — add an instance to `all_adapters()`.
3. **`app/campus365.py::SRC`** — add a `{source: "Display Name"}` entry.
   If `body` ends up truthy but `SRC[src]` is missing, `build()` raises
   `KeyError` and that night's Campus365 sync silently drops every
   opportunity from the new source (caught by the service's per-record
   try/except as an "error", not surfaced loudly).
4. **`app/campus365.py::build()`**, inside `if t == "job":` — add an
   `elif src == "...":` branch (or fall into the generic `else:`, which
   reads `row["description"]` directly — fine if your adapter already
   produces clean plain-text description). Skip this and the Campus365
   `details` field is silently empty/wrong for your new source.
5. **`app/campus365.py::_make_tags()`** — optional, but add a source-specific
   tag (see the `"Government"` tag added for `teletalk_govt`/`bdgovtjob_net`)
   if it helps Campus365 users filter.

Then run `python scripts/verify_adapters.py <source>` before deploying —
it fetches real data, prints a sample, and flags zero-result or
missing-title/url runs. It makes no DB writes, so it's safe to run anytime
against production code.

## Source string is immutable once live

`source` + `external_id` form the DB's dedup unique key
(`uq_source_external` in `app/models.py`). Renaming a live `source` string
doesn't rename rows — it makes every existing row for that source invisible
to future upserts, so the next ingest run re-creates all of them as new
rows under the new name. If a source genuinely needs renaming, it's a data
migration (UPDATE the column), not a code change.

## Never retrofit URL/field formats via adapter logic alone

If a source changes its URL or ID scheme (this has happened twice —
bdjobs and shomvob both changed their public URL format), fixing the
adapter only changes **future** ingests. Existing rows need an explicit
`UPDATE opportunities SET ...` migration, and anything already pushed to
Campus365 needs its `campus365_sync.content_hash` to actually change so the
next sync PUTs the correction — it does, automatically, as long as the
`url`/`apply_url` columns changed, because `campus365.payload_hash()`
includes `url`.

## Be polite — assume every source is one bad run from blocking you

- Always go through `app/ingest/http.py::make_client()` /
  `request_with_retry()` — shared `User-Agent`, consistent timeout,
  exponential backoff on 429/5xx.
- If a source returns 406/403/429 **mid-run**, stop that adapter's run
  early and return what you have — don't retry-storm it. (`bdgovtjob.py`
  does this explicitly after its `/wp-json/` API got blocked during
  research; see `docs/Sources_Research.md`.)
- Cap request volume per run for any source you scrape by hand (no
  official paginated API) — see `MAX_PER_RUN` in `bdgovtjob.py`. A full
  historical backfill happening gradually across many nightly runs is
  fine; hammering a host on day one to backfill everything is not.
- Never attempt to bypass a source's authentication (crafted tokens, guest
  session tricks, etc.) to reach data that returns 401/403 to anonymous
  requests. If a source requires login, it's out of scope without an
  explicit, legitimate credential/partnership — document it as blocked in
  `docs/Sources_Research.md` instead.

## Database

- Never hand-edit a file in `alembic/versions/` after it's been applied
  anywhere. New schema change = new revision.
- `app/models.py` changes always ship with a matching Alembic revision in
  the same commit.

## Frontend

- `/browse`, `/opportunities`, `/admin`, and `/stats` are all
  source/type-agnostic (see `docs/Architecture.md`). A new ingestion
  source needs **no** frontend change to appear in filters/stats. Don't
  add one speculatively.
