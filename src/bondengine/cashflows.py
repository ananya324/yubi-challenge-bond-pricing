"""Cash-flow generation: turns a term sheet into dated coupon / principal amounts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from .bond import Bond
from .schedule import unadjusted_dates


@dataclass(frozen=True)
class CashFlow:
    pay_date: date        # business-day adjusted payment date
    accrual_start: date   # unadjusted; equals issue date for a short first coupon
    accrual_end: date     # unadjusted period end
    ref_start: date       # start of the *regular* reference period (== accrual_start unless stub)
    ref_end: date
    coupon: float
    principal: float

    @property
    def amount(self) -> float:
        return self.coupon + self.principal


@lru_cache(maxsize=1 << 16)
def build_cashflows(bond: Bond) -> tuple[CashFlow, ...]:
    """Immutable, cached cash-flow table for a bond (pure function of the term sheet)."""
    adjust = bond.calendar.adjust
    if bond.frequency == 0:
        return (
            CashFlow(
                pay_date=adjust(bond.maturity_date, bond.bdc),
                accrual_start=bond.issue_date,
                accrual_end=bond.maturity_date,
                ref_start=bond.issue_date,
                ref_end=bond.maturity_date,
                coupon=0.0,
                principal=bond.redemption,
            ),
        )

    dates = unadjusted_dates(bond.issue_date, bond.maturity_date, bond.frequency, bond.eom)
    regular_coupon = bond.face * bond.coupon_rate / bond.frequency
    flows = []
    last = len(dates) - 1
    for i in range(1, len(dates)):
        ref_start, end = dates[i - 1], dates[i]
        acc_start = max(ref_start, bond.issue_date)
        # Short first coupon: pro-rate by actual days (ratio is exactly 1.0 for regular periods).
        coupon = regular_coupon * ((end - acc_start).days / (end - ref_start).days)
        flows.append(
            CashFlow(
                pay_date=adjust(end, bond.bdc),
                accrual_start=acc_start,
                accrual_end=end,
                ref_start=ref_start,
                ref_end=end,
                coupon=coupon,
                principal=bond.redemption if i == last else 0.0,
            )
        )
    return tuple(flows)
