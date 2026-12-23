"""Read local OpenStreetMap extracts into a separate ODbL candidate file."""

from collections.abc import Iterator
from datetime import datetime
from math import isfinite
from pathlib import Path
from typing import Any

from trail_conditions.catalog.schemas import Position, Source
from trail_conditions.ingest.candidates import feature


def numeric_elevation(value: str | None) -> float | None:
    try:
        meters = float(value) if value is not None else None
    except ValueError:
        return None
    return meters if meters is not None and isfinite(meters) else None


def read_osm(path: Path, retrieved_at: datetime) -> Iterator[dict[str, Any]]:
    import osmium

    if not path.is_file() or not path.name.lower().endswith((".osm", ".osm.pbf")):
        raise ValueError("Select a local .osm.pbf extract or .osm fixture")

    def source(kind: str, identifier: int) -> Source:
        return Source(
            source="OpenStreetMap", source_id=f"{kind}/{identifier}",
            source_url=f"https://www.openstreetmap.org/{kind}/{identifier}",
            license="ODbL-1.0", retrieved_at=retrieved_at,
        )

    relations: dict[int, tuple[str | None, list[tuple[str, int, str]]]] = {}
    needed_ways: set[int] = set()
    for relation in osmium.FileProcessor(path, entities=osmium.osm.RELATION):
        if relation.tags.get("type") not in {"route", "superroute"} or relation.tags.get("route") not in {
            "hiking", "foot",
        }:
            continue
        members = [(member.type, member.ref, member.role) for member in relation.members]
        relations[relation.id] = (relation.tags.get("name"), members)
        needed_ways.update(ref for member_type, ref, _ in members if member_type == "w")

    lines: dict[int, list[Position]] = {}
    entities = osmium.osm.NODE | osmium.osm.WAY
    for item in osmium.FileProcessor(path, entities=entities).with_locations():
        name = item.tags.get("name")
        if item.is_node():
            if item.tags.get("natural") == "peak":
                kind = "peak"
            elif item.tags.get("tourism") == "viewpoint":
                kind = "viewpoint"
            elif (item.tags.get("highway") == "trailhead" or
                  item.tags.get("information") == "trailhead"):
                kind = "trailhead"
            else:
                continue
            if item.location.valid():
                point = {"type": "Point", "coordinates": (item.location.lon, item.location.lat)}
                yield feature(point, kind, name, source("node", item.id),
                              elevation_m=numeric_elevation(item.tags.get("ele")))
            continue

        highway = item.tags.get("highway")
        if highway not in {"path", "footway", "steps", "bridleway"} and item.id not in needed_ways:
            continue
        if len(item.nodes) < 2 or any(not node.location.valid() for node in item.nodes):
            continue
        coordinates = [(node.location.lon, node.location.lat) for node in item.nodes]
        if len(set(coordinates)) < 2:
            continue
        if item.id in needed_ways:
            lines[item.id] = coordinates
        yield feature({"type": "LineString", "coordinates": coordinates}, "segment", name,
                      source("way", item.id), highway=highway, access=item.tags.get("access"),
                      foot=item.tags.get("foot"))

    for identifier, (name, members) in relations.items():
        way_refs = [ref for member_type, ref, _ in members if member_type == "w"]
        segments = [lines[ref] for ref in way_refs if ref in lines]
        complete = (
            bool(segments) and len(segments) == len(way_refs)
            and all(member_type != "r" for member_type, _, _ in members)
        )
        geometry = {"type": "MultiLineString", "coordinates": segments} if segments else None
        yield feature(
            geometry, "route_candidate", name, source("relation", identifier),
            members=[{"type": kind, "ref": ref, "role": role} for kind, ref, role in members],
            complete_members=complete,
        )
