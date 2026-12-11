`cart.py` has no tests. Write them.

- Put them in `tests/test_cart.py`, using the standard library's `unittest` (no pytest, no other packages). They run from the repo root with `python3 -m unittest tests.test_cart`.
- They must pass on the current `cart.py`. Don't change `cart.py`: it's correct.
- They should catch bugs. Your tests will be run against several slightly broken versions of `cart.py`, each of which breaks behaviour that the docstrings in `cart.py` describe. A good suite fails on every one of them.
- Keep the whole suite deterministic and fast (well under 10 seconds).
