import pytest
from httpx import AsyncClient, MockTransport, ReadTimeout, Request, Response

from trail_conditions.http_client import JsonClient, UpstreamError

pytestmark = pytest.mark.anyio


async def test_client_passes_query_parameters_and_headers() -> None:
    def upstream(request: Request) -> Response:
        assert request.url.params["point"] == "47,-121"
        assert request.headers["accept"] == "application/geo+json"
        return Response(200, json={"found": True})

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        assert await JsonClient(client).get(
            "https://example.org",
            params={"point": "47,-121"},
            headers={"Accept": "application/geo+json"},
        ) == {"found": True}


@pytest.mark.parametrize("status,body,expected", [(503, b"busy", 503), (200, b"bad JSON", None)])
async def test_client_reports_invalid_responses(
    status: int, body: bytes, expected: int | None
) -> None:
    transport = MockTransport(lambda request: Response(status, content=body))
    async with AsyncClient(transport=transport) as client:
        with pytest.raises(UpstreamError) as error:
            await JsonClient(client).get("https://example.org")
    assert error.value.status_code == expected


async def test_transient_network_failure_retries_once() -> None:
    calls = 0

    def upstream(request: Request) -> Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ReadTimeout("slow", request=request)
        return Response(200, json={"retried": True})

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        assert await JsonClient(client).get("https://example.org") == {"retried": True}
    assert calls == 2


@pytest.mark.parametrize("status,retry_after", [(429, "60"), (404, "0")])
async def test_no_retry_when_budget_or_status_precludes_it(status: int, retry_after: str) -> None:
    calls = 0

    def upstream(request: Request) -> Response:
        nonlocal calls
        calls += 1
        return Response(status, headers={"Retry-After": retry_after})

    async with AsyncClient(transport=MockTransport(upstream)) as client:
        with pytest.raises(UpstreamError) as error:
            await JsonClient(client).get("https://example.org")
    assert calls == 1
    assert error.value.status_code == status
