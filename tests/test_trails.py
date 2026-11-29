import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


async def test_list_trails_paginates_in_slug_order(catalog_client: AsyncClient) -> None:
    response = await catalog_client.get("/trails", params={"limit": 1, "offset": 1})

    assert response.status_code == 200
    trails = response.json()
    assert len(trails) == 1
    assert trails[0]["slug"] == "rattlesnake-ledge"
    assert trails[0]["distance_km"] == 6.44


async def test_list_trails_rejects_invalid_pagination(catalog_client: AsyncClient) -> None:
    response = await catalog_client.get("/trails", params={"limit": 101, "offset": -1})

    assert response.status_code == 422


async def test_list_trails_returns_empty_page_past_catalog(catalog_client: AsyncClient) -> None:
    response = await catalog_client.get("/trails", params={"offset": 999})

    assert response.status_code == 200
    assert response.json() == []


async def test_get_trail_by_slug(catalog_client: AsyncClient) -> None:
    response = await catalog_client.get("/trails/hurricane-hill")

    assert response.status_code == 200
    trail = response.json()
    assert trail["name"] == "Hurricane Hill"
    assert trail["trailhead_elevation_m"] is None


async def test_get_missing_trail_returns_404(catalog_client: AsyncClient) -> None:
    response = await catalog_client.get("/trails/missing-trail")

    assert response.status_code == 404
    assert response.json() == {"detail": "Trail not found"}
