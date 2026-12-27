"""FastAPI entry point."""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.metadata import version

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from httpx import AsyncClient

from trail_conditions.access import AccessService
from trail_conditions.api import router
from trail_conditions.config import get_settings
from trail_conditions.elevation import ElevationClient
from trail_conditions.errors import register_error_handlers
from trail_conditions.http_client import JsonClient
from trail_conditions.nws import NWSClient
from trail_conditions.rate_limit import RateLimiter, RateLimitMiddleware
from trail_conditions.redis_store import build_redis
from trail_conditions.request_logging import RequestLoggingMiddleware, configure_logging
from trail_conditions.roads import RoadClient
from trail_conditions.snowpack import SnowpackClient
from trail_conditions.weather import WeatherService
from trail_conditions.weather_cache import WeatherCache


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    async with AsyncExitStack() as stack:
        client = await stack.enter_async_context(AsyncClient(timeout=4.0))
        redis = build_redis(settings)
        if redis is not None:
            await stack.enter_async_context(redis)
        app.state.redis = redis
        app.state.rate_limiter = (
            RateLimiter(redis, settings.rate_limit_requests, settings.rate_limit_window_seconds)
            if redis is not None else None
        )
        app.state.auth_rate_limiter = (
            RateLimiter(
                redis, settings.auth_rate_limit_requests, settings.auth_rate_limit_window_seconds,
                namespace="auth-rate",
            )
            if redis is not None else None
        )
        app.state.trip_conditions_limiter = (
            RateLimiter(
                redis, settings.trip_conditions_rate_limit_requests, settings.rate_limit_window_seconds,
                namespace="trip-conditions-rate",
            )
            if redis is not None else None
        )
        cache = None
        if redis is not None:
            cache = WeatherCache(
                redis,
                weather_ttl=settings.weather_cache_ttl_seconds,
                forecast_ttl=settings.forecast_cache_ttl_seconds,
            )
        http = JsonClient(client)
        app.state.access_service = AccessService(RoadClient(client))
        app.state.weather_service = WeatherService(
            NWSClient(http, settings.nws_user_agent),
            ElevationClient(http),
            SnowpackClient(http),
            cache,
        )
        yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Trail Conditions API",
        version=version("trail-conditions-api"),
        description="Washington hiking trail information and nearby weather data.",
        lifespan=lifespan,
    )
    settings = get_settings()
    app.state.settings = settings
    app.include_router(router)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.auth_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Protection"],
        expose_headers=["Retry-After", "X-Request-ID"],
    )
    register_error_handlers(app)
    return app


app = create_app()
