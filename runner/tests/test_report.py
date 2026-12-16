"""Tests for runner/report.py with made-up rows and transcripts: no results/ needed.

Run: uv run pytest runner/tests/test_report.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import report  # noqa: E402


def row(harness="pi", task="bug-fix-easy", attempt=1, passed=True, tp=5, tt=5, status="ok",
        tin=100, tout=10, dur=30.0, transcript=None):
    cat, diff = task.rsplit("-", 1)
    return {"harness": harness, "model": "m", "task_id": task, "category": cat, "difficulty": diff,
            "attempt": attempt, "passed": passed, "tests_passed": tp, "tests_total": tt,
            "duration_s": dur, "tokens_in": tin, "tokens_out": tout, "tool_calls": 3,
            "status": status, "transcript_path": transcript}


def jl(*events):
    return "".join(json.dumps(e) + "\n" for e in events)


def pi_msg(stop, out=10):
    return {"type": "message_end", "message": {"role": "assistant", "stopReason": stop,
                                               "usage": {"input": 5, "output": out}}}


def result(dur_ms, tin, tout, subtype="success"):
    return {"type": "result", "subtype": subtype, "is_error": False, "duration_ms": dur_ms,
            "usage": {"input_tokens": tin, "cache_read_input_tokens": 0,
                      "cache_creation_input_tokens": 0, "output_tokens": tout}}


def test_grader_timeout_makes_test_counts_unknown():
    r = report.annotate(row(harness="claude", passed=False, tp=0, tt=0), jl(result(1000, 1, 1)))
    assert r["grader_timeout"] is True
    assert r["tests_passed"] is None and r["tests_total"] is None
    assert r["passed"] is False


def test_real_zero_of_n_is_not_grader_timeout():
    r = report.annotate(row(passed=False, tp=0, tt=67), jl(pi_msg("length", 32768)))
    assert r["grader_timeout"] is False
    assert (r["tests_passed"], r["tests_total"]) == (0, 67)


def test_pi_output_cap_from_stop_reason():
    assert report.annotate(row(), jl(pi_msg("toolUse"), pi_msg("length")))["output_cap"] is True
    assert report.annotate(row(), jl(pi_msg("toolUse"), pi_msg("stop")))["output_cap"] is False


def test_claude_output_cap_from_error_text():
    text = jl({"type": "assistant", "message": {"content": [{"type": "text", "text":
               "API Error: response exceeded the 32768 output token maximum"}]}})
    r = report.annotate(row(harness="claude", passed=False, status="crash"), text)
    assert r["output_cap"] is True


def test_finished_but_hung_keeps_fail_and_reports_done_time():
    text = jl(result(338124, 1000, 50), {"type": "system", "subtype": "task_notification"})
    r = report.annotate(row(harness="claude", passed=False, tp=24, tt=24, status="timeout", dur=600.0), text)
    assert r["hung"] is True
    assert r["harness_done_s"] == 338.1
    assert r["passed"] is False


def test_real_timeout_is_not_hung_and_keeps_null_tokens():
    r = report.annotate(row(harness="claude", passed=False, status="timeout", tin=None, tout=None),
                        jl({"type": "assistant", "message": {"content": []}}))
    assert r["hung"] is False and r["harness_done_s"] is None
    assert r["tokens_in"] is None and r["tokens_out"] is None


def test_several_result_events_sum_tokens():
    text = jl(result(754220, 669359, 77460), result(563009, 19232, 32837))
    r = report.annotate(row(harness="claude", tin=19232, tout=32837), text)
    assert r["tokens_fixed"] is True
    assert (r["tokens_in"], r["tokens_out"]) == (688591, 110297)
    assert (r["tokens_in_row"], r["tokens_out_row"]) == (19232, 32837)


def test_one_result_event_leaves_tokens_alone():
    r = report.annotate(row(harness="claude", tin=7, tout=3), jl(result(1000, 7, 3)))
    assert r["tokens_fixed"] is False and r["tokens_in"] == 7


def test_missing_transcript_gives_unknown_flags():
    r = report.annotate(row(), None)
    assert r["transcript_found"] is False and r["output_cap"] is None


def test_summary_leaves_null_tokens_out_of_medians():
    rows = [report.annotate(row(harness="claude", tin=t, tout=t), None) for t in (10, 30, None)]
    s = report.harness_summary(rows)["claude"]
    assert s["median_tokens_in"] == 20
    assert s["tokens_null"] == 1


def _fixture(tmp_path):
    (tmp_path / "t").mkdir()
    rows = []
    specs = [("pi", "bug-fix-easy", True, jl(pi_msg("stop"))),
             ("claude", "bug-fix-easy", True, jl(result(1000, 50, 5))),
             ("pi", "from-scratch-hard", False, jl(pi_msg("length", 32768))),
             ("claude", "from-scratch-easy", False, jl(result(338000, 50, 5)))]
    for h, task, passed, text in specs:
        tp = f"t/{h}-{task}.jsonl"
        (tmp_path / tp).write_text(text)
        status = "timeout" if (h, task) == ("claude", "from-scratch-easy") else "ok"
        rows.append(row(harness=h, task=task, passed=passed, status=status, transcript=tp,
                        tp=5 if passed else 0, tt=5))
    res = tmp_path / "full.jsonl"
    res.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return report.load(res, root=tmp_path)


def test_summary_md_lists_caveats_and_no_transcript_text(tmp_path):
    rows = _fixture(tmp_path)
    md = report.summary_md(rows, "results/full.jsonl")
    assert "| Passed | 1/2 (50%) | 1/2 (50%) |" in md
    assert "Pi from-scratch-hard #1: status ok, 0/5 tests" in md
    assert "Claude Code from-scratch-easy #2" not in md
    assert "Claude Code from-scratch-easy #1: done after 338 s, killed at 30 s" in md
    assert "stopReason\":" not in md


def test_charts_are_written(tmp_path):
    rows = _fixture(tmp_path)
    out = tmp_path / "report"
    out.mkdir()
    paths = report.charts(rows, out)
    assert [p.name for p in paths] == ["pass_rate_by_category.png", "pass_rate_by_task.png",
                                       "time_by_task.png", "tokens_by_task.png"]
    assert all(p.stat().st_size > 1000 for p in paths)


def test_main_fails_cleanly_without_results(tmp_path, capsys):
    assert report.main(["--results", str(tmp_path / "nope.jsonl"), "--out", str(tmp_path)]) == 1
    assert "local only" in capsys.readouterr().err


def test_regraded_rows_show_original_grade(tmp_path):
    r = row(harness="pi", task="add-feature-hard", passed=True, tp=22, tt=22)
    r.update({"regraded": True, "passed_original": False, "tests_passed_original": 20,
              "tests_total_original": 22})
    rows = [report.annotate(r, None), report.annotate(row(harness="pi", passed=False, tp=1, tt=5), None)]
    md = report.summary_md(rows, "results/full-regraded.jsonl")
    assert "| Passed | 1/2 (50%) |" in md
    assert "| Passed, before regrade | 0/2 |" in md
    assert "Pi add-feature-hard #1: 20/22 FAIL → 22/22 tests PASS" in md


def test_no_regrade_line_without_regraded_rows():
    md = report.summary_md([report.annotate(row(), None)], "results/full.jsonl")
    assert "before regrade" not in md and "Regraded" not in md
