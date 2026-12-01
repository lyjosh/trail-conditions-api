"""Summarize official road reports for vehicle access to a trailhead."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from trail_conditions.http_client import UpstreamError
from trail_conditions.roads import OLYMPIC_ROADS, RAINIER_ROADS, RoadClient, RoadSegmentReport, RoadStatus

TRAIL_ROAD_SOURCES = {"hurricane-hill": OLYMPIC_ROADS, "skyline-trail-loop": RAINIER_ROADS}
RATTLESNAKE_ACCESS_URL = (
    "https://www.seattle.gov/utilities/protecting-our-environment/"
    "our-water-sources/cedar-river-watershed/recreation-areas-and-trails"
)
RoadSourceStatus = Literal["available", "partial", "unavailable", "unsupported"]


class TrailheadAccess(BaseModel):
    trail_slug: str
    checked_at: datetime
    access_mode: Literal["vehicle"] = "vehicle"
    status: RoadStatus
    source_status: RoadSourceStatus
    source_url: str | None
    roads: list[RoadSegmentReport]


class AccessService:
    def __init__(self, roads: RoadClient) -> None:
        self._roads = roads

    async def report(self, trail_slug: str, as_of: datetime) -> TrailheadAccess:
        source = TRAIL_ROAD_SOURCES.get(trail_slug)
        if source is None:
            return TrailheadAccess(
                trail_slug=trail_slug,
                checked_at=as_of,
                status="unknown",
                source_status="unsupported",
                source_url=RATTLESNAKE_ACCESS_URL if trail_slug == "rattlesnake-ledge" else None,
                roads=[],
            )
        try:
            roads = await self._roads.reports(source)
        except UpstreamError:
            roads = [RoadSegmentReport(name=name, status="unknown") for name in source.segment_names]

        known = sum(road.status != "unknown" for road in roads)
        source_status: RoadSourceStatus = "unavailable"
        if known > 0:
            source_status = "available" if known == len(roads) else "partial"
        return TrailheadAccess(
            trail_slug=trail_slug,
            checked_at=as_of,
            status=combine_road_statuses(roads),
            source_status=source_status,
            source_url=source.url,
            roads=roads,
        )


def combine_road_statuses(roads: list[RoadSegmentReport]) -> RoadStatus:
    statuses = {road.status for road in roads}
    if "reported_closed" in statuses:
        return "reported_closed"
    if not statuses or "unknown" in statuses:
        return "unknown"
    if "variable" in statuses:
        return "variable"
    return "reported_open"
