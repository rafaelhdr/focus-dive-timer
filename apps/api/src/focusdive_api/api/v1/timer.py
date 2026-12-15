import logging

from fastapi import APIRouter, Depends, HTTPException

from focusdive_api.core.auth import get_current_subject
from focusdive_api.timer.models import Timer
from focusdive_api.users.repo import UserRepo, get_user_repo
from focusdive_api.ws.connections import manager

from .schemas import TimerInOut

logger = logging.getLogger(__name__)

router = APIRouter(tags=["timer"])


@router.put("", response_model=TimerInOut)
async def update_timer(
    timer_data: TimerInOut,
    subject: str = Depends(get_current_subject),
    repo: UserRepo = Depends(get_user_repo),
):
    user = await repo.get_user(subject)

    if user is None:
        logger.warning("User not found for authenticated subject")
        raise HTTPException(status_code=404, detail="User not found")

    # Store and broadcast the canonical camelCase form that WS clients read (A11).
    timer = Timer.model_validate(timer_data.model_dump()).to_state()
    user = await repo.update_timer(user, timer)
    await manager.broadcast(user.email, "timer_updated", timer)

    return TimerInOut.model_validate(timer)
