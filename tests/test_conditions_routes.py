import pytest
from fastapi import FastAPI
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions import main

pytestmark = pytest.mark.anyio


async def test_conditions_route_retains_missing_weather_and_unknown_trail(
    catalog_app: FastAPI, catalog_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[str] = []

    def unavailable(request: Request) -> Response:
        requests.append(request.url.host)
        return Response(503)

    outbound = AsyncClient(transport=MockTransport(unavailable))
    monkeypatch.setattr(main, "AsyncClient", lambda **kwargs: outbound)
    async with catalog_app.router.lifespan_context(catalog_app):
        missing = await catalog_client.get("/trails/missing/conditions")
        assert requests == []
        conditions = await catalog_client.get("/trails/rattlesnake-ledge/conditions")

    assert missing.status_code == 404
    assert conditions.status_code == 200
    payload = conditions.json()
    assert payload["data_kind"] == "estimate"
    assert payload["overall"] == "insufficient_data"
    assert payload["confidence"]["level"] == "unknown"
    assert payload["unavailable_weather_components"] == ["nws_station", "usgs_elevation"]
    assert payload["trailhead"]["elevation_m"] == 280
    assert payload["high_point"]["elevation_m"] == 634
