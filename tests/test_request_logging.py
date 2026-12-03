import json
import logging
from re import fullmatch

import pytest
from httpx import AsyncClient

from trail_conditions.request_logging import JsonFormatter


def test_formatter_produces_structured_context() -> None:
    record = logging.LogRecord("trail_conditions", logging.INFO, __file__, 1, "request.completed", (), None)
    record.context = {"request_id": "abc", "route": "/trails/{slug}", "status": 200}
    payload = json.loads(JsonFormatter().format(record))
    assert payload["event"] == "request.completed"
    assert payload["level"] == "INFO"
    assert payload["route"] == "/trails/{slug}"
    assert payload["request_id"] == "abc"


@pytest.mark.anyio
async def test_request_id_is_generated_by_the_api(catalog_client: AsyncClient) -> None:
    response = await catalog_client.get("/trails", headers={"X-Request-ID": "caller-controlled"})
    assert fullmatch(r"[a-f0-9]{32}", response.headers["X-Request-ID"])
