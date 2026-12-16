"""Tests for model selection and runner/compare_models.py: no key, no network, no results/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import benchconfig  # noqa: E402
import compare_models as cm  # noqa: E402
import run  # noqa: E402
import server_info  # noqa: E402

QWEN4 = benchconfig.ROOT / "config/model-qwen4.toml"


@pytest.fixture(autouse=True)
def url(monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://unused.invalid")


def test_only_the_model_and_temperature_differ_from_the_baseline():
    a, b = benchconfig.load_model_config(), benchconfig.load_model_config(QWEN4)
    assert a["model"]["id"] != b["model"]["id"]
    assert b["model"]["id"] == b["model"]["base_model"] + ":bench"
    for cfg in (a, b):
        del cfg["model"]["id"], cfg["model"]["base_model"], cfg["sampling"]["temperature"]
    assert a == b


def test_profile_comes_from_the_config():
    body = server_info.profile_body(benchconfig.load_model_config(QWEN4))
    assert body["name"] == "bench" and body["expose_as_model"] is True
    assert body["settings"]["temperature"] == 1.0 and body["settings"]["max_tokens"] == 32768


def test_snapshots_do_not_overwrite_each_other():
    assert server_info.snapshot_path(benchconfig.MODEL_CONFIG).name == "server-snapshot.json"
    assert server_info.snapshot_path(QWEN4).name == "server-snapshot-model-qwen4.json"


def test_results_file_holds_one_model(tmp_path):
    out = tmp_path / "r.jsonl"
    assert run.other_models(out, "a:bench") == set()
    out.write_text(json.dumps({"model": "a:bench"}) + "\n")
    assert run.other_models(out, "a:bench") == set()
    assert run.other_models(out, "b:bench") == {"a:bench"}


def rows(model, passed, dur, attempts=3, harness="pi"):
    return [cm.report.annotate({
        "harness": harness, "model": model + ":bench", "task_id": "bug-fix-easy", "category": "bug-fix",
        "difficulty": "easy", "attempt": i + 1, "passed": i < passed, "tests_passed": 1, "tests_total": 2,
        "duration_s": dur, "tokens_in": 10, "tokens_out": 5, "tool_calls": 1, "status": "ok",
        "harness_version": "1.8.0"}, "") for i in range(attempts)]


def test_compare_ignores_other_harnesses():
    md = cm.compare_md(rows("old", 1, 20.0) + rows("old", 3, 1.0, harness="claude"), rows("new", 3, 10.0), "pi")
    assert "| Passed | 1/3 (33%) | 3/3 (100%) |" in md
    assert "new was faster in 3 of 3" in md
    assert "| wrong-code | 2 | 0 |" in md


def test_compare_refuses_incomplete_or_mixed_files():
    with pytest.raises(ValueError, match="same pi runs"):
        cm.compare_md(rows("old", 1, 20.0), rows("new", 1, 10.0, attempts=2), "pi")
    mixed = rows("new", 1, 10.0)
    mixed[0]["model"] = "x:bench"
    with pytest.raises(ValueError, match="one model"):
        cm.compare_md(rows("old", 1, 20.0), mixed, "pi")


def test_fisher_known_values():
    assert cm.fisher(5, 10, 5, 10) == pytest.approx(1.0)
    assert cm.fisher(10, 10, 0, 10) == pytest.approx(2 / 184756)
