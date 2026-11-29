from datetime import date

import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions.http_client import JsonClient
from trail_conditions.snowpack import SnowpackClient, TRAIL_SNOW_STATIONS

pytestmark = pytest.mark.anyio
STATION = TRAIL_SNOW_STATIONS["skyline-trail-loop"]


async def test_recent_snowpack_keeps_measurements_on_the_same_date() -> None:
    def upstream(request: Request) -> Response:
        assert request.url.params["stationTriplets"] == "679:WA:SNTL"
        assert request.url.params["elements"] == "WTEQ,SNWD"
        assert request.url.params["duration"] == "DAILY"
        assert request.url.params["beginDate"] == "2026-11-23"
        return Response(200, json=[{
            "stationTriplet": STATION.triplet,
            "data": [
                {
                    "stationElement": {"elementCode": "SNWD", "storedUnitCode": "in"},
                    "values": [{"date": "2026-11-28", "value": 2}],
                },
                {
                    "stationElement": {"elementCode": "WTEQ", "storedUnitCode": "in"},
                    "values": [{"date": "2026-11-29", "value": 0.5}],
                },
            ],
        }])

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        reading = await SnowpackClient(JsonClient(client)).recent(STATION, date(2026, 11, 29))

    assert reading is not None
    assert reading.observed_on == date(2026, 11, 29)
    assert reading.snow_water_equivalent_mm == 12.7
    assert reading.snow_depth_mm is None


async def test_empty_snowpack_response_remains_unknown() -> None:
    transport = MockTransport(lambda request: Response(200, json=[]))
    async with AsyncClient(transport=transport) as client:
        assert await SnowpackClient(JsonClient(client)).recent(STATION, date(2026, 11, 29)) is None
