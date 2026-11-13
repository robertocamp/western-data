"""Social media cards: 1200x675 PNG + caption + alt text, ready to post by hand.

Two ways to make one (see projects/blm_auction/README.md, "Sharing on social media"):

  blm-share                 the "Snapshot at a glance" card, from the command line
  save_card(obj, name=...)  any notebook cell: a matplotlib Figure or a DataFrame/Series

Every card is written to projects/blm_auction/data/share/<snapshot date>/ as
  <name>.png          1200x675 image (16:9, shown uncropped in X and Facebook feeds)
  <name>.caption.txt  post text, at most 280 characters (the X limit)
  <name>.alt.txt      alt text for the image
"""

from __future__ import annotations

import argparse
import io
import re
from pathlib import Path

import matplotlib
import matplotlib.image as mpimg
import matplotlib.pyplot as plt
import pandas as pd
from blm_common import viz
from blm_common.paths import ProjectPaths
from blm_common.units import inches_to_hands

PROJECT = "blm_auction"
CARD_SIZE = (12, 6.75)  # inches at 100 dpi -> 1200x675 px
CARD_DPI = 100
X_LIMIT = 280
HASHTAGS = "#mustang #wildhorses #BLM"
SOURCE = (
    "Source: BLM Wild Horse & Burro Online Corral (wildhorsesonline.blm.gov). "
    "Independent analysis, not affiliated with the BLM."
)


def share_dir(snapshot_date: str) -> Path:
    """Where cards for a snapshot are written: projects/blm_auction/data/share/<date>/."""
    return ProjectPaths.for_project(PROJECT, Path(__file__)).root / "data" / "share" / snapshot_date


# --------------------------------------------------------------------------- card frame


def _card(title: str, subtitle: str) -> plt.Figure:
    """Blank 1200x675 card with title, subtitle and source footer."""
    viz.use_style()
    fig = plt.figure(figsize=CARD_SIZE, dpi=CARD_DPI)
    fig.patch.set_facecolor(viz.SURFACE)
    fig.text(0.05, 0.88, title, fontsize=26, fontweight="bold", color=viz.TEXT, va="center")
    fig.text(0.05, 0.80, subtitle, fontsize=15, color=viz.TEXT_SECONDARY, va="center")
    fig.text(0.05, 0.06, SOURCE, fontsize=11, color=viz.TEXT_SECONDARY, va="center")
    return fig


# Content area between the subtitle and the footer, in figure coordinates.
BODY = (0.05, 0.12, 0.90, 0.64)  # left, bottom, width, height


def _save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=CARD_DPI, facecolor=viz.SURFACE)
    plt.close(fig)
    return path


def _check_caption(text: str) -> str:
    if len(text) > X_LIMIT:
        raise ValueError(f"caption is {len(text)} chars, over the {X_LIMIT} limit")
    return text


# --------------------------------------------------------------------------- any cell


def _figure_body(fig: plt.Figure, src: plt.Figure) -> None:
    """Draw an existing chart into the card body, keeping its aspect ratio."""
    buf = io.BytesIO()
    src.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor=viz.SURFACE)
    buf.seek(0)
    ax = fig.add_axes(BODY)
    ax.imshow(mpimg.imread(buf), interpolation="lanczos")
    ax.set_axis_off()


