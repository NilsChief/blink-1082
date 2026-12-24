"""Alpha protocol framing: wraps commands for sending and unwraps the sign's replies."""

NUL, SOH, STX, ETX, EOT = b"\x00", b"\x01", b"\x02", b"\x03", b"\x04"

# The manual asks for at least five NULs, which the sign uses to detect the baud rate.
SYNC = NUL * 10


class ReplyError(ValueError):
    """The sign's reply was incomplete or damaged."""


def checksum(body: bytes) -> bytes:
    """Sum of every byte from STX to ETX, as four hex digits."""
    return f"{sum(STX + body + ETX) & 0xFFFF:04X}".encode()


def build_packet(body: bytes, type_code: str = "Z", address: str = "00") -> bytes:
    header = SYNC + SOH + type_code.encode("ascii") + address.encode("ascii")
    return header + STX + body + ETX + checksum(body) + EOT


def parse_reply(data: bytes) -> bytes:
    """Return the body of a reply, after checking its checksum."""
    # An adapter set to 8 data bits passes the parity bit through, so drop it.
    data = bytes(b & 0x7F for b in data)
    start = data.find(SOH)
    text = data.find(STX, start + 1)
    end = data.find(ETX, text + 1)
    if min(start, text, end) < 0 or data[end + 5 : end + 6] != EOT:
        raise ReplyError("The sign's reply was incomplete.")
    body = data[text + 1 : end]
    if data[end + 1 : end + 5].upper() != checksum(body):
        raise ReplyError("The sign's reply was damaged in transit.")
    return body
