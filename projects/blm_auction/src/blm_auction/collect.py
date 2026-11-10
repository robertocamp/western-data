"""Snapshot the Online Corral into data/raw/<YYYY-MM-DD>/.

    uv run blm-collect               # all horses: search rows + filter lookups
    uv run blm-collect --details     # ...plus the full record per horse (~1 s each)

Layout written:
    data/raw/<date>/filters.json
    data/raw/<date>/search.json         {"params", "total", "rows"}
    data/raw/<date>/details/<fm>.json   (with --details)
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from blm_common.paths import ProjectPaths

from . import PROJECT
from .client import CorralClient
from .filters import SearchFilter


def _write(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False))


def collect(out: Path, flt: SearchFilter, details: bool, delay: float, refresh: bool) -> Path:
    with CorralClient(min_interval=delay) as client:
        _write(out / "filters.json", client.get_filters())

        rows = client.search(flt)
        _write(out / "search.json", {"params": flt.to_form(), "total": len(rows), "rows": rows})
        print(f"search: {len(rows)} animals -> {out / 'search.json'}")

        if details:
            have = {p.stem for p in (out / "details").glob("*.json")} if not refresh else set()
            todo = [r["Freezemark"] for r in rows if r["Freezemark"] not in have]
            print(f"details: fetching {len(todo)} records (~{len(todo) * delay / 60:.1f} min)")
            for i, fm in enumerate(todo, 1):
                _write(out / "details" / f"{fm}.json", client.get_animal(fm))
                if i % 25 == 0 or i == len(todo):
                    print(f"  {i}/{len(todo)}")
    return out


def main() -> None:
    fmt = argparse.RawTextHelpFormatter
    p = argparse.ArgumentParser(description=__doc__, formatter_class=fmt)
    p.add_argument("--species", choices=["horse", "burro", "all"], default="horse")
    p.add_argument("--details", action="store_true", help="also fetch each full animal record")
    p.add_argument("--refresh", action="store_true", help="re-fetch details already on disk")
    p.add_argument(
        "--delay", type=float, default=1.0, help="min seconds between requests (>= 1; .gov site)"
    )
    p.add_argument("--date", default=date.today().isoformat(), help="snapshot folder name")
    args = p.parse_args()
    if args.delay < 1.0:
        p.error("--delay below 1 second is not allowed")

    flt = SearchFilter(species=None if args.species == "all" else args.species)
    out = ProjectPaths.for_project(PROJECT, Path(__file__)).raw / args.date
    collect(out, flt, args.details, args.delay, args.refresh)


if __name__ == "__main__":
    main()
