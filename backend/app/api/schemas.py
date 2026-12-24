"""What the web API accepts and returns."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    model_validator,
)

from ..protocol.text import MAX_TEXT

UtcTime = Annotated[datetime, PlainSerializer(lambda t: t.replace(tzinfo=UTC).isoformat())]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Color = Literal["red", "green", "amber", "dim_red", "dim_green", "brown", "orange", "yellow"]
Mode = Literal["rotate", "hold", "flash"]


class SignIn(BaseModel):
    name: Name
    connection_type: Literal["network", "simulator"] = "network"
    host: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, max_length=255, pattern=r"^[\w.:\-]+$")
        ]
        | None
    ) = None
    port: int | None = Field(default=10001, ge=1, le=65535)
    enabled: bool = True

    @model_validator(mode="after")
    def need_address(self) -> SignIn:
        if self.connection_type == "network" and not (self.host and self.port):
            raise ValueError("A network sign needs an address and a port.")
        return self


class SignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    model: str
    connection_type: str
    host: str | None
    port: int | None
    enabled: bool
    memory_managed: bool
    last_seen_at: UtcTime | None
    retrying: bool = False


class MessageIn(BaseModel):
    # Left empty, the message is named after its text.
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    text: Annotated[str, StringConstraints(min_length=1, max_length=MAX_TEXT)]
    color: Color = "green"
    display_mode: Mode = "rotate"
    speed: int = Field(default=4, ge=1, le=5)


class MessageOut(MessageIn):
    id: int
    updated_at: UtcTime


class SendIn(BaseModel):
    sign_id: int


class PreviewIn(BaseModel):
    text: str = Field(max_length=MAX_TEXT)


class ConfirmIn(BaseModel):
    confirm: Literal[True]


class LogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: UtcTime
    sign_name: str | None
    source: str
    action: str
    content: str | None
    result: str
    error: str | None
    duration_ms: int | None


class AppearanceIn(BaseModel):
    app_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)
    ] = "Blink-1082"
    theme: Literal["dark", "light"] = "dark"
    accent_color: HexColor = "#ef4444"
    background_color: HexColor = "#111827"
    log_retention_days: int = Field(default=90, ge=1, le=3650)


class DatabaseIn(BaseModel):
    host: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    port: int = Field(default=3306, ge=1, le=65535)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    user: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
    password: str | None = None
