`slots.py` has no tests. Write them.

- Put them in `tests/test_slots.py`, using the standard library's `unittest` (no pytest, no other packages). They run from the repo root with `python3 -m unittest tests.test_slots`.
- They must pass on the current `slots.py`. Don't change `slots.py`: it's correct.
- They should catch bugs. Your tests will be run against several slightly broken versions of `slots.py`, each of which breaks behaviour that the docstrings describe, mostly at edge cases. A good suite fails on every one of them.
- Keep the whole suite deterministic and fast (well under 10 seconds).
