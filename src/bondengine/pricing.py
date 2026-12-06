"""Yield-based pricing: dirty/clean price, accrued interest, yield-to-maturity.

Street convention with a fractional first period:

    dirty(y) = sum_i  A_i * (1 + y/m) ** -(w + i)          i = 0 .. n-1

A_i = coupon_i (+ redemption at the end), m = compounding per year and
w = fraction of the current coupon period left until the next coupon.
clean = dirty - accrued.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .bond import Bond
from .cashflows import build_cashflows
from .daycount import elapsed_fraction, year_fraction
from .solver import SolverError, safeguarded_newton

_Y_LO = -0.5   # lowest yield considered (-50%)
_Y_HI_CAP = 100.0


@dataclass(frozen=True)
class PricingContext:
    """Everything needed to price one bond on one settlement date, built once and reused."""

    bond_id: str
    settle: date
    amounts: tuple
    exponents: tuple
    accrued: float
    m: int

    @classmethod
    def build(cls, bond: Bond, settle: date) -> "PricingContext":
        if settle < bond.issue_date:
            raise ValueError(f"{bond.bond_id}: settlement {settle} is before issue {bond.issue_date}")
        if settle >= bond.maturity_date:
            raise ValueError(f"{bond.bond_id}: settlement {settle} is on/after maturity")
        m = bond.compounding
        flows = [cf for cf in build_cashflows(bond) if cf.accrual_end > settle]

        if bond.frequency == 0:
            t = year_fraction(bond.day_count, settle, bond.maturity_date)
            return cls(bond.bond_id, settle, (flows[0].principal,), (m * t,), 0.0, m)

        first = flows[0]
        w = 1.0 - elapsed_fraction(bond.day_count, first.ref_start, first.ref_end, settle)
        accrued = first.coupon * elapsed_fraction(
            bond.day_count, first.accrual_start, first.accrual_end, settle
        )
        amounts = tuple(cf.amount for cf in flows)
        exponents = tuple(w + i for i in range(len(flows)))
        return cls(bond.bond_id, settle, amounts, exponents, accrued, m)

    # --- price as a function of yield -------------------------------------------------
    def dirty_price(self, y: float) -> float:
        if y <= -self.m:
            raise ValueError("yield must be greater than -m (compounding periods per year)")
        v = 1.0 / (1.0 + y / self.m)
        return sum(a * v**e for a, e in zip(self.amounts, self.exponents))

    def clean_price(self, y: float) -> float:
        return self.dirty_price(y) - self.accrued

    def dirty_price_slope(self, y: float) -> float:
        """d(dirty)/dy, analytic."""
        v = 1.0 / (1.0 + y / self.m)
        return -sum(a * (e / self.m) * v ** (e + 1.0) for a, e in zip(self.amounts, self.exponents))

    # --- yield as a function of price ------------------------------------------------
    def yield_from_dirty(self, dirty: float) -> float:
        if not dirty > 0:
            raise ValueError("price must be positive")

        def f(y: float) -> float:
            return self.dirty_price(y) - dirty

        hi = 1.0
        while f(hi) > 0:
            hi *= 2.0
            if hi > _Y_HI_CAP:
                raise SolverError("price too low: yield above 10,000%")
        if f(_Y_LO) < 0:
            raise SolverError("price too high: implies yield below -50%")
        guess = min(max(self._rough_guess(dirty), _Y_LO), hi)
        return safeguarded_newton(f, self.dirty_price_slope, _Y_LO, hi, guess)

    def yield_from_clean(self, clean: float) -> float:
        return self.yield_from_dirty(clean + self.accrued)

    def _rough_guess(self, dirty: float) -> float:
        total = sum(self.amounts)
        t = max(self.exponents[-1] / self.m, 1e-6)
        return (total / dirty) ** (1.0 / t) - 1.0


def round_half_up(x: float, dp: int) -> float:
    """Decimal ROUND_HALF_UP (market convention), not Python's banker's rounding."""
    q = Decimal(1).scaleb(-dp)
    return float(Decimal(repr(x)).quantize(q, rounding=ROUND_HALF_UP))
