"""Phase 5 report: rebuild the summary tables and charts in report/ from a results file.

Usage:
    uv run runner/report.py                                  # reads the default results file, writes report/
    uv run runner/report.py --results results/full.jsonl --out report

Default results file: results/full-regraded.jsonl if it exists, else results/full.jsonl.
The regraded file is full.jsonl with add-feature-hard regraded after its two crash tests were
fixed (user, 2026-12-16; see runner/regrade.py). summary.md lists every regraded run with its
original grade, and the per-harness table shows the pass count before the regrade too.

Reads only the results file and the compact transcripts it points to (results/transcripts/...).
Both are local only (gitignored). What it writes to report/ is aggregate numbers and run ids,
never transcript text, so report/ can be committed.

Caveats from the Phase 4 handoff, and how this script handles them:
  - tests_total == 0 means the grader timed out (no junit report). The run still FAILs, but its
    test counts are unknown, not 0/0. Flag: grader_timeout.
  - Claude Code reports tokens only in its final result event, so a run killed at the time limit
    has null tokens. Token stats leave those runs out and say how many were left out.
  - "Finished but hung": Claude Code emitted a successful result event, then a background task kept
    the process alive until the time limit. It stays a FAIL (a timeout never passes); the report
    also shows the time Claude Code said it was done. Flag: hung, field harness_done_s.
  - Output cap: the model spent the 32,768 output tokens on one reply (mostly thinking). Pi ends
    the run with stopReason "length"; Claude Code retries, then exits 1 with "...output token
    maximum". Flag: output_cap.
  - Claude Code can emit more than one result event in a run (a background task wakes it up after
    it first finished). Each result event's usage covers only its own segment, but run.py kept only
    the last one. This script sums all segments. Flag: tokens_fixed (the original values are kept
    in tokens_in_row / tokens_out_row).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Scratch dir of the run that counts (Phase 4 handoff). It holds each run's grader output, used
# for the "failing hidden tests" table. Gitignored; the table is skipped when it's missing.
FULL_RUN_BATCH = ROOT / "runs" / "20261212-181537"

HARNESSES = ["pi", "claude"]
LABEL = {"pi": "Pi", "claude": "Claude Code"}
CATEGORIES = ["bug-fix", "add-feature", "refactor", "from-scratch", "write-tests"]
DIFFICULTIES = ["easy", "medium", "hard"]
TASKS = [f"{c}-{d}" for c in CATEGORIES for d in DIFFICULTIES]

# Chart colours: reference palette slots 1 and 2 (validated: CVD dE 26.6, normal dE 35.2 on white).
# Orange is below 3:1 on white, so every chart carries visible labels and summary.md is the table view.
COLOR = {"pi": "#257de0", "claude": "#f47230"}
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e5e5e5"


# --- loading and caveat flags --------------------------------------------------------

def _events(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


# Claude Code tools that start or manage other agents or background work. The local model
# reaching for these is a harness effect worth counting (Pi has no such tools).
AGENT_TOOLS = ("Agent", "Task", "ScheduleWakeup", "ListAgents", "Monitor", "TaskOutput", "TaskStop",
               "BashOutput", "KillShell")


def tool_use(harness: str, events: list[dict]) -> dict:
    """Tool-result counts and the model's last text.

    bad_calls: the harness rejected the call (invalid arguments, edit text not found, reading a
    directory). failed_commands: a shell command ran and exited non-zero, usually the model's own
    test script failing, which is normal work, not a bad call.
    """
    results = bad = failed = 0
    agent_tools: dict[str, int] = {}
    last_text = ""
    if harness == "pi":
        for e in events:
            if e.get("type") == "tool_execution_end":
                results += 1
                if e.get("isError"):
                    if e.get("toolName") == "bash":
                        failed += 1
                    else:
                        bad += 1
            elif e.get("type") == "message_end" and e.get("message", {}).get("role") == "assistant":
                texts = [c.get("text", "") for c in e["message"].get("content") or []
                         if isinstance(c, dict) and c.get("type") == "text"]
                if texts and texts[-1].strip():
                    last_text = texts[-1]
    else:
        names = {}
        for e in events:
            if e.get("type") == "assistant":
                for c in e.get("message", {}).get("content") or []:
                    if isinstance(c, dict) and c.get("type") == "tool_use":
                        names[c.get("id")] = c.get("name")
                        if c.get("name") in AGENT_TOOLS:
                            agent_tools[c["name"]] = agent_tools.get(c["name"], 0) + 1
                    elif isinstance(c, dict) and c.get("type") == "text" and c.get("text", "").strip():
                        last_text = c["text"]
            elif e.get("type") == "user":
                for c in e.get("message", {}).get("content") or []:
                    if not (isinstance(c, dict) and c.get("type") == "tool_result"):
                        continue
                    results += 1
                    if c.get("is_error"):
                        body = c.get("content")
                        body = body if isinstance(body, str) else json.dumps(body)
                        if names.get(c.get("tool_use_id")) == "Bash" and "<tool_use_error>" not in body:
                            failed += 1
                        else:
                            bad += 1
    return {"tool_results": results, "bad_calls": bad, "failed_commands": failed,
            "agent_tools": agent_tools, "last_text": last_text}


def transcript_flags(harness: str, text: str | None) -> dict:
    """Caveat facts read from one compact transcript. None values mean "transcript not available"."""
    if text is None:
        return {"output_cap": None, "result_events": None, "harness_done_s": None,
                "result_success": None, "tokens_in_sum": None, "tokens_out_sum": None,
                "tool_results": None, "bad_calls": None, "failed_commands": None,
                "agent_tools": {}, "last_text": None}
    events = _events(text)
    if harness == "pi":
        cap = any(e.get("type") == "message_end" and e.get("message", {}).get("role") == "assistant"
                  and e["message"].get("stopReason") == "length" for e in events)
        return {"output_cap": cap, "result_events": None, "harness_done_s": None,
                "result_success": None, "tokens_in_sum": None, "tokens_out_sum": None,
                **tool_use(harness, events)}
    results = [e for e in events if e.get("type") == "result"]
    usages = [e["usage"] for e in results if isinstance(e.get("usage"), dict)]
    tin = sum(u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
              + u.get("cache_read_input_tokens", 0) for u in usages) if usages else None
    tout = sum(u.get("output_tokens", 0) for u in usages) if usages else None
    done = sum(e.get("duration_ms", 0) for e in results) / 1000 if results else None
    return {
        "output_cap": "output token maximum" in text,
        "result_events": len(results),
        "harness_done_s": round(done, 1) if done is not None else None,
        "result_success": bool(results) and all(e.get("subtype") == "success" and not e.get("is_error")
                                                for e in results),
        "tokens_in_sum": tin,
        "tokens_out_sum": tout,
        **tool_use(harness, events),
    }


def annotate(row: dict, text: str | None) -> dict:
    r = dict(row)
    f = transcript_flags(r["harness"], text)
    r["transcript_found"] = text is not None
    r["grader_timeout"] = r.get("tests_total") == 0
    if r["grader_timeout"]:
        r["tests_passed"] = r["tests_total"] = None  # unknown, not 0/0
    r["output_cap"] = f["output_cap"]
    r["hung"] = bool(r["harness"] == "claude" and r["status"] == "timeout" and f["result_success"])
    r["harness_done_s"] = f["harness_done_s"] if r["hung"] else None
    r["tokens_in_row"], r["tokens_out_row"] = r.get("tokens_in"), r.get("tokens_out")
    r["tokens_fixed"] = False
    if (f["result_events"] or 0) > 1 and f["tokens_in_sum"] is not None:
        r["tokens_in"], r["tokens_out"] = f["tokens_in_sum"], f["tokens_out_sum"]
        r["tokens_fixed"] = (r["tokens_in"], r["tokens_out"]) != (r["tokens_in_row"], r["tokens_out_row"])
    for k in ("tool_results", "bad_calls", "failed_commands", "agent_tools"):
        r[k] = f[k]
    r["cause"] = failure_cause(r, f["last_text"])
    return r


# --- why a run failed ----------------------------------------------------------------
#
# One cause per failed run, first match wins. Every rule reads only the results row and the
# transcript, so the classification is reproducible.
CAUSES = {
    "output-cap": "Output cap: one reply used all 32,768 output tokens (mostly thinking)",
    "hung": "Finished but hung: done, then a background task kept the harness alive",
    "timeout": "Timeout: still working at the time limit",
    "crash": "Crash: the harness exited with an error",
    "code-hangs": "Code hangs: the hidden tests hung on the run's code (grader timeout)",
    "stopped-mid-task": "Stopped mid-task: last message announces more work, then the run ends",
    "weak-tests": "Weak test suite: the model's tests miss at least one planted bug",
    "wrong-code": "Wrong code: finished and reported success, hidden tests found bugs",
}


def _announces_more_work(text: str | None) -> bool:
    t = (text or "").strip()
    return bool(t) and (t.endswith(":") or t.lower().startswith(("let me ", "now let me ", "i need to ")))


def failure_cause(r: dict, last_text: str | None) -> str | None:
    if r["passed"]:
        return None
    if r.get("output_cap"):
        return "output-cap"
    if r.get("hung"):
        return "hung"
    if r["status"] == "timeout":
        return "timeout"
    if r["status"] == "crash":
        return "crash"
    if r.get("grader_timeout"):
        return "code-hangs"
    if _announces_more_work(last_text):
        return "stopped-mid-task"
    if r.get("category") == "write-tests":
        return "weak-tests"
    return "wrong-code"


def load(results: Path, root: Path = ROOT) -> list[dict]:
    rows = []
    for line in results.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        tp = row.get("transcript_path")
        p = (root / tp) if tp else None
        text = p.read_text() if p and p.is_file() else None
        rows.append(annotate(row, text))
    return rows


def failing_tests(grade_output: str, keep_params: bool = False) -> list[str]:
    """Names of failed hidden tests. Parametrized ones are folded to their base name, unless
    keep_params (write-tests tasks: the parameter is the mutant that the suite missed)."""
    names = re.findall(r"^(?:FAILED|ERROR) \S*::(\S+)", grade_output, re.M)
    if not keep_params:
        names = [n.split("[", 1)[0] for n in names]
    return list(dict.fromkeys(names))


def attach_failing_tests(rows: list[dict], batch: Path | None) -> bool:
    """Add r["failing_tests"] from runs/<batch>/<run>/grade(-regrade).txt. False if batch is missing."""
    if not batch or not batch.is_dir():
        return False
    for r in rows:
        d = batch / f"{r['harness']}-{r['task_id']}-{r['attempt']}"
        g = d / ("grade-regrade.txt" if r.get("regraded") else "grade.txt")
        r["failing_tests"] = (failing_tests(g.read_text(), keep_params=r.get("category") == "write-tests")
                              if g.is_file() else None)
    return True


# --- aggregation ---------------------------------------------------------------------

def _median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def harness_summary(rows: list[dict]) -> dict:
    out = {}
    for h in HARNESSES:
        rs = [r for r in rows if r["harness"] == h]
        if not rs:
            continue
        out[h] = {
            "runs": len(rs),
            "passed": sum(r["passed"] for r in rs),
            "passed_original": sum(r.get("passed_original", r["passed"]) for r in rs),
            "ok": sum(r["status"] == "ok" for r in rs),
            "timeout": sum(r["status"] == "timeout" for r in rs),
            "crash": sum(r["status"] == "crash" for r in rs),
            "median_s": _median(r["duration_s"] for r in rs),
            "median_s_passed": _median(r["duration_s"] for r in rs if r["passed"]),
            "total_h": sum(r["duration_s"] for r in rs) / 3600,
            "median_tokens_in": _median(r["tokens_in"] for r in rs),
            "median_tokens_out": _median(r["tokens_out"] for r in rs),
            "tokens_null": sum(r["tokens_in"] is None for r in rs),
            "median_tool_calls": _median(r["tool_calls"] for r in rs),
            "output_cap": sum(bool(r["output_cap"]) for r in rs),
            "hung": sum(r["hung"] for r in rs),
            "grader_timeout": sum(r["grader_timeout"] for r in rs),
        }
    return out


def pass_counts(rows: list[dict], key: str) -> dict:
    """{(harness, key value): (passed, runs)}"""
    out: dict = {}
    for r in rows:
        k = (r["harness"], r[key])
        p, n = out.get(k, (0, 0))
        out[k] = (p + bool(r["passed"]), n + 1)
    return out


# --- summary.md ----------------------------------------------------------------------

def _fmt(x, nd=0):
    if x is None:
        return "–"
    if isinstance(x, float) and nd:
        return f"{x:,.{nd}f}"
    return f"{round(x):,}"


def _run_id(r):
    return f"{LABEL[r['harness']]} {r['task_id']} #{r['attempt']}"


def _order(r):
    t = TASKS.index(r["task_id"]) if r["task_id"] in TASKS else len(TASKS)
    return (t, r["task_id"], HARNESSES.index(r["harness"]) if r["harness"] in HARNESSES else 9, r["attempt"])


def summary_md(rows: list[dict], source: str) -> str:
    rows = sorted(rows, key=_order)
    hs = harness_summary(rows)
    present = [h for h in HARNESSES if h in hs]
    L = ["# Benchmark summary", "",
         f"Generated by `runner/report.py` from `{source}` ({len(rows)} runs). "
         "Do not edit by hand.", "",
         "## Per harness", "",
         "| | " + " | ".join(LABEL[h] for h in present) + " |",
         "|---|" + "---|" * len(present)]

    def line(name, f):
        L.append(f"| {name} | " + " | ".join(f(hs[h]) for h in present) + " |")

    line("Passed", lambda s: f"{s['passed']}/{s['runs']} ({100 * s['passed'] / s['runs']:.0f}%)")
    if any(r.get("regraded") for r in rows):
        line("Passed, before regrade", lambda s: f"{s['passed_original']}/{s['runs']}")
    line("Status", lambda s: f"{s['ok']} ok, {s['timeout']} timeout, {s['crash']} crash")
    line("Median time per run", lambda s: f"{_fmt(s['median_s'])} s")
    line("Median time, passed runs", lambda s: f"{_fmt(s['median_s_passed'])} s")
    line("Harness time, all runs", lambda s: f"{s['total_h']:.1f} h")
    line("Median tokens in", lambda s: _fmt(s["median_tokens_in"]))
    line("Median tokens out", lambda s: _fmt(s["median_tokens_out"]))
    line("Runs with no token count", lambda s: str(s["tokens_null"]))
    line("Median tool calls", lambda s: _fmt(s["median_tool_calls"]))
    line("Runs ended by output cap", lambda s: str(s["output_cap"]))
    line("Finished but hung", lambda s: str(s["hung"]))
    line("Grader timed out", lambda s: str(s["grader_timeout"]))
    L += ["", "Tokens in = every input token the model processed, cached or not, summed over requests. "
          "Tokens out include thinking.", ""]

    for title, key, order in (("By category", "category", CATEGORIES),
                              ("By difficulty", "difficulty", DIFFICULTIES),
                              ("By task", "task_id", TASKS)):
        pc = pass_counts(rows, key)
        L += [f"## {title} (passed / runs)", "",
              f"| {key} | " + " | ".join(LABEL[h] for h in present) + " |",
              "|---|" + "---|" * len(present)]
        for v in order:
            if any((h, v) in pc for h in present):
                L.append(f"| {v} | " + " | ".join("{}/{}".format(*pc[(h, v)]) if (h, v) in pc else "–"
                                                  for h in present) + " |")
        L.append("")

    L += ["## Why runs failed", "",
          "One cause per failed run, assigned by rules in `failure_cause()` (first match wins).", "",
          "| cause | " + " | ".join(LABEL[h] for h in present) + " | meaning |",
          "|---|" + "---|" * len(present) + "---|"]
    for c, meaning in CAUSES.items():
        counts = [sum(r["harness"] == h and r["cause"] == c for r in rows) for h in present]
        if any(counts):
            L.append(f"| {c} | " + " | ".join(map(str, counts)) + f" | {meaning.split(': ', 1)[1]} |")
    L.append("| **total failed** | " + " | ".join(
        str(sum(r["harness"] == h and not r["passed"] for r in rows)) for h in present) + " | |")
    L.append("")
    for c in ("stopped-mid-task", "timeout", "crash"):
        rs = [r for r in rows if r["cause"] == c]
        if rs:
            L.append(f"{c}: " + ", ".join(f"{_run_id(r)} ({_tests(r)})" for r in rs) + ".")
    L.append("")

    failed = [r for r in rows if not r["passed"]]
    if failed:
        L += ["<details><summary>Every failed run</summary>", "",
              "| run | cause | status | tests | tool calls |", "|---|---|---|---|---|"]
        L += [f"| {_run_id(r)} | {r['cause']} | {r['status']} | {_tests(r)} | {_fmt(r['tool_calls'])} |"
              for r in failed]
        L += ["", "</details>", ""]

    if any("failing_tests" in r for r in rows):
        L += ["## Failing hidden tests by task", "",
              "Failed runs that still ran tests (not output cap or code hangs). A test failing in every "
              "run of a task points at either a shared model blind spot or a task problem; each such "
              "case was checked against the prompt (see REPORT.md).", "",
              "| task | failed runs | tests failing most often (failed runs) |", "|---|---|---|"]
        for t in TASKS:
            rs = [r for r in rows if r["task_id"] == t and not r["passed"] and r.get("failing_tests")
                  and r["cause"] not in ("output-cap", "code-hangs")]
            if not rs:
                continue
            cnt: dict[str, int] = {}
            for r in rs:
                for n in r["failing_tests"]:
                    cnt[n] = cnt.get(n, 0) + 1
            top = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
            who = ", ".join(f"{'Pi' if r['harness'] == 'pi' else 'CC'} #{r['attempt']}" for r in rs)
            L.append(f"| {t} | {len(rs)} ({who}) | " + ", ".join(f"`{n}` ({k})" for n, k in top) + " |")
        L.append("")

    L += ["## Tool use", "",
          "| | " + " | ".join(LABEL[h] for h in present) + " |", "|---|" + "---|" * len(present)]

    def tline(name, f):
        L.append(f"| {name} | " + " | ".join(f([r for r in rows if r["harness"] == h]) for h in present) + " |")

    def pct(a, b):
        return f"{a} ({100 * a / b:.1f}%)" if b else "–"

    tline("Tool results", lambda rs: str(sum(r["tool_results"] or 0 for r in rs)))
    tline("Rejected calls (bad arguments, edit text not found, …)",
          lambda rs: pct(sum(r["bad_calls"] or 0 for r in rs), sum(r["tool_results"] or 0 for r in rs)))
    tline("Shell commands that exited non-zero",
          lambda rs: pct(sum(r["failed_commands"] or 0 for r in rs), sum(r["tool_results"] or 0 for r in rs)))
    tline("Runs that used agent/background tools",
          lambda rs: (lambda u: f"{len(u)} ({sum(r['passed'] for r in u)} passed)")([r for r in rs if r["agent_tools"]]))
    L.append("")
    agent_runs = [r for r in rows if r["agent_tools"]]
    if agent_runs:
        L.append("Agent/background tools are Claude Code's own (" + ", ".join(AGENT_TOOLS) + "); Pi has none.")
        L += [f"- {_run_id(r)}: " + ", ".join(f"{k} ×{v}" for k, v in sorted(r["agent_tools"].items()))
              + (" — PASS" if r["passed"] else " — FAIL") for r in agent_runs]
        L.append("")

    L += ["## Caveats", ""]
    rg = [r for r in rows if r.get("regraded")]
    if rg:
        L.append(f"**Regraded ({len(rg)}).** These tasks' hidden tests were fixed after the run, and the saved "
                 "workdirs were graded again (`runner/regrade.py`). The harnesses were not rerun.")
        L += [f"- {_run_id(r)}: {r['tests_passed_original']}/{r['tests_total_original']} "
              f"{'PASS' if r['passed_original'] else 'FAIL'} → {_tests(r)} {'PASS' if r['passed'] else 'FAIL'}"
              for r in rg] + [""]
    cap = [r for r in rows if r["output_cap"]]
    L.append(f"**Ended by output cap ({len(cap)}).** The model used up the 32,768 output tokens in one "
             "reply. Pi stops (stopReason `length`); Claude Code retries, then exits 1 (`crash`).")
    L += [f"- {_run_id(r)}: status {r['status']}, {_tests(r)}, {_fmt(r['tool_calls'])} tool calls"
          for r in cap] + [""]
    hung = [r for r in rows if r["hung"]]
    L.append(f"**Finished but hung ({len(hung)}).** Claude Code reported success, then a background task "
             "kept it alive until the time limit. Counted as FAIL (a timeout never passes).")
    L += [f"- {_run_id(r)}: done after {_fmt(r['harness_done_s'])} s, killed at {_fmt(r['duration_s'])} s, "
          f"{_tests(r)}" for r in hung] + [""]
    gt = [r for r in rows if r["grader_timeout"]]
    L.append(f"**Grader timed out ({len(gt)}).** The hidden tests hung on the run's code; test counts "
             "are unknown, and the run FAILs.")
    L += [f"- {_run_id(r)}: status {r['status']}" for r in gt] + [""]
    nt = [r for r in rows if r["tokens_in"] is None]
    L.append(f"**No token count ({len(nt)}).** Left out of token stats and charts.")
    L += [f"- {_run_id(r)}: status {r['status']}" for r in nt] + [""]
    fx = [r for r in rows if r["tokens_fixed"]]
    L.append(f"**Tokens summed over several result events ({len(fx)}).** Claude Code finished, was woken "
             "by a background task, and finished again; the results row kept only the last segment.")
    L += [f"- {_run_id(r)}: in {_fmt(r['tokens_in_row'])} → {_fmt(r['tokens_in'])}, "
          f"out {_fmt(r['tokens_out_row'])} → {_fmt(r['tokens_out'])}" for r in fx] + [""]
    missing = [r for r in rows if not r["transcript_found"]]
    if missing:
        L.append(f"**Transcript missing ({len(missing)}).** Caveat flags could not be checked for these.")
        L += [f"- {_run_id(r)}" for r in missing] + [""]
    return "\n".join(L)


def _tests(r):
    if r["tests_total"] is None:
        return "tests unknown"
    return f"{r['tests_passed']}/{r['tests_total']} tests"


# --- charts --------------------------------------------------------------------------

def _style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(TEXT_2)
    ax.tick_params(colors=TEXT_2, labelcolor=TEXT, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _legend(ax, present, **kw):
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=COLOR[h], label=LABEL[h]) for h in present],
              frameon=False, labelcolor=TEXT, **kw)


def _save(fig, path: Path):
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white", metadata={"Software": None})


def _bars(rows, groups, key, title, path, present, value_label):
    import matplotlib.pyplot as plt
    pc = pass_counts(rows, key)
    for h in present:  # "All" row
        pc[(h, "all tasks")] = (sum(r["passed"] for r in rows if r["harness"] == h),
                                sum(r["harness"] == h for r in rows))
    groups = [g for g in groups if any((h, g) in pc for h in present)]
    n, bh = len(groups), 0.38
    fig, ax = plt.subplots(figsize=(7.5, 0.55 * n * len(present) / 2 + 1.4))
    for i, h in enumerate(present):
        ys = [k + (i - (len(present) - 1) / 2) * (bh + 0.04) for k in range(n)]
        vals = [100 * pc[(h, g)][0] / pc[(h, g)][1] if (h, g) in pc else 0 for g in groups]
        ax.barh(ys, vals, height=bh, color=COLOR[h])
        for y, v, g in zip(ys, vals, groups):
            if (h, g) in pc:
                ax.text(v + 1, y, value_label(*pc[(h, g)]), va="center", fontsize=8, color=TEXT)
    ax.set_yticks(range(n), groups)
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_title(title, loc="left", color=TEXT, fontsize=11)
    _style(ax)
    _legend(ax, present, loc="lower right", bbox_to_anchor=(1, 1), ncol=len(present), fontsize=8)
    _save(fig, path)
    plt.close(fig)


def _dots(ax, rows, field, present, log=True):
    """One row per task, one dot per run. Filled = passed, hollow = failed, x = timeout or crash."""
    tasks = [t for t in TASKS if any(r["task_id"] == t for r in rows)]
    for i, h in enumerate(present):
        off = (i - (len(present) - 1) / 2) * 0.28
        for k, t in enumerate(tasks):
            for r in rows:
                if r["harness"] != h or r["task_id"] != t or r[field] is None:
                    continue
                y = k + off
                if r["status"] != "ok":
                    ax.scatter(r[field], y, marker="x", s=40, color=COLOR[h], linewidths=1.6, zorder=3)
                else:
                    ax.scatter(r[field], y, s=40, zorder=3, linewidths=1.6, edgecolors=COLOR[h],
                               facecolors=COLOR[h] if r["passed"] else "white")
    ax.set_yticks(range(len(tasks)), tasks)
    ax.set_ylim(len(tasks) - 0.5, -0.5)
    if log:
        ax.set_xscale("log")
    _style(ax)


def _marker_legend(ax, present):
    from matplotlib.lines import Line2D
    hs = [Line2D([], [], marker="o", linestyle="", color=COLOR[h], markersize=7, label=LABEL[h])
          for h in present]
    hs += [Line2D([], [], marker="o", linestyle="", markerfacecolor=TEXT_2, markeredgecolor=TEXT_2,
                  markersize=7, label="passed"),
           Line2D([], [], marker="o", linestyle="", markerfacecolor="white", markeredgecolor=TEXT_2,
                  markersize=7, label="failed"),
           Line2D([], [], marker="x", linestyle="", color=TEXT_2, markersize=7, label="timeout / crash")]
    ax.legend(handles=hs, frameon=False, labelcolor=TEXT, fontsize=8, ncol=len(hs),
              loc="lower left", bbox_to_anchor=(0, 1.02))


def charts(rows: list[dict], out: Path) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    matplotlib.rcParams["svg.hashsalt"] = "benchmark"
    present = [h for h in HARNESSES if any(r["harness"] == h for r in rows)]
    paths = []

    p = out / "pass_rate_by_category.png"
    _bars(rows, ["all tasks"] + CATEGORIES, "category", "Pass rate by task category", p, present,
          lambda a, b: f"{a}/{b}")
    paths.append(p)

    p = out / "pass_rate_by_task.png"
    _bars(rows, TASKS, "task_id", "Pass rate by task (3 attempts each)", p, present,
          lambda a, b: f"{a}/{b}")
    paths.append(p)

    p = out / "failure_causes.png"
    causes = [c for c in CAUSES if any(r["cause"] == c for r in rows)]
    if causes:
        fig, ax = plt.subplots(figsize=(7.5, 0.5 * len(causes) + 1.4))
        bh = 0.38
        for i, h in enumerate(present):
            ys = [k + (i - (len(present) - 1) / 2) * (bh + 0.04) for k in range(len(causes))]
            vals = [sum(r["harness"] == h and r["cause"] == c for r in rows) for c in causes]
            ax.barh(ys, vals, height=bh, color=COLOR[h])
            for y, v in zip(ys, vals):
                ax.text(v + 0.15, y, str(v), va="center", fontsize=8, color=TEXT)
        ax.set_yticks(range(len(causes)), causes)
        ax.invert_yaxis()
        ax.set_xlim(0, max(sum(r["harness"] == h and r["cause"] == c for r in rows)
                           for h in present for c in causes) + 1.5)
        ax.xaxis.get_major_locator().set_params(integer=True)
        ax.set_xlabel("failed runs", color=TEXT_2)
        ax.set_title("Why runs failed (one cause per failed run)", loc="left", color=TEXT, fontsize=11)
        _style(ax)
        _legend(ax, present, loc="lower right", bbox_to_anchor=(1, 1), ncol=len(present), fontsize=8)
        _save(fig, p)
        plt.close(fig)
        paths.append(p)

    p = out / "time_by_task.png"
    fig, ax = plt.subplots(figsize=(8, 7))
    _dots(ax, rows, "duration_s", present)
    ax.set_xlabel("wall-clock seconds per run (log scale)", color=TEXT_2)
    ax.set_title("Time per run", loc="left", color=TEXT, fontsize=11, pad=28)
    _marker_legend(ax, present)
    _save(fig, p)
    plt.close(fig)
    paths.append(p)

    p = out / "tokens_by_task.png"
    nulls = sum(r["tokens_in"] is None for r in rows)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 7), sharey=True)
    _dots(a1, rows, "tokens_in", present)
    _dots(a2, rows, "tokens_out", present)
    a1.set_xlabel("tokens in per run (log scale)", color=TEXT_2)
    a2.set_xlabel("tokens out per run, thinking included (log scale)", color=TEXT_2)
    fig.suptitle(f"Tokens per run ({nulls} run{'s' if nulls != 1 else ''} with no token count left out)",
                 x=0.01, ha="left", color=TEXT, fontsize=11)
    _marker_legend(a1, present)
    fig.tight_layout()
    _save(fig, p)
    plt.close(fig)
    paths.append(p)
    return paths


# --- main ----------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    regraded = ROOT / "results" / "full-regraded.jsonl"
    ap.add_argument("--results", type=Path,
                    default=regraded if regraded.is_file() else ROOT / "results" / "full.jsonl")
    ap.add_argument("--out", type=Path, default=ROOT / "report")
    ap.add_argument("--runs", type=Path, default=FULL_RUN_BATCH,
                    help="batch dir with each run's grade.txt (for the failing-tests table)")
    a = ap.parse_args(argv)
    if not a.results.is_file():
        print(f"error: {a.results} not found (results/ is local only)", file=sys.stderr)
        return 1
    rows = load(a.results)
    if not attach_failing_tests(rows, a.runs):
        print(f"note: {a.runs} not found, skipping the failing-tests table", file=sys.stderr)
    a.out.mkdir(parents=True, exist_ok=True)
    try:
        source = a.results.resolve().relative_to(ROOT)
    except ValueError:
        source = a.results.name
    (a.out / "summary.md").write_text(summary_md(rows, str(source)))
    written = [a.out / "summary.md"] + charts(rows, a.out)
    hs = harness_summary(rows)
    for h, s in hs.items():
        print(f"{LABEL[h]:12} passed {s['passed']}/{s['runs']}  median {s['median_s']:.0f} s  "
              f"cap {s['output_cap']}  hung {s['hung']}  grader-timeout {s['grader_timeout']}  "
              f"no-tokens {s['tokens_null']}")
    for p in written:
        print(f"wrote {p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
