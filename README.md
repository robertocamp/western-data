# western-data

Python data analysis on the BLM (Bureau of Land Management), wild horses and the American West,
with small, shareable data snippets (charts and cards) for social media.

The repo is organised as independent "projects", each with its own data source(s) and
analysis/visualisation objectives, on one shared, open-source Python toolset.


Reference data: [reference/hma-codes.md](reference/hma-codes.md) (HMA/HA names and codes).

## repo layout

How do we layout the repo to support multiple "projects"?
How do we layout the repo to support various "projects" each with it's own data source(s) and potentially unique tooling?

**Answer:** a [uv](https://docs.astral.sh/uv/) workspace. Each project is its own Python package
with its own data and dependencies, and all projects share one base toolset and one lockfile.

```
western-data/
├── pyproject.toml          # workspace root: members, shared dev tools (jupyter, ruff, pytest)
├── uv.lock                 # one lockfile for everything
├── packages/
│   └── common/             # blm_common: shared base toolset + helpers
│       └── src/blm_common/ #   http.py (polite rate-limited client), paths.py,
│                           #   units.py (hands <-> inches), viz.py (house chart style/palette)
└── projects/
    └── <project>/          # one per project, e.g. blm_auction
        ├── pyproject.toml  # depends on blm-common + any project-only tools
        ├── README.md       # goal, findings, how to run
        ├── src/<project>/  # client / collect / transform code
        ├── notebooks/      # Jupyter analysis
        ├── data/raw/       # raw pulls (gitignored)
        ├── data/processed/ # tidy Parquet (committed)
        └── tests/          # offline tests with recorded fixtures
```

- **Base toolset** (in `blm-common`): pandas, pyarrow, httpx, pydantic, matplotlib, seaborn, plotly.
  Dev tools: jupyterlab, ruff, pytest.
- **Project-specific tools** go only in that project's `pyproject.toml` (e.g. a mapping project adds geopandas).
- **New project:** copy `projects/blm_auction` as a template, rename the package, and run `uv sync`.
  Then add the package to `[tool.uv.sources]` and the `dev` group in the root `pyproject.toml`.

### Getting started

```bash
brew install uv
uv sync                 # creates .venv with every workspace package
uv run pytest           # offline tests
uv run ruff check .     # lint
uv run jupyter lab
```


## Data formats

Sources come in many formats. Every project reads its source into pandas and writes tidy
Parquet to `data/processed/`.

| Format | Status | Read with | Dependency lives in | Used by |
|---|---|---|---|---|
| JSON (APIs) | supported | `httpx` via `blm_common.http.PoliteClient`, stdlib `json`, `pandas.json_normalize` | `blm-common` | Project 1 (Online Corral API) |
| PDF tables | supported | `pdfplumber` (word boxes). Optional: `pdftotext -layout` from poppler (`brew install poppler`) for eyeballing a layout | the project (`blm_wild_horse_data`) | Project 2 (population estimates) |
| Parquet | supported (house output format) | `pandas` + `pyarrow` | `blm-common` | all projects (`data/processed/`) |
| CSV / TSV | supported, nothing to add | `pandas.read_csv` | `blm-common` (pandas) | — |
| Excel `.xlsx` | add when needed | `pandas.read_excel` + `openpyxl` | the project's `pyproject.toml` | — |
| Excel `.xls` (legacy) | add when needed | `pandas.read_excel` + `xlrd` | the project | — |
| HTML tables | add when needed | `pandas.read_html` + `lxml` | the project | — |
| GIS (Shapefile, GeoJSON, GeoPackage) | add when needed | `geopandas` (+ `pyogrio`) | the project | — (e.g. HMA boundaries) |

- **Adding a parser:** add it to the project that needs it with
  `uv add --package <project> <lib>`. Move it to `blm-common` only once a second project needs it.
- **Downloads** go through `PoliteClient` into the project's `data/raw/`, which is gitignored
  (as are all `*.pdf`, `*.zip` and other archives). Each project has a fetch CLI that can
  download them again.
- **Tests stay offline.** They use small fixtures recorded from the source (JSON responses,
  PDF word boxes) instead of committing the source file.
- **Validate parsed documents** against the totals printed in them, where there are any, as
  `blm-pop-extract` does.

## Project 1:  BLM horse auction


POC: "proof of concept" to determine if we can do some data analysis on the horses (mustangs) available for adoption via the BLM.

Some questions we need to answer:

1. can the BLM auction site (horses) be reached via API?

a. via the browser, we navigate to

https://wildhorsesonline.blm.gov/Animals

b. we then set the left navigation filters to "Species:Horse" 

This will filter the animal list to all available horses, excluding burros (the other animal available for adoption).

Once the horses are filtered from the burros, various other filters can be applied, such as height, gender, age etc.

Are these filters achievable via the API?

c. if there is a public API, can we document what that is and which calls are available?

### Project 1 status: POC done ✅

**Yes on all three counts.** The Online Corral is backed by public, unauthenticated JSON endpoints,
and every filter (species, gender, age, height, color, training, origin, location, price, …) is a
field on `POST /ctxapp/animals/search`. There is no *published* API, so it is documented here from
observation: **[projects/blm_auction/API.md](projects/blm_auction/API.md)**.

Code, how to run it, and the analysis notebook: **[projects/blm_auction](projects/blm_auction/README.md)**.


## Project 2: BLM wild horse & burro population estimates

Every year BLM publishes population estimates (as of March 1) for each Herd Management Area (HMA)
and Herd Area (HA) as a PDF. Project 2 turns that PDF into tidy tables. The 2026 report gives
85,466 wild horses and burros on BLM land against a high AML of 25,592.

Code, the column dictionary and the analysis notebook:
**[projects/blm_wild_horse_data](projects/blm_wild_horse_data/README.md)**.
