"""Translate application failures into stable public API responses."""

from fastapi import FastAPI, Request
from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeout
from starlette.responses import JSONResponse

from trail_conditions.database import DatabaseConfigurationError
from trail_conditions.http_client import UpstreamError


class ForecastUnavailable(UpstreamError):
    """The configured NWS forecast request failed."""


async def forecast_unavailable(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "NWS forecast unavailable"}, status_code=502)


async def upstream_unavailable(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Upstream service unavailable"}, status_code=502)


async def database_unavailable(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Database unavailable"}, status_code=503)


async def internal_error(request: Request, error: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    headers = {"X-Request-ID": request_id} if request_id is not None else None
    return JSONResponse({"detail": "Internal server error"}, status_code=500, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ForecastUnavailable, forecast_unavailable)
    app.add_exception_handler(UpstreamError, upstream_unavailable)
    for error_type in (DatabaseConfigurationError, OperationalError, PoolTimeout):
        app.add_exception_handler(error_type, database_unavailable)
    app.add_exception_handler(Exception, internal_error)
