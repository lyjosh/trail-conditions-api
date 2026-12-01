"""Build a same-day recommendation from daylight, conditions, and access."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from trail_conditions.access import TrailheadAccess
from trail_conditions.conditions import TrailConditions
from trail_conditions.daylight import DaylightEstimate, calculate_solar_times, estimate_daylight
from trail_conditions.planning import HikingWindow, daylight_hiking_window, estimate_hike_minutes
from trail_conditions.schemas import TrailRead
from trail_conditions.weather import PACIFIC


class Recommendation(BaseModel):
    item: str
    reason: str


def clothing_recommendations(conditions: TrailConditions) -> list[Recommendation]:
    suggestions = [
        Recommendation(item="Moisture-wicking layers", reason="Layers adapt to exertion and changes in temperature."),
        Recommendation(item="Waterproof windproof shell", reason="A shell provides a layer against rain and wind."),
    ]
    temperatures = [
        conditions.trailhead.air_temperature.celsius, conditions.high_point.air_temperature.celsius
    ]
    known_temperatures = [temperature for temperature in temperatures if temperature is not None]
    if known_temperatures and min(known_temperatures) <= 5:
        suggestions.append(Recommendation(
            item="Insulating layer, warm hat, and gloves",
            reason="At least one point on the route has a cold air-temperature estimate.",
        ))
    elif len(known_temperatures) < len(temperatures):
        suggestions.append(Recommendation(
            item="Spare insulating layer",
            reason="Temperature evidence is incomplete across the route.",
        ))
    return suggestions


WindowStatus = Literal[
    "daylight_window",
    "insufficient_daylight",
    "daylight_unavailable",
    "road_closure_reported",
    "high_condition_concern",
]


class TrailRecommendation(BaseModel):
    trail_slug: str
    estimated_at: datetime
    assumed_pace_kmh: float
    estimated_moving_minutes: int
    daylight: DaylightEstimate
    window_status: WindowStatus
    start_window: HikingWindow | None
    clothing: list[Recommendation]
    equipment: list[Recommendation]
    conditions: TrailConditions
    access: TrailheadAccess


def build_recommendation(
    trail: TrailRead,
    conditions: TrailConditions,
    access: TrailheadAccess,
    as_of: datetime,
    pace_kmh: float,
) -> TrailRecommendation:
    local_day = as_of.astimezone(PACIFIC).date()
    solar = calculate_solar_times(trail.latitude, trail.longitude, local_day)
    daylight = estimate_daylight(solar, as_of)
    duration = estimate_hike_minutes(trail.distance_km, trail.elevation_gain_m, pace_kmh)
    window: HikingWindow | None = None
    status: WindowStatus
    if access.status == "reported_closed":
        status = "road_closure_reported"
    elif conditions.overall == "high_concern":
        status = "high_condition_concern"
    elif daylight.total_minutes is None:
        status = "daylight_unavailable"
    else:
        window = daylight_hiking_window(daylight, duration, as_of)
        status = "daylight_window" if window is not None else "insufficient_daylight"
    return TrailRecommendation(
        trail_slug=trail.slug,
        estimated_at=as_of,
        assumed_pace_kmh=pace_kmh,
        estimated_moving_minutes=duration,
        daylight=daylight,
        window_status=status,
        start_window=window,
        clothing=clothing_recommendations(conditions),
        equipment=equipment_recommendations(conditions),
        conditions=conditions,
        access=access,
    )


def equipment_recommendations(conditions: TrailConditions) -> list[Recommendation]:
    suggestions = [
        Recommendation(item="Offline map and backup navigation", reason="Mobile coverage can vary along the route."),
        Recommendation(item="Headlamp and spare batteries", reason="A delay can extend a hike beyond available daylight."),
        Recommendation(item="Food, water, and first aid kit", reason="Carry supplies for the route and unexpected delays."),
    ]
    locations = (conditions.trailhead, conditions.high_point)
    elevated = ("moderate", "high")
    if any(location.ice.level in elevated or location.snow.level in elevated for location in locations):
        suggestions.append(Recommendation(
            item="Traction suited to the terrain",
            reason="One or more locations have an elevated ice or snow estimate.",
        ))
    if any(location.mud.level in elevated for location in locations):
        suggestions.append(Recommendation(
            item="Footwear with good tread",
            reason="Recent moisture or thaw suggests potentially muddy footing.",
        ))
    return suggestions
