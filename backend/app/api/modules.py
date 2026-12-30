import json
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..models.tables import Module, utcnow
from ..protocol.text import MAX_TEXT
from ..services.modules import ModuleType, SettingsProblem, Style, current_parts, style_of, to_parts
from ..services.signs import Result
from .deps import Modules, Play, Session, Signs, find
from .schemas import Name, UtcTime

router = APIRouter(tags=["modules"])


class ModuleIn(BaseModel):
    module_key: str
    name: Name
    enabled: bool = False
    interval_seconds: Annotated[int, Field(ge=10, le=86400)] = 900
    values: dict = {}
    style: Style = Style()


class ModuleOut(ModuleIn):
    id: int
    last_run_at: UtcTime | None
    last_status: str
    last_error: str | None
    # What the sign shows now, with the time filled in for the preview.
    text: str
    saved_secrets: list[str]


def _out(module: Module, kind: ModuleType | None) -> ModuleOut:
    values = dict(module.settings.get("values", {}))
    secrets = [s.key for s in kind.settings if s.type == "secret"] if kind else list(values)
    saved = [key for key in secrets if values.get(key)]
    for key in secrets:
        values[key] = ""
    clock = datetime.now().strftime("%I:%M").lstrip("0")
    parts = current_parts(module, kind)
    return ModuleOut(
        id=module.id,
        module_key=module.module_key,
        name=module.name,
        enabled=module.enabled,
        interval_seconds=module.interval_seconds,
        values=values,
        style=style_of(module, kind),
        last_run_at=module.last_run_at,
        last_status=module.last_status,
        last_error=module.last_error if kind else "This module's folder is missing.",
        text="".join(clock if part["type"] == "time" else part["text"] for part in parts),
        saved_secrets=saved,
    )


def _apply(module: Module, data: ModuleIn, kind: ModuleType, service: Modules) -> None:
    if not kind.push and data.interval_seconds < kind.min_interval_seconds:
        raise HTTPException(
            422, f"Update at most every {kind.min_interval_seconds} seconds for this module."
        )
    saved = (module.settings or {}).get("values")
    try:
        values = service.clean(kind, data.values, saved)
    except SettingsProblem as err:
        raise HTTPException(422, str(err)) from err
    module.name = data.name
    module.enabled = data.enabled
    module.interval_seconds = data.interval_seconds
    if values != saved and not kind.push:
        # The old value belongs to the old settings, so get a new one right away.
        module.last_value, module.last_run_at, module.last_status = None, None, "never"
        module.last_error = None
    module.settings = {"values": values, "style": data.style.model_dump()}


def _kind(service: Modules, key: str) -> ModuleType:
    if kind := service.types()[0].get(key):
        return kind
    raise HTTPException(404, "This module's folder is missing.")


@router.get("/module-types")
async def list_types(service: Modules) -> dict:
    """Reads the folder each time, so a new module shows up without a restart."""
    found, problems = service.types()
    return {"types": list(found.values()), "problems": problems}


@router.get("/modules")
async def list_modules(session: Session, service: Modules) -> list[ModuleOut]:
    types, _ = service.types()
    modules = await session.scalars(select(Module).order_by(Module.name))
    return [_out(module, types.get(module.module_key)) for module in modules]


@router.post("/modules", status_code=201)
async def add_module(
    data: ModuleIn, session: Session, service: Modules, signs: Signs, player: Play
) -> ModuleOut:
    kind = _kind(service, data.module_key)
    module = Module(module_key=data.module_key, last_status="never")
    _apply(module, data, kind, service)
    session.add(module)
    await session.commit()
    await signs.record(None, "module added", Result("info"), content=module.name)
    player.wake()
    return _out(module, kind)


@router.put("/modules/{module_id}")
async def change_module(
    module_id: int, data: ModuleIn, session: Session, service: Modules, signs: Signs, player: Play
) -> ModuleOut:
    module = await find(session, Module, module_id, "module")
    kind = _kind(service, module.module_key)
    _apply(module, data, kind, service)
    await session.commit()
    await signs.record(None, "module changed", Result("info"), content=module.name)
    player.wake()
    return _out(module, kind)


@router.delete("/modules/{module_id}", status_code=204)
async def delete_module(module_id: int, session: Session, signs: Signs, player: Play) -> None:
    module = await find(session, Module, module_id, "module")
    name = module.name
    await session.delete(module)
    await session.commit()
    await signs.record(None, "module deleted", Result("info"), content=name)
    player.wake()


@router.post("/modules/{module_id}/run")
async def run_module(module_id: int, session: Session, service: Modules, player: Play) -> dict:
    """Get a new value now, as a test."""
    module = await find(session, Module, module_id, "module")
    if _kind(service, module.module_key).push:
        raise HTTPException(409, "This module waits for text from another program.")
    problem = await service.run(module)
    player.wake()
    return {"problem": problem}


@router.post("/webhook/{module_id}")
async def incoming_text(
    module_id: int, request: Request, session: Session, service: Modules, player: Play
) -> dict:
    """Accepts {"text": "...", "minutes": 10} or plain text. Empty text hides the module."""
    module = await find(session, Module, module_id, "module")
    if not _kind(service, module.module_key).push:
        raise HTTPException(409, "This module gets its own values and doesn't accept text.")
    raw = await request.body()
    if len(raw) > 20_000:
        raise HTTPException(413, "The text is too long.")
    text, minutes = raw.decode("utf-8", "replace"), None
    if text.lstrip().startswith("{"):
        try:
            data = json.loads(text)
        except ValueError as err:
            raise HTTPException(422, "That is not valid JSON.") from err
        text, minutes = data.get("text"), data.get("minutes")
        if not isinstance(text, str):
            raise HTTPException(422, 'Send the text as {"text": "..."}.')
        if minutes is not None and (
            isinstance(minutes, bool)
            or not isinstance(minutes, int | float)
            or not 0 <= minutes <= 10080
        ):
            raise HTTPException(422, "Minutes must be a number from 0 to 10080.")
    text = text.strip()
    now = utcnow()
    module.last_value = {
        "at": now.isoformat(),
        "parts": to_parts([text]) if text else [],
        "minutes": minutes,
    }
    module.last_run_at, module.last_status, module.last_error = now, "ok", None
    await session.commit()
    player.wake()
    return {"ok": True, "enabled": module.enabled, "cut": len(text) > MAX_TEXT}
