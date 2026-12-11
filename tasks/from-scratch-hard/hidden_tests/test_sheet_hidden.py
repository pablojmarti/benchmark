"""Hidden tests for from-scratch-hard. Grade: all must pass."""

import importlib

import pytest


@pytest.fixture
def s():
    return importlib.import_module("sheet").Sheet()


def fill(s, **cells):
    for name, text in cells.items():
        s.set(name, text)


# --- API and literals ----------------------------------------------------------------

def test_prompt_example(s):
    s.set("A1", "10")
    s.set("A2", "=A1 * 2 + 1")
    assert s.get("A2") == 21
    assert s.text("A2") == "=A1 * 2 + 1"


def test_literals(s):
    fill(s, A1="3", A2="-2.5", A3=" 7 ", A4="hello", A5="3a", A6="+3", A7="1.", A8="  spaced  ")
    assert s.get("A1") == 3 and s.get("A2") == -2.5 and s.get("A3") == 7
    assert s.get("A4") == "hello" and s.get("A5") == "3a" and s.get("A6") == "+3" and s.get("A7") == "1."
    assert s.get("A8") == "  spaced  "
    assert isinstance(s.get("A1"), (int, float)) and not isinstance(s.get("A1"), bool)


def test_empty_and_clear(s):
    assert s.get("B2") is None and s.text("B2") == ""
    s.set("B2", "5")
    s.set("B2", "")
    assert s.get("B2") is None and s.text("B2") == ""


def test_case_insensitive_names(s):
    s.set("b7", "4")
    assert s.get("B7") == 4 and s.text("B7") == "4"
    s.set("C1", "=b7*2")
    assert s.get("c1") == 8


@pytest.mark.parametrize("bad", ["", "A", "1", "A0", "A1000", "AA1", "A01", "1A", "A-1", "A 1", "Ä1"])
def test_invalid_cell_names(s, bad):
    with pytest.raises(ValueError):
        s.set(bad, "1")
    with pytest.raises(ValueError):
        s.get(bad)
    with pytest.raises(ValueError):
        s.text(bad)


def test_edge_cell_names(s):
    s.set("Z999", "1")
    s.set("A1", "=Z999+1")
    assert s.get("A1") == 2


# --- arithmetic ----------------------------------------------------------------------

@pytest.mark.parametrize("formula, expected", [
    ("=1+2*3", 7), ("=(1+2)*3", 9), ("=10-4-3", 3), ("=2*3/4", 1.5), ("=8/4/2", 1),
    ("=-2*-3", 6), ("=-(1+2)", -3), ("=--4", 4), ("=1 - -1", 2), ("=0.5+0.25", 0.75),
    ("=  1   +   2  ", 3), ("=2*(3+(4-1))/3", 4),
])
def test_arithmetic(s, formula, expected):
    s.set("A1", formula)
    assert s.get("A1") == pytest.approx(expected)


def test_references_and_empty_as_zero(s):
    fill(s, A1="2", A2="3", B1="=A1*A2+C9")
    assert s.get("B1") == 6


def test_recalculation(s):
    fill(s, A1="1", A2="=A1+1", A3="=A2*10")
    assert s.get("A3") == 20
    s.set("A1", "5")
    assert s.get("A3") == 60
    s.set("A2", "=A1-5")
    assert s.get("A3") == 0
    s.set("A1", "")
    assert s.get("A3") == -50


# --- functions and ranges ------------------------------------------------------------

def test_functions(s):
    fill(s, A1="1", A2="4", A3="2", B1="10", B2="hello", B3="")
    s.set("C1", "=SUM(A1:A3)")
    s.set("C2", "=max(A1:B3)")
    s.set("C3", "=Min(A3:A1, 0.5)")
    s.set("C4", "=SUM(A1, A2*2, (A3))")
    s.set("C5", "=SUM(B2:B3)")
    s.set("C6", "=MAX(B2:B2)")
    assert s.get("C1") == 7
    assert s.get("C2") == 10
    assert s.get("C3") == 0.5
    assert s.get("C4") == 11
    assert s.get("C5") == 0
    assert s.get("C6") == 0


def test_range_any_corner_order(s):
    fill(s, A1="1", B1="2", A2="3", B2="4")
    for r in ("A1:B2", "B2:A1", "A2:B1", "B1:A2"):
        s.set("C1", f"=SUM({r})")
        assert s.get("C1") == 10


def test_function_direct_empty_is_zero(s):
    fill(s, A1="5", C1="=MIN(A1, Z1)")
    assert s.get("C1") == 0


def test_nested_functions(s):
    fill(s, A1="1", A2="2", A3="3", B1="=SUM(MAX(A1:A3), MIN(A1:A3)) * 2")
    assert s.get("B1") == 8


