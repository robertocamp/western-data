"""Offline tests: word boxes recorded from the 2026 PDF in fixtures/, no PDF or network needed.

The source PDF is gitignored (data/raw/). If it is present locally, test_full_report also
runs the whole extraction against it.
"""

import json
from datetime import date
from pathlib import Path

import httpx
import pytest
from blm_wild_horse_data.extract import build_tables, read_words
from blm_wild_horse_data.fetch import fetch, raw_pdf
from blm_wild_horse_data.parse import (
    HMA_COLUMNS,
    ParseError,
    aml_status,
    assign_column,
    clean_name,
    group_lines,
    parse_month,
    parse_month_cell,
    parse_national,
    parse_pct,
    parse_state_pages,
    parse_state_summary,
    row_record,
)

FIX = Path(__file__).parent / "fixtures"


def pages(name):
    return [(int(n), words) for n, words in json.loads((FIX / name).read_text()).items()]


def records(tables, kind):
    return {r["herd_code"]: r for r in (row_record(row) for row in getattr(tables, kind))}


# --- cell values -------------------------------------------------------------------------


def test_parse_month():
    assert parse_month("Nov-2021") == date(2021, 11, 1)
    assert parse_month("") is None
    with pytest.raises(ParseError):
        parse_month("2021-11")


def test_parse_month_cell_keeps_odd_text_as_note():
    assert parse_month_cell("Jul-2025") == (date(2025, 7, 1), None)
    assert parse_month_cell("Nov-2023 / Mar-20") == (date(2023, 11, 1), "Nov-2023 / Mar-20")
    assert parse_month_cell("n/a") == (None, "n/a")


def test_parse_pct():
    assert parse_pct("1019%") == (1019.0, "above")
    assert parse_pct("Below  Low AML") == (None, "below")
    assert parse_pct("Within AML") == (None, "within")
    assert parse_pct(None) == (None, None)


def test_aml_status():
    assert aml_status(169, 72, 90) == "above"
    assert aml_status(99, 120, 150) == "below"
    assert aml_status(194, 120, 226) == "within"
    assert aml_status(0, 0, 0) == "no_aml"
    assert aml_status(21, 0, 0) == "above"  # animals where AML is zero


def test_clean_name():
    nut = clean_name("NUT MOUNTAIN (from CA0264 & CA0268) (7)")
    assert nut["name"] == "NUT MOUNTAIN"
    assert nut["formed_from"] == ["CA0264", "CA0268"] and nut["footnotes"] == [7]

    butte = clean_name("BUTTE (from NV0406; into NV0417)")
    assert butte["formed_from"] == ["NV0406"] and butte["now_part_of"] == ["NV0417"]

    seven = clean_name("SEVEN MILE (original name Antelope (HA))** (10)")
    assert seven["name"] == "SEVEN MILE" and seven["original_name"] == "Antelope (HA)"
    assert seven["acres_flag"] == "**" and seven["footnotes"] == [10]

    assert clean_name("GABBS VALLEY RANGE (into NV314)")["now_part_of"] == ["NV0314"]
    assert clean_name("WILSON CREEK (from into NV0414)")["now_part_of"] == ["NV0414"]
    assert clean_name("ROUND MOUNTAIN (Devils Garden Plateau)*")["name"] == (
        "ROUND MOUNTAIN (Devils Garden Plateau)"
    )
    assert clean_name("DIAMOND (All claimed-not mapped)")["name_note"] == "All claimed-not mapped"


# --- geometry ----------------------------------------------------------------------------


def test_group_lines_merges_near_tops():
    words = [
        {"text": "b", "x0": 50, "x1": 60, "top": 101.5},
        {"text": "a", "x0": 0, "x1": 10, "top": 100},
        {"text": "c", "x0": 0, "x1": 10, "top": 120},
    ]
    assert [[w["text"] for w in line] for line in group_lines(words)] == [["a", "b"], ["c"]]


def test_assign_column_prefers_overlap_then_left_neighbour():
    cols = [(374, 418), (431, 489)]
    assert assign_column({"x0": 485, "x1": 490}, cols) == 1  # overlaps
    assert assign_column({"x0": 422, "x1": 426}, cols) == 0  # right-aligned past its label


# --- state tables ------------------------------------------------------------------------


