"""Convert local vector files and authorized GPX tracks into source candidates."""

from collections.abc import Iterator
from math import isfinite
from pathlib import Path
from typing import Any

from trail_conditions.catalog.schemas import Source
from trail_conditions.ingest.candidates import feature


def read_vector(
    path: Path, source: Source, *, adapter: str = "generic", id_field: str | None = None,
    name_field: str | None = None, crs: str | None = None, layer: str | None = None,
) -> Iterator[dict[str, Any]]:
    import geopandas as gpd
    from pandas import isna
    from pyogrio.errors import DataLayerError, DataSourceError
    from shapely import force_2d
    from shapely.geometry import mapping

    if not path.is_file() or path.suffix.lower() not in {".json", ".geojson", ".shp", ".gpkg"}:
        raise ValueError("Select a local GeoJSON, Shapefile or GeoPackage file")
    try:
        frame = gpd.read_file(path, layer=layer, engine="pyogrio")
    except (DataLayerError, DataSourceError) as error:
        raise ValueError(f"Could not read vector data: {error}") from None
    if crs is not None:
        frame = frame.set_crs(crs, allow_override=True)
    if frame.crs is None:
        raise ValueError("Input CRS is missing; supply --crs")
    frame = frame.to_crs("EPSG:4326")
    columns = {str(column).casefold(): str(column) for column in frame.columns}
    default_fields = {"generic": ("id", "name"), "usfs": ("trail_cn", "trail_name"),
                      "usgs": ("feature_id", "feature_name")}
    default_id, default_name = default_fields[adapter]
    identifier = columns.get((id_field or default_id).casefold())
    label = columns.get((name_field or default_name).casefold())
    if identifier is None:
        raise ValueError("Missing stable feature ID field; supply --id-field")
    if adapter == "usgs" and "feature_class" not in columns:
        raise ValueError("USGS names input requires FEATURE_CLASS")

    seen: set[str] = set()
    for _, row in frame.iterrows():
        if adapter == "usgs" and str(row[columns["feature_class"]]).casefold() != "summit":
            continue
        geometry = row[frame.geometry.name]
        allowed = {"Point"} if adapter == "usgs" else {"Point", "LineString", "MultiLineString"}
        if adapter == "usfs":
            allowed.discard("Point")
        if geometry is None or geometry.is_empty or not geometry.is_valid or geometry.geom_type not in allowed:
            raise ValueError("Input contains missing, invalid or unsupported geometry")
        west, south, east, north = geometry.bounds
        if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
            raise ValueError("Input geometry is outside WGS 84 coordinate bounds")

        raw_id = row[identifier]
        if isna(raw_id) or not str(raw_id).strip():
            raise ValueError("Source feature has no stable ID")
        source_id = f"{source.source_id}:{raw_id}"
        if source_id in seen:
            raise ValueError(f"Duplicate source feature ID: {source_id}")
        seen.add(source_id)
        entry = Source.model_validate(source.model_dump() | {"source_id": source_id})
        name = str(row[label]).strip() if label and not isna(row[label]) else None
        kind = "peak" if adapter == "usgs" else "trailhead" if geometry.geom_type == "Point" else "segment"
        properties: dict[str, float] = {}
        elevation = columns.get("elev_in_m")
        if adapter == "usgs" and elevation and not isna(row[elevation]):
            meters = float(row[elevation])
            if isfinite(meters):
                properties["elevation_m"] = meters
        yield feature(mapping(force_2d(geometry)), kind, name, entry, **properties)


def read_gpx(path: Path, source: Source) -> Iterator[dict[str, Any]]:
    from xml.etree.ElementTree import ParseError

    from defusedxml.common import DefusedXmlException
    from defusedxml.ElementTree import parse
    from pydantic import TypeAdapter

    from trail_conditions.catalog.schemas import Position

    if not path.is_file():
        raise ValueError("Select a local GPX file")
    try:
        root = parse(path).getroot()
    except (ParseError, DefusedXmlException):
        raise ValueError("GPX is malformed or contains an unsafe XML declaration") from None
    if root.tag.rsplit("}", 1)[-1] != "gpx":
        raise ValueError("Input is not GPX")
    coordinate = TypeAdapter(Position)
    for tag, kind, point_tag in (("trk", "track", "trkpt"), ("rte", "route_candidate", "rtept")):
        for index, item in enumerate(root.findall(f"{{*}}{tag}"), start=1):
            parts = item.findall("{*}trkseg") if tag == "trk" else [item]
            lines = [
                [coordinate.validate_python((point.attrib.get("lon"), point.attrib.get("lat")))
                 for point in part.findall(f"{{*}}{point_tag}")]
                for part in parts
            ]
            if not lines or any(len(line) < 2 or len(set(line)) < 2 for line in lines):
                raise ValueError("A GPX segment needs at least two distinct positions")
            geometry = (
                {"type": "LineString", "coordinates": lines[0]} if len(lines) == 1
                else {"type": "MultiLineString", "coordinates": lines}
            )
            entry = Source.model_validate(source.model_dump() | {"source_id": f"{source.source_id}:{tag}:{index}"})
            yield feature(geometry, kind, item.findtext("{*}name"), entry)
