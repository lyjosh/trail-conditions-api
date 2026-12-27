"""Process liveness and dependency readiness endpoints."""

import logging
from asyncio import gather
from typing import Literal

from fastapi import APIRouter, Request, Response
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from trail_conditions.database import DatabaseConfigurationError, get_session_factory
from trail_conditions.request_logging import LOGGER

router = APIRouter(tags=["operations"])
State = Literal["ok", "unavailable", "disabled"]


def database_ready() -> bool:
    try:
        with get_session_factory()() as session:
            session.execute(text("SET LOCAL statement_timeout = '2s'"))
            return bool(session.scalar(text(
                "SELECT to_regclass('trails') IS NOT NULL "
                "AND to_regclass('ix_trails_trailhead_geography') IS NOT NULL "
                "AND to_regclass('ix_trails_trailhead_geometry') IS NOT NULL "
                "AND to_regclass('trail_routes') IS NOT NULL "
                "AND to_regclass('peaks') IS NOT NULL "
                "AND to_regclass('trail_elevation_profiles') IS NOT NULL "
                "AND to_regclass('users') IS NOT NULL "
                "AND to_regclass('user_sessions') IS NOT NULL "
                "AND to_regclass('account_tokens') IS NOT NULL "
                "AND to_regclass('trips') IS NOT NULL "
                "AND to_regclass('trip_checklist_items') IS NOT NULL"
            )))
    except (SQLAlchemyError, DatabaseConfigurationError):
        return False


async def redis_status(redis: Redis | None) -> State:
    if redis is None:
        return "disabled"
    try:
        return "ok" if await redis.ping() else "unavailable"
    except RedisError:
        return "unavailable"


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", responses={503: {"description": "A configured dependency is unavailable"}})
async def ready(request: Request, response: Response) -> dict[str, str]:
    redis: Redis | None = getattr(request.app.state, "redis", None)
    database, cache = await gather(run_in_threadpool(database_ready), redis_status(redis))
    if not database or cache == "unavailable":
        response.status_code = 503
    state = {
        "status": "ready" if response.status_code != 503 else "unavailable",
        "database": "ok" if database else "unavailable",
        "redis": cache,
    }
    LOGGER.log(logging.WARNING if response.status_code == 503 else logging.DEBUG, "readiness.checked",
               extra={"context": {"request_id": getattr(request.state, "request_id", None), **state}})
    return state
