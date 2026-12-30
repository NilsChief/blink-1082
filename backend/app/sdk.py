"""What a module can use. See modules/README.md for how to write one."""

import json
from dataclasses import dataclass
from typing import Any

import httpx

TIMEOUT = 15.0
MAX_BYTES = 5_000_000


class ModuleError(Exception):
    """Raise this with a plain explanation. It is shown on the Modules page."""


@dataclass(frozen=True)
class Time:
    """The sign's own clock, which keeps running without updates."""


class Web:
    """Fetches from the web, with a time limit, a size limit and plain error messages."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self._client = httpx.AsyncClient(
            timeout=TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; LED sign)"},
            transport=transport,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def get(self, url: str, params: dict | None = None, headers: dict | None = None) -> bytes:
        try:
            async with self._client.stream("GET", url, params=params, headers=headers) as answer:
                data = b""
                async for chunk in answer.aiter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise ModuleError("The answer was too large.")
        except httpx.TimeoutException as err:
            raise ModuleError("The website took too long to answer.") from err
        except (httpx.HTTPError, httpx.InvalidURL, ValueError) as err:
            raise ModuleError(f"The website could not be reached: {err}") from err
        if answer.status_code == 429:
            raise ModuleError("The website has had too many requests. The app will try again.")
        if answer.status_code >= 400:
            raise ModuleError(f"The website answered with error {answer.status_code}.")
        return data

    async def get_json(
        self, url: str, params: dict | None = None, headers: dict | None = None
    ) -> Any:
        try:
            return json.loads(await self.get(url, params, headers))
        except ValueError as err:
            raise ModuleError("The website did not answer with JSON.") from err
