"""Starts the app: web API, web pages and the sign service."""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError

from . import VERSION
from .api import admin, alerts, images, messages, modules, playlists, schedules, signs
from .core.config import Settings
from .core.logs import set_up_logging
from .models.tables import AppSetting, UpdateLog, utcnow
from .services.database import HINTS, Database, explain
from .services.modules import ModuleService
from .services.player import Player
from .services.signs import SignService

log = logging.getLogger("blink")


async def _trim_log_daily(database: Database) -> None:
    while True:
        try:
            async with database.session() as session:
                days = await session.scalar(
                    select(AppSetting.setting_value).where(
                        AppSetting.setting_key == "log_retention_days"
                    )
                )
                cutoff = utcnow() - timedelta(days=int(days or 90))
                await session.execute(delete(UpdateLog).where(UpdateLog.created_at < cutoff))
                await session.commit()
        except (SQLAlchemyError, OSError, ValueError) as err:
            log.warning("Could not trim the update log: %s", err)
        await asyncio.sleep(24 * 60 * 60)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        set_up_logging(settings.log_level, settings.data_dir)
        database = Database()
        await database.use(settings.load_database())
        app.state.settings = settings
        app.state.database = database
        app.state.signs = SignService(database)
        if problem := await database.problem():
            log.warning("Starting without a database. %s", problem)
        app.state.modules = ModuleService(database, settings.modules_dir)
        app.state.player = Player(database, app.state.signs, app.state.modules)
        app.state.player.start()
        trim = asyncio.create_task(_trim_log_daily(database))
        yield
        trim.cancel()
        await app.state.player.close()
        await app.state.signs.close()
        await app.state.modules.close()
        await database.close()

    app = FastAPI(title="Blink-1082", version=VERSION, lifespan=lifespan)

    @app.exception_handler(IntegrityError)
    async def name_taken(_: Request, err: IntegrityError) -> JSONResponse:
        if err.orig and err.orig.args and err.orig.args[0] == 1062:
            return JSONResponse({"detail": "That name is already in use."}, 409)
        log.error("Database refused a change: %s", err)
        return JSONResponse({"detail": "The database refused that change."}, 409)

    @app.exception_handler(DBAPIError)
    async def database_down(_: Request, err: DBAPIError) -> JSONResponse:
        log.warning("Database problem: %s", err)
        if err.orig and err.orig.args and err.orig.args[0] in (*HINTS, 2006, 2013):
            detail = f"The database isn't available. {explain(err)} See Admin, Database."
            return JSONResponse({"detail": detail}, 503)
        return JSONResponse({"detail": f"That could not be saved or read. {explain(err)}"}, 500)

    api = APIRouter(prefix="/api")
    for routes in (signs, messages, images, modules, playlists, alerts, schedules, admin):
        api.include_router(routes.router)
    app.include_router(api)

    static = settings.static_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    async def web_page(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        file = (static / path).resolve()
        if path and file.is_relative_to(static) and file.is_file():
            return FileResponse(file)
        if (static / "index.html").is_file():
            # Page addresses such as /signs are handled in the browser.
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})
        raise HTTPException(404, "The web pages have not been built.")

    return app


app = create_app()
