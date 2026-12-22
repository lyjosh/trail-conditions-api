from datetime import UTC, datetime, timedelta

import pytest
from fakeredis import FakeAsyncRedis, FakeServer
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from trail_conditions.accounts import recovery
from trail_conditions.accounts.models import AccountToken, User, UserSession
from trail_conditions.accounts.passwords import hasher
from trail_conditions.accounts.sessions import token_digest
from trail_conditions.config import Settings, get_settings
from trail_conditions.database import get_session
from trail_conditions.main import create_app
from trail_conditions.rate_limit import RateLimiter

CSRF = {"X-CSRF-Protection": "1"}
PASSWORD = "winter trails need layers"


@pytest.fixture(autouse=True)
def disable_external_mail(catalog_app: FastAPI) -> None:
    settings = Settings(environment="development", auth_email_mode="disabled", _env_file=None)
    catalog_app.state.settings = settings
    catalog_app.dependency_overrides[get_settings] = lambda: settings


@pytest.mark.anyio
async def test_registration_normalizes_email_and_handles_duplicates(
    catalog_client: AsyncClient, catalog_app: FastAPI,
) -> None:
    first = await catalog_client.post(
        "/auth/register", headers=CSRF, json={"email": " Hiker@Example.COM ", "password": PASSWORD}
    )
    duplicate = await catalog_client.post(
        "/auth/register", headers=CSRF, json={"email": "hiker@example.com", "password": PASSWORD + "!"},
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
    response = await catalog_client.post("/auth/register", headers=CSRF, json={"email": email, "password": password})
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid account input"}
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.anyio
async def test_login_creates_and_rotates_session(catalog_client: AsyncClient, catalog_app: FastAPI) -> None:
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    await catalog_client.post("/auth/register", headers=CSRF, json=payload)
    for invalid in ({"password": "wrong"}, {"email": "absent@example.com"}):
        response = await catalog_client.post("/auth/login", headers=CSRF, json=payload | invalid)
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid email or password"}
        assert "Set-Cookie" not in response.headers

    response = await catalog_client.post("/auth/login", headers=CSRF, json=payload)
    assert response.status_code == 204
    assert "HttpOnly" in response.headers["Set-Cookie"]
    assert "SameSite=lax" in response.headers["Set-Cookie"]
    first_token = catalog_client.cookies["trail_session"]
    response = await catalog_client.post("/auth/login", headers=CSRF, json=payload)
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
    assert (await catalog_client.patch("/auth/me", headers=CSRF, json={"units": "metric"})).status_code == 401
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    await catalog_client.post("/auth/register", headers=CSRF, json=payload)
    await catalog_client.post("/auth/login", headers=CSRF, json=payload)
    token = catalog_client.cookies["trail_session"]

    response = await catalog_client.get("/auth/me")
    assert response.status_code == 200
    assert set(response.json()) == {"id", "email", "units", "display_name", "email_verified_at"}
    assert response.json()["units"] == "imperial"
    patch = {"display_name": " Cedar ", "units": "metric"}
    assert (await catalog_client.patch("/auth/me", headers=CSRF, json=patch)).status_code == 200
    account = (await catalog_client.get("/auth/me")).json()
    assert account["display_name"] == "Cedar"
    assert account["units"] == "metric"
    assert (await catalog_client.patch("/auth/me", headers=CSRF, json={"email_verified_at": "now"})).status_code == 422

    response = await catalog_client.post("/auth/logout", headers=CSRF)
    assert response.status_code == 204
    assert "Max-Age=0" in response.headers["Set-Cookie"]
    assert "trail_session" not in catalog_client.cookies
    assert (await catalog_client.get("/auth/me", headers={"Cookie": f"trail_session={token}"})).status_code == 401


@pytest.mark.anyio
async def test_expired_session_is_rejected(catalog_client: AsyncClient, catalog_app: FastAPI) -> None:
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    await catalog_client.post("/auth/register", headers=CSRF, json=payload)
    await catalog_client.post("/auth/login", headers=CSRF, json=payload)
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


@pytest.mark.anyio
async def test_auth_csrf_and_cors_boundaries(catalog_client: AsyncClient) -> None:
    path = "/auth/register"
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    rejected = await catalog_client.post(path, json=payload)
    assert rejected.status_code == 403
    assert rejected.headers["Cache-Control"] == "no-store"
    for origin in ("null", "https://other.example", "http://localhost:5173.other.example"):
        assert (await catalog_client.post(path, headers=CSRF | {"Origin": origin}, json=payload)).status_code == 403
    headers = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-csrf-protection",
    }
    result = await catalog_client.options(path, headers=headers | {"Origin": "https://other.example"})
    assert result.status_code == 400
    origin = "http://localhost:5173"
    result = await catalog_client.options(path, headers=headers | {"Origin": origin})
    assert result.status_code == 200
    assert result.headers["Access-Control-Allow-Origin"] == origin
    assert result.headers["Access-Control-Allow-Credentials"] == "true"
    assert (await catalog_client.post(path, headers=CSRF | {"Origin": origin}, json=payload)).status_code == 202


