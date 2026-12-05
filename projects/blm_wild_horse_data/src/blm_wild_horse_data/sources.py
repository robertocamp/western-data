"""Where each year's population-estimates report comes from.

BLM publishes "Herd Area and Herd Management Area Statistics" (population estimates as of
March 1) once a year on its Wild Horse and Burro "Program Data" page. To add a year, add a
`Report` here, run `blm-pop-fetch --year <year>` and `blm-pop-extract --year <year>`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

PROGRAM_DATA_PAGE = (
    "https://www.blm.gov/programs/wild-horse-and-burro/about-the-program/program-data"
)

BLM_FILES = "https://www.blm.gov/sites/default/files"

# Earlier reports linked from PROGRAM_DATA_PAGE ("Historical Data" table, "HAs and HMAs Data").
# Not parsed yet: layouts differ year to year, so each needs a Report entry plus a check
# that blm-pop-extract still reconciles against that year's TOTAL rows.
HISTORICAL_URLS = {
    2025: f"{BLM_FILES}/docs/2025-03/2025_Wild_Horse_and_Burro_Population_Estimates.pdf",
    2024: f"{BLM_FILES}/docs/2024-03/2024_HMA-HA_PopStats_2-29-2024_COMBINED_Clean_FINAL_web.pdf",
    2023: f"{BLM_FILES}/docs/2023-04/2023_HMA-HA_PopStats_4-3-2023_Final.pdf",
    2022: f"{BLM_FILES}/docs/2022-04/2022_HAHMA_Stats_4.12.2022.pdf",
    2021: f"{BLM_FILES}/docs/2021-06/wildhorse_2021PopulationEstaimtes.pdf",
    2020: "https://www.blm.gov/sites/blm.gov/files/wildhorse_2020_HAHMA_Stats_508.pdf",
}


@dataclass(frozen=True)
class Report:
    year: int
    as_of: date
    filename: str
    url: str | None  # None: not confirmed yet; pass --url to blm-pop-fetch
    # Places where the PDF's own TOTAL rows / page-1 summary disagree with its rows, keyed
    # by the check that reports them ("<state> <ha|hma> TOTAL <column>" or "<state> page 1
    # <column>"): (parsed rows minus printed total, explanation). The gap must match exactly.
    known_gaps: dict[str, tuple[int, str]] = field(default_factory=dict)


REPORTS: dict[int, Report] = {
    2026: Report(
        year=2026,
        as_of=date(2026, 3, 1),
        filename="2026-Wild-Horse-and-Burro-Population-Estimates.pdf",
        url=f"{BLM_FILES}/docs/2026-03/2026-Wild-Horse-and-Burro-Population-Estimates.pdf",
        known_gaps={
            key: (
                98_252,
                "Willow Creek HA (NV0699, 98,252 BLM acres) is left out of NV's HA BLM-acres "
                "TOTAL and page 1; its 99,246 total acres are counted.",
            )
            for key in ("NV ha TOTAL ha_blm_acres", "NV page 1 ha_blm_acres")
        },
    ),
}


def report(year: int) -> Report:
    try:
        return REPORTS[year]
    except KeyError:
        raise SystemExit(f"no report configured for {year}; add it to sources.REPORTS") from None
