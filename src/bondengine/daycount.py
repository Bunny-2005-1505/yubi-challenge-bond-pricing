"""Day-count conventions. Integer-day arithmetic; one float division at the end."""
from __future__ import annotations
import calendar
from datetime import date

CONVENTIONS = ("ACT/360", "ACT/365F", "30/360", "30E/360", "ACT/ACT ISDA", "ACT/ACT ICMA")


def _last_feb(d: date) -> bool:
    return d.month == 2 and d.day == calendar.monthrange(d.year, 2)[1]


def _d360(y1, m1, d1, y2, m2, d2) -> int:
    return 360 * (y2 - y1) + 30 * (m2 - m1) + (d2 - d1)


def days_30_360_us(a: date, b: date) -> int:
    """US (NASD / Bond Basis) 30/360 including end-of-February rules."""
    d1, d2 = a.day, b.day
    if _last_feb(a) and _last_feb(b):
        d2 = 30
    if _last_feb(a):
        d1 = 30
    if d2 == 31 and d1 >= 30:
        d2 = 30
    if d1 == 31:
        d1 = 30
    return _d360(a.year, a.month, d1, b.year, b.month, d2)


def days_30e_360(a: date, b: date) -> int:
    return _d360(a.year, a.month, min(a.day, 30), b.year, b.month, min(b.day, 30))


def year_fraction(conv: str, a: date, b: date) -> float:
    """Year fraction a->b. ACT/ACT ICMA needs a reference period, so it is handled
    in schedule/pricing; here it falls back to ACT/365F (display only)."""
    if conv == "ACT/360":
        return (b - a).days / 360.0
    if conv in ("ACT/365F", "ACT/ACT ICMA"):
        return (b - a).days / 365.0
    if conv == "30/360":
        return days_30_360_us(a, b) / 360.0
    if conv == "30E/360":
        return days_30e_360(a, b) / 360.0
    if conv == "ACT/ACT ISDA":
        if a == b:
            return 0.0
        sign = 1.0
        if a > b:
            a, b, sign = b, a, -1.0
        ya = 366.0 if calendar.isleap(a.year) else 365.0
        yb = 366.0 if calendar.isleap(b.year) else 365.0
        if a.year == b.year:
            return sign * (b - a).days / ya
        first = (date(a.year + 1, 1, 1) - a).days / ya
        last = (b - date(b.year, 1, 1)).days / yb
        return sign * (first + (b.year - a.year - 1) + last)
    raise ValueError(f"unknown day-count convention: {conv}")
