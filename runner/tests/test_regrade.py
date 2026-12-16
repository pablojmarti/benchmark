"""Tests for runner/regrade.py with a tiny made-up task: no results/ needed."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import regrade  # noqa: E402

HIDDEN = '''\
import importlib


def test_add():
    assert importlib.import_module("calc").add(2, 3) == 5


def test_sub():
    assert importlib.import_module("calc").sub(5, 3) == 2
'''


def setup(tmp_path, code, status="ok"):
    tasks = tmp_path / "tasks"
    (tasks / "t-easy" / "hidden_tests").mkdir(parents=True)
    (tasks / "t-easy" / "hidden_tests" / "test_calc.py").write_text(HIDDEN)
    run_dir = tmp_path / "runs" / "pi-t-easy-1"
    (run_dir / "workdir").mkdir(parents=True)
    (run_dir / "workdir" / "calc.py").write_text(code)
    row = {"harness": "pi", "task_id": "t-easy", "attempt": 1, "passed": False,
           "tests_passed": 1, "tests_total": 2, "status": status}
    return tasks, run_dir, row


GOOD = "def add(a, b):\n    return a + b\n\ndef sub(a, b):\n    return a - b\n"


def test_regrade_keeps_original_values(tmp_path):
    tasks, run_dir, row = setup(tmp_path, GOOD)
    new = regrade.regrade_row(row, run_dir, tasks)
    assert (new["passed"], new["tests_passed"], new["tests_total"]) == (True, 2, 2)
    assert (new["passed_original"], new["tests_passed_original"], new["tests_total_original"]) == (False, 1, 2)
    assert new["regraded"] is True
    assert (run_dir / "grade-regrade.txt").is_file()


def test_timeout_never_passes_after_regrade(tmp_path):
    tasks, run_dir, row = setup(tmp_path, GOOD, status="timeout")
    new = regrade.regrade_row(row, run_dir, tasks)
    assert new["tests_passed"] == 2 and new["passed"] is False


def test_main_refuses_to_overwrite_results(tmp_path, capsys):
    res = tmp_path / "full.jsonl"
    res.write_text(json.dumps({"task_id": "x"}) + "\n")
    rc = regrade.main(["--results", str(res), "--runs", str(tmp_path), "--tasks", "x", "--out", str(res)])
    assert rc == 1 and "must differ" in capsys.readouterr().err
