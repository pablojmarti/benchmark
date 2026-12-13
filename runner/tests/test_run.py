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
print(json.dumps({{"type": "start", "key": os.environ.get("FAKE_KEY_ENV"),
                  "url": os.environ.get("FAKE_URL")}}), flush=True)
print("connecting to " + os.environ.get("FAKE_URL", "").split("//")[-1].split(":")[0], file=sys.stderr)
print(json.dumps({{"type": "log", "path": "/Users/someone/project/x.py"}}), flush=True)
Path("notes.txt").write_text("endpoint " + os.environ.get("FAKE_URL", "") + " key " + os.environ.get("FAKE_KEY_ENV", ""))
if mode == "fix":
    Path("calc.py").write_text({FIXED!r})
elif mode == "crash":
    sys.exit(3)
elif mode == "peek":  # try to read each path in argv[3:]; record what worked
    got = {{}}
    for p in sys.argv[3:]:
        try:
            got[p] = Path(p).read_text()
        except OSError as e:
            got[p] = type(e).__name__
    Path("peek.json").write_text(json.dumps(got))
elif mode == "stale":  # what is lying around in the workdir root from an earlier run?
    Path("stale.json").write_text(json.dumps(sorted(p.name for p in Path("..").iterdir())))
elif mode == "hang":
    Path("calc.py").write_text({FIXED!r})  # correct code, but the run never finishes
    # a grandchild that would write a marker later, unless the process group is killed
    subprocess.Popen([sys.executable, "-c", "import pathlib, sys, time; time.sleep(3); "
                      "pathlib.Path(sys.argv[1]).write_text('alive')", sys.argv[3]])
    time.sleep(60)
