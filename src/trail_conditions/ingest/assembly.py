"""Assemble explicitly reviewed segments without inventing gap connectors."""

from collections.abc import Iterable
from dataclasses import dataclass
import json
from pathlib import Path

from pydantic import TypeAdapter

from trail_conditions.catalog.schemas import Position, RouteType


@dataclass(frozen=True)
class Assembly:
    coordinates: list[Position]
    distance_m: float
    largest_join_m: float


def assemble_route(
    segments: Iterable[list[Position]], start: Position, route_type: RouteType, tolerance_m: float = 3,
) -> Assembly:
    from pyproj import Geod
    from shapely.geometry import LineString
    from shapely.strtree import STRtree

    if not 0.01 <= tolerance_m <= 20:
        raise ValueError("Join tolerance must be between 0.01 and 20 meters")
    geodesic = Geod(ellps="WGS84")

    def distance(left: Position, right: Position) -> float:
        return geodesic.inv(*left, *right)[2]

    paths: list[list[Position]] = []
    for segment in segments:
        cleaned = [point for index, point in enumerate(segment) if not index or point != segment[index - 1]]
        if len(cleaned) < 2:
            raise ValueError("A route segment requires two distinct vertices")
        paths.append(cleaned)
    if not paths or len(paths) > 500:
        raise ValueError("Select between 1 and 500 route segments")
    lines = [LineString(path) for path in paths]
    lookup = STRtree(lines)
    for i, line in enumerate(lines):
        if not line.is_simple:
            raise ValueError("Route segment overlaps or crosses itself")
        if any(line.intersection(lines[j]).length > 0 for j in lookup.query(line) if j > i):
            raise ValueError("Duplicate or overlapping route segments")

    # The first listed source segment sets the direction at a closed trailhead.
    first = paths.pop(0)
    if distance(start, first[-1]) < distance(start, first[0]):
        first.reverse()
    if distance(start, first[0]) > 250:
        raise ValueError("The first segment is too far from the reviewed trailhead")

    route = first
    largest_join = 0.0
    while paths:
        matches = []
        for index, line in enumerate(paths):
            start_gap = distance(route[-1], line[0])
            end_gap = distance(route[-1], line[-1])
            if min(start_gap, end_gap) <= tolerance_m:
                matches.append((index, end_gap < start_gap, min(start_gap, end_gap)))
        if not matches:
            raise ValueError("Selected route contains disconnected segments")
        exact_matches = [match for match in matches if match[2] < 0.01]
        matches = exact_matches or matches
        if len(matches) != 1:
            raise ValueError("Selected route branches; select only the reviewed itinerary")
        index, reverse, gap = matches[0]
        line = paths.pop(index)
        if reverse:
            line.reverse()
        # Keep the earlier endpoint and omit the next endpoint within the reviewed tolerance.
        largest_join = max(largest_join, gap)
        route.extend(line[1:])

    closing_gap = distance(route[0], route[-1])
    if route_type == "loop":
        if closing_gap > tolerance_m or len(set(route)) < 3:
            raise ValueError("Loop does not close at the trailhead")
        largest_join = max(largest_join, closing_gap)
        route[-1] = route[0]
    elif closing_gap <= tolerance_m:
        raise ValueError("Point-to-point and outbound paths require distinct termini")
    if not LineString(route).is_simple:
        raise ValueError("Route intersects or overlaps itself")
    if route_type == "out_and_back":
        route += route[-2::-1]
    if len(route) > 20000:
        raise ValueError("Route exceeds 20000 vertices")
    longitude, latitude = zip(*route, strict=True)
    return Assembly(route, geodesic.line_length(longitude, latitude), largest_join)


def candidate_segments(
    path: Path, member_ids: list[str], expected_source: str, expected_license: str,
) -> list[list[Position]]:
    if len(set(member_ids)) != len(member_ids):
        raise ValueError("A source member was selected more than once")
    collection = json.loads(path.read_bytes())
    if not isinstance(collection, dict) or collection.get("type") != "FeatureCollection":
        raise ValueError("Select a candidate GeoJSON FeatureCollection")
    members = {}
    for item in collection["features"]:
        properties = item["properties"]
        metadata = properties["provenance"]
        identifier = metadata["source_id"]
        if identifier in member_ids:
            if identifier in members:
                raise ValueError(f"Source member occurs more than once: {identifier}")
            if (metadata["source"], metadata["license"]) != (expected_source, expected_license):
                raise ValueError(f"Source and license do not match for {identifier}")
            if properties.get("complete_members") is False:
                raise ValueError(f"Source relation has incomplete members: {identifier}")
            members[identifier] = item["geometry"]

    adapter = TypeAdapter(list[Position])
    segments = []
    for identifier in member_ids:
        geometry = members.get(identifier)
        if not geometry:
            raise ValueError(f"Missing source segment: {identifier}")
        if geometry["type"] == "LineString":
            segments.append(adapter.validate_python(geometry["coordinates"]))
        elif geometry["type"] == "MultiLineString":
            segments.extend(adapter.validate_python(line) for line in geometry["coordinates"])
        else:
            raise ValueError(f"Source member is not line geometry: {identifier}")
    return segments
