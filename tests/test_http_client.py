import pytest
from httpx import AsyncClient, MockTransport, Request, Response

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
