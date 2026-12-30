"""Reading CSV input and guessing the type of each cell and column.

CSV has no types, so every cell is typed on the way in: whole numbers become
int, other numbers become float, empty cells become None, anything else stays
text. The `schema` command applies the same rule to a whole column.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Iterator, List, Optional

from .errors import QueryEvalError

_INT_RE = re.compile(r"[+-]?[0-9]+")
_FLOAT_RE = re.compile(r"[+-]?([0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)([eE][+-]?[0-9]+)?")


def infer_value(text: Optional[str]) -> Any:
    """Convert one raw CSV cell to int, float, str or None (for empty)."""
    if text is None:
        return None
    text = text.strip()
    if not text:
        return None
    if _INT_RE.fullmatch(text):
        digits = text.lstrip("+-")
        if len(digits) > 1 and digits.startswith("0"):
            return text  # an identifier such as a zip code, not a number
        return int(text)
    if _FLOAT_RE.fullmatch(text):
        return float(text)
    return text


def open_reader(lines: Iterable[str]) -> csv.DictReader:
    """Wrap `lines` in a DictReader, checking that there is a header row."""
    reader = csv.DictReader(lines)
    if not reader.fieldnames:
        raise QueryEvalError("the CSV file has no header row")
    return reader


def typed_rows(reader: csv.DictReader) -> Iterator[Dict[str, Any]]:
    """Stream rows from `reader` with every cell converted by `infer_value`."""
    names = reader.fieldnames or []
    for raw in reader:
        yield {name: infer_value(raw.get(name)) for name in names}


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    type: str  # "int", "float", "str" or "empty"
    empty: int  # how many rows have no value in this column


def infer_schema(lines: Iterable[str]) -> List[ColumnInfo]:
    """Scan the whole input and report one `ColumnInfo` per column."""
    reader = open_reader(lines)
    names = list(reader.fieldnames or [])
    seen: Dict[str, set] = {name: set() for name in names}
    empty = {name: 0 for name in names}
    for row in typed_rows(reader):
        for name, value in row.items():
            if value is None:
                empty[name] += 1
            else:
                seen[name].add(type(value))
    return [ColumnInfo(name, _column_type(seen[name]), empty[name]) for name in names]


def _column_type(kinds: set) -> str:
    if not kinds:
        return "empty"
    if kinds == {int}:
        return "int"
    if kinds <= {int, float}:
        return "float"
    return "str"
