from dataclasses import dataclass
from datetime import datetime, time

from app.protocol.commands import DARK, READ_RUN_TIMES, priority_running
from app.protocol.packet import build_packet, parse_reply
from app.services.alerts import BLANK, CLEAR, alert_body, bytes_left, shorten
from app.services.schedule import is_due, is_within
from app.transport.simulator import SimulatedSign


@dataclass
class Rule:
    days: set[str]
    start_time: time
    end_time: time | None = None


# December 31, 2026 is a Thursday.
def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute)


def test_quiet_hours_past_midnight_belong_to_the_day_they_begin():
    rule = Rule({"thu"}, time(22), time(7))
    assert is_within(rule, at(31, 22)) and is_within(rule, datetime(2027, 1, 1, 6, 59))
    assert not is_within(rule, at(31, 21, 59)) and not is_within(rule, datetime(2027, 1, 1, 7))
    assert not is_within(rule, at(31, 3)) and not is_within(rule, at(30, 23))


def test_quiet_hours_within_a_day():
    rule = Rule({"thu"}, time(9), time(17))
    assert is_within(rule, at(31, 9)) and not is_within(rule, at(31, 17))
    assert not is_within(rule, at(30, 12))


def test_due_once():
    rule = Rule({"thu"}, time(8))
    assert is_due(rule, at(31, 7, 59), at(31, 8)) and not is_due(rule, at(31, 8), at(31, 8, 1))
    assert not is_due(rule, at(30, 7, 59), at(30, 8, 1))
    # Also when the app was busy or asleep past midnight.
    assert is_due(Rule({"wed"}, time(23, 59)), at(30, 23, 58), at(31, 0, 1))


def test_alerts_fit_the_priority_file():
    for text in ("x" * 300, "é" * 300, "🎁 " * 200):
        short = shorten(text, "red", "snow")
        assert 0 <= bytes_left(short, "red", "snow") < 6 and short.endswith("...")
        # The database column holds 125 characters.
        assert len(short) <= 125
    assert shorten("Door open", "red", "rotate") == "Door open"
    assert shorten("a" * 114, "red", "rotate") == "a" * 114
    sign = SimulatedSign()
    for body in (alert_body(shorten("é" * 300, "red", "snow"), "red", "snow"), BLANK, CLEAR):
        sign.feed(build_packet(body))
        assert sign.status == 0x40 and sign.files["0"] == body[2:]
    assert sign.files["0"] == b""


def test_the_sign_says_if_the_dark_text_runs():
    sign = SimulatedSign()
    sign.feed(build_packet(BLANK))
    assert BLANK.endswith(DARK)
    assert priority_running(parse_reply(sign.feed(build_packet(READ_RUN_TIMES)))) is True
    sign.feed(build_packet(CLEAR))
    assert priority_running(parse_reply(sign.feed(build_packet(READ_RUN_TIMES)))) is False
    assert priority_running(b"E)?") is None
