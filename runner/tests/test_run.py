"""Tests for runner/run.py with a fake harness: no endpoint, no key.

Run: uv run pytest runner/tests
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import run  # noqa: E402

FAKE_KEY = "sk-fake-test-key-123456"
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
PROMPT = "Fix add() in calc.py.\n"

# The fake harness: argv = [mode, prompt]. It records what it saw in seen.json.
FAKE_HARNESS = f'''\
import json, os, subprocess, sys, time
from pathlib import Path

mode, prompt = sys.argv[1], sys.argv[2]
Path("seen.json").write_text(json.dumps({{
    "prompt": prompt,
    "files": sorted(str(p) for p in Path(".").rglob("*")),
    "key_in_env": os.environ.get("FAKE_KEY_ENV") == {FAKE_KEY!r},
}}))
print(json.dumps({{"type": "start", "key": os.environ.get("FAKE_KEY_ENV")}}), flush=True)
if mode == "fix":
    Path("calc.py").write_text({FIXED!r})
elif mode == "crash":
    sys.exit(3)
elif mode == "hang":
    # a grandchild that would write a marker later, unless the process group is killed
    subprocess.Popen([sys.executable, "-c", "import pathlib, sys, time; time.sleep(3); "
                      "pathlib.Path(sys.argv[1]).write_text('alive')", sys.argv[3]])
    time.sleep(60)
'''

MODEL_CFG = {
    "endpoint": {"base_url": "http://127.0.0.1:9"},
    "model": {"id": "fake-model:bench", "context_window": 1000, "max_output_tokens": 100},
    "thinking": {"enabled": True, "effort": "high"},
}


@pytest.fixture
def task(tmp_path: Path) -> Path:
    t = tmp_path / "tasks" / "calc-easy"
    (t / "repo").mkdir(parents=True)
    (t / "repo" / "calc.py").write_text(BUGGY)
    (t / "hidden_tests").mkdir()
    (t / "hidden_tests" / "test_calc.py").write_text(HIDDEN)
    (t / "reference").mkdir()
    (t / "reference" / "calc.py").write_text(FIXED)
    (t / "prompt.md").write_text(PROMPT)
    (t / "task.toml").write_text('id = "calc-easy"\ncategory = "bug-fix"\ndifficulty = "easy"\n'
                                 'time_limit_s = 600\ndescription = "x"\n')
    return t


def fake(tmp_path: Path, mode: str, *extra: str) -> dict:
    script = tmp_path / "fake_harness.py"
    script.write_text(FAKE_HARNESS)
    return {"binary": sys.executable, "args": [str(script), mode, "{prompt}", *extra],
            "key_env": "FAKE_KEY_ENV", "env": {}}


def go(tmp_path, task, h, **kw) -> tuple[dict, Path]:
    out_dir = tmp_path / "out"
    row = run.run_one("fake", h, MODEL_CFG, FAKE_KEY, task, 1, out_dir, version="fake 1.0", **kw)
    return row, out_dir


def test_fixing_harness_passes(tmp_path, task):
    row, out_dir = go(tmp_path, task, fake(tmp_path, "fix"))
    assert row["status"] == "ok" and row["exit_code"] == 0
    assert row["passed"] is True and (row["tests_passed"], row["tests_total"]) == (2, 2)
    assert set(run.FIELDS) == set(row)
    assert row["task_id"] == "calc-easy" and row["category"] == "bug-fix" and row["difficulty"] == "easy"
    assert row["tokens_in"] is None and row["harness_version"] == "fake 1.0"


def test_harness_sees_only_repo_and_prompt(tmp_path, task):
    _, out_dir = go(tmp_path, task, fake(tmp_path, "noop"))
    seen = json.loads((out_dir / "workdir" / "seen.json").read_text())
    assert seen["prompt"] == PROMPT
    assert seen["files"] == ["calc.py"]  # no hidden_tests/, reference/, task.toml or prompt.md
    assert seen["key_in_env"] is True


def test_unfixed_code_fails(tmp_path, task):
    row, _ = go(tmp_path, task, fake(tmp_path, "noop"))
    assert row["status"] == "ok" and row["passed"] is False
    assert (row["tests_passed"], row["tests_total"]) == (1, 2)


def test_nonzero_exit_is_crash(tmp_path, task):
    row, _ = go(tmp_path, task, fake(tmp_path, "crash"))
    assert row["status"] == "crash" and row["exit_code"] == 3 and row["passed"] is False


def test_missing_binary_is_crash(tmp_path, task):
    h = fake(tmp_path, "noop") | {"binary": str(tmp_path / "no-such-harness")}
    row, out_dir = go(tmp_path, task, h)
    assert row["status"] == "crash" and row["exit_code"] is None
    assert "FileNotFoundError" in (out_dir / "stderr.txt").read_text()


def test_timeout_kills_process_group(tmp_path, task, monkeypatch):
    monkeypatch.setattr(run, "KILL_GRACE_S", 1)
    marker = tmp_path / "grandchild-alive"
    start = time.monotonic()
    row, _ = go(tmp_path, task, fake(tmp_path, "hang", str(marker)), time_limit_s=1)
    assert row["status"] == "timeout" and row["exit_code"] is None
    assert time.monotonic() - start < 15
    time.sleep(3.5)  # the grandchild would have written the marker by now
    assert not marker.exists()


def test_key_is_redacted_from_transcript(tmp_path, task):
    _, out_dir = go(tmp_path, task, fake(tmp_path, "noop"))
    text = (out_dir / "transcript.jsonl").read_text()
    assert FAKE_KEY not in text and "<REDACTED>" in text
    assert not list(out_dir.glob("*.raw"))


def test_workdir_is_outside_repo_and_cleaned_up(tmp_path, task, monkeypatch):
    made = []
    real = run.tempfile.mkdtemp
    monkeypatch.setattr(run.tempfile, "mkdtemp", lambda *a, **kw: made.append(real(*a, **kw)) or made[-1])
    go(tmp_path, task, fake(tmp_path, "noop"))
    assert made and not Path(made[0]).resolve().is_relative_to(run.ROOT)
    assert not Path(made[0]).exists()


def test_resume_skips_done_rows(tmp_path):
    out = tmp_path / "r.jsonl"
    out.write_text(json.dumps({"harness": "pi", "task_id": "a", "attempt": 1}) + "\n")
    todo = run.plan_runs(["a", "b"], ["pi", "claude"], 2, run.load_done(out))
    assert ("pi", "a", 1) not in {(h, t, a) for a, t, h in todo}
    assert len(todo) == 7
    assert todo[:3] == [(1, "a", "claude"), (1, "b", "pi"), (1, "b", "claude")]
