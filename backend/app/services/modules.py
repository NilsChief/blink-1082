"""Finds modules, checks their settings and runs them."""

import asyncio
import importlib.util
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, ValidationError
from sqlalchemy import update

from ..models.tables import Module, utcnow
from ..protocol.styles import Color, Font, Mode
from ..protocol.text import MAX_TEXT
from ..sdk import ModuleError, Time, Web
from .database import Database

log = logging.getLogger("blink.modules")
RUN_TIMEOUT = 30
# The last good value stays up while a source is down, but not longer than this.
KEEP_FOR = timedelta(hours=6)


class SettingsProblem(ValueError):
    """The settings a person entered can't be used."""


class Setting(BaseModel):
    key: str
    label: str
    type: Literal["text", "url", "number", "choice", "yes_no", "secret"]
    hint: str | None = None
    required: bool = False
    default: str | float | int | bool | None = None
    options: dict[str, str] = {}
    min: float | None = None
    max: float | None = None

    def clean(self, value: Any) -> Any:
        """Return a value the module can rely on, or explain what is wrong."""
        if self.type == "yes_no":
            return bool(value)
        if value in (None, ""):
            if self.required:
                raise SettingsProblem(f"{self.label}: enter a value.")
            return None if self.type == "number" else ""
        if self.type == "number":
            try:
                number = float(value)
            except (TypeError, ValueError) as err:
                raise SettingsProblem(f"{self.label}: enter a number.") from err
            low = self.min if self.min is not None else float("-inf")
            high = self.max if self.max is not None else float("inf")
            if not low <= number <= high:
                raise SettingsProblem(f"{self.label}: enter a number from {low:g} to {high:g}.")
            return int(number) if number.is_integer() else number
        value = str(value)[:2000]
        if self.type == "choice" and value not in self.options:
            raise SettingsProblem(f"{self.label}: choose one of the options.")
        if self.type == "url" and not value.startswith(("http://", "https://")):
            raise SettingsProblem(f"{self.label}: start the address with http:// or https://.")
        return value


class Style(BaseModel):
    color: Color = "green"
    font: Font = "seven"
    effect: Mode = "rotate"
    speed: int = Field(default=4, ge=1, le=5)


class ModuleType(BaseModel):
    """The contents of a module.json file."""

    key: Annotated[str, StringConstraints(max_length=64)] = ""
    name: str
    description: str = ""
    version: str = ""
    push: bool = False
    default_interval_seconds: int = Field(default=900, ge=10)
    min_interval_seconds: int = Field(default=10, ge=10)
    settings: list[Setting] = []
    style: Style = Style()


Update = Callable[[dict, Web], Awaitable[list]]


class ModuleService:
    def __init__(self, database: Database, folder: Path, web: Web | None = None):
        self._db = database
        self._folder = folder
        self._web = web or Web()
        self._code: dict[str, Update] = {}

    async def close(self) -> None:
        await self._web.close()

    def types(self) -> tuple[dict[str, ModuleType], list[str]]:
        """Every module in the folder, plus a line for each one that can't be used."""
        found, problems = {}, []
        for file in sorted(self._folder.glob("*/module.json")):
            key = file.parent.name
            try:
                found[key] = ModuleType.model_validate(
                    {**json.loads(file.read_text("utf-8")), "key": key}
                )
            except (OSError, ValueError, TypeError) as err:
                problems.append(f"{key}: module.json has a mistake. {err}")
        return found, problems

    def type_of(self, module: Module) -> ModuleType | None:
        return self.types()[0].get(module.module_key)

    def _load(self, key: str) -> Update:
        if key not in self._code:
            spec = importlib.util.spec_from_file_location(
                f"blink_module_{key}", self._folder / key / "module.py"
            )
            assert spec and spec.loader
            code = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(code)
            self._code[key] = code.update
        return self._code[key]

    @staticmethod
    def clean(kind: ModuleType, values: dict, saved: dict | None = None) -> dict:
        """Check settings from the web page. An empty secret keeps the saved one."""
        result = {}
        for setting in kind.settings:
            value = values.get(setting.key)
            if setting.type == "secret" and not value and saved and saved.get(setting.key):
                # Otherwise a changed address could be used to read the secret.
                urls = [s.key for s in kind.settings if s.type == "url"]
                if any(values.get(key) != saved.get(key) for key in urls):
                    raise SettingsProblem(f"{setting.label}: enter it again for the new address.")
                value = saved[setting.key]
            result[setting.key] = setting.clean(value)
        return result

    async def run(self, module: Module) -> str | None:
        """Get a new value and save it. Returns a problem, or None if all went well."""
        problem, parts = None, []
        kind = self.type_of(module)
        try:
            if kind is None:
                raise ModuleError("This module's folder is missing.")
            # Settings may be older than the module's code, so fill in what is new.
            values = {s.key: s.default for s in kind.settings} | module.settings.get("values", {})
            async with asyncio.timeout(RUN_TIMEOUT):
                parts = to_parts(await self._load(module.module_key)(values, self._web))
        except ModuleError as err:
            problem = str(err)
        except TimeoutError:
            problem = "The module took too long."
        except Exception as err:
            # Module code can fail in any way, and must not stop the app.
            log.exception("Module %s failed", module.name)
            problem = f"The module has a fault: {type(err).__name__}: {err}"
        await self.save(module.id, parts, problem)
        return problem

    async def save(self, module_id: int, parts: list[dict], problem: str | None = None) -> None:
        now = utcnow()
        changes: dict[str, Any] = {"last_run_at": now, "last_error": problem}
        changes["last_status"] = "error" if problem else "ok"
        if not problem:
            changes["last_value"] = {"at": now.isoformat(), "parts": parts}
        async with self._db.session() as session:
            await session.execute(update(Module).where(Module.id == module_id).values(changes))
            await session.commit()


def to_parts(result: list) -> list[dict]:
    """Make a module's answer storable: text no longer than a message may be, or the time."""
    parts, room = [], MAX_TEXT
    for item in result:
        if isinstance(item, Time):
            parts.append({"type": "time"})
            continue
        text = str(item)
        if len(text) > room:
            text = text[: max(0, room - 3)].rsplit(" ", 1)[0] + "..."
        room -= min(room, len(text))
        if text:
            parts.append({"type": "text", "text": text})
    return parts


def current_parts(module: Module, kind: ModuleType | None) -> list[dict]:
    """What the module has to show now. Empty if it is off, has nothing, or is out of date."""
    if not module.enabled or not module.last_value or kind is None:
        return []
    age = utcnow() - type(utcnow()).fromisoformat(module.last_value["at"])
    if kind.push:
        minutes = module.last_value.get("minutes")
        if minutes is None:
            minutes = module.settings.get("values", {}).get("minutes")
        limit = timedelta(minutes=minutes) if minutes else None
    else:
        limit = max(KEEP_FOR, 3 * timedelta(seconds=module.interval_seconds))
    return [] if limit and age > limit else module.last_value["parts"]


def style_of(module: Module, kind: ModuleType | None) -> Style:
    try:
        return Style.model_validate(module.settings["style"])
    except KeyError, ValidationError:
        return kind.style if kind else Style()
