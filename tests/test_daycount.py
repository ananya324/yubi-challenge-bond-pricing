import random
from datetime import date, timedelta

import pytest

from bondengine import DayCount
from bondengine.daycount import elapsed_fraction, year_fraction


def test_act_365f_and_360():
    assert year_fraction(DayCount.ACT_365F, date(2025, 1, 1), date(2025, 7, 1)) == pytest.approx(181 / 365)
    assert year_fraction(DayCount.ACT_360, date(2025, 1, 1), date(2025, 7, 1)) == pytest.approx(181 / 360)


def test_30_360_us_month_end_rules():
    # 31st -> 30th on both ends
    assert year_fraction(DayCount.THIRTY_360, date(2024, 1, 31), date(2024, 3, 31)) == pytest.approx(60 / 360)
    # d2=31 stays 31 when d1 < 30 (US rule)
    assert year_fraction(DayCount.THIRTY_360, date(2024, 1, 15), date(2024, 3, 31)) == pytest.approx(76 / 360)
    # European rule always clips to 30
    assert year_fraction(DayCount.THIRTY_E_360, date(2024, 1, 15), date(2024, 3, 31)) == pytest.approx(75 / 360)


def test_30_360_full_year_is_exactly_one():
    assert year_fraction(DayCount.THIRTY_360, date(2025, 3, 15), date(2026, 3, 15)) == 1.0


def test_act_act_isda_spans_leap_year():
    expected = 184 / 365 + 182 / 366
    assert year_fraction(DayCount.ACT_ACT_ISDA, date(2023, 7, 1), date(2024, 7, 1)) == pytest.approx(expected)


def test_act_act_isda_whole_years_are_integers():
    assert year_fraction(DayCount.ACT_ACT_ISDA, date(2023, 3, 10), date(2027, 3, 10)) == pytest.approx(4.0)


def test_zero_length_and_reversed():
    assert year_fraction(DayCount.ACT_365F, date(2025, 5, 5), date(2025, 5, 5)) == 0.0
    with pytest.raises(ValueError):
        year_fraction(DayCount.ACT_365F, date(2025, 5, 6), date(2025, 5, 5))


@pytest.mark.parametrize("dc", [DayCount.ACT_365F, DayCount.ACT_360, DayCount.ACT_ACT_ISDA])
def test_additivity_random_dates(dc):
    rng = random.Random(7)
    base = date(2000, 1, 1)
    for _ in range(500):
        a, b, c = sorted(base + timedelta(days=rng.randint(0, 12000)) for _ in range(3))
        assert year_fraction(dc, a, c) == pytest.approx(year_fraction(dc, a, b) + year_fraction(dc, b, c), abs=1e-12)


@pytest.mark.parametrize("dc", list(DayCount))
def test_elapsed_fraction_bounds_and_monotone(dc):
    start, end = date(2026, 2, 28), date(2026, 8, 28)
    assert elapsed_fraction(dc, start, end, start) == 0.0
    assert elapsed_fraction(dc, start, end, end) == pytest.approx(1.0)
    prev = -1.0
    d = start
    while d <= end:
        f = elapsed_fraction(dc, start, end, d)
        assert f >= prev - 1e-15
        prev = f
        d += timedelta(days=1)


def test_elapsed_fraction_rejects_date_outside_period():
    with pytest.raises(ValueError):
        elapsed_fraction(DayCount.ACT_365F, date(2026, 1, 1), date(2026, 7, 1), date(2026, 8, 1))
