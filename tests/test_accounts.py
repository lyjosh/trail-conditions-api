from datetime import datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from trail_conditions.accounts.models import User
from trail_conditions.accounts.passwords import hasher
from trail_conditions.database import get_session

PASSWORD = "winter trails need layers"


@pytest.mark.anyio
async def test_registration_normalizes_email_and_handles_duplicates(
    catalog_client: AsyncClient, catalog_app,
) -> None:
    first = await catalog_client.post(
        "/auth/register", json={"email": " Hiker@Example.COM ", "password": PASSWORD}
    )
    duplicate = await catalog_client.post(
        "/auth/register", json={"email": "hiker@example.com", "password": PASSWORD + "!"},
    )
    assert first.status_code == duplicate.status_code == 202
    assert first.json() == duplicate.json()
    db_generator = catalog_app.dependency_overrides[get_session]()
    try:
        users = list(next(db_generator).scalars(select(User)))
        assert len(users) == 1
        user = users[0]
        assert user.email == "hiker@example.com"
        assert isinstance(user.created_at, datetime)
        assert user.password_hash.startswith("$argon2id$")
        assert hasher.verify(user.password_hash, PASSWORD)
        assert user.email_verified_at is None
    finally:
        db_generator.close()


@pytest.mark.anyio
@pytest.mark.parametrize("email,password", [
    ("invalid-address", PASSWORD),
    ("hiker@example.com", "too short"),
    ("hiker@example.com", "x" * 129),
])
async def test_registration_validation_redacts_inputs(
    catalog_client: AsyncClient, email: str, password: str,
) -> None:
    response = await catalog_client.post("/auth/register", json={"email": email, "password": password})
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid account input"}
    assert response.headers["Cache-Control"] == "no-store"
