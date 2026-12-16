"""Hidden tests for add-feature-hard. Grade: all must pass."""

import importlib

import pytest


@pytest.fixture
def kv():
    return importlib.import_module("kvlog")


@pytest.fixture
def path(tmp_path):
    return tmp_path / "data.log"


@pytest.fixture
def store(kv, path):
    s = kv.KVStore(path)
    s.set("a", 1)
    s.set("b", 2)
    return s


def view(s):
    return {k: s.get(k) for k in s.keys()}


# --- basic transactions --------------------------------------------------------------

def test_commit_persists(kv, store, path):
    store.begin()
    assert store.in_transaction
    store.set("c", 3)
    store.delete("a")
    store.commit()
    assert not store.in_transaction
    assert view(store) == {"b": 2, "c": 3}
    assert view(kv.KVStore(path)) == {"b": 2, "c": 3}


def test_rollback_discards(kv, store, path):
    before = path.read_bytes()
    store.begin()
    store.set("a", 100)
    store.set("c", 3)
    store.delete("b")
    store.rollback()
    assert view(store) == {"a": 1, "b": 2}
    assert path.read_bytes() == before
    assert view(kv.KVStore(path)) == {"a": 1, "b": 2}


def test_read_your_writes(store):
    store.begin()
    store.set("c", 3)
    store.delete("a")
    assert store.get("c") == 3
    assert store.get("a") is None
    assert store.get("a", "dflt") == "dflt"
    assert "c" in store and "a" not in store
    assert len(store) == 2
    assert store.keys() == ["b", "c"]
    assert list(store) == ["b", "c"]
    store.rollback()


def test_nothing_written_before_outer_commit(kv, store, path):
    before = path.read_bytes()
    store.begin()
    store.set("x", 1)
    store.begin()
    store.set("y", 2)
    store.commit()  # inner
    assert path.read_bytes() == before
    assert "x" not in kv.KVStore(path)
    store.commit()  # outer
    assert view(kv.KVStore(path)) == {"a": 1, "b": 2, "x": 1, "y": 2}


def test_uncommitted_not_visible_to_new_store(kv, store, path):
    store.begin()
    store.set("x", 1)
    other = kv.KVStore(path)
    assert "x" not in other


# --- nesting -------------------------------------------------------------------------

def test_nested_rollback_only_inner(kv, store, path):
    store.begin()
    store.set("x", 1)
    store.begin()
    store.set("y", 2)
    store.set("x", 10)
    store.delete("a")
    assert view(store) == {"b": 2, "x": 10, "y": 2}
    store.rollback()
    assert view(store) == {"a": 1, "b": 2, "x": 1}
    store.commit()
    assert view(kv.KVStore(path)) == {"a": 1, "b": 2, "x": 1}


def test_nested_commit_then_outer_rollback(kv, store, path):
    store.begin()
    store.begin()
    store.set("y", 2)
    store.commit()
    assert store.get("y") == 2
    store.rollback()
    assert "y" not in store
    assert "y" not in kv.KVStore(path)


def test_three_levels(kv, store, path):
    store.begin()
    store.set("l1", 1)
    store.begin()
    store.set("l2", 2)
    store.begin()
    store.delete("l1")
    store.set("l3", 3)
    store.commit()
    store.rollback()
    assert view(store) == {"a": 1, "b": 2, "l1": 1}
    store.commit()
    assert view(kv.KVStore(path)) == {"a": 1, "b": 2, "l1": 1}


def test_delete_then_set_again(kv, store, path):
    store.begin()
    store.delete("a")
    store.begin()
    store.set("a", "back")
    store.commit()
    store.commit()
    assert kv.KVStore(path).get("a") == "back"


def test_set_then_delete_new_key(kv, store, path):
    before = path.read_bytes()
    store.begin()
    store.set("tmp", 1)
    store.delete("tmp")
    store.commit()
    assert view(kv.KVStore(path)) == {"a": 1, "b": 2}
    assert "tmp" not in store


def test_delete_missing_in_tx_raises(store):
    store.begin()
    store.delete("a")
    with pytest.raises(KeyError):
        store.delete("a")
    with pytest.raises(KeyError):
        store.delete("never")
    store.rollback()


# --- errors --------------------------------------------------------------------------

def test_commit_rollback_without_tx(store):
    with pytest.raises(RuntimeError):
        store.commit()
    with pytest.raises(RuntimeError):
        store.rollback()


def test_compact_in_tx_raises(kv, store, path):
    store.begin()
    store.set("x", 1)
    with pytest.raises(RuntimeError):
        store.compact()
    store.commit()
    store.compact()
    assert view(kv.KVStore(path)) == {"a": 1, "b": 2, "x": 1}


def test_empty_commit_writes_nothing(store, path):
    before = path.read_bytes()
    store.begin()
    store.commit()
    store.begin()
    store.begin()
    store.commit()
    store.commit()
    assert path.read_bytes() == before


