"""Errors raised while lexing, parsing and evaluating a query.

Every error can carry the offset in the query text where the problem was found,
so the CLI can point at it with a caret.
"""
from __future__ import annotations

from typing import Optional


class QueryError(Exception):
    """A problem with the query or with the data it was run against."""

    kind = "error"

    def __init__(self, message: str, pos: Optional[int] = None) -> None:
        super().__init__(message)
        self.message = message
        self.pos = pos  # 0-based offset into the query text, if known

    def render(self, query: str) -> str:
        """Format the error for a terminal, with the offending spot marked."""
        if self.pos is None:
            return f"{self.kind}: {self.message}"
        line_start = query.rfind("\n", 0, self.pos) + 1
        line_end = query.find("\n", self.pos)
        if line_end == -1:
            line_end = len(query)
        line = query[line_start:line_end]
        offset = self.pos - line_start
        return (
            f"{self.kind} at position {self.pos + 1}: {self.message}\n"
            f"  {line}\n"
            f"  {' ' * offset}^"
        )


class QuerySyntaxError(QueryError):
    """The query text is not valid csvq."""

    kind = "syntax error"


class QueryEvalError(QueryError):
    """The query is valid but cannot run against this data."""

    kind = "error"
