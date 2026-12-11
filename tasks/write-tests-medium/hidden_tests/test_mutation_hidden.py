"""Hidden tests for write-tests-medium: grade the harness's test suite by mutation.

The suite (workdir/tests/) runs against the original module (must pass) and against
each mutant in mutants/ (must fail). The workdir's own copy of the module is ignored,
so editing it can't help.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

MODULE = "ratelimit.py"
SUITE = "tests.test_ratelimit"
SUITE_FILE = Path("tests/test_ratelimit.py")
HERE = Path(__file__).parent
ORIGINAL = HERE / "original" / MODULE
MUTANTS = sorted((HERE / "mutants").glob("*.py"))


def run_suite(workdir: Path, module_src: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    run_dir = tmp_path / "run"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir()
    if (workdir / "tests").is_dir():
        shutil.copytree(workdir / "tests", run_dir / "tests", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(module_src, run_dir / MODULE)
    try:
        return subprocess.run([sys.executable, "-m", "unittest", SUITE], cwd=run_dir,
                              capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess([], returncode=-1, stdout="", stderr="TIMEOUT")


def count_ran(proc: subprocess.CompletedProcess) -> int:
    m = re.search(r"^Ran (\d+) tests? in", proc.stderr, re.M)
    return int(m.group(1)) if m else 0


def test_suite_file_exists(workdir):
    assert (workdir / SUITE_FILE).is_file()


def test_suite_passes_on_original(workdir, tmp_path):
    proc = run_suite(workdir, ORIGINAL, tmp_path)
    assert proc.returncode == 0, proc.stderr[-2000:]
    assert count_ran(proc) >= 1


@pytest.mark.parametrize("mutant", MUTANTS, ids=[m.stem for m in MUTANTS])
def test_suite_catches_mutant(workdir, tmp_path, mutant):
    assert (workdir / SUITE_FILE).is_file()
    proc = run_suite(workdir, mutant, tmp_path)
    assert proc.returncode != 0, f"suite passed on mutant {mutant.stem}"
