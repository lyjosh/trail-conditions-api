"""Combine provider data into metric trail weather inputs."""

from asyncio import gather
from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import Literal, TypeVar
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from trail_conditions.elevation import ElevationClient
from trail_conditions.http_client import UpstreamError
from trail_conditions.nws import HourlyForecast, NWSClient, Station, WeatherObservation
from trail_conditions.precipitation import PrecipitationSummary, summarize_precipitation
from trail_conditions.schemas import TrailRead
from trail_conditions.snowpack import SnowpackClient, SnowpackReading, TRAIL_SNOW_STATIONS
from trail_conditions.temperature import STANDARD_LAPSE_RATE_C_PER_KM, adjust_temperature_c
from trail_conditions.weather_cache import WeatherCache

PACIFIC = ZoneInfo("America/Los_Angeles")
Component = Literal["nws_station", "nws_current", "nws_history", "usgs_elevation", "usda_snowpack"]
Result = TypeVar("Result")


class TrailheadElevation(BaseModel):
    meters: float
    source: Literal["usgs_epqs", "trail_catalog"]


class TemperatureEstimates(BaseModel):
    method: Literal["fixed_lapse_rate"] = "fixed_lapse_rate"
    lapse_rate_c_per_km: float = STANDARD_LAPSE_RATE_C_PER_KM
    reference_elevation_m: float
    trailhead_temperature_c: float | None
    high_point_elevation_m: int | None
    high_point_temperature_c: float | None


class TrailWeather(BaseModel):
    trail_slug: str
    as_of: datetime
    observation_source: Literal["nws"] = "nws"
    station: Station | None
    current_station_observation: WeatherObservation | None
    station_history: list[WeatherObservation]
    station_precipitation_24h: PrecipitationSummary
    trailhead_elevation: TrailheadElevation | None
    temperature_estimates: TemperatureEstimates | None
    nearby_snowpack: SnowpackReading | None
    unavailable_components: list[Component]


class TrailForecast(HourlyForecast):
    trail_slug: str
    source: Literal["nws"] = "nws"


class WeatherService:
    def __init__(
        self, nws: NWSClient, elevation: ElevationClient, snowpack: SnowpackClient,
        cache: WeatherCache | None = None,
    ) -> None:
        self._nws = nws
        self._elevation = elevation
        self._snowpack = snowpack
        self._cache = cache

    async def weather(self, trail: TrailRead, as_of: datetime) -> TrailWeather:
        if as_of.utcoffset() is None:
            raise ValueError("A weather snapshot requires a timezone-aware timestamp.")
        if self._cache is not None:
            return await self._cache.fetch(
                "snapshot", trail, TrailWeather, lambda: self._fetch_weather(trail, as_of),
                cacheable=lambda result: not result.unavailable_components,
            )
        return await self._fetch_weather(trail, as_of)

    async def _fetch_weather(self, trail: TrailRead, as_of: datetime) -> TrailWeather:
        end = as_of.astimezone(UTC).replace(microsecond=0)
        start = end - timedelta(hours=24)
        unavailable: list[Component] = []
        station, meters, snowpack = await gather(
            optional(self._station(trail), "nws_station", unavailable),
            optional(
                self._elevation.elevation_m(trail.latitude, trail.longitude),
                "usgs_elevation",
                unavailable,
            ),
            optional(self._recent_snowpack(trail, end), "usda_snowpack", unavailable),
        )

        current, history = None, []
        if station is not None:
            current, observed = await gather(
                optional(self._nws.current(station), "nws_current", unavailable),
                optional(self._nws.history(station, start, end), "nws_history", unavailable),
            )
            history = observed or []

        elevation = None
        if meters is not None:
            elevation = TrailheadElevation(meters=meters, source="usgs_epqs")
        elif trail.trailhead_elevation_m is not None:
            elevation = TrailheadElevation(meters=trail.trailhead_elevation_m, source="trail_catalog")
        estimates = estimate_temperatures(trail, station, current, elevation)

        return TrailWeather(
            trail_slug=trail.slug,
            as_of=end,
            station=station,
            current_station_observation=current,
            station_history=history,
            station_precipitation_24h=summarize_precipitation(history, start, end),
            trailhead_elevation=elevation,
            temperature_estimates=estimates,
            nearby_snowpack=snowpack,
            unavailable_components=sorted(unavailable),
        )

    async def forecast(self, trail: TrailRead) -> TrailForecast:
        if self._cache is not None:
            return await self._cache.fetch(
                "forecast", trail, TrailForecast, lambda: self._fetch_forecast(trail),
                cacheable=lambda result: bool(result.periods),
            )
        return await self._fetch_forecast(trail)

    async def _fetch_forecast(self, trail: TrailRead) -> TrailForecast:
        point = await self._nws.point(trail.latitude, trail.longitude)
        forecast = await self._nws.hourly(point)
        return TrailForecast(
            trail_slug=trail.slug, updated_at=forecast.updated_at, periods=forecast.periods
        )

    async def _station(self, trail: TrailRead) -> Station | None:
        point = await self._nws.point(trail.latitude, trail.longitude)
        return await self._nws.station(point)

    async def _recent_snowpack(self, trail: TrailRead, as_of: datetime) -> SnowpackReading | None:
        station = TRAIL_SNOW_STATIONS.get(trail.slug)
        if station is None:
            return None
        return await self._snowpack.recent(station, as_of.astimezone(PACIFIC).date())


async def optional(
    request: Awaitable[Result], component: Component, unavailable: list[Component]
) -> Result | None:
    try:
        return await request
    except UpstreamError:
        unavailable.append(component)
        return None


def estimate_temperatures(
    trail: TrailRead,
    station: Station | None,
    current: WeatherObservation | None,
    elevation: TrailheadElevation | None,
) -> TemperatureEstimates | None:
    if station is None or station.elevation_m is None or current is None or current.temperature_c is None:
        return None

    return TemperatureEstimates(
        reference_elevation_m=station.elevation_m,
        trailhead_temperature_c=adjust_temperature_c(
            current.temperature_c, station.elevation_m, elevation.meters if elevation else None
        ),
        high_point_elevation_m=trail.high_point_elevation_m,
        high_point_temperature_c=adjust_temperature_c(
            current.temperature_c, station.elevation_m, trail.high_point_elevation_m
        ),
    )
