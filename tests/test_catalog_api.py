"""Exercise catalog contracts against an isolated PostgreSQL/PostGIS catalog."""

from collections.abc import AsyncIterator, Iterator
from os import getenv

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from trail_conditions.database import get_session
from trail_conditions.main import create_app
from trail_conditions.seed import seed_spatial_starter, seed_trails

pytestmark = pytest.mark.anyio


@pytest.fixture
async def spatial_client() -> AsyncIterator[AsyncClient]:
    url = getenv("TRAIL_TEST_POSTGIS_URL")
    if not url:
        pytest.skip("Set TRAIL_TEST_POSTGIS_URL to a migrated PostgreSQL/PostGIS database")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.begin() as connection:
            for table in ("trails", "peaks", "trail_routes", "trail_elevation_profiles"):
                connection.execute(text(
                    f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING ALL) ON COMMIT DROP",
                ))

            def test_session() -> Iterator[Session]:
                with Session(bind=connection) as session:
                    yield session

            with Session(bind=connection) as session:
                seed_trails(session)
                seed_spatial_starter(session)
                session.commit()

            app = create_app()
            app.dependency_overrides[get_session] = test_session
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                yield client
    finally:
        engine.dispose()


async def test_trail_search_filters_and_paginates(spatial_client: AsyncClient) -> None:
    response = await spatial_client.get("/trails/search", params={
        "q": "  squa  ", "region": "mount rainier", "min_distance_km": 1, "max_distance_km": 2,
        "min_elevation_gain_m": 60, "max_elevation_gain_m": 62, "difficulty": "easy", "route_type": "loop",
    })
    assert response.status_code == 200, response.text
    page = response.json()
    assert page["total"] == 1
    item, = page["items"]
    assert (item["slug"], item["route_type"], item["difficulty"]) == ("nisqually-vista", "loop", "easy")
    assert item["has_route"] and item["has_elevation_profile"]

    response = await spatial_client.get("/trails/search", params={
        "sort_by": "distance", "sort_order": "desc", "limit": 1, "offset": 1,
    })
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 4
    assert [row["slug"] for row in response.json()["items"]] == ["rattlesnake-ledge"]

    response = await spatial_client.get("/trails/search", params={"q": "%"})
    assert response.json()["items"] == []
    response = await spatial_client.get("/trails/search", params={"q": "skyline"})
    assert response.json()["items"][0]["has_route"] is False


async def test_peak_search_returns_provenance_and_stable_pages(spatial_client: AsyncClient) -> None:
    response = await spatial_client.get("/peaks/search", params={"q": "mount", "limit": 1, "kind": "peak"})
    assert response.status_code == 200, response.text
    page = response.json()
    assert page["total"] == 5
    item, = page["items"]
    assert item["slug"] == "mount-ellinor"
    assert item["provenance"]["source"] == "USGS GNIS"
    assert item["longitude"] < -120 and item["latitude"] > 46
    assert item["elevation_m"] is None
    assert (await spatial_client.get("/peaks/search", params={"q": "missing-name"})).json()["items"] == []


async def test_search_rejects_invalid_filters(catalog_client: AsyncClient) -> None:
    for path, params in [
        ("/trails/search", {"min_distance_km": 10, "max_distance_km": 3}),
        ("/trails/search", {"q": "   "}),
        ("/peaks/search", {"limit": 1000}),
    ]:
        assert (await catalog_client.get(path, params=params)).status_code == 422
