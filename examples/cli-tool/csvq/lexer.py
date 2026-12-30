"""Turns query text into a flat list of tokens."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, List, Tuple

from .errors import QuerySyntaxError

NUMBER = "number"
STRING = "string"
IDENT = "ident"
KEYWORD = "keyword"
OP = "op"
COMMA = "comma"
LPAREN = "lparen"
RPAREN = "rparen"
STAR = "star"
EOF = "eof"

KEYWORDS = frozenset(
    {"select", "where", "order", "by", "limit", "asc", "desc", "and", "or", "not", "contains"}
)

# Longest first so "<=" is not read as "<" followed by "=".
_OPERATORS = ("<=", ">=", "!=", "<>", "=", "<", ">")
_PUNCTUATION = {",": COMMA, "(": LPAREN, ")": RPAREN, "*": STAR}

_NUMBER_RE = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class Token:
    kind: str
    value: Any  # parsed value: number, unquoted string, lowercase keyword, ...
    pos: int  # offset of the first character in the query
    text: str  # the source text, for error messages


def tokenize(query: str) -> List[Token]:
    """Split `query` into tokens. The last token is always EOF."""
    tokens: List[Token] = []
    i = 0
    while i < len(query):
        ch = query[i]
        if ch.isspace():
            i += 1
            continue

        if ch in _PUNCTUATION:
            tokens.append(Token(_PUNCTUATION[ch], ch, i, ch))
            i += 1
            continue

        operator = next((op for op in _OPERATORS if query.startswith(op, i)), None)
        if operator is not None:
            value = "!=" if operator == "<>" else operator
            tokens.append(Token(OP, value, i, operator))
            i += len(operator)
            continue

        if ch in "'\"":
            value, end = _read_quoted(query, i, "string literal")
            tokens.append(Token(STRING, value, i, query[i:end]))
            i = end
            continue

        if ch == "`":
            value, end = _read_quoted(query, i, "quoted column name")
            tokens.append(Token(IDENT, value, i, query[i:end]))
            i = end
            continue

        match = _NUMBER_RE.match(query, i)
        if match:
            end = match.end()
            if end < len(query) and (query[end].isalnum() or query[end] == "_"):
                raise QuerySyntaxError("invalid number", i)
            text = match.group()
            value = float(text) if match.group(1) else int(text)
            tokens.append(Token(NUMBER, value, i, text))
            i = end
            continue

        match = _WORD_RE.match(query, i)
        if match:
            text = match.group()
            lowered = text.lower()
            if lowered in KEYWORDS:
                tokens.append(Token(KEYWORD, lowered, i, text))
            else:
                tokens.append(Token(IDENT, text, i, text))
            i = match.end()
            continue

        raise QuerySyntaxError(f"unexpected character {ch!r}", i)

    tokens.append(Token(EOF, None, len(query), ""))
    return tokens


def _read_quoted(query: str, start: int, what: str) -> Tuple[str, int]:
    """Read a quoted run starting at `start`; a doubled quote is a literal quote."""
    quote = query[start]
    chars: List[str] = []
    i = start + 1
    while i < len(query):
        ch = query[i]
        if ch == quote:
            if query[i + 1 : i + 2] == quote:
                chars.append(quote)
                i += 2
                continue
            return "".join(chars), i + 1
        chars.append(ch)
        i += 1
    raise QuerySyntaxError(f"unterminated {what}", start)
