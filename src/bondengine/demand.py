"""Price elasticity of demand from book-building data.

Model: constant-elasticity demand  Q(P) = A * P**e   (e < 0 for a normal good).
Fit:   ln Q = ln A + e * ln P  by ordinary least squares, so the slope IS the elasticity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

from .pricing import PricingContext


@dataclass(frozen=True)
class DemandFit:
    elasticity: float
    scale: float        # A
    r_squared: float
    n: int


def estimate_elasticity(points: Sequence[tuple]) -> DemandFit:
    """OLS fit on (price, quantity) order-book points; needs >= 3 distinct positive prices."""
    if len(points) < 3:
        raise ValueError("need at least 3 (price, quantity) points")
    if any(p <= 0 or q <= 0 for p, q in points):
        raise ValueError("prices and quantities must be positive")
    xs = [math.log(p) for p, _ in points]
    ys = [math.log(q) for _, q in points]
    n = len(points)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        raise ValueError("prices must not all be equal")
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    slope = sxy / sxx
    intercept = my - slope * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 if ss_tot == 0 else 1.0 - ss_res / ss_tot
    return DemandFit(slope, math.exp(intercept), r2, n)


def quantity_at_price(fit: DemandFit, price: float) -> float:
    if price <= 0:
        raise ValueError("price must be positive")
    return fit.scale * price**fit.elasticity


def arc_elasticity(p1: float, q1: float, p2: float, q2: float) -> float:
    """Midpoint (arc) elasticity between two observations."""
    if p1 == p2:
        raise ValueError("prices must differ")
    return ((q2 - q1) / ((q1 + q2) / 2.0)) / ((p2 - p1) / ((p1 + p2) / 2.0))


def classify(elasticity: float, tol: float = 1e-9) -> str:
    if abs(elasticity + 1.0) <= tol:
        return "unit-elastic"
    return "elastic" if elasticity < -1.0 else "inelastic"


def proceeds(fit: DemandFit, price: float) -> float:
    """Issuer proceeds per unit face  P * Q(P). Falls as price rises when demand is elastic."""
    return price * quantity_at_price(fit, price)


def clearing_price(fit: DemandFit, size: float) -> float:
    """Price at which demand equals the issue size."""
    if fit.elasticity >= 0:
        raise ValueError("demand curve must slope downward (elasticity < 0)")
    if size <= 0:
        raise ValueError("issue size must be positive")
    return (size / fit.scale) ** (1.0 / fit.elasticity)


def clearing_yield(ctx: PricingContext, fit: DemandFit, size: float) -> float:
    """Yield implied by the clean clearing price for a given bond/settlement."""
    return ctx.yield_from_clean(clearing_price(fit, size))
