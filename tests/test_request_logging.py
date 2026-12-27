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


@pytest.mark.anyio
async def test_unexpected_failure_logs_type_without_request_data(catalog_app, catalog_client, caplog) -> None:
    @catalog_app.get("/diagnostic/{item}")
    def diagnostic(item: str) -> None:
        raise ValueError("unexpected internal detail")

    with caplog.at_level(logging.INFO, logger="trail_conditions"):
        response = await catalog_client.get("/diagnostic/private-id?note=private-note")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    record = next(record for record in caplog.records if record.getMessage() == "request.completed")
    payload = JsonFormatter().format(record)
    assert json.loads(payload)["exception_type"] == "ValueError"
    assert json.loads(payload)["route"] == "/diagnostic/{item}"
    assert json.loads(payload)["request_id"] == response.headers["X-Request-ID"]
    assert all(value not in payload for value in ("private-id", "private-note", "unexpected internal detail"))
