"""Phase 3 runner: run each harness on each task, grade with the hidden tests, write one JSONL row per run.

Usage:
    uv run runner/run.py --tasks bug-fix-easy refactor-medium --attempts 1 --out results/trial.jsonl
    uv run runner/run.py --attempts 3 --out results/full.jsonl      # all tasks
    uv run runner/run.py --dry-run --tasks bug-fix-easy             # no key, no network: print commands

Each run:
  1. copies the task's repo/ into a fresh workdir under $TMPDIR (outside this repo, so no
     harness finds our AGENTS.md / CLAUDE.md), with a fresh, empty harness state dir
  2. launches the harness unattended with prompt.md as the prompt, in its own process group,
     with the task's time limit; on timeout the whole group is killed
  3. grades the workdir with the hidden tests (never copied into the workdir)
  4. appends one row to --out and saves the transcript plus the final workdir under runs/

Rows already in --out (same harness, task, attempt) are skipped, so a stopped run can be
resumed by running the same command again.

Order: attempt -> task -> harness, so both harnesses see the endpoint at about the same time.

`status` is ok, timeout (killed at the time limit) or crash (non-zero exit, or the harness
could not start). `passed` is true only if all hidden tests pass AND the run did not time out
(decided 2026-12-11). A timed-out run is still graded, so tests_passed/tests_total show how far
it got, but it never counts as passed.

Nothing saved under runs/ (transcripts, stderr, the final workdir, results rows) contains the
API key or the endpoint URL/hostname: they are replaced with <REDACTED> and <ENDPOINT>.
Raw harness output is written to the temp dir outside the repo and only scrubbed copies are kept.

Run the real mode yourself (in your terminal, or `! uv run runner/run.py ...` in a session).
Agents must not trigger the Keychain lookup.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from smoke import build_launch, endpoint_strings, load_config, probe, read_key, redact
from validate_tasks import TASKS_DIR, find_tasks, run_hidden_tests

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
HARNESSES = ("pi", "claude")
KILL_GRACE_S = 10  # SIGTERM first, SIGKILL after this many seconds

FIELDS = (
    "harness", "model", "task_id", "category", "difficulty", "attempt", "passed",
    "tests_passed", "tests_total", "duration_s", "tokens_in", "tokens_out", "tool_calls",
    "status", "transcript_path",
    # extra context, not in the AGENTS.md list
    "harness_version", "exit_code", "time_limit_s", "started_at",
)


# --- process handling ---------------------------------------------------------------

def kill_group(p: subprocess.Popen) -> None:
    """SIGTERM the process group, then SIGKILL whatever is left after KILL_GRACE_S.

    The leader is reaped with poll() while waiting: on macOS, killpg() on a group whose
    only member is an unreaped zombie fails with EPERM instead of ESRCH.
    """
    def signal_group(sig: int) -> bool:
        """Send sig; False once the group is gone."""
        try:
            os.killpg(p.pid, sig)
        except ProcessLookupError:
            return False
        except PermissionError:
            return p.poll() is None  # zombie-only group counts as gone
        return True

    if not signal_group(signal.SIGTERM):
        return
    deadline = time.monotonic() + KILL_GRACE_S
    while time.monotonic() < deadline:
        p.poll()
        if not signal_group(0):
            return
        time.sleep(0.2)
    signal_group(signal.SIGKILL)


def run_child(cmd: list[str], env: dict, cwd: Path, timeout_s: float, stdout_path: Path,
              stderr_path: Path) -> tuple[int | None, float, str | None]:
    """Run cmd with output streamed to files. Returns (exit code or None on timeout, seconds, start error)."""
    start = time.monotonic()
    with stdout_path.open("w") as out, stderr_path.open("w") as err:
        try:
            p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                 start_new_session=True)
        except OSError as e:
            return None, time.monotonic() - start, f"{type(e).__name__}: {e.strerror or e}"
        try:
            code: int | None = p.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            code = None
        except BaseException:  # Ctrl-C: don't leave a harness running
            kill_group(p)
            raise
        duration = time.monotonic() - start
        kill_group(p)  # also reaps anything the harness left running in the background
        p.wait()
    return code, duration, None


def harness_version(h: dict) -> str | None:
    try:
        r = subprocess.run([h["binary"], "--version"], capture_output=True, text=True, timeout=30,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (r.stdout.strip() or r.stderr.strip()).splitlines()[0] if r.returncode == 0 else None


def scrub_tree(root: Path, key: str, endpoint: list[str]) -> bool:
    """Redact the key and endpoint strings in every file under root, in place. True if the key was found."""
    found = False
    needles = [s.encode() for s in ([key] if key else []) + list(endpoint)]
    for f in root.rglob("*"):
        if f.is_symlink() or not f.is_file():
            continue
        data = f.read_bytes()
        if not any(n in data for n in needles):
            continue
        if key and key.encode() in data:
            found = True
            data = data.replace(key.encode(), b"<REDACTED>")
        for s in endpoint:
            data = data.replace(s.encode(), b"<ENDPOINT>")
        f.write_bytes(data)
    return found


# --- metrics from transcripts -------------------------------------------------------
#
# tokens_in  = every input token the model processed, summed over all requests, cached or not
#              (Pi: input + cacheRead + cacheWrite per assistant message;
#               Claude Code: input + cache_creation_input + cache_read_input from the final result event)
# tokens_out = output tokens, thinking included (both harnesses report it that way)
# tool_calls = tool calls the model made (Pi: tool_execution_start events;
#              Claude Code: distinct tool_use blocks, subagents included)
# A value is null when the transcript doesn't contain it. Claude Code reports usage only in its
# final "result" event, so a Claude run killed at the time limit has null tokens.

def _events(transcript: str) -> list[dict]:
    out = []
    for line in transcript.splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


def pi_metrics(events: list[dict]) -> dict:
    usages = [e["message"]["usage"] for e in events
              if e.get("type") == "message_end" and e.get("message", {}).get("role") == "assistant"
              and isinstance(e["message"].get("usage"), dict)]
    tokens_in = tokens_out = None
    if usages:
        tokens_in = sum(u.get("input", 0) + u.get("cacheRead", 0) + u.get("cacheWrite", 0) for u in usages)
        tokens_out = sum(u.get("output", 0) for u in usages)
    tool_calls = sum(e.get("type") == "tool_execution_start" for e in events) if events else None
    return {"tokens_in": tokens_in, "tokens_out": tokens_out, "tool_calls": tool_calls}


def claude_metrics(events: list[dict]) -> dict:
    results = [e for e in events if e.get("type") == "result" and isinstance(e.get("usage"), dict)]
    tokens_in = tokens_out = None
    if results:
        u = results[-1]["usage"]
        tokens_in = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                     + u.get("cache_read_input_tokens", 0))
        tokens_out = u.get("output_tokens", 0)
    tool_ids = set()
    for e in events:
        if e.get("type") == "assistant":
            for i, c in enumerate(e.get("message", {}).get("content") or []):
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    tool_ids.add(c.get("id") or (id(e), i))
    return {"tokens_in": tokens_in, "tokens_out": tokens_out, "tool_calls": len(tool_ids) if events else None}


def parse_metrics(name: str, transcript: str) -> dict:
    events = _events(transcript)
    if name == "pi":
        return pi_metrics(events)
    if name == "claude":
        return claude_metrics(events)
    return {"tokens_in": None, "tokens_out": None, "tool_calls": None}


# --- one run --------------------------------------------------------------------------

def run_one(name: str, h: dict, model_cfg: dict, key: str, task_dir: Path, attempt: int,
            out_dir: Path, version: str | None = None, time_limit_s: float | None = None) -> dict:
    """Run one harness on one task once and return the results row."""
    meta = tomllib.loads((task_dir / "task.toml").read_text())
    prompt = (task_dir / "prompt.md").read_text()
    limit = time_limit_s if time_limit_s is not None else meta["time_limit_s"]
    out_dir.mkdir(parents=True, exist_ok=True)

    tmp = Path(tempfile.mkdtemp(prefix=f"bench-{name}-{meta['id']}-{attempt}-"))
    workdir, state_dir = tmp / "work", tmp / "state"
    try:
        shutil.copytree(task_dir / "repo", workdir)  # only repo/: never hidden_tests/ or reference/
        state_dir.mkdir()
        base_url = model_cfg["endpoint"]["base_url"].rstrip("/")
        cmd, env = build_launch(name, model_cfg, h, key, prompt, state_dir, base_url)

        started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # Raw output stays in tmp (outside the repo); only scrubbed copies go to out_dir.
        stdout_path, stderr_path = tmp / "stdout.raw", tmp / "stderr.raw"
        code, duration, start_error = run_child(cmd, env, workdir, limit, stdout_path, stderr_path)
        hide = endpoint_strings(base_url)

        leaked = False
        for raw, final in ((stdout_path, out_dir / "transcript.jsonl"), (stderr_path, out_dir / "stderr.txt")):
            text, hit = redact(raw.read_text(errors="replace"), key, hide)
            leaked |= hit
            final.write_text(text)
        if start_error:
            (out_dir / "stderr.txt").write_text(start_error + "\n")

        grade = run_hidden_tests(workdir, task_dir / "hidden_tests")
        shutil.copytree(workdir, out_dir / "workdir", symlinks=True)  # final state, for failure analysis
        leaked |= scrub_tree(out_dir / "workdir", key, hide)
        (out_dir / "grade.txt").write_text(redact(grade.output, key, hide)[0])
        if leaked:
            print(f"WARNING: {name} run contained the API key; redacted before saving.", file=sys.stderr)

        if start_error:
            status = "crash"
        elif code is None:
            status = "timeout"
        else:
            status = "ok" if code == 0 else "crash"
        return {
            "harness": name,
            "model": model_cfg["model"]["id"],
            "task_id": meta["id"],
            "category": meta["category"],
            "difficulty": meta["difficulty"],
            "attempt": attempt,
            "passed": grade.all_passed and status != "timeout",
            "tests_passed": grade.passed,
            "tests_total": grade.total,
            "duration_s": round(duration, 1),
            **parse_metrics(name, (out_dir / "transcript.jsonl").read_text()),
            "status": status,
            "transcript_path": str((out_dir / "transcript.jsonl").relative_to(ROOT))
            if out_dir.is_relative_to(ROOT) else str(out_dir / "transcript.jsonl"),
            "harness_version": version,
            "exit_code": code,
            "time_limit_s": limit,
            "started_at": started_at,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)  # workdir copy is saved; state dir (Pi models.json) goes


# --- batch ----------------------------------------------------------------------------

def load_done(out: Path) -> set[tuple[str, str, int]]:
    if not out.exists():
        return set()
    done = set()
    for line in out.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            done.add((r["harness"], r["task_id"], r["attempt"]))
    return done


def plan_runs(task_ids: list[str], harnesses: list[str], attempts: int,
              done: set[tuple[str, str, int]]) -> list[tuple[int, str, str]]:
    """(attempt, task_id, harness) in run order, minus the ones already done."""
    return [(a, t, h) for a in range(1, attempts + 1) for t in task_ids for h in harnesses
            if (h, t, a) not in done]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tasks", nargs="+", help="task ids (default: every task in tasks/)")
    ap.add_argument("--harnesses", nargs="+", choices=HARNESSES, default=list(HARNESSES))
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--out", type=Path, help="results JSONL (appended to; existing rows are skipped)")
    ap.add_argument("--dry-run", action="store_true", help="no key, no network; print what would run")
    args = ap.parse_args()

    all_tasks = {p.name: p for p in find_tasks(TASKS_DIR)}
    task_ids = args.tasks or sorted(all_tasks)
    unknown = [t for t in task_ids if t not in all_tasks]
    if unknown:
        print(f"unknown task id(s): {', '.join(unknown)}")
        return 2
    if not args.dry_run and not args.out:
        ap.error("--out is required (except with --dry-run)")

    model_cfg, harness_cfg = load_config()
    out = args.out.resolve() if args.out else None
    done = load_done(out) if out else set()
    todo = plan_runs(task_ids, args.harnesses, args.attempts, done)
    print(f"{len(todo)} runs to do ({len(done)} already in {args.out})" if out else f"{len(todo)} runs")

    if args.dry_run:
        with tempfile.TemporaryDirectory() as state:
            for attempt, task_id, name in todo:
                limit = tomllib.loads((all_tasks[task_id] / "task.toml").read_text())["time_limit_s"]
                cmd, _ = build_launch(name, model_cfg, harness_cfg[name], "<key>", "<prompt.md>",
                                      Path(state), "<base_url>")
                print(f"[dry-run] attempt {attempt}  {task_id:<20} {name:<7} limit {limit}s  {' '.join(cmd)}")
        return 0

    key = read_key(model_cfg["endpoint"]["keychain_service"])
    p = probe(model_cfg, key)
    print(f"endpoint  /v1/models={p['models_status']}  alias {model_cfg['model']['id']!r} "
          f"{'found' if p['alias_ok'] else 'MISSING'}  /v1/messages={p['messages_status']}", flush=True)
    if not p["alias_ok"]:
        print("FAIL: model alias not found on the endpoint; not starting.")
        return 1

    versions = {n: harness_version(harness_cfg[n]) for n in args.harnesses}
    batch = time.strftime("%Y%m%d-%H%M%S")
    out.parent.mkdir(parents=True, exist_ok=True)
    for i, (attempt, task_id, name) in enumerate(todo, 1):
        out_dir = RUNS_DIR / batch / f"{name}-{task_id}-{attempt}"
        print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(todo)} {name} {task_id} attempt {attempt} ...", flush=True)
        row = run_one(name, harness_cfg[name], model_cfg, key, all_tasks[task_id], attempt, out_dir,
                      versions[name])
        line, leaked = redact(json.dumps(row), key, endpoint_strings(model_cfg["endpoint"]["base_url"]))
        if leaked:
            print("FAIL: API key found in a results row; stopping.", file=sys.stderr)
            return 1
        with out.open("a") as f:
            f.write(line + "\n")
        print(f"    {row['status']:<7} {'PASS' if row['passed'] else 'FAIL'}  "
              f"{row['tests_passed']}/{row['tests_total']} tests  {row['duration_s']:.0f}s", flush=True)
    print(f"done: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
