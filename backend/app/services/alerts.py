"""Alerts and quiet hours. Both use the sign's priority file, which hides everything else."""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select, update

from ..models.tables import Alert, Schedule, utcnow
from ..protocol.commands import PRIORITY_LABEL, Text, write_message
from ..protocol.text import encode, to_sign_codes
from .schedule import is_quiet

# The priority file holds 125 bytes, including the codes for the effect, color and font.
PRIORITY_BYTES = 125
CLEAR = b"A" + PRIORITY_LABEL.encode("ascii")
BLANK = write_message([Text(" ")], mode="hold", label=PRIORITY_LABEL)


def alert_body(text: str, color: str, mode: str) -> bytes:
    return write_message([Text(text, color)], mode=mode, label=PRIORITY_LABEL)


def bytes_left(text: str, color: str, mode: str) -> int:
    """How much room is left in the priority file. Negative if the text is too long."""
    # The first two bytes are the command and the label, which are not stored.
    return PRIORITY_BYTES - (len(alert_body(text, color, mode)) - 2)


def shorten(text: str, color: str, mode: str) -> str:
    """Cut an alert to fit, because a shortened alert is better than none."""
    if bytes_left(text, color, mode) >= 0:
        return text
    room = PRIORITY_BYTES - (len(alert_body("", color, mode)) - 2) - 3
    while len(encode(to_sign_codes(text)[0])) > room:
        text = text[:-1]
    return text.rstrip() + "..."


@dataclass
class Overlay:
    """What should cover the sign's normal content now."""

    key: str | None = None  # Differs for each thing to show. None shows the normal content.
    body: bytes = CLEAR
    action: str = "resume"
    description: str = ""
    source: str = "alert"
    beep: bool = False
    # Alerts that are over once this is on the sign.
    ended: list[int] = field(default_factory=list)


async def wanted_overlay(session, sign_id: int, now: datetime) -> Overlay:
    alerts = list(
        await session.scalars(
            select(Alert)
            .where(Alert.sign_id == sign_id, Alert.cleared_at.is_(None))
            .order_by(Alert.id.desc())
        )
    )
    current = next((alert for alert in alerts if alert.expires_at > utcnow()), None)
    ended = [alert.id for alert in alerts if alert.expires_at <= utcnow()]
    quiet = await quiet_now(session, sign_id, now)
    if current:
        return Overlay(
            f"alert {current.id}",
            alert_body(current.text, current.color, current.display_mode),
            "alert",
            current.text,
            current.source,
            current.beep and not quiet,
            ended,
        )
    if quiet:
        return Overlay("quiet", BLANK, "quiet hours", "The sign goes dark", "schedule", ended=ended)
    return Overlay(None, CLEAR, "resume", "Back to the normal content", "schedule", ended=ended)


async def quiet_now(session, sign_id: int, now: datetime) -> bool:
    rules = await session.scalars(
        select(Schedule).where(
            Schedule.sign_id == sign_id, Schedule.enabled, Schedule.action == "quiet_hours"
        )
    )
    return any(is_quiet(rule, now) for rule in rules)


async def mark_ended(session, ids: list[int]) -> None:
    await session.execute(update(Alert).where(Alert.id.in_(ids)).values(cleared_at=utcnow()))
    await session.commit()
