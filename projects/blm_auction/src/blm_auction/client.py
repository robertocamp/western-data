"""Read-only client for the BLM Online Corral's public JSON endpoints.

Never add calls to endpoints that bid, adopt, purchase, favorite, save
searches or post questions. This client only reads.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from blm_common.http import PoliteClient

from . import BASE_URL
from .filters import SearchFilter

# The server currently ignores $top and always returns 9 rows per page, so
# paging must advance $skip by the number of rows actually returned.
PAGE_SIZE = 100


class CorralClient:
    def __init__(self, http: PoliteClient | None = None, *, min_interval: float = 1.0) -> None:
        self.http = http or PoliteClient(BASE_URL, min_interval=min_interval)

    def get_filters(self) -> dict[str, Any]:
        """Lookup values for the search form (genders, colors, HMAs, facilities, ...)."""
        return self.http.get_json("/ctxapp/animals/saved-searches/filters")

    def search_page(self, flt: SearchFilter, skip: int = 0, top: int = PAGE_SIZE) -> dict[str, Any]:
        """One page: {"data": [...], "total": N, "orderList": [freezemarks...]}."""
        params = {"$skip": skip, "$top": top, "$orderby": flt.sort.value}
        return self.http.post_json("/ctxapp/animals/search", params=params, data=flt.to_form())

    def iter_search(self, flt: SearchFilter) -> Iterator[dict[str, Any]]:
        """Yield every summary row matching `flt`, paging until `total` is reached."""
        skip = 0
        while True:
            page = self.search_page(flt, skip=skip)
            rows = page.get("data") or []
            yield from rows
            skip += len(rows)
            if not rows or skip >= page.get("total", 0):
                return

    def search(self, flt: SearchFilter) -> list[dict[str, Any]]:
        return list(self.iter_search(flt))

    def get_animal(self, freezemark: str) -> dict[str, Any]:
        """Full record for one animal (capture/birth, height, location, listing, ...)."""
        return self.http.get_json(f"/ctxapp/animals/{freezemark}")

    def close(self) -> None:
        self.http.close()

    def __enter__(self) -> CorralClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def animal_url(freezemark: str) -> str:
    return f"{BASE_URL}/animals/{freezemark}"
