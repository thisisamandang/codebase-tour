"""The syntax tree produced by the parser and walked by the evaluator."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Tuple, Union


@dataclass(frozen=True)
class Literal:
    value: Any  # int, float or str
    pos: int


@dataclass(frozen=True)
class Column:
    name: str
    pos: int


@dataclass(frozen=True)
class Compare:
    op: str  # one of = != < <= > >= contains
    left: "Expr"
    right: "Expr"
    pos: int  # position of the operator


@dataclass(frozen=True)
class Logical:
    op: str  # "and" or "or"
    left: "Expr"
    right: "Expr"
    pos: int


@dataclass(frozen=True)
class Not:
    operand: "Expr"
    pos: int


Expr = Union[Literal, Column, Compare, Logical, Not]


@dataclass(frozen=True)
class OrderKey:
    column: Column
    descending: bool = False


@dataclass(frozen=True)
class Query:
    columns: Optional[Tuple[Column, ...]]  # None means "*"
    where: Optional[Expr] = None
    order_by: Tuple[OrderKey, ...] = ()
    limit: Optional[int] = None
