from os import getenv
from uuid import uuid4

import pytest
from pydantic import BaseModel, SecretStr

from trail_conditions.config import Settings
from trail_conditions.rate_limit import RateLimiter
from trail_conditions.redis_store import build_redis
from trail_conditions.seed import load_trails
from trail_conditions.weather_cache import WeatherCache, cache_key


class Reading(BaseModel):
    temperature: int


@pytest.mark.anyio
async def test_cache_and_limiter_with_real_redis() -> None:
    url = getenv("TRAIL_TEST_REDIS_URL")
    if not url:
        pytest.skip("Set TRAIL_TEST_REDIS_URL to run the real Redis integration test.")
    redis = build_redis(Settings(redis_url=SecretStr(url), _env_file=None))
    assert redis is not None
    token = uuid4().hex
    trail = load_trails()[0].model_copy(update={"slug": token})
    calls = 0

    async def fetch() -> Reading:
        nonlocal calls
        calls += 1
        return Reading(temperature=4)

    async with redis:
        assert await redis.ping()
        cache = WeatherCache(redis, weather_ttl=10)
        value = await cache.fetch("snapshot", trail, Reading, fetch, cacheable=lambda item: True)
        assert await cache.fetch("snapshot", trail, Reading, fetch, cacheable=lambda item: True) == value
        assert calls == 1
        assert 0 < await redis.ttl(cache_key("snapshot", trail)) <= 10

        limiter = RateLimiter(redis, requests=1, window_seconds=10)
        assert await limiter.retry_after(token) is None
        assert 0 < await limiter.retry_after(token) <= 10
