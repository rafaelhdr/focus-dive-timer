import asyncio
import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer
from redis.asyncio import Redis

from focusdive_api.core import rate_limit
from focusdive_api.core.auth import get_current_subject, get_refresh_subject
from focusdive_api.core.jwt import TokenService, get_token_service
from focusdive_api.core.redis import get_redis
from focusdive_api.core.settings import settings
from focusdive_api.emails.deps import Mailer, get_mailer
from focusdive_api.users.repo import UserRepo, get_user_repo

from .schemas import LoginIn, LoginOut, MeOut, RefreshOut, VerifyIn, VerifyOut

MAX_ATTEMPTS = 5
bearer = HTTPBearer(auto_error=True)

router = APIRouter(tags=["users"])


@router.post("/login")
async def login(
    payload: LoginIn,
    request: Request,
    background_tasks: BackgroundTasks,
    redis: Redis = Depends(get_redis),
    mailer: Mailer = Depends(get_mailer),
) -> LoginOut:
    email = payload.email

    client_ip = request.client.host if request.client else "unknown"
    await rate_limit.hit(
        redis,
        f"rl:login:ip:{client_ip}",
        limit=settings.login_rate_limit_per_ip,
        window_seconds=3600,
    )
    await rate_limit.hit(
        redis,
        f"rl:login:email:{rate_limit.rate_limit_key(email)}",
        limit=settings.login_rate_limit_per_email,
        window_seconds=settings.login_rate_window_seconds,
    )

    code = str(secrets.randbelow(900000) + 100000)

    await redis.set(
        f"login_code:{email}",
        code,
        ex=settings.login_code_ttl_seconds,
    )

    background_tasks.add_task(mailer.send_login_code, email, code)

    return LoginOut(message="Verification code sent")


@router.post("/verify", response_model=VerifyOut)
async def verify(
    payload: VerifyIn,
    redis: Redis = Depends(get_redis),
    tokens: TokenService = Depends(get_token_service),
    repo: UserRepo = Depends(get_user_repo),
) -> VerifyOut:
    email = payload.email
    token = payload.token

    code_key = f"login_code:{email}"
    attempts_key = f"login_attempts:{email}"
    # Unlike attempts_key, these are not cleared when /login issues a new code, so
    # requesting fresh codes does not reset the backoff. Keys use the normalised
    # email so case variants share one budget.
    rl_email = rate_limit.rate_limit_key(email)
    failures_key = f"rl:verify:fail:{rl_email}"
    gate_key = f"rl:verify:gate:{rl_email}"

    await rate_limit.claim_attempt(
        redis, gate_key, failures_key, cap=settings.verify_backoff_max_seconds
    )

    stored_code = await redis.get(code_key)
    if not stored_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active login",
        )

    if isinstance(stored_code, (bytes, bytearray)):
        stored_code = stored_code.decode("utf-8")

    attempts = await redis.incr(attempts_key)

    if attempts == 1:
        ttl = await redis.ttl(code_key)
        if ttl and ttl > 0:
            await redis.expire(attempts_key, ttl)

    if attempts > MAX_ATTEMPTS:
        await redis.delete(code_key, attempts_key)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Too many attempts",
        )

    if not secrets.compare_digest(token.encode(), stored_code.encode()):
        await rate_limit.record_failure(
            redis,
            gate_key,
            failures_key,
            window_seconds=settings.verify_failure_window_seconds,
            cap=settings.verify_backoff_max_seconds,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )

    token_pair = tokens.issue_token_pair(user_id=email)
    access = token_pair.access_token
    refresh = token_pair.refresh_token

    await asyncio.gather(
        redis.delete(code_key, attempts_key, failures_key, gate_key),
        repo.upsert_by_email(email),
    )

    return VerifyOut(access_token=access, refresh_token=refresh)


@router.post("/refresh-token")
async def refresh_token(
    subject: str = Depends(get_refresh_subject),
    tokens: TokenService = Depends(get_token_service),
    repo: UserRepo = Depends(get_user_repo),
) -> RefreshOut:
    # A valid token is not enough: a deleted user must not keep minting new tokens.
    if await repo.get_user(subject) is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    return RefreshOut(
        access_token=tokens.create_access_token(
            user_id=subject,
        ),
        refresh_token=tokens.create_refresh_token(user_id=subject),
    )


@router.get("/me", response_model=MeOut)
async def me(
    subject: str = Depends(get_current_subject),
    repo: UserRepo = Depends(get_user_repo),
) -> MeOut:
    user = await repo.get_user(subject)

    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    return MeOut.model_validate(user)
