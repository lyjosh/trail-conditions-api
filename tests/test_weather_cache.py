import pytest
from fakeredis import FakeAsyncRedis
from pydantic import BaseModel

from trail_conditions.seed import load_trails
from trail_conditions.weather_cache import WeatherCache, cache_key

pytestmark = pytest.mark.anyio


class Reading(BaseModel):
    temperature: int


async def test_cache_reuses_a_valid_reading_and_separates_catalog_changes() -> None:
    trail = load_trails()[0]
    changed = trail.model_copy(update={"latitude": trail.latitude + 0.01})
    calls = 0

    async def fetch() -> Reading:
        nonlocal calls
        calls += 1
        return Reading(temperature=calls)

    async with FakeAsyncRedis() as redis:
        cache = WeatherCache(redis)
        first = await cache.fetch("snapshot", trail, Reading, fetch, cacheable=lambda item: True)
        cached = await cache.fetch("snapshot", trail, Reading, fetch, cacheable=lambda item: True)
        distinct = await cache.fetch("snapshot", changed, Reading, fetch, cacheable=lambda item: True)

    assert first == cached == Reading(temperature=1)
    assert distinct == Reading(temperature=2)
    assert calls == 2


async def test_invalid_entries_are_replaced_only_when_a_response_is_cacheable() -> None:
    trail = load_trails()[0]
    key = cache_key("snapshot", trail)

    async def fetch() -> Reading:
        return Reading(temperature=3)

    async with FakeAsyncRedis() as redis:
        await redis.set(key, b"invalid")
        cache = WeatherCache(redis)
        assert await cache.fetch("snapshot", trail, Reading, fetch, cacheable=lambda item: False) == Reading(temperature=3)
        assert await redis.get(key) == b"invalid"
        await cache.fetch("snapshot", trail, Reading, fetch, cacheable=lambda item: True)
        assert Reading.model_validate_json(await redis.get(key)).temperature == 3


async def test_snapshot_and_forecast_keys_expire_with_separate_policies() -> None:
    trail = load_trails()[0]

    async def fetch() -> Reading:
        return Reading(temperature=4)

    async with FakeAsyncRedis() as redis:
        cache = WeatherCache(redis, weather_ttl=12, forecast_ttl=90)
        await cache.fetch("snapshot", trail, Reading, fetch, cacheable=lambda item: True)
        await cache.fetch("forecast", trail, Reading, fetch, cacheable=lambda item: True)
        assert 0 < await redis.ttl(cache_key("snapshot", trail)) <= 12
        assert 80 < await redis.ttl(cache_key("forecast", trail)) <= 90
