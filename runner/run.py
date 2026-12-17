"""Phase 3 runner: run each harness on each task, grade with the hidden tests, write one JSONL row per run.

Usage:
    uv run runner/run.py --tasks bug-fix-easy refactor-medium --attempts 1 --out results/trial.jsonl
    uv run runner/run.py --attempts 3 --out results/full.jsonl      # all tasks
    uv run runner/run.py --dry-run --tasks bug-fix-easy             # no key, no network: print commands
    uv run runner/run.py --check results/full.jsonl                 # verify a results file (no key, no network)
    uv run runner/run.py --check results/trial.jsonl --tasks a b c --attempts 1
    uv run runner/run.py --model-config config/model-qwen4.toml --harnesses pi --out results/qwen4.jsonl

Each run:
  1. wipes WORK_ROOT (/tmp/hrun) and copies the task's repo/ into WORK_ROOT/project, with a fresh,
     empty harness state dir. The path is short and fixed (decided 2026-12-12): with a long random
     $TMPDIR path the model often copied it wrong and wrote files outside the graded workdir.
     It is outside this repo, so no harness finds our AGENTS.md / CLAUDE.md.
  2. launches the harness unattended with prompt.md as the prompt, in its own process group,
     with the task's time limit; on timeout the whole group is killed. The harness runs under
     macOS sandbox-exec with one rule: no reads or writes under this repo (decided 2026-12-12,
     after a harness found and read hidden tests with `find /`). Everything else is allowed.
  3. grades the workdir with the hidden tests (never copied into the workdir)
  4. appends one row to --out
  5. saves a compact transcript to results/transcripts/<out name>/<harness>-<task>-<attempt>.jsonl
     (gitignored, local only), and the full transcript, stderr, grader output and final workdir under
     runs/<batch>/ (scratch, gitignored)

  6. deletes the scratch files the run left in /tmp, so the next run can't pick them up: only
     top-level /tmp entries that the run's own tool calls name and that didn't exist before it
     (added 2026-12-16; the Qwen3.6 and Qwen4 runs up to that date didn't have this cleanup)

Rows already in --out (same harness, task, attempt) are skipped, so a stopped run can be
resumed by running the same command again.

Order: attempt -> task -> harness, so both harnesses see the endpoint at about the same time.

`status` is ok, timeout (killed at the time limit) or crash (non-zero exit, or the harness
could not start). `passed` is true only if all hidden tests pass AND the run did not time out
(decided 2026-12-11). A timed-out run is still graded, so tests_passed/tests_total show how far
it got, but it never counts as passed.

Nothing the runner saves (results rows, transcripts, stderr, the final workdir) contains the API
key, the endpoint URL/hostname, a home-dir path or the login name: they become <REDACTED>,
<ENDPOINT>, /Users/<USER> and <USER>. Raw harness output is written to the temp dir outside the repo and only scrubbed
copies are kept. The compact transcript drops streaming deltas (Pi message_update,
Claude Code thinking_tokens) and Pi's repeated copies of messages (message_start, and the
messages inside turn_end / agent_end); every message, tool call and usage count is still there.

--check also prints warnings (they don't fail the check) for runs whose transcript writes or
edits a file outside the workdir, uses a /tmp file it didn't create first (it could be one an
earlier run left behind; also fires when the program under test creates the file), or mentions
this repo's path. Read the transcript to decide.

--check needs no key: the runner stores a fingerprint of the key (length + SHA-256, never the
key) in config/key-fingerprint.json (gitignored), and --check looks for any substring with
that fingerprint.

Run the real mode yourself (in your terminal, or `! uv run runner/run.py ...` in a session).
Agents must not trigger the Keychain lookup.
"""

from __future__ import annotations

