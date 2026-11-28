"""A polite HTTP client for public (often .gov) data sources.

Every project that scrapes or calls a public site should go through this: it
enforces a minimum delay between requests, retries transient failures with
backoff, and sends a generic, honest User-Agent.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

DEFAULT_UA = "western-data-research/0.1 (+personal data analysis; python-httpx)"
RETRY_STATUSES = {429, 500, 502, 503, 504}


class PoliteClient:
    """Thin wrapper over `httpx.Client` with rate limiting and retries."""

    def __init__(
        self,
        base_url: str,
        *,
        min_interval: float = 1.0,
        retries: int = 3,
        timeout: float = 30.0,
        user_agent: str = DEFAULT_UA,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.min_interval = min_interval
        self.retries = retries
        self._last = 0.0
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            transport=transport,
        )

    def _wait(self) -> None:
        gap = time.monotonic() - self._last
        if gap < self.min_interval:
            time.sleep(self.min_interval - gap)

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        for attempt in range(self.retries + 1):
            self._wait()
            self._last = time.monotonic()
            try:
                resp = self._client.request(method, url, **kwargs)
            except httpx.TransportError:
                if attempt == self.retries:
                    raise
            else:
                if resp.status_code not in RETRY_STATUSES or attempt == self.retries:
                    resp.raise_for_status()
                    return resp
            time.sleep(2**attempt * self.min_interval)
        raise RuntimeError("unreachable")

    def get_json(self, url: str, **kwargs: Any) -> Any:
        return self.request("GET", url, **kwargs).json()

    def post_json(self, url: str, **kwargs: Any) -> Any:
        return self.request("POST", url, **kwargs).json()

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
