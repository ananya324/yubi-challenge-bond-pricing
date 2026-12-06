"""Term-sheet definition of a fixed-rate (or zero-coupon) bullet bond."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .bdc import BusinessDayConvention, Calendar
from .daycount import DayCount

VALID_FREQUENCIES = (0, 1, 2, 4, 12)  # 0 = zero-coupon


@dataclass(frozen=True)
class Bond:
    bond_id: str
    issue_date: date
    maturity_date: date
    coupon_rate: float                      # annual, decimal (0.0725 = 7.25%)
    frequency: int = 2                      # coupons per year; 0 = zero-coupon
    day_count: DayCount = DayCount.THIRTY_360
    face: float = 100.0
    redemption: float = 100.0               # paid at maturity per `face`
    bdc: BusinessDayConvention = BusinessDayConvention.FOLLOWING
    calendar: Calendar = field(default_factory=Calendar)
    eom: bool = False                       # end-of-month rule for the schedule

    def __post_init__(self) -> None:
        if self.frequency not in VALID_FREQUENCIES:
            raise ValueError(f"{self.bond_id}: frequency must be one of {VALID_FREQUENCIES}")
        if self.maturity_date <= self.issue_date:
            raise ValueError(f"{self.bond_id}: maturity must be after issue date")
        if self.coupon_rate < 0:
            raise ValueError(f"{self.bond_id}: coupon rate cannot be negative")
        if self.frequency == 0 and self.coupon_rate != 0:
            raise ValueError(f"{self.bond_id}: zero-coupon bond must have coupon_rate 0")
        if self.face <= 0 or self.redemption <= 0:
            raise ValueError(f"{self.bond_id}: face and redemption must be positive")

    @property
    def compounding(self) -> int:
        """Compounding periods per year used by the yield convention.

        Coupon bonds compound at their coupon frequency (street convention);
        zero-coupon bonds use semi-annual compounding.
        """
        return self.frequency if self.frequency > 0 else 2
