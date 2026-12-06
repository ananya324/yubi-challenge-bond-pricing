"""Batch evaluation: one bond -> one Result; many bonds -> ordered list (optionally parallel)."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional

from .bond import Bond
from .pricing import PricingContext
from .risk import convexity, dv01, macaulay_duration, modified_duration
from .solver import SolverError


@dataclass(frozen=True)
class Result:
    bond_id: str
    clean: Optional[float] = None
    dirty: Optional[float] = None
    accrued: Optional[float] = None
    ytm: Optional[float] = None
    mac_dur: Optional[float] = None
    mod_dur: Optional[float] = None
    convexity: Optional[float] = None
    dv01: Optional[float] = None
    error: Optional[str] = None


# item = (bond, settle, kind, value); kind is "yield" or "clean_price"
Item = tuple


def evaluate(item: Item) -> Result:
    """Price one bond. Never raises: bad input becomes Result(error=...) so a batch survives."""
    bond, settle, kind, value = item
    try:
        ctx = PricingContext.build(bond, settle)
        if kind == "yield":
            y = float(value)
        elif kind == "clean_price":
            y = ctx.yield_from_clean(float(value))
        else:
            raise ValueError(f"unknown quote kind {kind!r}")
        dirty = ctx.dirty_price(y)
        return Result(
            bond_id=bond.bond_id,
            clean=dirty - ctx.accrued,
            dirty=dirty,
            accrued=ctx.accrued,
            ytm=y,
            mac_dur=macaulay_duration(ctx, y),
            mod_dur=modified_duration(ctx, y),
            convexity=convexity(ctx, y),
            dv01=dv01(ctx, y),
        )
    except (ValueError, SolverError, OverflowError, ZeroDivisionError) as exc:
        return Result(bond_id=getattr(bond, "bond_id", "?"), error=f"{type(exc).__name__}: {exc}")


def evaluate_many(items: Iterable[Item], workers: int = 1, chunksize: int = 512) -> list[Result]:
    """Results in input order. workers > 1 uses processes; output is identical either way."""
    items = list(items)
    if workers <= 1:
        return [evaluate(i) for i in items]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(evaluate, items, chunksize=chunksize))
