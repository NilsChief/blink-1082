"""The database tables the app uses so far. database/001_create_database.sql creates them."""

from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import JSON, BigInteger, ForeignKey
from sqlalchemy.dialects.mysql import SET
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    """Current time in UTC, without the zone, which is how the database stores it."""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


class Sign(Base):
    __tablename__ = "signs"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    model: Mapped[str] = mapped_column(default="213C")
    connection_type: Mapped[str] = mapped_column(default="network")
    host: Mapped[str | None]
    port: Mapped[int | None]
    baud_rate: Mapped[int] = mapped_column(default=9600)
    type_code: Mapped[str] = mapped_column(default="Z")
    sign_address: Mapped[str] = mapped_column(default="00")
    enabled: Mapped[bool] = mapped_column(default=True)
    memory_managed: Mapped[bool] = mapped_column(default=False)
    last_seen_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Image(Base):
    __tablename__ = "images"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    width: Mapped[int]
    height: Mapped[int]
    pixels: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    content: Mapped[list[Any]]
    display_mode: Mapped[str] = mapped_column(default="rotate")
    speed: Mapped[int] = mapped_column(default=4)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Playlist(Base):
    __tablename__ = "playlists"
    id: Mapped[int] = mapped_column(primary_key=True)
    sign_id: Mapped[int] = mapped_column(ForeignKey("signs.id"))
    name: Mapped[str] = mapped_column(default="Main")
    is_active: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Module(Base):
    __tablename__ = "modules"
    id: Mapped[int] = mapped_column(primary_key=True)
    module_key: Mapped[str]
    name: Mapped[str]
    enabled: Mapped[bool] = mapped_column(default=False)
    # {"values": the module's own settings, "style": color, font, effect and speed}
    settings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    interval_seconds: Mapped[int] = mapped_column(default=900)
    last_run_at: Mapped[datetime | None]
    last_status: Mapped[str] = mapped_column(default="never")
    # {"at": UTC time, "parts": what to show, "minutes": how long, for incoming text}
    last_value: Mapped[dict[str, Any] | None]
    last_error: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class PlaylistItem(Base):
    __tablename__ = "playlist_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    playlist_id: Mapped[int] = mapped_column(ForeignKey("playlists.id"))
    position: Mapped[int]
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id"))
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"))


class Schedule(Base):
    __tablename__ = "schedules"
    id: Mapped[int] = mapped_column(primary_key=True)
    sign_id: Mapped[int] = mapped_column(ForeignKey("signs.id"))
    name: Mapped[str]
    action: Mapped[str]
    playlist_id: Mapped[int | None] = mapped_column(ForeignKey("playlists.id"))
    days: Mapped[set[str]] = mapped_column(SET("mon", "tue", "wed", "thu", "fri", "sat", "sun"))
    start_time: Mapped[time]
    end_time: Mapped[time | None]
    enabled: Mapped[bool] = mapped_column(default=True)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    sign_id: Mapped[int | None] = mapped_column(ForeignKey("signs.id"))
    source: Mapped[str]
    text: Mapped[str]
    color: Mapped[str]
    display_mode: Mapped[str]
    beep: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]
    # Set once the alert is off the sign, which can be later than expires_at.
    cleared_at: Mapped[datetime | None]


class UpdateLog(Base):
    __tablename__ = "update_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    sign_id: Mapped[int | None] = mapped_column(ForeignKey("signs.id"))
    sign_name: Mapped[str | None]
    source: Mapped[str]
    action: Mapped[str]
    content: Mapped[str | None]
    result: Mapped[str]
    error: Mapped[str | None]
    duration_ms: Mapped[int | None]


class AppSetting(Base):
    __tablename__ = "app_settings"
    setting_key: Mapped[str] = mapped_column(primary_key=True)
    setting_value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
