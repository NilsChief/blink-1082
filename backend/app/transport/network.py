"""Reaches a sign through a serial-to-network adapter, such as a Lantronix UDS."""

import asyncio

from ..protocol.packet import EOT
from .base import SignUnreachable

CONNECT_TIMEOUT = 5.0


class NetworkLink:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self._reader, self._writer = reader, writer

    @classmethod
    async def open(cls, host: str, port: int) -> NetworkLink:
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                return cls(*await asyncio.open_connection(host, port))
        except TimeoutError as err:
            raise SignUnreachable(f"No answer from {host} on port {port}.") from err
        except ConnectionRefusedError as err:
            raise SignUnreachable(
                f"{host} refused the connection on port {port}. "
                "Another program may be using the sign, or the port may be wrong."
            ) from err
        except OSError as err:
            raise SignUnreachable(f"Can't reach {host} on port {port}: {err}") from err

    async def write(self, data: bytes) -> None:
        try:
            self._writer.write(data)
            await self._writer.drain()
        except OSError as err:
            raise SignUnreachable(f"The connection to the sign was lost: {err}") from err

    async def read_reply(self, timeout: float) -> bytes | None:
        try:
            async with asyncio.timeout(timeout):
                # With 8 data bits an even-parity EOT arrives as 0x84.
                return await self._reader.readuntil((EOT, b"\x84"))
        except TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError:
            return None
        except OSError as err:
            raise SignUnreachable(f"The connection to the sign was lost: {err}") from err

    async def close(self) -> None:
        self._writer.close()
        try:
            async with asyncio.timeout(2):
                await self._writer.wait_closed()
        except TimeoutError, OSError:
            pass
