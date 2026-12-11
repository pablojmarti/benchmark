"""Persistent key-value store backed by kvlog.log."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kvlog import log


class KVStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._data: dict[str, Any] = {}
        for record in log.read(self.path):
            self._apply(record)
        log.drop_incomplete_tail(self.path)

    def _apply(self, record: dict[str, Any]) -> None:
        op = record["op"]
        if op == "set":
            self._data[record["key"]] = record["value"]
        elif op == "delete":
            self._data.pop(record["key"], None)
        else:
            raise log.CorruptLogError(f"unknown op {op!r}")

    def _write(self, record: dict[str, Any]) -> None:
        log.append(self.path, record)
        self._apply(record)

    # --- public API ---------------------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        if not isinstance(key, str):
            raise TypeError("keys must be strings")
        self._write({"op": "set", "key": key, "value": value})

    def delete(self, key: str) -> None:
        if key not in self._data:
            raise KeyError(key)
        self._write({"op": "delete", "key": key})

    def keys(self) -> list[str]:
        return sorted(self._data)

    def __contains__(self, key: object) -> bool:
        return key in self._data

    def __len__(self) -> int:
        return len(self._data)

    def __iter__(self) -> Iterator[str]:
        return iter(self.keys())

    def compact(self) -> None:
        """Rewrite the log so it holds one 'set' per current key."""
        log.rewrite(self.path, [{"op": "set", "key": k, "value": self._data[k]} for k in self.keys()])
