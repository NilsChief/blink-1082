"""A stand-in sign for testing. It checks messages as strictly as the manual describes.

Use it inside the app by choosing "Simulator" as a sign's connection, or run it on a
network port to test the network path too:

    python -m app.transport.simulator --port 10001
"""

import argparse
import asyncio

from ..protocol.packet import EOT, ETX, SOH, STX, checksum


class SimulatedSign:
    def __init__(self) -> None:
        self.status = 0x40
        self.files: dict[str, bytes] = {"A": b""}
        self.sizes: dict[str, int] = {"A": 1024}
        self.pictures: dict[str, bytes] = {}
        self.sounds: list[bytes] = []
        self.sequence = "A"
        self.clock = ""
        self._buffer = b""

    def feed(self, data: bytes) -> bytes:
        """Take bytes as they arrive and return whatever the sign would answer."""
        self._buffer += data
        replies = b""
        while (end := self._buffer.find(EOT)) >= 0:
            packet, self._buffer = self._buffer[: end + 1], self._buffer[end + 1 :]
            replies += self._handle(packet)
        return replies

    def _handle(self, packet: bytes) -> bytes:
        start = packet.find(SOH)
        if start < 5 or packet[:start].strip(b"\x00") or packet[start + 4 : start + 5] != STX:
            return b""
        if packet[start + 1 : start + 2] not in (b"Z", b"^", b"1", b"?"):
            return b""
        body, etx, tail = packet[start + 5 : -1].partition(ETX)
        if etx and tail and tail != checksum(body):
            self.status |= 0x10
            return b""
        return self._run(body)

    def _run(self, body: bytes) -> bytes:
        if body == b"E4":
            self.status = 0x40
        elif body == b"F*":
            reply, self.status = b"E*" + bytes([self.status]), 0x40
            return self._reply(reply)
        elif body == b"F)":
            running = b"FF" if self.files.get("0") else b"FE"
            return self._reply(b"E)0" + running + b"00AFF00")
        elif body == b'F"':
            used = sum(self.sizes.values())
            return self._reply(b'E"SIMULATEA01261200SFF7000,%04X' % (0x7000 - used))
        elif body.startswith(b"E$"):
            self._set_memory(body[2:].decode("ascii"))
        elif body.startswith(b"A") and len(body) >= 2:
            label = chr(body[1])
            if len(body) - 2 > (125 if label == "0" else self.sizes.get(label, 0)):
                self.status |= 0x20
            else:
                self.files[label] = body[2:]
        elif body.startswith(b"I"):
            self._set_picture(body)
        elif body.startswith(b"E.SU"):
            self.sequence = body[4:].decode("ascii")
            if any(label not in self.sizes for label in self.sequence):
                self.status |= 0x20
        elif body.startswith(b"E "):
            self.clock = body[2:].decode("ascii")
        elif body == b"E'S":
            pass
        elif body.startswith((b"E!", b"E(")):
            self.sounds.append(body)
        else:
            self.status |= 0x20
        return b""

    def _set_picture(self, body: bytes) -> None:
        label, size, rows = chr(body[1]), body[2:6], body[6:].split(b"\r")[:-1]
        height, width = int(size[:2], 16), int(size[2:], 16)
        fits = len(rows) == height and all(len(row) == width for row in rows)
        if self.pictures.get(label, b"")[:4] != size or not fits:
            self.status |= 0x20
        else:
            self.pictures[label] = size + b"".join(rows)

    def _set_memory(self, table: str) -> None:
        self.files.clear()
        self.sizes.clear()
        self.pictures.clear()
        for i in range(0, len(table), 11):
            entry = table[i : i + 11]
            if entry[1] == "D":
                self.pictures[entry[0]] = entry[3:7].encode("ascii")
            else:
                self.sizes[entry[0]] = int(entry[3:7], 16)

    @staticmethod
    def _reply(body: bytes) -> bytes:
        return b"\x00" * 20 + SOH + b"000" + STX + body + ETX + checksum(body) + EOT


class SimulatorLink:
    def __init__(self, sign: SimulatedSign):
        self._sign, self._replies = sign, b""

    async def write(self, data: bytes) -> None:
        self._replies += self._sign.feed(data)

    async def read_reply(self, timeout: float) -> bytes | None:
        reply, self._replies = self._replies, b""
        return reply or None

    async def close(self) -> None:
        pass


async def serve(sign: SimulatedSign, host: str, port: int, verbose: bool = False) -> asyncio.Server:
    busy = asyncio.Lock()

    async def client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        # Like the real adapter, accept one connection at a time.
        if not busy.locked():
            async with busy:
                while data := await reader.read(4096):
                    if verbose:
                        print("received", data, flush=True)
                    writer.write(sign.feed(data))
                    await writer.drain()
        writer.close()

    return await asyncio.start_server(client, host, port)


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Stand-in BetaBrite sign")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=10001)
    args = parser.parse_args()
    server = await serve(SimulatedSign(), args.host, args.port, verbose=True)
    print(f"Simulated sign on {args.host}:{args.port}", flush=True)
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(_main())
