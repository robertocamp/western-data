"""Flatten a raw snapshot into one tidy table and write Parquet.

    uv run blm-transform                    # latest snapshot in data/raw/
    uv run blm-transform --date 2026-11-08

Output: data/processed/horses_<date>.parquet (one row per animal).
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
from blm_common.paths import ProjectPaths
from blm_common.units import hands_to_inches

from . import PROJECT
from .client import animal_url

_SEX_WORDS = r"(?:FEMALE|MALE|GELDING|STALLION|MARE|FILLY|COLT|FOAL|JENNY|JACK)"
_TITLE_RE = re.compile(
    rf"^\s*\d+\s+(?:YEARS?|MONTHS?)\s+OLD\s+(?P<color>.+?)\s+{_SEX_WORDS}\b", re.IGNORECASE
)
_CODE_RE = re.compile(r"\(([A-Z]{2})[A-Z]*\d+\)")  # "(CA0242)" or "(IDF52)" -> state "CA"/"ID"


def color_from_title(title: str | None) -> str | None:
    """'8 YEAR OLD SORREL FEMALE HORSE (0278)' -> 'Sorrel'."""
    if not title:
        return None
    m = _TITLE_RE.match(title)
    if not m:
        return None
    color = m.group("color").title()
    return _COLOR_FIXES.get(color, color)


# Titles run some two-word colors together ("ROANRED").
_COLOR_FIXES = {"Roanred": "Roan Red", "Roanblue": "Roan Blue", "Roanstrawberry": "Roan Strawberry"}


def state_from_code(text: str | None) -> str | None:
    """'Twin Peaks (CA0242) HMA' -> 'CA'; 'BLM (IDF52) Bruneau ...' -> 'ID'."""
    if not text:
        return None
    m = _CODE_RE.search(text)
    return m.group(1) if m else None


# "Muskrat Basin (WY0027) HMA - HMA (WY)" -> hma "Muskrat Basin (WY0027)", area_type "HMA".
# Most areas are HMAs; a few are Herd Areas (HA) or Wild Horse & Burro Territories (WHBT).
_AREA_RE = re.compile(r"^\s*(?P<hma>.+?\([A-Z]{2}\d{4}\))\s+(?P<area_type>HMA|HA|WHBT)\b")

BORN_AT_FACILITY = "Born at Facility"


def hma_from_capture_area(text: str | None) -> tuple[str | None, str | None]:
    """'Muskrat Basin (WY0027) HMA - HMA (WY)' -> ('Muskrat Basin (WY0027)', 'HMA')."""
    m = _AREA_RE.match(text or "")
    return (m.group("hma"), m.group("area_type")) if m else (None, None)


def hma_group(hma: str | None, born_at_facility: bool | None) -> str | None:
    """Analysis grouping: the HMA for range-captured horses, one shared tag for facility-born.

    Facility-born horses still list their dam's capture area, which we keep in `hma`, but for
    grouping they all count as BORN_AT_FACILITY.
    """
    return BORN_AT_FACILITY if born_at_facility else hma


def _price(text: str | None) -> float | None:
    if not text:
        return None
    try:
        return float(text.replace("$", "").replace(",", ""))
    except ValueError:
        return None


def flatten(row: dict[str, Any], detail: dict[str, Any] | None, snapshot: str) -> dict[str, Any]:
    d = detail or {}
    captured = d.get("Captured")
    height = d.get("Height")
    born_at_facility = (not captured) if captured is not None else None
    hma, area_type = hma_from_capture_area(d.get("CaptureArea"))
    return {
        "snapshot_date": snapshot,
        "freezemark": row["Freezemark"],
        "necktag": row.get("NecktagNumber"),
        "species": row.get("Species"),
        "sex": row.get("Sex"),
        "age": row.get("Age"),
        "height_hands": f"{float(height):.1f}" if height is not None else None,
        "height_in": hands_to_inches(height),
        "color": color_from_title(d.get("Title")),
        "training": d.get("Training"),
        "born_at_facility": born_at_facility,
        "birth_location": d.get("BirthLocation"),
        "birth_date": d.get("BirthDate"),
        "capture_area": d.get("CaptureArea"),
        "hma": hma,
        "area_type": area_type,
        "hma_group": hma_group(hma, born_at_facility),
        "capture_date": d.get("CaptureDate"),
        "herd_origin": d.get("HerdOrigin"),
        "herd_state": state_from_code(d.get("HerdOrigin") or d.get("CaptureArea")),
        "current_location": d.get("CurrentLocation"),
        "current_state": state_from_code(d.get("CurrentLocation")),
        "listing_type": d.get("ListingType"),
        "listing_status": d.get("ListingTypeDescription"),
        "disposition": d.get("Disposition") or row.get("Disposition"),
        "starting_price": _price(d.get("StartingPrice")),
        "current_price": row.get("CurrentPriceValue"),
        "bids": row.get("NumberOfBids"),
        "start_date": d.get("StartDate"),
        "end_date": d.get("EndDate"),
        "eligible_for_adoption": row.get("IsEligibleForAdoption"),
        "url": animal_url(row["Freezemark"]),
    }


_DATE_COLS = ["birth_date", "capture_date", "start_date", "end_date"]


def build_frame(snapshot_dir: Path) -> pd.DataFrame:
    search = json.loads((snapshot_dir / "search.json").read_text())
    details_dir = snapshot_dir / "details"
    records = []
    for row in search["rows"]:
        f = details_dir / f"{row['Freezemark']}.json"
        detail = json.loads(f.read_text()) if f.exists() else None
        records.append(flatten(row, detail, snapshot_dir.name))
    df = pd.DataFrame.from_records(records)
    for c in _DATE_COLS:
        df[c] = pd.to_datetime(df[c], errors="coerce", format="mixed")
    df["snapshot_date"] = pd.to_datetime(df["snapshot_date"])
    for c in ["sex", "species", "color", "training", "listing_type", "listing_status",
              "disposition", "herd_state", "current_state", "current_location",
              "hma", "area_type", "hma_group"]:  # fmt: skip
        df[c] = df[c].astype("category")
    return df


def latest_snapshot(raw: Path) -> Path:
    dirs = sorted(p for p in raw.iterdir() if p.is_dir() and (p / "search.json").exists())
    if not dirs:
        raise SystemExit(f"no snapshots in {raw}; run `uv run blm-collect --details` first")
    return dirs[-1]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--date", help="snapshot folder name (default: latest)")
    args = p.parse_args()

    paths = ProjectPaths.for_project(PROJECT, Path(__file__))
    snap = paths.raw / args.date if args.date else latest_snapshot(paths.raw)
    df = build_frame(snap)
    paths.processed.mkdir(parents=True, exist_ok=True)
    out = paths.processed / f"horses_{snap.name}.parquet"
    df.to_parquet(out, index=False)
    with_detail = int(df["height_in"].notna().sum())
    print(f"{len(df)} rows ({with_detail} with detail records) -> {out}")


if __name__ == "__main__":
    main()
