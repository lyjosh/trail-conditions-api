"""Cache normalized weather responses in Redis."""

from collections.abc import Awaitable, Callable
from hashlib import sha256
from typing import Literal, TypeVar

from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from trail_conditions.schemas import TrailRead

Payload = TypeVar("Payload", bound=BaseModel)
CacheKind = Literal["snapshot", "forecast"]


class WeatherCache:
    def __init__(self, redis: Redis, *, weather_ttl: int = 120, forecast_ttl: int = 600) -> None:
        self._redis = redis
        self._ttl = {"snapshot": weather_ttl, "forecast": forecast_ttl}

    async def fetch(
        self,
        kind: CacheKind,
        trail: TrailRead,
        model: type[Payload],
        loader: Callable[[], Awaitable[Payload]],
        *,
        cacheable: Callable[[Payload], bool],
    ) -> Payload:
        key = cache_key(kind, trail)
        try:
            cached = await self._redis.get(key)
        except RedisError:
            return await loader()
        if cached is not None:
            try:
                return model.model_validate_json(cached)
            except ValidationError:
                pass

        result = await loader()
        if cacheable(result):
            try:
                await self._redis.set(key, result.model_dump_json(), ex=self._ttl[kind])
            except RedisError:
                pass
        return result


def cache_key(kind: CacheKind, trail: TrailRead) -> str:
    data = trail.model_dump_json(
        include={"slug", "latitude", "longitude", "trailhead_elevation_m", "high_point_elevation_m"}
    )
    return f"trail-conditions:weather:v1:{kind}:{sha256(data.encode()).hexdigest()}"
