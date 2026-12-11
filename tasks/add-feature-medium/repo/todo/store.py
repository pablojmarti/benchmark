from __future__ import annotations

import json
from pathlib import Path

from todo.models import Task


class Store:
    """Loads and saves the task list as JSON: {"version": 1, "tasks": [...]}."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> list[Task]:
        if not self.path.exists():
            return []
        data = json.loads(self.path.read_text())
        return [Task.from_dict(t) for t in data["tasks"]]

    def save(self, tasks: list[Task]) -> None:
        data = {"version": 1, "tasks": [t.to_dict() for t in tasks]}
        self.path.write_text(json.dumps(data, indent=2) + "\n")


def next_id(tasks: list[Task]) -> int:
    return max((t.id for t in tasks), default=0) + 1
