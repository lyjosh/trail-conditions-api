import pytest
from fastapi import FastAPI
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions import main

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
