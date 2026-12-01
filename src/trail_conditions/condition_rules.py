"""Temperature signals and hazard rules for the conditions engine."""

from collections.abc import Iterable
from datetime import datetime, timedelta
from math import isfinite
from typing import Literal

from pydantic import BaseModel

from trail_conditions.nws import WeatherObservation
from trail_conditions.temperature import adjust_temperature_c

TemperatureBand = Literal["freezing", "near_freezing", "above_freezing", "unknown"]
MAX_TEMPERATURE_GAP = timedelta(hours=3)


class TemperatureSignal(BaseModel):
    celsius: float | None
    band: TemperatureBand


def analyze_temperature(celsius: float | None) -> TemperatureSignal:
    if celsius is None or not isfinite(celsius):
        return TemperatureSignal(celsius=None, band="unknown")
    if celsius <= 0:
        return TemperatureSignal(celsius=celsius, band="freezing")
    if celsius <= 2:
        return TemperatureSignal(celsius=celsius, band="near_freezing")
    return TemperatureSignal(celsius=celsius, band="above_freezing")


class FreezeThawSignal(BaseModel):
    comparable_pairs: int
    thaws: int
    refreezes: int


def detect_freeze_thaw(
    history: Iterable[WeatherObservation],
    station_elevation_m: float | None,
    target_elevation_m: float | None,
) -> FreezeThawSignal:
    pairs = thaws = refreezes = 0
    previous: tuple[datetime, bool] | None = None
    for sample in sorted(history, key=lambda item: item.observed_at):
        celsius = adjust_temperature_c(sample.temperature_c, station_elevation_m, target_elevation_m)
        if celsius is None or -0.5 < celsius < 0.5:
            continue
        frozen = celsius < 0
        if previous is not None:
            earlier, was_frozen = previous
            gap = sample.observed_at - earlier
            if gap <= timedelta(0):
                continue
            if gap <= MAX_TEMPERATURE_GAP:
                pairs += 1
                thaws += int(was_frozen and not frozen)
                refreezes += int(not was_frozen and frozen)
        previous = (sample.observed_at, frozen)
    return FreezeThawSignal(comparable_pairs=pairs, thaws=thaws, refreezes=refreezes)
