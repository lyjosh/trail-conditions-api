"""Temperature signals and hazard rules for the conditions engine."""

from collections.abc import Iterable
from datetime import datetime, timedelta
from math import isfinite
from typing import Literal

from pydantic import BaseModel

from trail_conditions.nws import WeatherObservation
from trail_conditions.precipitation import PrecipitationSummary
from trail_conditions.snowpack import SnowpackReading
from trail_conditions.temperature import adjust_temperature_c

TemperatureBand = Literal["freezing", "near_freezing", "above_freezing", "unknown"]
RiskLevel = Literal["low", "moderate", "high", "unknown"]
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
    freezing_samples: int


def detect_freeze_thaw(
    history: Iterable[WeatherObservation],
    station_elevation_m: float | None,
    target_elevation_m: float | None,
) -> FreezeThawSignal:
    pairs = thaws = refreezes = freezing_samples = 0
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
        freezing_samples += int(frozen)
    return FreezeThawSignal(
        comparable_pairs=pairs, thaws=thaws, refreezes=refreezes, freezing_samples=freezing_samples
    )


class HazardRisk(BaseModel):
    level: RiskLevel
    reason: str


def assess_ice(
    temperature: TemperatureSignal, freeze_thaw: FreezeThawSignal, precipitation: PrecipitationSummary
) -> HazardRisk:
    wet = precipitation.measured_mm is not None and precipitation.measured_mm > 0
    if wet and freeze_thaw.refreezes and temperature.band == "freezing":
        return HazardRisk(level="high", reason="Recent station precipitation, estimated refreezing, and freezing air.")
    if wet and (freeze_thaw.refreezes or temperature.band in ("freezing", "near_freezing")):
        return HazardRisk(level="moderate", reason="Recent station precipitation and a freezing or refreezing signal.")
    if (
        temperature.band == "above_freezing"
        and freeze_thaw.comparable_pairs
        and not freeze_thaw.freezing_samples
        and precipitation.complete
        and precipitation.measured_mm == 0
    ):
        return HazardRisk(level="low", reason="Comparable adjusted readings were above freezing and the station reported a dry window.")
    return HazardRisk(level="unknown", reason="Temperature and moisture evidence are insufficient to assess ice.")


def has_nearby_snow(snowpack: SnowpackReading | None) -> bool:
    return snowpack is not None and any(
        amount is not None and amount > 0
        for amount in (snowpack.snow_depth_mm, snowpack.snow_water_equivalent_mm)
    )


def assess_snow(temperature: TemperatureSignal, snowpack: SnowpackReading | None) -> HazardRisk:
    if snowpack is None:
        return HazardRisk(level="unknown", reason="No recent nearby snow station reading is available.")
    depth, water = snowpack.snow_depth_mm, snowpack.snow_water_equivalent_mm
    substantial_snow = (depth is not None and depth >= 100) or (water is not None and water >= 25)
    if substantial_snow and temperature.band in ("freezing", "near_freezing"):
        return HazardRisk(level="high", reason="The nearby station reported snowpack and estimated air is near or below freezing.")
    if has_nearby_snow(snowpack):
        return HazardRisk(level="moderate", reason="The nearby snow station reported snowpack.")
    if depth == 0 and water == 0 and temperature.band == "above_freezing":
        return HazardRisk(level="low", reason="The nearby station reported zero depth and water equivalent, with above-freezing estimated air.")
    return HazardRisk(level="unknown", reason="Snowpack or air-temperature evidence is incomplete.")


def assess_mud(
    temperature: TemperatureSignal,
    freeze_thaw: FreezeThawSignal,
    precipitation: PrecipitationSummary,
    snowpack: SnowpackReading | None,
) -> HazardRisk:
    wet = precipitation.measured_mm
    above_zero = temperature.band in ("above_freezing", "near_freezing")
    if above_zero and wet is not None and wet >= 10:
        return HazardRisk(level="high", reason="The station measured substantial precipitation and estimated air is above freezing.")
    if above_zero and wet is not None and wet > 0:
        return HazardRisk(level="moderate", reason="The station measured precipitation and estimated air is above freezing.")
    if above_zero and freeze_thaw.thaws and has_nearby_snow(snowpack):
        return HazardRisk(level="moderate", reason="An estimated thaw and nearby snowpack suggest possible meltwater.")
    if (
        temperature.band == "above_freezing"
        and precipitation.complete
        and wet == 0
        and freeze_thaw.comparable_pairs
        and not freeze_thaw.thaws
        and not has_nearby_snow(snowpack)
    ):
        return HazardRisk(level="low", reason="The station reported a dry window and the available readings showed no recent thaw.")
    return HazardRisk(level="unknown", reason="Recent moisture or thaw evidence is insufficient to assess mud.")


class WindExposure(BaseModel):
    station_wind_speed_kmh: float | None
    station_wind_gust_kmh: float | None
    risk: HazardRisk


def assess_wind(observation: WeatherObservation | None) -> WindExposure:
    sustained = observation.wind_speed_kmh if observation is not None else None
    gust = observation.wind_gust_kmh if observation is not None else None
    if (sustained is not None and sustained >= 50) or (gust is not None and gust >= 65):
        risk = HazardRisk(level="high", reason="The nearby weather station reported strong winds.")
    elif (sustained is not None and sustained >= 30) or (gust is not None and gust >= 40):
        risk = HazardRisk(level="moderate", reason="The nearby weather station reported elevated winds.")
    elif sustained is not None and gust is not None:
        risk = HazardRisk(level="low", reason="The station reported winds below the model thresholds.")
    else:
        risk = HazardRisk(level="unknown", reason="Recent sustained wind or gust measurements are missing.")
    return WindExposure(station_wind_speed_kmh=sustained, station_wind_gust_kmh=gust, risk=risk)
