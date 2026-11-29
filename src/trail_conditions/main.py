"""FastAPI entry point."""

from importlib.metadata import version

from fastapi import FastAPI


def create_app() -> FastAPI:
    return FastAPI(
        title="Trail Conditions API",
        version=version("trail-conditions-api"),
        description="Washington hiking trail information.",
    )


app = create_app()
