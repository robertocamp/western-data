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
