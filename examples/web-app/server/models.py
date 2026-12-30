"""Domain objects and input validation for polls and votes."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from server.errors import ApiError

MAX_QUESTION_LENGTH = 200
MAX_OPTION_LENGTH = 100
MIN_OPTIONS = 2
MAX_OPTIONS = 10


@dataclass(frozen=True)
class Option:
    id: int
    label: str
    votes: int

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "label": self.label, "votes": self.votes}


@dataclass(frozen=True)
class Poll:
    id: int
    question: str
    created_at: str
    options: Tuple[Option, ...]

    @property
    def total_votes(self) -> int:
        return sum(option.votes for option in self.options)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "question": self.question,
            "created_at": self.created_at,
            "total_votes": self.total_votes,
            "options": [option.to_dict() for option in self.options],
        }


@dataclass(frozen=True)
class NewPoll:
    question: str
    options: List[str]

    @classmethod
    def from_payload(cls, payload: Any) -> "NewPoll":
        """Validate a decoded JSON body; raise ApiError(400) describing the first problem."""
        if not isinstance(payload, dict):
            raise ApiError(400, "Expected a JSON object with 'question' and 'options'")

        question = payload.get("question")
        if not isinstance(question, str) or not question.strip():
            raise ApiError(400, "A poll needs a non-empty question")
        question = question.strip()
        if len(question) > MAX_QUESTION_LENGTH:
            raise ApiError(400, "The question must be at most %d characters" % MAX_QUESTION_LENGTH)

        raw_options = payload.get("options")
        if not isinstance(raw_options, list) or not all(isinstance(o, str) for o in raw_options):
            raise ApiError(400, "'options' must be a list of strings")
        options = [o.strip() for o in raw_options]
        if any(not o for o in options):
            raise ApiError(400, "Options cannot be blank")
        if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
            raise ApiError(400, "A poll needs between %d and %d options" % (MIN_OPTIONS, MAX_OPTIONS))
        if any(len(o) > MAX_OPTION_LENGTH for o in options):
            raise ApiError(400, "Each option must be at most %d characters" % MAX_OPTION_LENGTH)
        if len({o.lower() for o in options}) != len(options):
            raise ApiError(400, "Options must be different from each other")

        return cls(question=question, options=options)


def parse_vote_payload(payload: Any) -> int:
    """Return the option id from a vote body such as {"option_id": 7}."""
    option_id = payload.get("option_id") if isinstance(payload, dict) else None
    # bool is an int subclass in Python; {"option_id": true} must not mean option 1.
    if not isinstance(option_id, int) or isinstance(option_id, bool):
        raise ApiError(400, "'option_id' must be an integer")
    return option_id
