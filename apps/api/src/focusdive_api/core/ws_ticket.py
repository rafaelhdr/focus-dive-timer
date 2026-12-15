"""Single-use WebSocket tickets (A5).

Browsers cannot set headers on a WebSocket handshake, so the access token used to go in
the URL, where proxies, access logs and browser history keep it. Instead the client
trades its access token (sent in a header) for a ticket that is short-lived, works once,
and is bound to one user. Only a SHA-256 hash of the ticket is stored in Redis, so a
Redis dump does not hold usable tickets.
"""

import hashlib
import secrets

from redis.asyncio import Redis

from focusdive_api.core.settings import settings

KEY_PREFIX = "ws_ticket:"


def _key(ticket: str) -> str:
    return KEY_PREFIX + hashlib.sha256(ticket.encode()).hexdigest()


async def issue_ticket(redis: Redis, subject: str) -> str:
    ticket = secrets.token_urlsafe(32)
    await redis.set(_key(ticket), subject, ex=settings.ws_ticket_ttl_seconds)
    return ticket


async def consume_ticket(redis: Redis, ticket: str) -> str | None:
    """The ticket's subject, or ``None`` if it is unknown, expired or already used.

    ``GETDEL`` reads and deletes in one step, so two handshakes cannot both use a ticket.
    """
    subject = await redis.getdel(_key(ticket))
    return subject or None
