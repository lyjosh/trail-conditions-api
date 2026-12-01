"""Temperature signals and hazard rules for the conditions engine."""

from math import isfinite
from typing import Literal

from pydantic import BaseModel

TemperatureBand = Literal["freezing", "near_freezing", "above_freezing", "unknown"]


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
