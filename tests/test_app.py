import pytest
from httpx import ASGITransport, AsyncClient

from trail_conditions.main import create_app


@pytest.mark.anyio
async def test_openapi_is_available() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://testserver"
    ) as client:
        response = await client.get("/openapi.json")

    assert response.status_code == 200
    document = response.json()
    assert document["info"]["title"] == "Trail Conditions API"
    assert set(document["paths"]) >= {
        "/trails",
        "/trails/{slug}",
        "/trails/{slug}/weather",
        "/trails/{slug}/forecast",
        "/trails/{slug}/conditions",
        "/trails/{slug}/accessibility",
        "/trails/{slug}/recommendations",
        "/trails/nearby",
    }
