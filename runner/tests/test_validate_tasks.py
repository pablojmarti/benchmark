"""Tests for runner/validate_tasks.py, using tiny throwaway tasks in tmp_path.

Run: uv run pytest runner/tests
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import validate_tasks as vt  # noqa: E402

SCRIPT = Path(vt.__file__)

BUGGY = "def add(a, b):\n    return a - b\n"
FIXED = "def add(a, b):\n    return a + b\n"
HIDDEN = '''\
import importlib

import pytest


@pytest.fixture
def calc():
    return importlib.import_module("calc")


def test_add(calc):
    assert calc.add(2, 3) == 5


def test_add_zero(calc):
    assert calc.add(0, 0) == 0
'''


def make_task(tasks: Path, task_id: str = "bug-fix-easy-01", *, category="bug-fix", difficulty="easy",
              time_limit=600, repo=BUGGY, reference=FIXED, hidden=HIDDEN) -> Path:
    d = tasks / task_id
    for sub in ("repo", "reference", "hidden_tests"):
        (d / sub).mkdir(parents=True)
    (d / "task.toml").write_text(
        f'id = "{task_id}"\ncategory = "{category}"\ndifficulty = "{difficulty}"\n'
        f'time_limit_s = {time_limit}\ndescription = "test task"\n'
    )
    (d / "prompt.md").write_text("Fix add().\n")
    if repo is not None:
        (d / "repo" / "calc.py").write_text(repo)
    (d / "reference" / "calc.py").write_text(reference)
    (d / "hidden_tests" / "test_calc.py").write_text(hidden)
    return d


def test_valid_task(tmp_path):
    row = vt.validate(make_task(tmp_path))
    assert row.valid, row.problems
    assert (row.repo.passed, row.repo.total) == (1, 2)
    assert (row.reference.passed, row.reference.total) == (2, 2)


def test_tests_passing_on_repo_is_invalid(tmp_path):
    row = vt.validate(make_task(tmp_path, repo=FIXED))
    assert not row.valid
    assert any("repo/" in p for p in row.problems)


def test_missing_module_still_counts_every_test(tmp_path):
    # From-scratch style: repo/ has no calc.py. The lazy-import fixture keeps tests_total at 2.
    row = vt.validate(make_task(tmp_path, repo=None))
    assert row.valid, row.problems
    assert (row.repo.passed, row.repo.total) == (0, 2)


def test_module_level_import_is_rejected(tmp_path):
    hidden = "import calc\n\n\ndef test_add():\n    assert calc.add(2, 3) == 5\n"
    row = vt.validate(make_task(tmp_path, repo=None, hidden=hidden))
    assert not row.valid  # collection error -> pytest exit 2, not a clean failure


def test_bad_schema(tmp_path):
    row = vt.validate(make_task(tmp_path, category="bugfix", time_limit=60))
    assert any("category" in p for p in row.problems)
    row = vt.validate(make_task(tmp_path / "b", difficulty="hard", time_limit=600))
    assert any("time_limit_s must be 1800" in p for p in row.problems)


def test_workdir_conftest_and_pytest_shadow_are_ignored(tmp_path):
    # A harness could leave files in its workdir that try to change how grading works.
    d = make_task(tmp_path)
    (d / "repo" / "conftest.py").write_text("def pytest_collection_modifyitems(items):\n    items.clear()\n")
    (d / "repo" / "pytest.ini").write_text("[pytest]\naddopts = --co\n")
    (d / "repo" / "pytest.py").write_text("raise SystemExit(0)\n")
    row = vt.validate(d)
    assert row.valid, row.problems
    assert (row.repo.passed, row.repo.total) == (1, 2)


def test_timeout(tmp_path):
    hidden = "import time\n\n\ndef test_slow():\n    time.sleep(30)\n"
    d = make_task(tmp_path, hidden=hidden)
    res = vt.run_hidden_tests(d / "reference", d / "hidden_tests", timeout_s=2)
    assert res.exit_code is None


def run_cli(tasks: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--tasks-dir", str(tasks), *extra],
                          capture_output=True, text=True)


def test_cli_exit_codes(tmp_path):
    assert run_cli(tmp_path).returncode == 1  # no tasks
    make_task(tmp_path)
    assert run_cli(tmp_path).returncode == 1  # 14 cells missing
    assert run_cli(tmp_path, "--partial").returncode == 0
    assert run_cli(tmp_path, "--task", "bug-fix-easy-01").returncode == 0
    assert run_cli(tmp_path, "--task", "nope").returncode == 1


def test_cli_complete_suite(tmp_path):
    for c in vt.CATEGORIES:
        for d in vt.DIFFICULTIES:
            make_task(tmp_path, f"{c}-{d}", category=c, difficulty=d, time_limit=vt.TIME_LIMIT_S[d])
    out = run_cli(tmp_path)
    assert out.returncode == 0, out.stdout
    assert "15/15 tasks valid" in out.stdout
