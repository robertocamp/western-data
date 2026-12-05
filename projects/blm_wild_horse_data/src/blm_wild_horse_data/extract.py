"""`blm-pop-extract`: population-estimates PDF -> tidy Parquet tables.

Writes to data/processed/:
  hma_<year>.parquet            one row per Herd Management Area
  ha_<year>.parquet             one row per Herd Area not managed for WH&B (+ "outside" rows)
  state_summary_<year>.parquet  one row per state (page 1 + national status page)

Every table carries `report_year` and `as_of`. The run fails if the parsed rows do not add
up to the PDF's own TOTAL rows, page-1 state summary and national totals.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

import pandas as pd
import pdfplumber
from blm_common.paths import ProjectPaths

from blm_wild_horse_data import PROJECT
from blm_wild_horse_data.fetch import raw_pdf
from blm_wild_horse_data.parse import (
    HA_COLUMNS,
    HMA_COLUMNS,
    INT_COLUMNS,
    STATES,
    ParseError,
    StateTables,
    Word,
    group_lines,
    line_text,
    parse_national,
    parse_state_pages,
    parse_state_summary,
    row_record,
)
from blm_wild_horse_data.sources import report

WORD_KEYS = ("text", "x0", "x1", "top", "bottom")


def read_words(pdf_path: Path) -> list[list[Word]]:
    """Word boxes for every page (only the keys the parser needs)."""
    with pdfplumber.open(pdf_path) as pdf:
        return [[{k: w[k] for k in WORD_KEYS} for w in page.extract_words()] for page in pdf.pages]


def classify_pages(pages: list[list[Word]]) -> dict[str, Any]:
    """Split pages into the summary page, state pages and the national page."""
    summary, national, state_pages = None, None, []
    for i, words in enumerate(pages, 1):
        lines = group_lines(words)
        first = line_text(lines[0]) if lines else ""
        if first.startswith("Herd Area and Herd Management Area Statistics"):
            summary = words
        elif re.match(r"WILD HORSE AND BURRO HERD AREAS AND HERD MANAGEMENT AREAS", first):
            national = words
            break  # what follows (a form field list) is not data
        elif summary is not None:
            state_pages.append((i, words))
    if summary is None or national is None or not state_pages:
        raise ParseError("could not find the summary, state and national pages")
    return {"summary": summary, "states": state_pages, "national": national}


def build_tables(pages: list[list[Word]], year: int) -> dict[str, pd.DataFrame]:
    parts = classify_pages(pages)
    tables = parse_state_pages(parts["states"])
    hma = _frame([row_record(r) for t in tables.values() for r in t.hma], HMA_COLUMNS)
    ha = _frame([row_record(r) for t in tables.values() for r in t.ha], HA_COLUMNS)
    summary = pd.DataFrame(parse_state_summary(parts["summary"]))
    national = parse_national(parts["national"])
    status = pd.DataFrame(national["status"])
    states = summary[summary.state != "TOTAL"].merge(status, on="state", how="left")
    states.insert(1, "state_name", states.state.map({v: k.title() for k, v in STATES.items()}))

    validate(tables, hma, ha, summary, national, report(year).known_gaps)

    as_of = pd.Timestamp(report(year).as_of)
    out = {"hma": hma, "ha": ha, "state_summary": states}
    for df in out.values():
        df.insert(0, "report_year", year)
        df.insert(1, "as_of", as_of)
    return out


def _frame(records: list[dict[str, Any]], cols: list[str]) -> pd.DataFrame:
    df = pd.DataFrame.from_records(records)
    for c in df.columns:
        if c in INT_COLUMNS:
            df[c] = df[c].astype("Int64")
        elif c in ("last_inventory", "last_gather"):
            df[c] = pd.to_datetime(df[c])
        elif c.startswith("pct_aml"):
            df[c] = df[c].astype("Float64")
    lead = [
        "state",
        "herd_code",
        "name",
        "name_raw",
        "original_name",
        "name_note",
        "footnotes",
        "acres_flag",
        "formed_from",
        "now_part_of",
        "ha_never_designated",
    ]
    rest = [c for c in df.columns if c not in lead and c not in ("notes", "page")]
    return df[lead + rest + ["notes", "page"]]


# ---------------------------------------------------------------------------
# Validation against the PDF's own totals
# ---------------------------------------------------------------------------


def validate(
    tables: dict[str, StateTables],
    hma: pd.DataFrame,
    ha: pd.DataFrame,
    summary: pd.DataFrame,
    national: dict[str, Any],
    known_gaps: dict[str, tuple[int, str]] | None = None,
) -> None:
    problems: list[str] = []
    gaps = {k: v[0] for k, v in (known_gaps or {}).items()}

    def check(label: str, col: str, got: int, printed: int) -> None:
        if got - printed != gaps.get(f"{label} {col}", 0):
            problems.append(f"{label} {col}: parsed rows give {got:,}, the PDF prints {printed:,}")

    # 1. Each state table sums to its TOTAL row (HMA table first, then HA table).
    for state, t in tables.items():
        if len(t.totals) != 2:
            problems.append(f"{state}: expected 2 TOTAL rows, found {len(t.totals)}")
            continue
        for kind, total in zip(("hma", "ha"), t.totals, strict=True):
            df = hma if kind == "hma" else ha
            sub = df[df.state == state]
            for col, val in row_record(total).items():
                if col in INT_COLUMNS and val is not None and col in sub:
                    check(f"{state} {kind} TOTAL", col, int(sub[col].fillna(0).sum()), val)

    # 2. Per-state sums match the page-1 summary.
    s = summary.set_index("state")
    for state in tables:
        h, a = hma[hma.state == state], ha[ha.state == state]
        checks = {
            "est_horses": h.est_horses.sum() + a.est_horses.sum(),
            "est_burros": h.est_burros.sum() + a.est_burros.sum(),
            "hma_blm_acres": h.hma_blm_acres.sum(),
            "hma_total_acres": h.hma_total_acres.sum(),
            "ha_blm_acres": h.ha_blm_acres.sum() + a.ha_blm_acres.sum(),
            "ha_total_acres": h.ha_total_acres.sum() + a.ha_total_acres.sum(),
            "acres_transferred": h.acres_transferred.sum() + a.acres_transferred.sum(),
            "high_aml": h.horse_aml_high.sum() + h.burro_aml_high.sum(),
        }
        for col, got in checks.items():
            check(f"{state} page 1", col, int(got), int(s.at[state, col]))

    # 3. Page-1 states add up to its TOTAL line, and agree with the national page.
    states = summary[summary.state != "TOTAL"]
    for col in summary.columns.drop("state"):
        check("page 1 TOTAL", col, int(states[col].sum()), int(s.at["TOTAL", col]))
    head = national["headline"]
    for col in ("est_horses", "est_burros", "est_total", "high_aml"):
        if head.get(col) != s.at["TOTAL", col]:
            problems.append(f"national {col}: {head.get(col)} vs page 1 {s.at['TOTAL', col]}")
    for sp in ("horse", "burro"):
        check(
            "national", f"{sp}_high_aml", int(hma[f"{sp}_aml_high"].sum()), head[f"{sp}_high_aml"]
        )

    # 4. HMA / HA counts match the national status table.
    for rec in national["status"]:
        n_hma = int((hma.state == rec["state"]).sum())
        if n_hma != rec["n_hmas"]:
            problems.append(
                f"{rec['state']}: parsed {n_hma} HMAs, national page says {rec['n_hmas']}"
            )
    if len(hma) != head.get("n_hmas"):
        problems.append(f"parsed {len(hma)} HMAs, national page says {head.get('n_hmas')}")
    for df, kind in ((hma, "hma"), (ha, "ha")):
        dup = df.herd_code[df.herd_code.duplicated()]
        if len(dup):
            problems.append(f"duplicate {kind} herd codes: {sorted(dup)}")
        if df.name.eq("").any():
            problems.append(f"{kind} rows without a name: {list(df.herd_code[df.name.eq('')])}")

    if problems:
        raise ParseError("validation failed:\n  " + "\n  ".join(problems))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--year", type=int, default=2026, help="report year (default 2026)")
    p.add_argument("--pdf", type=Path, help="PDF path (default data/raw/<year>/<filename>)")
    args = p.parse_args()

    pdf = args.pdf or raw_pdf(args.year)
    if not pdf.exists():
        raise SystemExit(f"{pdf} not found; run `uv run blm-pop-fetch --year {args.year}` first")
    out = build_tables(read_words(pdf), args.year)
    processed = ProjectPaths.for_project(PROJECT, Path(__file__)).processed
    processed.mkdir(parents=True, exist_ok=True)
    for name, df in out.items():
        path = processed / f"{name}_{args.year}.parquet"
        df.to_parquet(path, index=False)
        print(f"{name:14s} {len(df):4d} rows -> {path}")
    s = out["state_summary"]
    print(
        f"validated: {int(s.est_horses.sum()):,} horses, {int(s.est_burros.sum()):,} burros, "
        f"{int(s.high_aml.sum()):,} high AML across {len(out['hma'])} HMAs"
    )
