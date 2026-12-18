"""Read-only HTTP client for the PropertyMaster API.

This is the only module that talks to the network. It exposes GET and nothing else, and it turns
every failure into a ToolError with a short, readable message (never a stack trace, never the token).
"""

import asyncio
import logging
from collections.abc import Mapping, Sequence
from typing import Any

import httpx
from mcp.server.mcpserver.exceptions import ToolError

from propertymaster_mcp.config import Settings

# Logs go to stderr (configured in server.py): stdout belongs to the MCP protocol on stdio.
logger = logging.getLogger("propertymaster_mcp")

TIMEOUT_SECONDS = 10.0
MAX_ATTEMPTS = 2  # one try plus one retry
MAX_MESSAGE_LENGTH = 300

MSG_UNAUTHORIZED = "Token expired or invalid, issue a new one"
MSG_FORBIDDEN = "No access to that property"
MSG_UNAVAILABLE = "PropertyMaster API unavailable, try again"

QueryValue = str | int | bool | Sequence[str | int]


class PropertyMasterClient:
    def __init__(self, settings: Settings, *, retry_delay: float = 0.5) -> None:
        self._token = settings.api_token.get_secret_value()
        self._retry_delay = retry_delay
        self._http = httpx.AsyncClient(
            base_url=settings.base_url,
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
            timeout=TIMEOUT_SECONDS,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def get(self, path: str, params: Mapping[str, QueryValue | None] | None = None) -> Any:
        """GET `path` and return the parsed JSON body, or raise ToolError.

        Timeouts, connection errors and 5xx responses are retried once. 4xx responses are not,
        because repeating the same request cannot change the answer.
        """
        query = {k: v for k, v in (params or {}).items() if v is not None}
        response: httpx.Response | None = None

        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = await self._http.get(path, params=query)
            except httpx.TimeoutException:
                logger.warning("GET %s timed out (attempt %d)", path, attempt)
            except httpx.TransportError as exc:
                # Log only the exception type: the message can contain the full URL.
                logger.warning("GET %s failed: %s (attempt %d)", path, type(exc).__name__, attempt)
            else:
                logger.info("GET %s -> %d", path, response.status_code)
                if response.status_code < 500:
                    break
            if attempt < MAX_ATTEMPTS:
                await asyncio.sleep(self._retry_delay)

        if response is None or response.status_code >= 500:
            raise ToolError(MSG_UNAVAILABLE)
        return self._parse(response)

    def _parse(self, response: httpx.Response) -> Any:
        status = response.status_code
        if status == 401:
            raise ToolError(MSG_UNAUTHORIZED)
        if status == 403:
            raise ToolError(MSG_FORBIDDEN)
        if status in (400, 404):
            raise ToolError(self._api_message(response))
        if status >= 400:
            raise ToolError(f"PropertyMaster API returned an unexpected response (HTTP {status})")
        try:
            return response.json()
        except ValueError:
            # Typically a web page: the base URL points at the website instead of the API.
            logger.warning("The response was not JSON. Check that PROPERTYMASTER_BASE_URL is the API, not the web app.")
            raise ToolError(MSG_UNAVAILABLE) from None

    def _api_message(self, response: httpx.Response) -> str:
        """Pull a readable message out of a 400/404 body: plain text, {message}, {error} or ProblemDetails."""
        fallback = f"The API rejected the request (HTTP {response.status_code})"
        try:
            body: Any = response.json()
        except ValueError:
            body = response.text
        if isinstance(body, dict):
            body = next(
                (body[k] for k in ("message", "error", "detail", "title") if isinstance(body.get(k), str)),
                None,
            )
        if not isinstance(body, str) or not body.strip():
            return fallback
        # Defence in depth: never let the token out, even if the API were to echo it back.
        return body.strip().replace(self._token, "***")[:MAX_MESSAGE_LENGTH]
