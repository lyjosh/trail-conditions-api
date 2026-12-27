"""Structured request logs without raw URL paths or query parameters."""

import json
import logging
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from trail_conditions.errors import internal_error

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
        failure_type = None
        try:
            response = await call_next(request)
        except Exception as error:
            failure_type = type(error).__name__
            response = await internal_error(request, error)
        response.headers["X-Request-ID"] = request_id
        route = request.scope.get("route")
        status = response.status_code
        context = {
            "request_id": request_id,
            "method": request.method,
            "route": getattr(route, "path", None),
            "status": status,
            "duration_ms": round((perf_counter() - started) * 1000, 2),
        }
        if failure_type is not None:
            context["exception_type"] = failure_type
        LOGGER.log(logging.ERROR if status >= 500 else logging.INFO, "request.completed", extra={"context": context})
        return response
