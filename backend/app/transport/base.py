"""What every way of reaching a sign has in common."""

from typing import Protocol

# 9600 baud with 11 bits per character is the slowest framing the sign uses at that speed.
BITS_PER_BYTE = 11


class SignUnreachable(Exception):
    """No connection to the sign or its adapter. Worth trying again later."""


class Link(Protocol):
    """An open connection to one sign."""

    async def write(self, data: bytes) -> None: ...

    async def read_reply(self, timeout: float) -> bytes | None:
        """Return raw bytes up to the end of a reply, or None if nothing complete arrives."""
        ...

    async def close(self) -> None: ...
