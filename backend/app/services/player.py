"""Runs modules and schedules on time, and keeps each sign's playlist and alerts up to date."""

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from ..models.tables import (
    AppSetting,
    Image,
    Message,
    Module,
    Playlist,
    PlaylistItem,
    Schedule,
    Sign,
    utcnow,
)
from ..protocol.commands import (
    Item,
    Picture,
    Program,
    Text,
    build_program,
    run_files,
    set_clock,
    write_dark,
)
from ..protocol.styles import SOUNDS
from .alerts import Overlay, mark_ended, quiet_now, wanted_overlay
from .database import Database
from .modules import ModuleService, current_parts, style_of
from .schedule import is_due, is_within
from .signs import RETRY_DELAYS, Result, SignService, Target

log = logging.getLogger("blink.player")
TICK_SECONDS = 5
CLOCK_SECONDS = 6 * 60 * 60
# Room for a module's text at its longest, with every character taking two bytes.
MODULE_ROOM = 1200
# Failed modules are tried again after this long, or sooner if they run more often.
MODULE_RETRY = timedelta(minutes=5)
RESTART_GRACE = timedelta(minutes=2)
# Settings that remember which timed playlists have started.
STARTED = "playlist_started_"


@dataclass
class Playing:
    """What the app last put on a sign. Lost on a restart, which then sends everything again."""

    program: Program | None = None
    clock_set: float = float("-inf")
    utc_offset: timedelta | None = None
    failures: int = 0
    next_try: float = 0
    problem: str | None = None


@dataclass
class Covering:
    """The alert or quiet hours that the app last put on a sign."""

    known: bool = False
    key: str | None = None
    erased: int = 0
    failures: int = 0
    failed_key: str | None = None
    next_try: float = 0


