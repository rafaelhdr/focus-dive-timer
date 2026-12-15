import asyncio
import re
import secrets

import pytest

from focusdive_api.core.jwt import JwtTokenService, get_token_service
from focusdive_api.core.settings import settings
from focusdive_api.main import app


class TestLogin:
    def test_auth_login_sends_code_and_stores_in_redis(self, ctx, email) -> None:
        client = ctx.client
        fake_redis = ctx.redis
        fake_mailer = ctx.mailer

        res = client.post("/v1/users/login", json={"email": email})
        assert res.status_code == 200

        data = res.json()
        assert data.get("message") == "Verification code sent"

        assert len(fake_mailer.sent) == 1
        assert fake_mailer.sent[0]["email"] == email

        code = fake_mailer.sent[0]["code"]
        assert isinstance(code, str)
        assert re.fullmatch(r"\d{6}", code) is not None

        redis_key = f"login_code:{email}"
        stored_code = asyncio.run(fake_redis.get(redis_key))
        assert stored_code == code

        assert redis_key in fake_redis.expirations

    def test_auth_login_rejects_invalid_email(self, ctx) -> None:
        client = ctx.client
        fake_mailer = ctx.mailer

        res = client.post("/v1/users/login", json={"email": "not-an-email"})
        assert res.status_code == 422

        assert fake_mailer.sent == []


class TestVerify:
    def test_verify_no_active_login(self, ctx, email):
        client = ctx.client
        fake_repo = ctx.user_repo

        res = client.post("/v1/users/verify", json={"email": email, "token": "123456"})
        assert res.status_code == 400
        assert res.json()["detail"] == "No active login"

        assert fake_repo.upserted == []

    def test_verify_invalid_token_increments_attempts(self, ctx, email):
        client = ctx.client
        fake_redis = ctx.redis
        fake_repo = ctx.user_repo

        asyncio.run(fake_redis.set(f"login_code:{email}", "111111", ex=300))

        res = client.post("/v1/users/verify", json={"email": email, "token": "222222"})
        assert res.status_code == 401
        assert res.json()["detail"] == "Invalid token"

        attempts = asyncio.run(fake_redis.get(f"login_attempts:{email}"))
        assert attempts == "1"
        assert fake_repo.upserted == []

    def test_verify_too_many_attempts_deletes_keys(self, ctx, email):
        client = ctx.client
        fake_redis = ctx.redis
        fake_repo = ctx.user_repo

        code_key = f"login_code:{email}"
        attempts_key = f"login_attempts:{email}"

        asyncio.run(fake_redis.set(code_key, "111111", ex=300))
        fake_redis._attempts[attempts_key] = 5
        fake_redis.data[attempts_key] = "5"

        res = client.post("/v1/users/verify", json={"email": email, "token": "000000"})
        assert res.status_code == 403
        assert res.json()["detail"] == "Too many attempts"

        assert asyncio.run(fake_redis.get(code_key)) is None
        assert asyncio.run(fake_redis.get(attempts_key)) is None
        assert fake_repo.upserted == []

    def test_verify_success_returns_tokens_clears_redis_and_upserts(self, ctx, email):
        client = ctx.client
        fake_redis = ctx.redis
        fake_repo = ctx.user_repo

        code_key = f"login_code:{email}"
        attempts_key = f"login_attempts:{email}"

        asyncio.run(fake_redis.set(code_key, "123456", ex=300))

        res = client.post("/v1/users/verify", json={"email": email, "token": "123456"})
        assert res.status_code == 200

        data = res.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["access_token"].startswith("access:")
        assert data["refresh_token"].startswith("refresh:")

        assert asyncio.run(fake_redis.get(code_key)) is None
        assert asyncio.run(fake_redis.get(attempts_key)) is None

        assert fake_repo.upserted == [email]


