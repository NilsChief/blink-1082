import pytest

from app.protocol.commands import (
    parse_general_info,
    set_up_memory,
    status_errors,
    write_text,
)
from app.protocol.packet import ReplyError, build_packet, checksum, parse_reply
from app.protocol.text import to_sign_text


def test_checksum_matches_manual_table_41():
    assert checksum(b"AAHELLO") == b"01FB"


def test_packet_layout():
    packet = build_packet(b"AAHELLO")
    assert packet == b"\x00" * 10 + b"\x01Z00\x02AAHELLO\x0301FB\x04"


def test_write_text():
    body = write_text(b"HI", color="red", mode="hold", speed=1)
    assert body == b"AA\x1b b\x15\x1c1HI"


def test_memory_setup_follows_manual_layout():
    # Label, type, lock, four hex digits of size, start time, stop time.
    assert set_up_memory(256) == b"E$AAL0100FF00"


def reply(body: bytes) -> bytes:
    return b"\x00" * 20 + b"\x01000\x02" + body + b"\x03" + checksum(body) + b"\x04"


def test_reply_round_trip_and_damage():
    good = reply(b"E*@")
    assert parse_reply(good) == b"E*@"
    with pytest.raises(ReplyError):
        parse_reply(good.replace(b"E*@", b"E*A"))
    with pytest.raises(ReplyError):
        parse_reply(good[:-2])


def test_reply_with_parity_bits_from_an_8_bit_adapter():
    with_parity = bytes(b | (0x80 if b.bit_count() % 2 else 0) for b in reply(b"E*@"))
    assert parse_reply(with_parity) == b"E*@"


def test_status_errors():
    assert status_errors(b"E*@") == []
    assert len(status_errors(b"E*" + bytes([0x40 | 0x20 | 0x10]))) == 2


@pytest.mark.parametrize("start", [b"", b"\x00"])
def test_general_info(start):
    info = parse_general_info(b'E"' + start + b"10363901A01991405SFF7000,6BF0")
    assert (info.firmware, info.sign_time) == ("10363901A", "14:05")
    assert (info.memory_total, info.memory_free) == (0x7000, 0x6BF0)


def test_text_conversion():
    assert to_sign_text("Don\u2019t \u2014 stop\u2026") == (b"Don't - stop...", [])
    text, warnings = to_sign_text("Caf\u00e9 72\u00b0 \U0001f600\U0001f600")
    assert text == b"Cafe 72 deg ??"
    assert len(warnings) == 3


def test_control_codes_cannot_be_smuggled_in():
    text, _ = to_sign_text("a\x04b\x1cc\x00d")
    assert text == b"abcd"