def _table_body(fig: plt.Figure, data: pd.DataFrame | pd.Series) -> None:
    """Draw a DataFrame/Series as a plain table in the card body."""
    frame = data.to_frame() if isinstance(data, pd.Series) else data
    frame = frame.map(lambda v: f"{v:g}" if isinstance(v, float) else v)
    # Row labels become the first column so they get a proper, measured width.
    frame = frame.reset_index().rename(columns={"index": ""}).astype(str)
    ax = fig.add_axes(BODY)
    ax.set_axis_off()
    rows = len(frame) + 1  # + header
    height = min(1.0, rows * 0.11)  # ~0.11 of the body per row, top-aligned
    table = ax.table(
        cellText=frame.values,
        colLabels=[str(c) for c in frame.columns],
        cellLoc="right",
        bbox=(0, 1 - height, 1, height),
    )
    table.auto_set_font_size(False)
    table.set_fontsize(15 if rows <= 10 else 11)
    # Column widths in proportion to the longest text in each column.
    widths = [max(6, len(str(col)), frame[col].str.len().max()) for col in frame.columns]
    for (r, c), cell in table.get_celld().items():
        cell.set_width(widths[c] / sum(widths))
        cell.set_edgecolor(viz.GRID)
        cell.set_facecolor(viz.SURFACE if r == 0 else "white")
        if c == 0:
            cell.set_text_props(ha="left")
            cell.PAD = 0.03
        if r == 0 or c == 0:
            cell.set_text_props(fontweight="bold", color=viz.TEXT)


def save_card(
    obj: plt.Figure | pd.DataFrame | pd.Series,
    *,
    name: str,
    title: str,
    snapshot_date: str,
    alt: str,
    caption: str | None = None,
    out_dir: Path | None = None,
) -> Path:
    """Save any notebook cell's output as a social media card.

    obj            a matplotlib Figure (keep `fig` from `fig, ax = plt.subplots(...)`)
                   or a pandas DataFrame/Series (a table cell)
    name           file stem, e.g. "height-distribution" -> height-distribution.png
    title          headline printed on the card
    snapshot_date  e.g. "2026-11-08"; also the output folder name
    alt            alt text for the image: describe what the chart shows, with key numbers
    caption        post text (<= 280 chars); default is the title plus hashtags

    Returns the PNG path. Caption and alt text go next to it as
    <name>.caption.txt and <name>.alt.txt.
    """
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ValueError(f"name must be lowercase letters, digits, - or _: {name!r}")
    out = out_dir or share_dir(snapshot_date)
    fig = _card(title, f"BLM Online Corral snapshot of {snapshot_date}")
    if isinstance(obj, (pd.DataFrame, pd.Series)):
        _table_body(fig, obj)
    elif isinstance(obj, plt.Figure):
        _figure_body(fig, obj)
    else:
        raise TypeError(f"expected a matplotlib Figure, DataFrame or Series, got {type(obj)}")
    text = _check_caption(caption or f"{title} (BLM Online Corral, {snapshot_date})\n\n{HASHTAGS}")
    png = _save(fig, out / f"{name}.png")
    (out / f"{name}.caption.txt").write_text(text + "\n")
    (out / f"{name}.alt.txt").write_text(alt + "\n")
    return png


# --------------------------------------------------------------------------- snapshot card


def snapshot_summary(df: pd.DataFrame) -> pd.Series:
    """The "Snapshot at a glance" numbers, shared by the notebook and the card."""
    return pd.Series(
        {
            "Horses listed": len(df),
            "Born at a BLM facility": int(df["born_at_facility"].sum()),
            "Captured on the range": int((df["born_at_facility"] == False).sum()),  # noqa: E712
            "Median age (yrs)": df["age"].median(),
            "Median height": inches_to_hands(df["height_in"].median()),
            "Mares": int((df["sex"] == "Female").sum()),
            "Geldings": int((df["sex"] == "Gelding").sum()),
        },
        name="value",
    )


def _fmt_age(v) -> str:
    return f"{float(v):g}"


