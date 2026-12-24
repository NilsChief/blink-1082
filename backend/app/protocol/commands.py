"""Commands for the sign. Each function returns a command body for build_packet()."""

import re
from dataclasses import dataclass

from .text import COLORS, MODES, SPEEDS

DEFAULT_LABEL = "A"
# Size given to message file A when the app sets up the sign's memory.
TEXT_FILE_BYTES = 1024

CLEAR_STATUS = b"E4"
READ_STATUS = b"F*"
READ_GENERAL_INFO = b'F"'

# Bits of the serial error status register, from the protocol manual, table 16.
STATUS_ERRORS = {
    0x20: "The sign did not accept the command or memory file.",
    0x10: "The message was damaged on the way (checksum error).",
    0x08: "The message is too large for the sign's buffer.",
    0x04: "The sign stopped receiving partway through (timeout).",
}


def write_text(
    text: bytes,
    *,
    color: str = "green",
    mode: str = "rotate",
    speed: int = 4,
    label: str = DEFAULT_LABEL,
) -> bytes:
    """Write a message file. One-line signs ignore the position but require it."""
    head = b"A" + label.encode("ascii") + b"\x1b" + b" " + MODES[mode]
    return head + SPEEDS[speed] + COLORS[color] + text


def set_up_memory(text_bytes: int = TEXT_FILE_BYTES) -> bytes:
    """Erase the sign's memory and create one message file that always runs."""
    return f"E${DEFAULT_LABEL}AL{text_bytes:04X}FF00".encode("ascii")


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
