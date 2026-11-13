# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Python data analysis on the BLM (Bureau of Land Management), wild mustangs and the American West, organised as independent "projects". It is also used to research and choose a mustang to adopt and train. The top-level `README.ranch-horse.md` and `README.height-anlysis.md` notes, plus `docs/` (training PDFs and images), are reference material, not code. `docs/` is gitignored except `docs/runbook/`, the tracked Markdown horsemanship runbook (layout in `README.runbook-planning.md`; its PDF links point at the untracked `docs/western_horsemanship/` archive).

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

**Adding a project:** copy `projects/blm_auction`, rename the package, then add it to `[tool.uv.sources]` and the `dev` dependency group in the root `pyproject.toml`, and run `uv sync`.

### Project 1: `projects/blm_auction` (BLM Online Corral)

Pipeline: `filters.SearchFilter` (pydantic) → `client.CorralClient` → `collect` (raw JSON snapshot) → `transform` (one tidy row per animal in Parquet) → notebooks.

- The site's JSON API is public but undocumented. `projects/blm_auction/API.md` documents it from observation, and `filters.py` mirrors the site's `getAnimalFilterJson()`. Multi-select fields are pipe-terminated ID lists (e.g. gender `"2|1|"`), and species, color and training use numeric option-set codes.
- Search paging: the server ignores `$top` and returns 9 rows per page, so `iter_search` advances `$skip` by the number of rows actually returned until it reaches `total`.
- `transform.flatten` merges each search row with its optional detail record. Color is parsed from the detail `Title`, state codes are parsed from HMA/facility codes such as `(CA0242)`, and `born_at_facility` is `not Captured`.
- `share`: social media cards (1200×675 PNG + `<name>.caption.txt` + `<name>.alt.txt`) in `projects/blm_auction/data/share/<snapshot date>/` (gitignored). `blm-share` makes the snapshot card; `save_card(fig_or_dataframe, name=, title=, snapshot_date=, alt=, caption=)` makes one from any notebook cell. Usage is in the project README, "Sharing on social media".
- Tests are fully offline. They use recorded fixtures in `tests/fixtures/` and `httpx.MockTransport`. Never add live calls to tests.

## Rules for the Online Corral

- **Read-only.** Never call bid, adopt, purchase, favorite, saved-search or question endpoints.
- **At most 1 request per second.** `blm-collect` refuses `--delay < 1`.
