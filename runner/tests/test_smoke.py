"""Tests for the harness launch settings in runner/smoke.py (no key, no network).

Run: uv run pytest runner/tests
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import smoke  # noqa: E402

MODEL_CFG = {
    "endpoint": {"base_url": "http://bench-endpoint.example.invalid"},
    "model": {"id": "m:bench", "context_window": 128000, "max_output_tokens": 32768},
    "thinking": {"enabled": True, "effort": "high"},
}


def launch(name: str, tmp_path: Path) -> tuple[list[str], dict]:
    _, harnesses = smoke.load_config()
    return smoke.build_launch(name, MODEL_CFG, harnesses[name], "k", "p", tmp_path, "http://x")


def test_both_harnesses_get_the_same_context_window(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://unused.invalid")  # load_config needs a URL
    (tmp_path / "c").mkdir()
    _, env = launch("claude", tmp_path / "c")
    assert env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] == "128000"
    assert env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "32768"

    (tmp_path / "p").mkdir()
    launch("pi", tmp_path / "p")
    model = json.loads((tmp_path / "p" / "models.json").read_text())["providers"]["bench"]["models"][0]
    assert model["contextWindow"] == 128000 and model["maxTokens"] == 32768