class Player:
    def __init__(self, database: Database, signs: SignService, modules: ModuleService):
        self._db, self._signs, self._modules = database, signs, modules
        self._playing: dict[int, Playing] = {}
        self._covering: dict[int, Covering] = {}
        self._quiet: set[int] = set()
        self._beeped: set[str] = set()
        # Local time without a zone, like the times that people enter. Looking back a little
        # catches what was due during a restart.
        self._checked = datetime.now() - RESTART_GRACE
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
        self._covering.pop(sign_id, None)
        self.wake()

    def problem(self, sign_id: int) -> str | None:
        return self._playing[sign_id].problem if sign_id in self._playing else None

    def is_quiet(self, sign_id: int) -> bool:
        return sign_id in self._quiet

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
            await self._run_schedules(session)
            await self._run_timed_playlists(session)
            for module in await session.scalars(select(Module).where(Module.enabled)):
                if ("module", module.id) not in self._busy and self._is_due(module):
                    self._start("module", module.id, self._run_module(module))
            signs = {sign.id: sign for sign in await session.scalars(select(Sign))}
            active = {
                playlist.sign_id: playlist.id
                for playlist in await session.scalars(select(Playlist).where(Playlist.is_active))
            }
            for sign_id in set(self._playing) - set(active):
                del self._playing[sign_id]
            self._quiet = {s for s in signs if await quiet_now(session, s, datetime.now())}
            for sign in signs.values():
                if not sign.enabled or ("sign", sign.id) in self._busy:
                    continue
                # Alerts go first. The playlist follows at the next tick.
                if not await self._cover(session, sign) and sign.id in active:
                    await self._play(session, sign, active[sign.id])

    async def _run_schedules(self, session) -> None:
        now = datetime.now()
        # When the clocks go back, wait until they pass the last check again.
        if now <= self._checked:
            return
        last, self._checked = self._checked, now
        rows = await session.execute(
            select(Schedule, Sign)
            .join(Sign, Schedule.sign_id == Sign.id)
            .where(
                Schedule.enabled,
                Sign.enabled,
                Schedule.action != "quiet_hours",
                or_(Schedule.action == "clock_sync", Schedule.end_time.is_(None)),
            )
            .order_by(Schedule.start_time)
        )
        for rule, sign in list(rows):
            if not is_due(rule, last, now):
                continue
            target = Target.of(sign)
            if rule.action == "activate_playlist":
                await activate_playlist(session, sign.id, rule.playlist_id)
                self.restart(sign.id)
                await self._signs.record(target, "schedule", Result("info"), rule.name, rule.name)
            else:
                self._start("clock", sign.id, self.set_clock(target, rule.name))

    async def _run_timed_playlists(self, session) -> None:
        """Start and end the playlists that have an end time.

        A saved setting for each one that started holds the playlist that played before. So the
        end also works after a restart, and stopping a playlist by hand does not start it again.
        """
        rows = await session.execute(
            select(Schedule, Sign)
            .join(Sign, Schedule.sign_id == Sign.id)
            .where(Schedule.action == "activate_playlist", Schedule.end_time.is_not(None))
            .order_by(Schedule.start_time, Schedule.id)
        )
        rules = {f"{STARTED}{rule.id}": (rule, sign) for rule, sign in rows}
        started = {
            row.setting_key: row
            for row in await session.scalars(
                select(AppSetting).where(
                    AppSetting.setting_key.startswith(STARTED, autoescape=True)
                )
            )
        }
        playing = {
            playlist.sign_id: playlist.id
            for playlist in await session.scalars(select(Playlist).where(Playlist.is_active))
        }
        now = datetime.now()
        ended = []
        for key, row in list(started.items()):
            rule, sign = rules.get(key, (None, None))
            was = row.setting_value
            same = rule and (was["sign"], was["playlist"]) == (sign.id, rule.playlist_id)
            if same and rule.enabled and is_within(rule, now):
                continue
            del started[key]
            before = was["before"]
            await session.delete(row)
            if not rule or not sign or was["sign"] != sign.id:
                await session.commit()
                continue
            # Another schedule may have started on top of this one. It must not come back here.
            for other in started.values():
                value = other.setting_value
                if (value["sign"], value["before"]) == (sign.id, was["playlist"]):
                    other.setting_value = {**value, "before": before}
            # Someone may have stopped it or started something else.
            if playing.get(sign.id) != was["playlist"]:
                await session.commit()
                continue
            if before is not None and not await session.get(Playlist, before):
                before = None
            await activate_playlist(session, sign.id, before)
            self.restart(sign.id)
            playing.pop(sign.id)
            target = Target.of(sign)
            await self._signs.record(target, "schedule ended", Result("info"), rule.name, rule.name)
            if before is not None:
                playing[sign.id] = before
            elif sign.enabled:
                ended.append((target, rule.name))
        for key, (rule, sign) in rules.items():
            if key in started or not (rule.enabled and sign.enabled and is_within(rule, now)):
                continue
            before = playing.get(sign.id)
            if before == rule.playlist_id:
                before = None
            value = {"sign": sign.id, "playlist": rule.playlist_id, "before": before}
            session.add(AppSetting(setting_key=key, setting_value=value))
            await activate_playlist(session, sign.id, rule.playlist_id)
            playing[sign.id] = rule.playlist_id
            self.restart(sign.id)
            await self._signs.record(
                Target.of(sign), "schedule", Result("info"), rule.name, rule.name
            )

        for target, name in ended:
            if target.id not in playing:
                self._start("dark", target.id, self._go_dark(target, name))

    async def _go_dark(self, target: Target, source: str) -> None:
        await self._signs.send(
            target,
            [write_dark(), run_files()],
            "The playlist ended, so the sign goes dark",
            source,
            action="playlist end",
        )

    async def set_clock(self, target: Target, source: str) -> Result:
        return await self._signs.send(
            target,
            set_clock(datetime.now()),
            "Set the sign's clock",
            source,
            action="clock sync",
            keep_trying=False,
            replace=False,
        )

    async def _cover(self, session, sign: Sign) -> bool:
        """Put an alert or quiet hours on the sign, or take them off. True if it's working on it."""
        overlay = await wanted_overlay(session, sign.id, datetime.now())
        covering = self._covering.setdefault(sign.id, Covering())
        erased = self._signs.erased[sign.id]
        if covering.known:
            lost = overlay.key is not None and covering.erased != erased
            done = overlay.key == covering.key and not lost
        else:
            # After a restart, only alerts that ran out or quiet hours can have been left behind.
            has_quiet = await session.scalar(
                select(Schedule.id)
                .where(Schedule.sign_id == sign.id, Schedule.action == "quiet_hours")
                .limit(1)
            )
            done = overlay.key is None and not overlay.ended and not has_quiet
        if done:
            covering.known, covering.key = True, overlay.key
            if overlay.ended:
                await mark_ended(session, overlay.ended)
            return False
        # Something new doesn't wait for the retry of what failed before.
        if overlay.key == covering.failed_key and time.monotonic() < covering.next_try:
            return False
        self._start("sign", sign.id, self._send_overlay(Target.of(sign), overlay, covering))
        return True

    async def _send_overlay(self, target: Target, overlay: Overlay, covering: Covering) -> None:
        if overlay.key != covering.failed_key:
            covering.failures = 0
        beep = overlay.beep and overlay.key not in self._beeped
        erased = self._signs.erased[target.id]
        outcome = await self._signs.send(
            target,
            [overlay.body],
            overlay.description,
            overlay.source,
            SOUNDS["short"] if beep else None,
            action=overlay.action,
            keep_trying=False,
            log_failure=covering.failures == 0,
            replace=False,
        )
        if outcome.result in ("confirmed", "sent_unconfirmed"):
            covering.known, covering.key, covering.erased = True, overlay.key, erased
            covering.failures = 0
            if beep and overlay.key:
                self._beeped.add(overlay.key)
            if overlay.ended:
                async with self._db.session() as session:
                    await mark_ended(session, overlay.ended)
        elif outcome.result == "failed":
            wait = RETRY_DELAYS[min(covering.failures, len(RETRY_DELAYS) - 1)]
            covering.failures += 1
            covering.failed_key = overlay.key
            covering.next_try = time.monotonic() + wait
        self.wake()

    async def _play(self, session, sign: Sign, playlist_id: int) -> None:
        playing = self._playing.setdefault(sign.id, Playing())
        if time.monotonic() < playing.next_try:
            return
        if not sign.memory_managed:
            playing.problem = "Choose Set up memory for this sign on the Signs page first."
            return
        items = await self._items(session, playlist_id)
        self._start("sign", sign.id, self._show(Target.of(sign), items, playing))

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


async def activate_playlist(session, sign_id: int, playlist_id: int | None) -> None:
    """Make this the sign's only running playlist. None stops them all."""
    await session.execute(
        update(Playlist)
        .where(Playlist.sign_id == sign_id)
        .values(is_active=Playlist.id == playlist_id if playlist_id else False)
    )
    await session.commit()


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
