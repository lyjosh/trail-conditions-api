"""Trip API checks with isolated accounts and an in-memory database."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from unittest.mock import AsyncMock, Mock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from trail_conditions.accounts.models import User, UserSession
from trail_conditions.accounts.sessions import cookie_name, token_digest
from trail_conditions.config import get_settings
from trail_conditions.database import get_session
from trail_conditions.http_client import UpstreamError
from trail_conditions.main import create_app
from trail_conditions.models import Base, Trail
from trail_conditions.seed import load_trails
from trail_conditions.trips.models import ChecklistItem, Trip

pytestmark = pytest.mark.anyio


@pytest.fixture
def unavailable_providers() -> tuple[Mock, Mock]:
    weather = Mock(weather=AsyncMock(side_effect=UpstreamError("weather unavailable")),
                   forecast=AsyncMock(side_effect=UpstreamError("forecast unavailable")))
    access = Mock(report=AsyncMock(side_effect=UpstreamError("road report unavailable")))
    return weather, access


@pytest.fixture
def trip_limit() -> AsyncMock:
    return AsyncMock(return_value=None)


@pytest.fixture
async def trip_clients(
    unavailable_providers: tuple[Mock, Mock], trip_limit: AsyncMock,
) -> AsyncIterator[tuple[AsyncClient, AsyncClient, AsyncClient]]:
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine, tables=[
        User.__table__, UserSession.__table__, Trail.__table__, Trip.__table__, ChecklistItem.__table__,
    ])
    tokens = [token_urlsafe(32), token_urlsafe(32)]
    with Session(engine) as db, db.begin():
        db.add_all(Trail(**item.model_dump(mode="json")) for item in load_trails())
        for index, token in enumerate(tokens):
            user = User(email=f"test{index}@example.com", password_hash="fixture")
            db.add(user)
            db.flush()
            now = datetime.now(UTC)
            db.add(UserSession(
                user_id=user.id, token_digest=token_digest(token),
                created_at=now, expires_at=now + timedelta(hours=1),
            ))

    def test_session():
        with Session(engine) as db:
            yield db

    app = create_app()
    app.state.weather_service, app.state.access_service = unavailable_providers
    app.state.trip_conditions_limiter = Mock(retry_after=trip_limit)
    app.dependency_overrides[get_session] = test_session
    transport = ASGITransport(app=app)
    options = {"transport": transport, "base_url": "http://test", "headers": {"X-CSRF-Protection": "1"}}
    key = cookie_name(get_settings())
    try:
        async with (
            AsyncClient(**options) as guest,
            AsyncClient(**options, cookies={key: tokens[0]}) as owner,
            AsyncClient(**options, cookies={key: tokens[1]}) as stranger,
        ):
            yield guest, owner, stranger
    finally:
        engine.dispose()


async def test_trip_lifecycle_and_owner_scope(trip_clients) -> None:
    guest, owner, stranger = trip_clients
    assert (await guest.get("/trips")).status_code == 401
    created = await owner.post("/trips", json={"trail_slug": "hurricane-hill", "notes": "Bring a map"})
    assert created.status_code == 201, created.text
    assert created.headers["cache-control"] == "no-store"
    identifier = created.json()["id"]
    path = f"/trips/{identifier}"
    assert (await stranger.get("/trips")).json() == []
    assert (await stranger.get(path)).status_code == 404
    assert (await stranger.patch(path, json={"notes": "other owner"})).status_code == 404
    assert (await stranger.delete(path)).status_code == 404
    assert (await owner.get("/trips?status=undated")).json()[0]["id"] == identifier
    edit = await owner.patch(path, json={"planned_on": "2099-06-10", "start_time": "07:30", "pace_kmh": 3})
    assert edit.status_code == 200, edit.text
    assert edit.json()["status"] == "upcoming"
    assert (await owner.get(path)).json()["notes"] == "Bring a map"
    assert (await owner.patch(path, json={"completed": True})).json()["status"] == "completed"
    assert (await owner.get("/trips?status=completed")).json()[0]["id"] == identifier
    assert (await owner.delete(path)).status_code == 204
    assert (await owner.get(path)).status_code == 404


async def test_trip_rejects_bad_values_and_csrf(trip_clients) -> None:
    _, owner, _ = trip_clients
    assert (await owner.post("/trips", json={"trail_slug": "unknown"})).status_code == 404
    assert (await owner.post("/trips", json={"trail_slug": "hurricane-hill", "pace_kmh": 9})).status_code == 422
    assert (await owner.post("/trips", json={"trail_slug": "hurricane-hill", "start_time": "08:00"})).status_code == 422
    assert (await owner.post("/trips", headers={"X-CSRF-Protection": ""}, json={
        "trail_slug": "hurricane-hill",
    })).status_code == 403


async def test_checklist_is_private_and_template_preserves_items(trip_clients) -> None:
    _, owner, stranger = trip_clients
    trip = (await owner.post("/trips", json={"trail_slug": "hurricane-hill"})).json()
    path = f"/trips/{trip['id']}/checklist"
    assert (await stranger.get(path)).status_code == 404
    assert (await stranger.post(path + "/essentials")).status_code == 404
    label = "Offline map and compass"
    added = (await owner.post(path, json={"label": label, "category": "personal", "quantity": 2})).json()
    item = f"{path}/{added['id']}"
    assert (await stranger.patch(item, json={"packed": True})).status_code == 404
    assert (await owner.patch(item, json={"packed": True})).status_code == 200
    first = (await owner.post(path + "/essentials")).json()
    second = (await owner.post(path + "/essentials")).json()
    assert first == second
    assert first["packed"] == 1
    saved = next(row for row in first["items"] if row["id"] == added["id"])
    assert saved["label"] == label and saved["quantity"] == 2 and saved["category"] == "personal"
    assert (await owner.delete(item)).status_code == 204
    assert (await owner.get(path)).json()["packed"] == 0


async def test_trip_conditions_keeps_daylight_during_provider_outage(
    trip_clients: tuple[AsyncClient, AsyncClient, AsyncClient],
    unavailable_providers: tuple[Mock, Mock],
) -> None:
    guest, owner, stranger = trip_clients
    weather, access = unavailable_providers
    trip = await owner.post("/trips", json={
        "trail_slug": "hurricane-hill", "planned_on": "2099-06-10", "notes": "Private meetup",
    })
    path = f"/trips/{trip.json()['id']}/conditions"
    assert (await guest.get(path)).status_code == 401
    assert (await stranger.get(path)).status_code == 404
    weather.weather.assert_not_called()
    weather.forecast.assert_not_called()
    access.report.assert_not_called()

    response = await owner.get(path)
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "no-store"
    result = response.json()
    assert result["current"] is result["access"] is result["forecast"] is None
    assert result["same_day_advice"] is None
    assert result["plan"]["planned_on"] == "2099-06-10"
    assert result["plan"]["daylight"]["local_date"] == "2099-06-10"
    assert result["plan"]["forecast_status"] == "unavailable"
    assert "Private meetup" not in response.text
    weather.weather.assert_awaited_once()
    weather.forecast.assert_awaited_once()
    access.report.assert_awaited_once()


async def test_trip_conditions_limits_only_authenticated_owners(
    trip_clients: tuple[AsyncClient, AsyncClient, AsyncClient],
    unavailable_providers: tuple[Mock, Mock], trip_limit: AsyncMock,
) -> None:
    _, owner, stranger = trip_clients
    saved = await owner.post("/trips", json={"trail_slug": "hurricane-hill"})
    path = f"/trips/{saved.json()['id']}/conditions"
    assert (await stranger.get(path)).status_code == 404
    trip_limit.assert_not_called()

    trip_limit.return_value = 7
    response = await owner.get(path)
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "7"
    assert response.headers["Cache-Control"] == "no-store"
    account = (await owner.get("/auth/me")).json()
    trip_limit.assert_awaited_once_with(account["id"])
    weather, access = unavailable_providers
    weather.weather.assert_not_called()
    access.report.assert_not_called()
    assert (await owner.get(path.removesuffix("/conditions"))).status_code == 200
