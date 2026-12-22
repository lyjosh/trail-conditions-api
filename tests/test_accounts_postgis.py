"""Integration coverage for database-backed identity and token redemption."""

from asyncio import gather
from collections.abc import Iterator
from os import getenv
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session, sessionmaker

from trail_conditions.accounts import recovery
from trail_conditions.accounts.models import User, UserSession
from trail_conditions.config import Settings, get_settings
from trail_conditions.database import get_session
from trail_conditions.main import create_app


@pytest.mark.anyio
async def test_postgis_password_reset_is_single_use_under_concurrency(monkeypatch: pytest.MonkeyPatch) -> None:
    url = getenv("TRAIL_TEST_POSTGIS_URL")
    if not url:
        pytest.skip("Set TRAIL_TEST_POSTGIS_URL to a migrated test database")
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    factory = sessionmaker(bind=engine)
    settings = Settings(auth_email_mode="capture", _env_file=None)
    email = f"hiker-{uuid4().hex}@example.com"
    links: list[str] = []

    def session() -> Iterator[Session]:
        with factory() as db:
            yield db

    def capture(_: Settings, recipient: str, subject: str, link: str) -> None:
        assert recipient == email
        links.append(link)

    monkeypatch.setattr(recovery, "send_account_link", capture)
    app = create_app()
    app.state.settings = settings
    app.dependency_overrides = {get_session: session, get_settings: lambda: settings}
    headers = {"X-CSRF-Protection": "1"}
    transport = ASGITransport(app=app)
    new_password = "change boots and socks before leaving"
    try:
        async with (
            AsyncClient(transport=transport, base_url="http://testserver", headers=headers) as first,
            AsyncClient(transport=transport, base_url="http://testserver", headers=headers) as second,
        ):
            payload = {"email": email, "password": "a suitably long test password"}
            assert (await first.post("/auth/register", json=payload)).status_code == 202
            assert (await first.post("/auth/register", json=payload)).status_code == 202
            assert len(links) == 1
            for client in (first, second):
                assert (await client.post("/auth/login", json=payload)).status_code == 204
                assert (await client.get("/auth/me")).status_code == 200

            response = await first.post("/auth/password-reset/request", json={"email": email})
            assert response.status_code == 202
            token = links[-1].split("#token=")[1]
            reset = {"token": token, "password": new_password}
            results = await gather(
                first.post("/auth/password-reset/confirm", json=reset),
                second.post("/auth/password-reset/confirm", json=reset),
            )
            assert sorted(result.status_code for result in results) == [204, 400]
            for client in (first, second):
                assert (await client.get("/auth/me")).status_code == 401
            assert (await first.post("/auth/login", json=payload | {"password": new_password})).status_code == 204

        with factory() as db:
            user_id = db.scalar(select(User.id).where(User.email == email))
            assert len(db.scalars(select(UserSession).where(UserSession.user_id == user_id)).all()) == 1
    finally:
        try:
            with factory.begin() as db:
                db.execute(delete(User).where(User.email == email))
        finally:
            engine.dispose()
