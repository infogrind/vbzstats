"""Operating days, timetable years and DST nights."""

from __future__ import annotations

import datetime as dt

from pipeline.config import TZ


def yesterday(now: dt.datetime | None = None) -> dt.date:
    """The most recent complete operating day, in Zurich time."""
    now = now or dt.datetime.now(TZ)
    return now.astimezone(TZ).date() - dt.timedelta(days=1)


def date_range(start: dt.date, end: dt.date) -> list[dt.date]:
    if end < start:
        raise ValueError(f"end {end} is before start {start}")
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


def _second_saturday_of_december(year: int) -> dt.date:
    first = dt.date(year, 12, 1)
    first_sat = first + dt.timedelta(days=(5 - first.weekday()) % 7)
    return first_sat + dt.timedelta(days=7)


def timetable_year(day: dt.date) -> int:
    """Swiss timetable year (Fahrplanjahr) that a day belongs to.

    Timetable year Y runs from the Sunday after the second Saturday of December Y-1
    up to and including the second Saturday of December Y (e.g. FP2026: 2025-12-14 to 2026-12-12).
    """
    return day.year + 1 if day > _second_saturday_of_december(day.year) else day.year


def fall_back_date(year: int) -> dt.date:
    """The calendar date on which clocks go back (last Sunday of October, 03:00 -> 02:00)."""
    last = dt.date(year, 10, 31)
    return last - dt.timedelta(days=(last.weekday() + 1) % 7)


def spring_forward_date(year: int) -> dt.date:
    """The calendar date on which clocks go forward (last Sunday of March, 02:00 -> 03:00)."""
    last = dt.date(year, 3, 31)
    return last - dt.timedelta(days=(last.weekday() + 1) % 7)


def is_clock_change_night(day: dt.date) -> bool:
    """True if the night after this operating day has a clock change."""
    nxt = day + dt.timedelta(days=1)
    return nxt in (spring_forward_date(nxt.year), fall_back_date(nxt.year))
