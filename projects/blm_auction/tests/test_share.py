"""Offline tests for the social media card (no network, temp output only)."""

import matplotlib.image as mpimg
import pandas as pd
import pytest
from blm_auction.share import (
    X_LIMIT,
    alt_text,
    caption,
    render_card,
    save_card,
    snapshot_summary,
)


def frame():
    return pd.DataFrame(
        {
            "born_at_facility": [True, False, False, True, False],
            "age": [3, 5, 5, 7, 10],
            "height_in": [56.0, 58.0, 60.0, 62.0, 57.0],
            "sex": ["Female", "Gelding", "Female", "Female", "Gelding"],
        }
    )


def test_snapshot_summary_counts():
    s = snapshot_summary(frame())
    assert s["Horses listed"] == 5
    assert s["Born at a BLM facility"] == 2
    assert s["Captured on the range"] == 3
    assert s["Median age (yrs)"] == 5
    assert s["Median height"] == "14.2"  # 58 in
    assert (s["Mares"], s["Geldings"]) == (3, 2)


def test_caption_fits_x_and_alt_text_has_every_value():
    s = snapshot_summary(frame())
    assert len(caption(s, "2026-11-08")) <= X_LIMIT
    alt = alt_text(s, "2026-11-08")
    for v in ["Horses listed: 5", "Mares: 3", "Geldings: 2", "14.2 hands", "5 years"]:
        assert v in alt


def test_render_card_is_1200x675(tmp_path):
    out = render_card(snapshot_summary(frame()), "2026-11-08", tmp_path / "card.png")
    assert mpimg.imread(out).shape[:2] == (675, 1200)


def test_save_card_from_figure(tmp_path):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(["Mares", "Geldings"], [3, 2])
    png = save_card(fig, name="by-sex", title="Horses by sex", snapshot_date="2026-11-08",
                    alt="Bar chart: 3 mares, 2 geldings.", out_dir=tmp_path)  # fmt: skip
    plt.close(fig)
    assert png == tmp_path / "by-sex.png"
    assert mpimg.imread(png).shape[:2] == (675, 1200)
    assert (tmp_path / "by-sex.alt.txt").read_text() == "Bar chart: 3 mares, 2 geldings.\n"
    assert "Horses by sex" in (tmp_path / "by-sex.caption.txt").read_text()


def test_save_card_from_table(tmp_path):
    png = save_card(snapshot_summary(frame()), name="glance", title="At a glance",
                    snapshot_date="2026-11-08", alt="Table.", out_dir=tmp_path)  # fmt: skip
    assert mpimg.imread(png).shape[:2] == (675, 1200)


def test_save_card_rejects_bad_name_and_long_caption(tmp_path):
    s = snapshot_summary(frame())
    with pytest.raises(ValueError, match="name"):
        save_card(s, name="My Card", title="t", snapshot_date="d", alt="a", out_dir=tmp_path)
    with pytest.raises(ValueError, match="280"):
        save_card(s, name="ok", title="t", snapshot_date="d", alt="a", caption="x" * 281,
                  out_dir=tmp_path)  # fmt: skip
