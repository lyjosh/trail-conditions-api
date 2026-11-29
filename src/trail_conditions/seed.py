"""Load the bundled Washington trail catalog without overwriting existing rows."""

from importlib.resources import files

from pydantic import TypeAdapter
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from trail_conditions.database import get_session_factory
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


def main() -> None:
    factory = get_session_factory()
    with factory.begin() as session:
        inserted = seed_trails(session)
    print(f"Inserted {inserted} Washington trails.")


if __name__ == "__main__":
    main()
