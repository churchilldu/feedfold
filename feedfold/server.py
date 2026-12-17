"""Serve folded feeds over HTTP."""

from __future__ import annotations

from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(*, routes: dict[str, Callable[[], bytes]], host: str, port: int) -> None:
    """Serve ``routes`` — one path per folded feed."""
    served = ", ".join(sorted(routes))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            render = routes.get(self.path)
            if render is None:
                self.send_error(404, f"only {served} is served")
                return
            payload = render()
            self.send_response(200)
            self.send_header("Content-Type", "application/atom+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args) -> None:
            print(f"{self.address_string()} {format % args}", flush=True)

    print(
        "serving " + ", ".join(f"http://{host}:{port}{path}" for path in sorted(routes)),
        flush=True,
    )
    ThreadingHTTPServer((host, port), Handler).serve_forever()
