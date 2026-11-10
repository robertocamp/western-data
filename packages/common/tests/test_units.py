import pytest
from blm_common.units import hands_to_inches, inches_to_hands


@pytest.mark.parametrize(
    ("hands", "inches"),
    [(15.0, 60.0), (15.1, 61.0), (15.2, 62.0), (15.3, 63.0), ("14.2", 58.0), (16, 64.0)],
)
def test_hands_to_inches(hands, inches):
    assert hands_to_inches(hands) == inches


def test_hands_to_inches_missing():
    assert hands_to_inches(None) is None
    assert hands_to_inches(float("nan")) is None


def test_hands_to_inches_rejects_decimal_hands():
    with pytest.raises(ValueError):
        hands_to_inches(15.5)


def test_roundtrip():
    for inches in range(52, 68):
        assert hands_to_inches(inches_to_hands(inches)) == inches
