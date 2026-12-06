"""Coupon schedule generation (backward from maturity)."""

from __future__ import annotations

import calendar as _stdcal
from datetime import date


def _month_end(d: date) -> bool:
    return d.day == _stdcal.monthrange(d.year, d.month)[1]


def add_months(d: date, n: int, eom: bool = False) -> date:
    """d shifted by n months; day is clamped to the target month's length.

    With eom=True and d on the last day of its month, the result is also a month-end.
    """
    total = d.year * 12 + (d.month - 1) + n
    year, month0 = divmod(total, 12)
    month = month0 + 1
    last = _stdcal.monthrange(year, month)[1]
    day = last if (eom and _month_end(d)) else min(d.day, last)
    return date(year, month, day)


def unadjusted_dates(issue: date, maturity: date, frequency: int, eom: bool = False) -> list[date]:
    """Ascending unadjusted period boundaries.

    Dates are generated *from maturity* (never iteratively from the previous date) so a
    31st never drifts to the 30th. The list ends at maturity and starts at the first
    generated date on or before `issue` (a date before `issue` means a short first coupon).
    """
    if frequency <= 0:
        raise ValueError("frequency must be positive for a coupon schedule")
    step = 12 // frequency
    dates = [maturity]
    k = 0
    while True:
        k += 1
        d = add_months(maturity, -k * step, eom)
        dates.append(d)
        if d <= issue:
            break
    dates.reverse()
    return dates
