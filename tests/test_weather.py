from datetime import UTC, datetime

import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions.elevation import ElevationClient
from trail_conditions.http_client import JsonClient
from trail_conditions.models import Trail
from trail_conditions.nws import NWSClient
from trail_conditions.seed import load_trails
from trail_conditions.snowpack import SnowpackClient
from trail_conditions.weather import WeatherService


@pytest.mark.anyio
async def test_weather_marks_provider_failures_and_uses_catalog_elevation() -> None:
    trail = Trail(**next(row for row in load_trails() if row.slug == "rattlesnake-ledge").model_dump(mode="json"))
    requests: set[str] = set()

    def upstream(request: Request) -> Response:
        requests.add(request.url.host)
        if request.url.path.startswith("/points/"):
            return Response(200, json={"properties": {
                "forecastHourly": "https://api.weather.gov/forecast/hourly",
                "observationStations": "https://api.weather.gov/example/stations",
            }})
        if request.url.path == "/example/stations":
            return Response(200, json={"features": []})
        return Response(503)

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        http = JsonClient(client)
        service = WeatherService(NWSClient(http, "test"), ElevationClient(http), SnowpackClient(http))
        snapshot = await service.weather(trail, datetime(2026, 11, 29, 19, tzinfo=UTC))

    assert snapshot.trailhead_elevation is not None
    assert snapshot.trailhead_elevation.source == "trail_catalog"
    assert snapshot.trailhead_elevation.meters == 280
    assert snapshot.station is None
    assert snapshot.station_precipitation_24h.measured_mm is None
    assert snapshot.temperature_estimates is None
    assert snapshot.nearby_snowpack is None
    assert snapshot.unavailable_components == ["usgs_elevation"]
    assert requests == {"api.weather.gov", "epqs.nationalmap.gov"}
