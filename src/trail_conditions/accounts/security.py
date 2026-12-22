"""Browser request protection and authentication throttling."""

from fastapi import HTTPException, Request
from redis.exceptions import RedisError

from trail_conditions.config import Settings
from trail_conditions.rate_limit import RateLimiter

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def enforce_csrf(request: Request, settings: Settings) -> None:
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("Origin")
    if request.headers.get("X-CSRF-Protection") != "1" or (
        origin is not None and origin not in settings.auth_allowed_origins
    ):
        raise HTTPException(403, "CSRF protection rejected the request")


async def enforce_auth_limit(request: Request, settings: Settings, bucket: str) -> None:
    limiter: RateLimiter | None = getattr(request.app.state, "auth_rate_limiter", None)
    if limiter is None and settings.environment == "development":
        return
    try:
        retry_after = await limiter.retry_after(bucket) if limiter is not None else None
    except RedisError:
        raise HTTPException(503, "Authentication temporarily unavailable") from None
    if limiter is None:
        raise HTTPException(503, "Authentication temporarily unavailable")
    if retry_after is not None:
        raise HTTPException(429, "Rate limit exceeded", headers={"Retry-After": str(retry_after)})
