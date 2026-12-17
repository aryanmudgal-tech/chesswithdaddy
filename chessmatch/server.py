"""Shows a game in the browser. Read-only, and only reachable from this computer."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import chess
import chess.svg

from chessmatch.match import Match

WEB = Path(__file__).parent / "web"
PAGES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
PIECES = {f"/pieces/{symbol}.svg": chess.svg.piece(chess.Piece.from_symbol(symbol)) for symbol in "PNBRQK"}
PIECES |= {f"/pieces/b{symbol}.svg": chess.svg.piece(chess.Piece.from_symbol(symbol)) for symbol in "pnbrqk"}


def serve(match: Match, port: int = 8765) -> str:
    """Start serving in the background and return the address to open."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path in PAGES:
                name, kind = PAGES[url.path]
                self._send(200, kind, (WEB / name).read_bytes())
            elif url.path in PIECES:
                self._send(200, "image/svg+xml", PIECES[url.path].encode())
            elif url.path == "/api/state":
                since = parse_qs(url.query).get("since", ["0"])[0]
                state = match.view(int(since) if since.isdecimal() else 0)
                self._send(200, "application/json", json.dumps(state).encode())
            else:
                self._send(404, "text/plain", b"Not found")

        def _send(self, status, kind, body):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:  # something else is using that port, so take any free one
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://localhost:{server.server_port}"
