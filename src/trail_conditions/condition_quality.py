"""Freshness and confidence for trail conditions estimates."""

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel

from trail_conditions.condition_rules import RiskLevel
from trail_conditions.weather import PACIFIC, TrailWeather

Freshness = Literal["fresh", "stale", "missing", "future"]
ConfidenceLevel = Literal["unknown", "low", "moderate"]
STATION_MAX_AGE = timedelta(hours=3)
SNOWPACK_MAX_AGE = timedelta(days=2)


class StationFreshness(BaseModel):
    observed_at: datetime | None
    status: Freshness


class SnowpackFreshness(BaseModel):
    station_triplet: str | None
    observed_on: date | None
    status: Freshness


class DataFreshness(BaseModel):
    current_observation: StationFreshness
    station_history: StationFreshness
    nearby_snowpack: SnowpackFreshness


class ConditionsConfidence(BaseModel):
    level: ConfidenceLevel
    assessed_hazards: int
    total_hazards: int
    precipitation_measured_hours: int
    reason: str


def age_status(age: timedelta | None, maximum: timedelta) -> Freshness:
    if age is None:
        return "missing"
    if age < timedelta(0):
        return "future"
    return "fresh" if age <= maximum else "stale"


def station_freshness(observed_at: datetime | None, as_of: datetime) -> StationFreshness:
    age = as_of - observed_at if observed_at is not None else None
    return StationFreshness(observed_at=observed_at, status=age_status(age, STATION_MAX_AGE))


def assess_data_freshness(weather: TrailWeather) -> DataFreshness:
    current = weather.current_station_observation
    latest_history = max((sample.observed_at for sample in weather.station_history), default=None)
    snow = weather.nearby_snowpack
    local_day = weather.as_of.astimezone(PACIFIC).date()
    return DataFreshness(
        current_observation=station_freshness(current.observed_at if current else None, weather.as_of),
        station_history=station_freshness(latest_history, weather.as_of),
        nearby_snowpack=SnowpackFreshness(
            station_triplet=snow.station_triplet if snow else None,
            observed_on=snow.observed_on if snow else None,
            status=age_status(local_day - snow.observed_on if snow else None, SNOWPACK_MAX_AGE),
        ),
    )


def assess_confidence(
    risks: Sequence[RiskLevel], freshness: DataFreshness, weather: TrailWeather
) -> ConditionsConfidence:
    known = sum(risk != "unknown" for risk in risks)
    precipitation = weather.station_precipitation_24h
    level: ConfidenceLevel
    if known == 0:
        level, reason = "unknown", "Available evidence did not support a hazard rating."
    elif (
        known == len(risks)
        and freshness.current_observation.status == "fresh"
        and freshness.station_history.status == "fresh"
        and freshness.nearby_snowpack.status == "fresh"
        and precipitation.complete
        and not weather.unavailable_components
    ):
        level, reason = "moderate", "Inputs were recent and complete, with conditions inferred from nearby stations."
    else:
        level, reason = "low", "Some hazard evidence was missing, stale, or incomplete."
    return ConditionsConfidence(
        level=level,
        reason=reason,
        assessed_hazards=known,
        total_hazards=len(risks),
        precipitation_measured_hours=precipitation.measured_hours,
    )
