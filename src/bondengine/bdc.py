"""Business-day calendar and adjustment conventions."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum


class BusinessDayConvention(str, Enum):
    NONE = "NONE"
    FOLLOWING = "FOLLOWING"
    MODIFIED_FOLLOWING = "MODIFIED_FOLLOWING"
    PRECEDING = "PRECEDING"


@dataclass(frozen=True)
class Calendar:
    """Saturday/Sunday weekend plus an explicit set of holidays."""

    holidays: frozenset = field(default_factory=frozenset)

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def _roll(self, d: date, step: int) -> date:
        while not self.is_business_day(d):
            d += timedelta(days=step)
        return d

    def adjust(self, d: date, convention: BusinessDayConvention) -> date:
        if convention is BusinessDayConvention.NONE:
            return d
        if convention is BusinessDayConvention.FOLLOWING:
            return self._roll(d, 1)
        if convention is BusinessDayConvention.PRECEDING:
            return self._roll(d, -1)
        if convention is BusinessDayConvention.MODIFIED_FOLLOWING:
            rolled = self._roll(d, 1)
            if rolled.month != d.month:  # never cross a month boundary
                rolled = self._roll(d, -1)
            return rolled
        raise ValueError(f"unsupported convention {convention}")
