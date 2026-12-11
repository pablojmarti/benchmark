Write `csvstats.py`, a command-line tool that prints summary statistics for the numeric columns of a CSV file. Put it in the root of this repo, use only the Python standard library, and make it runnable as `python3 csvstats.py FILE [options]`.

## Input

- The first row is the header with the column names. Every other row is data.
- Surrounding whitespace in a cell is ignored. Quoted fields work as in normal CSV.
- An empty cell is missing: it's skipped and not counted.
- A cell is numeric if it matches an optional `+` or `-`, then digits with an optional decimal part (`12`, `-3.5`, `0.25`, `.5`, `7.`). Nothing else counts as numeric (no `1e3`, `nan`, `1,000` or `$5`).
- A column is numeric if it has at least one non-empty cell and every non-empty cell is numeric.

## Output

One line per numeric column, in header order:

```
price: count=3 min=1.50 max=4.00 mean=2.50
```

`count` is the number of non-empty cells. `min`, `max` and `mean` are printed with exactly 2 decimals. Non-numeric columns are left out. If there are no numeric columns, print `No numeric columns.` Exit status 0.

## Options

- `--delimiter CHAR` sets the field separator (default `,`).
- `--columns a,b,...` reports only these columns, in the order given. A name that isn't in the header is an error: `unknown column: <name>`. A named column that isn't numeric is an error: `column <name> is not numeric`.

## Errors

Print `error: <message>` to stderr and exit with status 1:

- file can't be opened: `error: <FILE>: cannot read file`
- file has no header row (empty file): `error: <FILE>: empty file`
- a data row with a different number of fields than the header: `error: <FILE>:<line>: expected <N> fields, got <M>` (`<line>` is the line number in the file, counting every line including blank ones; the header is line 1). Completely blank lines are otherwise ignored.
- the two `--columns` errors above: `error: unknown column: <name>` and `error: column <name> is not numeric`
