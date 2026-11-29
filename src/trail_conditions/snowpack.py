"""Nearby USDA NRCS SNOTEL readings for trails with a documented match."""

from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite

from pydantic import BaseModel

from trail_conditions.http_client import JsonClient, UpstreamError

AWDB_DATA_URL = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data"


@dataclass(frozen=True)
class SnowStation:
    triplet: str
    name: str


TRAIL_SNOW_STATIONS = {
    "hurricane-hill": SnowStation("974:WA:SNTL", "Waterhole"),
    "skyline-trail-loop": SnowStation("679:WA:SNTL", "Paradise"),
}


class SnowpackReading(BaseModel):
    station_triplet: str
    station_name: str
    observed_on: date
    snow_depth_mm: float | None
    snow_water_equivalent_mm: float | None


class SnowpackClient:
    def __init__(self, http: JsonClient) -> None:
        self._http = http

    async def recent(self, station: SnowStation, through: date) -> SnowpackReading | None:
        begin = through - timedelta(days=6)
        payload = await self._http.get(
            AWDB_DATA_URL,
            params={
                "stationTriplets": station.triplet,
                "elements": "WTEQ,SNWD",
                "duration": "DAILY",
                "beginDate": begin.isoformat(),
                "endDate": through.isoformat(),
            },
        )
        if not isinstance(payload, list):
            raise UpstreamError("USDA snowpack response was not a JSON array.")
        readings = readings_by_date(payload, station, begin, through)
        if not readings:
            return None
        latest = max(readings)
        return SnowpackReading(
            station_triplet=station.triplet,
            station_name=station.name,
            observed_on=latest,
            snow_depth_mm=readings[latest].get("SNWD"),
            snow_water_equivalent_mm=readings[latest].get("WTEQ"),
        )


def readings_by_date(
    payload: list[object], station: SnowStation, begin: date, end: date
) -> dict[date, dict[str, float]]:
    readings: dict[date, dict[str, float]] = {}
    for series in payload:
        if not isinstance(series, dict) or series.get("stationTriplet") != station.triplet:
            continue
        data = series.get("data")
        if not isinstance(data, list):
            raise UpstreamError("USDA snowpack response did not provide station data.")
        for element in data:
            if not isinstance(element, dict) or not isinstance(element.get("stationElement"), dict):
                continue
            meta = element["stationElement"]
            code, values = meta.get("elementCode"), element.get("values")
            if code not in ("WTEQ", "SNWD") or meta.get("storedUnitCode") != "in":
                continue
            if not isinstance(values, list):
                continue
            for point in values:
                if not isinstance(point, dict) or not isinstance(point.get("date"), str):
                    continue
                try:
                    day = date.fromisoformat(point["date"])
                except ValueError:
                    continue
                amount = point.get("value")
                if begin <= day <= end and type(amount) in (int, float) and isfinite(amount) and amount >= 0:
                    readings.setdefault(day, {})[code] = round(amount * 25.4, 1)
    return readings
