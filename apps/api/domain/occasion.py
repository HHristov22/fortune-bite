"""Shared calendar and contribution rules for the table and its banitsa."""

from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from domain.errors import ErrorKind, fail

SOFIA = ZoneInfo("Europe/Sofia")
AudioMode = Literal["required", "text_only"]
WriterMode = Literal["review", "all"]


def default_last_day() -> date:
    return datetime.now(SOFIA).date() + timedelta(days=7)


def initial_deadline(day: date, now: datetime) -> datetime:
    deadline = end_of_day(day)
    if deadline <= now:
        fail(ErrorKind.INVALID_INPUT, "invalid_end", "Избери днешна или бъдеща дата.")
    return deadline


def end_of_day(day: date) -> datetime:
    # Construct the next civil midnight, even for 23- and 25-hour days.
    if not 2 <= day.year <= 9998:
        fail(ErrorKind.INVALID_INPUT, "invalid_dates", "Избери валидна година.")
    return datetime.combine(day + timedelta(days=1), time.min, SOFIA)
