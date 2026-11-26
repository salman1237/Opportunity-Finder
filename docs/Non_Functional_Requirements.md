# Non-Functional Requirements

**Read when:** changing ingestion rate/concurrency, reliability behavior, or
sync timing.

- **Isolation**: one adapter's exception must never stop another adapter or
  the nightly expiry sweep. Already enforced by `run_ingestion()`'s
  per-adapter try/except in `app/ingest/runner.py` — preserve this when
  editing it.
- **Rate / politeness**: no adapter should be capable of sending more than a
  few requests per second to any single host. Shared sources
  (`app/ingest/http.py`) already timeout at 20s and retry with exponential
  backoff on 429/5xx only (not on 4xx auth/block responses — those should
  fail fast and quietly, see `docs/Rules.md`). Scraped (non-API) sources
  must additionally cap total requests per run and sleep between requests —
  see `MAX_PER_RUN` / `REQUEST_DELAY_SECONDS` in `app/ingest/bdgovtjob.py`
  as the reference pattern.
- **No IP-block incidents**: the production VPS's IP is shared across many
  unrelated projects on the same Dokploy host. A source blocking that IP
  could, in the worst case, affect other projects' outbound requests too
  (unlikely but not impossible for host-level blocklists) — one more reason
  to stay conservative with scrape volume, especially during initial
  backfill of a new scraped source.
- **Campus365 sync latency**: a newly-ingested opportunity must reach
  Campus365 within one nightly cycle (ingest 02:07 UTC → sync 03:00 UTC).
  Don't change the Campus365 sync cron to run before ingest finishes.
- **No duplicate rows**: `(source, external_id)` uniqueness must hold for
  every adapter. Never derive `external_id` from something that can change
  across runs for the same real-world record (e.g. page position, scrape
  timestamp) — use the source's own stable ID or, if none exists (e.g. a
  scraped slug), a value derived from the canonical URL.
- **No PII scraping**: ingestion adapters only collect public circular/job
  posting data (title, org, deadline, vacancy, description, apply link).
  Never scrape applicant-side personal data, login-gated profile data, or
  anything requiring an authenticated session as a workaround.
- **Graceful degradation over hard failure**: if a source's format changes
  and an adapter starts returning fewer/malformed records, prefer "fetch
  returns an empty or partial list, logged as low counts in
  `ingestion_runs`" over an unhandled exception that marks the whole run
  `error` — but don't silently swallow genuine bugs either;
  `scripts/verify_adapters.py` exists precisely to catch this before
  deploy, not to be a safety net you stop checking.
