from asyncio import gather

import pytest
from fakeredis import FakeAsyncRedis
from fastapi import FastAPI
from httpx import AsyncClient

from trail_conditions.rate_limit import RateLimiter

pytestmark = pytest.mark.anyio


async def test_rate_limits_are_atomic_and_distinct_by_client() -> None:
    async with FakeAsyncRedis() as redis:
        first = RateLimiter(redis, requests=2, window_seconds=30)
        second = RateLimiter(redis, requests=2, window_seconds=30)
        results = await gather(first.retry_after("a"), second.retry_after("a"), first.retry_after("a"))
        assert results.count(None) == 2
        assert 0 < next(result for result in results if result is not None) <= 30
        assert await second.retry_after("b") is None


async def test_rate_limited_response_advertises_retry_and_exempts_docs(
    catalog_app: FastAPI, catalog_client: AsyncClient
) -> None:
    async with FakeAsyncRedis() as redis:
        catalog_app.state.rate_limiter = RateLimiter(redis, requests=1, window_seconds=60)
        allowed = await catalog_client.get("/trails")
        limited = await catalog_client.get("/trails/hurricane-hill", headers={"X-Forwarded-For": "203.0.113.2"})
        docs = await catalog_client.get("/openapi.json")
    assert allowed.status_code == docs.status_code == 200
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "60"
