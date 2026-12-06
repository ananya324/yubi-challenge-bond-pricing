from datetime import date

from bondengine import Bond, BusinessDayConvention, Calendar, DayCount


def make_bond(
    issue=date(2026, 1, 15),
    maturity=date(2036, 1, 15),
    coupon=0.05,
    freq=2,
    dc=DayCount.THIRTY_360,
    eom=False,
    holidays=(),
    bdc=BusinessDayConvention.FOLLOWING,
    bond_id="T",
):
    return Bond(
        bond_id=bond_id,
        issue_date=issue,
        maturity_date=maturity,
        coupon_rate=coupon,
        frequency=freq,
        day_count=dc,
        eom=eom,
        bdc=bdc,
        calendar=Calendar(frozenset(holidays)),
    )
