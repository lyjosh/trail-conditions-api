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
