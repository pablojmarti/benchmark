"""Persistent key-value store backed by kvlog.log."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from kvlog import log

_DELETED = object()  # marks a key deleted inside a transaction layer


class KVStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._data: dict[str, Any] = {}
        self._tx: list[dict[str, Any]] = []  # open transactions, innermost last
        for record in log.read(self.path):
            self._apply(record)
        log.drop_incomplete_tail(self.path)

    def _apply(self, record: dict[str, Any]) -> None:
        op = record["op"]
        if op == "set":
            self._data[record["key"]] = record["value"]
        elif op == "delete":
            self._data.pop(record["key"], None)
        elif op == "batch":
            for sub in record["ops"]:
                self._apply(sub)
        else:
            raise log.CorruptLogError(f"unknown op {op!r}")

    def _write(self, record: dict[str, Any]) -> None:
        log.append(self.path, record)
        self._apply(record)

    def _lookup(self, key: str) -> Any:
        for layer in reversed(self._tx):
            if key in layer:
                return layer[key]
        return self._data.get(key, _DELETED)

    def _view_keys(self) -> set[str]:
        keys = set(self._data)
        for layer in self._tx:
            for key, value in layer.items():
                if value is _DELETED:
                    keys.discard(key)
                else:
                    keys.add(key)
        return keys

    # --- public API ---------------------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        value = self._lookup(key)
        return default if value is _DELETED else value

    def set(self, key: str, value: Any) -> None:
        if not isinstance(key, str):
            raise TypeError("keys must be strings")
        if self._tx:
            self._tx[-1][key] = value
        else:
            self._write({"op": "set", "key": key, "value": value})

    def delete(self, key: str) -> None:
        if key not in self:
            raise KeyError(key)
        if self._tx:
            self._tx[-1][key] = _DELETED
        else:
            self._write({"op": "delete", "key": key})

    def keys(self) -> list[str]:
        return sorted(self._view_keys())

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and self._lookup(key) is not _DELETED

    def __len__(self) -> int:
        return len(self._view_keys())

    def __iter__(self) -> Iterator[str]:
        return iter(self.keys())

    # --- transactions -------------------------------------------------------------

    @property
    def in_transaction(self) -> bool:
        return bool(self._tx)

    def begin(self) -> None:
        self._tx.append({})

    def commit(self) -> None:
        if not self._tx:
            raise RuntimeError("no open transaction")
        layer = self._tx.pop()
        if self._tx:
            self._tx[-1].update(layer)
            return
        ops = []
        for key, value in layer.items():
            if value is _DELETED:
                if key in self._data:
                    ops.append({"op": "delete", "key": key})
            else:
                ops.append({"op": "set", "key": key, "value": value})
        if ops:
            # One line for the whole transaction: a crash mid-write leaves an
            # incomplete last line, which the reader drops as a unit.
            self._write({"op": "batch", "ops": ops})

    def rollback(self) -> None:
        if not self._tx:
            raise RuntimeError("no open transaction")
        self._tx.pop()

    @contextmanager
    def transaction(self) -> Iterator[KVStore]:
        self.begin()
        try:
            yield self
        except BaseException:
            self.rollback()
            raise
        self.commit()

    def compact(self) -> None:
        """Rewrite the log so it holds one 'set' per current key."""
        if self._tx:
            raise RuntimeError("cannot compact during a transaction")
        log.rewrite(self.path, [{"op": "set", "key": k, "value": self._data[k]} for k in sorted(self._data)])
