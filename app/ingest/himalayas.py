"""
Himalayas Remote Jobs API — official, free, publicly documented.
Docs: https://himalayas.app/api · OpenAPI spec: https://himalayas.app/docs/openapi.json

No API key required (anonymous rate limit is sufficient for ~50 requests a
night). Cursor-paginated, newest-first by default — we page forward and
stop as soon as we see a job published before `since`, which keeps nightly
runs cheap even though the full feed is huge (~117k open listings at
research time). First run (since=None) is capped at MAX_PAGES so it seeds
with only the newest batch rather than pulling the entire feed at once.

ToS note (see docs/Sources_Research.md): Himalayas' API terms restrict
re-syndicating job data to other job boards/aggregators. This project
pushes active opportunities to Campus365 regardless of source — that
Campus365-inclusion decision for this source was made explicitly by the
project owner after being told of the restriction; this adapter itself
makes no attempt to route around it either way.
"""
from datetime import datetime, timezone

from app.ingest.base import Adapter, Normalized
from app.ingest.http import make_client, request_with_retry

BASE = "https://himalayas.app/jobs/api"
PAGE_LIMIT = 20  # documented hard max per request
MAX_PAGES_PER_RUN = 50  # safety cap — up to 1000 newest jobs per run


def _parse_epoch(value) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc)
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def _format_salary(job: dict) -> str | None:
    lo, hi, currency = job.get("minSalary"), job.get("maxSalary"), job.get("currency")
    if not lo and not hi:
        return None
    period = job.get("salaryPeriod") or ""
    if lo and hi:
        amount = f"{lo:,}-{hi:,}"
    else:
        amount = f"{lo or hi:,}"
    return f"{currency or ''} {amount}".strip() + (f"/{period}" if period else "")


class HimalayasAdapter(Adapter):
    """Official Himalayas Remote Jobs API — see module docstring."""

    source = "himalayas"

    async def fetch(self, since: datetime | None) -> list[Normalized]:
        results: list[Normalized] = []
        cursor: str | None = None

        async with make_client(headers={"Accept": "application/json"}) as client:
            for _ in range(MAX_PAGES_PER_RUN):
                params: dict = {"limit": PAGE_LIMIT}
                if cursor:
                    params["cursor"] = cursor

                resp = await request_with_retry(client, "GET", BASE, params=params)
                resp.raise_for_status()
                payload = resp.json()

                jobs = payload.get("jobs") or []
                if not jobs:
                    break

                hit_watermark = False
                for job in jobs:
                    pub = _parse_epoch(job.get("pubDate"))
                    if since is not None and pub is not None and pub <= since:
                        hit_watermark = True
                        break
                    n = self._normalize(job)
                    if n is not None:
                        results.append(n)

                if hit_watermark:
                    break
                cursor = payload.get("nextCursor")
                if not cursor:
                    break

        return results

    def _normalize(self, job: dict) -> Normalized | None:
        guid = job.get("guid")
        apply_link = job.get("applicationLink") or guid
        if not guid or not apply_link:
            return None

        external_id = f"{job.get('companySlug') or 'na'}/{guid.rstrip('/').rsplit('/', 1)[-1]}"
        restrictions = job.get("locationRestrictions") or []
        expiry = _parse_epoch(job.get("expiryDate"))

        return Normalized(
            source=self.source,
            external_id=external_id,
            type="job",
            title=job.get("title") or "(untitled)",
            url=guid,
            organization=job.get("companyName"),
            description=job.get("description"),  # sanitized HTML, per API docs
            apply_url=apply_link,  # must stay the API-supplied link — ToS clause (a)
            location=", ".join(restrictions) if restrictions else "Worldwide (Remote)",
            country=restrictions[0] if len(restrictions) == 1 else None,
            category="job",
            tags=(job.get("categories") or [])[:8],
            salary=_format_salary(job),
            deadline=expiry.date() if expiry else None,
            posted_at=_parse_epoch(job.get("pubDate")),
            raw={
                "employmentType": job.get("employmentType"),
                "seniority": job.get("seniority"),
                "companyLogo": job.get("companyLogo"),
                "excerpt": job.get("excerpt"),
            },
        )
