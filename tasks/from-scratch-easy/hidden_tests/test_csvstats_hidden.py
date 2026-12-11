"""Hidden tests for from-scratch-easy. Grade: all must pass."""

import subprocess
import sys

import pytest


@pytest.fixture
def run(workdir, tmp_path):
    def _run(csv_text, *args, name="data.csv"):
        path = tmp_path / name
        if csv_text is not None:
            path.write_text(csv_text, encoding="utf-8")
        p = subprocess.run([sys.executable, str(workdir / "csvstats.py"), str(path), *args],
                           capture_output=True, text=True, timeout=30, cwd=tmp_path)
        return p.returncode, p.stdout, p.stderr, str(path)
    return _run


SALES = """name,price,qty,city
apple,1.50,3,Oslo
pear,2.00,,Bergen
plum,4.00,10,Oslo
"""


def test_basic(run):
    code, out, err, _ = run(SALES)
    assert code == 0
    assert out == ("price: count=3 min=1.50 max=4.00 mean=2.50\n"
                   "qty: count=2 min=3.00 max=10.00 mean=6.50\n")


def test_number_formats(run):
    csv_text = "v\n12\n-3.5\n+0.25\n.5\n7.\n"
    code, out, _, _ = run(csv_text)
    assert code == 0
    assert out == "v: count=5 min=-3.50 max=12.00 mean=3.25\n"


@pytest.mark.parametrize("bad", ["1e3", "nan", "inf", "1,000", "$5", "12a", "-", ".", "1.2.3"])
def test_not_numeric_values(run, bad):
    code, out, _, _ = run(f'a,b\n1,"{bad}"\n2,3\n')
    assert code == 0
    assert out == "a: count=2 min=1.00 max=2.00 mean=1.50\n"


def test_whitespace_and_quotes(run):
    csv_text = 'id, score ,note\n1,  10 ,"hello, world"\n2," 20",x\n'
    code, out, _, _ = run(csv_text)
    assert code == 0
    assert out == ("id: count=2 min=1.00 max=2.00 mean=1.50\n"
                   "score: count=2 min=10.00 max=20.00 mean=15.00\n")


def test_all_empty_column_not_numeric(run):
    code, out, _, _ = run("a,b\n1,\n2,\n")
    assert out == "a: count=2 min=1.00 max=2.00 mean=1.50\n"


def test_no_numeric_columns(run):
    assert run("a,b\nx,y\n")[:2] == (0, "No numeric columns.\n")
    assert run("a,b\n")[:2] == (0, "No numeric columns.\n")


def test_blank_lines_ignored(run):
    code, out, _, _ = run("a\n1\n\n3\n\n")
    assert code == 0
    assert out == "a: count=2 min=1.00 max=3.00 mean=2.00\n"


def test_delimiter(run):
    code, out, _, _ = run("a;b\n1,5;x\n2;y\n", "--delimiter", ";")
    assert code == 0
    assert out == "No numeric columns.\n"
    code, out, _, _ = run("a\tb\n1\t2\n3\t4\n", "--delimiter", "\t")
    assert out == "a: count=2 min=1.00 max=3.00 mean=2.00\nb: count=2 min=2.00 max=4.00 mean=3.00\n"


def test_columns_order(run):
    code, out, _, _ = run(SALES, "--columns", "qty,price")
    assert code == 0
    assert out == ("qty: count=2 min=3.00 max=10.00 mean=6.50\n"
                   "price: count=3 min=1.50 max=4.00 mean=2.50\n")


def test_columns_unknown(run):
    code, out, err, _ = run(SALES, "--columns", "price,weight")
    assert (code, out) == (1, "")
    assert err.strip() == "error: unknown column: weight"


def test_columns_not_numeric(run):
    code, out, err, _ = run(SALES, "--columns", "city")
    assert (code, out) == (1, "")
    assert err.strip() == "error: column city is not numeric"


def test_missing_file(run):
    code, out, err, path = run(None, name="nope.csv")
    assert (code, out) == (1, "")
    assert err.strip() == f"error: {path}: cannot read file"


def test_empty_file(run):
    code, out, err, path = run("")
    assert (code, out) == (1, "")
    assert err.strip() == f"error: {path}: empty file"


def test_ragged_row(run):
    code, out, err, path = run("a,b\n1,2\n3\n4,5\n")
    assert (code, out) == (1, "")
    assert err.strip() == f"error: {path}:3: expected 2 fields, got 1"


def test_ragged_row_after_blank_line(run):
    code, _, err, path = run("a,b\n1,2\n\n3,4,5\n")
    assert code == 1
    assert err.strip() == f"error: {path}:4: expected 2 fields, got 3"


def test_negative_and_rounding(run):
    code, out, _, _ = run("t\n-10\n-20\n5\n")
    assert out == "t: count=3 min=-20.00 max=5.00 mean=-8.33\n"
