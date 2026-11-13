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
  share.py      social media cards: `blm-share` CLI and save_card() for any notebook cell
notebooks/01_poc_exploration.ipynb   first analysis and charts
tests/                               offline tests against recorded fixtures
```

## Run

From the repo root:

```bash
uv run blm-collect --details     # all horses + full records, ~7 min at 1 req/s
uv run blm-transform             # -> data/processed/horses_<date>.parquet
uv run blm-share                 # -> data/share/<date>/snapshot.png (+ caption, alt text)
uv run jupyter lab projects/blm_auction/notebooks/
```

Ad-hoc queries:

```python
from blm_auction.client import CorralClient
from blm_auction.filters import SearchFilter

with CorralClient() as c:
    geldings = c.search(SearchFilter(species="horse", gender=["gelding"], height=("15", "15.2")))
```

## Sharing on social media

Facebook and X can't display notebook tables, so any cell output you want to post is turned into
a **card**: a 1200×675 PNG (16:9, shown uncropped in both feeds) with a title, the snapshot date
and a source line, plus a caption and alt text. You post by hand; nothing here calls a social
media API.

### Where the files go

Every card for a snapshot lands in one folder, named after the snapshot date:

```
projects/blm_auction/data/share/<snapshot date>/      e.g. data/share/2026-11-08/
  <name>.png            the image to attach
  <name>.caption.txt    post text, at most 280 characters (the X limit)
  <name>.alt.txt        alt text for the image
```

The folder is gitignored; regenerate cards any time. `save_card()` returns the PNG path, and
`blm-share` prints all three paths.

### The "Snapshot at a glance" card (command line)

```bash
uv run blm-share                     # latest processed snapshot
uv run blm-share --date 2026-11-08   # a specific one
```

This writes `snapshot.png` (stat tiles), `snapshot.caption.txt` and `snapshot.alt.txt`, with the
caption and alt text filled in from the numbers.

### Any other cell (from the notebook)

Add a cell after the one you want to share and call `save_card()` with that cell's output:

- **A chart:** pass the `Figure`. Keep the `fig` from `fig, ax = plt.subplots(...)`; it still
  works after `plt.show()`.
- **A table:** pass the `DataFrame` or `Series` the cell displays.

```python
from blm_auction.share import save_card

snapshot_date = snap.stem.removeprefix("horses_")   # `snap` is set in the notebook's first cell

save_card(
    fig,                                  # or a DataFrame / Series
    name="height-distribution",           # file stem: lowercase, digits, - or _
    title="How tall are the horses?",     # headline on the card
    snapshot_date=snapshot_date,          # also the output folder name
    alt="Bar chart of horses by height. Most are 14.0 to 14.2 hands; "
        "68 fall in the 15.0 to 15.2 hand ranch-horse band.",
    caption="68 of 343 horses on the BLM Online Corral are 15.0-15.2 hands. "
            "#mustang #wildhorses",       # optional, <= 280 chars; default is title + hashtags
)
```

Write the alt text yourself. It should say what the chart shows and give its key numbers,
because that's what a screen-reader user gets instead of the image. `save_card` raises an error
if the caption is over 280 characters or the name has spaces or capitals.

### Posting

1. Attach `<name>.png`.
2. Paste `<name>.caption.txt` as the post text.
3. Paste `<name>.alt.txt` into the image's alt-text field. On X it's "Add description" on the
   attached image; on Facebook it's "Edit" → "Alternative text".

## Data

- `data/raw/` holds raw JSON snapshots. These are gitignored and can be regenerated.
- `data/processed/` holds one tidy Parquet per snapshot. These are committed (small).
- `data/share/` holds social media cards. These are gitignored and can be regenerated.

## Rules

Read-only. Never call bid, adopt, purchase, favorite, saved-search or question endpoints.
Keep to 1 request per second or slower.
