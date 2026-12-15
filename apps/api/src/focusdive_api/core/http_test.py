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


def test_lifespan_closes_client_even_if_mongo_disconnect_fails(monkeypatch) -> None:
    from fastapi import FastAPI

    from focusdive_api import main

    def failing_disconnect() -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(main, "connect_mongo", lambda: None)
    monkeypatch.setattr(main, "disconnect_mongo", failing_disconnect)

    async def run() -> None:
        client = None
        try:
            async with main.lifespan(FastAPI()):
                client = http.get_http_client()
        except RuntimeError:
            pass
        assert client is not None and client.is_closed

    asyncio.run(run())
