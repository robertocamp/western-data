# Project 2: BLM wild horse & burro population estimates

Tidy tables built from BLM's yearly **Herd Area and Herd Management Area Statistics**. This
19-page PDF gives population estimates "as of March 1" for every Herd Management Area (HMA)
and Herd Area (HA). BLM links it from its
[Wild Horse and Burro program data page](https://www.blm.gov/programs/wild-horse-and-burro/about-the-program/program-data).

2026 at a glance: **61,523 horses + 23,943 burros = 85,466**, against a high AML of 25,592
(3.3x). Nevada holds half of them.

## Layout

```
src/blm_wild_horse_data/
  sources.py   one Report per year: URL, as-of date, file name, known gaps in the PDF's totals
  fetch.py     `blm-pop-fetch` CLI: download the PDF -> data/raw/<year>/ (PoliteClient)
  parse.py     pure functions over pdfplumber word boxes: table columns, rows, cell values
  extract.py   `blm-pop-extract` CLI: PDF -> data/processed/*_<year>.parquet + validation
notebooks/01_population_estimates.ipynb   first analysis and charts
tests/                                    offline tests on word boxes recorded from the PDF
```

## Run

From the repo root:

```bash
uv run blm-pop-fetch --year 2026     # -> data/raw/2026/2026-Wild-Horse-and-Burro-Population-Estimates.pdf
uv run blm-pop-extract --year 2026   # -> data/processed/{hma,ha,state_summary}_2026.parquet
uv run jupyter lab projects/blm_wild_horse_data/notebooks/
```

The PDF is gitignored (like every `*.pdf`). The Parquet output is committed.

## Tables

Every table has `report_year` and `as_of`.

**`hma_<year>.parquet`**: one row per HMA (175 in 2026).

| column | meaning |
|---|---|
| `state`, `herd_code` | e.g. `NV`, `NV0306` |
| `name`, `name_raw` | cleaned name; the name exactly as printed |
| `original_name`, `name_note` | from `(original name …)`; other notes such as `(originally part of Lander)` |
| `footnotes` | footnote numbers on the name (see the footnotes on each state page) |
| `acres_flag` | `*` / `**` / `***`: only BLM acres displayed (managed by USFS / by BLM / not managed) |
| `formed_from`, `now_part_of` | herd codes from `(from …)` and `(in …)` / `(into …)` |
| `ha_blm_acres`, `ha_total_acres`, `acres_transferred` | Herd Area acres (0 for HMAs created from other HAs) |
| `hma_blm_acres`, `hma_total_acres` | HMA acres |
| `horse_aml_low`, `horse_aml_high`, `burro_aml_low`, `burro_aml_high` | Appropriate Management Level range |
| `est_horses`, `est_burros` | estimated population on March 1 |
| `pct_aml_horse`, `pct_aml_burro` | `% of AML` as printed: population / high AML, only when above high AML |
| `aml_label_*` | the PDF's own label: `above` (a % was printed), `below`, `within` |
| `aml_status_*` | derived from the numbers: `below` / `within` (inclusive) / `above` / `no_aml` (AML 0, none counted) |
| `last_inventory`, `last_gather` | first day of the month (gather = 10 or more animals removed in that fiscal year) |
| `year_at_aml` | the last year the HMA was at AML |
| `ha_never_designated`, `notes` | free text found in cells (`Never designated`, `n/a`, …) |
| `page` | PDF page the row came from |

**`ha_<year>.parquet`**: Herd Areas *not* managed for wild horses and burros, plus one
"outside of herd areas" row per state (`XX000Z`). Same columns where they apply.

**`state_summary_<year>.parquet`**: page 1 per state (acres, `est_horses`, `est_burros`,
`est_total`, `high_aml`) plus `n_hmas`, `n_has` and `n_hmas_at_aml` from the national page.

## How the PDF is parsed, and how we know it's right

The PDF is an Excel export with no ruling lines, column widths differ from state to state, and
many cells are blank, so fixed column positions won't work. Instead (`parse.py`):

1. Word boxes from pdfplumber are grouped into lines.
2. Each table's columns come from its bottom header line (`… AREA NAME  Herd Code …`). Each
   column's x-span is widened by the header labels above it. An HMA table must have exactly 16
   columns and an HA table 7.
3. A row is a line with a herd code. Each value goes to the column it overlaps. Lines without
   a code are attached to the next row (else the previous one): a name that wraps,
   `Never` / `designated`, or `Below Low AML` printed a pixel off its row.
4. Tables that run onto the next page reuse the previous page's columns.

`blm-pop-extract` **fails** unless the parsed rows match the PDF's own totals:
- every state's HMA and HA `TOTAL` rows;
- the page-1 state summary;
- the national totals;
- the HMA count per state.

**Known gap in the 2026 PDF:** BLM leaves Willow Creek HA (NV0699, 98,252 BLM acres) out of
Nevada's HA BLM-acres TOTAL and out of page 1. The row is kept as printed, and
`sources.Report.known_gaps` records the exact difference.

## Adding another year

`sources.HISTORICAL_URLS` lists the 2020–2025 reports. To add a year:
1. Add a `Report` to `sources.REPORTS`.
2. Run `blm-pop-fetch --year Y` and then `blm-pop-extract --year Y`.

Older layouts may differ. If they do, the validation step will say where.
