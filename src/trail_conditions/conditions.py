"""Provider-independent trail conditions estimates."""

from collections.abc import Iterable
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from trail_conditions.condition_quality import (
    ConditionsConfidence,
    DataFreshness,
    assess_confidence,
    assess_data_freshness,
)
from trail_conditions.condition_rules import (
    FreezeThawSignal,
    HazardRisk,
    RiskLevel,
    TemperatureSignal,
    WindExposure,
    analyze_temperature,
    assess_ice,
    assess_mud,
    assess_snow,
    assess_wind,
    detect_freeze_thaw,
)
from trail_conditions.nws import Station
from trail_conditions.temperature import adjust_temperature_c
from trail_conditions.weather import Component, TrailWeather

ConditionClass = Literal["lower_concern", "elevated_concern", "high_concern", "insufficient_data"]


class LocationConditions(BaseModel):
    elevation_m: float | None
    air_temperature: TemperatureSignal
    freeze_thaw: FreezeThawSignal
    ice: HazardRisk
    snow: HazardRisk
    mud: HazardRisk


class TrailConditions(BaseModel):
    trail_slug: str
    estimated_at: datetime
    data_kind: Literal["estimate"] = "estimate"
    observation_station: Station | None
    unavailable_weather_components: list[Component]
    trailhead: LocationConditions
    high_point: LocationConditions
    high_point_minus_trailhead_c: float | None
    nearby_wind_exposure: WindExposure
    overall: ConditionClass
    data_freshness: DataFreshness
    confidence: ConditionsConfidence


def estimate_conditions(
    weather: TrailWeather, *, high_point_elevation_m: float | None
) -> TrailConditions:
    """Build a deterministic estimate from a normalized weather snapshot."""
    freshness = assess_data_freshness(weather)
    evidence = weather.model_copy(update={
        "current_station_observation": (
            weather.current_station_observation if freshness.current_observation.status == "fresh" else None
        ),
        "nearby_snowpack": weather.nearby_snowpack if freshness.nearby_snowpack.status == "fresh" else None,
    })
    trailhead_elevation = weather.trailhead_elevation
    trailhead = assess_location(evidence, trailhead_elevation.meters if trailhead_elevation else None)
    high_point = assess_location(evidence, high_point_elevation_m)
    head_temperature = trailhead.air_temperature.celsius
    high_temperature = high_point.air_temperature.celsius
    difference = (
        round(high_temperature - head_temperature, 1)
        if high_temperature is not None and head_temperature is not None
        else None
    )
    wind = assess_wind(evidence.current_station_observation)
    risks = (
        trailhead.ice.level, trailhead.snow.level, trailhead.mud.level,
        high_point.ice.level, high_point.snow.level, high_point.mud.level, wind.risk.level,
    )
    return TrailConditions(
        trail_slug=weather.trail_slug,
        estimated_at=weather.as_of,
        observation_station=weather.station,
        unavailable_weather_components=weather.unavailable_components,
        trailhead=trailhead,
        high_point=high_point,
        high_point_minus_trailhead_c=difference,
        nearby_wind_exposure=wind,
        overall=classify_conditions(risks),
        data_freshness=freshness,
        confidence=assess_confidence(risks, freshness, weather),
    )


def classify_conditions(risks: Iterable[RiskLevel]) -> ConditionClass:
    levels = set(risks)
    if "high" in levels:
        return "high_concern"
    if "moderate" in levels:
        return "elevated_concern"
    if not levels or "unknown" in levels:
        return "insufficient_data"
    return "lower_concern"


def assess_location(weather: TrailWeather, elevation_m: float | None) -> LocationConditions:
    current = weather.current_station_observation
    station_elevation = weather.station.elevation_m if weather.station is not None else None
    temperature = analyze_temperature(
        adjust_temperature_c(current.temperature_c if current else None, station_elevation, elevation_m)
    )
    freeze_thaw = detect_freeze_thaw(weather.station_history, station_elevation, elevation_m)
    precipitation = weather.station_precipitation_24h
    return LocationConditions(
        elevation_m=elevation_m,
        air_temperature=temperature,
        freeze_thaw=freeze_thaw,
        ice=assess_ice(temperature, freeze_thaw, precipitation),
        snow=assess_snow(temperature, weather.nearby_snowpack),
        mud=assess_mud(temperature, freeze_thaw, precipitation, weather.nearby_snowpack),
    )
