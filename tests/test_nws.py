import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions.http_client import JsonClient, UpstreamError
from trail_conditions.nws import GridPoint, NWSClient, Station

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
from datetime import UTC, datetime



async def test_current_uses_linked_station_and_preserves_missing_values() -> None:
    def upstream(request: Request) -> Response:
        if str(request.url) == POINT.stations_url:
            return Response(
                200,
                json={"features": [{"properties": {
                    "stationIdentifier": "TEST",
                    "name": "Test Station",
                    "elevation": {"unitCode": "wmoUnit:m", "value": 481.584},
                }}]},
            )
        assert request.url.path == "/stations/TEST/observations/latest"
        return Response(200, json={"properties": {
            "timestamp": "2026-11-29T10:07:00-08:00",
            "temperature": {"unitCode": "wmoUnit:degC", "value": 5.56},
            "precipitationLastHour": None,
            "windSpeed": {"unitCode": "wmoUnit:km_h-1", "value": 8.028},
            "windGust": {"unitCode": "wmoUnit:km_h-1", "value": 18.0},
            "textDescription": "",
        }})

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        nws = NWSClient(JsonClient(client), "trail-conditions-test")
        station = await nws.station(POINT)
        assert station is not None
        assert station.elevation_m == 481.584
        observation = await nws.current(station)

    assert observation is not None
    assert observation.observed_at == datetime(2026, 11, 29, 18, 7, tzinfo=UTC)
    assert observation.temperature_c == 5.56
    assert observation.wind_speed_kmh == 8.028
    assert observation.wind_gust_kmh == 18.0
    assert observation.precipitation_last_hour_mm is None
    assert observation.description is None


async def test_hourly_requests_si_units_and_normalizes_periods() -> None:
    def upstream(request: Request) -> Response:
        assert request.url.path.endswith("/forecast/hourly")
        assert request.url.params["units"] == "si"
        return Response(200, json={"properties": {
            "updateTime": "2026-11-29T18:20:00Z",
            "periods": [{
                "startTime": "2026-11-29T11:00:00-08:00",
                "endTime": "2026-11-29T12:00:00-08:00",
                "temperature": 50,
                "temperatureUnit": "F",
                "probabilityOfPrecipitation": {"unitCode": "wmoUnit:percent", "value": 0},
                "windSpeed": "5 to 10 mph",
                "windDirection": "SE",
                "shortForecast": "Light Rain",
            }, {"startTime": "invalid"}],
        }})

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        forecast = await NWSClient(JsonClient(client), "trail-conditions-test").hourly(POINT)

    assert forecast.updated_at == datetime(2026, 11, 29, 18, 20, tzinfo=UTC)
    assert len(forecast.periods) == 1
    period = forecast.periods[0]
    assert period.starts_at == datetime(2026, 11, 29, 19, tzinfo=UTC)
    assert period.temperature_c == 10
    assert period.precipitation_probability_pct == 0
    assert period.wind_speed_min_kmh == 8.05
    assert period.wind_speed_max_kmh == 16.09


async def test_history_follows_pagination_and_deduplicates_in_window() -> None:
    first_time = "2026-11-29T18:00:00Z"
    second_time = "2026-11-29T18:30:00Z"
    next_url = f"{BASE}/stations/TEST/observations?cursor=last"

    def upstream(request: Request) -> Response:
        if request.url.params.get("cursor") == "last":
            assert "start" not in request.url.params
            return Response(200, json={"features": [
                {"properties": {"timestamp": first_time}},
                {"properties": {"timestamp": "2026-11-29T17:59:59Z"}},
            ]})
        assert request.url.path == "/stations/TEST/observations"
        assert request.url.params["start"] == "2026-11-29T18:00:00+00:00"
        assert request.url.params["end"] == "2026-11-29T19:00:00+00:00"
        return Response(200, json={
            "features": [
                {"properties": {"timestamp": second_time}},
                {"properties": {"timestamp": first_time}},
            ],
            "pagination": {"next": next_url},
        })

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        nws = NWSClient(JsonClient(client), "trail-conditions-test")
        history = await nws.history(
            Station(identifier="TEST", name=None, elevation_m=None),
            datetime(2026, 11, 29, 18, tzinfo=UTC),
            datetime(2026, 11, 29, 19, tzinfo=UTC),
        )

    assert [observation.observed_at.minute for observation in history] == [0, 30]


async def test_nws_rejects_foreign_station_links_before_making_a_request() -> None:
    def unexpected_request(request: Request) -> Response:
        pytest.fail(f"Unexpected request to {request.url}")

    point = GridPoint(POINT.hourly_url, "https://example.org/stations")
    async with AsyncClient(transport=MockTransport(unexpected_request)) as client:
        nws = NWSClient(JsonClient(client), "trail-conditions-test")
        with pytest.raises(UpstreamError, match="outside api.weather.gov"):
            await nws.station(point)
