# Project 1: BLM horse auction (Online Corral)

POC to find out whether we can analyse the mustangs offered for adoption and sale on the
[BLM Wild Horse & Burro Online Corral](https://wildhorsesonline.blm.gov/Animals).

## Answer

**Yes.** The site is backed by public, unauthenticated JSON endpoints, and every left-nav filter
(species, gender, age, height, color, training, origin, location, …) can be used through them.
The API is internal and undocumented, so [`API.md`](API.md) documents it from observation.

## Layout

```
src/blm_auction/
  filters.py    SearchFilter -> form body (value codes for species, gender, color, training, sort)
  client.py     CorralClient: get_filters(), search()/iter_search() with paging, get_animal()
  collect.py    `blm-collect` CLI: raw snapshot -> data/raw/<date>/
  transform.py  `blm-transform` CLI: raw -> data/processed/horses_<date>.parquet
notebooks/01_poc_exploration.ipynb   first analysis and charts
tests/                               offline tests against recorded fixtures
```

## Run

From the repo root:

```bash
uv run blm-collect --details     # all horses + full records, ~7 min at 1 req/s
uv run blm-transform             # -> data/processed/horses_<date>.parquet
uv run jupyter lab projects/blm_auction/notebooks/
```

Ad-hoc queries:

```python
from blm_auction.client import CorralClient
from blm_auction.filters import SearchFilter

with CorralClient() as c:
    geldings = c.search(SearchFilter(species="horse", gender=["gelding"], height=("15", "15.2")))
```

## Data

- `data/raw/` holds raw JSON snapshots. These are gitignored and can be regenerated.
- `data/processed/` holds one tidy Parquet per snapshot. These are committed (small).

## Rules

Read-only. Never call bid, adopt, purchase, favorite, saved-search or question endpoints.
Keep to 1 request per second or slower.
