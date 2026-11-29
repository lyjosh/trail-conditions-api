"""National Weather Service lookup and weather data."""

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from trail_conditions.http_client import JsonClient, UpstreamError

NWS_BASE = "https://api.weather.gov"


@dataclass(frozen=True)
class GridPoint:
    hourly_url: str
    stations_url: str


class NWSClient:
    def __init__(self, http: JsonClient, user_agent: str) -> None:
        self._http = http
        self._headers = {"Accept": "application/geo+json", "User-Agent": user_agent}

    async def _get(
        self, url: str, *, params: dict[str, str | int | float] | None = None
    ) -> dict[str, Any]:
        try:
            target = urlsplit(url)
        except ValueError as error:
            raise UpstreamError("NWS supplied a malformed link.") from error
        if target.scheme != "https" or target.netloc != "api.weather.gov":
            raise UpstreamError("NWS supplied a link outside api.weather.gov.")
        payload = await self._http.get(url, params=params, headers=self._headers)
        if not isinstance(payload, dict):
            raise UpstreamError("NWS response was not a JSON object.")
        return payload

    async def point(self, latitude: float, longitude: float) -> GridPoint:
        payload = await self._get(f"{NWS_BASE}/points/{latitude:.4f},{longitude:.4f}")
        props = properties(payload)
        hourly, stations = props.get("forecastHourly"), props.get("observationStations")
        if not isinstance(hourly, str) or not isinstance(stations, str):
            raise UpstreamError("NWS point response did not provide grid links.")
        return GridPoint(hourly_url=hourly, stations_url=stations)


def properties(payload: dict[str, Any]) -> dict[str, Any]:
    props = payload.get("properties")
    if not isinstance(props, dict):
        raise UpstreamError("NWS response did not provide properties.")
    return props
