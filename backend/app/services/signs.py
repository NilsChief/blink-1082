"""Sends to signs, one message at a time per connection, and keeps the update log."""

import asyncio
import logging
import time
from collections import defaultdict
from dataclasses import asdict, dataclass

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from ..models.tables import Sign, UpdateLog, utcnow
from ..protocol import commands
from ..protocol.packet import ReplyError, build_packet, parse_reply
from ..transport.base import BITS_PER_BYTE, Link, SignUnreachable
from ..transport.network import NetworkLink
from ..transport.simulator import SimulatedSign, SimulatorLink
from .database import Database

log = logging.getLogger("blink.signs")

# How long to give the sign to act on a command before sending the next.
SETTLE = 0.3
# Setting the clock keeps the sign busy for longer.
CLOCK_SETTLE = 1.0
MEMORY_SETTLE = 1.0
# The sign can't receive while it beeps. The manual asks for at least 3 seconds.
SOUND_SETTLE = 3.0
# The manual asks for at least 0.1 seconds between a picture's size and its rows.
PICTURE_PAUSE = 0.15
REPLY_TIMEOUT = 2.5
QUICK_RETRY_DELAY = 1.0
# Seconds between later attempts while a sign is offline. The last one repeats.
RETRY_DELAYS = (15, 30, 60, 120, 300)


@dataclass(frozen=True)
class Target:
    """What is needed to reach a sign, separate from the database row."""

    id: int
    name: str
    connection_type: str
    host: str | None
    port: int | None
    baud_rate: int
    type_code: str
    sign_address: str

    @classmethod
    def of(cls, sign: Sign) -> Target:
        return cls(**{field: getattr(sign, field) for field in cls.__dataclass_fields__})

    @property
    def line(self) -> tuple:
        """Signs that share a line must take turns."""
        if self.connection_type == "network":
            return (self.host, self.port)
        return ("simulator", self.id)


@dataclass
class Result:
    result: str  # confirmed, sent_unconfirmed, failed or info
    error: str | None = None
    retrying: bool = False


