from datetime import time
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from ..models.tables import Playlist, Schedule, Sign
from ..services.signs import Result
from .deps import Play, Session, Signs, find
from .schemas import Name

router = APIRouter(prefix="/schedules", tags=["schedules"])
Day = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class ScheduleIn(BaseModel):
    sign_id: int
    name: Name
    action: Literal["activate_playlist", "quiet_hours", "clock_sync"]
    playlist_id: int | None = None
    days: set[Day] = Field(min_length=1)
    start_time: time
    end_time: time | None = None
    enabled: bool = True

    @model_validator(mode="after")
    def complete(self) -> ScheduleIn:
        if self.action == "activate_playlist" and self.playlist_id is None:
            raise ValueError("Choose the playlist to start.")
        if self.action == "quiet_hours" and self.end_time is None:
            raise ValueError("Enter when the quiet hours end.")
        if self.action == "quiet_hours" and self.end_time == self.start_time:
            raise ValueError("Quiet hours can't start and end at the same time.")
        # Keep only what the action uses.
        if self.action != "activate_playlist":
            self.playlist_id = None
        if self.action != "quiet_hours":
            self.end_time = None
        return self


class ScheduleOut(ScheduleIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


async def _check(session: Session, data: ScheduleIn) -> None:
    await find(session, Sign, data.sign_id, "sign")
    if data.playlist_id is not None:
        playlist = await find(session, Playlist, data.playlist_id, "playlist")
        if playlist.sign_id != data.sign_id:
            raise HTTPException(422, "That playlist belongs to another sign.")


@router.get("")
async def list_schedules(session: Session) -> list[ScheduleOut]:
    rules = await session.scalars(select(Schedule).order_by(Schedule.start_time, Schedule.id))
    return [ScheduleOut.model_validate(rule) for rule in rules]


@router.post("", status_code=201)
async def add_schedule(
    data: ScheduleIn, session: Session, service: Signs, player: Play
) -> ScheduleOut:
    await _check(session, data)
    rule = Schedule(**data.model_dump())
    session.add(rule)
    await session.commit()
    await service.record(None, "schedule added", Result("info"), content=rule.name)
    player.wake()
    return ScheduleOut.model_validate(rule)


@router.put("/{schedule_id}")
async def change_schedule(
    schedule_id: int, data: ScheduleIn, session: Session, service: Signs, player: Play
) -> ScheduleOut:
    rule = await find(session, Schedule, schedule_id, "schedule")
    await _check(session, data)
    for key, value in data.model_dump().items():
        setattr(rule, key, value)
    await session.commit()
    await service.record(None, "schedule changed", Result("info"), content=rule.name)
    player.wake()
    return ScheduleOut.model_validate(rule)


@router.delete("/{schedule_id}", status_code=204)
async def delete_schedule(schedule_id: int, session: Session, service: Signs, player: Play) -> None:
    rule = await find(session, Schedule, schedule_id, "schedule")
    name = rule.name
    await session.delete(rule)
    await session.commit()
    await service.record(None, "schedule deleted", Result("info"), content=name)
    player.wake()
