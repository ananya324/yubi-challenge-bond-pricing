"""JSON market-data loader (term sheets, quotes, curve, order book)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .bdc import BusinessDayConvention, Calendar
from .bond import Bond
from .curve import ZeroCurve
from .daycount import DayCount


def load_market(path: str | Path) -> dict:
    raw = json.loads(Path(path).read_text())
    calendar = Calendar(frozenset(date.fromisoformat(d) for d in raw.get("holidays", [])))

    items = []
    for b in raw["bonds"]:
        bond = Bond(
            bond_id=b["id"],
            issue_date=date.fromisoformat(b["issue_date"]),
            maturity_date=date.fromisoformat(b["maturity_date"]),
            coupon_rate=float(b["coupon_rate"]),
            frequency=int(b["frequency"]),
            day_count=DayCount(b["day_count"]),
            face=float(b.get("face", 100.0)),
            redemption=float(b.get("redemption", 100.0)),
            bdc=BusinessDayConvention(b.get("bdc", "FOLLOWING")),
            calendar=calendar,
            eom=bool(b.get("eom", False)),
        )
        kind, value = next(iter(b["quote"].items()))
        items.append((bond, kind, float(value)))

    curve = None
    if "curve" in raw:
        pillars = raw["curve"]
        curve = ZeroCurve(tuple(p[0] for p in pillars), tuple(p[1] for p in pillars))

    return {
        "valuation_date": date.fromisoformat(raw["valuation_date"]),
        "items": items,
        "curve": curve,
        "orderbook": raw.get("orderbook"),
    }
