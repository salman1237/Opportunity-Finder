"""
bdgovtjob.net — WordPress site whose /wp-json/ REST API returns 406 (blocked
by a security plugin, confirmed during adapter research — see
docs/Sources_Research.md). We fall back to its public XML sitemap for
URLs/lastmod, then regex-scrape each article page the same way
app/ingest/wordpress.py scrapes raw HTML.

This host 406'd our IP after a handful of rapid /wp-json/ calls, so this
adapter is deliberately slow (sleeps between article fetches) and capped to a
small number of new/changed posts per run. A full backfill of the ~1000
existing posts happens gradually over many nightly runs via the `since`
(lastmod) filter — see MAX_PER_RUN below.
"""
import asyncio
import re
from datetime import date, datetime, timezone

from dateutil import parser as dateparser

from app.ingest.base import Adapter, Normalized
from app.ingest.http import make_client, request_with_retry
from app.ingest.wordpress import strip_html

SITEMAP_INDEX = "https://bdgovtjob.net/sitemap_index.xml"
MAX_PER_RUN = 30
REQUEST_DELAY_SECONDS = 1.5

_SITEMAP_LOC_RE = re.compile(r"<sitemap>\s*<loc>([^<]+)</loc>", re.I)
_URL_BLOCK_RE = re.compile(r"<url>(.*?)</url>", re.S)
_LOC_RE = re.compile(r"<loc>([^<]+)</loc>")
_LASTMOD_RE = re.compile(r"<lastmod>([^<]+)</lastmod>")
_TITLE_RE = re.compile(r'<h1[^>]*class="entry-title"[^>]*>(.*?)</h1>', re.S)
_CONTENT_RE = re.compile(
    r'<div class="entry-content"[^>]*>(.*?)(?:<div class="bdg-jib-deadlines"|</article>)',
    re.S,
)
_DEADLINE_TS_RE = re.compile(r'data-end="(\d+)"')
_RATING_PREFIX_RE = re.compile(r"^Rate this post.*?\(\d+\s*votes?\)\s*", re.I)
_ORG_SUFFIX_RE = re.compile(r"\s*job\s*circular\s*\d{4}\s*$", re.I)


def _guess_organization(title: str) -> str | None:
    """Best-effort: titles look like '<bangla text> - <English Org> Job Circular 2026'."""
    if " - " not in title:
        return None
    tail = title.rsplit(" - ", 1)[-1].strip()
    tail = _ORG_SUFFIX_RE.sub("", tail).strip()
    return tail[:250] or None


class BDGovtJobAdapter(Adapter):
    """Sitemap-driven HTML scraper for bdgovtjob.net (see module docstring)."""

    source = "bdgovtjob_net"

    async def fetch(self, since: datetime | None) -> list[Normalized]:
        async with make_client() as client:
            urls = await self._list_post_urls(client)

            fresh = [(u, lm) for u, lm in urls if since is None or lm > since]
            fresh.sort(key=lambda pair: pair[1], reverse=True)
            batch = fresh[:MAX_PER_RUN]

            results: list[Normalized] = []
            for url, _lastmod in batch:
                try:
                    resp = await client.get(url)
                except Exception:  # noqa: BLE001 — one bad page never kills the run
                    continue
                if resp.status_code == 406:
                    # Host's WAF is pushing back — stop quietly, pick up next run.
                    break
                if resp.status_code != 200:
                    continue
                n = self._normalize(url, resp.text)
                if n is not None:
                    results.append(n)
                await asyncio.sleep(REQUEST_DELAY_SECONDS)

        return results

    async def _list_post_urls(self, client) -> list[tuple[str, datetime]]:
        resp = await request_with_retry(client, "GET", SITEMAP_INDEX)
        resp.raise_for_status()
        sitemap_urls = [
            loc for loc in _SITEMAP_LOC_RE.findall(resp.text) if "post-sitemap" in loc
        ]

        out: list[tuple[str, datetime]] = []
        for sitemap_url in sitemap_urls:
            r = await request_with_retry(client, "GET", sitemap_url)
            r.raise_for_status()
            for block in _URL_BLOCK_RE.findall(r.text):
                loc_m = _LOC_RE.search(block)
                lastmod_m = _LASTMOD_RE.search(block)
                if not loc_m or not lastmod_m:
                    continue
                url = loc_m.group(1).strip()
                if url.rstrip("/") == "https://bdgovtjob.net":
                    continue
                try:
                    lastmod = dateparser.parse(lastmod_m.group(1).strip())
                except (ValueError, OverflowError, TypeError):
                    continue
                if lastmod.tzinfo is None:
                    lastmod = lastmod.replace(tzinfo=timezone.utc)
                out.append((url, lastmod))
        return out

    def _normalize(self, url: str, html: str) -> Normalized | None:
        title_m = _TITLE_RE.search(html)
        if not title_m:
            return None
        title = strip_html(title_m.group(1)) or "(untitled)"

        description = None
        content_m = _CONTENT_RE.search(html)
        if content_m:
            description = strip_html(content_m.group(1))
            if description:
                description = _RATING_PREFIX_RE.sub("", description).strip() or None

        deadline: date | None = None
        ts_m = _DEADLINE_TS_RE.search(html)
        if ts_m:
            try:
                deadline = datetime.fromtimestamp(int(ts_m.group(1)), tz=timezone.utc).date()
            except (ValueError, OSError, OverflowError):
                deadline = None

        external_id = url.rstrip("/").rsplit("/", 1)[-1] or url

        return Normalized(
            source=self.source,
            external_id=external_id,
            type="job",
            title=title,
            url=url,
            organization=_guess_organization(title),
            description=description,
            apply_url=url,
            location=None,
            country="Bangladesh",
            category="job",
            tags=["Government"],
            salary=None,
            deadline=deadline,
            posted_at=None,
            raw=None,
        )
