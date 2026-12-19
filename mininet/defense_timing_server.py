"""Loopback-only service for defensive timing, separate from the Mininet agent."""
import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from defense_timing import measure_defense, record_defense


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path not in ("/api/defense-timing", "/api/defense-replay"):
            self.send_error(404)
            return
        if not hmac.compare_digest(self.headers.get("X-Defense-Timing-Token", "").encode(), token):
            self.send_error(403)
            return
        measure = record_defense if self.path == "/api/defense-replay" else measure_defense
        body = json.dumps(measure()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    token = Path("/etc/defense-timing.token").read_bytes().strip()
    if not token:
        raise SystemExit("Missing timing token")
    ThreadingHTTPServer(("127.0.0.1", 8091), Handler).serve_forever()
