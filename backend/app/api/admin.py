import os
import sys
import time

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from .. import VERSION
from ..core.config import DatabaseConfig
from ..models.tables import AppSetting, UpdateLog
from ..services.database import DatabaseProblem
from ..services.signs import Result
from .deps import Config, Db, Session, Signs
from .schemas import AppearanceIn, DatabaseIn, LogOut

router = APIRouter(tags=["admin"])


@router.get("/health")
async def health(database: Db) -> dict:
    problem = await database.problem()
    return {
        "status": "ok",
        "database": problem is None,
        "database_problem": problem,
        "time": time.strftime("%H:%M"),
    }


@router.get("/settings")
async def read_settings(session: Session) -> AppearanceIn:
    rows = {r.setting_key: r.setting_value for r in await session.scalars(select(AppSetting))}
    return AppearanceIn(**{k: v for k, v in rows.items() if k in AppearanceIn.model_fields})


@router.put("/settings")
async def change_settings(data: AppearanceIn, session: Session, service: Signs) -> AppearanceIn:
    for key, value in data.model_dump().items():
        await session.merge(AppSetting(setting_key=key, setting_value=value))
    await session.commit()
    await service.record(None, "app settings changed", Result("info"))
    return data


@router.get("/log")
async def read_log(
    session: Session,
    before: int | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[LogOut]:
    query = select(UpdateLog).order_by(UpdateLog.id.desc()).limit(limit)
    if before:
        query = query.where(UpdateLog.id < before)
    return [LogOut.model_validate(row) for row in await session.scalars(query)]


def _merged(data: DatabaseIn, current: DatabaseConfig) -> DatabaseConfig:
    """Fill in the saved password, but only for the same server and user."""
    password = data.password
    if not password:
        if (data.host, data.port, data.user) != (current.host, current.port, current.user):
            raise HTTPException(422, "Enter the password when you change the server or user.")
        password = current.password
    return DatabaseConfig(**data.model_dump(exclude={"password"}), password=password)


@router.get("/admin/database")
async def read_database(database: Db) -> dict:
    assert database.config
    return {
        **database.config.model_dump(exclude={"password"}),
        "has_password": bool(database.config.password),
        "problem": await database.problem(),
    }


@router.post("/admin/database/test")
async def test_database(data: DatabaseIn, database: Db) -> dict:
    assert database.config
    try:
        return {"ok": True, "version": await database.test(_merged(data, database.config))}
    except DatabaseProblem as err:
        return {"ok": False, "problem": str(err)}


@router.put("/admin/database")
async def change_database(data: DatabaseIn, database: Db, settings: Config, service: Signs) -> dict:
    """Switch to another database, but only if it passes the test first."""
    assert database.config
    config = _merged(data, database.config)
    try:
        version = await database.test(config)
    except DatabaseProblem as err:
        raise HTTPException(422, f"Not changed. {err}") from err
    try:
        settings.save_database(config)
    except OSError as err:
        raise HTTPException(500, f"Not changed. The settings file can't be saved: {err}") from err
    await database.use(config)
    await service.record(None, "database changed", Result("info"), content=config.host)
    return {"ok": True, "version": version}


@router.get("/admin/system")
async def system() -> dict:
    return {
        "version": VERSION,
        "python": sys.version.split()[0],
        "time_zone": os.environ.get("TZ") or time.tzname[0],
        "server_time": time.strftime("%Y-%m-%d %H:%M"),
    }
