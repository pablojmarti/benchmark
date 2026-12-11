from __future__ import annotations

import os
from datetime import date


def today() -> date:
    """Today's date. TODO_TODAY=YYYY-MM-DD overrides it (used by tests)."""
    override = os.environ.get("TODO_TODAY")
    return date.fromisoformat(override) if override else date.today()
