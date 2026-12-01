import pytest
from fastapi import FastAPI
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions import main, planning_routes

pytestmark = pytest.mark.anyio


async def test_published_road_closure_withholds_recommended_start_window(
    catalog_app: FastAPI, catalog_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def upstream(request: Request) -> Response:
        if request.url.host == "www.nps.gov":
            return Response(200, text=(
                "<table><tr><td>Hurricane Ridge Road</td><td>Open</td></tr>"
                "<tr><td>Hurricane Hill Road</td><td>Closed</td></tr></table>"
            ))
        return Response(503)

    outbound = AsyncClient(transport=MockTransport(upstream))
    monkeypatch.setattr(main, "AsyncClient", lambda **kwargs: outbound)
    async with catalog_app.router.lifespan_context(catalog_app):
        access = await catalog_client.get("/trails/hurricane-hill/accessibility")
        recommendation = await catalog_client.get("/trails/hurricane-hill/recommendations")

    assert access.status_code == recommendation.status_code == 200
    assert access.json()["status"] == "reported_closed"
    payload = recommendation.json()
    assert payload["window_status"] == "road_closure_reported"
    assert payload["start_window"] is None
    assert payload["estimated_moving_minutes"] == 99
    assert payload["clothing"] and payload["equipment"]
from datetime import UTC, datetime, tzinfo



async def test_same_day_window_survives_missing_weather_and_unsupported_road_source(
    catalog_app: FastAPI, catalog_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Morning(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            instant = datetime(2026, 12, 1, 18, tzinfo=UTC)
            return instant.astimezone(tz)

    monkeypatch.setattr(planning_routes, "datetime", Morning)
    outbound = AsyncClient(transport=MockTransport(lambda request: Response(503)))
    monkeypatch.setattr(main, "AsyncClient", lambda **kwargs: outbound)

    async with catalog_app.router.lifespan_context(catalog_app):
        response = await catalog_client.get("/trails/rattlesnake-ledge/recommendations?pace_kmh=5")
        invalid = await catalog_client.get("/trails/rattlesnake-ledge/recommendations?pace_kmh=0")
        missing = await catalog_client.get("/trails/missing/accessibility")

    assert response.status_code == 200
    assert invalid.status_code == 422
    assert missing.status_code == 404
    payload = response.json()
    assert payload["estimated_moving_minutes"] == 113
    assert payload["daylight"]["local_date"] == "2026-12-01"
    assert payload["conditions"]["overall"] == "insufficient_data"
    assert payload["access"]["source_status"] == "unsupported"
    assert payload["window_status"] == "daylight_window"
    assert payload["start_window"]["earliest_start_at"] == "2026-12-01T10:00:00-08:00"
