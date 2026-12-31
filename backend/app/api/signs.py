from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from ..models.tables import Sign
from ..protocol import commands
from ..services.player import Player, activate_playlist
from ..services.signs import Result, SignService, Target
from ..services.test_cards import CARDS
from .deps import Play, Session, Signs, find
from .messages import need_memory, single_message
from .schemas import ConfirmIn, SignIn, SignOut

router = APIRouter(prefix="/signs", tags=["signs"])


def _out(sign: Sign, service: SignService, player: Player) -> SignOut:
    out = SignOut.model_validate(sign)
    out.retrying = service.is_retrying(sign.id)
    out.quiet = player.is_quiet(sign.id)
    return out


@router.get("")
async def list_signs(session: Session, service: Signs, player: Play) -> list[SignOut]:
    return [
        _out(s, service, player) for s in await session.scalars(select(Sign).order_by(Sign.name))
    ]


@router.get("/test-cards")
async def list_test_cards() -> list[dict]:
    return [
        {
            "key": key,
            "title": card.title,
            "look_for": card.look_for,
            "needs_memory": any(isinstance(part, commands.Picture) for part in card.parts),
        }
        for key, card in CARDS.items()
    ]


@router.post("", status_code=201)
async def add_sign(data: SignIn, session: Session, service: Signs, player: Play) -> SignOut:
    sign = Sign(**data.model_dump())
    session.add(sign)
    await session.commit()
    await service.record(Target.of(sign), "sign added", Result("info"))
    return _out(sign, service, player)


@router.put("/{sign_id}")
async def change_sign(
    sign_id: int, data: SignIn, session: Session, service: Signs, player: Play
) -> SignOut:
    sign = await find(session, Sign, sign_id, "sign")
    moved = (sign.connection_type, sign.host, sign.port) != (
        data.connection_type,
        data.host,
        data.port,
    )
    for key, value in data.model_dump().items():
        setattr(sign, key, value)
    if moved:
        # A different address may be a different sign, so ask again before erasing memory.
        sign.memory_managed = False
        sign.last_seen_at = None
    await session.commit()
    service.forget(sign_id)
    player.restart(sign_id)
    await service.record(Target.of(sign), "sign changed", Result("info"))
    return _out(sign, service, player)


@router.delete("/{sign_id}", status_code=204)
async def delete_sign(sign_id: int, session: Session, service: Signs) -> None:
    sign = await find(session, Sign, sign_id, "sign")
    name = sign.name
    await session.delete(sign)
    await session.commit()
    service.forget(sign_id)
    await service.record(None, "sign deleted", Result("info"), content=name)


@router.post("/{sign_id}/test")
async def test_sign(sign_id: int, session: Session, service: Signs) -> dict:
    return await service.check(Target.of(await find(session, Sign, sign_id, "sign")))


@router.post("/{sign_id}/clock")
async def set_sign_clock(sign_id: int, session: Session, player: Play) -> dict:
    sign = await find(session, Sign, sign_id, "sign")
    if not sign.enabled:
        raise HTTPException(409, "This sign is turned off in the app.")
    return asdict(await player.set_clock(Target.of(sign), "web"))


@router.post("/{sign_id}/memory")
async def set_up_memory(sign_id: int, data: ConfirmIn, session: Session, service: Signs) -> dict:
    """Erase everything stored on the sign and make room for the app's messages."""
    sign = await find(session, Sign, sign_id, "sign")
    if not sign.enabled:
        raise HTTPException(409, "This sign is turned off in the app.")
    await activate_playlist(session, sign.id, None)
    outcome = await service.send(
        Target.of(sign), [commands.set_up_memory()], "Erased and set up the sign's memory", "web"
    )
    if outcome.retrying:
        # Never erase a sign later, when nobody is watching.
        service.forget(sign_id)
        outcome.retrying = False
    if outcome.result in ("confirmed", "sent_unconfirmed"):
        sign.memory_managed = True
        await session.commit()
    return asdict(outcome)


@router.post("/{sign_id}/test-cards/{key}")
async def send_test_card(sign_id: int, key: str, session: Session, service: Signs) -> dict:
    sign = await find(session, Sign, sign_id, "sign")
    if key not in CARDS:
        raise HTTPException(404, "There is no such test card.")
    if not sign.enabled:
        raise HTTPException(409, "This sign is turned off in the app.")
    card = CARDS[key]
    need_memory(sign, card.parts)
    await activate_playlist(session, sign.id, None)
    return asdict(
        await service.send(
            Target.of(sign),
            single_message(sign, card.commands()),
            f"Test card: {card.title}",
            "web",
        )
    )