@pytest.mark.anyio
async def test_auth_limit_is_separate_and_fails_closed(
    catalog_client: AsyncClient, catalog_app: FastAPI,
) -> None:
    path = "/auth/login"
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    server = FakeServer()
    async with FakeAsyncRedis(server=server) as redis:
        catalog_app.state.auth_rate_limiter = RateLimiter(redis, 1, 60, namespace="auth-rate")
        assert (await catalog_client.post(path, headers=CSRF, json=payload)).status_code == 401
        limited = await catalog_client.post(path, headers=CSRF | {"X-Forwarded-For": "203.0.113.42"}, json=payload)
        assert limited.status_code == 429
        assert int(limited.headers["Retry-After"]) >= 1
        assert (await catalog_client.get("/trails")).status_code == 200
        server.connected = False
        unavailable = await catalog_client.post(path, headers=CSRF, json=payload)
        assert unavailable.status_code == 503


@pytest.mark.anyio
async def test_production_cookie_is_secure(catalog_app: FastAPI) -> None:
    settings = Settings(
        environment="production",
        auth_allowed_origins=["https://hikes.example.com"],
        redis_url="redis://localhost",
        _env_file=None,
    )
    app = create_app()
    app.state.settings = settings
    app.dependency_overrides = {**catalog_app.dependency_overrides, get_settings: lambda: settings}
    async with FakeAsyncRedis() as redis:
        app.state.auth_rate_limiter = RateLimiter(redis, 12, 60, namespace="auth-rate")
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://hikes.example.com") as client:
            payload = {"email": "hiker@example.com", "password": PASSWORD}
            assert (await client.post("/auth/register", headers=CSRF, json=payload)).status_code == 202
            response = await client.post("/auth/login", headers=CSRF, json=payload)
            assert response.status_code == 204
            cookie = response.headers["Set-Cookie"]
            assert cookie.startswith("__Host-trail_session=")
            assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
            assert "Domain=" not in cookie and "Path=/" in cookie
            assert (await client.get("/auth/me")).status_code == 200