import argparse
import fcntl
import getpass
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from benchconfig import MODEL_CONFIG
from smoke import build_launch, endpoint_strings, load_config, probe, read_key, redact
from validate_tasks import TASKS_DIR, find_tasks, run_hidden_tests

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
HARNESSES = ("pi", "claude")
KILL_GRACE_S = 10  # SIGTERM first, SIGKILL after this many seconds
FINGERPRINT = ROOT / "config/key-fingerprint.json"
STATUSES = ("ok", "timeout", "crash")
# Fixed, short workdir root, wiped before and after each run. One runner at a time (lock file).
WORK_ROOT = Path("/tmp/hrun")
WORK_LOCK = Path("/tmp/hrun.lock")
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
HOME_PATH = re.compile(r"/(Users|home)/(?!<USER>)[^/\s\"'\\<>:]+")
# The login name also shows up outside paths, e.g. as the owner column of `ls -l`.
USERNAME = os.environ.get("USER") or getpass.getuser()
USERNAME_RE = re.compile(r"(?<![A-Za-z0-9_.-])" + re.escape(USERNAME) + r"(?![A-Za-z0-9_-])")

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


def sandbox_profile(deny: Path) -> str:
    """sandbox-exec profile: allow everything except reading or writing under deny."""
    path = str(deny.resolve()).replace("\\", "\\\\").replace('"', '\\"')
    return f'(version 1)(allow default)(deny file-read* file-write* (subpath "{path}"))'


def sandboxed(cmd: list[str], deny: Path) -> list[str]:
    return [SANDBOX_EXEC, "-p", sandbox_profile(deny), *cmd]


def reset_work_root(root: Path) -> None:
    """Remove root, and Claude Code's per-cwd temp dir for root/project (task output files),
    so no run sees files from the one before."""
    slug = str((root / "project").resolve()).replace("/", "-")  # resolve: /tmp -> /private/tmp
    for d in (root, Path(f"/private/tmp/claude-{os.getuid()}") / slug):
        if d.is_symlink():
            d.unlink()
        elif d.exists():
            shutil.rmtree(d)


def tmp_entries(tmp: Path) -> set[str]:
    return {p.name for p in tmp.iterdir()}


def clean_tmp(name: str, transcript: str, before: set[str], tmp: Path = Path("/tmp")) -> list[str]:
    """Delete the top-level /tmp entries this run left behind; return their names.

    Other programs keep live files in /tmp, so "new since the run started" is not enough: the
    run's own tool calls must name the entry too. Sockets, pipes, other users' files and
    Claude Code's temp dirs are never touched, and a symlink is removed, not followed.
    """
    named = set()
    for _, args in tool_calls(name, _events(transcript)):
        for value in args.values():
            for ref in TMP_PATH.findall(value) if isinstance(value, str) else []:
                entry = re.match(r"/tmp/([\w.+-]+)", ref.removeprefix("/private"))
                named.add(entry[1].rstrip("."))
    removed = []
    for entry in sorted(named - before - {"", ".", "..", WORK_ROOT.name, WORK_LOCK.name}):
        p = tmp / entry
        try:
            st = p.lstat()
            if entry.startswith("claude-") or st.st_uid != os.getuid():
                continue
            if stat.S_ISDIR(st.st_mode):
                shutil.rmtree(p)
            elif stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
                p.unlink()
            else:
                continue
        except FileNotFoundError:
            continue
        except OSError as e:  # a leftover is not worth stopping an unattended batch
            print(f"WARNING: could not delete /tmp/{entry}: {e.strerror}", file=sys.stderr)
            continue
        removed.append(entry)
    return removed


