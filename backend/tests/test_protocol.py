import pytest

from app.protocol.commands import (
    Picture,
    Text,
    message_commands,
    parse_general_info,
    status_errors,
    write_message,
    write_picture,
)
from app.protocol.packet import ReplyError, build_packet, checksum, parse_reply
from app.protocol.styles import MODES
from app.protocol.text import encode, to_sign_codes


def test_checksum_matches_manual_table_41():
    assert checksum(b"AAHELLO") == b"01FB"


def test_packet_layout():
    packet = build_packet(b"AAHELLO")
    assert packet == b"\x00" * 10 + b"\x01Z00\x02AAHELLO\x0301FB\x04"


def test_write_message_switches_styles_only_when_they_change():
    body = write_message(
        [Text("HI", color="red"), Text("A", color="red", width="double"), Text("B", flash=True)],
        mode="snow",
        speed=1,
    )
    assert body == b"AA\x1b n2\x15\x1c1\x1a3HI\x1d11A\x1c2\x1d10\x071B"


def test_mode_codes_match_the_manual():
    codes = {"rotate": b"a", "compressed": b"t", "roll_in": b"p", "wipe_out": b"s"}
    codes |= {"starburst": b"n7", "welcome": b"n8", "thank_you": b"nS", "cherry_bomb": b"nZ"}
    assert codes.items() <= MODES.items()


def test_pictures():
    picture = Picture(3, 2, "102030")
    assert write_picture(picture, "B") == b"IB0203102\r030\r"
    memory, file, text = message_commands([Text("x"), picture], "hold", 4)
    # Label, type, lock, then text size and run times, or picture size and 8 colors.
    assert memory == b"E$AAL0800FF00BDL02034000"
    assert file.startswith(b"IB") and text.endswith(b"x\x14B")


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
    codes, warnings = to_sign_codes("Don\u2019t \u2014 stop\u2026")
    assert (encode(codes), warnings) == (b"Don't - stop...", [])
    codes, warnings = to_sign_codes("Caf\u00e9 72\u00b0 \U0001f600\U0001f600")
    assert encode(codes) == b"Caf\x08\x22 72\x08\x49 ??"
    assert len(warnings) == 1


def test_symbols():
    codes, warnings = to_sign_codes("\u2191\u2764\ufe0f\u221e")
    assert (encode(codes), warnings) == (b"\x08\x64\x08\x6c\x08\x79", [])


def test_five_high_font_has_plain_capitals_only():
    codes, warnings = to_sign_codes("Caf\u00e9 72\u00b0", "five")
    assert encode(codes) == b"CAFE 72 DEG"
    assert len(warnings) == 2


def test_control_codes_cannot_be_smuggled_in():
    assert encode(to_sign_codes("a\x04b\x1cc\x00d")[0]) == b"abcd"
