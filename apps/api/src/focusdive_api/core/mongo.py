import asyncio
import contextvars
import functools
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from mongoengine import connect, disconnect

from focusdive_api.core.settings import settings

_executor: ThreadPoolExecutor | None = None


def connect_mongo() -> None:
    connect(
        db=settings.mongo_db,
        host=settings.mongo_uri,
        alias="default",
    )


def disconnect_mongo() -> None:
    # Let in-flight DB calls finish before their connection goes away.
    shutdown_mongo_executor()
    disconnect(alias="default")


def get_mongo_executor() -> ThreadPoolExecutor:
    """The dedicated, bounded pool for blocking mongoengine/PyMongo calls (A21).

    Separate from the loop's default executor, which is sized from the CPU count
    (5-6 threads on a small container) and shared with anything else using it.
    Created lazily, on the event loop thread.
    """
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(
            max_workers=max(1, settings.mongo_max_threads),
            thread_name_prefix="mongo",
        )
    return _executor


def shutdown_mongo_executor() -> None:
    global _executor
    if _executor is not None:
        _executor.shutdown(wait=True)
        _executor = None


async def run_in_mongo_thread[**P, R](fn: Callable[P, R], *args: P.args, **kwargs: P.kwargs) -> R:
    """Like ``asyncio.to_thread`` (contextvars, so logging/Sentry context carry over),
    but on the dedicated Mongo pool."""
    loop = asyncio.get_running_loop()
    call = functools.partial(contextvars.copy_context().run, fn, *args, **kwargs)
    return await loop.run_in_executor(get_mongo_executor(), call)
