"""Runs a parsed `Query` over CSV rows.

Rows are streamed from `csv.DictReader` one at a time and filtered as they
arrive. Only `order by` has to hold rows in memory; `limit` stops reading early
when there is no ordering.
"""
from __future__ import annotations

import difflib
import operator
from dataclasses import dataclass
from itertools import islice
from typing import Any, Callable, Dict, Iterable, Iterator, List, Tuple

from .errors import QueryEvalError
from .inference import open_reader, typed_rows
from .nodes import Column, Compare, Expr, Literal, Logical, Not, OrderKey, Query

Row = Dict[str, Any]

_COMPARATORS: Dict[str, Callable[[Any, Any], bool]] = {
    "=": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}


@dataclass
class ResultSet:
    columns: List[str]
    rows: Iterator[List[Any]]  # lazy: nothing is read until it is iterated


def execute(query: Query, lines: Iterable[str]) -> ResultSet:
    """Plan `query` against the CSV in `lines` and return its (lazy) result."""
    reader = open_reader(lines)
    header = list(reader.fieldnames or [])
    _check_columns(query, header)
    selected = [c.name for c in query.columns] if query.columns is not None else header

    rows: Iterator[Row] = typed_rows(reader)
    if query.where is not None:
        where = query.where
        rows = (row for row in rows if _evaluate(where, row))
    if query.order_by:
        rows = iter(_sort(list(rows), query.order_by))
    if query.limit is not None:
        rows = islice(rows, query.limit)
    return ResultSet(selected, ([row[name] for name in selected] for row in rows))


# -- validation ----------------------------------------------------------

def _check_columns(query: Query, header: List[str]) -> None:
    """Fail before reading any data if the query names a column that is missing."""
    for column in query.columns or ():
        _require_column(column, header)
    if query.where is not None:
        _check_expr(query.where, header)
    for key in query.order_by:
        _require_column(key.column, header)


def _check_expr(node: Expr, header: List[str]) -> None:
    if isinstance(node, Column):
        _require_column(node, header)
    elif isinstance(node, (Compare, Logical)):
        _check_expr(node.left, header)
        _check_expr(node.right, header)
    elif isinstance(node, Not):
        _check_expr(node.operand, header)


def _require_column(column: Column, header: List[str]) -> None:
    if column.name in header:
        return
    message = f"unknown column '{column.name}'"
    close = difflib.get_close_matches(column.name, header, n=1)
    if close:
        message += f" (did you mean '{close[0]}'?)"
    else:
        message += f" (available: {', '.join(header)})"
    raise QueryEvalError(message, column.pos)


# -- expression evaluation -----------------------------------------------

def _evaluate(node: Expr, row: Row) -> Any:
    if isinstance(node, Literal):
        return node.value
    if isinstance(node, Column):
        return row[node.name]
    if isinstance(node, Not):
        return not _evaluate(node.operand, row)
    if isinstance(node, Logical):
        left = bool(_evaluate(node.left, row))
        if node.op == "and":
            return left and bool(_evaluate(node.right, row))
        return left or bool(_evaluate(node.right, row))
    if isinstance(node, Compare):
        return _compare(node, _evaluate(node.left, row), _evaluate(node.right, row))
    raise TypeError(f"unknown node {node!r}")


def _compare(node: Compare, left: Any, right: Any) -> bool:
    # An empty cell never matches a comparison, so `not (x > 1)` does match it.
    if left is None or right is None:
        return False
    if node.op == "contains":
        return str(right).lower() in str(left).lower()
    if _is_number(left) != _is_number(right):
        if node.op == "=":
            return False
        if node.op == "!=":
            return True
        raise QueryEvalError(
            f"cannot compare {_describe(left)} with {_describe(right)} using '{node.op}'",
            node.pos,
        )
    return _COMPARATORS[node.op](left, right)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float))


def _describe(value: Any) -> str:
    return f"number {value}" if _is_number(value) else f"text {value!r}"


# -- ordering ------------------------------------------------------------

def _sort(rows: List[Row], keys: Tuple[OrderKey, ...]) -> List[Row]:
    # Python's sort is stable, so sorting by the last key first and the first
    # key last gives a correct multi-key ordering.
    for key in reversed(keys):
        name = key.column.name
        rows.sort(key=lambda row: _sort_key(row[name], key.descending), reverse=key.descending)
    return rows


def _sort_key(value: Any, descending: bool) -> Tuple[bool, int, Any]:
    """Sort key that puts numbers before text and empty cells last either way."""
    present = value is not None
    # `reverse=True` flips the whole key, so flip the flag and the type rank too
    # to keep empties last and numbers before text in descending order.
    flag = present if descending else not present
    if not present:
        return (flag, 0, 0)
    if _is_number(value):
        return (flag, 1 if descending else 0, value)
    return (flag, 0 if descending else 1, value.casefold())
