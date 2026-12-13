import asyncio

from focusdive_api.core import http


def test_client_is_shared_and_has_timeouts() -> None:
    async def run() -> None:
        client = http.get_http_client()
        assert http.get_http_client() is client
        assert client.timeout.read == 10.0
        assert client.timeout.connect == 5.0
        await http.close_http_client()

    asyncio.run(run())


def test_close_closes_client_and_next_call_recreates() -> None:
    async def run() -> None:
        client = http.get_http_client()
        await http.close_http_client()
        assert client.is_closed
        fresh = http.get_http_client()
        assert fresh is not client and not fresh.is_closed
        await http.close_http_client()
        await http.close_http_client()  # idempotent

    asyncio.run(run())
