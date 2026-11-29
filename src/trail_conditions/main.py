"""FastAPI entry point."""

from importlib.metadata import version

from fastapi import FastAPI

from trail_conditions.trails import router as trails_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="Trail Conditions API",
        version=version("trail-conditions-api"),
        description="Washington hiking trail information.",
    )
    app.include_router(trails_router)
    return app


app = create_app()
