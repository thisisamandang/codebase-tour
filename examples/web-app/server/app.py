"""HTTP entry point: serves web/ statically and dispatches /api/* through the route table.

Run with `python3 server/app.py` (or `python3 -m server.app`). Environment:
  PORT         port to listen on (default 8000)
  HOST         interface to bind (default 127.0.0.1)
  POLLBOX_DB   path of the SQLite file (default: pollbox.db next to this file)
"""
from __future__ import annotations

import json
import logging
import os
import sys
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import unquote, urlsplit

if __package__ in (None, ""):  # started as `python3 server/app.py`: make `server` importable
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import routes  # noqa: E402
from server.db import Database  # noqa: E402
from server.errors import ApiError  # noqa: E402
from server.http_types import Request  # noqa: E402

log = logging.getLogger("pollbox")

WEB_ROOT = (Path(__file__).resolve().parent.parent / "web").resolve()
DEFAULT_DB_PATH = Path(__file__).resolve().parent / "pollbox.db"
MAX_BODY_BYTES = 64 * 1024

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class PollboxServer(ThreadingHTTPServer):
    def __init__(self, address: Tuple[str, int], db: Database) -> None:
        super().__init__(address, RequestHandler)
        self.db = db


class RequestHandler(BaseHTTPRequestHandler):
    server: PollboxServer
    server_version = "Pollbox/0.1"

    def do_GET(self) -> None:
        self._dispatch()

    def do_POST(self) -> None:
        self._dispatch()

    def _dispatch(self) -> None:
        url = urlsplit(self.path)
        try:
            if url.path.startswith("/api/"):
                self._handle_api(url.path)
            elif self.command == "GET":
                self._serve_static(url.path)
            else:
                raise routes.method_not_allowed(self.command, ["GET"])
        except ApiError as err:
            self._send_json(err.status, {"error": err.message}, err.headers)
        except Exception:  # a bug in a handler must not kill the connection thread silently
            log.exception("unhandled error for %s %s", self.command, self.path)
            self._send_json(500, {"error": "Internal server error"})

    # Route every other verb through the same path so clients get a JSON 405 with an Allow
    # header, not the library's HTML 501 page.
    do_HEAD = do_OPTIONS = do_PUT = do_PATCH = do_DELETE = _dispatch

    def _handle_api(self, path: str) -> None:
        handler, params = routes.resolve(self.command, path)
        request = Request(
            method=self.command,
            params=params,
            cookies=self._read_cookies(),
            body=self._read_json_body() if self.command == "POST" else None,
        )
        response = handler(request, self.server.db)
        self._send_json(response.status, response.body, response.headers)

    def _read_json_body(self) -> Optional[Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "Invalid Content-Length header") from None
        if length > MAX_BODY_BYTES:
            raise ApiError(413, "Request body is too large")
        if length == 0:
            return None
        try:
            return json.loads(self.rfile.read(length))
        except ValueError:  # includes JSONDecodeError and UnicodeDecodeError
            raise ApiError(400, "Request body must be valid JSON") from None

    def _read_cookies(self) -> Dict[str, str]:
        jar: SimpleCookie = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except CookieError:
            return {}
        return {name: morsel.value for name, morsel in jar.items()}

    def _serve_static(self, url_path: str) -> None:
        relative = unquote(url_path).lstrip("/") or "index.html"
        try:
            target = (WEB_ROOT / relative).resolve()
            inside_web_root = target.is_relative_to(WEB_ROOT)  # blocks ../ traversal
        except ValueError:  # e.g. an embedded NUL byte
            inside_web_root = False
        if not inside_web_root or not target.is_file():
            raise ApiError(404, "Not found: %s" % url_path)
        content_type = CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        self._send(200, target.read_bytes(), content_type)

    def _send_json(self, status: int, body: Any, headers: Optional[Dict[str, str]] = None) -> None:
        payload = json.dumps(body).encode("utf-8")
        self._send(status, payload, "application/json", {"Cache-Control": "no-store", **(headers or {})})

    def _send(self, status: int, body: bytes, content_type: str,
              headers: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":  # HEAD replies carry the headers only
            self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        log.info("%s - %s", self.address_string(), format % args)


def create_server(host: str, port: int, db: Database) -> PollboxServer:
    db.init_schema()  # creates the SQLite file on first run
    return PollboxServer((host, port), db)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    db = Database(os.environ.get("POLLBOX_DB", str(DEFAULT_DB_PATH)))
    server = create_server(host, port, db)
    log.info("Pollbox listening on http://%s:%d (database: %s)", host, server.server_address[1], db.path)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
