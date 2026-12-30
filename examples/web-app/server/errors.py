"""Errors that carry an HTTP status so the server can turn them into JSON responses."""
from __future__ import annotations

from typing import Dict, Optional


class ApiError(Exception):
    """A client-visible failure. `status` is the HTTP status code to send."""

    def __init__(self, status: int, message: str, headers: Optional[Dict[str, str]] = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.headers = headers or {}  # extra response headers, e.g. Allow on a 405