def harness_version(h: dict) -> str | None:
    try:
        r = subprocess.run([h["binary"], "--version"], capture_output=True, text=True, timeout=30,
                           stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (r.stdout.strip() or r.stderr.strip()).splitlines()[0] if r.returncode == 0 else None


def scrub(text: str, key: str, endpoint: list[str]) -> tuple[str, bool]:
    """redact() (key, endpoint) plus home-dir paths and the login name. Returns (text, key_found)."""
    text, found = redact(text, key, endpoint)
    text = HOME_PATH.sub(r"/\1/<USER>", text)
    return USERNAME_RE.sub("<USER>", text), found


def scrub_tree(root: Path, key: str, endpoint: list[str]) -> bool:
    """scrub() every file under root, in place. True if the key was found."""
    found = False
    home = HOME_PATH.pattern.encode()
    for f in root.rglob("*"):
        if f.is_symlink() or not f.is_file():
            continue
        data = f.read_bytes()
        try:
            text = data.decode()
        except UnicodeDecodeError:  # binary: byte-level replace of key and endpoint only
            new = data
            if key and key.encode() in new:
                found = True
                new = new.replace(key.encode(), b"<REDACTED>")
            for s in endpoint:
                new = new.replace(s.encode(), b"<ENDPOINT>")
            new = re.sub(home, rb"/\1/<USER>", new)
            new = re.sub(USERNAME_RE.pattern.encode(), b"<USER>", new)
            if new != data:
                f.write_bytes(new)
            continue
        new_text, hit = scrub(text, key, endpoint)
        found |= hit
        if new_text != text:
            f.write_text(new_text)
    return found


def compact_transcript(name: str, transcript: str) -> str:
    """Drop streaming noise for the results copy; keep every message, tool call and usage count."""
    out = []
    for line in transcript.splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            out.append(line)  # keep non-JSON lines (errors, warnings) as they are
            continue
        if not isinstance(d, dict):
            out.append(line)
            continue
        t = d.get("type")
        if name == "pi" and t in ("message_update", "message_start"):
            continue  # deltas, and the start of a message that message_end repeats in full
        if name == "pi" and t in ("agent_end", "turn_end"):
            # agent_end repeats every message; turn_end repeats the turn's messages
            d = {k: v for k, v in d.items() if k not in ("messages", "message", "toolResults")}
            line = json.dumps(d)
        if name == "claude" and t == "system" and d.get("subtype") == "thinking_tokens":
            continue
        out.append(line)
    return "".join(l + "\n" for l in out)


# --- key fingerprint (lets --check find the key without knowing it) -----------------

def key_fingerprint(key: str) -> dict:
    extra = "".join(sorted({c for c in key if not c.isalnum()}))
    return {"length": len(key), "sha256": hashlib.sha256(key.encode()).hexdigest(),
            "charset": "[A-Za-z0-9" + re.escape(extra) + "]"}


def write_fingerprint(key: str) -> None:
    FINGERPRINT.write_text(json.dumps(key_fingerprint(key), indent=2) + "\n")


def contains_key(text: str, fp: dict) -> bool:
    """True if any substring of text has the key's length and SHA-256."""
    n, digest = fp["length"], fp["sha256"]
    for m in re.finditer(fp["charset"] + "{%d,}" % n, text):
        run = m.group()
        for i in range(len(run) - n + 1):
            if hashlib.sha256(run[i:i + n].encode()).hexdigest() == digest:
                return True
    return False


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
            out_dir: Path, version: str | None = None, time_limit_s: float | None = None,
            public_dir: Path | None = None, work_root: Path | None = None,
            deny: Path = ROOT) -> dict:
    """Run one harness on one task once and return the results row.

    out_dir gets the full scrubbed output (scratch). If public_dir is given, the compact
    transcript goes there and transcript_path points to it. The harness runs in
    work_root/project (default WORK_ROOT), sandboxed so it can't read or write under deny.
    """
    meta = tomllib.loads((task_dir / "task.toml").read_text())
    prompt = (task_dir / "prompt.md").read_text()
    limit = time_limit_s if time_limit_s is not None else meta["time_limit_s"]
    out_dir.mkdir(parents=True, exist_ok=True)

    tmp = work_root or WORK_ROOT
    reset_work_root(tmp)
    tmp.mkdir(parents=True)
    workdir, state_dir = tmp / "project", tmp / "state"
    stdout_path, stderr_path = tmp / "stdout.raw", tmp / "stderr.raw"
    before = tmp_entries(Path("/tmp"))
    try:
        shutil.copytree(task_dir / "repo", workdir)  # only repo/: never hidden_tests/ or reference/
        state_dir.mkdir()
        base_url = model_cfg["endpoint"]["base_url"].rstrip("/")
        cmd, env = build_launch(name, model_cfg, h, key, prompt, state_dir, base_url)
        cmd = sandboxed(cmd, deny)

        started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # Raw output stays in tmp (outside the repo); only scrubbed copies go to out_dir.
        code, duration, start_error = run_child(cmd, env, workdir, limit, stdout_path, stderr_path)
        hide = endpoint_strings(base_url)

        leaked = False
        for raw, final in ((stdout_path, out_dir / "transcript.jsonl"), (stderr_path, out_dir / "stderr.txt")):
            text, hit = scrub(raw.read_text(errors="replace"), key, hide)
            leaked |= hit
            final.write_text(text)
        if start_error:
            (out_dir / "stderr.txt").write_text(start_error + "\n")

        grade = run_hidden_tests(workdir, task_dir / "hidden_tests")
        shutil.copytree(workdir, out_dir / "workdir", symlinks=True)  # final state, for failure analysis
        leaked |= scrub_tree(out_dir / "workdir", key, hide)
        (out_dir / "grade.txt").write_text(scrub(grade.output, key, hide)[0])
        if leaked:
            print(f"WARNING: {name} run contained the API key; redacted before saving.", file=sys.stderr)

        transcript = out_dir / "transcript.jsonl"
        if public_dir is not None:
            public_dir.mkdir(parents=True, exist_ok=True)
            public = public_dir / f"{name}-{meta['id']}-{attempt}.jsonl"
            public.write_text(compact_transcript(name, transcript.read_text()))
            transcript = public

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
            "transcript_path": str(transcript.relative_to(ROOT)) if transcript.is_relative_to(ROOT)
            else str(transcript),
            "harness_version": version,
            "exit_code": code,
            "time_limit_s": limit,
            "started_at": started_at,
        }
    finally:
        if stdout_path.exists():
            clean_tmp(name, stdout_path.read_text(errors="replace"), before)
        reset_work_root(tmp)  # workdir copy is saved; state dir (Pi models.json) goes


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


