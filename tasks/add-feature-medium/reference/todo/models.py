from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass
class Task:
    id: int
    title: str
    done: bool = False
    due: date | None = None

    def is_overdue(self, today: date) -> bool:
        return not self.done and self.due is not None and self.due < today

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "done": self.done,
            "due": self.due.isoformat() if self.due else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        due = data.get("due")
        return cls(
            id=data["id"],
            title=data["title"],
            done=data.get("done", False),
            due=date.fromisoformat(due) if due else None,
        )
