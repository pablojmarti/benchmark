"""Settings for the notifier package."""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    smtp_host: str = "localhost"
    smtp_port: int = 25
    sender: str = "noreply@example.com"
    subject_prefix: str = "[notify] "
    retries: int = 3
    timeout_s: float = 10.0
    dry_run: bool = False

    @classmethod
    def from_file(cls, path: str | Path) -> Settings:
        """Defaults plus the values in a JSON file. Unknown keys raise ValueError."""
        data = json.loads(Path(path).read_text())
        known = {f.name for f in dataclasses.fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
        return cls(**data)
