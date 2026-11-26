"""
Dry-run every ingest adapter without touching the database or Campus365.

This is this project's stand-in for a test suite (none exists yet — see
docs/Technical_Requirements.md). It fetches real data from each source,
prints a count + one sample record, and flags anything that looks broken
(missing title/url, zero results). Safe to run anytime; makes no writes.

Usage:
    python scripts/verify_adapters.py                # all adapters
    python scripts/verify_adapters.py bdgovtjob_net   # just one, by .source
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ingest.runner import all_adapters  # noqa: E402


async def check_one(adapter) -> bool:
    print(f"\n=== {adapter.source} ===")
    try:
        items = await adapter.fetch(since=None)
    except Exception as exc:  # noqa: BLE001
        print(f"  FAILED: {exc!r}")
        return False

    print(f"  fetched: {len(items)}")
    if not items:
        print("  WARNING: zero results")
        return False

    bad = [n for n in items if not n.title or n.title == "(untitled)" or not n.url]
    if bad:
        print(f"  WARNING: {len(bad)}/{len(items)} records missing title/url")

    sample = items[0]
    print(f"  sample: {sample.title!r}")
    print(f"          url={sample.url}")
    print(f"          org={sample.organization!r} deadline={sample.deadline}")
    return True


async def main() -> None:
    only = sys.argv[1] if len(sys.argv) > 1 else None
    adapters = [a for a in all_adapters() if not only or a.source == only]
    if not adapters:
        print(f"No adapter with source={only!r}")
        return

    results = {}
    for adapter in adapters:
        results[adapter.source] = await check_one(adapter)

    print("\n=== summary ===")
    for source, ok in results.items():
        print(f"  {'OK  ' if ok else 'FAIL'}  {source}")


if __name__ == "__main__":
    asyncio.run(main())
