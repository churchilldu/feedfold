"""Serve one folded feed over HTTP."""

from __future__ import annotations

from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(*, path: str, render: Callable[[], bytes], host: str, port: int) -> None:
    """Serve ``render()`` at ``path``."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path != path:
                self.send_error(404, f"only {path} is served")
                return
            payload = render()
            self.send_response(200)
            self.send_header("Content-Type", "application/atom+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args) -> None:
            print(f"{self.address_string()} {format % args}", flush=True)

    print(f"serving http://{host}:{port}{path}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
