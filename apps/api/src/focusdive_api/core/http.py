"""The app's shared outbound HTTP client: created on first use, closed at shutdown.

It replaces a module-level ``httpx.AsyncClient()`` that had no timeouts (httpx's default
5 s for everything) and was never closed.
"""

import httpx

TIMEOUT = httpx.Timeout(10.0, connect=5.0)

_client: httpx.AsyncClient | None = None


def get_http_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=TIMEOUT)
    return _client


async def close_http_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
