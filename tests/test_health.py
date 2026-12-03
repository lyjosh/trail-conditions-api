import pytest
from fakeredis import FakeAsyncRedis, FakeServer
from fastapi import FastAPI
from httpx import AsyncClient

from trail_conditions import health

pytestmark = pytest.mark.anyio


async def test_health_remains_live_while_database_is_unavailable(
    catalog_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "database_ready", lambda: False)
    assert (await catalog_client.get("/health")).json() == {"status": "ok"}
    readiness = await catalog_client.get("/ready")
    assert readiness.status_code == 503
    assert readiness.json() == {"status": "unavailable", "database": "unavailable", "redis": "disabled"}


async def test_readiness_checks_redis_when_configured(
    catalog_app: FastAPI, catalog_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "database_ready", lambda: True)
    server = FakeServer()
    async with FakeAsyncRedis(server=server) as redis:
        catalog_app.state.redis = redis
        available = await catalog_client.get("/ready")
        server.connected = False
        offline = await catalog_client.get("/ready")
    assert available.status_code == 200
    assert available.json() == {"status": "ready", "database": "ok", "redis": "ok"}
    assert offline.status_code == 503
    assert offline.json()["redis"] == "unavailable"
