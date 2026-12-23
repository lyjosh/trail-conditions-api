"""Apply a reviewed dataset in a single PostgreSQL transaction."""

from dataclasses import dataclass

from geoalchemy2 import WKTElement
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from trail_conditions.catalog.models import ElevationProfile, Peak, TrailRoute
from trail_conditions.catalog.schemas import Position, Source
from trail_conditions.ingest.schemas import ImportDataset, PeakInput, ProfileInput, RouteInput
from trail_conditions.models import Trail, geographic_point


@dataclass
class ImportResult:
    trails_added: int = 0
    routes_changed: int = 0
    peaks_changed: int = 0
    profiles_changed: int = 0


def line_element(coordinates: list[Position]) -> WKTElement:
    vertices = ", ".join(f"{longitude} {latitude}" for longitude, latitude in coordinates)
    return WKTElement(f"LINESTRING ({vertices})", srid=4326)


def require_same_source(current: TrailRoute | Peak, incoming: Source) -> None:
    if (current.source, current.source_id) != (incoming.source, incoming.source_id):
        raise ValueError("Import would replace a catalog record from a different source")


def store_route(session: Session, incoming: RouteInput) -> bool:
    slug = incoming.trail_slug
    # Lock the parent to serialize writes to the route and its derived profile.
    parent = session.scalar(select(Trail).where(Trail.slug == slug).with_for_update())
    if parent is None:
        raise ValueError(f"Route has no canonical trail: {slug}")

    longitude, latitude = incoming.coordinates[0]
    if not session.scalar(select(func.ST_DWithin(
        geographic_point(longitude, latitude), geographic_point(parent.longitude, parent.latitude), 250,
    ))):
        raise ValueError(f"Route starts too far from the canonical trailhead: {slug}")

    geometry = line_element(incoming.coordinates)
    route = session.get(TrailRoute, slug)
    same_geometry = False
    fields = incoming.provenance.model_dump()
    fields["source_url"] = str(incoming.provenance.source_url)
    fields.update(route_type=incoming.route_type, difficulty=incoming.difficulty)
    if route is not None:
        require_same_source(route, incoming.provenance)
        same_geometry = bool(session.scalar(select(func.ST_OrderingEquals(TrailRoute.geometry, geometry))
                                            .where(TrailRoute.trail_slug == slug)))
        if same_geometry and all(getattr(route, key) == value for key, value in fields.items()):
            return False
    if not same_geometry:
        fields["geometry"] = geometry
        fields["distance_m"] = session.scalar(select(func.ST_Length(func.geography(func.ST_GeomFromText(geometry.data, geometry.srid)))))
        session.execute(delete(ElevationProfile).where(ElevationProfile.trail_slug == slug))
    if route is None:
        session.add(TrailRoute(trail_slug=slug, **fields))
    else:
        for key, value in fields.items():
            setattr(route, key, value)
    return True


def store_peak(session: Session, incoming: PeakInput) -> bool:
    longitude, latitude = incoming.coordinates
    geometry = WKTElement(f"POINT ({longitude} {latitude})", srid=4326)
    values = incoming.provenance.model_dump()
    values.update(source_url=str(incoming.provenance.source_url), name=incoming.name,
                  kind=incoming.kind, elevation_m=incoming.elevation_m, geometry=geometry)
    statement = insert(Peak).values(slug=incoming.slug, **values)
    excluded = statement.excluded
    changed = [
        getattr(Peak, key).is_distinct_from(getattr(excluded, key))
        for key in values if key != "geometry"
    ]
    statement = statement.on_conflict_do_update(
        index_elements=[Peak.slug], set_={key: getattr(excluded, key) for key in values},
        where=(
            (Peak.source == excluded.source) & (Peak.source_id == excluded.source_id)
            & or_(*changed, ~func.ST_OrderingEquals(Peak.geometry, excluded.geometry))
        ),
    ).returning(Peak.slug)
    if session.scalar(statement) is not None:
        return True
    require_same_source(session.get_one(Peak, incoming.slug), incoming.provenance)
    return False


def store_profile(session: Session, incoming: ProfileInput) -> bool:
    slug = incoming.trail_slug
    route = session.get_one(TrailRoute, slug)
    if abs(incoming.samples[-1].distance_m - route.distance_m) > 1:
        raise ValueError(f"Elevation profile length differs from the reviewed route: {slug}")
    fields = incoming.provenance.model_dump()
    fields.update(
        source_url=str(incoming.provenance.source_url),
        samples=[sample.model_dump() for sample in incoming.samples],
        spacing_m=incoming.spacing_m, method=incoming.method, **incoming.statistics(),
    )
    current = session.get(ElevationProfile, slug)
    if current is None:
        session.add(ElevationProfile(trail_slug=slug, **fields))
    elif all(getattr(current, key) == value for key, value in fields.items()):
        return False
    else:
        for key, value in fields.items():
            setattr(current, key, value)
    return True


def import_dataset(session: Session, dataset: ImportDataset) -> ImportResult:
    result = ImportResult()
    for trail in sorted(dataset.trails, key=lambda row: row.slug):
        statement = insert(Trail).values(trail.model_dump(mode="json"))
        inserted = session.scalar(
            statement.on_conflict_do_nothing(index_elements=[Trail.slug]).returning(Trail.slug),
        )
        result.trails_added += inserted is not None
    for route in sorted(dataset.routes, key=lambda row: row.trail_slug):
        result.routes_changed += store_route(session, route)
    session.flush()
    for profile in dataset.profiles:
        result.profiles_changed += store_profile(session, profile)
    for peak in sorted(dataset.peaks, key=lambda row: row.slug):
        result.peaks_changed += store_peak(session, peak)
    session.flush()
    return result
