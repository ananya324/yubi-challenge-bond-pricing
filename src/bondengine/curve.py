"""Market data: zero-rate curve and z-spread pricing."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

from .bond import Bond
from .cashflows import build_cashflows
from .daycount import DayCount, elapsed_fraction, year_fraction
from .solver import safeguarded_newton


@dataclass(frozen=True)
class ZeroCurve:
    """Continuously-compounded zero rates at pillar maturities (years).

    Linear interpolation in the zero rate; flat extrapolation outside the pillars.
    """

    tenors: tuple
    rates: tuple

    def __post_init__(self) -> None:
        if not self.tenors or len(self.tenors) != len(self.rates):
            raise ValueError("curve needs equal, non-empty tenor and rate lists")
        if any(t <= 0 for t in self.tenors):
            raise ValueError("curve tenors must be positive")
        if any(b <= a for a, b in zip(self.tenors, self.tenors[1:])):
            raise ValueError("curve tenors must be strictly increasing")

    def rate(self, t: float) -> float:
        ts, rs = self.tenors, self.rates
        if t <= ts[0]:
            return rs[0]
        if t >= ts[-1]:
            return rs[-1]
        for i in range(1, len(ts)):
            if t <= ts[i]:
                w = (t - ts[i - 1]) / (ts[i] - ts[i - 1])
                return rs[i - 1] + w * (rs[i] - rs[i - 1])
        return rs[-1]  # unreachable

    def discount(self, t: float, spread: float = 0.0) -> float:
        return math.exp(-(self.rate(t) + spread) * t)


def _curve_flows(bond: Bond, settle: date):
    """(times in years, amounts, accrued) for flows after settlement."""
    if settle < bond.issue_date or settle >= bond.maturity_date:
        raise ValueError(f"{bond.bond_id}: settlement {settle} outside bond life")
    flows = [cf for cf in build_cashflows(bond) if cf.accrual_end > settle]
    times = tuple(year_fraction(DayCount.ACT_365F, settle, cf.pay_date) for cf in flows)
    amounts = tuple(cf.amount for cf in flows)
    accrued = 0.0
    if bond.frequency > 0:
        f0 = flows[0]
        accrued = f0.coupon * elapsed_fraction(
            bond.day_count, f0.accrual_start, f0.accrual_end, settle
        )
    return times, amounts, accrued


def curve_dirty_price(bond: Bond, settle: date, curve: ZeroCurve, z_spread: float = 0.0) -> float:
    times, amounts, _ = _curve_flows(bond, settle)
    return sum(a * curve.discount(t, z_spread) for a, t in zip(amounts, times))


def curve_clean_price(bond: Bond, settle: date, curve: ZeroCurve, z_spread: float = 0.0) -> float:
    _, _, accrued = _curve_flows(bond, settle)
    return curve_dirty_price(bond, settle, curve, z_spread) - accrued


def z_spread_from_clean(bond: Bond, settle: date, curve: ZeroCurve, clean: float) -> float:
    """Constant spread s (continuous) such that discounting at curve + s reproduces `clean`."""
    times, amounts, accrued = _curve_flows(bond, settle)
    target = clean + accrued

    def f(s: float) -> float:
        return sum(a * curve.discount(t, s) for a, t in zip(amounts, times)) - target

    def df(s: float) -> float:
        return -sum(a * t * curve.discount(t, s) for a, t in zip(amounts, times))

    return safeguarded_newton(f, df, -0.5, 5.0, 0.0)