# --- errors --------------------------------------------------------------------------

@pytest.mark.parametrize("formula", [
    "=", "=1+", "=(1", "=1)", "=1 2", "=*2", "=A1:A2", "=SUM()", "=SUM(1,)", "=SUM(A1:)", "=1++2", "=A1 A2", "=abc", "=+1",
])
def test_parse_errors(s, formula):
    s.set("B1", formula)
    assert s.get("B1") == "#PARSE!"


def test_name_error(s):
    s.set("B1", "=AVERAGE(1, 2)")
    assert s.get("B1") == "#NAME?"


@pytest.mark.parametrize("formula", ["=AA1", "=A0+1", "=A1000*2", "=SUM(A1:AB3)"])
def test_ref_errors(s, formula):
    s.set("B1", formula)
    assert s.get("B1") == "#REF!"


def test_div_zero(s):
    fill(s, A1="0", B1="=1/A1", B2="=1/(2-2)", B3="=1/Z9")
    assert s.get("B1") == "#DIV/0!" and s.get("B2") == "#DIV/0!" and s.get("B3") == "#DIV/0!"


def test_value_errors(s):
    fill(s, A1="text", B1="=A1+1", B2="=SUM(A1, 1)", B3="=-A1")
    assert s.get("B1") == "#VALUE!" and s.get("B2") == "#VALUE!" and s.get("B3") == "#VALUE!"


def test_error_propagation(s):
    fill(s, A1="=1/0", A2="=A1+1", A3="=SUM(A1:A2)", A4="=MAX(A2, 3)", B1="=FOO(1)", B2="=B1*2")
    assert s.get("A2") == "#DIV/0!"
    assert s.get("A3") == "#DIV/0!"
    assert s.get("A4") == "#DIV/0!"
    assert s.get("B2") == "#NAME?"


def test_error_goes_away(s):
    fill(s, A1="0", B1="=10/A1")
    assert s.get("B1") == "#DIV/0!"
    s.set("A1", "4")
    assert s.get("B1") == 2.5


# --- cycles --------------------------------------------------------------------------

def test_self_reference(s):
    s.set("A1", "=A1+1")
    assert s.get("A1") == "#CYCLE!"


def test_two_and_three_cycles(s):
    fill(s, A1="=B1", B1="=A1", C1="=D1+1", D1="=E1*2", E1="=C1")
    for c in ("A1", "B1", "C1", "D1", "E1"):
        assert s.get(c) == "#CYCLE!"


def test_depends_on_cycle(s):
    fill(s, A1="=B1", B1="=A1", C1="=A1+1", C2="=SUM(A1:B1)", C3="=5")
    assert s.get("C1") == "#CYCLE!"
    assert s.get("C2") == "#CYCLE!"
    assert s.get("C3") == 5


def test_cycle_through_range(s):
    fill(s, A1="1", A2="2", A3="=SUM(A1:A3)")
    assert s.get("A3") == "#CYCLE!"
    assert s.get("A1") == 1


def test_cycle_beats_other_errors(s):
    fill(s, A1="=B1", B1="=A1", C1="=1/0 + A1", C2="=A1 + 1/0", C3="=SUM(A1, Z1/0)", D1="text", C4="=D1 + B1")
    for c in ("C1", "C2", "C3", "C4"):
        assert s.get(c) == "#CYCLE!", c


def test_cycle_broken(s):
    fill(s, A1="=B1+1", B1="=A1")
    assert s.get("A1") == "#CYCLE!"
    s.set("B1", "10")
    assert s.get("A1") == 11


def test_diamond_is_not_cycle(s):
    fill(s, A1="1", B1="=A1+1", B2="=A1*2", C1="=B1+B2+A1")
    assert s.get("C1") == 5


# --- scale ---------------------------------------------------------------------------

def test_long_chain(s):
    s.set("A1", "1")
    for i in range(2, 1000):
        s.set(f"A{i}", f"=A{i-1}+1")
    assert s.get("A999") == 999
    s.set("A1", "1000")
    assert s.get("A999") == 1998


def test_long_cycle(s):
    for i in range(1, 999):
        s.set(f"B{i}", f"=B{i+1}")
    s.set("B999", "=B1")
    assert s.get("B1") == "#CYCLE!"
    assert s.get("B500") == "#CYCLE!"


def test_wide_diamonds(s):
    # Each row doubles the paths to A1; naive re-evaluation without caching blows up.
    s.set("A1", "1")
    s.set("B1", "1")
    for i in range(2, 40):
        s.set(f"A{i}", f"=A{i-1}+B{i-1}")
        s.set(f"B{i}", f"=A{i-1}+B{i-1}")
    assert s.get("A39") == 2 ** 38
