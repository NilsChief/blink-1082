"""Things the routes share."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import Settings
from ..services.database import Database
from ..services.signs import SignService


def get_database(request: Request) -> Database:
    return request.app.state.database


def get_signs(request: Request) -> SignService:
    return request.app.state.signs


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


async def get_session(
    database: Annotated[Database, Depends(get_database)],
) -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


Db = Annotated[Database, Depends(get_database)]
Signs = Annotated[SignService, Depends(get_signs)]
Config = Annotated[Settings, Depends(get_settings)]
Session = Annotated[AsyncSession, Depends(get_session)]


async def find[T](session: AsyncSession, table: type[T], item_id: int, label: str) -> T:
    item = await session.get(table, item_id)
    if item is None:
        raise HTTPException(404, f"That {label} no longer exists.")
    return item
