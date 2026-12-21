"""Play PyPassant on a chess board in your browser: `pypassant board`.

Starts a small web server on this computer (127.0.0.1 only) and opens the board
in your browser. Move by dragging or clicking. After each reply the page shows
the rule that chose it and the other moves it weighed.
"""

from __future__ import annotations

import argparse
import base64
import json
import random
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs

import chess
import chess.svg

from pypassant.board.game import Game, GameError, rule_source

DEFAULT_PORT = 8642
MAX_BODY = 16_384


def _svg_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def piece_css() -> str:
    """CSS classes .p-wK ... .p-bP, with python-chess's piece drawings inlined."""
    rules = []
    for symbol in "KQRBNPkqrbnp":
        piece = chess.Piece.from_symbol(symbol)
        name = ("w" if piece.color == chess.WHITE else "b") + symbol.upper()
        rules.append(f'.p-{name}{{background-image:url("{_svg_uri(chess.svg.piece(piece))}")}}')
    return "\n".join(rules)


def page() -> bytes:
    html = resources.files("pypassant.board").joinpath("page.html").read_text(encoding="utf-8")
    icon = _svg_uri(chess.svg.piece(chess.Piece.from_symbol("N")))
    return html.replace("/*PIECES*/", piece_css()).replace("__ICON__", icon).encode()


class _Server(ThreadingHTTPServer):
    allow_reuse_port = False  # a second board must not share the first one's port
    daemon_threads = True


def make_server(game: Game, host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> _Server:
    lock = threading.Lock()
    html = page()

    class Handler(BaseHTTPRequestHandler):
        server_version = "pypassant"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

        def _host_ok(self) -> bool:
            # Only pages served from this server may talk to it (blocks DNS rebinding).
            port = self.server.server_address[1]
            return self.headers.get("Host", "") in {f"127.0.0.1:{port}", f"localhost:{port}"}

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, payload: object) -> None:
            self._send(status, json.dumps(payload).encode(), "application/json")

        def do_GET(self) -> None:  # noqa: N802
            if not self._host_ok():
                return self._json(403, {"error": "forbidden"})
            path, _, query = self.path.partition("?")
            if path == "/":
                self._send(200, html, "text/html; charset=utf-8")
            elif path == "/api/state":
                with lock:
                    self._json(200, {"states": [game.state()]})
            elif path == "/api/rule":
                name = parse_qs(query).get("name", [""])[0]
                try:
                    self._json(200, rule_source(name))
                except GameError as exc:
                    self._json(404, {"error": str(exc)})
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            if not self._host_ok():
                return self._json(403, {"error": "forbidden"})
            routes = {
                "/api/new": lambda data: {"states": game.new(str(data.get("color", "white")))},
                "/api/move": lambda data: {"states": game.move(str(data.get("move", "")))},
                "/api/undo": lambda data: {"states": game.undo()},
                "/api/hint": lambda data: game.hint(),
            }
            route = routes.get(self.path)
            if route is None:
                return self._json(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 <= length <= MAX_BODY:
                    raise GameError("request too large")
                data = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(data, dict):
                    raise GameError("expected a JSON object")
                with lock:
                    result = route(data)
            except (GameError, ValueError) as exc:
                return self._json(400, {"error": str(exc)})
            self._json(200, result)

    return _Server((host, port), Handler)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="pypassant board", description=__doc__)
    p.add_argument("--color", choices=["white", "black", "random"], default="white")
    p.add_argument("--fen", help="start every game from this position")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    p.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    args = p.parse_args(argv)
    color = random.choice(["white", "black"]) if args.color == "random" else args.color
    try:
        game = Game(color, start_fen=args.fen)
    except GameError as exc:
        sys.exit(f"pypassant board: {exc}")
    try:
        server = make_server(game, port=args.port)
    except OSError:  # port taken, maybe by another board: take any free one
        server = make_server(game, port=0)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"pypassant board: {url}\nPress Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        server.server_close()
