# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Python data analysis on the BLM (Bureau of Land Management), wild mustangs and the American West, organised as independent "projects", with output aimed at shareable social media data snippets. It was split out of `blm-mustang` (github.com/robertocamp/blm-mustang), which now holds only the adoption and horsemanship notes; do not add horsemanship material here. `reference/` holds lookup data in Markdown (e.g. `hma-codes.md`).

## Commands

All commands run from the repo root with [uv](https://docs.astral.sh/uv/) (Python >= 3.13):

```bash
uv sync                                   # create .venv with every workspace package
uv run pytest                             # all tests (offline)
uv run pytest projects/blm_auction/tests/test_auction.py::test_build_frame   # single test
uv run ruff check .                       # lint (ruff format for formatting)
uv run jupyter lab

uv run blm-collect --details              # Project 1: snapshot Online Corral -> data/raw/<date>/ (~7 min)
uv run blm-transform [--date YYYY-MM-DD]  # raw snapshot -> data/processed/horses_<date>.parquet
uv run blm-share [--date YYYY-MM-DD]      # "Snapshot at a glance" card -> data/share/<date>/snapshot.{png,caption.txt,alt.txt}

uv run blm-pop-fetch [--year 2026]        # Project 2: population-estimates PDF -> data/raw/<year>/ (gitignored)
uv run blm-pop-extract [--year 2026]      # PDF -> data/processed/{hma,ha,state_summary}_<year>.parquet (validated)
```

pytest uses `--import-mode=importlib` and `testpaths = ["packages", "projects"]`. Ruff: line length 100, rules E/F/I/UP/B/SIM; `docs`, `assets` and `videos` are excluded.

## Architecture

A **uv workspace** with one lockfile (`uv.lock`) and members `packages/*` and `projects/*`:

- `packages/common` (`blm_common`): the shared base toolset (pandas, pyarrow, httpx, pydantic, matplotlib, seaborn, plotly) plus helpers that every project should use:
  - `http.PoliteClient`: the HTTP client for any public/.gov source. It enforces a minimum interval between requests, retries 429 and 5xx responses with backoff, and sends an honest generic User-Agent.
  - `paths.ProjectPaths.for_project(name)`: resolves `projects/<name>/data/{raw,processed}` by walking up to `.git`.
  - `units`: horse heights are **hands.inches, not decimal**. 15.2 means 15 hands plus 2 inches (62 in), and the digit after the point can only be 0 to 3. Use `hands_to_inches` / `inches_to_hands` for any height arithmetic or binning.
  - `viz`: house chart style (`use_style()`), the `SERIES` palette and `SEQUENTIAL` colormap, and bar-label helpers.
- `projects/<name>`: one package per project, with its own `pyproject.toml` (project-only deps go here, not in common), `src/`, `notebooks/`, `data/raw/` (gitignored), `data/processed/` (Parquet, committed) and `tests/`.

**Data formats** (full table in the README, "Data formats"):
- **In use today:**
  - JSON, through `PoliteClient`;
  - PDF tables, through `pdfplumber`, a dependency of `blm_wild_horse_data` only;
  - CSV, through pandas, with nothing to install;
  - Parquet, the output format for `data/processed/`.
- **Not installed yet:** Excel (`openpyxl` / `xlrd`) and GIS (`geopandas`). Add them to the project that needs them (`uv add --package <project> <lib>`), not to `blm-common`.
- **Raw sources** stay gitignored in `data/raw/`, and a fetch CLI downloads them again. Tests use small recorded fixtures, never the source file or a live call.

**Adding a project:** copy `projects/blm_auction`, rename the package, then add it to `[tool.uv.sources]` and the `dev` dependency group in the root `pyproject.toml`, and run `uv sync`.

### Project 1: `projects/blm_auction` (BLM Online Corral)

Pipeline: `filters.SearchFilter` (pydantic) → `client.CorralClient` → `collect` (raw JSON snapshot) → `transform` (one tidy row per animal in Parquet) → notebooks.

- The site's JSON API is public but undocumented. `projects/blm_auction/API.md` documents it from observation, and `filters.py` mirrors the site's `getAnimalFilterJson()`. Multi-select fields are pipe-terminated ID lists (e.g. gender `"2|1|"`), and species, color and training use numeric option-set codes.
- Search paging: the server ignores `$top` and returns 9 rows per page, so `iter_search` advances `$skip` by the number of rows actually returned until it reaches `total`.
- `transform.flatten` merges each search row with its optional detail record. Color is parsed from the detail `Title`, state codes are parsed from HMA/facility codes such as `(CA0242)`, and `born_at_facility` is `not Captured`.
- `share`: social media cards (1200×675 PNG + `<name>.caption.txt` + `<name>.alt.txt`) in `projects/blm_auction/data/share/<snapshot date>/` (gitignored). `blm-share` makes the snapshot card; `save_card(fig_or_dataframe, name=, title=, snapshot_date=, alt=, caption=)` makes one from any notebook cell. Usage is in the project README, "Sharing on social media".
- Tests are fully offline. They use recorded fixtures in `tests/fixtures/` and `httpx.MockTransport`. Never add live calls to tests.

### Project 2: `projects/blm_wild_horse_data` (BLM population estimates)

Source: BLM's yearly "Herd Area and Herd Management Area Statistics" PDF (estimates as of March 1). `sources.REPORTS` holds one `Report` per year: URL, as-of date, file name and `known_gaps`. Pipeline: `fetch` (PDF → `data/raw/<year>/`) → `parse` (pure functions over pdfplumber word boxes) → `extract` (Parquet + validation) → notebooks.

- **Columns come from the header, not fixed positions.** The phrases on the bottom header line (`… AREA NAME  Herd Code …`) are the columns, widened by the labels above them. An HMA table has exactly 16 columns and an HA table 7, otherwise parsing raises. Values go to the column they overlap. Lines without a herd code (wrapped names, `Never`/`designated`) attach to the next row (else the previous one). Continuation pages reuse the previous page's columns.
- **`extract.validate` must pass.** Parsed rows must equal every state's `TOTAL` rows, page 1, the national page and the HMA counts. When the PDF itself is inconsistent, record the exact gap in `Report.known_gaps`; never loosen the check.
- **Tests are offline.** They run on word boxes recorded from the PDF (`tests/fixtures/words_p*.json`). `test_full_report` runs only when the gitignored PDF is on disk.

## Rules for the Online Corral

- **Read-only.** Never call bid, adopt, purchase, favorite, saved-search or question endpoints.
- **At most 1 request per second.** `blm-collect` refuses `--delay < 1`.