class SignService:
    def __init__(self, database: Database):
        self._db = database
        self._lines: defaultdict[tuple, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._newest: defaultdict[int, int] = defaultdict(int)
        self._retries: dict[int, asyncio.Task] = {}
        # How often each sign's memory or running order was changed, which may end an alert.
        self.erased: defaultdict[int, int] = defaultdict(int)
        self._simulators: defaultdict[int, SimulatedSign] = defaultdict(SimulatedSign)

    async def close(self) -> None:
        for task in self._retries.values():
            task.cancel()
        await asyncio.gather(*self._retries.values(), return_exceptions=True)

    def forget(self, sign_id: int) -> None:
        """Drop waiting messages, for example because the sign was changed or deleted."""
        self._newest[sign_id] += 1
        if task := self._retries.pop(sign_id, None):
            task.cancel()

    def is_retrying(self, sign_id: int) -> bool:
        return sign_id in self._retries

    async def send(
        self,
        target: Target,
        bodies: list[bytes],
        description: str,
        source: str,
        sound: bytes | None = None,
        action: str = "send",
        keep_trying: bool = True,
        log_failure: bool = True,
        replace: bool = True,
    ) -> Result:
        """Send now. If the sign is offline, keep trying in the background.

        `replace` drops an older message that is still waiting for the sign.
        """
        if replace:
            self.forget(target.id)
        turn = self._newest[target.id]
        started = time.monotonic()
        outcome = await self._attempt(target, bodies, sound, turn)
        if outcome.result == "failed" and outcome.retrying:
            await asyncio.sleep(QUICK_RETRY_DELAY)
            outcome = await self._attempt(target, bodies, sound, turn)
        if outcome.retrying and keep_trying and self._newest[target.id] == turn:
            self._retries[target.id] = asyncio.create_task(
                self._keep_trying(target, bodies, sound, description, source, turn)
            )
        if log_failure or outcome.result != "failed":
            await self.record(target, action, outcome, source, description, started)
        return outcome

    async def _attempt(
        self, target: Target, bodies: list[bytes], sound: bytes | None, turn: int
    ) -> Result:
        async with self._lines[target.line]:
            if self._newest[target.id] != turn:
                return Result("info", "Skipped, because a newer message replaced it.")
            try:
                return await self._deliver(target, bodies, sound)
            except SignUnreachable as err:
                return Result("failed", str(err), retrying=True)

    async def _keep_trying(
        self,
        target: Target,
        bodies: list[bytes],
        sound: bytes | None,
        description: str,
        source: str,
        turn: int,
    ) -> None:
        attempt = 0
        while True:
            await asyncio.sleep(RETRY_DELAYS[min(attempt, len(RETRY_DELAYS) - 1)])
            attempt += 1
            started = time.monotonic()
            outcome = await self._attempt(target, bodies, sound, turn)
            if not outcome.retrying:
                if self._newest[target.id] == turn:
                    self._retries.pop(target.id, None)
                await self.record(target, "send (retry)", outcome, source, description, started)
                return
            log.info("%s is still offline after retry %d", target.name, attempt)

    async def _open(self, target: Target) -> Link:
        if target.connection_type == "network":
            assert target.host and target.port
            return await NetworkLink.open(target.host, target.port)
        if target.connection_type == "simulator":
            return SimulatorLink(self._simulators[target.id])
        raise SignUnreachable("Serial signs are not supported yet.")

    async def _write(self, link: Link, target: Target, body: bytes) -> None:
        packet = build_packet(body, target.type_code, target.sign_address)
        # The adapter takes the bytes at once but passes them on at serial speed.
        seconds_per_byte = BITS_PER_BYTE / target.baud_rate
        real = target.connection_type != "simulator"
        if body.startswith(b"I"):
            split = packet.index(body) + commands.PICTURE_HEAD
            await link.write(packet[:split])
            if real:
                await asyncio.sleep(split * seconds_per_byte + PICTURE_PAUSE)
            packet = packet[split:]
        await link.write(packet)
        if real:
            settle = {
                b"E$": MEMORY_SETTLE,
                b"E(": SOUND_SETTLE,
                b"E ": CLOCK_SETTLE,
                b"E'": CLOCK_SETTLE,
            }.get(body[:2], SETTLE)
            await asyncio.sleep(len(packet) * seconds_per_byte + settle)

    async def _deliver(self, target: Target, bodies: list[bytes], sound: bytes | None) -> Result:
        link = await self._open(target)
        try:
            await self._write(link, target, commands.CLEAR_STATUS)
            for body in bodies:
                if body.startswith((b"E$", b"E.")):
                    self.erased[target.id] += 1
                await self._write(link, target, body)
            await self._write(link, target, commands.READ_STATUS)
            reply = await link.read_reply(REPLY_TIMEOUT)
            if reply is None:
                # The sign may have been busy with the last command.
                await self._write(link, target, commands.READ_STATUS)
                reply = await link.read_reply(REPLY_TIMEOUT)
            note = None
            if reply and bodies[-1] == commands.write_dark(commands.PRIORITY_LABEL):
                note = await self._check_dark(link, target)
            if sound:
                await self._write(link, target, commands.SPEAKER_ON)
                await self._write(link, target, sound)
        finally:
            await link.close()
        if reply is None:
            return Result("sent_unconfirmed", "The sign did not reply, so check it by eye.")
        try:
            errors = commands.status_errors(parse_reply(reply))
        except ValueError as err:
            return Result("sent_unconfirmed", str(err))
        return Result("failed", " ".join(errors)) if errors else Result("confirmed", note)

    async def _check_dark(self, link: Link, target: Target) -> str | None:
        """Ask if the sign really runs the dark text, because a sign may skip an empty one."""
        await self._write(link, target, commands.READ_RUN_TIMES)
        reply = await link.read_reply(REPLY_TIMEOUT)
        try:
            running = commands.priority_running(parse_reply(reply)) if reply else None
        except ReplyError:
            running = None
        if running:
            return None
        if running is None:
            return "The sign didn't say if it went dark, so check it by eye."
        return "The sign says that it ignored the dark text, so it may still be lit."

    async def check(self, target: Target) -> dict:
        """Test the connection. This reads from the sign and does not change it."""
        started = time.monotonic()
        info, details = None, None
        try:
            async with self._lines[target.line]:
                link = await self._open(target)
                try:
                    await self._write(link, target, commands.READ_GENERAL_INFO)
                    reply = await link.read_reply(REPLY_TIMEOUT)
                finally:
                    await link.close()
            outcome = Result("confirmed")
            if reply is None:
                outcome = Result(
                    "sent_unconfirmed",
                    "The adapter answered, but the sign did not. Sending may still work.",
                )
            else:
                info = commands.parse_general_info(parse_reply(reply))
        except SignUnreachable as err:
            outcome = Result("failed", str(err))
        except ReplyError as err:
            outcome = Result("sent_unconfirmed", str(err))
        if info:
            details = f"Firmware {info.firmware}, {info.memory_free} bytes free"
        await self.record(target, "connection test", outcome, "web", details, started)
        return {**asdict(outcome), "info": asdict(info) if info else None}

    async def record(
        self,
        target: Target | None,
        action: str,
        outcome: Result,
        source: str = "web",
        content: str | None = None,
        started: float | None = None,
    ) -> None:
        """Add to the update log. If the database is down, the log file still has it."""
        duration = round((time.monotonic() - started) * 1000) if started else None
        name = target.name if target else None
        log.info("%s | %s | %s | %s", name, action, outcome.result, outcome.error or "")
        try:
            async with self._db.session() as session:
                session.add(
                    UpdateLog(
                        sign_id=target.id if target else None,
                        sign_name=name,
                        source=source,
                        action=action,
                        content=content,
                        result=outcome.result,
                        error=outcome.error,
                        duration_ms=duration,
                    )
                )
                if target and outcome.result in ("confirmed", "sent_unconfirmed"):
                    await session.execute(
                        update(Sign).where(Sign.id == target.id).values(last_seen_at=utcnow())
                    )
                await session.commit()
        except (SQLAlchemyError, OSError) as err:
            log.warning("Could not save to the update log: %s", err)
