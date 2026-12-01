"""Provider-independent trail conditions estimates."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from trail_conditions.nws import Station
from trail_conditions.weather import Component, TrailWeather


class TrailConditions(BaseModel):
    trail_slug: str
    estimated_at: datetime
    data_kind: Literal["estimate"] = "estimate"
    observation_station: Station | None
    unavailable_weather_components: list[Component]


def estimate_conditions(weather: TrailWeather) -> TrailConditions:
    """Build a deterministic estimate from a normalized weather snapshot."""
    return TrailConditions(
        trail_slug=weather.trail_slug,
        estimated_at=weather.as_of,
        observation_station=weather.station,
        unavailable_weather_components=weather.unavailable_components,
    )
