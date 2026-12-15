import logging

from fastapi import APIRouter, Depends, HTTPException

from focusdive_api.core.auth import get_current_subject
from focusdive_api.timer.models import TimerWrite
from focusdive_api.users.repo import UserRepo, get_user_repo
from focusdive_api.ws.connections import manager

from .schemas import TimerInOut, TimerOut

logger = logging.getLogger(__name__)

router = APIRouter(tags=["timer"])


@router.put("", response_model=TimerOut)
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
    write = TimerWrite.model_validate(timer_data.model_dump())
    updated = await repo.update_timer(user, write.to_state(), base_version=write.base_version)
    if updated is None:
        # Stale base_version (A15): nothing was written; return the current state.
        current = await repo.get_user(subject) or user
        raise HTTPException(
            status_code=409,
            detail={
                "message": "timer_conflict",
                "timer": TimerOut.from_state(current.timer).model_dump(),
            },
        )

    await manager.broadcast(updated.email, "timer_updated", updated.timer)
    return TimerOut.from_state(updated.timer)