# --- context manager -----------------------------------------------------------------

def test_context_manager_commits(kv, store, path):
    with store.transaction():
        store.set("x", 1)
        with store.transaction():
            store.set("y", 2)
    assert not store.in_transaction
    assert view(kv.KVStore(path)) == {"a": 1, "b": 2, "x": 1, "y": 2}


def test_context_manager_rolls_back(kv, store, path):
    with pytest.raises(ZeroDivisionError):
        with store.transaction():
            store.set("x", 1)
            1 / 0
    assert not store.in_transaction
    assert "x" not in store and "x" not in kv.KVStore(path)


def test_context_manager_inner_failure_keeps_outer(kv, store, path):
    with store.transaction():
        store.set("x", 1)
        try:
            with store.transaction():
                store.set("y", 2)
                raise ValueError("boom")
        except ValueError:
            pass
        assert store.in_transaction
    assert view(kv.KVStore(path)) == {"a": 1, "b": 2, "x": 1}


# --- crash atomicity -----------------------------------------------------------------

def commit_on_disk(path, do_commit):
    """Run do_commit and report how it changed the log file.

    Returns (before, after, replaced). replaced is True when the commit swapped in a new file
    (e.g. temp file + os.replace) instead of writing into the existing one.
    """
    before = path.read_bytes()
    inode = path.stat().st_ino
    with open(path, "rb") as old:
        do_commit()
        old.seek(0)
        old_after = old.read()
    after = path.read_bytes()
    replaced = path.stat().st_ino != inode
    if replaced:
        # A crash before the swap leaves the old file; the old file must not have been edited.
        assert old_after == before, "old log was modified in place before being replaced"
    return before, after, replaced


def crash_states(before, after, replaced):
    """Every log content a crash during the commit could leave behind.

    Replacing the file (rename) is atomic: a crash leaves the old file or the new one.
    Writing into the file can be cut at any byte, so the commit must be a pure append.
    """
    if replaced:
        return [before, after]
    assert after[:len(before)] == before, "commit rewrote the log in place (not atomic)"
    return [after[:cut] for cut in range(len(before), len(after) + 1)]


# Design-neutral since 2026-12-16: the first version assumed an append-only commit and
# failed whole-file replacement (temp file + os.replace), which is also atomic.

def test_commit_is_atomic_on_disk(kv, path):
    s = kv.KVStore(path)
    s.set("base", 0)

    def commit():
        with s.transaction():
            s.set("x", 1)
            s.set("y", 2)
            s.delete("base")
            s.set("z", 3)

    before, full, replaced = commit_on_disk(path, commit)
    for state_bytes in crash_states(before, full, replaced):
        path.write_bytes(state_bytes)
        state = view(kv.KVStore(path))
        assert state in ({"base": 0}, {"x": 1, "y": 2, "z": 3}), \
            f"partial commit visible after crash ({len(state_bytes)} bytes on disk): {state}"
    path.write_bytes(full)
    assert view(kv.KVStore(path)) == {"x": 1, "y": 2, "z": 3}


def test_write_after_crash(kv, path):
    s = kv.KVStore(path)
    s.set("a", 1)

    def commit():
        with s.transaction():
            s.set("b", 2)
            s.set("c", 3)

    before, full, replaced = commit_on_disk(path, commit)
    # Crash during the commit: an append design loses the tail, a replace design keeps the old file.
    path.write_bytes(before if replaced else full[:-3])
    s2 = kv.KVStore(path)
    with s2.transaction():
        s2.set("d", 4)
    s2.set("e", 5)
    assert view(kv.KVStore(path)) == {"a": 1, "d": 4, "e": 5}


# --- existing behaviour --------------------------------------------------------------

def test_reads_old_log(kv, path):
    path.write_text(
        '{"op":"set","key":"a","value":1}\n'
        '{"op":"set","key":"b","value":[1,2]}\n'
        '{"op":"delete","key":"a"}\n'
    )
    s = kv.KVStore(path)
    assert view(s) == {"b": [1, 2]}
    s.set("c", {"n": None})
    assert view(kv.KVStore(path)) == {"b": [1, 2], "c": {"n": None}}


def test_outside_tx_unchanged(kv, path):
    s = kv.KVStore(path)
    assert not s.in_transaction
    s.set("a", 1)
    s.set("a", 2)
    s.set("b", 3)
    s.delete("b")
    with pytest.raises(KeyError):
        s.delete("b")
    with pytest.raises(TypeError):
        s.set(5, "x")
    assert view(kv.KVStore(path)) == {"a": 2}
    s.compact()
    assert len(path.read_text().splitlines()) == 1
    assert view(kv.KVStore(path)) == {"a": 2}


def test_corrupt_middle_line_still_raises(kv, path):
    path.write_text('{"op":"set","key":"a","value":1}\ngarbage\n{"op":"set","key":"b","value":2}\n')
    with pytest.raises(kv.CorruptLogError):
        kv.KVStore(path)
