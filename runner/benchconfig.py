"""Load config/model.toml plus the endpoint URL, which is kept out of the (public) repo.

The base URL comes from, in order:
  1. the env var LOCAL_LLM_BASE_URL
  2. config/local.toml (gitignored), key [endpoint] base_url; see config/local.example.toml
"""

from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / "config/local.toml"


def load_model_config() -> dict:
    cfg = tomllib.loads((ROOT / "config/model.toml").read_text())
    base = os.environ.get("LOCAL_LLM_BASE_URL")
    if not base and LOCAL.is_file():
        base = tomllib.loads(LOCAL.read_text()).get("endpoint", {}).get("base_url")
    if not base:
        sys.exit("FAIL: no endpoint URL. Copy config/local.example.toml to config/local.toml "
                 "and set [endpoint] base_url, or set LOCAL_LLM_BASE_URL.")
    cfg["endpoint"]["base_url"] = base.rstrip("/")
    return cfg