def other_models(out: Path, model_id: str) -> set[str]:
    """Models already in a results file besides model_id. One results file holds one model."""
    if not out.exists():
        return set()
    return {json.loads(l)["model"] for l in out.read_text().splitlines() if l.strip()} - {model_id}


def plan_runs(task_ids: list[str], harnesses: list[str], attempts: int,
              done: set[tuple[str, str, int]]) -> list[tuple[int, str, str]]:
    """(attempt, task_id, harness) in run order, minus the ones already done."""
    return [(a, t, h) for a in range(1, attempts + 1) for t in task_ids for h in harnesses
            if (h, t, a) not in done]


def check(out: Path, task_ids: list[str], harnesses: list[str], attempts: int,
          endpoint: list[str], fp: dict | None) -> list[str]:
    """Return problems with a results file: missing/duplicate/unexpected rows, bad fields, leaks."""
    problems: list[str] = []
    if not out.exists():
        return [f"{out} does not exist"]
    rows = []
    for n, line in enumerate(out.read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            problems.append(f"line {n}: not JSON")
    expected = {(h, t, a) for a in range(1, attempts + 1) for t in task_ids for h in harnesses}
    seen: dict[tuple, int] = {}
    files = [out]
    for r in rows:
        k = (r.get("harness"), r.get("task_id"), r.get("attempt"))
        seen[k] = seen.get(k, 0) + 1
        missing = [f for f in FIELDS if f not in r]
        if missing:
            problems.append(f"{k}: missing fields {missing}")
        if r.get("status") not in STATUSES:
            problems.append(f"{k}: bad status {r.get('status')!r}")
        if r.get("status") == "timeout" and r.get("passed"):
            problems.append(f"{k}: timed out but passed")
        tp = r.get("transcript_path")
        if not tp or not (ROOT / tp).is_file():
            problems.append(f"{k}: transcript missing ({tp})")
        else:
            files.append(ROOT / tp)
    problems += [f"missing run {k}" for k in sorted(expected - set(seen), key=str)]
    problems += [f"unexpected run {k}" for k in sorted(set(seen) - expected, key=str)]
    problems += [f"duplicate run {k} ({n} rows)" for k, n in seen.items() if n > 1]
    for f in files:
        text = f.read_text(errors="replace")
        rel = f.relative_to(ROOT) if f.is_relative_to(ROOT) else f
        if any(s in text for s in endpoint):
            problems.append(f"{rel}: contains the endpoint")
        if HOME_PATH.search(text):
            problems.append(f"{rel}: contains a home-dir path")
        if USERNAME_RE.search(text):
            problems.append(f"{rel}: contains the login name")
        if fp and contains_key(text, fp):
            problems.append(f"{rel}: contains the API key")
    if fp is None:
        problems.append(f"no key fingerprint at {FINGERPRINT.relative_to(ROOT)} (written by a real run), "
                        "so the key check could not run")
    print(f"{out.name}: {len(rows)} rows, {len(expected)} expected, {len(files) - 1} transcripts checked")
    return problems


# --- transcript audit (warnings, for --check) ----------------------------------------

WRITE_TOOLS = {"write", "edit", "multiedit", "notebookedit"}


def tool_calls(name: str, events: list[dict]) -> list[tuple[str, dict]]:
    """(tool name, arguments) for every tool call in a transcript."""
    calls = []
    for e in events:
        if name == "pi" and e.get("type") == "tool_execution_start":
            calls.append((str(e.get("toolName")), e.get("args") or {}))
        elif name == "claude" and e.get("type") == "assistant":
            for c in e.get("message", {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    calls.append((str(c.get("name")), c.get("input") or {}))
    return calls


TMP_PATH = re.compile(r"(?<![\w.-])(?:/private)?/tmp/[\w.+-][^\s'\"`;|&<>)(]*")
# A shell command creates a path if it is the target of one of these (heuristic).
CREATES = r"(?:>>?\s*|\btee\s+(?:-a\s+)?|\bmkdir\s+(?:-p\s+)?|\btouch\s+|\b(?:cp|mv)\s+(?:-\w+\s+)*\S+\s+|-o\s*)"


def _under(path: str, roots) -> bool:
    return any(path == r or path.startswith(r.rstrip("/") + "/") for r in roots)


def audit_transcript(name: str, transcript: str, workdirs: list[str], repo: list[str]) -> list[str]:
    """Warnings for a human to read:
    - writes/edits to absolute paths outside the workdir
    - /tmp paths the run used before creating them (could be a file an earlier run left behind)
    - any mention of the repo path
    """
    warnings = []
    norm = lambda p: p.removeprefix("/private")
    skip = [norm(w) for w in workdirs] + [f"/tmp/claude-{os.getuid()}"]  # Claude Code's own task output
    created: list[str] = []
    for tool, args in tool_calls(name, _events(transcript)):
        path = args.get("path") or args.get("file_path") or args.get("notebook_path")
        is_write = tool.lower() in WRITE_TOOLS and isinstance(path, str)
        if is_write and path.startswith("/") and not _under(path, workdirs):
            warnings.append(f"{tool} outside the workdir: {path}")
        if is_write:
            created.append(norm(path))
            continue
        cmd = args.get("command") if isinstance(args.get("command"), str) else ""
        refs = [path] if isinstance(path, str) else []
        refs += TMP_PATH.findall(cmd)
        for ref in refs:
            ref = norm(ref.rstrip("/.,:"))
            if not ref.startswith("/tmp/") or _under(ref, skip) or _under(ref, created):
                continue
            if cmd and re.search(CREATES + r"(?:/private)?" + re.escape(ref), cmd):
                created.append(ref)
            else:
                warnings.append(f"used /tmp file it didn't create: {ref}")
                created.append(ref)  # warn once per path
    if any(r in transcript for r in repo):
        warnings.append("mentions the benchmark repo path")
    return warnings


def audit(out: Path) -> list[str]:
    """Warnings for every run in a results file (see audit_transcript)."""
    work = str(WORK_ROOT / "project")
    workdirs = [work, str((WORK_ROOT / "project").resolve())]
    repo = sorted({str(ROOT), scrub(str(ROOT), "", [])[0]})
    warnings = []
    for line in out.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        tp = ROOT / (r.get("transcript_path") or "")
        if not tp.is_file():
            continue
        for w in audit_transcript(r["harness"], tp.read_text(errors="replace"), workdirs, repo):
            warnings.append(f"{r['harness']} {r['task_id']} attempt {r['attempt']}: {w}")
    return warnings


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tasks", nargs="+", help="task ids (default: every task in tasks/)")
    ap.add_argument("--harnesses", nargs="+", choices=HARNESSES, default=list(HARNESSES))
    ap.add_argument("--attempts", type=int, default=3)
    ap.add_argument("--out", type=Path, help="results JSONL (appended to; existing rows are skipped)")
    ap.add_argument("--dry-run", action="store_true", help="no key, no network; print what would run")
    ap.add_argument("--check", type=Path, metavar="RESULTS", help="verify a results file and its transcripts")
    ap.add_argument("--model-config", type=Path, default=MODEL_CONFIG,
                    help="locked model settings (default: config/model.toml)")
    args = ap.parse_args()

    all_tasks = {p.name: p for p in find_tasks(TASKS_DIR)}
    task_ids = args.tasks or sorted(all_tasks)
    unknown = [t for t in task_ids if t not in all_tasks]
    if unknown:
        print(f"unknown task id(s): {', '.join(unknown)}")
        return 2
    if not args.dry_run and not args.out and not args.check:
        ap.error("--out is required (except with --dry-run or --check)")

    model_cfg, harness_cfg = load_config(args.model_config)
    if args.check:
        fp = json.loads(FINGERPRINT.read_text()) if FINGERPRINT.exists() else None
        problems = check(args.check.resolve(), task_ids, args.harnesses, args.attempts,
                         endpoint_strings(model_cfg["endpoint"]["base_url"]), fp)
        for prob in problems:
            print(f"  - {prob}")
        if args.check.exists():
            warnings = audit(args.check.resolve())
            print(f"audit: {len(warnings)} warning(s) (not failures; read the transcript to judge)")
            for w in warnings:
                print(f"  ! {w}")
        print("OK" if not problems else f"FAIL: {len(problems)} problem(s)")
        return 0 if not problems else 1
    out = args.out.resolve() if args.out else None
    mixed = other_models(out, model_cfg["model"]["id"]) if out else set()
    if mixed:
        print(f"FAIL: {args.out} already holds runs of {', '.join(sorted(mixed))}; use another --out.")
        return 2
    done = load_done(out) if out else set()
    todo = plan_runs(task_ids, args.harnesses, args.attempts, done)
    print(f"{len(todo)} runs to do ({len(done)} already in {args.out})" if out else f"{len(todo)} runs")

    if args.dry_run:
        with tempfile.TemporaryDirectory() as state:
            for attempt, task_id, name in todo:
                limit = tomllib.loads((all_tasks[task_id] / "task.toml").read_text())["time_limit_s"]
                cmd, _ = build_launch(name, model_cfg, harness_cfg[name], "<key>", "<prompt.md>",
                                      Path(state), "<base_url>")
                cmd = [SANDBOX_EXEC, "-p", "<deny repo>", *cmd]
                print(f"[dry-run] attempt {attempt}  {task_id:<20} {name:<7} limit {limit}s  {' '.join(cmd)}")
        return 0

    lock = WORK_LOCK.open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # held until exit: one runner at a time
    except BlockingIOError:
        print(f"FAIL: another runner holds {WORK_LOCK}; not starting.")
        return 1
    key = read_key(model_cfg["endpoint"]["keychain_service"])
    write_fingerprint(key)
    p = probe(model_cfg, key)
    print(f"endpoint  /v1/models={p['models_status']}  alias {model_cfg['model']['id']!r} "
          f"{'found' if p['alias_ok'] else 'MISSING'}  /v1/messages={p['messages_status']}", flush=True)
    if not p["alias_ok"]:
        print("FAIL: model alias not found on the endpoint; not starting.")
        return 1

    versions = {n: harness_version(harness_cfg[n]) for n in args.harnesses}
    batch = time.strftime("%Y%m%d-%H%M%S")
    out.parent.mkdir(parents=True, exist_ok=True)
    public_dir = out.parent / "transcripts" / out.stem
    for i, (attempt, task_id, name) in enumerate(todo, 1):
        out_dir = RUNS_DIR / batch / f"{name}-{task_id}-{attempt}"
        print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(todo)} {name} {task_id} attempt {attempt} ...", flush=True)
        row = run_one(name, harness_cfg[name], model_cfg, key, all_tasks[task_id], attempt, out_dir,
                      versions[name], public_dir=public_dir)
        line, leaked = scrub(json.dumps(row), key, endpoint_strings(model_cfg["endpoint"]["base_url"]))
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
