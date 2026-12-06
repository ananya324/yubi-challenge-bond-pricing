"""Day-count conventions.

Two public functions:
  year_fraction(dc, d1, d2)            -> accrual length in years
  elapsed_fraction(dc, start, end, d)  -> share of the period [start, end] already elapsed at d
"""

from __future__ import annotations

from datetime import date
from enum import Enum


class DayCount(str, Enum):
    ACT_365F = "ACT/365F"
    ACT_360 = "ACT/360"
    THIRTY_360 = "30/360"          # US / NASD bond basis
    THIRTY_E_360 = "30E/360"       # Eurobond basis
    ACT_ACT_ISDA = "ACT/ACT ISDA"
    ACT_ACT_ICMA = "ACT/ACT ICMA"  # needs a reference period; see elapsed_fraction


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _days_30_360(d1: date, d2: date, european: bool) -> int:
    dd1, dd2 = d1.day, d2.day
    if european:
        dd1 = min(dd1, 30)
        dd2 = min(dd2, 30)
    else:
        if dd1 == 31:
            dd1 = 30
        if dd2 == 31 and dd1 == 30:
            dd2 = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (dd2 - dd1)


def _act_act_isda(d1: date, d2: date) -> float:
    if d1.year == d2.year:
        return (d2 - d1).days / (366 if _is_leap(d1.year) else 365)
    first = (date(d1.year + 1, 1, 1) - d1).days / (366 if _is_leap(d1.year) else 365)
    last = (d2 - date(d2.year, 1, 1)).days / (366 if _is_leap(d2.year) else 365)
    return first + (d2.year - d1.year - 1) + last


def year_fraction(dc: DayCount, d1: date, d2: date) -> float:
    """Year fraction from d1 to d2 (d2 >= d1).

    ACT/ACT ICMA has no meaning without a reference period, so here it falls back to
    ACT/ACT ISDA (only used for zero-coupon bonds and discount-curve times).
    """
    if d2 < d1:
        raise ValueError(f"end date {d2} is before start date {d1}")
    if dc is DayCount.ACT_365F:
        return (d2 - d1).days / 365.0
    if dc is DayCount.ACT_360:
        return (d2 - d1).days / 360.0
    if dc is DayCount.THIRTY_360:
        return _days_30_360(d1, d2, european=False) / 360.0
    if dc is DayCount.THIRTY_E_360:
        return _days_30_360(d1, d2, european=True) / 360.0
    if dc in (DayCount.ACT_ACT_ISDA, DayCount.ACT_ACT_ICMA):
        return _act_act_isda(d1, d2)
    raise ValueError(f"unsupported day count {dc}")


def elapsed_fraction(dc: DayCount, start: date, end: date, d: date) -> float:
    """Fraction of the period [start, end] that has elapsed at date d (0 <= result <= 1).

    This is the quantity a bond desk calls "accrued fraction" (for accrued interest)
    and "1 - w" (for the first discount exponent).
    """
    if end <= start:
        raise ValueError("period end must be after period start")
    if d < start or d > end:
        raise ValueError(f"{d} is outside period [{start}, {end}]")
    if dc in (DayCount.ACT_365F, DayCount.ACT_360, DayCount.ACT_ACT_ICMA):
        # Ratio of actual days: the denominators cancel (ICMA is *defined* this way).
        return (d - start).days / (end - start).days
    if dc is DayCount.THIRTY_360:
        return _days_30_360(start, d, False) / _days_30_360(start, end, False)
    if dc is DayCount.THIRTY_E_360:
        return _days_30_360(start, d, True) / _days_30_360(start, end, True)
    if dc is DayCount.ACT_ACT_ISDA:
        return _act_act_isda(start, d) / _act_act_isda(start, end)
    raise ValueError(f"unsupported day count {dc}")
