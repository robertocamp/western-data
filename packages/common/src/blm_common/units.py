"""Horse height units.

Horse height is written in *hands.inches*, not decimal hands: 15.2 means
15 hands + 2 inches = 62 inches (one hand = 4 inches). The digit after the
point can only be 0-3.
"""

from __future__ import annotations

import math

INCHES_PER_HAND = 4


def hands_to_inches(height: float | str | None) -> float | None:
    """Convert a hands.inches value (15.2 or "15.2") to total inches (62)."""
    if height is None or height == "":
        return None
    if isinstance(height, float) and math.isnan(height):
        return None
    text = f"{float(height):.1f}"
    hands_str, inch_str = text.split(".")
    hands, inches = int(hands_str), int(inch_str)
    if not 0 <= inches < INCHES_PER_HAND:
        raise ValueError(f"invalid hands.inches value: {height!r}")
    return float(hands * INCHES_PER_HAND + inches)


def inches_to_hands(inches: float) -> str:
    """Convert total inches (62) to the hands.inches label ("15.2")."""
    hands, rem = divmod(int(round(inches)), INCHES_PER_HAND)
    return f"{hands}.{rem}"
