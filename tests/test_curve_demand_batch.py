import math
from datetime import date

import pytest

from bondengine import Bond, DayCount
from bondengine.batch import Result, evaluate, evaluate_many
from bondengine.curve import ZeroCurve, curve_clean_price, curve_dirty_price, z_spread_from_clean
from bondengine.demand import (
    arc_elasticity, classify, clearing_price, clearing_yield, estimate_elasticity, proceeds, quantity_at_price,
)
from bondengine.pricing import PricingContext

from helpers import make_bond

SETTLE = date(2026, 12, 7)


# ---------------- curve ----------------
def test_curve_interpolation_and_extrapolation():
    c = ZeroCurve((1.0, 3.0), (0.05, 0.07))
    assert c.rate(0.1) == 0.05 and c.rate(10) == 0.07
    assert c.rate(2.0) == pytest.approx(0.06)
    assert c.discount(2.0) == pytest.approx(math.exp(-0.12))


@pytest.mark.parametrize("bad", [((), ()), ((1, 1), (0.1, 0.1)), ((0, 1), (0.1, 0.1)), ((1, 2), (0.1,))])
def test_invalid_curves_rejected(bad):
    with pytest.raises(ValueError):
        ZeroCurve(*bad)


def test_zero_coupon_on_flat_curve_matches_exponential():
    z = Bond("Z", date(2025, 12, 1), date(2030, 12, 1), 0.0, frequency=0, day_count=DayCount.ACT_365F)
    c = ZeroCurve((1.0, 10.0), (0.06, 0.06))
    pay = z.calendar.adjust(z.maturity_date, z.bdc)
    t = (pay - SETTLE).days / 365
    assert curve_dirty_price(z, SETTLE, c) == pytest.approx(100 * math.exp(-0.06 * t))


def test_z_spread_round_trip_and_ordering():
    b = make_bond(issue=date(2025, 6, 15), maturity=date(2031, 6, 15), coupon=0.08, freq=2)
    c = ZeroCurve((0.5, 2, 5, 10), (0.055, 0.06, 0.065, 0.07))
    for s in (-0.01, 0.0, 0.004, 0.025):
        clean = curve_clean_price(b, SETTLE, c, s)
        assert z_spread_from_clean(b, SETTLE, c, clean) == pytest.approx(s, abs=1e-10)
    assert curve_clean_price(b, SETTLE, c, 0.01) < curve_clean_price(b, SETTLE, c, 0.0)


# ---------------- demand / elasticity ----------------
def test_exact_power_law_recovers_elasticity():
    pts = [(p, 500 * (p / 100) ** -6.0) for p in (97, 98.5, 100, 101, 103)]
    fit = estimate_elasticity(pts)
    assert fit.elasticity == pytest.approx(-6.0, abs=1e-9)
    assert fit.r_squared == pytest.approx(1.0)
    assert quantity_at_price(fit, 100) == pytest.approx(500)
    assert classify(fit.elasticity) == "elastic"


def test_clearing_price_equates_demand_to_size():
    fit = estimate_elasticity([(p, 800 * (p / 100) ** -4.0) for p in (95, 98, 100, 102)])
    px = clearing_price(fit, 650)
    assert quantity_at_price(fit, px) == pytest.approx(650)
    assert px > 100  # smaller issue than demand-at-par -> clears above par


def test_clearing_yield_is_consistent_with_price():
    b = make_bond(issue=date(2024, 3, 31), maturity=date(2029, 3, 31), coupon=0.0925, freq=1, dc=DayCount.ACT_365F)
    ctx = PricingContext.build(b, SETTLE)
    fit = estimate_elasticity([(p, 500 * (p / 100) ** -5.0) for p in (98, 99, 100, 101, 102)])
    y = clearing_yield(ctx, fit, 450)
    assert ctx.clean_price(y) == pytest.approx(clearing_price(fit, 450))


def test_elastic_demand_proceeds_fall_when_price_rises():
    fit = estimate_elasticity([(p, 500 * (p / 100) ** -3.0) for p in (98, 100, 102)])
    assert proceeds(fit, 102) < proceeds(fit, 98)
    inel = estimate_elasticity([(p, 500 * (p / 100) ** -0.5) for p in (98, 100, 102)])
    assert classify(inel.elasticity) == "inelastic"
    assert proceeds(inel, 102) > proceeds(inel, 98)


def test_arc_elasticity_sign_and_value():
    e = arc_elasticity(100, 500, 102, 470)
    assert e < 0
    assert e == pytest.approx(((470 - 500) / 485) / ((2) / 101))


@pytest.mark.parametrize(
    "pts",
    [[(100, 1), (101, 2)], [(100, 1), (100, 2), (100, 3)], [(100, 1), (-1, 2), (101, 3)], [(100, 0), (101, 2), (102, 3)]],
)
def test_bad_orderbooks_rejected(pts):
    with pytest.raises(ValueError):
        estimate_elasticity(pts)


def test_upward_sloping_demand_cannot_clear():
    fit = estimate_elasticity([(98, 400), (100, 500), (102, 600)])
    assert fit.elasticity > 0
    with pytest.raises(ValueError):
        clearing_price(fit, 450)


# ---------------- batch ----------------
def _items():
    ok = make_bond(issue=date(2024, 1, 15), maturity=date(2034, 1, 15), coupon=0.07, bond_id="OK")
    matured = make_bond(issue=date(2015, 1, 15), maturity=date(2025, 1, 15), coupon=0.07, bond_id="MATURED")
    return [
        (ok, SETTLE, "yield", 0.07),
        (matured, SETTLE, "yield", 0.07),
        (ok, SETTLE, "clean_price", -3.0),
        (ok, SETTLE, "clean_price", 1e9),
        (ok, SETTLE, "bogus", 1.0),
        (ok, SETTLE, "clean_price", 101.5),
    ]


def test_bad_items_do_not_abort_batch_and_order_is_preserved():
    res = evaluate_many(_items())
    assert [r.bond_id for r in res] == ["OK", "MATURED", "OK", "OK", "OK", "OK"]
    assert [r.error is None for r in res] == [True, False, False, False, False, True]
    assert all(isinstance(r, Result) for r in res)


def test_parallel_is_bit_identical_to_serial():
    items = _items() * 40
    assert evaluate_many(items, workers=1) == evaluate_many(items, workers=2, chunksize=7)


def test_evaluate_is_deterministic():
    item = _items()[5]
    assert evaluate(item) == evaluate(item)
