"""Shared transport for public upstream responses."""

from asyncio import sleep, timeout
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

from httpx import AsyncClient, HTTPError, NetworkError, RemoteProtocolError, Response, TimeoutException

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
RETRY_DELAY = 0.25
MAX_RETRY_DELAY = 2.0
REQUEST_DEADLINE = 12.0


class UpstreamError(Exception):
    """An upstream request failed or returned an unexpected payload."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


async def get_response(
    client: AsyncClient,
    url: str,
    *,
    params: dict[str, str | int | float] | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    try:
        async with timeout(REQUEST_DEADLINE):
            try:
                response = await client.get(url, params=params, headers=headers)
            except (TimeoutException, NetworkError, RemoteProtocolError):
                await sleep(RETRY_DELAY)
                response = await client.get(url, params=params, headers=headers)
            else:
                delay = retry_delay(response)
                if delay is not None and delay <= MAX_RETRY_DELAY:
                    await sleep(delay)
                    response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
    except TimeoutError as error:
        raise UpstreamError("Upstream request exceeded its deadline.") from error
    except HTTPError as error:
        failed_response = getattr(error, "response", None)
        status = failed_response.status_code if failed_response is not None else None
        raise UpstreamError("Upstream HTTP request failed.", status_code=status) from error
    return response


def retry_delay(response: Response) -> float | None:
    if response.status_code not in RETRYABLE_STATUS:
        return None
    header = response.headers.get("retry-after")
    if header is None:
        return RETRY_DELAY
    if header.isascii() and header.isdecimal():
        return float(header)
    try:
        retry_at = parsedate_to_datetime(header)
    except (ValueError, OverflowError, TypeError):
        return RETRY_DELAY
    if retry_at.utcoffset() is None:
        retry_at = retry_at.replace(tzinfo=UTC)
    return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())


class JsonClient:
    def __init__(self, client: AsyncClient) -> None:
        self._client = client

    async def get(
        self,
        url: str,
        *,
        params: dict[str, str | int | float] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any] | list[Any]:
        response = await get_response(self._client, url, params=params, headers=headers)
        try:
            payload = response.json()
        except ValueError as error:
            raise UpstreamError("Upstream response was not JSON.") from error

        if not isinstance(payload, (dict, list)):
            raise UpstreamError("Upstream JSON must be an object or an array.")
        return payload
