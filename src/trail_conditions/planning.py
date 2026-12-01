"""Planning estimates from trail geometry and local daylight."""

from datetime import UTC, datetime, timedelta
from math import ceil, isfinite

from pydantic import BaseModel

from trail_conditions.daylight import DaylightEstimate
from trail_conditions.weather import PACIFIC

DEFAULT_PACE_KMH = 4.0
ASCENT_METERS_PER_HOUR = 600
DAYLIGHT_BUFFER_MINUTES = 30


def estimate_hike_minutes(distance_km: float, ascent_m: int, pace_kmh: float = DEFAULT_PACE_KMH) -> int:
    """Estimate moving time from route length and cumulative ascent."""
    if not isfinite(distance_km) or distance_km <= 0:
        raise ValueError("Route distance must be positive and finite.")
    if ascent_m < 0:
        raise ValueError("Cumulative ascent must be nonnegative.")
    if not isfinite(pace_kmh) or pace_kmh <= 0:
        raise ValueError("Pace must be positive and finite.")
    return ceil(60 * (distance_km / pace_kmh + ascent_m / ASCENT_METERS_PER_HOUR))


class HikingWindow(BaseModel):
    earliest_start_at: datetime
    latest_start_at: datetime
    finish_by_at: datetime
    daylight_buffer_minutes: int = DAYLIGHT_BUFFER_MINUTES


def daylight_hiking_window(
    daylight: DaylightEstimate, duration_minutes: int, as_of: datetime
) -> HikingWindow | None:
    if as_of.utcoffset() is None or duration_minutes <= 0:
        raise ValueError("A hiking window requires a positive duration and timezone-aware timestamp.")
    if daylight.sunrise_at is None or daylight.sunset_at is None:
        return None

    buffer = timedelta(minutes=DAYLIGHT_BUFFER_MINUTES)
    earliest = max(daylight.sunrise_at.astimezone(UTC) + buffer, as_of.astimezone(UTC))
    finish_by = daylight.sunset_at.astimezone(UTC) - buffer
    latest = finish_by - timedelta(minutes=duration_minutes)
    if latest < earliest:
        return None
    return HikingWindow(
        earliest_start_at=earliest.astimezone(PACIFIC),
        latest_start_at=latest.astimezone(PACIFIC),
        finish_by_at=finish_by.astimezone(PACIFIC),
    )
