import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions.http_client import JsonClient, UpstreamError
from trail_conditions.nws import GridPoint, NWSClient

pytestmark = pytest.mark.anyio
BASE = "https://api.weather.gov"
POINT = GridPoint(f"{BASE}/gridpoints/SEW/141,56/forecast/hourly", f"{BASE}/gridpoints/SEW/141,56/stations")


async def test_point_resolves_nws_grid_links() -> None:
    def upstream(request: Request) -> Response:
        assert request.url.path == "/points/47.4347,-121.7687"
        assert request.headers["user-agent"] == "trail-conditions-test"
        assert request.headers["accept"] == "application/geo+json"
        return Response(
            200,
            json={"properties": {"forecastHourly": POINT.hourly_url, "observationStations": POINT.stations_url}},
        )

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        nws = NWSClient(JsonClient(client), "trail-conditions-test")
        assert await nws.point(47.43472, -121.76869) == POINT


async def test_point_reports_missing_grid_links() -> None:
    transport = MockTransport(lambda request: Response(200, json={"properties": {}}))
    async with AsyncClient(transport=transport) as client:
        nws = NWSClient(JsonClient(client), "trail-conditions-test")
        with pytest.raises(UpstreamError, match="grid links"):
            await nws.point(47.4347, -121.7687)
