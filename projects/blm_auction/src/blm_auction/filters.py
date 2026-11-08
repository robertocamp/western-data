"""Typed search filter for POST /ctxapp/animals/search.

Mirrors `getAnimalFilterJson()` in the site's Polymer bundle
(/Elements/elements-vulcanized.html). Multi-select fields are sent as
pipe-terminated ID lists, e.g. gender "1|2|". See ../../API.md.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

SPECIES = {"horse": "758590000", "burro": "758590001"}

GENDER = {"male": 1, "gelding": 2, "female": 3, "foal": 4}

TRAINING = {
    "untrained": 711960000,
    "halter": 711960001,
    "saddle": 711960002,
    "incomplete": 711960003,
}

COLOR = {
    "white": 711960000, "bay": 711960001, "black": 711960002, "brown": 711960003,
    "sorrel": 711960004, "chestnut": 711960005, "gray": 711960006, "grulla": 711960007,
    "roan_strawberry": 711960008, "roan_red": 711960009, "roan_blue": 711960010,
    "buckskin": 711960011, "dun": 711960012, "pinto": 711960013, "palomino": 711960014,
    "appaloosa": 711960015, "burro_pink": 711960016, "burro_blue": 711960017,
    "burro_red": 711960018, "other": 711960019,
}  # fmt: skip


class Sort(StrEnum):
    NECKTAG = "NecktagNumber asc"
    BIDS_DESC = "NumberOfBids desc"
    BIDS_ASC = "NumberOfBids asc"
    PRICE_DESC = "CurrentPriceValue desc"
    PRICE_ASC = "CurrentPriceValue asc"


def _pipe(values: list[str | int]) -> str:
    return "".join(f"{v}|" for v in values)


class SearchFilter(BaseModel):
    """All optional; an empty filter returns every listed animal."""

    species: Literal["horse", "burro"] | None = None
    gender: list[Literal["male", "gelding", "female", "foal"]] = Field(default_factory=list)
    age: tuple[int, int] | None = None
    height: tuple[str, str] | None = None  # hands.inches strings, e.g. ("15", "15.2")
    color: list[str] = Field(default_factory=list)  # keys of COLOR
    training: list[Literal["untrained", "halter", "saddle", "incomplete"]] = Field(
        default_factory=list
    )
    disposition: Literal["adoption", "sale"] | None = None
    born_at_facility: bool = False
    hma_ids: list[str] = Field(default_factory=list)  # CaptureAreaList[].HmaId
    # CurrentLocationList[].FacilityId
    current_location_ids: list[str] = Field(default_factory=list)
    pickup_locations: list[str] = Field(default_factory=list)  # PickupLocationList[].Id
    video: bool = False
    freezemark: str | None = None
    sort: Sort = Sort.NECKTAG

    def to_form(self) -> dict[str, str]:
        """Encode as the form body the site's gallery sends."""
        form: dict[str, str] = {}
        if self.species:
            form["species"] = SPECIES[self.species]
        if self.gender:
            form["gender"] = _pipe([GENDER[g] for g in self.gender])
        if self.age:
            form |= {"filterByAge": "true", "fromAge": str(self.age[0]), "toAge": str(self.age[1])}
        if self.height:
            form |= {"filterByHeight": "true", "fromHeight": self.height[0],
                     "toHeight": self.height[1]}  # fmt: skip
        if self.color:
            form["color"] = _pipe([COLOR[c] for c in self.color])
        if self.training:
            form["training"] = _pipe([TRAINING[t] for t in self.training])
        if self.disposition:
            form["disposition"] = self.disposition
        if self.born_at_facility:
            form["bornAtFacility"] = "true"
        if self.hma_ids:
            form["hma"] = _pipe(self.hma_ids)
        if self.current_location_ids:
            form["currentLocation"] = _pipe(self.current_location_ids)
        if self.pickup_locations:
            form["pickupLocation"] = _pipe(self.pickup_locations)
        if self.video:
            form["video"] = "true"
        if self.freezemark:
            form["freezemark"] = self.freezemark
        return form
