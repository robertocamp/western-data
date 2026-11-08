"""Shared chart style for every project (matplotlib/seaborn + plotly).

Palette = the validated reference palette (CVD-checked categorical order).
Rules: assign categorical colors in SERIES order, never cycled past 8; color
follows the entity, not its rank; sequential = one hue light->dark; one y-axis.
"""

from __future__ import annotations

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

SURFACE = "#fcfcfb"
TEXT = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
GRID = "#e4e3df"
NEUTRAL = "#b9b8b3"  # de-emphasised / "Other"

# Categorical slots, fixed order (light mode).
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]

# Sequential blue ramp (100 -> 700).
BLUE_RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
SEQUENTIAL = LinearSegmentedColormap.from_list("blm_blue", BLUE_RAMP)


def use_style() -> None:
    """Apply the house matplotlib style: thin marks, recessive axes and grid."""
    mpl.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "savefig.facecolor": SURFACE,
            "figure.dpi": 110,
            "figure.figsize": (8, 4),
            "font.size": 10,
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT_SECONDARY,
            "axes.titlecolor": TEXT,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.titlepad": 12,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "axes.axisbelow": True,
            "axes.prop_cycle": mpl.cycler(color=SERIES),
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "xtick.color": TEXT_SECONDARY,
            "ytick.color": TEXT_SECONDARY,
            "xtick.major.size": 0,
            "ytick.major.size": 0,
            "legend.frameon": False,
            "legend.labelcolor": TEXT_SECONDARY,
            "lines.linewidth": 2,
            "patch.edgecolor": SURFACE,  # 2px surface gap between adjacent fills
            "patch.linewidth": 1.5,
        }
    )


def label_bars(ax: plt.Axes, bars, fmt: str = "{:.0f}", every: int = 1) -> None:
    """Selective direct labels on vertical bars: value above every `every`-th bar."""
    for i, b in enumerate(bars):
        if b.get_height() and not i % every:
            ax.annotate(fmt.format(b.get_height()), (b.get_x() + b.get_width() / 2, b.get_height()),
                        ha="center", va="bottom", xytext=(0, 2), textcoords="offset points",
                        color=TEXT_SECONDARY, fontsize=8)  # fmt: skip


def label_hbars(ax: plt.Axes, bars, fmt: str = "{:.0f}") -> None:
    """Value labels at the end of horizontal bars."""
    for b in bars:
        ax.annotate(fmt.format(b.get_width()), (b.get_width(), b.get_y() + b.get_height() / 2),
                    ha="left", va="center", xytext=(3, 0), textcoords="offset points",
                    color=TEXT_SECONDARY, fontsize=8)  # fmt: skip