def test_arizona_page():
    az = parse_state_pages(pages("words_p02_arizona.json"))["AZ"]
    hma, ha = records(az, "hma"), records(az, "ha")
    assert len(hma) == 7 and len(ha) == 5 and len(az.totals) == 2

    black = hma["AZ0003"]
    assert black["name"] == "BLACK MOUNTAIN"
    assert (black["est_horses"], black["est_burros"]) == (0, 4870)
    assert (black["burro_aml_low"], black["burro_aml_high"]) == (382, 478)
    assert black["pct_aml_burro"] == 1019.0 and black["pct_aml_horse"] is None
    assert black["last_inventory"] == date(2024, 11, 1)
    assert black["year_at_aml"] == 2001

    cibola = hma["AZ0011"]  # "Below Low AML" is printed a pixel above its row
    assert cibola["aml_label_horse"] == "below" and cibola["aml_status_horse"] == "below"

    # Blank cells stay blank and the next value lands in the right column.
    harq = ha["AZ0008"]
    assert harq["last_inventory"] is None and harq["last_gather"] == date(2018, 7, 1)
    outside = ha["AZ000Z"]
    assert outside["ha_blm_acres"] is None and outside["est_horses"] == 0

    # Rows add up to the TOTAL rows.
    hma_total = row_record(az.totals[0])
    for col in ("ha_blm_acres", "hma_total_acres", "horse_aml_high", "est_horses", "est_burros"):
        assert sum(r[col] or 0 for r in hma.values()) == hma_total[col]
    assert sum(r["est_burros"] for r in ha.values()) == row_record(az.totals[1])["est_burros"]
    assert set(HMA_COLUMNS) <= set(black)


def test_nevada_ha_continuation():
    nv = parse_state_pages(pages("words_p10_p11_nevada_ha.json"), state="NV")["NV"]
    ha = records(nv, "ha")
    assert not nv.hma and len(nv.totals) == 1

    cherry = ha["NV0106"]  # name wrapped over two lines
    assert cherry["name"] == "NORTH CHERRY CREEK"
    assert cherry["now_part_of"] == ["NV0105", "NV0107"]
    assert cherry["last_gather"] == date(1996, 12, 1)

    potosi = ha["NV0506"]  # "Never" / "designated" on two lines around the row
    assert potosi["ha_never_designated"] is True and potosi["ha_blm_acres"] is None
    assert potosi["name"] == "MOUNT POTOSI" and potosi["footnotes"] == [9]

    total = row_record(nv.totals[0])
    assert total["est_horses"] == 4140
    assert ha["NV0617"]["est_horses"] == 370 and ha["NV0617"]["name"] == "MONITOR"


def test_summary_page():
    rows = {r["state"]: r for r in parse_state_summary(pages("words_p01_summary.json")[0][1])}
    assert rows["NV"]["est_total"] == 42572
    assert rows["TOTAL"]["est_horses"] == 61523 and rows["TOTAL"]["high_aml"] == 25592
    assert sum(r["est_burros"] for s, r in rows.items() if s != "TOTAL") == 23943


def test_national_page():
    nat = parse_national(pages("words_p19_national.json")[0][1])
    head = nat["headline"]
    assert head["n_hmas"] == 175 and head["n_has"] == 351
    assert head["est_total"] == 85466 and head["excess"] == 59874
    assert head["horse_high_aml"] == 22673 and head["burro_high_aml"] == 2919
    assert {s["state"]: s["n_hmas"] for s in nat["status"]}["NV"] == 83


# --- fetch -------------------------------------------------------------------------------


def test_fetch_writes_pdf_and_skips_existing(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, content=b"%PDF-1.7 fake")

    dest = tmp_path / "2026" / "report.pdf"
    fetch("https://example.test/report.pdf", dest, transport=httpx.MockTransport(handler))
    assert dest.read_bytes() == b"%PDF-1.7 fake" and len(calls) == 1
    assert calls[0].headers["user-agent"].startswith("western-data-research")
    fetch("https://example.test/report.pdf", dest, transport=httpx.MockTransport(handler))
    assert len(calls) == 1


def test_fetch_rejects_non_pdf(tmp_path):
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text="<html>moved</html>"))
    with pytest.raises(SystemExit):
        fetch("https://example.test/x.pdf", tmp_path / "x.pdf", transport=transport)
    assert not (tmp_path / "x.pdf").exists()


# --- whole report (only when the gitignored PDF is on disk) -------------------------------

PDF = raw_pdf(2026, Path(__file__))


@pytest.mark.skipif(not PDF.exists(), reason="source PDF not downloaded (blm-pop-fetch)")
def test_full_report():
    out = build_tables(read_words(PDF), 2026)  # raises if any reconciliation fails
    assert len(out["hma"]) == 175
    assert int(out["state_summary"].est_horses.sum()) == 61523
    twin = out["hma"].set_index("herd_code").loc["CA0242"]
    assert (twin.est_horses, twin.est_burros) == (1114, 250)
