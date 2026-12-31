"""Commands for the sign. Each function returns a command body for build_packet()."""

import re
from dataclasses import dataclass
from datetime import datetime

from .styles import COLORS, FLASH_OFF, FLASH_ON, FONTS, MODES, SPEEDS, WIDTH_OFF, WIDTH_ON
from .text import encode, to_sign_codes

DEFAULT_LABEL = "A"
# A file that hides all others while it has text. It needs no memory setup.
PRIORITY_LABEL = "0"
# Size given to message file A when the app sets up the sign's memory.
TEXT_FILE_BYTES = 2048
# Files for pictures, in the order they appear in a message.
PICTURE_LABELS = "BCDEFGHIJK"
# Files for a playlist. File A stays free for single messages.
PLAYLIST_LABELS = "BCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

CLEAR_STATUS = b"E4"
READ_STATUS = b"F*"
READ_GENERAL_INFO = b'F"'
READ_RUN_TIMES = b"F)"
CALL_TIME = b"\x13"
# Half spaces, which show nothing. A sign may treat a message with only normal spaces as empty.
DARK = b"~ ~"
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
    """Text in one style. `time` adds the sign's own clock after the text."""

    text: str
    color: str = "green"
    font: str = "seven"
    width: str = "normal"
    flash: bool = False
    time: bool = False


def write_message(
    parts: list[Text | Picture],
    *,
    mode: str = "rotate",
    speed: int = 4,
    label: str = DEFAULT_LABEL,
    picture_labels: str = PICTURE_LABELS,
) -> bytes:
    """Write a message file. Pictures are called by label, so they must be written too."""
    # One-line signs ignore the position (the space) but require it.
    out = [b"A", label.encode("ascii"), b"\x1b ", MODES[mode], SPEEDS[speed]]
    labels = iter(picture_labels)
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
        if part.time:
            out.append(CALL_TIME)
        before = part
    return b"".join(out)


def write_picture(picture: Picture, label: str) -> bytes:
    width = picture.width
    rows = (picture.pixels[i : i + width] for i in range(0, len(picture.pixels), width))
    size = f"{picture.height:02X}{width:02X}"
    return f"I{label}{size}{''.join(row + chr(13) for row in rows)}".encode("ascii")


# Bytes of write_picture() before the first row. The sign needs a pause after them.
PICTURE_HEAD = 6


def write_dark(label: str = DEFAULT_LABEL) -> bytes:
    """Write a message file that lights no dots."""
    return write_message([Text("")], mode="hold", label=label) + DARK


def priority_running(body: bytes) -> bool | None:
    """Whether the sign shows its priority file, from the reply to READ_RUN_TIMES."""
    match = re.match(rb"E\)0(FE|FF)", body)
    return match[1] == b"FF" if match else None


def set_up_memory(
    pictures: dict[str, Picture] | None = None, texts: dict[str, int] | None = None
) -> bytes:
    """Erase the sign's memory and create the main message file, plus files by label.

    `texts` gives the size of each extra message file in bytes.
    """
    sizes = {DEFAULT_LABEL: TEXT_FILE_BYTES} | (texts or {})
    table = [f"{label}AL{size:04X}FF00" for label, size in sizes.items()]
    for label, picture in (pictures or {}).items():
        # 4000 means 8 colors.
        table.append(f"{label}DL{picture.height:02X}{picture.width:02X}4000")
    return f"E${''.join(table)}".encode("ascii")


def run_files(labels: str = DEFAULT_LABEL) -> bytes:
    """Show these message files one after the other."""
    return f"E.SU{labels}".encode("ascii")


def set_clock(now: datetime) -> list[bytes]:
    """Set the time, shown as am and pm."""
    return [now.strftime("E %H%M").encode("ascii"), b"E'S"]


def message_commands(parts: list[Text | Picture], mode: str, speed: int) -> list[bytes]:
    """Everything to send for a message. Pictures need the sign's memory to be set up anew."""
    pictures = [part for part in parts if isinstance(part, Picture)]
    text = write_message(parts, mode=mode, speed=speed)
    if not pictures:
        return [text]
    files = dict(zip(PICTURE_LABELS, pictures, strict=False))
    return [
        set_up_memory(files),
        *(write_picture(picture, label) for label, picture in files.items()),
        text,
    ]


@dataclass(frozen=True)
class Item:
    """One entry of a playlist. `room` is the size of its file, so that its text can grow."""

    parts: list[Text | Picture]
    mode: str
    speed: int
    room: int = 0


@dataclass(frozen=True)
class Program:
    """Everything a sign needs to run a playlist by itself."""

    setup: tuple[bytes, ...]
    texts: dict[str, bytes]
    sequence: bytes

    def changes(self, before: Program | None) -> list[bytes]:
        """The least to send to get from one program to this one."""
        if before is None or before.setup != self.setup:
            return [*self.setup, *self.texts.values(), self.sequence]
        changed = [text for label, text in self.texts.items() if before.texts[label] != text]
        return changed + ([self.sequence] if before.sequence != self.sequence else [])


def build_program(items: list[Item]) -> Program:
    """Give every item its own file. An item with nothing to show is left out of the run."""
    pictures = list(dict.fromkeys(p for i in items for p in i.parts if isinstance(p, Picture)))
    if len(items) + len(pictures) > len(PLAYLIST_LABELS):
        raise ValueError("The playlist has too many different messages and pictures.")
    labels = PLAYLIST_LABELS[: len(items)]
    files = dict(zip(PLAYLIST_LABELS[len(items) :], pictures, strict=False))
    label_of = {picture: label for label, picture in files.items()}
    texts, sizes = {}, {}
    for label, item in zip(labels, items, strict=True):
        calls = "".join(label_of[part] for part in item.parts if isinstance(part, Picture))
        texts[label] = write_message(
            item.parts, mode=item.mode, speed=item.speed, label=label, picture_labels=calls
        )
        # Rounded up, so that a small change to a message still fits.
        sizes[label] = item.room or (len(texts[label]) // 256 + 1) * 256
    texts[DEFAULT_LABEL] = write_message([Text("")], mode="hold")
    shown = "".join(label for label, item in zip(labels, items, strict=True) if item.parts)
    return Program(
        setup=(set_up_memory(files, sizes), *(write_picture(p, k) for k, p in files.items())),
        texts=texts,
        sequence=run_files(shown or DEFAULT_LABEL),
    )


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
