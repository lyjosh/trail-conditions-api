"""Read road segment status from official National Park Service tables."""

from dataclasses import dataclass
from datetime import date, datetime
from re import fullmatch, match
from typing import Literal

from bs4 import BeautifulSoup
from httpx import AsyncClient
from pydantic import BaseModel

from trail_conditions.http_client import get_response

RoadStatus = Literal["reported_open", "reported_closed", "variable", "unknown"]


@dataclass(frozen=True)
class RoadSource:
    url: str
    segment_names: tuple[str, ...]
    date_column: bool = False


OLYMPIC_ROADS = RoadSource(
    url="https://www.nps.gov/olym/planyourvisit/current-road-conditions.htm",
    segment_names=("Hurricane Ridge Road", "Hurricane Hill Road"),
    date_column=True,
)
RAINIER_ROADS = RoadSource(
    url="https://www.nps.gov/mora/planyourvisit/road-status.htm",
    segment_names=("Nisqually Entrance to Longmire", "Longmire to Paradise"),
)


class RoadSegmentReport(BaseModel):
    name: str
    status: RoadStatus
    report_text: str | None = None
    reported_on: date | None = None


class RoadClient:
    def __init__(self, http: AsyncClient) -> None:
        self._http = http

    async def reports(self, source: RoadSource) -> list[RoadSegmentReport]:
        response = await get_response(self._http, source.url, headers={"Accept": "text/html"})
        return parse_road_report(response.text, source)


def parse_road_report(html: str, source: RoadSource) -> list[RoadSegmentReport]:
    page = BeautifulSoup(html, "html.parser")
    page_date = None if source.date_column else extract_page_date(page)
    wanted = {name.casefold(): name for name in source.segment_names}
    reports: dict[str, RoadSegmentReport] = {}
    for row in page.select("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) < 2:
            continue
        name = wanted.get(" ".join(cells[0].get_text(" ", strip=True).split()).casefold())
        if name is None:
            continue
        text = " ".join(cells[1].get_text(" ", strip=True).split())
        reported_on = page_date
        if source.date_column and len(cells) >= 3:
            reported_on = parse_date(cells[2].get_text(" ", strip=True), "%m/%d/%y")
        candidate = RoadSegmentReport(
            name=name, status=parse_road_status(text), report_text=text or None, reported_on=reported_on
        )
        if name in reports and reports[name] != candidate:
            # Conflicting duplicate rows leave the segment unresolved.
            candidate = RoadSegmentReport(name=name, status="unknown")
        reports[name] = candidate

    return [
        reports.get(name) or RoadSegmentReport(name=name, status="unknown")
        for name in source.segment_names
    ]


def extract_page_date(page: BeautifulSoup) -> date | None:
    for heading in page.find_all(["h2", "h3", "h4"]):
        updated = fullmatch(r"Road Status\s*[-–]\s*Updated\s+(.+)", heading.get_text(" ", strip=True))
        if updated is not None:
            return parse_date(updated[1], "%B %d, %Y")
    return None


def parse_date(value: str, pattern: str) -> date | None:
    try:
        return datetime.strptime(value, pattern).date()
    except ValueError:
        return None


def parse_road_status(text: str) -> RoadStatus:
    status = text.casefold()
    if match(r"closed\b", status):
        return "reported_closed"
    if status == "open":
        return "reported_open"
    if match(r"(?:open|variable|restricted|limited)\b", status):
        return "variable"
    return "unknown"
