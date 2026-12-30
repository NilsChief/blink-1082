"""Sending over a real network connection to the simulated sign."""

import asyncio
from contextlib import asynccontextmanager

import pytest

from app.protocol.commands import Text, write_message
from app.services import signs as service_module
from app.services.signs import SignService, Target
from app.services.test_cards import CARDS
from app.transport.simulator import SimulatedSign, serve


class FakeSession:
    def __init__(self, rows):
        self.rows = rows

    def add(self, row):
        self.rows.append(row)

    async def execute(self, _):
        pass

    async def commit(self):
        pass


class FakeDatabase:
    def __init__(self):
        self.rows = []

    @asynccontextmanager
    async def session(self):
        yield FakeSession(self.rows)


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    for name in ("SETTLE", "MEMORY_SETTLE", "SOUND_SETTLE", "PICTURE_PAUSE"):
        monkeypatch.setattr(service_module, name, 0.01)
    monkeypatch.setattr(service_module, "REPLY_TIMEOUT", 0.3)
    monkeypatch.setattr(service_module, "QUICK_RETRY_DELAY", 0.01)
    monkeypatch.setattr(service_module, "RETRY_DELAYS", (0.1,))


def text(value):
    return [write_message([Text(value)])]


def target(port, sign_id=1):
    return Target(sign_id, "Test", "network", "127.0.0.1", port, 115200, "Z", "00")


async def free_port():
    server = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()
    return port


def test_confirmed_send_and_check():
    async def run():
        sign, db = SimulatedSign(), FakeDatabase()
        server = await serve(sign, "127.0.0.1", 0)
        service = SignService(db)
        where = target(server.sockets[0].getsockname()[1])
        assert (await service.send(where, text("HELLO"), "HELLO", "test")).result == "confirmed"
        assert sign.files["A"].endswith(b"HELLO")
        checked = await service.check(where)
        assert checked["result"] == "confirmed" and checked["info"]["firmware"] == "SIMULATEA"
        assert [r.action for r in db.rows] == ["send", "connection test"]
        server.close()

    asyncio.run(run())


def test_sign_reports_message_too_large():
    async def run():
        server = await serve(SimulatedSign(), "127.0.0.1", 0)
        service, where = SignService(FakeDatabase()), target(server.sockets[0].getsockname()[1])
        await service.send(where, [b"E$AAL0010FF00"], "", "test")
        result = await service.send(where, text("x" * 50), "", "test")
        assert result.result == "failed" and not result.retrying
        server.close()

    asyncio.run(run())


def test_every_test_card_and_a_sound():
    async def run():
        sign = SimulatedSign()
        server = await serve(sign, "127.0.0.1", 0)
        service, where = SignService(FakeDatabase()), target(server.sockets[0].getsockname()[1])
        for card in CARDS.values():
            result = await service.send(where, card.commands(), "", "test", b"E(1")
            assert result.result == "confirmed", card.title
        assert sign.pictures["C"].startswith(b"0709011000110")
        assert sign.sounds[-2:] == [b"E!00", b"E(1"]
        server.close()

    asyncio.run(run())


def test_silent_sign_is_unconfirmed():
    async def run():
        async def swallow(reader, writer):
            while await reader.read(100):
                pass
            writer.close()

        server = await asyncio.start_server(swallow, "127.0.0.1", 0)
        service, where = SignService(FakeDatabase()), target(server.sockets[0].getsockname()[1])
        assert (await service.send(where, text("X"), "X", "test")).result == "sent_unconfirmed"
        server.close()

    asyncio.run(run())


def test_offline_sign_gets_only_the_newest_message():
    async def run():
        port, db, sign = await free_port(), FakeDatabase(), SimulatedSign()
        service, where = SignService(db), target(port)
        for word in ("OLD", "NEW"):
            result = await service.send(where, text(word), word, "test")
            assert result.result == "failed" and result.retrying
        server = await serve(sign, "127.0.0.1", port)
        async with asyncio.timeout(3):
            while service.is_retrying(1):
                await asyncio.sleep(0.02)
        await asyncio.sleep(0.15)
        assert sign.files["A"].endswith(b"NEW")
        assert [(r.action, r.content) for r in db.rows][-1] == ("send (retry)", "NEW")
        assert sum(r.action == "send (retry)" for r in db.rows) == 1
        await service.close()
        server.close()

    asyncio.run(run())


def test_simultaneous_sends_take_turns():
    async def run():
        sign, db = SimulatedSign(), FakeDatabase()
        server = await serve(sign, "127.0.0.1", 0)
        service, port = SignService(db), server.sockets[0].getsockname()[1]
        # Two entries for the same address still share one connection.
        results = await asyncio.gather(
            *(service.send(target(port, i), text(f"N{i}"), "", "test") for i in (1, 2, 3))
        )
        assert [r.result for r in results] == ["confirmed"] * 3
        server.close()

    asyncio.run(run())
