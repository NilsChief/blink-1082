from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select, update

from ..models.tables import Alert, Sign, utcnow
from ..protocol.styles import Color, Mode
from ..protocol.text import MAX_TEXT
from ..services.alerts import shorten
from .deps import Play, Session, find
from .schemas import UtcTime

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertIn(BaseModel):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT)
    ]
    sign_id: int | None = None  # None means every sign.
    color: Color = "red"
    display_mode: Mode = "rotate"
    minutes: float = Field(default=10, gt=0, le=1440)
    beep: bool = False
    source: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = "web"


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sign_id: int
    text: str
    color: str
    display_mode: str
    source: str
    created_at: UtcTime
    expires_at: UtcTime
    state: Literal["active", "ended"]


def _out(alert: Alert) -> AlertOut:
    active = alert.cleared_at is None and alert.expires_at > utcnow()
    values = {c: getattr(alert, c) for c in AlertOut.model_fields if c != "state"}
    return AlertOut(**values, state="active" if active else "ended")


@router.get("")
async def list_alerts(session: Session) -> list[AlertOut]:
    alerts = await session.scalars(select(Alert).order_by(Alert.id.desc()).limit(30))
    return [_out(alert) for alert in alerts]


@router.post("", status_code=201)
async def add_alert(data: AlertIn, session: Session, player: Play) -> dict:
    """Show an alert now. Each sign gets its own copy, so that each can end on its own."""
    if data.sign_id is None:
        signs = list(await session.scalars(select(Sign).where(Sign.enabled)))
    else:
        signs = [await find(session, Sign, data.sign_id, "sign")]
    text = shorten(data.text, data.color, data.display_mode)
    alerts = [
        Alert(
            sign_id=sign.id,
            source=data.source or "web",
            text=text,
            color=data.color,
            display_mode=data.display_mode,
            beep=data.beep,
            expires_at=utcnow() + timedelta(minutes=data.minutes),
        )
        for sign in signs
        if sign.enabled
    ]
    if not alerts:
        raise HTTPException(409, "No sign is turned on in the app.")
    session.add_all(alerts)
    await session.commit()
    player.wake()
    return {"ids": [alert.id for alert in alerts], "text": text, "cut": text != data.text}


@router.post("/clear")
async def clear_all(session: Session, player: Play) -> dict:
    """End every alert, for example from a Home Assistant automation."""
    await session.execute(
        update(Alert)
        .where(Alert.cleared_at.is_(None), Alert.expires_at > utcnow())
        .values(expires_at=utcnow())
    )
    await session.commit()
    player.wake()
    return {"ok": True}


@router.post("/{alert_id}/clear")
async def clear_alert(alert_id: int, session: Session, player: Play) -> dict:
    alert = await find(session, Alert, alert_id, "alert")
    # The player takes it off the sign and then marks it as cleared.
    alert.expires_at = min(alert.expires_at, utcnow())
    await session.commit()
    player.wake()
    return {"ok": True}
