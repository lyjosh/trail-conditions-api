"""Apply a distributed per-client request limit to the public catalog and trail API."""

from hashlib import sha256
from math import ceil

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

INCREMENT_WINDOW = """
local count = redis.call('INCR', KEYS[1])
local ttl = redis.call('PTTL', KEYS[1])
if ttl < 0 then
    ttl = tonumber(ARGV[1])
    redis.call('PEXPIRE', KEYS[1], ttl)
end
return {count, ttl}
"""


class RateLimiter:
    def __init__(self, redis: Redis, requests: int, window_seconds: int, *, namespace: str = "rate") -> None:
        self._redis = redis
        self._namespace = namespace
        self.requests = requests
        self._window_ms = window_seconds * 1000

    async def retry_after(self, client: str) -> int | None:
        digest = sha256(client.encode()).hexdigest()
        count, remaining_ms = await self._redis.eval(
            INCREMENT_WINDOW, 1, f"trail-conditions:{self._namespace}:v1:{digest}", self._window_ms
        )
        return max(1, ceil(remaining_ms / 1000)) if count > self.requests else None


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
        path = request.url.path
        catalog_path = path == "/trails" or path.startswith(("/trails/", "/peaks/"))
        if limiter is None or not catalog_path:
            return await call_next(request)

        client = request.client.host if request.client is not None else "unknown"
        try:
            retry_after = await limiter.retry_after(client)
        except RedisError:
            return await call_next(request)
        if retry_after is None:
            return await call_next(request)
        return JSONResponse(
            {"detail": "Rate limit exceeded"},
            status_code=429,
            headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
        )