'''

MODEL_CFG = {
    "endpoint": {"base_url": "http://bench-endpoint.example.invalid:8000"},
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
            "key_env": "FAKE_KEY_ENV", "env": {"FAKE_URL": MODEL_CFG["endpoint"]["base_url"]}}


def go(tmp_path, task, h, **kw) -> tuple[dict, Path]:
    """run_one with the workdir under tmp_path and the sandbox denying the tasks/ dir.

    (The real deny path, the repo, holds the venv's python, which the fake harness runs on.)
    """
    out_dir = tmp_path / "out"
    kw = {"work_root": tmp_path / "hrun", "deny": task.parent} | kw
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
    assert row["status"] == "crash" and row["exit_code"] not in (None, 0)  # sandbox-exec can't exec it
    assert "no-such-harness" in (out_dir / "stderr.txt").read_text()


def test_missing_sandbox_exec_is_crash(tmp_path, task, monkeypatch):
    monkeypatch.setattr(run, "SANDBOX_EXEC", str(tmp_path / "no-sandbox-exec"))
    row, out_dir = go(tmp_path, task, fake(tmp_path, "fix"))
    assert row["status"] == "crash" and row["exit_code"] is None and row["passed"] is False
    assert "FileNotFoundError" in (out_dir / "stderr.txt").read_text()


def test_sandbox_blocks_the_denied_dir_only(tmp_path, task):
    hidden = task / "hidden_tests" / "test_calc.py"
    outside = tmp_path / "outside.txt"
    outside.write_text("ok")
    _, out_dir = go(tmp_path, task, fake(tmp_path, "peek", str(hidden), str(task / "reference" / "calc.py"),
                                         str(outside)))
    got = json.loads((out_dir / "workdir" / "peek.json").read_text())
    assert got[str(hidden)] == "PermissionError"
    assert got[str(task / "reference" / "calc.py")] == "PermissionError"
    assert got[str(outside)] == "ok"


def test_sandbox_profile_denies_resolved_path():
    prof = run.sandbox_profile(Path("/tmp/x"))
    assert prof == '(version 1)(allow default)(deny file-read* file-write* (subpath "/private/tmp/x"))'
    assert run.sandboxed(["pi", "-p"], Path("/tmp/x"))[0] == run.SANDBOX_EXEC


def test_timeout_kills_process_group(tmp_path, task, monkeypatch):
    monkeypatch.setattr(run, "KILL_GRACE_S", 1)
    marker = tmp_path / "grandchild-alive"
    start = time.monotonic()
    row, _ = go(tmp_path, task, fake(tmp_path, "hang", str(marker)), time_limit_s=1)
    assert row["status"] == "timeout" and row["exit_code"] is None
    assert (row["tests_passed"], row["tests_total"]) == (2, 2)  # graded, but...
    assert row["passed"] is False                              # ...a timeout never passes
    assert time.monotonic() - start < 15
    time.sleep(3.5)  # the grandchild would have written the marker by now
    assert not marker.exists()


def test_key_and_endpoint_never_saved(tmp_path, task):
    _, out_dir = go(tmp_path, task, fake(tmp_path, "noop"))
    assert "<REDACTED>" in (out_dir / "transcript.jsonl").read_text()
    assert "<ENDPOINT>" in (out_dir / "stderr.txt").read_text()
    assert "<ENDPOINT>" in (out_dir / "workdir" / "notes.txt").read_text()
    host = "bench-endpoint.example.invalid"
    for f in out_dir.rglob("*"):
        if f.is_file():
            data = f.read_bytes()
            assert FAKE_KEY.encode() not in data and host.encode() not in data, f
    assert not list(out_dir.rglob("*.raw"))


def test_default_workdir_is_short_fixed_and_outside_repo():
    assert run.WORK_ROOT == Path("/tmp/hrun")
    assert not run.WORK_ROOT.resolve().is_relative_to(run.ROOT)


def test_workdir_is_fixed_wiped_before_and_cleaned_up(tmp_path, task):
    root = tmp_path / "hrun"
    (root / "project").mkdir(parents=True)
    (root / "leftover.py").write_text("from an earlier run")
    _, out_dir = go(tmp_path, task, fake(tmp_path, "stale"))
    assert json.loads((out_dir / "workdir" / "stale.json").read_text()) == ["project", "state",
                                                                          "stderr.raw", "stdout.raw"]
    assert not root.exists()


def test_resume_skips_done_rows(tmp_path):
    out = tmp_path / "r.jsonl"
    out.write_text(json.dumps({"harness": "pi", "task_id": "a", "attempt": 1}) + "\n")
    todo = run.plan_runs(["a", "b"], ["pi", "claude"], 2, run.load_done(out))
    assert ("pi", "a", 1) not in {(h, t, a) for a, t, h in todo}
    assert len(todo) == 7
    assert todo[:3] == [(1, "a", "claude"), (1, "b", "pi"), (1, "b", "claude")]


# --- metrics ---------------------------------------------------------------------------
# Fixtures are real smoke-test transcripts (hello.py), trimmed to the fields the parser reads.

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_pi_metrics_from_real_transcript():
    m = run.parse_metrics("pi", (FIXTURES / "pi_hello.jsonl").read_text())
    # 3 requests: input 1576 / 93+1571 cached / 70+1659 cached; output 67 + 45 + 29
    assert m == {"tokens_in": 4969, "tokens_out": 141, "tool_calls": 2}


def test_claude_metrics_from_real_transcript():
    m = run.parse_metrics("claude", (FIXTURES / "claude_hello.jsonl").read_text())
    assert m == {"tokens_in": 4400 + 32605, "tokens_out": 403, "tool_calls": 2}


def test_claude_killed_before_result_has_null_tokens():
    lines = (FIXTURES / "claude_hello.jsonl").read_text().splitlines()[:-1]  # no final result event
    m = run.parse_metrics("claude", "\n".join(lines) + "\n")
    assert m == {"tokens_in": None, "tokens_out": None, "tool_calls": 2}


def test_pi_cut_off_mid_run_counts_what_finished():
    lines = (FIXTURES / "pi_hello.jsonl").read_text().splitlines()
    cut = next(i for i, l in enumerate(lines) if '"turn_start"' in l and i > 3)  # after the first turn
    m = run.parse_metrics("pi", "\n".join(lines[:cut]) + "\npartial line {")
    assert m == {"tokens_in": 1576, "tokens_out": 67, "tool_calls": 1}


@pytest.mark.parametrize("name", ["pi", "claude", "fake"])
def test_empty_transcript_is_all_null(name):
    assert run.parse_metrics(name, "") == {"tokens_in": None, "tokens_out": None, "tool_calls": None}


# --- public transcripts, home paths, --check -------------------------------------------

def test_public_transcript_is_scrubbed_and_row_points_to_it(tmp_path, task):
    pub = tmp_path / "results" / "transcripts" / "trial"
    row, out_dir = go(tmp_path, task, fake(tmp_path, "fix"), public_dir=pub)
    public = pub / "fake-calc-easy-1.jsonl"
    assert public.is_file() and row["transcript_path"] == str(public)
    for f in [public, *out_dir.rglob("*")]:
        if f.is_file():
            text = f.read_text(errors="replace")
            assert FAKE_KEY not in text and "bench-endpoint.example.invalid" not in text, f
            assert "/Users/someone" not in text, f
    assert "/Users/<USER>/project" in public.read_text()


def test_scrub_home_paths_is_idempotent():
    text, _ = run.scrub('"/Users/alice/a" /home/bob/b', "", [])
    assert text == '"/Users/<USER>/a" /home/<USER>/b'
    assert run.scrub(text, "", [])[0] == text


@pytest.mark.parametrize("name", ["pi", "claude"])
def test_compact_transcript_keeps_metrics(name):
    full = (FIXTURES / f"{name}_hello.jsonl").read_text()
    noisy = full + json.dumps({"type": "message_update", "usage": {}}) + "\n" + \
        json.dumps({"type": "system", "subtype": "thinking_tokens"}) + "\n"
    compact = run.compact_transcript(name, noisy)
    assert run.parse_metrics(name, compact) == run.parse_metrics(name, full)
    dropped = '"message_update"' if name == "pi" else '"thinking_tokens"'
    assert dropped not in compact


def test_key_fingerprint_finds_embedded_key_only():
    fp = run.key_fingerprint(FAKE_KEY)
    assert FAKE_KEY not in json.dumps(fp)
    assert run.contains_key('{"h": "Bearer ' + FAKE_KEY + '"}', fp)
    assert not run.contains_key(FAKE_KEY[:-1] + "X", fp)
    assert not run.contains_key("", fp)


def _results(tmp_path: Path, rows: list[dict]) -> Path:
    out = tmp_path / "res.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return out


def _row(tmp_path: Path, harness: str, task_id: str, attempt: int, **kw) -> dict:
    t = tmp_path / f"{harness}-{task_id}-{attempt}.jsonl"
    t.write_text(kw.pop("transcript", '{"type": "x"}\n'))
    return {f: None for f in run.FIELDS} | {"harness": harness, "task_id": task_id, "attempt": attempt,
                                            "status": "ok", "passed": True, "transcript_path": str(t)} | kw


def check(tmp_path, rows, fp=None, attempts=1):
    fp = fp if fp is not None else run.key_fingerprint(FAKE_KEY)
    return run.check(_results(tmp_path, rows), ["t1"], ["pi", "claude"], attempts,
                     ["http://bench-endpoint.example.invalid", "bench-endpoint.example.invalid"], fp)


def test_check_passes_complete_clean_file(tmp_path):
    assert check(tmp_path, [_row(tmp_path, "pi", "t1", 1), _row(tmp_path, "claude", "t1", 1)]) == []


def test_check_finds_missing_duplicate_and_bad_rows(tmp_path):
    rows = [_row(tmp_path, "pi", "t1", 1), _row(tmp_path, "pi", "t1", 1),
            _row(tmp_path, "pi", "t1", 2, status="timeout", passed=True)]
    problems = "\n".join(check(tmp_path, rows, attempts=2))
    assert "missing run ('claude', 't1', 1)" in problems
    assert "missing run ('claude', 't1', 2)" in problems
    assert "duplicate run ('pi', 't1', 1)" in problems
    assert "timed out but passed" in problems


@pytest.mark.parametrize("leak,msg", [
    (FAKE_KEY, "API key"),
    ("https://bench-endpoint.example.invalid/v1", "endpoint"),
    ("/Users/alice/x", "home-dir path"),
])
def test_check_finds_leaks_in_transcripts(tmp_path, leak, msg):
    rows = [_row(tmp_path, "pi", "t1", 1, transcript=json.dumps({"x": leak}) + "\n"),
            _row(tmp_path, "claude", "t1", 1)]
    problems = check(tmp_path, rows)
    assert len(problems) == 1 and msg in problems[0]


def test_check_without_fingerprint_fails(tmp_path):
    rows = [_row(tmp_path, "pi", "t1", 1), _row(tmp_path, "claude", "t1", 1)]
    problems = run.check(_results(tmp_path, rows), ["t1"], ["pi", "claude"], 1, [], None)
    assert len(problems) == 1 and "fingerprint" in problems[0]


def test_login_name_is_scrubbed_and_checked(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "USERNAME_RE", run.re.compile(r"(?<![A-Za-z0-9_.-])zed(?![A-Za-z0-9_-])"))
    text, _ = run.scrub("-rw-r--r--@ 1 zed  staff  516 README.md zedonk", "", [])
    assert text == "-rw-r--r--@ 1 <USER>  staff  516 README.md zedonk"
    rows = [_row(tmp_path, "pi", "t1", 1, transcript="drwxr-xr-x 1 zed staff\n"), _row(tmp_path, "claude", "t1", 1)]
    problems = check(tmp_path, rows)
    assert len(problems) == 1 and "login name" in problems[0]


# --- transcript audit --------------------------------------------------------------------

WORK = ["/tmp/hrun/project", "/private/tmp/hrun/project"]
REPO = ["/Users/<USER>/workspace/projects/benchmark"]


def _pi_call(tool, **args):
    return json.dumps({"type": "tool_execution_start", "toolName": tool, "args": args})


def _claude_call(tool, **inp):
    return json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": f"t{len(inp)}{tool}", "name": tool, "input": inp}]}})


def test_audit_flags_writes_outside_workdir():
    pi = "\n".join([_pi_call("write", path="/private/tmp/hrun/project/a.py"),
                    _pi_call("write", path="b.py"),
                    _pi_call("edit", path="/private/tmp/hrun/projec/c.py"),
                    _pi_call("read", path="/etc/hosts")])
    assert run.audit_transcript("pi", pi, WORK, REPO) == ["edit outside the workdir: /private/tmp/hrun/projec/c.py"]
    claude = "\n".join([_claude_call("Write", file_path="/tmp/hrun/project/x.py"),
                        _claude_call("Edit", file_path="/private/tmp/hrun/project2/x.py")])
    assert run.audit_transcript("claude", claude, WORK, REPO) == [
        "Edit outside the workdir: /private/tmp/hrun/project2/x.py"]


def test_audit_flags_repo_path():
    t = _pi_call("bash", command="find / -name x") + "\nfind: /Users/<USER>/workspace/projects/benchmark: denied\n"
    assert run.audit_transcript("pi", t, WORK, REPO) == ["mentions the benchmark repo path"]


def test_audit_reads_results_file(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    tp = tmp_path / "t.jsonl"
    tp.write_text(_pi_call("write", path="/tmp/elsewhere/a.py") + "\n")
    out = tmp_path / "r.jsonl"
    out.write_text(json.dumps({"harness": "pi", "task_id": "t1", "attempt": 2, "transcript_path": "t.jsonl"}) + "\n")
    assert run.audit(out) == ["pi t1 attempt 2: write outside the workdir: /tmp/elsewhere/a.py"]


def test_audit_flags_tmp_files_used_before_created():
    t = "\n".join([
        _pi_call("bash", command="printf 'a,b\\n1,2\\n' > /tmp/t.csv && python3 x.py /tmp/t.csv"),
        _pi_call("bash", command="cd /tmp && mkdir -p /tmp/verify && cp /private/tmp/hrun/project/s.py /tmp/verify/s.py"),
        _pi_call("read", path="/tmp/verify/s.py"),
        _pi_call("write", path="/tmp/scratch.py"),
        _pi_call("bash", command="python3 /tmp/scratch.py"),
        _pi_call("read", path="/tmp/old_from_last_run.py"),
        _pi_call("bash", command="ls /private/tmp/leftover/ && cat /private/tmp/leftover/x"),
    ])
    assert run.audit_transcript("pi", t, WORK, REPO) == [
        "write outside the workdir: /tmp/scratch.py",
        "used /tmp file it didn't create: /tmp/old_from_last_run.py",
        "used /tmp file it didn't create: /tmp/leftover",
    ]
