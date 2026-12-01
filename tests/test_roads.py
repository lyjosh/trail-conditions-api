from datetime import date

import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from trail_conditions.roads import OLYMPIC_ROADS, RAINIER_ROADS, RoadClient, parse_road_report


@pytest.mark.anyio
async def test_nps_client_reads_exact_olympic_road_rows() -> None:
    def upstream(request: Request) -> Response:
        assert str(request.url) == OLYMPIC_ROADS.url
        assert request.headers["accept"] == "text/html"
        return Response(200, text=(
            "<table><tr><th>Hurricane Ridge Road</th><td>Variable - See Alerts</td><td>11/5/26</td></tr>"
            "<tr><td>Hurricane Hill Road</td><td><b>Closed</b></td><td>11/3/26</td></tr>"
            "<tr><td>Hurricane Hill Road parking spur</td><td>Open</td></tr></table>"
        ))

    async with AsyncClient(transport=MockTransport(upstream)) as http:
        ridge, hill = await RoadClient(http).reports(OLYMPIC_ROADS)

    assert ridge.status == "variable"
    assert hill.status == "reported_closed"
    assert hill.reported_on == date(2026, 11, 3)


def test_nps_client_reports_rainier_gate_restrictions_and_missing_rows() -> None:
    html = (
        "<h3>Road Status - Updated November 18, 2026</h3><table>"
        "<tr><td>Longmire to Paradise</td><td>OPEN - Check <a>Alerts</a> for daily gate status.</td></tr>"
        "</table>"
    )
    entrance, paradise = parse_road_report(html, RAINIER_ROADS)

    assert entrance.status == "unknown"
    assert paradise.status == "variable"
    assert paradise.reported_on == date(2026, 11, 18)


def test_conflicting_road_rows_remain_unknown() -> None:
    html = (
        "<table><tr><td>Hurricane Hill Road</td><td>Open</td></tr>"
        "<tr><td>Hurricane Hill Road</td><td>Closed</td></tr></table>"
    )
    assert parse_road_report(html, OLYMPIC_ROADS)[1].status == "unknown"
