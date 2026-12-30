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
        ("/trails/search", {"west": -122}),
        ("/peaks/search", {"west": -122, "south": 47, "east": -121, "north": 46}),
        ("/peaks/search", {"limit": 1000}),
        ("/trails/map", {"west": -122, "south": 46, "east": -121, "north": 47, "mode": "routes"}),
    ]:
        assert (await catalog_client.get(path, params=params)).status_code == 422


async def test_viewport_includes_peaks_and_known_route_less_trailhead(spatial_client: AsyncClient) -> None:
    query = {"west": -121.79, "south": 46.77, "east": -121.72, "north": 46.87}
    response = await spatial_client.get("/trails/map", params=query)
    assert response.status_code == 200, response.text
    assert response.headers["Content-Type"] == "application/geo+json"
    collection = response.json()
    assert collection["type"] == "FeatureCollection"
    features = {item["id"]: item for item in collection["features"]}
    assert features["trailhead:skyline-trail-loop"]["properties"]["has_route"] is False
    assert features["trailhead:nisqually-vista"]["properties"]["has_route"] is True
    assert features["peak:mount-rainier"]["geometry"]["coordinates"] == [-121.7604408, 46.8528267]
    assert "trailhead:hurricane-hill" not in features
    assert not collection["truncated"]

    limited = (await spatial_client.get("/trails/map", params=query | {"limit": 1})).json()
    assert limited["truncated"] and len(limited["features"]) == 2
    empty = await spatial_client.get("/trails/map", params={"west": 0, "south": 0, "east": 1, "north": 1})
    assert empty.json() == {"type": "FeatureCollection", "features": [], "truncated": False}


async def test_area_search_and_markers_use_the_same_filters(spatial_client: AsyncClient) -> None:
    area = {"west": -122, "east": -121.5, "south": 46.7, "north": 47}
    filters = {"region": "Mount Rainier", "route_type": "loop", "q": "nisqually"}
    results = await spatial_client.get("/trails/search", params=area | filters)
    markers = await spatial_client.get("/trails/map", params=area | filters | {"mode": "trails"})
    assert results.status_code == markers.status_code == 200
    assert [row["slug"] for row in results.json()["items"]] == ["nisqually-vista"]
    assert [row["id"] for row in markers.json()["features"]] == ["trailhead:nisqually-vista"]

    peaks = await spatial_client.get("/peaks/search", params=area | {"q": "rainier"})
    markers = await spatial_client.get("/trails/map", params=area | {"q": "rainier", "mode": "peaks"})
    assert [row["slug"] for row in peaks.json()["items"]] == ["mount-rainier"]
    assert [row["id"] for row in markers.json()["features"]] == ["peak:mount-rainier"]


@pytest.mark.parametrize(
    ("mode", "query"),
    [("trails", "hurricane hill"), ("peaks", "mount olympus")],
)
async def test_area_excludes_matching_names_outside_the_box(spatial_client: AsyncClient, mode: str, query: str) -> None:
    area = {"west": -122, "east": -121.5, "south": 46.7, "north": 47}
    search_path = f"/{mode}/search"
    statewide = await spatial_client.get(search_path, params={"q": query})
    local = await spatial_client.get(search_path, params=area | {"q": query})
    markers = await spatial_client.get("/trails/map", params=area | {"q": query, "mode": mode})
    assert statewide.json()["total"] == 1
    assert local.json()["total"] == 0
    assert local.json()["items"] == []
    assert markers.json()["features"] == []


async def test_routes_and_profiles_are_real_and_missing_values_are_explicit(spatial_client: AsyncClient) -> None:
    path = "/trails/hurricane-hill"
    route_response = await spatial_client.get(path + "/route")
    assert route_response.status_code == 200, route_response.text
    assert route_response.headers["Content-Type"] == "application/geo+json"
    route = route_response.json()
    assert route["type"] == "Feature"
    assert route["properties"]["route_type"] == "out_and_back"
    assert route["properties"]["provenance"]["source"] == "Washington RCO Trails Database"
    line = route["geometry"]["coordinates"]
    assert route["geometry"]["type"] == "LineString"
    assert len(line) > 100 and line[0] == line[-1]
    assert line[0] == pytest.approx((-123.517815513, 47.976548135))

    result = await spatial_client.get(path + "/elevation-profile")
    assert result.status_code == 200, result.text
    profile = result.json()
    assert profile["provenance"]["source"] == "USGS 3DEP"
    assert profile["distance_m"] == pytest.approx(route["properties"]["distance_m"], abs=1)
    assert profile["samples"][0]["distance_m"] == 0
    assert profile["samples"][-1]["distance_m"] == profile["distance_m"]
    assert profile["min_elevation_m"] < profile["max_elevation_m"]
    for suffix, detail in (("route", "Route geometry unavailable"), ("elevation-profile", "Elevation profile unavailable")):
        response = await spatial_client.get(f"/trails/skyline-trail-loop/{suffix}")
        assert response.status_code == 404 and response.json()["detail"] == detail
        response = await spatial_client.get(f"/trails/unlisted-trail/{suffix}")
        assert response.status_code == 404 and response.json()["detail"] == "Trail not found"


async def test_viewport_keys_validate_order_bounds_and_limits(catalog_client: AsyncClient) -> None:
    extent = {"west": -124, "south": 46, "east": -121, "north": 47}
    for invalid in ({"east": -125}, {"south": 47}, {"west": -181}, {"limit": 301}):
        response = await catalog_client.get("/trails/map", params=extent | invalid)
        assert response.status_code == 422
