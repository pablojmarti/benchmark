"""Regrade saved workdirs with the current hidden tests, after a task's hidden tests were fixed.

Usage:
    uv run runner/regrade.py --results results/full.jsonl --runs runs/20261212-181537 \
        --tasks add-feature-hard --out results/full-regraded.jsonl

Why this is fair: grading happens after the harness exits, and the harness never sees the
hidden tests. When only the hidden tests change (prompt and repo/ unchanged), regrading the final
workdir of every run of that task, for every harness, gives the same result a full rerun would
have graded. The harness runs themselves are not redone.

Writes a copy of --results to --out. Rows of the listed tasks get new passed / tests_passed /
tests_total, plus the old values in passed_original / tests_passed_original /
tests_total_original and regraded = true. The rule stays: a timeout never passes. The grader
output goes to runs/<batch>/<run>/grade-regrade.txt. --results is never modified.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_tasks import TASKS_DIR, run_hidden_tests  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def regrade_row(row: dict, run_dir: Path, tasks_dir: Path = TASKS_DIR) -> dict:
    workdir = run_dir / "workdir"
    if not workdir.is_dir():
        raise FileNotFoundError(f"no saved workdir: {workdir}")
    grade = run_hidden_tests(workdir, tasks_dir / row["task_id"] / "hidden_tests")
    (run_dir / "grade-regrade.txt").write_text(grade.output.replace(str(ROOT), "<REPO>"))
    new = dict(row)
    new.update({
        "passed_original": row["passed"],
        "tests_passed_original": row["tests_passed"],
        "tests_total_original": row["tests_total"],
        "passed": grade.all_passed and row["status"] != "timeout",
        "tests_passed": grade.passed,
        "tests_total": grade.total,
        "regraded": True,
    })
    return new


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--runs", type=Path, required=True, help="batch dir with <harness>-<task>-<attempt>/workdir")
    ap.add_argument("--tasks", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.out.resolve() == a.results.resolve():
        print("error: --out must differ from --results (the original stays untouched)", file=sys.stderr)
        return 1
    rows = [json.loads(l) for l in a.results.read_text().splitlines() if l.strip()]
    seen = set()
    out = []
    for r in rows:
        if r["task_id"] in a.tasks:
            r = regrade_row(r, a.runs / f"{r['harness']}-{r['task_id']}-{r['attempt']}")
            seen.add(r["task_id"])
            print(f"{r['harness']:7} {r['task_id']} #{r['attempt']}: "
                  f"{r['tests_passed_original']}/{r['tests_total_original']} "
                  f"{'PASS' if r['passed_original'] else 'FAIL'} -> "
                  f"{r['tests_passed']}/{r['tests_total']} {'PASS' if r['passed'] else 'FAIL'}")
        out.append(r)
    missing = set(a.tasks) - seen
    if missing:
        print(f"error: no rows for {sorted(missing)}", file=sys.stderr)
        return 1
    a.out.write_text("".join(json.dumps(r) + "\n" for r in out))
    print(f"wrote {a.out} ({len(out)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
