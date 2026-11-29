import pytest
from fastapi import FastAPI
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions import main

pytestmark = pytest.mark.anyio


async def test_unknown_weather_trail_and_forecast_upstream_error(
    catalog_app: FastAPI, catalog_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    requested: list[str] = []

    def upstream(request: Request) -> Response:
        requested.append(request.url.path)
        return Response(503)

    outbound = AsyncClient(transport=MockTransport(upstream))
    monkeypatch.setattr(main, "AsyncClient", lambda **kwargs: outbound)
    async with catalog_app.router.lifespan_context(catalog_app):
        missing = await catalog_client.get("/trails/missing/weather")
        failed = await catalog_client.get("/trails/hurricane-hill/forecast")

    assert missing.status_code == 404
    assert failed.status_code == 502
    assert failed.json() == {"detail": "NWS forecast unavailable"}
    assert requested == ["/points/47.9766,-123.5178"]
    assert outbound.is_closed
