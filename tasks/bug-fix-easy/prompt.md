A user reports that durations of an hour or more are shown wrong. For example, `format_duration(5400)` returns `'1h90m'`, but it should return `'1h30m'`. Shorter durations look fine.

Find and fix the bug in this repo. Keep the existing function names and the current behaviour for everything else.

The existing tests run with `python3 -m unittest`.
