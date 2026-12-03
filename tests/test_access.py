from datetime import UTC, datetime

import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions.access import AccessService
from trail_conditions.roads import RoadClient

AS_OF = datetime(2026, 12, 1, 19, tzinfo=UTC)
pytestmark = pytest.mark.anyio


async def test_known_closure_is_visible_even_when_another_road_status_is_missing() -> None:
    html = "<table><tr><td>Hurricane Hill Road</td><td>Closed</td></tr></table>"
    async with AsyncClient(transport=MockTransport(lambda request: Response(200, text=html))) as client:
        report = await AccessService(RoadClient(client)).report("hurricane-hill", AS_OF)

    assert report.access_mode == "vehicle"
    assert report.status == "reported_closed"
    assert report.source_status == "partial"
    assert [road.status for road in report.roads] == ["unknown", "reported_closed"]


async def test_provider_failure_and_unsupported_trail_remain_distinguishable() -> None:
    hosts: list[str] = []

    def upstream(request: Request) -> Response:
        hosts.append(request.url.host)
        return Response(503)

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        service = AccessService(RoadClient(client))
        failure = await service.report("skyline-trail-loop", AS_OF)
        unsupported = await service.report("rattlesnake-ledge", AS_OF)

    assert hosts == ["www.nps.gov", "www.nps.gov"]
    assert failure.status == unsupported.status == "unknown"
    assert failure.source_status == "unavailable"
    assert unsupported.source_status == "unsupported"
    assert unsupported.source_url is not None
