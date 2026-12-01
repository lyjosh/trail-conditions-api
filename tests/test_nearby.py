from collections.abc import Iterator
from os import getenv

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from trail_conditions.config import Settings
from trail_conditions.database import build_engine, get_session
from trail_conditions.main import create_app
from trail_conditions.seed import seed_trails

pytestmark = pytest.mark.anyio


async def test_nearby_validates_coordinates_before_querying(catalog_client: AsyncClient) -> None:
    response = await catalog_client.get("/trails/nearby", params={"latitude": 91, "longitude": -121})
    assert response.status_code == 422


async def test_nearby_queries_a_real_postgis_geography_index() -> None:
    database_url = getenv("TRAIL_TEST_POSTGIS_URL")
    if not database_url:
        pytest.skip("Set TRAIL_TEST_POSTGIS_URL to a migrated PostgreSQL/PostGIS database.")

    engine = build_engine(Settings(database_url=SecretStr(database_url), _env_file=None))
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TEMP TABLE trails (LIKE public.trails INCLUDING ALL) ON COMMIT DROP"))
            with Session(bind=connection) as session:
                assert seed_trails(session) == 3
                session.commit()

            def test_session() -> Iterator[Session]:
                with Session(bind=connection) as session:
                    yield session

            app = create_app()
            app.dependency_overrides[get_session] = test_session
            query = {"latitude": 47.4347, "longitude": -121.7687}
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
                near = await client.get("/trails/nearby", params={**query, "radius_km": 1})
                wide = await client.get("/trails/nearby", params={**query, "radius_km": 200, "limit": 2})
                distant = await client.get("/trails/nearby", params={**query, "latitude": 0, "radius_km": 1})
    finally:
        engine.dispose()

    assert near.status_code == wide.status_code == distant.status_code == 200
    assert [(row["slug"], row["trailhead_distance_km"]) for row in near.json()] == [
        ("rattlesnake-ledge", 0.0)
    ]
    assert [row["slug"] for row in wide.json()] == ["rattlesnake-ledge", "skyline-trail-loop"]
    assert distant.json() == []
