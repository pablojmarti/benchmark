"""Hidden tests for refactor-easy. Grade: all must pass."""

import ast
import importlib
from collections import Counter

import pytest

TEXT = ["truncate", "normalize_whitespace", "title_case"]
NUMERIC = ["clamp", "percent", "round_half_up", "mean"]


def mod(name):
    return importlib.import_module(name)


def tree(workdir, rel):
    return ast.parse((workdir / rel).read_text())


def defined_functions(t):
    return [n.name for n in t.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def imported_modules(t):
    out = set()
    for node in ast.walk(t):
        if isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
            if node.module == "toolkit":
                out.update(f"toolkit.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
    return out


# --- structure -----------------------------------------------------------------------

@pytest.mark.parametrize("name", TEXT)
def test_text_module_has(name):
    assert callable(getattr(mod("toolkit.text"), name))


@pytest.mark.parametrize("name", NUMERIC)
def test_numeric_module_has(name):
    assert callable(getattr(mod("toolkit.numeric"), name))


@pytest.mark.parametrize("name", TEXT + NUMERIC)
def test_utils_reexports_same_object(name):
    home = "toolkit.text" if name in TEXT else "toolkit.numeric"
    assert getattr(mod("toolkit.utils"), name) is getattr(mod(home), name)


def test_functions_defined_in_their_module():
    for name in TEXT:
        assert getattr(mod("toolkit.text"), name).__module__ == "toolkit.text"
    for name in NUMERIC:
        assert getattr(mod("toolkit.numeric"), name).__module__ == "toolkit.numeric"


def test_utils_defines_no_functions(workdir):
    assert defined_functions(tree(workdir, "toolkit/utils.py")) == []


def test_report_does_not_use_utils(workdir):
    imports = imported_modules(tree(workdir, "toolkit/report.py"))
    assert "toolkit.utils" not in imports
    assert not any(m.endswith(".utils") or m == "utils" for m in imports)


def test_no_function_defined_twice(workdir):
    names = Counter()
    for path in sorted((workdir / "toolkit").rglob("*.py")):
        names.update(defined_functions(ast.parse(path.read_text())))
    dupes = {n: c for n, c in names.items() if c > 1}
    assert dupes == {}


def test_text_and_numeric_dont_import_utils(workdir):
    for rel in ("toolkit/text.py", "toolkit/numeric.py"):
        assert "toolkit.utils" not in imported_modules(tree(workdir, rel))


# --- behaviour unchanged -------------------------------------------------------------

def test_text_behaviour():
    t = mod("toolkit.text")
    assert t.truncate("A very long title", 10) == "A very lo…"
    assert t.truncate("short", 10) == "short"
    assert t.truncate("abcdef", 1) == "…"
    assert t.truncate("abcdef", 4, ellipsis="...") == "a..."
    assert t.truncate("abcdef", 2, ellipsis="...") == ".."
    assert t.truncate("", 0) == ""
    with pytest.raises(ValueError):
        t.truncate("x", -1)
    assert t.normalize_whitespace("  a \n b\t c ") == "a b c"
    assert t.title_case("the lord of the rings") == "The Lord of the Rings"
    assert t.title_case("  war   and peace ") == "War and Peace"
    assert t.title_case("of") == "Of"


def test_numeric_behaviour():
    n = mod("toolkit.numeric")
    assert n.clamp(5, 0, 3) == 3 and n.clamp(-1, 0, 3) == 0 and n.clamp(2, 0, 3) == 2
    with pytest.raises(ValueError):
        n.clamp(1, 3, 0)
    assert n.round_half_up(2.5) == 3.0
    assert n.round_half_up(-2.5) == -3.0
    assert n.round_half_up(1.005, 2) == 1.01
    with pytest.raises(ValueError):
        n.round_half_up(1.0, -1)
    assert n.percent(1, 3) == "33.3%"
    assert n.percent(1, 8, 2) == "12.50%"
    assert n.percent(1, 0) == "n/a"
    assert n.mean([1, 2, 3, 4]) == 2.5
    assert n.mean(x for x in (2, 4)) == 3
    with pytest.raises(ValueError):
        n.mean([])


def test_report_behaviour():
    r = mod("toolkit.report")
    assert r.format_row("the  state of things", 1, 8, width=12) == "The State o…   12.5%"
    assert r.format_row("x", 0, 0, width=3) == "X       n/a"
    assert r.progress_bar(0.4) == "[####------]"
    assert r.progress_bar(7) == "[##########]"
    assert r.summary([1.0, 2.0]) == "n=2 mean=1.50"


def test_old_import_style_still_works():
    from toolkit.utils import clamp, mean, normalize_whitespace, percent, round_half_up, title_case, truncate  # noqa: F401
    assert truncate("abcdef", 3) == "ab…"
