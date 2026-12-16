import logging

from fastapi import APIRouter, Depends, HTTPException, status

from focusdive_api.core.auth import get_current_subject
from focusdive_api.services.slack.service import SlackServiceProtocol, get_slack_service
from focusdive_api.users.repo import UserRepo, get_user_repo

from .oauth_state import OAuthStateStore, SlackOAuthStateOut, get_oauth_state_store
from .schemas import (
    SlackConnectIn,
    SlackConnectOut,
    SlackDisconnectOut,
    SlackPreferencesInOut,
    SlackStatusOut,
    SlackTestIn,
    SlackTestOut,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/slack", tags=["integrations:slack"])


@router.post("/oauth-state", response_model=SlackOAuthStateOut)
async def slack_oauth_state(
    subject: str = Depends(get_current_subject),
    states: OAuthStateStore = Depends(get_oauth_state_store),
) -> SlackOAuthStateOut:
    """A single-use ``state`` for the Slack authorize URL, bound to the caller."""
    return await states.issue(subject)


@router.post("/connect", response_model=SlackConnectOut)
async def slack_connect(
    payload: SlackConnectIn,
    subject: str = Depends(get_current_subject),
    repo: UserRepo = Depends(get_user_repo),
    slack_service: SlackServiceProtocol = Depends(get_slack_service),
    states: OAuthStateStore = Depends(get_oauth_state_store),
) -> SlackConnectOut:
    user = await repo.get_user(subject)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Checked before the code is exchanged: a forged callback never reaches Slack.
    if not await states.consume(payload.state, subject):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid OAuth state",
        )

    tokens = await slack_service.exchange_code_for_token(payload.code)

    if not tokens.get("ok"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Slack code",
        )

    authed_user = tokens.get("authed_user") or {}
    team = tokens.get("team") or {}

    user_token = authed_user.get("access_token")
    authed_user_id = authed_user.get("id")
    team_id = team.get("id")

    if not user_token or not authed_user_id or not team_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Slack token data",
        )

    await repo.update_slack_connection(
        user=user,
        slack_token=user_token,
    )

    return SlackConnectOut(status="ok")


@router.post("/disconnect", response_model=SlackDisconnectOut)
async def slack_disconnect(
    subject: str = Depends(get_current_subject),
    repo: UserRepo = Depends(get_user_repo),
    slack_service: SlackServiceProtocol = Depends(get_slack_service),
) -> SlackDisconnectOut:
    user = await repo.get_user(subject)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    slack = user.integrations.slack if user.integrations else None
    is_connected = bool(slack and slack.slack_token)

    if not is_connected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Slack is not connected",
        )

    # Revoke at Slack too, so the token stops working there. A failure must not keep
    # the user connected here, so it is only logged (without the token).
    revoked = await slack_service.revoke_token(user_token=slack.slack_token)
    if not revoked:
        logger.warning("Slack token revoke failed on disconnect; clearing it locally anyway")

    await repo.update_slack_connection(
        user=user,
        slack_token="",
    )

    return SlackDisconnectOut(status="ok", revoked=revoked)


@router.get("/status", response_model=SlackStatusOut)
async def slack_status(
    subject: str = Depends(get_current_subject),
    repo: UserRepo = Depends(get_user_repo),
    slack_service: SlackServiceProtocol = Depends(get_slack_service),
) -> SlackStatusOut:
    user = await repo.get_user(subject)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    is_connected = await slack_service.get_is_connected(user)
    return SlackStatusOut(
        is_connected=is_connected,
    )


@router.get("/preferences", response_model=SlackPreferencesInOut)
async def slack_preferences(
    subject: str = Depends(get_current_subject),
    repo: UserRepo = Depends(get_user_repo),
) -> SlackPreferencesInOut:
    user = await repo.get_user(subject)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    slack = user.integrations.slack

    return SlackPreferencesInOut(
        slack_enabled=slack.enabled if slack else False,
        slack_dnd_emoji=slack.dnd_emoji if slack else ":no_bell:",
        slack_dnd_text=slack.dnd_text if slack else "Focus time!",
    )


@router.put("/preferences", response_model=SlackPreferencesInOut)
async def update_slack_preferences(
    payload: SlackPreferencesInOut,
    subject: str = Depends(get_current_subject),
    repo: UserRepo = Depends(get_user_repo),
) -> SlackPreferencesInOut:
    user = await repo.get_user(subject)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    updated_user = await repo.update_slack_preferences(
        user,
        slack_enabled=payload.slack_enabled,
        slack_dnd_emoji=payload.slack_dnd_emoji,
        slack_dnd_text=payload.slack_dnd_text,
    )

    slack = updated_user.integrations.slack

    return SlackPreferencesInOut(
        slack_enabled=slack.enabled if slack else False,
        slack_dnd_emoji=slack.dnd_emoji if slack else ":no_bell:",
        slack_dnd_text=slack.dnd_text if slack else "Focus time!",
    )


@router.post("/test", response_model=SlackTestOut)
async def slack_test(
    body: SlackTestIn,
    subject: str = Depends(get_current_subject),
    repo: UserRepo = Depends(get_user_repo),
    slack_service: SlackServiceProtocol = Depends(get_slack_service),
) -> SlackTestOut:
    user = await repo.get_user(subject)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if not await slack_service.get_is_connected(user):
        return SlackTestOut(success=False, message="Slack integration not connected")
    if not user.integrations.slack or not user.integrations.slack.slack_token:
        return SlackTestOut(success=False, message="Slack integration not properly configured")

    if body.action == "start":
        if not body.dnd_text or not body.dnd_emoji:
            return SlackTestOut(
                success=False,
                message="dnd_text and dnd_emoji are required for testing focus mode",
            )
        await slack_service.start_focus(
            user_reference=user.id,
            duration_minutes=5,
            user_token=user.integrations.slack.slack_token,
            dnd_text=body.dnd_text,
            dnd_emoji=body.dnd_emoji,
        )
    elif body.action == "stop":
        await slack_service.stop_focus(
            user_reference=user.id,
            user_token=user.integrations.slack.slack_token,
        )
    return SlackTestOut(success=True)
