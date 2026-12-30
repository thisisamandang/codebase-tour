"""Plain request/response values passed between the HTTP layer and the handlers.

Handlers never touch `http.server` directly, which keeps them testable without a socket.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict


@dataclass
class Request:
    method: str
    params: Dict[str, str] = field(default_factory=dict)   # captured from the route pattern
    cookies: Dict[str, str] = field(default_factory=dict)
    body: Any = None                                        # parsed JSON, or None


@dataclass
class Response:
    status: int
    body: Any = None                                        # JSON-serialisable
    headers: Dict[str, str] = field(default_factory=dict)
