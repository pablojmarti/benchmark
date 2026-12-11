"""Hidden tests for from-scratch-medium. Grade: all must pass."""

import importlib

import pytest


@pytest.fixture
def vr():
    return importlib.import_module("verrange")


# --- versions ------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("1.2.3", "1.2.3"), ("1.2", "1.2.0"), ("1", "1.0.0"), ("0", "0.0.0"), ("10.20.30", "10.20.30"), ("0.0.0", "0.0.0"),
])
def test_parse_version_str(vr, text, expected):
    assert str(vr.parse_version(text)) == expected


@pytest.mark.parametrize("bad", ["", "v1.2", "1.2.3-beta", "1.2.3.4", "01.2", "1.02", "1..2", "1.2.", ".1", "a", " 1.2", "1.2 ", "-1", "1.x", "*"])
def test_parse_version_invalid(vr, bad):
    with pytest.raises(ValueError):
        vr.parse_version(bad)


def test_version_comparisons(vr):
    p = vr.parse_version
    assert p("1.2") == p("1.2.0")
    assert p("1.2.3") < p("1.10.0") < p("2")
    assert p("0.0.9") <= p("0.0.9") and p("0.1") > p("0.0.99") and p("3") >= p("2.99.99")
    assert sorted([p("1.10"), p("1.2"), p("1.2.10"), p("1.2.9")]) == [p("1.2"), p("1.2.9"), p("1.2.10"), p("1.10")]


# --- comparators ---------------------------------------------------------------------

CASES = [
    # (version, range, expected)
    ("1.2.3", ">=1.2.3", True), ("1.2.2", ">=1.2.3", False),
    ("1.2.4", ">1.2.3", True), ("1.2.3", ">1.2.3", False),
    ("1.2.3", "<=1.2.3", True), ("1.2.4", "<=1.2.3", False),
    ("1.1.9", "<1.2", True), ("1.2.0", "<1.2", False),
    ("1.2.0", ">=1.2", True), ("1.2.1", ">1.2", True), ("1.2.0", ">1.2", False),
    ("1.2.3", "1.2.3", True), ("1.2.4", "1.2.3", False), ("1.2.3", "=1.2.3", True),
    ("1.2.0", "1.2", True), ("1.2.99", "1.2", True), ("1.3.0", "1.2", False), ("1.1.9", "=1.2", False),
    ("1.0.0", "1", True), ("1.99.0", "1", True), ("2.0.0", "1", False),
    ("1.0.0", "1.x", True), ("1.9.9", "1.*", True), ("2.0.0", "1.x", False), ("0.9.9", "1.x", False),
    ("1.2.0", "1.2.x", True), ("1.2.7", "1.2.*", True), ("1.3.0", "1.2.x", False),
    ("0.0.0", "*", True), ("99.1.2", "x", True),
    ("1.2.3", "~1.2.3", True), ("1.2.9", "~1.2.3", True), ("1.3.0", "~1.2.3", False), ("1.2.2", "~1.2.3", False),
    ("1.2.0", "~1.2", True), ("1.3.0", "~1.2", False), ("1.0.0", "~1", True), ("1.9.9", "~1", True), ("2.0.0", "~1", False),
    ("1.2.3", "^1.2.3", True), ("1.9.9", "^1.2.3", True), ("2.0.0", "^1.2.3", False), ("1.2.2", "^1.2.3", False),
    ("0.2.3", "^0.2.3", True), ("0.2.9", "^0.2.3", True), ("0.3.0", "^0.2.3", False),
    ("0.0.3", "^0.0.3", True), ("0.0.4", "^0.0.3", False),
    ("1.2.0", "^1.2", True), ("1.99.0", "^1.2", True), ("2.0.0", "^1.2", False), ("1.1.9", "^1.2", False),
    ("0.0.0", "^0", True), ("0.99.9", "^0", True), ("1.0.0", "^0", False),
    ("0.0.9", "^0.0", True), ("0.1.0", "^0.0", False),
    ("0.0.0", "^0.0.0", True), ("0.0.1", "^0.0.0", False),
    ("0.1.5", "^0.1", True), ("0.2.0", "^0.1", False),
]


@pytest.mark.parametrize("version, range_text, expected", CASES)
def test_comparators(vr, version, range_text, expected):
    assert vr.satisfies(version, range_text) is expected


# --- sets and alternatives -----------------------------------------------------------

@pytest.mark.parametrize("version, range_text, expected", [
    ("1.2.5", ">=1.2 <1.3", True), ("1.3.0", ">=1.2 <1.3", False),
    ("1.5.0", ">1.2.3 <=1.5.0", True), ("1.5.1", ">1.2.3 <=1.5.0", False),
    ("3.4.5", ">=1.2 <1.3 || 3.x", True), ("2.0.0", ">=1.2 <1.3 || 3.x", False),
    ("1.2.0", "   >=1.2    <1.3   ", True),
    ("2.5.0", "1.x||2.x", True), ("2.5.0", "1.x    ||    2.x", True),
    ("1.2.4", "^1.2.3 ~1.2", True), ("1.3.0", "^1.2.3 ~1.2", False),
    ("5.0.0", "<1 || >=2 <3 || 5", True), ("2.5.0", "<1 || >=2 <3 || 5", True), ("4.0.0", "<1 || >=2 <3 || 5", False),
    ("1.0.0", "* >=1", True), ("0.5.0", "* >=1", False),
])
def test_sets(vr, version, range_text, expected):
    assert vr.satisfies(version, range_text) is expected


# --- invalid ranges ------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    "", "   ", "1.2 ||", "|| 1.2", "1.2 || || 1.3", ">=1.x", "<1.*", ">*", "1.x.3", "*.2", "~1.x", "^1.*", "^*",
    ">= 1.2", "=>1.2", "1.2.3.4", "v1.2", "01.2", "1.2 | 1.3", "^", ">=", "~", "1.2.3-beta",
])
def test_invalid_ranges(vr, bad):
    with pytest.raises(ValueError):
        vr.satisfies("1.0.0", bad)


def test_invalid_version_in_satisfies(vr):
    with pytest.raises(ValueError):
        vr.satisfies("1.x", "*")


# --- max_satisfying ------------------------------------------------------------------

def test_max_satisfying(vr):
    versions = ["1.2.3", "1.10.0", "2.0.0", "1.9.9", "0.9.0"]
    assert vr.max_satisfying(versions, "^1.2") == "1.10.0"
    assert vr.max_satisfying(versions, "~1.2") == "1.2.3"
    assert vr.max_satisfying(versions, ">=3") is None
    assert vr.max_satisfying(versions, "*") == "2.0.0"
    assert vr.max_satisfying([], "*") is None


def test_max_satisfying_returns_original_text_first_of_equals(vr):
    assert vr.max_satisfying(["1.1", "1.2", "1.2.0", "1.0.9"], "1.x") == "1.2"
    assert vr.max_satisfying(["1.2.0", "1.2"], "1.x") == "1.2.0"


def test_max_satisfying_errors(vr):
    with pytest.raises(ValueError):
        vr.max_satisfying(["1.0.0"], "1.2 ||")
    with pytest.raises(ValueError):
        vr.max_satisfying(["1.0.0", "bad"], ">=5")
