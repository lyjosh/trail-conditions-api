"""Summarize non-overlapping NWS one-hour precipitation measurements."""

from collections.abc import Iterable
from datetime import datetime, timedelta
from math import isfinite

from pydantic import BaseModel

from trail_conditions.nws import WeatherObservation

ONE_HOUR = timedelta(hours=1)


class PrecipitationSummary(BaseModel):
    starts_at: datetime
    ends_at: datetime
    measured_mm: float | None
    measured_hours: int
    complete: bool


def summarize_precipitation(
    observations: Iterable[WeatherObservation], start: datetime, end: datetime
) -> PrecipitationSummary:
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise ValueError("Precipitation requires an increasing, timezone-aware time range.")
    newest_first = sorted(observations, key=lambda item: item.observed_at, reverse=True)
    next_end = end
    readings: list[float] = []
    for observation in newest_first:
        amount = observation.precipitation_last_hour_mm
        interval_start = observation.observed_at - ONE_HOUR
        if interval_start < start:
            break
        if observation.observed_at > next_end:
            continue
        if amount is None or not isfinite(amount) or amount < 0:
            continue
        readings.append(amount)
        next_end = interval_start
    return PrecipitationSummary(
        starts_at=start,
        ends_at=end,
        measured_mm=round(sum(readings), 2) if readings else None,
        measured_hours=len(readings),
        complete=ONE_HOUR * len(readings) == end - start,
    )
