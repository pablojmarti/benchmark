"""Hidden tests for bug-fix-easy. Grade: all must pass."""

import importlib

import pytest


@pytest.fixture
def tf():
    return importlib.import_module("timefmt")


# --- the reported bug: durations of an hour or more ---------------------------------

@pytest.mark.parametrize("seconds, expected", [
    (5400, "1h30m"),
    (3600, "1h"),
    (3601, "1h1s"),
    (3660, "1h1m"),
    (3661, "1h1m1s"),
    (7325, "2h2m5s"),
    (86399, "23h59m59s"),
    (90000, "25h"),
])
def test_format_hour_or_more(tf, seconds, expected):
    assert tf.format_duration(seconds) == expected


@pytest.mark.parametrize("seconds", [3600, 3725, 5400, 7325, 86399, 90061, 360000])
def test_round_trip_long(tf, seconds):
    assert tf.parse_duration(tf.format_duration(seconds)) == seconds


# --- behaviour that already worked must not break -----------------------------------

@pytest.mark.parametrize("seconds, expected", [
    (0, "0s"), (1, "1s"), (59, "59s"), (60, "1m"), (61, "1m1s"), (90, "1m30s"), (3599, "59m59s"),
])
def test_format_under_an_hour(tf, seconds, expected):
    assert tf.format_duration(seconds) == expected


def test_format_negative_raises(tf):
    with pytest.raises(ValueError):
        tf.format_duration(-5)


@pytest.mark.parametrize("text, expected", [
    ("45s", 45), ("2m", 120), ("1h", 3600), ("1h30m", 5400), (" 2h 5s ", 7205),
    ("1H2M3S", 3723), ("0s", 0), ("100m", 6000),
])
def test_parse_valid(tf, text, expected):
    assert tf.parse_duration(text) == expected


@pytest.mark.parametrize("text", ["", "   ", "10", "5x", "1m1h", "1h1h", "h", "1h 30", "-5s", "1.5h"])
def test_parse_invalid(tf, text):
    with pytest.raises(ValueError):
        tf.parse_duration(text)
