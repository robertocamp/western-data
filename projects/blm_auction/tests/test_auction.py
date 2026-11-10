"""Offline tests: recorded API responses in fixtures/, no live calls."""

import json
from pathlib import Path
from urllib.parse import parse_qs

import httpx
from blm_auction import BASE_URL
from blm_auction.client import CorralClient
from blm_auction.filters import SearchFilter, Sort
from blm_auction.transform import (
    BORN_AT_FACILITY,
    build_frame,
    color_from_title,
    flatten,
    hma_from_capture_area,
    state_from_code,
)
from blm_common.http import PoliteClient

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text())


def test_empty_filter_is_empty_form():
    assert SearchFilter().to_form() == {}


def test_filter_encoding_matches_site():
    flt = SearchFilter(
        species="horse", gender=["gelding", "male"], age=(3, 5), height=("15", "15.2"),
        color=["bay", "dun"], training=["saddle"], disposition="adoption", born_at_facility=True,
    )  # fmt: skip
    assert flt.to_form() == {
        "species": "758590000",
        "gender": "2|1|",
        "filterByAge": "true", "fromAge": "3", "toAge": "5",
        "filterByHeight": "true", "fromHeight": "15", "toHeight": "15.2",
        "color": "711960001|711960012|",
        "training": "711960002|",
        "disposition": "adoption",
        "bornAtFacility": "true",
    }  # fmt: skip


def _client(handler):
    transport = httpx.MockTransport(handler)
    return CorralClient(PoliteClient(BASE_URL, min_interval=0, transport=transport))


def test_paging_until_total():
    # Like the live server: ignores $top and returns fixed pages of 9.
    rows = [{"Freezemark": str(i)} for i in range(20)]
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        skip = int(req.url.params["$skip"])
        seen.append((skip, req.url.params["$orderby"], parse_qs(req.content.decode())))
        return httpx.Response(200, json={"data": rows[skip : skip + 9], "total": len(rows)})

    got = _client(handler).search(SearchFilter(species="horse", sort=Sort.PRICE_DESC))
    assert [r["Freezemark"] for r in got] == [r["Freezemark"] for r in rows]
    assert [s[0] for s in seen] == [0, 9, 18]
    assert seen[0][1] == "CurrentPriceValue desc"
    assert seen[0][2] == {"species": ["758590000"]}


def test_paging_stops_on_empty_page():
    def handler(req):
        return httpx.Response(200, json={"data": [], "total": 999})

    assert _client(handler).search(SearchFilter()) == []


def test_color_and_state_parsing():
    assert color_from_title("8 YEAR OLD SORREL FEMALE HORSE (0278)") == "Sorrel"
    assert color_from_title("3 YEAR OLD STRAWBERRY ROAN GELDING HORSE (1234)") == "Strawberry Roan"
    assert color_from_title("5 YEAR OLD ROANRED GELDING HORSE (0001)") == "Roan Red"
    assert color_from_title(None) is None
    assert state_from_code("Twin Peaks (CA0242) HMA") == "CA"
    assert state_from_code("BLM (IDF52) Bruneau Wild Horse & Burro Facility") == "ID"
    assert state_from_code("no code") is None


def test_hma_parsing():
    assert hma_from_capture_area("Muskrat Basin (WY0027) HMA - HMA (WY)") == (
        "Muskrat Basin (WY0027)", "HMA",
    )  # fmt: skip
    assert hma_from_capture_area("Coyote Lake / Alvord-Tule Springs (OR0014) HMA - HMA (OR)") == (
        "Coyote Lake / Alvord-Tule Springs (OR0014)", "HMA",
    )  # fmt: skip
    assert hma_from_capture_area("Trinity Range (NV0232) HA - HA (NV)") == (
        "Trinity Range (NV0232)", "HA",
    )  # fmt: skip
    assert hma_from_capture_area("North Hills (UT0447) WHBT - WHBT (Reg4)") == (
        "North Hills (UT0447)", "WHBT",
    )  # fmt: skip
    assert hma_from_capture_area(None) == (None, None)
    assert hma_from_capture_area("something else") == (None, None)


def test_hma_group_tags_facility_born():
    row = {"Freezemark": "1"}
    area = "Augusta Mountains (NV0311) HMA - HMA (NV)"
    born = flatten(row, {"Captured": False, "CaptureArea": area}, "2026-11-08")
    caught = flatten(row, {"Captured": True, "CaptureArea": area}, "2026-11-08")
    assert born["hma"] == caught["hma"] == "Augusta Mountains (NV0311)"
    assert born["hma_group"] == BORN_AT_FACILITY
    assert caught["hma_group"] == "Augusta Mountains (NV0311)"
    assert flatten(row, None, "2026-11-08")["hma_group"] is None


def test_build_frame(tmp_path):
    snap = tmp_path / "2026-11-08"
    page = load("search_page.json")
    (snap / "details").mkdir(parents=True)
    rows = page["data"]
    (snap / "search.json").write_text(json.dumps({"rows": rows, "total": len(rows)}))
    (snap / "details" / "18900278.json").write_text(json.dumps(load("animal_18900278.json")))

    df = build_frame(snap).set_index("freezemark")
    assert len(df) == len(rows)
    h = df.loc["18900278"]
    assert h["height_hands"] == "15.1" and h["height_in"] == 61.0
    assert h["color"] == "Sorrel"
    assert not h["born_at_facility"]
    assert h["herd_state"] == "CA" and h["current_state"] == "ID"
    assert h["hma"] == h["hma_group"] == "Twin Peaks (CA0242)" and h["area_type"] == "HMA"
    assert h["starting_price"] == 125.0
    # row without a detail file still appears, with detail columns empty
    other = df.drop(index="18900278").iloc[0]
    assert other["height_in"] != other["height_in"]  # NaN
