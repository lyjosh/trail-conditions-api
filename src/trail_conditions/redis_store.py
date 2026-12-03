"""Configure an optional asynchronous Redis connection."""

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from trail_conditions.config import Settings


def build_redis(settings: Settings) -> Redis | None:
    if settings.redis_url is None:
        return None
    try:
        return Redis.from_url(
            settings.redis_url.get_secret_value(),
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
            retry=Retry(NoBackoff(), 0),
        )
    except ValueError:
        raise ValueError("TRAIL_REDIS_URL must be a valid Redis connection URL.") from None
