"""Shared transport for public upstream responses."""

from typing import Any

from httpx import AsyncClient, HTTPError, Response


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
    response: Response | None = None
    try:
        response = await client.get(url, params=params, headers=headers)
        response.raise_for_status()
    except HTTPError as error:
        status = response.status_code if response is not None else None
        raise UpstreamError("Upstream HTTP request failed.", status_code=status) from error
    return response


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
