`ratelimit.py` has no tests. Write them.

- Put them in `tests/test_ratelimit.py`, using the standard library's `unittest` (no pytest, no other packages). They run from the repo root with `python3 -m unittest tests.test_ratelimit`.
- They must pass on the current `ratelimit.py`. Don't change `ratelimit.py`: it's correct.
- They should catch bugs. Your tests will be run against several slightly broken versions of `ratelimit.py`, each of which breaks behaviour that the docstrings describe. A good suite fails on every one of them.
- Keep the whole suite deterministic and fast (well under 10 seconds). Don't sleep: the limiter takes a clock function you can control.
