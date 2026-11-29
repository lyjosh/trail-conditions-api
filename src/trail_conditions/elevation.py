"""USGS 3DEP point elevation lookups."""

from math import isfinite

from trail_conditions.http_client import JsonClient, UpstreamError

EPQS_URL = "https://epqs.nationalmap.gov/v1/json"


class ElevationClient:
    def __init__(self, http: JsonClient) -> None:
        self._http = http

    async def elevation_m(self, latitude: float, longitude: float) -> float | None:
        response = await self._http.get(
            EPQS_URL,
            params={"x": longitude, "y": latitude, "wkid": 4326, "units": "Meters"},
        )
        if not isinstance(response, dict) or "value" not in response:
            raise UpstreamError("USGS elevation response did not provide a value.")
        value = response["value"]
        if value is None:
            return None
        if type(value) not in (int, float, str):
            raise UpstreamError("USGS elevation value was not numeric.")
        try:
            meters = float(value)
        except ValueError as error:
            raise UpstreamError("USGS elevation value was not numeric.") from error
        if not isfinite(meters) or not -500 <= meters <= 9000:
            return None
        return round(meters, 1)