@pytest.fixture
def mailbox(catalog_app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    settings = Settings(auth_email_mode="capture", _env_file=None)
    catalog_app.state.settings = settings
    catalog_app.dependency_overrides[get_settings] = lambda: settings
    messages: list[tuple[str, str]] = []

    def capture(_: Settings, recipient: str, subject: str, link: str) -> None:
        messages.append((recipient, link))

    monkeypatch.setattr(recovery, "send_account_link", capture)
    return messages


@pytest.mark.anyio
async def test_email_verification_requires_owner_and_single_use(
    catalog_client: AsyncClient, mailbox: list[tuple[str, str]],
) -> None:
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    assert (await catalog_client.post("/auth/register", headers=CSRF, json=payload)).status_code == 202
    recipient, link = mailbox[0]
    assert recipient == payload["email"]
    assert link.startswith("http://127.0.0.1:5173/verify-email#token=")
    confirm = {"token": link.split("#token=")[1]}
    path = "/auth/email-verification/confirm"
    assert (await catalog_client.post(path, headers=CSRF, json=confirm)).status_code == 401
    other = payload | {"email": "other@example.com"}
    await catalog_client.post("/auth/register", headers=CSRF, json=other)
    await catalog_client.post("/auth/login", headers=CSRF, json=other)
    assert (await catalog_client.post(path, headers=CSRF, json=confirm)).status_code == 400
    await catalog_client.post("/auth/login", headers=CSRF, json=payload)
    assert (await catalog_client.post(path, headers=CSRF, json=confirm)).status_code == 204
    account = (await catalog_client.get("/auth/me")).json()
    assert account["email_verified_at"] is not None
    assert (await catalog_client.post(path, headers=CSRF, json=confirm)).status_code == 400
    assert (await catalog_client.post(
        "/auth/email-verification/request", headers=CSRF, json={"email": payload["email"]},
    )).status_code == 202
    assert len(mailbox) == 2


@pytest.mark.anyio
async def test_password_reset_expiry_reuse_and_revocation(
    catalog_client: AsyncClient, catalog_app: FastAPI, mailbox: list[tuple[str, str]],
) -> None:
    payload = {"email": "hiker@example.com", "password": PASSWORD}
    await catalog_client.post("/auth/register", headers=CSRF, json=payload)
    await catalog_client.post("/auth/login", headers=CSRF, json=payload)
    request_path = "/auth/password-reset/request"
    confirm_path = "/auth/password-reset/confirm"
    known = await catalog_client.post(request_path, headers=CSRF, json={"email": payload["email"]})
    unknown = await catalog_client.post(request_path, headers=CSRF, json={"email": "unknown@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert len(mailbox) == 2
    expired = mailbox[-1][1].split("#token=")[1]
    db_generator = catalog_app.dependency_overrides[get_session]()
    try:
        db = next(db_generator)
        now = datetime.now(UTC)
        db.execute(update(AccountToken).where(AccountToken.purpose == "reset_password").values(
            created_at=now - timedelta(days=2), expires_at=now - timedelta(days=1),
        ))
        db.commit()
    finally:
        db_generator.close()
    new_password = "bring extra water on hot days"
    assert (await catalog_client.post(
        confirm_path, headers=CSRF, json={"token": expired, "password": new_password},
    )).status_code == 400

    await catalog_client.post(request_path, headers=CSRF, json={"email": payload["email"]})
    assert len(mailbox) == 3
    link = mailbox[-1][1]
    assert link.startswith("http://127.0.0.1:5173/reset-password#token=")
    confirm = {"token": link.split("#token=")[1], "password": new_password}
    assert (await catalog_client.post(confirm_path, headers=CSRF, json=confirm)).status_code == 204
    assert (await catalog_client.get("/auth/me")).status_code == 401
    assert (await catalog_client.post(confirm_path, headers=CSRF, json=confirm)).status_code == 400
    assert (await catalog_client.post("/auth/login", headers=CSRF, json=payload)).status_code == 401
    assert (await catalog_client.post(
        "/auth/login", headers=CSRF, json=payload | {"password": new_password},
    )).status_code == 204


@pytest.mark.anyio
async def test_recovery_reports_disabled_delivery_for_all_accounts(catalog_client: AsyncClient) -> None:
    result = await catalog_client.post(
        "/auth/password-reset/request", headers=CSRF, json={"email": "hiker@example.com"},
    )
    assert result.status_code == 503
    assert result.json() == {"detail": "Account email delivery is disabled"}
