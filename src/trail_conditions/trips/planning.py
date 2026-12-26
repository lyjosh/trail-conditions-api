"""Date-scoped daylight estimates and warnings with explicit evidence types."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel

from trail_conditions.access import TrailheadAccess
from trail_conditions.conditions import TrailConditions
from trail_conditions.daylight import SolarTimes, calculate_solar_times, estimate_daylight
from trail_conditions.planning import HikingWindow, daylight_hiking_window, estimate_hike_minutes
from trail_conditions.schemas import TrailRead
from trail_conditions.weather import PACIFIC, TrailForecast


WarningKind = Literal["official_access", "condition_estimate", "data_availability", "daylight"]
Severity = Literal["info", "caution", "critical"]


class PlanningWarning(BaseModel):
    code: str
    kind: WarningKind
    severity: Severity
    message: str


class TripPlan(BaseModel):
    planned_on: date | None
    scope: Literal["undated", "today", "future", "past"]
    estimated_moving_minutes: int
    daylight: SolarTimes | None
    daylight_window: HikingWindow | None
    forecast_status: Literal["available", "unavailable", "out_of_range", "stale", "unconfirmed"]
    warnings: list[PlanningWarning]


def scope_forecast(
    forecast: TrailForecast | None, day: date | None, now: datetime,
) -> tuple[TrailForecast | None, Literal["available", "unavailable", "out_of_range", "stale", "unconfirmed"]]:
    if forecast is None:
        return None, "unavailable"
    start, end = now, None
    if day is not None:
        start = max(now, datetime.combine(day, time.min, tzinfo=PACIFIC))
        end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=PACIFIC)
    periods = [period for period in forecast.periods
               if period.ends_at > start and (end is None or period.starts_at < end)]
    if not periods:
        return None, "out_of_range"
    scoped = forecast.model_copy(update={"periods": periods})
    if forecast.updated_at is None or forecast.updated_at > now:
        return scoped, "unconfirmed"
    if now - forecast.updated_at > timedelta(hours=12):
        return scoped, "stale"
    return scoped, "available"


def build_trip_plan(
    trail: TrailRead, day: date | None, start: time | None, pace: float, now: datetime,
    forecast: TrailForecast | None, estimate: TrailConditions | None, road: TrailheadAccess | None,
) -> tuple[TripPlan, TrailForecast | None]:
    today = now.astimezone(PACIFIC).date()
    scope = "undated" if day is None else "today" if day == today else "future" if day > today else "past"
    duration = estimate_hike_minutes(trail.distance_km, trail.elevation_gain_m, pace)
    scoped_forecast, forecast_status = scope_forecast(forecast, day, now)
    warnings: list[PlanningWarning] = []

    def warn(code: str, kind: WarningKind,
             severity: Severity, message: str) -> None:
        warnings.append(PlanningWarning(code=code, kind=kind, severity=severity, message=message))

    if road is not None and road.status == "reported_closed":
        warn("road_closed", "official_access", "critical", "The current official road report lists a closure. Check with the land manager before travel.")
    elif road is not None and road.status == "variable":
        warn("road_variable", "official_access", "caution", "The current official road report lists variable vehicle access.")
    elif road is None or road.status == "unknown" or road.source_status != "available":
        warn("road_unconfirmed", "data_availability", "caution", "A complete vehicle access report is unavailable.")
    if estimate is not None and estimate.overall in {"high_concern", "elevated_concern"}:
        warn("hazard_estimate", "condition_estimate", "caution", "The current snapshot indicates elevated trail hazards. Conditions can change.")
    if estimate is None or estimate.overall == "insufficient_data":
        warn("conditions_incomplete", "data_availability", "caution", "There is insufficient evidence for a current trail condition rating.")
    if estimate is not None and (estimate.data_freshness.current_observation.status != "fresh"
                                 or now - estimate.estimated_at > timedelta(hours=3)):
        warn("observation_not_current", "data_availability", "caution", "Station observations are stale or unavailable.")
    if forecast_status in {"stale", "unconfirmed"}:
        warn("forecast_freshness", "data_availability", "caution", "Forecast freshness could not be confirmed. Check for an updated forecast.")
    elif forecast_status != "available":
        warn("forecast_missing", "data_availability", "info", "There is no usable hourly forecast for this plan.")

    solar = window = None
    if day is not None:
        solar = calculate_solar_times(trail.latitude, trail.longitude, day)
        midnight = datetime.combine(day, time.min, tzinfo=PACIFIC)
        if scope != "past":
            reference = now if scope == "today" else midnight
            window = daylight_hiking_window(estimate_daylight(solar, reference), duration, reference)
            if window is None:
                warn("daylight_window", "daylight", "caution", "A buffered daylight window is unavailable for the estimated moving time.")
            elif start is not None:
                planned_start = datetime.combine(day, start, tzinfo=PACIFIC).astimezone(UTC)
                if not window.earliest_start_at.astimezone(UTC) <= planned_start <= window.latest_start_at.astimezone(UTC):
                    warn("start_outside_window", "daylight", "caution", "The planned start falls outside the buffered daylight estimate.")
    return TripPlan(
        planned_on=day, scope=scope, estimated_moving_minutes=duration, daylight=solar,
        daylight_window=window, forecast_status=forecast_status, warnings=warnings,
    ), scoped_forecast
