Add a `max_length` option to `slugify()` and `unique_slug()` in `slugs.py`.

New signatures (`max_length` is keyword-or-positional, last, default `None`):

```python
slugify(text, separator="-", max_length=None)
unique_slug(text, existing, separator="-", max_length=None)
```

Rules for `slugify`:

1. `max_length=None` means no limit; behaviour stays exactly as it is now.
2. If the slug fits in `max_length` characters, return it unchanged.
3. Otherwise keep as many whole words from the start as fit, joined by the separator as usual. Example: `slugify("The quick brown fox", max_length=14)` returns `"the-quick"`.
4. If not even the first word fits, return the first `max_length` characters of the first word. Example: `slugify("Supercalifragilistic", max_length=5)` returns `"super"`.
5. The result never ends with a separator.
6. `max_length` below 1 raises `ValueError`.

Rules for `unique_slug`:

1. With no `max_length`, behaviour stays exactly as it is now.
2. The whole result, including any `-2`, `-3`, … suffix (built with the separator), is at most `max_length` characters. When a suffix is needed, shorten the base with the same rules as `slugify`, using the length that is left after the suffix. Example: with `existing={"the-quick-brown"}`, `unique_slug("The quick brown fox", existing, max_length=15)` returns `"the-quick-2"`.
3. If there is no room left for even one character of the base before the suffix, raise `ValueError`.

Keep the existing tests passing. They run with `python3 -m unittest`.
