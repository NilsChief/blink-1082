"""Runs modules on time and keeps each sign's playlist up to date."""

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ..models.tables import Image, Message, Module, Playlist, PlaylistItem, Sign, utcnow
from ..protocol.commands import Item, Picture, Program, Text, build_program, set_clock
from .database import Database
from .modules import ModuleService, current_parts, style_of
from .signs import RETRY_DELAYS, Result, SignService, Target

log = logging.getLogger("blink.player")
TICK_SECONDS = 5
CLOCK_SECONDS = 6 * 60 * 60
# Room for a module's text at its longest, with every character taking two bytes.
MODULE_ROOM = 1200
# Failed modules are tried again after this long, or sooner if they run more often.
MODULE_RETRY = timedelta(minutes=5)


@dataclass
class Playing:
    """What the app last put on a sign. Lost on a restart, which then sends everything again."""

    program: Program | None = None
    clock_set: float = float("-inf")
    utc_offset: timedelta | None = None
    failures: int = 0
    next_try: float = 0
    problem: str | None = None


class Player:
    def __init__(self, database: Database, signs: SignService, modules: ModuleService):
        self._db, self._signs, self._modules = database, signs, modules
        self._playing: dict[int, Playing] = {}
        self._busy: dict[tuple[str, int], asyncio.Task] = {}
        self._wake = asyncio.Event()
        self._loop: asyncio.Task | None = None

    def start(self) -> None:
        self._loop = asyncio.create_task(self._run())

    async def close(self) -> None:
        tasks = [task for task in (self._loop, *self._busy.values()) if task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def wake(self) -> None:
        """Look for changes now instead of at the next tick."""
        self._wake.set()

    def restart(self, sign_id: int) -> None:
        """Forget what is on the sign, so that everything is sent again."""
        self._playing.pop(sign_id, None)
        self.wake()

    def problem(self, sign_id: int) -> str | None:
        return self._playing[sign_id].problem if sign_id in self._playing else None

    def is_loaded(self, sign_id: int) -> bool:
        playing = self._playing.get(sign_id)
        return bool(playing and playing.program)

    async def _run(self) -> None:
        database_down = False
        while True:
            try:
                await self._tick()
                database_down = False
            except (SQLAlchemyError, OSError) as err:
                if not database_down:
                    log.warning("Modules and playlists wait for the database: %s", err)
                database_down = True
            except Exception:
                log.exception("Unexpected problem while updating")
            try:
                async with asyncio.timeout(TICK_SECONDS):
                    await self._wake.wait()
            except TimeoutError:
                pass
            self._wake.clear()

    def _start(self, kind: str, item_id: int, work) -> None:
        """Run work in the background, but never twice at once for the same thing."""
        key = (kind, item_id)

        async def guarded() -> None:
            try:
                await work
            except (SQLAlchemyError, OSError) as err:
                log.warning("Could not update %s %d: %s", kind, item_id, err)
            except Exception:
                log.exception("Could not update %s %d", kind, item_id)
            finally:
                self._busy.pop(key, None)

        self._busy[key] = asyncio.create_task(guarded())

    async def _tick(self) -> None:
        async with self._db.session() as session:
            modules = list(await session.scalars(select(Module).where(Module.enabled)))
            active = list(
                await session.execute(
                    select(Sign, Playlist.id)
                    .join(Playlist, Playlist.sign_id == Sign.id)
                    .where(Playlist.is_active, Sign.enabled)
                )
            )
            for module in modules:
                if ("module", module.id) not in self._busy and self._is_due(module):
                    self._start("module", module.id, self._run_module(module))
            for sign, playlist_id in active:
                playing = self._playing.setdefault(sign.id, Playing())
                if ("sign", sign.id) in self._busy or time.monotonic() < playing.next_try:
                    continue
                if not sign.memory_managed:
                    playing.problem = "Choose Set up memory for this sign on the Signs page first."
                    continue
                items = await self._items(session, playlist_id)
                self._start("sign", sign.id, self._show(Target.of(sign), items, playing))
        for sign_id in set(self._playing) - {sign.id for sign, _ in active}:
            del self._playing[sign_id]

    def _is_due(self, module: Module) -> bool:
        kind = self._modules.type_of(module)
        if kind and kind.push:
            return False
        if module.last_run_at is None:
            return True
        wait = timedelta(seconds=module.interval_seconds)
        if module.last_status == "error":
            wait = min(wait, MODULE_RETRY)
        return utcnow() - module.last_run_at >= wait

    async def _run_module(self, module: Module) -> None:
        was_failing = module.last_status == "error"
        problem = await self._modules.run(module)
        # Log only the change, so that a long outage doesn't fill the log.
        if problem and not was_failing:
            await self._signs.record(
                None, "module", Result("failed", problem), module.name, module.name
            )
        self.wake()

    async def _items(self, session, playlist_id: int) -> list[Item]:
        rows = await session.execute(
            select(Message, Module)
            .select_from(PlaylistItem)
            .outerjoin(Message, PlaylistItem.message_id == Message.id)
            .outerjoin(Module, PlaylistItem.module_id == Module.id)
            .where(PlaylistItem.playlist_id == playlist_id)
            .order_by(PlaylistItem.position)
        )
        items = []
        for message, module in rows:
            if message:
                parts = await message_parts(session, message.content)
                items.append(Item(parts, message.display_mode, message.speed))
            else:
                items.append(self.module_item(module))
        return items

    def module_item(self, module: Module) -> Item:
        kind = self._modules.type_of(module)
        style = style_of(module, kind)
        parts = [
            Text(part.get("text", ""), style.color, style.font, time=part["type"] == "time")
            for part in current_parts(module, kind)
        ]
        return Item(parts, style.effect, style.speed, MODULE_ROOM)

    async def _show(self, target: Target, items: list[Item], playing: Playing) -> None:
        try:
            program = build_program(items)
        except ValueError as err:
            playing.problem = str(err)
            return
        now = datetime.now().astimezone()
        bodies = program.changes(playing.program)
        uses_clock = any(isinstance(p, Text) and p.time for item in items for p in item.parts)
        clock_old = time.monotonic() - playing.clock_set > CLOCK_SECONDS
        set_time = uses_clock and (
            playing.program is None or clock_old or playing.utc_offset != now.utcoffset()
        )
        if not bodies and not set_time:
            return
        outcome = await self._signs.send(
            target,
            [*bodies, *(set_clock(now) if set_time else [])],
            _summary(items) if bodies else "Set the sign's clock",
            "playlist",
            action="playlist update" if playing.program else "playlist start",
            keep_trying=False,
            log_failure=playing.failures == 0,
        )
        if outcome.result in ("confirmed", "sent_unconfirmed"):
            playing.program, playing.problem = program, None
            playing.failures = 0
            if set_time:
                playing.clock_set, playing.utc_offset = time.monotonic(), now.utcoffset()
        elif outcome.result == "failed":
            # The sign may have lost power or its memory, so start from nothing.
            playing.program, playing.problem = None, outcome.error
            wait = RETRY_DELAYS[min(playing.failures, len(RETRY_DELAYS) - 1)]
            playing.failures += 1
            playing.next_try = time.monotonic() + wait


async def message_parts(session, content: list[dict]) -> list[Text | Picture]:
    """A saved message's parts, ready to send."""
    parts: list[Text | Picture] = []
    for part in content:
        if part["type"] == "text":
            style = {k: part[k] for k in ("color", "font", "width", "flash") if k in part}
            parts.append(Text(part["text"], **style))
        elif part["type"] == "picture" and (image := await session.get(Image, part["image_id"])):
            parts.append(Picture(image.width, image.height, image.pixels))
    return parts


def _summary(items: list[Item]) -> str:
    shown = []
    for item in items:
        words = (
            "[picture]" if isinstance(p, Picture) else p.text + ("[time]" if p.time else "")
            for p in item.parts
        )
        if text := "".join(words).strip():
            shown.append(text)
    return " | ".join(shown) or "Nothing to show"
