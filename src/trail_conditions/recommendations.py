"""Clothing and equipment suggestions based on estimated trail conditions."""

from pydantic import BaseModel

from trail_conditions.conditions import TrailConditions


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
