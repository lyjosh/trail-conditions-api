import pytest

from trail_conditions.config import Settings
from trail_conditions.redis_store import build_redis


def test_redis_is_optional() -> None:
    assert build_redis(Settings(redis_url=None, _env_file=None)) is None


@pytest.mark.anyio
async def test_redis_uses_bounded_connection_timeouts() -> None:
    redis = build_redis(Settings(redis_url="redis://localhost:6380/3", _env_file=None))
    assert redis is not None
    async with redis:
        config = redis.connection_pool.connection_kwargs
        assert config["port"] == 6380
        assert config["db"] == 3
        assert config["socket_timeout"] == config["socket_connect_timeout"] == 0.5
