from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select, update

from trail_conditions.accounts.models import User, UserSession
from trail_conditions.accounts.passwords import hasher
from trail_conditions.accounts.sessions import token_digest
from trail_conditions.database import get_session

PASSWORD = "winter trails need layers"


@pytest.mark.anyio
async def test_registration_normalizes_email_and_handles_duplicates(
    catalog_client: AsyncClient, catalog_app: FastAPI,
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


@pytest.mark.anyio
async def test_login_creates_and_rotates_session(catalog_client: AsyncClient, catalog_app: FastAPI) -> None:
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    await catalog_client.post("/auth/register", json=payload)
    for invalid in ({"password": "wrong"}, {"email": "absent@example.com"}):
        response = await catalog_client.post("/auth/login", json=payload | invalid)
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid email or password"}
        assert "Set-Cookie" not in response.headers

    response = await catalog_client.post("/auth/login", json=payload)
    assert response.status_code == 204
    assert "HttpOnly" in response.headers["Set-Cookie"]
    assert "SameSite=lax" in response.headers["Set-Cookie"]
    first_token = catalog_client.cookies["trail_session"]
    response = await catalog_client.post("/auth/login", json=payload)
    assert response.status_code == 204
    token = catalog_client.cookies["trail_session"]
    assert token != first_token
    db_generator = catalog_app.dependency_overrides[get_session]()
    try:
        sessions = list(next(db_generator).scalars(select(UserSession)))
        assert len(sessions) == 1
        assert sessions[0].token_digest == token_digest(token)
        assert (sessions[0].expires_at - sessions[0].created_at).total_seconds() == 604800
    finally:
        db_generator.close()


@pytest.mark.anyio
async def test_account_settings_and_logout(catalog_client: AsyncClient) -> None:
    assert (await catalog_client.get("/auth/me")).status_code == 401
    assert (await catalog_client.patch("/auth/me", json={"units": "metric"})).status_code == 401
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    await catalog_client.post("/auth/register", json=payload)
    await catalog_client.post("/auth/login", json=payload)
    token = catalog_client.cookies["trail_session"]

    response = await catalog_client.get("/auth/me")
    assert response.status_code == 200
    assert set(response.json()) == {"id", "email", "units", "display_name", "email_verified_at"}
    assert response.json()["units"] == "imperial"
    patch = {"display_name": " Cedar ", "units": "metric"}
    assert (await catalog_client.patch("/auth/me", json=patch)).status_code == 200
    account = (await catalog_client.get("/auth/me")).json()
    assert account["display_name"] == "Cedar"
    assert account["units"] == "metric"
    assert (await catalog_client.patch("/auth/me", json={"email_verified_at": "now"})).status_code == 422

    response = await catalog_client.post("/auth/logout")
    assert response.status_code == 204
    assert "Max-Age=0" in response.headers["Set-Cookie"]
    assert "trail_session" not in catalog_client.cookies
    assert (await catalog_client.get("/auth/me", headers={"Cookie": f"trail_session={token}"})).status_code == 401


@pytest.mark.anyio
async def test_expired_session_is_rejected(catalog_client: AsyncClient, catalog_app: FastAPI) -> None:
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    await catalog_client.post("/auth/register", json=payload)
    await catalog_client.post("/auth/login", json=payload)
    db_generator = catalog_app.dependency_overrides[get_session]()
    try:
        db = next(db_generator)
        now = datetime.now(UTC)
        db.execute(update(UserSession).values(
            created_at=now - timedelta(days=2), expires_at=now - timedelta(days=1)
        ))
        db.commit()
    finally:
        db_generator.close()
    assert (await catalog_client.get("/auth/me")).status_code == 401
