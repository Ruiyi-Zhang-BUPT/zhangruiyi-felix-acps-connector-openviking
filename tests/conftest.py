"""Shared local HTTP fixture for connector tests (offline, loopback only)."""

from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class LocalAPI:
    """A scripted loopback HTTP endpoint that records every request."""

    def __init__(self, responder):
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _handle(self):  # noqa: N802 - BaseHTTPRequestHandler API
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                split = urllib.parse.urlsplit(self.path)
                request = {
                    "method": self.command,
                    "path": split.path,
                    "query": urllib.parse.parse_qs(split.query, keep_blank_values=True),
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": raw.decode("utf-8"),
                }
                outer.requests.append(request)
                status, payload = responder(request)
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = _handle
            do_POST = _handle

            def log_message(self, format, *args):  # noqa: A002 - stdlib signature
                return

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._httpd.server_address[1]}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=5)


@pytest.fixture
def make_api():
    """Factory for loopback API servers, closed automatically after the test."""
    servers: list[LocalAPI] = []

    def factory(responder) -> LocalAPI:
        server = LocalAPI(responder)
        servers.append(server)
        return server

    yield factory
    for server in servers:
        server.close()
