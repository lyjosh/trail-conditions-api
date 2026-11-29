"""National Weather Service lookup and weather data."""

from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from re import fullmatch
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel

from trail_conditions.http_client import JsonClient, UpstreamError

NWS_BASE = "https://api.weather.gov"


@dataclass(frozen=True)
class GridPoint:
    hourly_url: str
    stations_url: str


class Station(BaseModel):
    identifier: str
    name: str | None
    elevation_m: float | None


class WeatherObservation(BaseModel):
    observed_at: datetime
    temperature_c: float | None
    wind_speed_kmh: float | None
    description: str | None
    precipitation_last_hour_mm: float | None


class NWSClient:
    def __init__(self, http: JsonClient, user_agent: str) -> None:
        self._http = http
        self._headers = {"Accept": "application/geo+json", "User-Agent": user_agent}

    async def _get(
        self, url: str, *, params: dict[str, str | int | float] | None = None
    ) -> dict[str, Any]:
        try:
            target = urlsplit(url)
        except ValueError as error:
            raise UpstreamError("NWS supplied a malformed link.") from error
        if target.scheme != "https" or target.netloc != "api.weather.gov":
            raise UpstreamError("NWS supplied a link outside api.weather.gov.")
        payload = await self._http.get(url, params=params, headers=self._headers)
        if not isinstance(payload, dict):
            raise UpstreamError("NWS response was not a JSON object.")
        return payload

    async def point(self, latitude: float, longitude: float) -> GridPoint:
        payload = await self._get(f"{NWS_BASE}/points/{latitude:.4f},{longitude:.4f}")
        props = properties(payload)
        hourly, stations = props.get("forecastHourly"), props.get("observationStations")
        if not isinstance(hourly, str) or not isinstance(stations, str):
            raise UpstreamError("NWS point response did not provide grid links.")
        return GridPoint(hourly_url=hourly, stations_url=stations)

    async def station(self, point: GridPoint) -> Station | None:
        features = (await self._get(point.stations_url)).get("features")
        if not isinstance(features, list):
            raise UpstreamError("NWS station response did not provide features.")
        for feature in features:
            if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
                continue
            props = feature["properties"]
            identifier = props.get("stationIdentifier")
            if isinstance(identifier, str) and fullmatch(r"[A-Za-z0-9]+", identifier):
                name = props.get("name")
                return Station(
                    identifier=identifier,
                    name=name if isinstance(name, str) and name else None,
                    elevation_m=quantity(props.get("elevation"), "m"),
                )
        return None

    async def current(self, station: Station) -> WeatherObservation | None:
        try:
            payload = await self._get(f"{NWS_BASE}/stations/{station.identifier}/observations/latest")
        except UpstreamError as error:
            if error.status_code == 404:
                return None
            raise
        observation = parse_observation(properties(payload))
        if observation is None:
            raise UpstreamError("NWS latest observation had no valid timestamp.")
        return observation


def properties(payload: dict[str, Any]) -> dict[str, Any]:
    props = payload.get("properties")
    if not isinstance(props, dict):
        raise UpstreamError("NWS response did not provide properties.")
    return props


def utc_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo is not None else None


def quantity(value: object, unit: str) -> float | None:
    if not isinstance(value, dict) or value.get("unitCode") != f"wmoUnit:{unit}":
        return None
    reading = value.get("value")
    if type(reading) in (int, float) and isfinite(reading):
        return float(reading)
    return None


def parse_observation(props: dict[str, Any]) -> WeatherObservation | None:
    observed_at = utc_timestamp(props.get("timestamp"))
    if observed_at is None:
        return None
    description = props.get("textDescription")
    return WeatherObservation(
        observed_at=observed_at,
        temperature_c=quantity(props.get("temperature"), "degC"),
        wind_speed_kmh=quantity(props.get("windSpeed"), "km_h-1"),
        description=description if isinstance(description, str) and description else None,
        precipitation_last_hour_mm=quantity(props.get("precipitationLastHour"), "mm"),
    )
