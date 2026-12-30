from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.tables import Image, Message, Sign
from ..protocol.commands import Picture, Text, message_commands, run_files
from ..protocol.styles import SOUNDS
from ..protocol.text import to_sign_codes
from ..services.player import message_parts
from ..services.signs import Target
from .deps import Session, Signs, find
from .playlists import stop_playlist
from .schemas import MessageIn, MessageOut, PreviewIn, SendIn, TextPart

router = APIRouter(tags=["messages"])


async def _free_name(session: AsyncSession, text: str, own_id: int | None) -> str:
    """A name taken from the text, with a number added if another message has it."""
    base = " ".join(text.split())[:40].strip() or "Untitled"
    name, number = base, 2
    # Ask the database, because it ignores case and accents and treats all emoji as equal.
    while (
        owner := await session.scalar(select(Message.id).where(Message.name == name))
    ) is not None and owner != own_id:
        name, number = f"{base} ({number})", number + 1
    return name


def _title(data: MessageIn) -> str:
    return "".join(part.text for part in data.parts if isinstance(part, TextPart)) or "Picture"


def _apply(message: Message, data: MessageIn) -> Message:
    message.name = data.name
    message.content = [part.model_dump() for part in data.parts]
    if data.sound:
        message.content.append({"type": "sound", "sound": data.sound})
    message.display_mode = data.display_mode
    message.speed = data.speed
    return message


def _out(message: Message) -> MessageOut:
    return MessageOut(
        id=message.id,
        name=message.name,
        parts=[part for part in message.content if part["type"] != "sound"],
        sound=next((p["sound"] for p in message.content if p["type"] == "sound"), None),
        display_mode=message.display_mode,
        speed=message.speed,
        updated_at=message.updated_at,
    )


@router.get("/messages")
async def list_messages(session: Session) -> list[MessageOut]:
    return [_out(m) for m in await session.scalars(select(Message).order_by(Message.name))]


@router.post("/messages", status_code=201)
async def add_message(data: MessageIn, session: Session) -> MessageOut:
    data.name = data.name or await _free_name(session, _title(data), None)
    message = _apply(Message(), data)
    session.add(message)
    await session.commit()
    return _out(message)


@router.put("/messages/{message_id}")
async def change_message(message_id: int, data: MessageIn, session: Session) -> MessageOut:
    message = await find(session, Message, message_id, "message")
    data.name = data.name or await _free_name(session, _title(data), message_id)
    _apply(message, data)
    await session.commit()
    return _out(message)


@router.delete("/messages/{message_id}", status_code=204)
async def delete_message(message_id: int, session: Session) -> None:
    await session.delete(await find(session, Message, message_id, "message"))
    await session.commit()


@router.post("/messages/{message_id}/send")
async def send_message(message_id: int, data: SendIn, session: Session, service: Signs) -> dict:
    message = _out(await find(session, Message, message_id, "message"))
    sign = await find(session, Sign, data.sign_id, "sign")
    if not sign.enabled:
        raise HTTPException(409, "This sign is turned off in the app.")
    summary = ""
    for part in message.parts:
        if isinstance(part, TextPart):
            summary += part.text
        else:
            summary += f"[{(await find(session, Image, part.image_id, 'picture')).name}]"
    parts = await message_parts(session, [part.model_dump() for part in message.parts])
    need_memory(sign, parts)
    await stop_playlist(session, sign.id)
    return asdict(
        await service.send(
            Target.of(sign),
            single_message(sign, message_commands(parts, message.display_mode, message.speed)),
            summary,
            "web",
            SOUNDS[message.sound] if message.sound else None,
        )
    )


def single_message(sign: Sign, bodies: list[bytes]) -> list[bytes]:
    """A playlist may have told the sign to run other files, so point it back at file A."""
    return [*bodies, run_files()] if sign.memory_managed else bodies


def need_memory(sign: Sign, parts: list[Text | Picture]) -> None:
    """Pictures replace everything in the sign's memory, so the person must allow that first."""
    if not sign.memory_managed and any(isinstance(part, Picture) for part in parts):
        raise HTTPException(
            409,
            "Pictures need the sign's memory. Choose Set up memory on the Signs page first. "
            "It erases everything stored on the sign.",
        )


@router.post("/preview")
async def preview(data: PreviewIn) -> dict:
    """Each part as the sign will show it, with a warning for each replaced character."""
    codes, warnings = [], []
    for part in data.parts:
        new, notes = to_sign_codes(part.text, part.font) if isinstance(part, TextPart) else ([], [])
        codes.append(new)
        warnings += [note for note in notes if note not in warnings]
    return {"codes": codes, "warnings": warnings}
