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
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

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


def transcript_flags(harness: str, text: str | None) -> dict:
    """Caveat facts read from one compact transcript. None values mean "transcript not available"."""
    if text is None:
        return {"output_cap": None, "result_events": None, "harness_done_s": None,
                "result_success": None, "tokens_in_sum": None, "tokens_out_sum": None}
    events = _events(text)
    if harness == "pi":
        cap = any(e.get("type") == "message_end" and e.get("message", {}).get("role") == "assistant"
                  and e["message"].get("stopReason") == "length" for e in events)
        return {"output_cap": cap, "result_events": None, "harness_done_s": None,
                "result_success": None, "tokens_in_sum": None, "tokens_out_sum": None}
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
    return r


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
    a = ap.parse_args(argv)
    if not a.results.is_file():
        print(f"error: {a.results} not found (results/ is local only)", file=sys.stderr)
        return 1
    rows = load(a.results)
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
