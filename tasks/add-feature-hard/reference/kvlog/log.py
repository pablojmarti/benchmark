"""Append-only log of JSON records, one per line."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any


class CorruptLogError(Exception):
    """A complete line in the log isn't a valid record."""


def append(path: Path, record: dict[str, Any]) -> None:
    """Append one record as one line and flush it to disk."""
    line = json.dumps(record, separators=(",", ":")) + "\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)
        f.flush()
        os.fsync(f.fileno())


def read(path: Path) -> Iterator[dict[str, Any]]:
    """Yield every complete record. An incomplete last line (no newline) is ignored."""
    if not path.exists():
        return
    data = path.read_text(encoding="utf-8")
    lines = data.split("\n")
    # The text after the last newline is either '' or an incomplete line from a crash.
    for number, line in enumerate(lines[:-1], start=1):
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as e:
            raise CorruptLogError(f"{path}:{number}: {e}") from None
        if not isinstance(record, dict) or "op" not in record:
            raise CorruptLogError(f"{path}:{number}: not a record")
        yield record


def drop_incomplete_tail(path: Path) -> None:
    """Cut off an incomplete last line left by a crash, so new records start on a fresh line."""
    if not path.exists():
        return
    data = path.read_bytes()
    end = data.rfind(b"\n") + 1
    if end != len(data):
        with open(path, "r+b") as f:
            f.truncate(end)


def rewrite(path: Path, records: list[dict[str, Any]]) -> None:
    """Atomically replace the log with records."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
