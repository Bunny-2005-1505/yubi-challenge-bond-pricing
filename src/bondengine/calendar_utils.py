"""Business-day calendar, date rolling, month arithmetic."""
from __future__ import annotations
import calendar
from datetime import date, timedelta
from typing import Iterable


def add_months(d: date, n: int, eom: bool = False) -> date:
    y, m = divmod(d.year * 12 + (d.month - 1) + n, 12)
    m += 1
    last = calendar.monthrange(y, m)[1]
    if eom and d.day == calendar.monthrange(d.year, d.month)[1]:
        return date(y, m, last)
    return date(y, m, min(d.day, last))


class Calendar:
    """Weekends + explicit holiday set. Holidays are market data supplied by the caller."""

    def __init__(self, holidays: Iterable[date] = ()):
        self.holidays = frozenset(holidays)

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def adjust(self, d: date, bdc: str) -> date:
        if bdc == "NONE" or self.is_business_day(d):
            return d
        if bdc == "FOLLOWING":
            while not self.is_business_day(d):
                d += timedelta(days=1)
            return d
        if bdc == "PRECEDING":
            while not self.is_business_day(d):
                d -= timedelta(days=1)
            return d
        if bdc == "MODIFIED_FOLLOWING":
            f = self.adjust(d, "FOLLOWING")
            return f if f.month == d.month else self.adjust(d, "PRECEDING")
        raise ValueError(f"unknown business-day convention: {bdc}")

    def add_business_days(self, d: date, n: int) -> date:
        step = 1 if n >= 0 else -1
        left = abs(n)
        while left:
            d += timedelta(days=step)
            if self.is_business_day(d):
                left -= 1
        return d
