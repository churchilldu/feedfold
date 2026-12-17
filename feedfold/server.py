"""Serve one folded feed over HTTP."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import monotonic
from typing import Callable


def serve(
    *,
    path: str,
    render: Callable[[], bytes],
    host: str,
    port: int,
    ttl: float,
) -> None:
    """Serve ``render()`` at ``path``, refetching the source at most every ``ttl`` seconds."""
    cached = {"at": float("-inf"), "body": b""}

    def body() -> bytes:
        if monotonic() - cached["at"] >= ttl:
            cached["body"] = render()
            cached["at"] = monotonic()
        return cached["body"]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != path:
                self.send_error(404, f"only {path} is served")
                return
            payload = body()
            self.send_response(200)
            self.send_header("Content-Type", "application/atom+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args) -> None:
            print(f"{self.address_string()} {format % args}", flush=True)

    print(f"serving http://{host}:{port}{path}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
