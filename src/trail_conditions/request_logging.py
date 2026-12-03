"""Structured request logs without raw URL paths or query parameters."""

import json
import logging
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

LOGGER = logging.getLogger("trail_conditions")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        fields = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        fields.update(getattr(record, "context", {}))
        return json.dumps(fields, separators=(",", ":"))


def configure_logging(level: str) -> None:
    LOGGER.setLevel(level)
    LOGGER.propagate = False
    if not LOGGER.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        LOGGER.addHandler(handler)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        started = perf_counter()
        request_id = uuid4().hex
        request.state.request_id = request_id
        status = 500
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            LOGGER.log(
                logging.ERROR if status >= 500 else logging.INFO,
                "request.completed",
                extra={"context": {
                    "request_id": request_id,
                    "method": request.method,
                    "route": getattr(route, "path", None),
                    "status": status,
                    "duration_ms": round((perf_counter() - started) * 1000, 2),
                }},
            )
