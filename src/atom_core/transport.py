from __future__ import annotations

from typing import Any

import httpx


class HttpTransport:
    def __init__(
        self,
        *,
        timeout: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.timeout = timeout
        self._client = client

    async def get(
        self,
        provider_url: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Any:
        if self._client is not None:
            response = await self._client.get(
                _url(provider_url, path),
                params=params,
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.json()

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(_url(provider_url, path), params=params)
            response.raise_for_status()
            return response.json()

    async def post(self, provider_url: str, path: str, payload: dict[str, Any]) -> Any:
        if self._client is not None:
            response = await self._client.post(
                _url(provider_url, path),
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.json()

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(_url(provider_url, path), json=payload)
            response.raise_for_status()
            return response.json()


def _url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}{path}"


def drop_none(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if value is not None}
