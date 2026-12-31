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

from ..protocol.commands import PICTURE_LABELS
from ..protocol.styles import Color, Font, Mode, Sound, Width
from ..protocol.text import MAX_TEXT

UtcTime = Annotated[datetime, PlainSerializer(lambda t: t.replace(tzinfo=UTC).isoformat())]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]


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
    quiet: bool = False


class ImageIn(BaseModel):
    name: Name
    width: int = Field(ge=1, le=255)
    height: int = Field(ge=1, le=7)
    pixels: Annotated[str, StringConstraints(pattern=r"^[0-8]+$")]

    @model_validator(mode="after")
    def right_size(self) -> ImageIn:
        if len(self.pixels) != self.width * self.height:
            raise ValueError("The number of dots doesn't match the picture's size.")
        return self


class ImageOut(ImageIn):
    model_config = ConfigDict(from_attributes=True)
    id: int


class TextPart(BaseModel):
    type: Literal["text"] = "text"
    text: Annotated[str, StringConstraints(max_length=MAX_TEXT)]
    color: Color = "green"
    font: Font = "seven"
    width: Width = "normal"
    flash: bool = False


class PicturePart(BaseModel):
    type: Literal["picture"]
    image_id: int


Parts = Annotated[
    list[Annotated[TextPart | PicturePart, Field(discriminator="type")]],
    Field(min_length=1, max_length=20),
]


class PreviewIn(BaseModel):
    parts: Parts


class MessageIn(BaseModel):
    # Left empty, the message is named after its text.
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    parts: Parts
    display_mode: Mode = "rotate"
    speed: int = Field(default=4, ge=1, le=5)
    sound: Sound | None = None

    @model_validator(mode="after")
    def reasonable_size(self) -> MessageIn:
        letters = sum(len(p.text) for p in self.parts if isinstance(p, TextPart))
        pictures = sum(isinstance(p, PicturePart) for p in self.parts)
        if letters > MAX_TEXT:
            raise ValueError(f"A message can have at most {MAX_TEXT} characters.")
        if pictures > len(PICTURE_LABELS):
            raise ValueError(f"A message can have at most {len(PICTURE_LABELS)} pictures.")
        if not letters and not pictures:
            raise ValueError("Enter some text or add a picture.")
        return self


class MessageOut(MessageIn):
    id: int
    updated_at: UtcTime


class SendIn(BaseModel):
    sign_id: int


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
