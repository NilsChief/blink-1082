"""Works out which schedules are due, in the app's local time."""

from datetime import datetime, time, timedelta
from typing import Protocol

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class Rule(Protocol):
    days: set[str]
    start_time: time
    end_time: time | None


def is_quiet(rule: Rule, now: datetime) -> bool:
    """Whether now is inside a rule's hours. The days are those on which the hours begin."""
    assert rule.end_time is not None
    today, yesterday = DAYS[now.weekday()], DAYS[now.weekday() - 1]
    clock = now.time()
    if rule.start_time < rule.end_time:
        return today in rule.days and rule.start_time <= clock < rule.end_time
    # The hours run past midnight.
    return (today in rule.days and clock >= rule.start_time) or (
        yesterday in rule.days and clock < rule.end_time
    )


def is_due(rule: Rule, last: datetime, now: datetime) -> bool:
    """Whether a rule's start time lies after `last` and not after `now`."""
    day = last.date()
    while day <= now.date():
        start = datetime.combine(day, rule.start_time)
        if DAYS[day.weekday()] in rule.days and last < start <= now:
            return True
        day += timedelta(days=1)
    return False
