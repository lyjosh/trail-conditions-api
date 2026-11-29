"""Elevation adjustments for air temperature estimates."""

from math import isfinite

STANDARD_LAPSE_RATE_C_PER_KM = 6.5


def adjust_temperature_c(
    temperature_c: float | None,
    reference_elevation_m: float | None,
    target_elevation_m: float | None,
) -> float | None:
    """Estimate air temperature at a different elevation with a fixed lapse rate."""
    if temperature_c is None or reference_elevation_m is None or target_elevation_m is None:
        return None
    if not all(isfinite(value) for value in (temperature_c, reference_elevation_m, target_elevation_m)):
        return None
    difference_km = (target_elevation_m - reference_elevation_m) / 1000
    return round(temperature_c - STANDARD_LAPSE_RATE_C_PER_KM * difference_km, 1)
