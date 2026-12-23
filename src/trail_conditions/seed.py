"""Load the bundled Washington trail catalog without overwriting existing rows."""

from importlib.resources import files

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from trail_conditions.catalog.models import Peak, TrailRoute
from trail_conditions.database import get_session_factory
from trail_conditions.ingest.importer import ImportResult, import_dataset
from trail_conditions.ingest.schemas import ImportDataset
from trail_conditions.models import Trail
from trail_conditions.schemas import TrailRead


def load_trails() -> list[TrailRead]:
    dataset = files("trail_conditions").joinpath("data", "washington_trails.json")
    return TypeAdapter(list[TrailRead]).validate_json(dataset.read_bytes())


def seed_trails(session: Session) -> int:
    rows = [trail.model_dump(mode="json") for trail in load_trails()]
    if not rows:
        return 0
    statement = (
        insert(Trail)
        .values(rows)
        .on_conflict_do_nothing(index_elements=[Trail.slug])
        .returning(Trail.slug)
    )
    return len(session.scalars(statement).all())


def load_spatial_starter() -> ImportDataset:
    dataset = files("trail_conditions").joinpath("data", "washington_spatial_starter.json")
    return ImportDataset.model_validate_json(dataset.read_bytes())


def seed_spatial_starter(session: Session) -> ImportResult:
    starter = load_spatial_starter()
    known_routes = set(session.scalars(select(TrailRoute.trail_slug).where(
        TrailRoute.trail_slug.in_([route.trail_slug for route in starter.routes]),
    )))
    known_peaks = set(session.scalars(select(Peak.slug).where(
        Peak.slug.in_([peak.slug for peak in starter.peaks]),
    )))
    return import_dataset(session, ImportDataset(
        trails=starter.trails,
        routes=[route for route in starter.routes if route.trail_slug not in known_routes],
        profiles=[profile for profile in starter.profiles if profile.trail_slug not in known_routes],
        peaks=[peak for peak in starter.peaks if peak.slug not in known_peaks],
    ))


def main() -> None:
    factory = get_session_factory()
    with factory.begin() as session:
        inserted = seed_trails(session)
        spatial = seed_spatial_starter(session)
    print(f"Inserted {inserted + spatial.trails_added} Washington trails, "
          f"{spatial.routes_changed} routes, {spatial.peaks_changed} peaks, "
          f"and {spatial.profiles_changed} elevation profiles.")


if __name__ == "__main__":
    main()
