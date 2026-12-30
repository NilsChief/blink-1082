from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.tables import Message, Module, Playlist, PlaylistItem, Sign
from ..services.signs import Result, Target
from .deps import Play, Session, Signs, find

router = APIRouter(prefix="/signs/{sign_id}/playlist", tags=["playlists"])
MAX_ITEMS = 20


class Entry(BaseModel):
    kind: Literal["message", "module"]
    id: int


class PlaylistIn(BaseModel):
    items: list[Entry] = Field(max_length=MAX_ITEMS)
    active: bool


class PlaylistOut(PlaylistIn):
    loaded: bool
    problem: str | None


async def _get(session: AsyncSession, sign_id: int) -> Playlist | None:
    """Each sign has one playlist for now. The database already allows more."""
    return await session.scalar(
        select(Playlist).where(Playlist.sign_id == sign_id).order_by(Playlist.id).limit(1)
    )


@router.get("")
async def read_playlist(sign_id: int, session: Session, player: Play) -> PlaylistOut:
    await find(session, Sign, sign_id, "sign")
    playlist = await _get(session, sign_id)
    items = []
    if playlist:
        rows = await session.scalars(
            select(PlaylistItem)
            .where(PlaylistItem.playlist_id == playlist.id)
            .order_by(PlaylistItem.position)
        )
        items = [
            Entry(kind="message", id=row.message_id)
            if row.message_id
            else Entry(kind="module", id=row.module_id)
            for row in rows
        ]
    return PlaylistOut(
        items=items,
        active=bool(playlist and playlist.is_active),
        loaded=player.is_loaded(sign_id),
        problem=player.problem(sign_id),
    )


@router.put("")
async def change_playlist(
    sign_id: int, data: PlaylistIn, session: Session, player: Play, service: Signs
) -> PlaylistOut:
    sign = await find(session, Sign, sign_id, "sign")
    if data.active and not data.items:
        raise HTTPException(422, "Add a message or module to the playlist first.")
    if data.active and not sign.enabled:
        raise HTTPException(409, "This sign is turned off in the app.")
    if data.active and not sign.memory_managed:
        raise HTTPException(
            409,
            "A playlist needs the sign's memory. Choose Set up memory on the Signs page first. "
            "It erases everything stored on the sign.",
        )
    for table, kind in ((Message, "message"), (Module, "module")):
        for item in data.items:
            if item.kind == kind:
                await find(session, table, item.id, kind)
    playlist = await _get(session, sign_id)
    if playlist is None:
        playlist = Playlist(sign_id=sign_id)
        session.add(playlist)
        await session.flush()
    was_active = playlist.is_active
    playlist.is_active = data.active
    await session.execute(delete(PlaylistItem).where(PlaylistItem.playlist_id == playlist.id))
    for position, item in enumerate(data.items, 1):
        session.add(
            PlaylistItem(
                playlist_id=playlist.id,
                position=position,
                message_id=item.id if item.kind == "message" else None,
                module_id=item.id if item.kind == "module" else None,
            )
        )
    await session.commit()
    if was_active and not data.active:
        await service.record(Target.of(sign), "playlist stopped", Result("info"))
    # Starting it again always sends everything, which also repairs a sign that lost its memory.
    player.restart(sign_id)
    return await read_playlist(sign_id, session, player)


async def stop_playlist(session: AsyncSession, sign_id: int) -> None:
    """Someone sent a single message, so the playlist must not overwrite it."""
    await session.execute(
        update(Playlist).where(Playlist.sign_id == sign_id).values(is_active=False)
    )
    await session.commit()
