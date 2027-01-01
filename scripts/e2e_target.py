"""Deterministic HTTP targets for the isolated browser-test stack only."""

import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class TargetHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/slow":
            time.sleep(0.25)
        if self.path == "/busy":
            time.sleep(1)
        self.send_response(503 if self.path == "/down" else 200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"local monitoring target\n")


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8090), TargetHandler).serve_forever()
