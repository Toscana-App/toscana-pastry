"""HTTP adapter to arca-processor, the standalone ARCA documents service.

The admin panel never talks to arca-processor directly: the backend forwards
each call and adds the server-only Bearer token (``ARCA_API_TOKEN``), so the
token never reaches the browser bundle.
"""

from __future__ import annotations

from collections.abc import AsyncIterable, Mapping

import httpx

# Request headers worth forwarding: the body format and what the caller accepts.
# Cookies and the user's Authorization header stay in the backend.
FORWARDED_REQUEST_HEADERS = ("accept", "content-type", "content-length")
CONNECT_TIMEOUT_SECONDS = 5.0


class ArcaProcessorUnavailableError(RuntimeError):
    """arca-processor did not answer (down, unreachable or too slow)."""


class ArcaProcessorStream:
    """An open upstream response; ``aclose`` releases the response and the client."""

    def __init__(self, client: httpx.AsyncClient, response: httpx.Response) -> None:
        self._client = client
        self.response = response

    async def aclose(self) -> None:
        try:
            await self.response.aclose()
        finally:
            await self._client.aclose()


class ArcaProcessorClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = httpx.Timeout(timeout_seconds, connect=CONNECT_TIMEOUT_SECONDS)
        self._transport = transport

    def _headers(self, incoming: Mapping[str, str]) -> dict[str, str]:
        headers = {
            name: incoming[name]
            for name in FORWARDED_REQUEST_HEADERS
            if name in incoming
        }
        if self._token:
            headers["authorization"] = f"Bearer {self._token}"
        return headers

    async def open(
        self,
        method: str,
        raw_path: str,
        raw_query: str,
        headers: Mapping[str, str],
        body: AsyncIterable[bytes] | None,
    ) -> ArcaProcessorStream:
        """Send one request and return the response with its body still unread.

        ``raw_path`` keeps its percent-encoding (file names travel as ``%2F``).
        """
        url = f"{self._base_url}{raw_path}"
        if raw_query:
            url = f"{url}?{raw_query}"
        client = httpx.AsyncClient(timeout=self._timeout, transport=self._transport)
        try:
            request = client.build_request(
                method, url, headers=self._headers(headers), content=body
            )
            response = await client.send(request, stream=True)
        except httpx.HTTPError as exc:
            await client.aclose()
            raise ArcaProcessorUnavailableError(
                f"arca-processor did not answer: {type(exc).__name__}"
            ) from exc
        except BaseException:
            await client.aclose()
            raise
        return ArcaProcessorStream(client, response)
