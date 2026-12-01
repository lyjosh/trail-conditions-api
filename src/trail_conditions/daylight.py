"""Pacific-time solar and daylight estimates for Washington trailheads."""

from datetime import UTC, date, datetime

from astral import Observer
from astral.sun import sunrise, sunset
from pydantic import BaseModel

from trail_conditions.weather import PACIFIC


class SolarTimes(BaseModel):
    local_date: date
    sunrise_at: datetime | None
    sunset_at: datetime | None


def calculate_solar_times(latitude: float, longitude: float, day: date) -> SolarTimes:
    observer = Observer(latitude=latitude, longitude=longitude)
    try:
        rise = sunrise(observer, date=day, tzinfo=PACIFIC)
        setting = sunset(observer, date=day, tzinfo=PACIFIC)
    except ValueError:
        return SolarTimes(local_date=day, sunrise_at=None, sunset_at=None)
    return SolarTimes(local_date=day, sunrise_at=rise, sunset_at=setting)


class DaylightEstimate(SolarTimes):
    total_minutes: int | None
    remaining_minutes: int | None


def estimate_daylight(solar: SolarTimes, as_of: datetime) -> DaylightEstimate:
    if as_of.utcoffset() is None:
        raise ValueError("Daylight calculation requires a timezone-aware timestamp.")
    if solar.sunrise_at is None or solar.sunset_at is None:
        return DaylightEstimate(**solar.model_dump(), total_minutes=None, remaining_minutes=None)

    rise = solar.sunrise_at.astimezone(UTC)
    setting = solar.sunset_at.astimezone(UTC)
    total_minutes = max(0, int((setting - rise).total_seconds() // 60))
    remaining = setting - max(rise, as_of.astimezone(UTC))
    return DaylightEstimate(
        **solar.model_dump(),
        total_minutes=total_minutes,
        remaining_minutes=max(0, int(remaining.total_seconds() // 60)),
    )
