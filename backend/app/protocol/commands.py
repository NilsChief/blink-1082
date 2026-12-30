"""Commands for the sign. Each function returns a command body for build_packet()."""

import re
from dataclasses import dataclass

from .styles import COLORS, FLASH_OFF, FLASH_ON, FONTS, MODES, SPEEDS, WIDTH_OFF, WIDTH_ON
from .text import encode, to_sign_codes

DEFAULT_LABEL = "A"
# Size given to message file A when the app sets up the sign's memory.
TEXT_FILE_BYTES = 2048
# Files for pictures, in the order they appear in a message.
PICTURE_LABELS = "BCDEFGHIJK"

CLEAR_STATUS = b"E4"
READ_STATUS = b"F*"
READ_GENERAL_INFO = b'F"'
SPEAKER_ON = b"E!00"

# Bits of the serial error status register, from the protocol manual, table 16.
STATUS_ERRORS = {
    0x20: "The sign did not accept the command or memory file.",
    0x10: "The message was damaged on the way (checksum error).",
    0x08: "The message is too large for the sign's buffer.",
    0x04: "The sign stopped receiving partway through (timeout).",
}


@dataclass(frozen=True)
class Picture:
    """One digit per dot, row by row: 0 is off, 1 to 8 are the sign's solid colors."""

    width: int
    height: int
    pixels: str


@dataclass(frozen=True)
class Text:
    text: str
    color: str = "green"
    font: str = "seven"
    width: str = "normal"
    flash: bool = False


def write_message(
    parts: list[Text | Picture],
    *,
    mode: str = "rotate",
    speed: int = 4,
    label: str = DEFAULT_LABEL,
) -> bytes:
    """Write a message file. Pictures are called by label, so they must be written too."""
    # One-line signs ignore the position (the space) but require it.
    out = [b"A", label.encode("ascii"), b"\x1b ", MODES[mode], SPEEDS[speed]]
    labels = iter(PICTURE_LABELS)
    before = Text("", color="", font="")
    for part in parts:
        if isinstance(part, Picture):
            out.append(b"\x14" + next(labels).encode("ascii"))
            continue
        if part.color != before.color:
            out.append(COLORS[part.color])
        if part.font != before.font:
            out.append(FONTS[part.font])
        if part.width != before.width:
            out += (WIDTH_OFF[before.width], WIDTH_ON[part.width])
        if part.flash != before.flash:
            out.append(FLASH_ON if part.flash else FLASH_OFF)
        out.append(encode(to_sign_codes(part.text, part.font)[0]))
        before = part
    return b"".join(out)


def write_picture(picture: Picture, label: str) -> bytes:
    width = picture.width
    rows = (picture.pixels[i : i + width] for i in range(0, len(picture.pixels), width))
    size = f"{picture.height:02X}{width:02X}"
    return f"I{label}{size}{''.join(row + chr(13) for row in rows)}".encode("ascii")


# Bytes of write_picture() before the first row. The sign needs a pause after them.
PICTURE_HEAD = 6


def set_up_memory(pictures: list[Picture] | None = None) -> bytes:
    """Erase the sign's memory and create one message file, plus a file per picture."""
    table = [f"{DEFAULT_LABEL}AL{TEXT_FILE_BYTES:04X}FF00"]
    for label, picture in zip(PICTURE_LABELS, pictures or [], strict=False):
        # 4000 means 8 colors.
        table.append(f"{label}DL{picture.height:02X}{picture.width:02X}4000")
    return f"E${''.join(table)}".encode("ascii")


def message_commands(parts: list[Text | Picture], mode: str, speed: int) -> list[bytes]:
    """Everything to send for a message. Pictures need the sign's memory to be set up anew."""
    pictures = [part for part in parts if isinstance(part, Picture)]
    text = write_message(parts, mode=mode, speed=speed)
    if not pictures:
        return [text]
    files = [write_picture(p, label) for p, label in zip(pictures, PICTURE_LABELS, strict=False)]
    return [set_up_memory(pictures), *files, text]


def status_errors(body: bytes) -> list[str]:
    """Explain a reply to READ_STATUS. An empty list means no errors."""
    if len(body) != 3 or not body.startswith(b"E*"):
        raise ValueError("Unexpected status reply.")
    return [text for bit, text in STATUS_ERRORS.items() if body[2] & bit]


@dataclass(frozen=True)
class GeneralInfo:
    firmware: str
    firmware_date: str
    sign_time: str
    memory_total: int
    memory_free: int


def parse_general_info(body: bytes) -> GeneralInfo | None:
    text = body.decode("ascii", "replace")
    match = re.search(
        r'^E"\x00?(.{8}.)(\d\d)(\d\d)(\d\d)(\d\d)[SM].{2}([0-9A-Fa-f]{4}),([0-9A-Fa-f]{4})$', text
    )
    if not match:
        return None
    firmware, month, year, hour, minute, total, free = match.groups()
    return GeneralInfo(
        firmware=firmware.strip(),
        firmware_date=f"{month}/{year}",
        sign_time=f"{hour}:{minute}",
        memory_total=int(total, 16),
        memory_free=int(free, 16),
    )
