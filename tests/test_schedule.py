from datetime import date

import pytest

from bondengine import Bond, BusinessDayConvention, Calendar, DayCount
from bondengine.cashflows import build_cashflows
from bondengine.schedule import add_months, unadjusted_dates

from helpers import make_bond


def test_add_months_clamps_and_eom():
    assert add_months(date(2025, 3, 31), -1) == date(2025, 2, 28)
    assert add_months(date(2024, 3, 31), -1) == date(2024, 2, 29)
    assert add_months(date(2025, 2, 28), 6, eom=True) == date(2025, 8, 31)
    assert add_months(date(2025, 2, 28), 6, eom=False) == date(2025, 8, 28)


def test_schedule_ends_at_maturity_and_is_strictly_increasing():
    for freq in (1, 2, 4, 12):
        d = unadjusted_dates(date(2025, 2, 3), date(2031, 9, 17), freq)
        assert d[-1] == date(2031, 9, 17)
        assert all(a < b for a, b in zip(d, d[1:]))
        assert d[0] <= date(2025, 2, 3) < d[1]


def test_no_day_drift_from_31st():
    d = unadjusted_dates(date(2025, 1, 1), date(2027, 3, 31), 12)
    assert d[-1] == date(2027, 3, 31)
    assert date(2027, 1, 31) in d and date(2026, 3, 31) in d  # recovers the 31st, no drift to 30th


def test_eom_schedule_keeps_month_ends():
    d = unadjusted_dates(date(2025, 1, 1), date(2027, 2, 28), 2, eom=True)
    assert date(2026, 8, 31) in d and date(2025, 8, 31) in d


def test_regular_bond_has_equal_coupons_and_single_redemption():
    b = make_bond(issue=date(2026, 1, 15), maturity=date(2031, 1, 15), coupon=0.06, freq=2)
    flows = build_cashflows(b)
    assert len(flows) == 10
    assert all(cf.coupon == pytest.approx(3.0) for cf in flows)
    assert sum(cf.principal for cf in flows) == 100.0
    assert flows[-1].principal == 100.0


def test_short_first_coupon_is_prorated():
    b = make_bond(issue=date(2026, 2, 20), maturity=date(2029, 7, 15), coupon=0.08, freq=2)
    first = build_cashflows(b)[0]
    assert first.accrual_start == date(2026, 2, 20)
    assert first.ref_start == date(2026, 1, 15)
    expected = 4.0 * (date(2026, 7, 15) - date(2026, 2, 20)).days / (date(2026, 7, 15) - date(2026, 1, 15)).days
    assert first.coupon == pytest.approx(expected)
    assert first.coupon < 4.0


def test_zero_coupon_has_single_flow():
    b = Bond("Z", date(2025, 1, 1), date(2030, 1, 1), 0.0, frequency=0, day_count=DayCount.ACT_365F)
    flows = build_cashflows(b)
    assert len(flows) == 1 and flows[0].coupon == 0.0 and flows[0].principal == 100.0


def test_business_day_adjustment():
    sat = date(2026, 12, 5)
    cal = Calendar()
    assert cal.adjust(sat, BusinessDayConvention.FOLLOWING) == date(2026, 12, 7)
    assert cal.adjust(sat, BusinessDayConvention.PRECEDING) == date(2026, 12, 4)
    assert cal.adjust(sat, BusinessDayConvention.NONE) == sat
    # Month-end Saturday: modified following must NOT roll into the next month.
    assert cal.adjust(date(2026, 10, 31), BusinessDayConvention.FOLLOWING) == date(2026, 11, 2)
    assert cal.adjust(date(2026, 10, 31), BusinessDayConvention.MODIFIED_FOLLOWING) == date(2026, 10, 30)


def test_holiday_rolls_payment_date_but_not_accrual():
    hol = date(2026, 7, 15)  # a Wednesday
    b = make_bond(issue=date(2026, 1, 15), maturity=date(2028, 1, 15), holidays=[hol])
    cf = [c for c in build_cashflows(b) if c.accrual_end == hol][0]
    assert cf.pay_date == date(2026, 7, 16)
    assert cf.coupon == pytest.approx(2.5)  # coupon amount unchanged by the roll


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(frequency=3),
        dict(coupon_rate=-0.01),
        dict(maturity_date=date(2020, 1, 1)),
        dict(frequency=0, coupon_rate=0.05),
        dict(face=0),
    ],
)
def test_invalid_term_sheets_rejected(kwargs):
    base = dict(bond_id="X", issue_date=date(2025, 1, 1), maturity_date=date(2030, 1, 1), coupon_rate=0.05, frequency=2)
    base.update(kwargs)
    with pytest.raises(ValueError):
        Bond(**base)
