"""Summary statistics for the numeric columns of a CSV file."""

from __future__ import annotations

import argparse
import csv
import re
import sys

NUMERIC = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)")


class CsvError(Exception):
    pass


def read_table(path: str, delimiter: str) -> tuple[list[str], list[list[str]]]:
    try:
        f = open(path, newline="", encoding="utf-8")
    except OSError:
        raise CsvError(f"{path}: cannot read file") from None
    with f:
        reader = csv.reader(f, delimiter=delimiter)
        header = None
        rows = []
        for row in reader:
            if not row or all(not cell.strip() for cell in row) and len(row) <= 1:
                continue
            cells = [cell.strip() for cell in row]
            if header is None:
                header = cells
                continue
            if len(cells) != len(header):
                raise CsvError(f"{path}:{reader.line_num}: expected {len(header)} fields, got {len(cells)}")
            rows.append(cells)
    if header is None:
        raise CsvError(f"{path}: empty file")
    return header, rows


def numeric_values(rows: list[list[str]], index: int) -> list[float] | None:
    """The column's values as floats, or None if the column isn't numeric."""
    values = []
    for row in rows:
        cell = row[index]
        if not cell:
            continue
        if not NUMERIC.fullmatch(cell):
            return None
        values.append(float(cell))
    return values or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="csvstats")
    parser.add_argument("file")
    parser.add_argument("--delimiter", default=",")
    parser.add_argument("--columns")
    args = parser.parse_args(argv)
    try:
        header, rows = read_table(args.file, args.delimiter)
        if args.columns is not None:
            names = [n.strip() for n in args.columns.split(",")]
            for name in names:
                if name not in header:
                    raise CsvError(f"unknown column: {name}")
            selected = []
            for name in names:
                values = numeric_values(rows, header.index(name))
                if values is None:
                    raise CsvError(f"column {name} is not numeric")
                selected.append((name, values))
        else:
            selected = [(name, v) for i, name in enumerate(header) if (v := numeric_values(rows, i)) is not None]
    except CsvError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if not selected:
        print("No numeric columns.")
    for name, values in selected:
        mean = sum(values) / len(values)
        print(f"{name}: count={len(values)} min={min(values):.2f} max={max(values):.2f} mean={mean:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
