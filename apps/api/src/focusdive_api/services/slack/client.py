import logging
from typing import Protocol

import httpx

from focusdive_api.core.settings import settings

logger = logging.getLogger(__name__)

SLACK_API_BASE_URL = "https://slack.com/api"


def _describe(response: httpx.Response) -> str:
    """Summarise a Slack response for logs without echoing its body."""
    try:
        body = response.json()
        error = body.get("error") if isinstance(body, dict) else None
    except ValueError:
        error = None
    return f"status={response.status_code} error={error}"


class SlackClientProtocol(Protocol):
    async def dnd_start(
        self,
        *,
        user_reference: str,
        duration_minutes: int,
        user_token: str,
        dnd_text: str,
        dnd_emoji: str,
    ) -> bool: ...

    async def dnd_end(self, *, user_reference: str, user_token: str) -> bool: ...


class SlackClient:
    async def dnd_start(
        self,
        *,
        user_reference: str,
        duration_minutes: int,
        user_token: str,
        dnd_text: str,
        dnd_emoji: str,
    ) -> bool:
        if settings.debug:
            logger.info(
                f"No real Slack API calls will be made in debug mode. This is a no-op for testing purposes. Called with user_reference: {user_reference}, duration_minutes: {duration_minutes}, user_token: ({bool(user_token)} forced bool), dnd_text: {dnd_text}, dnd_emoji: {dnd_emoji}"
            )
            return True
        headers = {
            "Authorization": f"Bearer {user_token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient() as client:
            response_profile_set = await client.post(
                f"{SLACK_API_BASE_URL}/users.profile.set",
                headers=headers,
                json={
                    "profile": {
                        "status_text": dnd_text,
                        "status_emoji": dnd_emoji,
                        "status_expiration": 0,
                    }
                },
            )

            response_dnd_start = await client.post(
                f"{SLACK_API_BASE_URL}/dnd.setSnooze",
                headers={"Authorization": f"Bearer {user_token}"},
                data={"num_minutes": duration_minutes},
            )

            if not response_profile_set.is_success or not response_dnd_start.is_success:
                logger.warning(
                    "Failed to start DND for user %s. profile.set: %s, dnd.setSnooze: %s",
                    user_reference,
                    _describe(response_profile_set),
                    _describe(response_dnd_start),
                )
                return False

        return True

    async def dnd_end(self, *, user_reference: str, user_token: str) -> bool:
        if settings.debug:
            logger.info(
                "No real Slack API calls will be made in debug mode. This is a no-op for testing purposes."
            )
            logger.info(
                f"SlackClient.dnd_end called with user_reference: {user_reference}, user_token: ({bool(user_token)} forced bool"
            )
            return True
        headers = {
            "Authorization": f"Bearer {user_token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient() as client:
            response_profile_set = await client.post(
                f"{SLACK_API_BASE_URL}/users.profile.set",
                headers=headers,
                json={
                    "profile": {
                        "status_text": "",
                        "status_emoji": "",
                        "status_expiration": 0,
                    }
                },
            )

            response_dnd_end = await client.post(
                f"{SLACK_API_BASE_URL}/dnd.endDnd",
                headers={"Authorization": f"Bearer {user_token}"},
            )

            if not response_profile_set.is_success or not response_dnd_end.is_success:
                logger.warning(
                    "Failed to end DND for user %s. profile.set: %s, dnd.endDnd: %s",
                    user_reference,
                    _describe(response_profile_set),
                    _describe(response_dnd_end),
                )
                return False
        return True


def get_slack_client() -> SlackClientProtocol:
    return SlackClient()
