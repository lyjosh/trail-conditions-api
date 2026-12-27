from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from trail_conditions.models import Base, Trail


def test_stored_difficulty_boundaries_and_recalculation() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[Trail.__table__])
    with Session(engine) as session:
        rows = []
        for index, (distance, gain, expected) in enumerate([
            (4, 100, "easy"), (6, 200, "moderate"), (10, 600, "hard"),
            (16, 0, "hard"), (2, 1400, "hard"), (7.9, 0, "easy"),
        ]):
            trail = Trail(slug=f"test-{index}", name="Test", region="Test", latitude=47,
                          longitude=-122, distance_km=distance, elevation_gain_m=gain,
                          source_url="https://example.com")
            session.add(trail)
            session.flush()
            assert trail.estimated_difficulty == expected
            rows.append(trail)
        rows[0].elevation_gain_m = 1600
        session.flush()
        session.refresh(rows[0])
        assert rows[0].estimated_difficulty == "hard"
    engine.dispose()
