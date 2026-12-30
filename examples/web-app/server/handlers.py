"""Endpoint handlers. Each takes (request, db) and returns a Response or raises ApiError."""
from __future__ import annotations

import re
import uuid

from server.db import Database, DuplicateVote
from server.errors import ApiError
from server.http_types import Request, Response
from server.models import NewPoll, Poll, parse_vote_payload

VOTER_COOKIE = "voter"
VOTER_COOKIE_MAX_AGE = 60 * 60 * 24 * 365
_VOTER_ID = re.compile(r"^[0-9a-f]{32}$")


def _require_poll(db: Database, poll_id: int) -> Poll:
    poll = db.get_poll(poll_id)
    if poll is None:
        raise ApiError(404, "Poll %d does not exist" % poll_id)
    return poll


def list_polls(request: Request, db: Database) -> Response:
    return Response(200, {"polls": [poll.to_dict() for poll in db.list_polls()]})


def create_poll(request: Request, db: Database) -> Response:
    new_poll = NewPoll.from_payload(request.body)
    poll_id = db.create_poll(new_poll.question, new_poll.options)
    poll = _require_poll(db, poll_id)
    return Response(201, {"poll": poll.to_dict()}, {"Location": "/api/polls/%d" % poll_id})


def get_poll(request: Request, db: Database) -> Response:
    poll = _require_poll(db, int(request.params["poll_id"]))
    return Response(200, {"poll": poll.to_dict()})


def cast_vote(request: Request, db: Database) -> Response:
    """Record one vote and return the poll with fresh totals.

    A voter is identified by the `voter` cookie. First-time voters are issued one here,
    so the first vote succeeds and any later vote from the same browser gets a 409.
    """
    poll_id = int(request.params["poll_id"])
    option_id = parse_vote_payload(request.body)

    poll = _require_poll(db, poll_id)
    if option_id not in {option.id for option in poll.options}:
        raise ApiError(400, "Option %d does not belong to poll %d" % (option_id, poll_id))

    voter = request.cookies.get(VOTER_COOKIE, "")
    headers = {}
    if not _VOTER_ID.match(voter):  # missing or malformed; the server keeps no list of issued ids
        voter = uuid.uuid4().hex
        headers["Set-Cookie"] = "%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax" % (
            VOTER_COOKIE, voter, VOTER_COOKIE_MAX_AGE,
        )

    try:
        db.record_vote(poll_id, option_id, voter)
    except DuplicateVote:
        raise ApiError(409, "You have already voted in this poll") from None

    return Response(201, {"poll": _require_poll(db, poll_id).to_dict()}, headers)
