"""Settings for the notifier package."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CONFIG: dict[str, Any] = {
    "smtp_host": "localhost",
    "smtp_port": 25,
    "sender": "noreply@example.com",
    "subject_prefix": "[notify] ",
    "retries": 3,
    "timeout_s": 10.0,
    "dry_run": False,
}


def load_config(path: str | Path) -> None:
    """Update CONFIG with the values in a JSON file. Unknown keys raise ValueError."""
    data = json.loads(Path(path).read_text())
    unknown = set(data) - set(CONFIG)
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    CONFIG.update(data)
