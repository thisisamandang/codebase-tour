"""Recursive-descent parser: tokens in, a `Query` tree out.

Grammar (keywords are case-insensitive):

    query     := SELECT columns [WHERE expr] [ORDER BY key {, key}] [LIMIT number]
    columns   := * | column {, column}
    key       := column [ASC | DESC]
    expr      := and_expr {OR and_expr}
    and_expr  := not_expr {AND not_expr}
    not_expr  := NOT not_expr | predicate
    predicate := ( expr ) | operand (= | != | < | <= | > | >= | CONTAINS) operand
    operand   := column | number | string
"""
from __future__ import annotations

from typing import List, NoReturn, Optional, Tuple

from .errors import QuerySyntaxError
from .lexer import COMMA, EOF, IDENT, KEYWORD, LPAREN, NUMBER, OP, RPAREN, STAR, STRING, Token, tokenize
from .nodes import Column, Compare, Expr, Literal, Logical, Not, OrderKey, Query


def parse(query: str) -> Query:
    """Parse query text into a `Query`, raising `QuerySyntaxError` on bad input."""
    return _Parser(tokenize(query)).parse_query()


class _Parser:
    def __init__(self, tokens: List[Token]) -> None:
        self._tokens = tokens
        self._index = 0

    # -- token helpers -------------------------------------------------

    def _peek(self) -> Token:
        return self._tokens[self._index]

    def _advance(self) -> Token:
        token = self._tokens[self._index]
        if token.kind != EOF:
            self._index += 1
        return token

    def _at_keyword(self, word: str) -> bool:
        token = self._peek()
        return token.kind == KEYWORD and token.value == word

    def _accept_keyword(self, word: str) -> Optional[Token]:
        return self._advance() if self._at_keyword(word) else None

    def _expect_keyword(self, word: str) -> Token:
        if not self._at_keyword(word):
            self._fail(f"'{word}'")
        return self._advance()

    def _fail(self, expected: str) -> NoReturn:
        token = self._peek()
        found = "end of query" if token.kind == EOF else repr(token.text)
        raise QuerySyntaxError(f"expected {expected}, found {found}", token.pos)

    # -- grammar rules -------------------------------------------------

    def parse_query(self) -> Query:
        self._expect_keyword("select")
        columns = self._parse_columns()

        where = None
        if self._accept_keyword("where"):
            where = self._parse_or()

        order_by: List[OrderKey] = []
        if self._accept_keyword("order"):
            self._expect_keyword("by")
            order_by.append(self._parse_order_key())
            while self._peek().kind == COMMA:
                self._advance()
                order_by.append(self._parse_order_key())

        limit = None
        if self._accept_keyword("limit"):
            limit = self._parse_limit()

        if self._peek().kind != EOF:
            self._fail("end of query")
        return Query(columns, where, tuple(order_by), limit)

    def _parse_columns(self) -> Optional[Tuple[Column, ...]]:
        if self._peek().kind == STAR:
            self._advance()
            return None
        columns = [self._parse_column("a column name or '*'")]
        while self._peek().kind == COMMA:
            self._advance()
            columns.append(self._parse_column("a column name"))
        return tuple(columns)

    def _parse_column(self, expected: str = "a column name") -> Column:
        token = self._peek()
        if token.kind != IDENT:
            self._fail(expected)
        self._advance()
        return Column(token.value, token.pos)

    def _parse_order_key(self) -> OrderKey:
        column = self._parse_column()
        descending = False
        if self._accept_keyword("desc"):
            descending = True
        else:
            self._accept_keyword("asc")
        return OrderKey(column, descending)

    def _parse_limit(self) -> int:
        token = self._peek()
        if token.kind != NUMBER or not isinstance(token.value, int) or token.value < 0:
            self._fail("a non-negative whole number")
        self._advance()
        return token.value

    def _parse_or(self) -> Expr:
        left = self._parse_and()
        while self._at_keyword("or"):
            op = self._advance()
            left = Logical("or", left, self._parse_and(), op.pos)
        return left

    def _parse_and(self) -> Expr:
        left = self._parse_not()
        while self._at_keyword("and"):
            op = self._advance()
            left = Logical("and", left, self._parse_not(), op.pos)
        return left

    def _parse_not(self) -> Expr:
        if self._at_keyword("not"):
            op = self._advance()
            return Not(self._parse_not(), op.pos)
        return self._parse_predicate()

    def _parse_predicate(self) -> Expr:
        if self._peek().kind == LPAREN:
            self._advance()
            inner = self._parse_or()
            if self._peek().kind != RPAREN:
                self._fail("')'")
            self._advance()
            return inner

        left = self._parse_operand()
        token = self._peek()
        if token.kind == OP or (token.kind == KEYWORD and token.value == "contains"):
            self._advance()
            return Compare(token.value, left, self._parse_operand(), token.pos)
        self._fail("a comparison operator such as '=', '>' or 'contains'")

    def _parse_operand(self) -> Expr:
        token = self._peek()
        if token.kind == IDENT:
            self._advance()
            return Column(token.value, token.pos)
        if token.kind in (NUMBER, STRING):
            self._advance()
            return Literal(token.value, token.pos)
        self._fail("a column name or a value")
