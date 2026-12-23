from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from trail_conditions.accounts.models import AccountToken, User, UserSession
from trail_conditions.database import get_session
from trail_conditions.main import create_app
from trail_conditions.models import Base, Trail
from trail_conditions.seed import load_trails


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def catalog_app() -> Iterator[FastAPI]:
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine, tables=[
        Trail.__table__, User.__table__, UserSession.__table__, AccountToken.__table__,
    ])
    factory = sessionmaker(bind=engine)
    with factory.begin() as session:
        session.add_all(Trail(**trail.model_dump(mode="json")) for trail in load_trails())

    def test_session() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = test_session
    try:
        yield app
    finally:
        engine.dispose()


@pytest.fixture
async def catalog_client(catalog_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=catalog_app), base_url="http://testserver"
    ) as client:
        yield client
