"""Hidden tests for bug-fix-medium. Grade: all must pass."""

import importlib
from datetime import date

import pytest


@pytest.fixture
def budget():
    return importlib.import_module("budget")


@pytest.fixture
def dates():
    return importlib.import_module("budget.dates")


# --- the reported bug ----------------------------------------------------------------

@pytest.mark.parametrize("start, months, expected", [
    (date(2027, 1, 31), 1, date(2027, 2, 28)),
    (date(2028, 1, 31), 1, date(2028, 2, 29)),
    (date(2027, 1, 30), 1, date(2027, 2, 28)),
    (date(2027, 3, 31), 1, date(2027, 4, 30)),
    (date(2027, 12, 31), 2, date(2028, 2, 29)),
    (date(2027, 8, 31), 6, date(2028, 2, 29)),
    (date(2027, 1, 31), 2, date(2027, 3, 31)),
    (date(2028, 2, 29), 12, date(2029, 2, 28)),
])
def test_add_months_clamps_to_month_end(dates, start, months, expected):
    assert dates.add_months(start, months) == expected


def test_31st_billed_every_month(budget):
    sub = budget.Subscription("Rent", 100000, date(2027, 1, 31))
    got = list(budget.occurrences(sub, date(2027, 1, 1), date(2027, 12, 31)))
    assert got == [
        date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31), date(2027, 4, 30),
        date(2027, 5, 31), date(2027, 6, 30), date(2027, 7, 31), date(2027, 8, 31),
        date(2027, 9, 30), date(2027, 10, 31), date(2027, 11, 30), date(2027, 12, 31),
    ]


def test_day_returns_after_short_month(budget):
    # Each charge is based on the first billing date, so the day doesn't drift to the 28th.
    sub = budget.Subscription("Phone", 2500, date(2027, 1, 30))
    got = list(budget.occurrences(sub, date(2027, 2, 1), date(2027, 4, 30)))
    assert got == [date(2027, 2, 28), date(2027, 3, 30), date(2027, 4, 30)]


def test_leap_year(budget):
    sub = budget.Subscription("Rent", 100000, date(2027, 12, 31))
    got = list(budget.occurrences(sub, date(2028, 2, 1), date(2028, 3, 31)))
    assert got == [date(2028, 2, 29), date(2028, 3, 31)]


def test_quarterly_from_month_end(budget):
    sub = budget.Subscription("Tax", 5000, date(2027, 11, 30), every_months=3)
    got = list(budget.occurrences(sub, date(2027, 1, 1), date(2028, 12, 31)))
    assert got == [date(2027, 11, 30), date(2028, 2, 29), date(2028, 5, 30), date(2028, 8, 30), date(2028, 11, 30)]


def test_monthly_totals_every_month_charged(budget):
    subs = [budget.Subscription("Rent", 100000, date(2027, 1, 31)), budget.Subscription("Music", 999, date(2027, 1, 15))]
    totals = budget.monthly_totals(subs, 2027)
    assert totals == {m: 100999 for m in range(1, 13)}


def test_report_february_line(budget):
    subs = [budget.Subscription("Rent", 100000, date(2027, 1, 31))]
    lines = budget.format_report(subs, 2027).splitlines()
    assert lines[1] == "Feb 2027    1000.00"
    assert lines[-1] == "Total      12000.00"


def test_charges_between_month_end(budget):
    report = importlib.import_module("budget.report")
    subs = [budget.Subscription("B", 100, date(2027, 1, 31)), budget.Subscription("A", 200, date(2027, 2, 28))]
    rows = report.charges_between(subs, date(2027, 2, 1), date(2027, 3, 31))
    assert rows == [
        (date(2027, 2, 28), "A", 200), (date(2027, 2, 28), "B", 100),
        (date(2027, 3, 28), "A", 200), (date(2027, 3, 31), "B", 100),
    ]


# --- behaviour that already worked must not break -----------------------------------

def test_add_months_simple(dates):
    assert dates.add_months(date(2027, 1, 15), 1) == date(2027, 2, 15)
    assert dates.add_months(date(2027, 11, 10), 3) == date(2028, 2, 10)
    assert dates.add_months(date(2027, 5, 1), 0) == date(2027, 5, 1)
    assert dates.add_months(date(2027, 1, 28), 25) == date(2029, 2, 28)


def test_add_months_negative_raises(dates):
    with pytest.raises(ValueError):
        dates.add_months(date(2027, 1, 1), -1)


def test_month_bounds(dates):
    assert dates.month_bounds(2028, 2) == (date(2028, 2, 1), date(2028, 2, 29))


def test_occurrences_window_and_start(budget):
    sub = budget.Subscription("Gym", 3000, date(2027, 3, 10), every_months=2)
    assert list(budget.occurrences(sub, date(2027, 1, 1), date(2027, 3, 9))) == []
    assert list(budget.occurrences(sub, date(2027, 1, 1), date(2027, 9, 10))) == [
        date(2027, 3, 10), date(2027, 5, 10), date(2027, 7, 10), date(2027, 9, 10)]


def test_subscription_validation(budget):
    with pytest.raises(ValueError):
        budget.Subscription("x", -1, date(2027, 1, 1))
    with pytest.raises(ValueError):
        budget.Subscription("x", 1, date(2027, 1, 1), every_months=0)


def test_report_mid_month(budget):
    subs = [budget.Subscription("Music", 999, date(2027, 1, 15)), budget.Subscription("Cloud", 299, date(2027, 6, 3))]
    lines = budget.format_report(subs, 2027).splitlines()
    assert len(lines) == 13
    assert lines[0] == "Jan 2027       9.99"
    assert lines[5] == "Jun 2027      12.98"
    assert lines[-1] == "Total        140.81"
