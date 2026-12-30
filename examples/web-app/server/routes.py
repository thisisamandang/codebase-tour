"""The dispatch table: which handler serves which method and path."""
from __future__ import annotations

import re
from typing import Callable, Dict, List, Pattern, Tuple

from server import handlers
from server.errors import ApiError

Handler = Callable  # (Request, Database) -> Response

_Route = Tuple[str, Pattern, Handler]


def _route(method: str, template: str, handler: Handler) -> _Route:
    """Turn '/api/polls/<poll_id>' into an anchored regex with a named group."""
    # At most 18 digits: larger ids overflow SQLite's 64-bit integers, and can never exist.
    pattern = re.sub(r"<(\w+)>", r"(?P<\1>[0-9]{1,18})", template)
    return method, re.compile("^%s$" % pattern), handler


ROUTES: List[_Route] = [
    _route("GET", "/api/polls", handlers.list_polls),
    _route("POST", "/api/polls", handlers.create_poll),
    _route("GET", "/api/polls/<poll_id>", handlers.get_poll),
    _route("POST", "/api/polls/<poll_id>/votes", handlers.cast_vote),
]


def method_not_allowed(method: str, allowed: List[str]) -> ApiError:
    return ApiError(405, "Method %s is not allowed here" % method, {"Allow": ", ".join(sorted(allowed))})


def resolve(method: str, path: str) -> Tuple[Handler, Dict[str, str]]:
    """Find the handler and captured path parameters, or raise 404 / 405."""
    allowed: List[str] = []
    for route_method, pattern, handler in ROUTES:
        match = pattern.match(path)
        if not match:
            continue
        if route_method == method:
            return handler, match.groupdict()
        allowed.append(route_method)
    if allowed:
        raise method_not_allowed(method, allowed)
    raise ApiError(404, "No such endpoint: %s" % path)
