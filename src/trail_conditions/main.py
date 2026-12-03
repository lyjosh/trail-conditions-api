"""FastAPI entry point."""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.metadata import version

from fastapi import FastAPI
from httpx import AsyncClient

from trail_conditions.access import AccessService
from trail_conditions.conditions_routes import router as conditions_router
from trail_conditions.config import get_settings
from trail_conditions.elevation import ElevationClient
from trail_conditions.errors import register_error_handlers
from trail_conditions.health import router as health_router
from trail_conditions.http_client import JsonClient
from trail_conditions.nws import NWSClient
from trail_conditions.planning_routes import router as planning_router
from trail_conditions.rate_limit import RateLimiter, RateLimitMiddleware
from trail_conditions.redis_store import build_redis
from trail_conditions.request_logging import RequestLoggingMiddleware, configure_logging
from trail_conditions.roads import RoadClient
from trail_conditions.snowpack import SnowpackClient
from trail_conditions.trails import router as trails_router
from trail_conditions.weather import WeatherService
from trail_conditions.weather_cache import WeatherCache
from trail_conditions.weather_routes import router as weather_router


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
    app.include_router(trails_router)
    app.include_router(weather_router)
    app.include_router(conditions_router)
    app.include_router(planning_router)
    app.include_router(health_router)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RequestLoggingMiddleware)
    register_error_handlers(app)
    return app


app = create_app()
