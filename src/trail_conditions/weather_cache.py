"""Cache normalized weather responses in Redis."""

from collections.abc import Awaitable, Callable
from hashlib import sha256
from typing import TypeVar

from pydantic import BaseModel, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from trail_conditions.schemas import TrailRead

Payload = TypeVar("Payload", bound=BaseModel)


class WeatherCache:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def fetch(
        self,
        kind: str,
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
                await self._redis.set(key, result.model_dump_json(), ex=120)
            except RedisError:
                pass
        return result


def cache_key(kind: str, trail: TrailRead) -> str:
    data = trail.model_dump_json(
        include={"slug", "latitude", "longitude", "trailhead_elevation_m", "high_point_elevation_m"}
    )
    return f"trail-conditions:weather:v1:{kind}:{sha256(data.encode()).hexdigest()}"
