"""`blm-pop-fetch`: download a year's population-estimates PDF into data/raw/<year>/.

The file is skipped if it is already on disk (use --refresh to download again). Requests go
through blm_common's PoliteClient (rate limited, honest User-Agent).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import httpx
from blm_common.http import PoliteClient
from blm_common.paths import ProjectPaths

from blm_wild_horse_data import PROJECT
from blm_wild_horse_data.sources import PROGRAM_DATA_PAGE, REPORTS, report


def raw_pdf(year: int, start: Path | None = None) -> Path:
    """Local path of a year's report PDF."""
    paths = ProjectPaths.for_project(PROJECT, start or Path(__file__))
    return paths.raw / str(year) / report(year).filename


def fetch(
    url: str,
    dest: Path,
    *,
    refresh: bool = False,
    transport: httpx.BaseTransport | None = None,
) -> Path:
    if dest.exists() and not refresh:
        print(f"already have {dest} (use --refresh to download again)")
        return dest
    with PoliteClient("", min_interval=1.0, timeout=120.0, transport=transport) as client:
        resp = client.request(
            "GET", url, headers={"Accept": "application/pdf"}, follow_redirects=True
        )
    if not resp.content.startswith(b"%PDF"):
        kind = resp.headers.get("content-type")
        raise SystemExit(f"{url} did not return a PDF (content-type {kind})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(resp.content)
    tmp.replace(dest)
    print(f"{len(resp.content):,} bytes -> {dest}")
    return dest


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--year", type=int, default=max(REPORTS), help="report year")
    p.add_argument("--url", help="override the download URL from sources.py")
    p.add_argument("--refresh", action="store_true", help="download even if the file exists")
    p.add_argument("--out", type=Path, help="write here instead of data/raw/<year>/")
    args = p.parse_args()
    url = args.url or report(args.year).url
    if not url:
        raise SystemExit(
            f"no download URL known for {args.year}. Find the PDF on {PROGRAM_DATA_PAGE} "
            "and pass --url (or add it to sources.py)."
        )
    fetch(url, args.out or raw_pdf(args.year), refresh=args.refresh)
