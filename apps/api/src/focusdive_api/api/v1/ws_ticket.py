from fastapi import APIRouter, Depends
from pydantic import BaseModel
from redis.asyncio import Redis

from focusdive_api.core.auth import get_current_subject
from focusdive_api.core.redis import get_redis
from focusdive_api.core.settings import settings
from focusdive_api.core.ws_ticket import issue_ticket

router = APIRouter(tags=["users"])


class WsTicketOut(BaseModel):
    ticket: str
    expires_in: int


@router.post("/ws-ticket")
async def create_ws_ticket(
    subject: str = Depends(get_current_subject),
    redis: Redis = Depends(get_redis),
) -> WsTicketOut:
    """A single-use ticket for `/ws/timer?ticket=...`; expires after `expires_in` seconds."""
    ticket = await issue_ticket(redis, subject)
    return WsTicketOut(ticket=ticket, expires_in=settings.ws_ticket_ttl_seconds)