class TestRefreshToken:
    def test_refresh_token_missing_authorization(self, ctx):
        client = ctx.client

        res = client.post("/v1/users/refresh-token")
        assert res.status_code in (401, 403)

    def test_refresh_token_invalid_token(self, ctx):
        client = ctx.client

        res = client.post(
            "/v1/users/refresh-token",
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert res.status_code == 401

    def test_refresh_token_success_returns_new_tokens(self, ctx):
        client = ctx.client
        fake_tokens = ctx.tokens

        token = fake_tokens.create_refresh_token(user_id="user_123")

        res = client.post(
            "/v1/users/refresh-token",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200

        data = res.json()
        assert data["access_token"] == "access:user_123"
        assert data["refresh_token"] == "refresh:user_123"

    def test_refresh_token_rejects_access_token(self, ctx):
        # A stolen access token must not be able to mint a long-lived refresh token.
        token = ctx.tokens.create_access_token(user_id="user_123")

        res = ctx.client.post(
            "/v1/users/refresh-token",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 401


class TestMe:
    def test_users_me_requires_auth(self, ctx) -> None:
        client = ctx.client

        res = client.get("/v1/users/me")
        assert res.status_code in (401, 403)

    def test_users_me_rejects_invalid_token(self, ctx) -> None:
        client = ctx.client
        res = client.get("/v1/users/me", headers={"Authorization": "Bearer nope"})
        assert res.status_code == 401

    def test_users_me_rejects_refresh_token(self, ctx) -> None:
        token = ctx.tokens.create_refresh_token(user_id="user_123")

        res = ctx.client.get("/v1/users/me", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 401

    def test_users_me_returns_ok_with_valid_token(self, ctx, email) -> None:
        client = ctx.client
        fake_tokens = ctx.tokens

        token = fake_tokens.create_access_token(user_id="user_123")

        res = client.get("/v1/users/me", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200

        data = res.json()
        assert data.get("email") == email


class TestOtpRateLimits:
    def _login(self, ctx, email):
        return ctx.client.post("/v1/users/login", json={"email": email})

    def _verify(self, ctx, email, token):
        return ctx.client.post("/v1/users/verify", json={"email": email, "token": token})

    def test_fourth_login_within_window_returns_429(self, ctx, email) -> None:
        for _ in range(3):
            assert self._login(ctx, email).status_code == 200

        res = self._login(ctx, email)
        assert res.status_code == 429
        assert int(res.headers["Retry-After"]) > 0
        assert len(ctx.mailer.sent) == 3

    def test_login_limit_is_per_email(self, ctx, email) -> None:
        for _ in range(3):
            self._login(ctx, email)

        assert self._login(ctx, "someone-else@focusdive.app").status_code == 200

    def test_login_per_ip_limit_when_enabled(self, ctx, monkeypatch) -> None:
        monkeypatch.setattr(settings, "login_rate_limit_per_ip", 2)

        assert self._login(ctx, "a@focusdive.app").status_code == 200
        assert self._login(ctx, "b@focusdive.app").status_code == 200
        assert self._login(ctx, "c@focusdive.app").status_code == 429

    def _wait_out_backoff(self, ctx, email):
        # FakeRedis keys don't expire on their own; deleting the gate = time passed.
        asyncio.run(ctx.redis.delete(f"rl:verify:gate:{email.strip().lower()}"))

    def test_login_limit_ignores_email_case(self, ctx, email) -> None:
        for variant in (email.upper(), email.capitalize(), f"  {email}  "):
            assert self._login(ctx, variant).status_code == 200

        assert self._login(ctx, email).status_code == 429

    def test_verify_backs_off_exponentially(self, ctx, email) -> None:
        self._login(ctx, email)

        assert self._verify(ctx, email, "000000").status_code == 401
        res = self._verify(ctx, email, "000000")
        assert res.status_code == 429
        assert res.headers["Retry-After"] == "1"
        assert res.json()["detail"] == {"message": "Too many attempts", "retry_after": 1}

        self._wait_out_backoff(ctx, email)
        assert self._verify(ctx, email, "000000").status_code == 401
        assert self._verify(ctx, email, "000000").headers["Retry-After"] == "2"

        self._wait_out_backoff(ctx, email)
        assert self._verify(ctx, email, "000000").status_code == 401
        assert self._verify(ctx, email, "000000").headers["Retry-After"] == "4"

    def test_backoff_survives_new_codes_and_email_case(self, ctx, email) -> None:
        # Requesting a fresh code (or changing case) must not reset the backoff.
        self._login(ctx, email)
        assert self._verify(ctx, email, "000000").status_code == 401
        self._wait_out_backoff(ctx, email)
        self._login(ctx, email.upper())

        assert self._verify(ctx, email.upper(), "000000").status_code == 401
        assert self._verify(ctx, email, "000000").headers["Retry-After"] == "2"

    def test_backoff_is_capped_and_never_a_hard_lockout(self, ctx, email) -> None:
        # An attacker who burned 50 guesses can only delay the victim by the cap.
        asyncio.run(ctx.redis.set(f"rl:verify:fail:{email}", "50", ex=3600))
        self._login(ctx, email)
        assert self._verify(ctx, email, "000000").status_code == 401
        res = self._verify(ctx, email, "000000")
        assert res.status_code == 429
        assert res.headers["Retry-After"] == str(settings.verify_backoff_max_seconds)

        # Once the backoff has passed, the right code works.
        self._wait_out_backoff(ctx, email)
        code = ctx.mailer.sent[-1]["code"]
        assert self._verify(ctx, email, code).status_code == 200

    def test_successful_verify_clears_failures(self, ctx, email) -> None:
        self._login(ctx, email)
        assert self._verify(ctx, email, "000000").status_code == 401
        self._wait_out_backoff(ctx, email)
        code = ctx.mailer.sent[-1]["code"]

        assert self._verify(ctx, email, code).status_code == 200
        assert asyncio.run(ctx.redis.get(f"rl:verify:fail:{email}")) is None
        assert asyncio.run(ctx.redis.get(f"rl:verify:gate:{email}")) is None

    def test_cors_exposes_retry_after(self, ctx, email) -> None:
        res = ctx.client.post(
            "/v1/users/login",
            json={"email": email},
            headers={"Origin": "https://focusdive.app"},
        )
        assert "retry-after" in res.headers["access-control-expose-headers"].lower()

    def test_verify_uses_constant_time_compare(self, ctx, email, monkeypatch) -> None:
        calls = []
        real = secrets.compare_digest

        def spy(a, b):
            calls.append((a, b))
            return real(a, b)

        monkeypatch.setattr(secrets, "compare_digest", spy)
        asyncio.run(ctx.redis.set(f"login_code:{email}", "123456", ex=300))

        assert self._verify(ctx, email, "123456").status_code == 200
        assert calls == [(b"123456", b"123456")]


class TestRealJwtTokenTypes:
    """Same checks with the real JwtTokenService instead of the fake."""

    @pytest.fixture
    def real_tokens(self, ctx):
        service = JwtTokenService()
        app.dependency_overrides[get_token_service] = lambda: service
        return service

    def test_real_refresh_token_cannot_call_me(self, ctx, real_tokens) -> None:
        token = real_tokens.create_refresh_token(user_id="user_123")
        res = ctx.client.get("/v1/users/me", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 401

    def test_real_access_token_cannot_refresh(self, ctx, real_tokens) -> None:
        token = real_tokens.create_access_token(user_id="user_123")
        res = ctx.client.post(
            "/v1/users/refresh-token", headers={"Authorization": f"Bearer {token}"}
        )
        assert res.status_code == 401

    def test_real_refresh_flow(self, ctx, real_tokens) -> None:
        refresh = real_tokens.create_refresh_token(user_id="user_123")
        res = ctx.client.post(
            "/v1/users/refresh-token", headers={"Authorization": f"Bearer {refresh}"}
        )
        assert res.status_code == 200

        access = res.json()["access_token"]
        me = ctx.client.get("/v1/users/me", headers={"Authorization": f"Bearer {access}"})
        assert me.status_code == 200
