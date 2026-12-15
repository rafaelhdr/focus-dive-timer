from focusdive_api.users.mongoengine import User


def test_loads_legacy_document_with_removed_fields() -> None:
    son = {
        "_id": "65a000000000000000000001",
        "email": "legacy@example.com",
        "stripe_customer_id": "cus_x",
        "spotify_access_requested": True,
        "spotify_refresh_token": "y",
        "spotify_approved": False,
        "slack_team_id": "T1",
        "slack_user_id": "U1",
    }
    user = User._from_son(son)
    assert user.email == "legacy@example.com"
    assert not hasattr(user, "stripe_customer_id")


def test_slack_token_is_none_when_unset() -> None:
    assert User(email="a@example.com").slack_token is None
