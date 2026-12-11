`toolkit/utils.py` has grown into a grab bag. Split it in two:

- `toolkit/text.py`: `truncate`, `normalize_whitespace`, `title_case`
- `toolkit/numeric.py`: `clamp`, `percent`, `round_half_up`, `mean`

Requirements:

1. Behaviour doesn't change. Every function keeps its name, signature and results.
2. `toolkit/utils.py` stays, for backwards compatibility. `from toolkit.utils import <any of the 7 names>` still works and gives the very same function object as the new module. `utils.py` itself defines no functions.
3. Code inside the `toolkit` package (for example `toolkit/report.py`) imports from `toolkit.text` and `toolkit.numeric`, not from `toolkit.utils`.
4. Every function, including private helpers, is defined exactly once in the package. No copies.

The existing tests run with `python3 -m unittest`.
