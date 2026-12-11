Add transactions to the `KVStore` in the `kvlog` package.

## API

New methods on `KVStore`:

- `begin()` starts a transaction. Calling it again while one is open starts a **nested** transaction inside it.
- `commit()` ends the innermost open transaction and keeps its changes.
- `rollback()` ends the innermost open transaction and throws its changes away.
- `transaction()` returns a context manager: `with store.transaction(): ...` calls `begin()` on entry. It calls `commit()` if the block finishes normally, and `rollback()` if the block raises (then the exception propagates). It can be nested.
- `in_transaction` is a read-only property: `True` while any transaction is open.

`commit()` or `rollback()` with no open transaction raises `RuntimeError`. So does `compact()` while a transaction is open.

## Behaviour

1. Inside a transaction, `get`, `__contains__`, `__len__` and `keys()` see the transaction's own changes, including those of outer open transactions.
2. Committing a nested transaction merges its changes into the enclosing transaction. Nothing is written to the log until the **outermost** transaction commits.
3. Rolling back a nested transaction discards only that transaction's changes. Rolling back the outermost one discards everything since its `begin()`.
4. `delete(key)` inside a transaction raises `KeyError` if the key doesn't exist in the transaction's view, the same as outside a transaction.
5. After the outermost commit, the changes persist: a new `KVStore` opened on the same file sees them. Changes from uncommitted or rolled-back transactions are never in the file.
6. A commit must be atomic on disk. If the process crashes while a commit is being written, reopening the store shows either all of that transaction's changes or none of them, never some. The log reader already ignores an incomplete last line, which you can rely on.
7. A transaction with no changes writes nothing.

Everything that works today (operations outside transactions, reopening, `compact()`, reading logs written by the current version) must keep working.

The existing tests run with `python3 -m unittest`.
