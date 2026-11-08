# BLM Online Corral — API reference

**Site:** https://wildhorsesonline.blm.gov/Animals
**Verified:** 2026-11-08, against the live site and its front-end bundle (`/Elements/elements-vulcanized.html`).

## Summary (answers README Project 1, Q1)

| Question | Answer |
|---|---|
| a. Can the horse listings be reached by API? | **Yes.** The Animals gallery is a Polymer front end that loads everything from JSON endpoints under `/ctxapp/`. They are public, need no login, cookie or API key, and return JSON. |
| b. Can the left-nav filters (Species:Horse, height, gender, age …) be used through the API? | **Yes, all of them.** Each filter is a form field on `POST /ctxapp/animals/search`. Verified live: species, gender, height, color, training and origin all change `total`. |
| c. Is it a documented public API? | **No.** It is the site's own internal API, with no published docs, versioning or terms. This file documents it from observation. It can change without notice, so pin tests to recorded fixtures and treat errors as "the site changed". |

## Etiquette and rules

- **Read-only.** The bundle also contains endpoints for bidding, adopting, purchasing, favorites, saved searches and questions (`/favorite/*`, `/ownershiptype/*`, `/private-offer`, `/questions/ask`, `saved-searches` POST, …). Never call them.
- **≤ 1 request/second** (enforced in `blm_common.http.PoliteClient`), with a generic, honest User-Agent.
- A full horse snapshot is about 40 search pages plus 1 detail call per horse (about 343 today), so roughly 7 minutes.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/ctxapp/animals/saved-searches/filters` | Lookup values for every search-form facet |
| `POST` | `/ctxapp/animals/search?$skip=&$top=&$orderby=` | Paged search, returns summary rows |
| `GET` | `/ctxapp/animals/{freezemark}` | Full record for one animal |
| `GET` | `/ctxapp/animals/{freezemark}/marketinginfo` | Marketing info (not used yet) |
| page | `/animals/{freezemark}` | Human-readable animal page (for links) |

### `GET /ctxapp/animals/saved-searches/filters`

Returns an object of lookup lists:

| Key | Item shape | Used as search field |
|---|---|---|
| `GenderList` | `{AnimalGenderId, Name}` | `gender` |
| `ColorList` | `{AnimalColorId, Name, DisplayName}` | `color` |
| `CaptureAreaList` | `{HmaId, CaptureArea, CaptureState, CaptureDate, AreaType, RecordType, BirthFacility…}` (~51) | `hma` |
| `CurrentLocationList` | `{FacilityId, FacilityName, FacilityCity, FacilityZipCode, FacilityType…}` (~5) | `currentLocation` |
| `PickupLocationList` | `{Id, Name}` e.g. `"Abilene, TX"` (~830) | `pickupLocation` |
| `PriceRange` | `"25\|125"` (min\|max) | `fromPrice` / `toPrice` |

### `POST /ctxapp/animals/search`

**Query string**

| Param | Notes |
|---|---|
| `$skip` | Offset. Works. |
| `$top` | **Ignored by the server.** It always returns **9 rows per page**. Page by advancing `$skip` by `len(data)` until `$skip >= total`. |
| `$orderby` | One of `NecktagNumber asc` (site default), `NumberOfBids desc`, `NumberOfBids asc`, `CurrentPriceValue desc`, `CurrentPriceValue asc`. |

**Form body** (`application/x-www-form-urlencoded`). Every field is optional, and an empty body returns all animals. Multi-select fields are **pipe-terminated ID lists**, e.g. `gender=1|2|`. These fields mirror `getAnimalFilterJson()` in the front end.

| Field | Values | Live check (2026-11-08) |
|---|---|---|
| `species` | `758590000` = Horse, `758590001` = Burro | all 347 → horse 343 / burro 4 |
| `gender` | `1` Male, `2` Gelding, `3` Female, `4` Foal | horse+gelding → 59 |
| `filterByAge`, `fromAge`, `toAge` | `true`, integer years | |
| `filterByHeight`, `fromHeight`, `toHeight` | `true`, hands.inches strings (`15`, `15.2`) | horse 15–15.2 → 68 |
| `color` | `AnimalColorId`: White 711960000, Bay …001, Black …002, Brown …003, Sorrel …004, Chestnut …005, Gray …006, Grulla …007, Roan Strawberry …008, Roan Red …009, Roan Blue …010, Buckskin …011, Dun …012, Pinto …013, Palomino …014, Appaloosa …015, Burro Pink/Blue/Red …016–018, Other …019 | horse+bay → 140 |
| `training` | `711960000` Untrained, `711960001` Halter, `711960002` Saddle, `711960003` Incomplete | horse+saddle → 1 |
| `disposition` | `adoption` or `sale` (the "Eligible for …" checkboxes) | horse+adoption → 343 (**no effect** today, see notes) |
| `bornAtFacility` | `true` = Animal Origin → "Born at Facility" | horse → 90 |
| `hma` | `HmaId` list (Animal Origin → specific HMA) | |
| `currentLocation` | `FacilityId` list | |
| `pickupLocation` | `PickupLocationList[].Id` list | |
| `zipCode`, `pickupDistance` | zip + miles radius | |
| `filterByPrice`, `fromPrice`, `toPrice` | `true`, dollars | |
| `filterByAuctionPrice` | `true` (current bid price filter) | |
| `buyNow`, `adopt`, `auction` | `true` (Purchase Method checkboxes) | |
| `video` | `true` (has video) | |
| `freezemark` | exact freezemark | |
| `sort`, `searchReset` | sent by the UI, not needed (`$orderby` controls sort) | |

**Response**

```json
{ "total": 343, "orderList": ["18900278", "..."], "data": [ { ...row... } ] }
```

Summary row fields: `Freezemark`, `NecktagNumber`, `Age`, `Sex`, `Species`, `NumberOfBids`, `CurrentPrice` (`"$125.00"`), `CurrentPriceValue` (125.0), `HasListing`, `HasListingAuctionType`, `HasListingPending`, `HasListingEnded`, `IsEligibleForAdoption`, `Disposition`, `ThumbnailPath`, `AuctionListingId`, `AnimalMetadataId`.

Rows do **not** include height, color, origin or location. Those need the detail call.

### `GET /ctxapp/animals/{freezemark}`

Main fields (about 70 in total):

| Group | Fields |
|---|---|
| Identity | `Freezemark`, `Necktag`, `Title` (e.g. `"8 YEAR OLD SORREL FEMALE HORSE (0278)"`; **color is only available from here**), `SignalmentKey` |
| Body | `Height` (number, **hands.inches**: 15.1 = 61 in), `HeightDate`, `BirthDate`, `Training` |
| Origin | `Captured` (bool), `CaptureArea`, `CaptureDate`, `HerdOrigin` (e.g. `"Twin Peaks (CA0242) HMA"`), `BirthLocation` (set when `Captured=false`). Born-at-facility horses still carry `CaptureArea`/`HerdOrigin`, which is their herd lineage. |
| Location | `CurrentLocation` (e.g. `"BLM (IDF52) Bruneau Wild Horse & Burro Facility"`), `CurrentLocationFacilityId`, address/city/zip, `PickupLocations[]` |
| Listing | `ListingType` (`Auction`…), `ListingTypeDescription` (`Auction Pending`…), `StartDate`, `EndDate`, `StartingPrice`, `CurrentPrice`, `BidCount`, `Disposition` (`Eligible for Sale`…), `StrikeCount`, `ListingVoided` |
| Health | `Coggins`, `Vaccinations[]`, `Treatments[]` |
| Content | `MarketingDescription` (HTML), `PublicQuestions[]` |
| User-specific | `UserCanAdopt`, `UserHasHighBid`, … (meaningless anonymously) |

State codes can be derived from the codes in brackets: HMA `(CA0242)` → `CA`, facility `(IDF52)` → `ID`.

## Notes and quirks

- `$top` is ignored, as described above. Pages are always 9 rows.
- `disposition=adoption` did not narrow the results on 2026-11-08, and per-animal `IsEligibleForAdoption` can be `false` even when it is set. Use the detail `Disposition` field when it matters.
- `$0` price with no bids usually means the listing has not opened yet.
- The front end sends booleans as the strings `true`/`false`. Leaving a field out is the same as no filter.

## Example

```bash
curl -s -X POST \
  'https://wildhorsesonline.blm.gov/ctxapp/animals/search?$skip=0&$orderby=NecktagNumber%20asc' \
  --data 'species=758590000&gender=2|&filterByHeight=true&fromHeight=15&toHeight=15.2'
```

```python
from blm_auction.client import CorralClient
from blm_auction.filters import SearchFilter

with CorralClient() as c:
    rows = c.search(SearchFilter(species="horse", gender=["gelding"], height=("15", "15.2")))
    full = c.get_animal(rows[0]["Freezemark"])
```
