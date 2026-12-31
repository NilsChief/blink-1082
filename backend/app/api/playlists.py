from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.tables import Message, Module, Playlist, PlaylistItem, Sign
from ..services.player import Player, activate_playlist
from ..services.signs import Result, Target
from .deps import Play, Session, Signs, find
from .schemas import Name

router = APIRouter(tags=["playlists"])
MAX_ITEMS = 20


class Entry(BaseModel):
    kind: Literal["message", "module"]
    id: int


class PlaylistIn(BaseModel):
    name: Name = "Main"
    items: list[Entry] = Field(default=[], max_length=MAX_ITEMS)


class PlaylistOut(PlaylistIn):
    id: int
    active: bool
    loaded: bool
    problem: str | None


async def _out(session: AsyncSession, playlist: Playlist, player: Player) -> PlaylistOut:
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
    active = playlist.is_active
    return PlaylistOut(
        id=playlist.id,
        name=playlist.name,
        items=items,
        active=active,
        loaded=active and player.is_loaded(playlist.sign_id),
        problem=player.problem(playlist.sign_id) if active else None,
    )


async def _save_items(session: AsyncSession, playlist: Playlist, items: list[Entry]) -> None:
    for item in items:
        await find(session, Message if item.kind == "message" else Module, item.id, item.kind)
    await session.execute(delete(PlaylistItem).where(PlaylistItem.playlist_id == playlist.id))
    for position, item in enumerate(items, 1):
        session.add(
            PlaylistItem(
                playlist_id=playlist.id,
                position=position,
                message_id=item.id if item.kind == "message" else None,
                module_id=item.id if item.kind == "module" else None,
            )
        )


@router.get("/signs/{sign_id}/playlists")
async def list_playlists(sign_id: int, session: Session, player: Play) -> list[PlaylistOut]:
    await find(session, Sign, sign_id, "sign")
    playlists = await session.scalars(
        select(Playlist).where(Playlist.sign_id == sign_id).order_by(Playlist.name)
    )
    return [await _out(session, playlist, player) for playlist in list(playlists)]


@router.post("/signs/{sign_id}/playlists", status_code=201)
async def add_playlist(
    sign_id: int, data: PlaylistIn, session: Session, player: Play
) -> PlaylistOut:
    await find(session, Sign, sign_id, "sign")
    playlist = Playlist(sign_id=sign_id, name=data.name, is_active=False)
    session.add(playlist)
    await session.flush()
    await _save_items(session, playlist, data.items)
    await session.commit()
    return await _out(session, playlist, player)


@router.put("/playlists/{playlist_id}")
async def change_playlist(
    playlist_id: int, data: PlaylistIn, session: Session, player: Play
) -> PlaylistOut:
    playlist = await find(session, Playlist, playlist_id, "playlist")
    if playlist.is_active and not data.items:
        raise HTTPException(422, "Stop the playlist before you empty it.")
    playlist.name = data.name
    await _save_items(session, playlist, data.items)
    await session.commit()
    player.wake()
    return await _out(session, playlist, player)


@router.delete("/playlists/{playlist_id}", status_code=204)
async def delete_playlist(playlist_id: int, session: Session, player: Play) -> None:
    playlist = await find(session, Playlist, playlist_id, "playlist")
    await session.delete(playlist)
    await session.commit()
    player.wake()


@router.post("/playlists/{playlist_id}/start")
async def start_playlist(playlist_id: int, session: Session, player: Play) -> PlaylistOut:
    playlist = await find(session, Playlist, playlist_id, "playlist")
    sign = await find(session, Sign, playlist.sign_id, "sign")
    if not (await _out(session, playlist, player)).items:
        raise HTTPException(422, "Add a message or module to the playlist first.")
    if not sign.enabled:
        raise HTTPException(409, "This sign is turned off in the app.")
    if not sign.memory_managed:
        raise HTTPException(
            409,
            "A playlist needs the sign's memory. Choose Set up memory on the Signs page first. "
            "It erases everything stored on the sign.",
        )
    await activate_playlist(session, sign.id, playlist.id)
    # Starting it again always sends everything, which also repairs a sign that lost its memory.
    player.restart(sign.id)
    return await _out(session, playlist, player)


@router.post("/playlists/{playlist_id}/stop")
async def stop_playlist(
    playlist_id: int, session: Session, player: Play, service: Signs
) -> PlaylistOut:
    playlist = await find(session, Playlist, playlist_id, "playlist")
    sign = await find(session, Sign, playlist.sign_id, "sign")
    await activate_playlist(session, sign.id, None)
    await service.record(Target.of(sign), "playlist stopped", Result("info"), content=playlist.name)
    player.wake()
    return await _out(session, playlist, player)
