"""SQLite storage for polls, options and votes (standard library only)."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

from server.models import Option, Poll

SCHEMA = """
CREATE TABLE IF NOT EXISTS polls (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    question   TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS options (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    poll_id  INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
    label    TEXT NOT NULL,
    position INTEGER NOT NULL,
    UNIQUE (id, poll_id)
);

-- One vote per voter per poll. The composite foreign key means the database itself
-- refuses a vote whose option belongs to a different poll.
CREATE TABLE IF NOT EXISTS votes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    poll_id    INTEGER NOT NULL,
    option_id  INTEGER NOT NULL,
    voter      TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (poll_id, voter),
    FOREIGN KEY (poll_id) REFERENCES polls(id) ON DELETE CASCADE,
    FOREIGN KEY (option_id, poll_id) REFERENCES options(id, poll_id) ON DELETE CASCADE
);
"""

# One query returns each poll with its options and vote counts.
_POLLS_WITH_COUNTS = """
SELECT p.id AS poll_id, p.question, p.created_at,
       o.id AS option_id, o.label, COUNT(v.id) AS votes
FROM polls p
JOIN options o ON o.poll_id = p.id
LEFT JOIN votes v ON v.option_id = o.id
WHERE {where}
GROUP BY p.id, o.id
ORDER BY p.id DESC, o.position
"""


class DuplicateVote(Exception):
    """The voter has already voted in this poll."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: str) -> None:
        self.path = str(path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """A short-lived connection per operation, so request threads never share one.

        Commits when the block succeeds and rolls back when it raises.
        """
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")  # off by default, and per connection
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def create_poll(self, question: str, labels: Sequence[str]) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                "INSERT INTO polls (question, created_at) VALUES (?, ?)", (question, _now())
            )
            poll_id = cursor.lastrowid
            conn.executemany(
                "INSERT INTO options (poll_id, label, position) VALUES (?, ?, ?)",
                [(poll_id, label, position) for position, label in enumerate(labels)],
            )
        return poll_id

    def get_poll(self, poll_id: int) -> Optional[Poll]:
        with self.connect() as conn:
            polls = self._load_polls(conn, "p.id = ?", (poll_id,))
        return polls[0] if polls else None

    def list_polls(self, limit: int = 50) -> List[Poll]:
        """Newest polls first."""
        where = "p.id IN (SELECT id FROM polls ORDER BY id DESC LIMIT ?)"
        with self.connect() as conn:
            return self._load_polls(conn, where, (limit,))

    def record_vote(self, poll_id: int, option_id: int, voter: str) -> None:
        """Insert a vote. Raises DuplicateVote if this voter already voted in the poll."""
        try:
            with self.connect() as conn:
                conn.execute(
                    "INSERT INTO votes (poll_id, option_id, voter, created_at) VALUES (?, ?, ?, ?)",
                    (poll_id, option_id, voter, _now()),
                )
        except sqlite3.IntegrityError as exc:
            if "UNIQUE" in str(exc):
                raise DuplicateVote() from exc
            raise

    @staticmethod
    def _load_polls(conn: sqlite3.Connection, where: str, params: Tuple) -> List[Poll]:
        rows = conn.execute(_POLLS_WITH_COUNTS.format(where=where), params).fetchall()
        grouped: Dict[int, dict] = {}
        for row in rows:  # rows arrive ordered, so dict insertion order is poll order
            entry = grouped.setdefault(
                row["poll_id"],
                {"question": row["question"], "created_at": row["created_at"], "options": []},
            )
            entry["options"].append(Option(row["option_id"], row["label"], row["votes"]))
        return [
            Poll(poll_id, e["question"], e["created_at"], tuple(e["options"]))
            for poll_id, e in grouped.items()
        ]
