from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.tables import Message, Sign
from ..protocol.commands import write_text
from ..protocol.text import to_sign_text
from ..services.signs import Target
from .deps import Session, Signs, find
from .schemas import MessageIn, MessageOut, PreviewIn, SendIn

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


def _apply(message: Message, data: MessageIn) -> Message:
    message.name = data.name
    # A list, so that later versions can mix text, pictures and live values.
    message.content = [{"type": "text", "text": data.text, "color": data.color}]
    message.display_mode = data.display_mode
    message.speed = data.speed
    return message


def _out(message: Message) -> MessageOut:
    part = message.content[0]
    return MessageOut(
        id=message.id,
        name=message.name,
        text=part["text"],
        color=part["color"],
        display_mode=message.display_mode,
        speed=message.speed,
        updated_at=message.updated_at,
    )


@router.get("/messages")
async def list_messages(session: Session) -> list[MessageOut]:
    return [_out(m) for m in await session.scalars(select(Message).order_by(Message.name))]


@router.post("/messages", status_code=201)
async def add_message(data: MessageIn, session: Session) -> MessageOut:
    data.name = data.name or await _free_name(session, data.text, None)
    message = _apply(Message(), data)
    session.add(message)
    await session.commit()
    return _out(message)


@router.put("/messages/{message_id}")
async def change_message(message_id: int, data: MessageIn, session: Session) -> MessageOut:
    message = await find(session, Message, message_id, "message")
    data.name = data.name or await _free_name(session, data.text, message_id)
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
    text, _ = to_sign_text(message.text)
    body = write_text(text, color=message.color, mode=message.display_mode, speed=message.speed)
    return asdict(await service.send(Target.of(sign), body, message.text, "web"))


@router.post("/preview")
async def preview(data: PreviewIn) -> dict:
    """The text as the sign will show it, with a warning for each replaced character."""
    text, warnings = to_sign_text(data.text)
    return {"text": text.decode("ascii"), "warnings": warnings}
