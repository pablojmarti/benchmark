# kvlog

A small persistent key-value store. Every change is appended to a log file (one JSON object per line), and opening the store replays the log.

```python
from kvlog import KVStore

store = KVStore("data.log")
store.set("user:1", {"name": "Ada"})
store.get("user:1")        # {'name': 'Ada'}
store.delete("user:1")
store.compact()            # rewrite the log with only the current state
```

Keys are strings. Values are anything JSON can store.

If the process dies while a line is being written, the last line of the log is incomplete. The reader ignores an incomplete last line; a bad line anywhere else raises `CorruptLogError`.

Run the tests with `python3 -m unittest`.
