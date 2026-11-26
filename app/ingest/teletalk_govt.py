"""
Teletalk "Alljobs" government job board — undocumented but public JSON API.

Discovered by reverse-engineering the site's React bundle (no official docs).
Two calls per organisation:
  1. GET /api/v1/govt-jobs/org-list?page=N&limit=100   — paginated org list
  2. GET /api/v1/govt-jobs/list?orgId=<id>&skipLimit=YES — that org's full job list

No auth required. The public job-details page the user wants us to link to is
a client-side route: https://alljobs.teletalk.com.bd/jobs/government/{organization_id}?jobId={job_id}
"""
from datetime import date, datetime, timezone

from dateutil import parser as dateparser

from app.ingest.base import Adapter, Normalized
from app.ingest.http import make_client, request_with_retry

BASE = "https://alljobs.teletalk.com.bd/api/v1/govt-jobs"
ORG_PAGE_SIZE = 100
MAX_ORG_PAGES = 10  # safety cap — far beyond the ~1-3 pages this site actually has


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return dateparser.parse(value)
    except (ValueError, OverflowError, TypeError):
        return None


def _parse_date(value: str | None) -> date | None:
    dt = _parse_dt(value)
    return dt.date() if dt else None


class TeletalkGovtAdapter(Adapter):
    """Public, unofficial Teletalk government-job API. No date filter on the
    wire — dedup/content_hash handles novelty, same pattern as BDJobsAdapter."""

    source = "teletalk_govt"

    async def fetch(self, since: datetime | None) -> list[Normalized]:
        results: list[Normalized] = []

        async with make_client(headers={"Accept": "application/json"}) as client:
            orgs = await self._fetch_all_orgs(client)
            for org in orgs:
                org_id = org.get("id")
                if org_id is None:
                    continue
                resp = await request_with_retry(
                    client, "GET", f"{BASE}/list",
                    params={"orgId": org_id, "skipLimit": "YES"},
                )
                if resp.status_code != 200:
                    continue
                payload = resp.json()
                for job in payload.get("govtJobs") or []:
                    n = self._normalize(job, org)
                    if n is not None:
                        results.append(n)

        return results

    async def _fetch_all_orgs(self, client) -> list[dict]:
        orgs: list[dict] = []
        page = 1
        while page <= MAX_ORG_PAGES:
            resp = await request_with_retry(
                client, "GET", f"{BASE}/org-list",
                params={"page": page, "limit": ORG_PAGE_SIZE},
            )
            resp.raise_for_status()
            payload = resp.json()
            batch = payload.get("govtOrgJobs") or []
            if not batch:
                break
            orgs.extend(batch)
            if len(batch) < ORG_PAGE_SIZE:
                break
            page += 1
        return orgs

    def _normalize(self, job: dict, org: dict) -> Normalized | None:
        job_id = job.get("id")
        if job_id is None:
            return None
        org_id = job.get("organization_id") or org.get("id")
        title = job.get("job_title") or "(untitled)"

        return Normalized(
            source=self.source,
            external_id=str(job_id),
            type="job",
            title=title,
            url=f"https://alljobs.teletalk.com.bd/jobs/government/{org_id}?jobId={job_id}",
            organization=org.get("name"),
            description=None,  # campus365.py builds a body from `raw` below
            apply_url=job.get("application_site") or None,
            location=None,
            country="Bangladesh",
            category="job",
            tags=["Government"],
            salary=None,
            deadline=_parse_date(job.get("deadline_date")),
            posted_at=_parse_dt(job.get("published_date")),
            raw={
                "job_id": job.get("job_id"),
                "vacancy": job.get("vacancy"),
                "vacancy_not_specific": job.get("vacancy_not_specific"),
                "application_site": job.get("application_site"),
                "organization": org.get("name"),
                "organization_website": org.get("website"),
            },
        )
