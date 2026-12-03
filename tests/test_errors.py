import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError

from trail_conditions.database import get_session

pytestmark = pytest.mark.anyio


async def test_database_error_returns_public_detail(catalog_app: FastAPI, catalog_client: AsyncClient) -> None:
    def unavailable() -> None:
        raise OperationalError("SQL query", {"secret": "parameter"}, OSError("private host"))

    catalog_app.dependency_overrides[get_session] = unavailable
    response = await catalog_client.get("/trails")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


async def test_unexpected_failure_has_a_sanitized_json_response(catalog_app: FastAPI) -> None:
    def failed() -> None:
        raise RuntimeError("private host")

    catalog_app.dependency_overrides[get_session] = failed
    async with AsyncClient(
        transport=ASGITransport(app=catalog_app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        response = await client.get("/trails")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
