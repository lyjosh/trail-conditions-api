"""National Weather Service lookup and weather data."""

from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from re import fullmatch
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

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
    wind_gust_kmh: float | None = None
    description: str | None
    precipitation_last_hour_mm: float | None


class ForecastPeriod(BaseModel):
    starts_at: datetime
    ends_at: datetime
    temperature_c: float | None
    precipitation_probability_pct: float | None
    wind_speed_min_kmh: float | None
    wind_speed_max_kmh: float | None
    wind_direction: str | None
    description: str | None


class HourlyForecast(BaseModel):
    updated_at: datetime | None
    periods: list[ForecastPeriod] = Field(min_length=1)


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

    async def history(
        self, station: Station, start: datetime, end: datetime
    ) -> list[WeatherObservation]:
        if start.utcoffset() is None or end.utcoffset() is None or start >= end:
            raise ValueError("History requires an increasing, timezone-aware time range.")
        url = f"{NWS_BASE}/stations/{station.identifier}/observations"
        params: dict[str, str | int | float] | None = {
            "start": start.astimezone(UTC).isoformat(timespec="seconds"),
            "end": end.astimezone(UTC).isoformat(timespec="seconds"),
            "limit": 500,
        }
        observations: dict[datetime, WeatherObservation] = {}
        for _ in range(5):
            payload = await self._get(url, params=params)
            features = payload.get("features")
            if not isinstance(features, list):
                raise UpstreamError("NWS history response did not provide features.")
            for feature in features:
                if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
                    continue
                observation = parse_observation(feature["properties"])
                if observation is not None and start <= observation.observed_at <= end:
                    observations.setdefault(observation.observed_at, observation)
            pagination = payload.get("pagination")
            next_url = pagination.get("next") if isinstance(pagination, dict) else None
            if not isinstance(next_url, str) or not next_url:
                return [observations[time] for time in sorted(observations)]
            url, params = next_url, None
        raise UpstreamError("NWS observation history exceeded the pagination limit.")

    async def hourly(self, point: GridPoint) -> HourlyForecast:
        props = properties(await self._get(point.hourly_url, params={"units": "si"}))
        periods = props.get("periods")
        if not isinstance(periods, list):
            raise UpstreamError("NWS hourly forecast did not provide periods.")
        parsed = [parse_forecast_period(period) for period in periods if isinstance(period, dict)]
        forecast = [period for period in parsed if period is not None]
        if not forecast:
            raise UpstreamError("NWS hourly forecast did not provide any usable periods.")
        return HourlyForecast(
            updated_at=utc_timestamp(props.get("updateTime")),
            periods=sorted(forecast, key=lambda period: period.starts_at),
        )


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
        wind_gust_kmh=quantity(props.get("windGust"), "km_h-1"),
        description=description if isinstance(description, str) and description else None,
        precipitation_last_hour_mm=quantity(props.get("precipitationLastHour"), "mm"),
    )


def wind_speed_range(value: object) -> tuple[float | None, float | None]:
    if not isinstance(value, str):
        return None, None
    if value.strip().casefold() == "calm":
        return 0.0, 0.0
    match = fullmatch(r"(\d+)(?:\s+to\s+(\d+))?\s+(km/h|mph)", value.strip())
    if match is None:
        return None, None
    first, second, unit = match.groups()
    factor = 1.609344 if unit == "mph" else 1.0
    return round(int(first) * factor, 2), round(int(second or first) * factor, 2)


def parse_forecast_period(props: dict[str, Any]) -> ForecastPeriod | None:
    start = utc_timestamp(props.get("startTime"))
    end = utc_timestamp(props.get("endTime"))
    if start is None or end is None or end <= start:
        return None
    temperature = props.get("temperature")
    unit = props.get("temperatureUnit")
    temperature_c = None
    if type(temperature) in (int, float) and isfinite(temperature):
        if unit == "C":
            temperature_c = float(temperature)
        elif unit == "F":
            temperature_c = round((temperature - 32) * 5 / 9, 2)
    probability = quantity(props.get("probabilityOfPrecipitation"), "percent")
    minimum, maximum = wind_speed_range(props.get("windSpeed"))
    direction, description = props.get("windDirection"), props.get("shortForecast")
    return ForecastPeriod(
        starts_at=start,
        ends_at=end,
        temperature_c=temperature_c,
        precipitation_probability_pct=probability if probability is not None and 0 <= probability <= 100 else None,
        wind_speed_min_kmh=minimum,
        wind_speed_max_kmh=maximum,
        wind_direction=direction if isinstance(direction, str) and direction else None,
        description=description if isinstance(description, str) and description else None,
    )
