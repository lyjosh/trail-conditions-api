"""Pacific-time solar and daylight estimates for Washington trailheads."""

from datetime import date, datetime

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
