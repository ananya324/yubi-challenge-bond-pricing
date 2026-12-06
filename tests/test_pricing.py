import random
from datetime import date, timedelta

import pytest

from bondengine import Bond, DayCount
from bondengine.cashflows import build_cashflows
from bondengine.pricing import PricingContext, round_half_up
from bondengine.risk import convexity, dv01, macaulay_duration, modified_duration
from bondengine.solver import SolverError

from helpers import make_bond

ALL_DC = list(DayCount)
SETTLE = date(2026, 12, 7)


def test_textbook_anchor_10y_5pct_at_4pct_is_108_1757():
    # Independent closed form: 2.5*(1-1.02^-20)/0.02 + 100*1.02^-20
    b = make_bond(coupon=0.05, freq=2)
    ctx = PricingContext.build(b, b.issue_date)
    assert ctx.clean_price(0.04) == pytest.approx(108.1757, abs=1e-4)
    assert ctx.accrued == 0.0


@pytest.mark.parametrize("dc", ALL_DC)
@pytest.mark.parametrize("freq", [1, 2, 4, 12])
def test_par_bond_prices_at_100_on_every_coupon_date(dc, freq):
    b = make_bond(issue=date(2024, 5, 31), maturity=date(2034, 5, 31), coupon=0.0725, freq=freq, dc=dc, eom=True)
    for cf in build_cashflows(b)[:-1]:
        ctx = PricingContext.build(b, cf.accrual_end)
        assert ctx.accrued == pytest.approx(0.0, abs=1e-12)
        assert ctx.clean_price(0.0725) == pytest.approx(100.0, abs=1e-9)


def test_dirty_equals_clean_plus_accrued_and_accrued_bounds():
    b = make_bond(coupon=0.08, freq=2, dc=DayCount.ACT_ACT_ICMA)
    start = date(2026, 1, 16)
    d = start
    while d < date(2026, 7, 15):
        ctx = PricingContext.build(b, d)
        assert 0 <= ctx.accrued < 4.0
        assert ctx.dirty_price(0.07) == pytest.approx(ctx.clean_price(0.07) + ctx.accrued)
        d += timedelta(days=9)
    # one day before the coupon, nearly the whole coupon has accrued
    ctx = PricingContext.build(b, date(2026, 7, 14))
    assert ctx.accrued == pytest.approx(4.0 * 180 / 181)  # 180 of the 181 days have elapsed


def test_accrued_exact_30_360_example():
    b = make_bond(coupon=0.071, freq=2, dc=DayCount.THIRTY_360, issue=date(2026, 4, 8), maturity=date(2036, 4, 8))
    ctx = PricingContext.build(b, date(2026, 12, 7))
    assert ctx.accrued == pytest.approx(3.55 * 59 / 180)


def test_price_strictly_decreasing_and_convex_in_yield():
    b = make_bond(coupon=0.07, freq=4, dc=DayCount.ACT_365F)
    ctx = PricingContext.build(b, SETTLE if b.issue_date <= SETTLE else b.issue_date)
    ys = [-0.02 + 0.005 * k for k in range(60)]
    p = [ctx.dirty_price(y) for y in ys]
    assert all(a > c for a, c in zip(p, p[1:]))
    assert all(p[i - 1] + p[i + 1] - 2 * p[i] > 0 for i in range(1, len(p) - 1))


def test_zero_coupon_closed_form():
    z = Bond("Z", date(2025, 12, 1), date(2030, 12, 1), 0.0, frequency=0, day_count=DayCount.ACT_365F)
    ctx = PricingContext.build(z, SETTLE)
    t = (date(2030, 12, 1) - SETTLE).days / 365
    assert ctx.clean_price(0.0925) == pytest.approx(100 / (1 + 0.0925 / 2) ** (2 * t))
    assert ctx.accrued == 0.0


def test_yield_round_trip_random_book():
    rng = random.Random(11)
    worst = 0.0
    for i in range(300):
        freq = rng.choice([1, 2, 4, 12])
        issue = SETTLE - timedelta(days=rng.randint(0, 2500))
        maturity = issue + timedelta(days=365 * rng.randint(2, 25) + 30)
        if maturity <= SETTLE + timedelta(days=20):
            continue
        b = make_bond(issue=issue, maturity=maturity, coupon=rng.uniform(0.0, 0.14), freq=freq,
                      dc=rng.choice(ALL_DC), bond_id=f"R{i}")
        ctx = PricingContext.build(b, SETTLE)
        y = rng.uniform(-0.01, 0.30)
        back = ctx.yield_from_clean(ctx.clean_price(y))
        worst = max(worst, abs(back - y))
    assert worst < 1e-10


