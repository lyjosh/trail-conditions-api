from datetime import UTC, datetime, timedelta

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
    assert requested == ["/points/47.9766,-123.5178"] * 2
    assert outbound.is_closed


@pytest.mark.parametrize("periods", [[], [{"startTime": "invalid"}]], ids=["empty", "invalid"])
async def test_forecast_with_no_usable_periods_returns_502(
    catalog_app: FastAPI, catalog_client: AsyncClient, monkeypatch: pytest.MonkeyPatch,
    periods: list[dict[str, str]],
) -> None:
    def upstream(request: Request) -> Response:
        if request.url.path.startswith("/points/"):
            return Response(200, json={"properties": {
                "forecastHourly": "https://api.weather.gov/gridpoints/SEW/1,2/forecast/hourly",
                "observationStations": "https://api.weather.gov/gridpoints/SEW/1,2/stations",
            }})
        assert request.url.path == "/gridpoints/SEW/1,2/forecast/hourly"
        return Response(200, json={"properties": {"periods": periods}})

    outbound = AsyncClient(transport=MockTransport(upstream))
    monkeypatch.setattr(main, "AsyncClient", lambda **kwargs: outbound)
    async with catalog_app.router.lifespan_context(catalog_app):
        response = await catalog_client.get("/trails/hurricane-hill/forecast")

    assert response.status_code == 502
    assert response.json() == {"detail": "NWS forecast unavailable"}


async def test_weather_and_forecast_combine_provider_responses(
    catalog_app: FastAPI, catalog_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def upstream(request: Request) -> Response:
        url = request.url
        if url.host == "epqs.nationalmap.gov":
            return Response(200, json={"value": "1650"})
        if url.host == "wcc.sc.egov.usda.gov":
            assert url.params["stationTriplets"] == "679:WA:SNTL"
            return Response(200, json=[{
                "stationTriplet": "679:WA:SNTL",
                "data": [{
                    "stationElement": {"elementCode": "SNWD", "storedUnitCode": "in"},
                    "values": [{"date": url.params["endDate"], "value": 2}],
                }],
            }])
        assert url.host == "api.weather.gov"
        if url.path == "/points/46.7860,-121.7350":
            return Response(200, json={"properties": {
                "forecastHourly": "https://api.weather.gov/gridpoints/SEW/1,2/forecast/hourly",
                "observationStations": "https://api.weather.gov/gridpoints/SEW/1,2/stations",
            }})
        if url.path == "/gridpoints/SEW/1,2/stations":
            return Response(200, json={"features": [{"properties": {
                "stationIdentifier": "TEST",
                "name": "Test station",
                "elevation": {"unitCode": "wmoUnit:m", "value": 650},
            }}]})
        if url.path == "/stations/TEST/observations/latest":
            return Response(200, json={"properties": {
                "timestamp": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
                "temperature": {"unitCode": "wmoUnit:degC", "value": 10},
            }})
        if url.path == "/stations/TEST/observations":
            end = datetime.fromisoformat(url.params["end"])
            return Response(200, json={"features": [{"properties": {
                "timestamp": (end - timedelta(hours=1)).isoformat(),
                "precipitationLastHour": {"unitCode": "wmoUnit:mm", "value": 2.5},
            }}]})
        assert url.path == "/gridpoints/SEW/1,2/forecast/hourly"
        return Response(200, json={"properties": {
            "updateTime": "2026-11-29T19:00:00Z",
            "periods": [{
                "startTime": "2026-11-29T20:00:00Z",
                "endTime": "2026-11-29T21:00:00Z",
                "temperature": 3,
                "temperatureUnit": "C",
                "probabilityOfPrecipitation": {"unitCode": "wmoUnit:percent", "value": 40},
                "windSpeed": "9 km/h",
            }],
        }})

    monkeypatch.setattr(main, "AsyncClient", lambda **kwargs: AsyncClient(
        transport=MockTransport(upstream)
    ))
    async with catalog_app.router.lifespan_context(catalog_app):
        weather = await catalog_client.get("/trails/skyline-trail-loop/weather")
        forecast = await catalog_client.get("/trails/skyline-trail-loop/forecast")
        conditions = await catalog_client.get("/trails/skyline-trail-loop/conditions")

    assert weather.status_code == 200
    snapshot = weather.json()
    assert snapshot["current_station_observation"]["temperature_c"] == 10
    assert snapshot["trailhead_elevation"] == {"meters": 1650.0, "source": "usgs_epqs"}
    assert snapshot["temperature_estimates"]["trailhead_temperature_c"] == 3.5
    assert snapshot["station_precipitation_24h"]["measured_mm"] == 2.5
    assert snapshot["station_precipitation_24h"]["complete"] is False
    assert snapshot["nearby_snowpack"]["snow_depth_mm"] == 50.8
    assert snapshot["unavailable_components"] == []

    assert forecast.status_code == 200
    payload = forecast.json()
    assert payload["source"] == "nws"
    assert payload["updated_at"] == "2026-11-29T19:00:00Z"
    assert payload["periods"][0]["precipitation_probability_pct"] == 40

    assert conditions.status_code == 200
    estimate = conditions.json()
    assert estimate["data_kind"] == "estimate"
    assert estimate["overall"] == "elevated_concern"
    assert estimate["trailhead"]["air_temperature"]["celsius"] == 3.5
    assert estimate["high_point"]["air_temperature"]["celsius"] == 0.8
    assert estimate["high_point"]["ice"]["level"] == "moderate"
    assert estimate["data_freshness"]["current_observation"]["status"] == "fresh"
    assert estimate["confidence"]["level"] == "low"
