"""Planning estimates from trail geometry and local daylight."""

from math import ceil, isfinite

DEFAULT_PACE_KMH = 4.0
ASCENT_METERS_PER_HOUR = 600


def estimate_hike_minutes(distance_km: float, ascent_m: int, pace_kmh: float = DEFAULT_PACE_KMH) -> int:
    """Estimate moving time from route length and cumulative ascent."""
    if not isfinite(distance_km) or distance_km <= 0:
        raise ValueError("Route distance must be positive and finite.")
    if ascent_m < 0:
        raise ValueError("Cumulative ascent must be nonnegative.")
    if not isfinite(pace_kmh) or pace_kmh <= 0:
        raise ValueError("Pace must be positive and finite.")
    return ceil(60 * (distance_km / pace_kmh + ascent_m / ASCENT_METERS_PER_HOUR))
