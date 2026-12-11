Write `sheet.py` in the root of this repo: a small spreadsheet engine. Standard library only.

## API

```python
from sheet import Sheet

s = Sheet()
s.set("A1", "10")
s.set("A2", "=A1 * 2 + 1")
s.get("A2")      # 21
s.text("A2")     # '=A1 * 2 + 1'
```

- `Sheet.set(cell, text)` stores the text of a cell. Setting `""` makes the cell empty again.
- `Sheet.get(cell)` returns the cell's current value. Values always reflect the current contents of all cells: after a `set`, every cell that depends on it gives the new result.
- `Sheet.text(cell)` returns the text last set (`""` for an empty cell).
- A cell name is one letter `A`–`Z` followed by a row number `1`–`999` without leading zeros. Letters are case-insensitive (`b7` is `B7`). Passing an invalid cell name to `set`, `get` or `text` raises `ValueError`.

## Cell contents

- Empty: `get` returns `None`.
- Text starting with `=` is a formula (see below).
- Otherwise, if the text with surrounding whitespace removed matches an optional `-`, digits and an optional `.digits` part (`3`, `-2.5`), it's a number. `get` returns it as an `int` or `float`.
- Anything else is text. `get` returns it exactly as set.

## Formulas

After the `=`, a formula is an expression. Whitespace between tokens is ignored.

- Numbers: digits with an optional `.digits` part (`2`, `0.5`). No sign; use unary minus.
- Cell references, like `A1` or `b2` (case-insensitive).
- Binary `+`, `-`, `*`, `/` with the usual precedence (`*` and `/` before `+` and `-`), left-associative. Unary `-` binds tighter than `*` and `/`. Parentheses group.
- Functions `SUM`, `MIN`, `MAX` (case-insensitive) take one or more comma-separated arguments. An argument is an expression or a range like `A1:B3`, which is the rectangle between the two cells in any corner order. Ranges are only allowed as function arguments.

In arithmetic and as a direct function argument, an empty cell counts as `0`, and a text cell is an error. Inside a range, empty and text cells are skipped. `SUM`, `MIN` and `MAX` of no numbers give `0`.

A formula's value is an `int` or `float` (tests compare with `==`, and approximately for non-integer results).

## Errors

Errors are values: `get` returns them as these strings.

| Value | When |
|---|---|
| `#PARSE!` | the formula is malformed (including an empty formula `=`, a range outside a function argument, or a function with no arguments) |
| `#NAME?` | a function name other than `SUM`, `MIN`, `MAX` |
| `#REF!` | a reference that looks like a cell (letters then digits) but isn't a valid cell name, like `AA1`, `A0` or `A1000` |
| `#DIV/0!` | division by zero |
| `#VALUE!` | a text cell used in arithmetic or as a direct function argument |
| `#CYCLE!` | the cell is part of a reference cycle, or depends on a cell that is (a cell referring to itself is a cycle) |

If a formula uses a cell whose value is an error (directly or through a range), the formula's value is an error too. When several errors are involved, any of them may be returned, with one exception: a cell in a cycle, or depending on one, is always `#CYCLE!`.

Dependency chains can be up to 999 cells long (for example `A2` is `=A1+1`, `A3` is `=A2+1`, … up to `A999`), and `get` must work for them.

`get` must also stay fast when many formulas reach the same cells through different paths: for example 40 rows where `A2` and `B2` are both `=A1+B1`, `A3` and `B3` are both `=A2+B2`, and so on. Each `get` should finish in well under a second.
