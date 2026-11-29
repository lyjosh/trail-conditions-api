import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions.elevation import ElevationClient
from trail_conditions.http_client import JsonClient, UpstreamError

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("value,expected", [("280.915557861", 280.9), ("-1000000", None), (None, None)])
async def test_usgs_elevation_value(value: str | None, expected: float | None) -> None:
    def upstream(request: Request) -> Response:
        assert request.url.host == "epqs.nationalmap.gov"
        assert dict(request.url.params) == {
            "x": "-121.7687", "y": "47.4347", "wkid": "4326", "units": "Meters"
        }
        return Response(200, json={"value": value})

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        assert await ElevationClient(JsonClient(client)).elevation_m(47.4347, -121.7687) == expected


async def test_usgs_elevation_reports_malformed_payload() -> None:
    transport = MockTransport(lambda request: Response(200, json={"error": "bad request"}))
    async with AsyncClient(transport=transport) as client:
        with pytest.raises(UpstreamError, match="did not provide a value"):
            await ElevationClient(JsonClient(client)).elevation_m(47.4347, -121.7687)
