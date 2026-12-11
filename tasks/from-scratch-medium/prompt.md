Write `verrange.py` in the root of this repo: a small library that checks version numbers against version ranges. Standard library only.

## Versions

- A version is 1 to 3 dot-separated parts: `MAJOR[.MINOR[.PATCH]]`. Each part is a non-negative integer without leading zeros (`0` is fine, `01` is not). Missing parts are 0, so `1.2` is the same version as `1.2.0`.
- No prefixes, suffixes or spaces inside a version (`v1.2`, `1.2.3-beta` and `1.2.3.4` are invalid).

`parse_version(text)` returns a `Version` object. `Version` objects compare with `==`, `<`, `>`, `<=` and `>=` by (major, minor, patch). `str(version)` always gives three parts: `str(parse_version("1.2")) == "1.2.0"`. Invalid text raises `ValueError`.

## Ranges

A range is one or more **sets** separated by `||`. A version matches the range if it matches **any** set. A set is one or more **comparators** separated by whitespace, and a version matches the set if it matches **all** of them. Any amount of whitespace is allowed around `||` and between comparators. There is no whitespace between an operator and its version.

Comparators:

| Comparator | Meaning |
|---|---|
| `>=V`, `>V`, `<=V`, `<V` | compare with V; missing parts of V are 0 (`<1.2` means `<1.2.0`) |
| `=V` or just `V`, all 3 parts given | exactly V |
| `=V` or just `V`, 1 or 2 parts given | same as the wildcard below: `1.2` means `1.2.x` |
| `1.x`, `1.*`, `1.2.x`, `1.2.*` | `>=1.0.0 <2.0.0`; `>=1.2.0 <1.3.0` |
| `*`, `x` | any version |
| `~V` | `~1.2.3` is `>=1.2.3 <1.3.0`; `~1.2` is `>=1.2.0 <1.3.0`; `~1` is `>=1.0.0 <2.0.0` |
| `^V` | at least V, below the next increase of the first non-zero part *among the parts given*; if all given parts are 0, the last given part is increased instead |

Caret examples: `^1.2.3` is `>=1.2.3 <2.0.0`; `^0.2.3` is `>=0.2.3 <0.3.0`; `^0.0.3` is `>=0.0.3 <0.0.4`; `^1.2` is `>=1.2.0 <2.0.0`; `^0` is `>=0.0.0 <1.0.0`; `^0.0` is `>=0.0.0 <0.1.0`.

Wildcards (`x` or `*`) can only replace trailing parts. `1.x.3` is invalid, and so are operators combined with wildcards (`>=1.x`) and `~`/`^` combined with wildcards.

An empty range, an empty set (as in `1.2 ||` or `|| 1.2`) and any malformed comparator raise `ValueError`.

## Functions

- `parse_version(text) -> Version`
- `satisfies(version, range) -> bool`: both arguments are strings. Raises `ValueError` if either is invalid.
- `max_satisfying(versions, range) -> str | None`: the highest version in the list `versions` (strings) that matches the range, returned exactly as written in the list. If several equal versions match (`1.2` and `1.2.0`), return the first of them in the list. Return `None` if nothing matches. Raises `ValueError` if the range or any version is invalid.