@pytest.mark.parametrize("y", [-0.01, 0.0, 0.03, 0.0725, 0.15, 0.40])
@pytest.mark.parametrize("freq", [1, 2, 12])
def test_analytic_risk_matches_finite_differences(y, freq):
    b = make_bond(coupon=0.0725, freq=freq, dc=DayCount.ACT_ACT_ICMA, issue=date(2024, 3, 3), maturity=date(2034, 3, 3))
    ctx = PricingContext.build(b, SETTLE)
    h = 1e-5
    p, up, dn = ctx.dirty_price(y), ctx.dirty_price(y + h), ctx.dirty_price(y - h)
    assert modified_duration(ctx, y) == pytest.approx(-(up - dn) / (2 * h) / p, rel=1e-6)
    assert convexity(ctx, y) == pytest.approx((up + dn - 2 * p) / h**2 / p, rel=1e-4)
    assert dv01(ctx, y) == pytest.approx(-(up - dn) / (2 * h) * 1e-4, rel=1e-6)
    # Definition check, valid for any sign of y: ModDur = MacDur / (1 + y/m)
    assert modified_duration(ctx, y) == pytest.approx(macaulay_duration(ctx, y) / (1 + y / ctx.m))
    assert modified_duration(ctx, y) > 0


def test_zero_coupon_macaulay_equals_time_to_maturity():
    z = Bond("Z", date(2025, 12, 1), date(2030, 12, 1), 0.0, frequency=0, day_count=DayCount.ACT_365F)
    ctx = PricingContext.build(z, SETTLE)
    t = (date(2030, 12, 1) - SETTLE).days / 365
    assert macaulay_duration(ctx, 0.09) == pytest.approx(t)


def test_short_first_coupon_prices_consistently():
    b = make_bond(issue=date(2026, 2, 20), maturity=date(2029, 7, 15), coupon=0.08, freq=2, dc=DayCount.ACT_ACT_ICMA)
    ctx = PricingContext.build(b, date(2026, 3, 1))
    # Stub coupon = 4 * (stub days / regular-period days); accrued = stub coupon * (elapsed / stub days),
    # which simplifies to 4 * elapsed days / regular-period days (ACT/ACT ICMA).
    elapsed = (date(2026, 3, 1) - date(2026, 2, 20)).days
    regular = (date(2026, 7, 15) - date(2026, 1, 15)).days
    assert ctx.accrued == pytest.approx(4.0 * elapsed / regular)
    assert PricingContext.build(b, b.issue_date).accrued == 0.0
    y = 0.081
    assert ctx.yield_from_clean(ctx.clean_price(y)) == pytest.approx(y, abs=1e-12)


def test_settlement_outside_bond_life_rejected():
    b = make_bond()
    with pytest.raises(ValueError):
        PricingContext.build(b, b.issue_date - timedelta(days=1))
    with pytest.raises(ValueError):
        PricingContext.build(b, b.maturity_date)


def test_solver_adversarial_prices():
    b = make_bond(issue=date(2024, 1, 15), maturity=date(2034, 1, 15), coupon=0.07)
    ctx = PricingContext.build(b, SETTLE)
    with pytest.raises(ValueError):
        ctx.yield_from_clean(-ctx.accrued)   # dirty price exactly 0
    with pytest.raises(ValueError):
        ctx.yield_from_clean(-5.0)           # negative price
    with pytest.raises(SolverError):
        ctx.yield_from_clean(1e9)           # no yield above -50% gives this price
    y = ctx.yield_from_clean(1.0)           # deep distress, price of 1
    assert y > 0.5 and ctx.clean_price(y) == pytest.approx(1.0, abs=1e-8)
    with pytest.raises(ValueError):
        ctx.dirty_price(-2.5)               # y <= -m is undefined


def test_rounding_is_half_up_not_bankers():
    assert round_half_up(0.125, 2) == 0.13
    assert round_half_up(2.5, 0) == 3.0
    assert round_half_up(100.12345, 4) == 100.1235