def render_card(summary: pd.Series, snapshot_date: str, path: Path) -> Path:
    """Draw the snapshot summary as stat tiles on a 1200x675 card and save it as PNG."""
    fig = _card(
        "BLM Online Corral: wild horses available to adopt", f"Snapshot of {snapshot_date}"
    )
    tiles = [
        # (value, label, accent color)
        (summary["Horses listed"], "Horses listed", viz.TEXT),
        (summary["Born at a BLM facility"], "Born at a BLM facility", viz.SERIES[1]),
        (summary["Captured on the range"], "Captured on the range", viz.SERIES[2]),
        (_fmt_age(summary["Median age (yrs)"]), "Median age (years)", viz.TEXT),
        (f"{summary['Median height']}h", "Median height (hands)", viz.TEXT),
        (summary["Mares"], "Mares", viz.SERIES[4]),
        (summary["Geldings"], "Geldings", viz.SERIES[0]),
    ]
    for row, y in zip([tiles[:4], tiles[4:]], [0.56, 0.24], strict=True):
        for i, (value, label, color) in enumerate(row):
            ax = fig.add_axes((0.05 + i * 0.235, y - 0.06, 0.21, 0.26))
            ax.set_axis_off()
            tile = {"transform": ax.transAxes}
            ax.add_patch(plt.Rectangle((0, 0), 1, 1, facecolor="white", edgecolor=viz.GRID,
                                       linewidth=1.5, **tile))  # fmt: skip
            ax.add_patch(plt.Rectangle((0, 0), 0.025, 1, facecolor=color, edgecolor="none",
                                       **tile))  # fmt: skip
            ax.text(0.1, 0.6, str(value), fontsize=40, fontweight="bold", color=viz.TEXT,
                    va="center", **tile)  # fmt: skip
            ax.text(0.1, 0.22, label, fontsize=13, color=viz.TEXT_SECONDARY, va="center",
                    **tile)  # fmt: skip
    return _save(fig, path)


def caption(summary: pd.Series, snapshot_date: str) -> str:
    """Post text for the snapshot card, at most 280 characters."""
    return _check_caption(
        f"{summary['Horses listed']} wild horses are up for adoption on the BLM Online Corral "
        f"({snapshot_date}): {summary['Mares']} mares and {summary['Geldings']} geldings. "
        f"{summary['Born at a BLM facility']} were born at a BLM facility, "
        f"{summary['Captured on the range']} captured on the range. "
        f"Median age {_fmt_age(summary['Median age (yrs)'])} yrs, "
        f"median height {summary['Median height']}h.\n\n{HASHTAGS}"
    )


def alt_text(summary: pd.Series, snapshot_date: str) -> str:
    """Alt text that states every value shown on the snapshot card."""
    return (
        f"Summary card of the BLM Wild Horse and Burro Online Corral snapshot of "
        f"{snapshot_date}. Horses listed: {summary['Horses listed']}. "
        f"Born at a BLM facility: {summary['Born at a BLM facility']}. "
        f"Captured on the range: {summary['Captured on the range']}. "
        f"Median age: {_fmt_age(summary['Median age (yrs)'])} years. "
        f"Median height: {summary['Median height']} hands. "
        f"Mares: {summary['Mares']}. Geldings: {summary['Geldings']}."
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--date", help="processed snapshot date YYYY-MM-DD (default: latest)")
    args = p.parse_args()
    matplotlib.use("Agg")  # files only, no window

    paths = ProjectPaths.for_project(PROJECT, Path(__file__))
    if args.date:
        parquet = paths.processed / f"horses_{args.date}.parquet"
    else:
        found = sorted(paths.processed.glob("horses_*.parquet"))
        if not found:
            raise SystemExit(f"no processed snapshots in {paths.processed}")
        parquet = found[-1]
    date = parquet.stem.removeprefix("horses_")

    summary = snapshot_summary(pd.read_parquet(parquet))
    out = share_dir(date)
    png = render_card(summary, date, out / "snapshot.png")
    (out / "snapshot.caption.txt").write_text(caption(summary, date) + "\n")
    (out / "snapshot.alt.txt").write_text(alt_text(summary, date) + "\n")
    print(f"{png}\n{out / 'snapshot.caption.txt'}\n{out / 'snapshot.alt.txt'}")


if __name__ == "__main__":
    main()
