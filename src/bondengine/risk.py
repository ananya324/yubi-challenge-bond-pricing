"""Analytic interest-rate risk measures (per 100 face, yield-based)."""

from __future__ import annotations

from .pricing import PricingContext


def macaulay_duration(ctx: PricingContext, y: float) -> float:
    """PV-weighted average time of cash flows, in years."""
    v = 1.0 / (1.0 + y / ctx.m)
    num = sum(a * (e / ctx.m) * v**e for a, e in zip(ctx.amounts, ctx.exponents))
    return num / ctx.dirty_price(y)


def modified_duration(ctx: PricingContext, y: float) -> float:
    """-(1/P) dP/dy: relative price change per unit change in yield."""
    return macaulay_duration(ctx, y) / (1.0 + y / ctx.m)


def convexity(ctx: PricingContext, y: float) -> float:
    """(1/P) d2P/dy2."""
    v = 1.0 / (1.0 + y / ctx.m)
    num = sum(
        a * e * (e + 1.0) / (ctx.m**2) * v ** (e + 2.0)
        for a, e in zip(ctx.amounts, ctx.exponents)
    )
    return num / ctx.dirty_price(y)


def dv01(ctx: PricingContext, y: float) -> float:
    """Price change (per 100 face) for a 1 basis-point rise in yield."""
    return modified_duration(ctx, y) * ctx.dirty_price(y) * 1e-4
