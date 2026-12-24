"""The demo app on this computer: one search, every supplier, each hotel and room once, and the evidence for every merge.

Usage : python app/server.py [--port 8770] [--open]
With TBO's catalogue in data/ it runs on that, and can ask TBO's staging API for live prices (credentials file as described in canon/tbo.py). It only ever reads: nothing
here can book. Without data/, or with --open, it runs on the open data in app/static/open, which needs Python 3.11 or newer and no packages.
The server answers this computer only (127.0.0.1).
"""
import argparse
import mimetypes
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if sys.version_info < (3, 11):
    sys.exit(f"Canon needs Python 3.11 or newer. This is Python {sys.version.split()[0]}.")
sys.path.insert(0, str(ROOT))
from app import api  # noqa: E402

KINDS = {".js": "text/javascript", ".css": "text/css", ".bin": "application/octet-stream", ".woff2": "font/woff2"}       # not left to the machine: a Windows registry can call .js plain text, and browsers refuse that


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, body: bytes, kind: str):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, *request):
        code, body = api.answer(*request)
        self._send(code, body.encode(), "application/json; charset=utf-8")

    def _local(self) -> bool:
        """Only pages opened on this machine under its own address may talk to the server."""
        if (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost"):
            return True
        self._send(403, b"open http://127.0.0.1", "text/plain")
        return False

    def do_GET(self):
        if not self._local():
            return None
        u = urlparse(self.path)
        if u.path in api.GET:
            return self._json(u.path, u.query)
        if u.path in api.BYTES:
            return self._send(200, api.BYTES[u.path](), "application/octet-stream")
        base = ROOT / "web/static/fonts" if u.path.startswith("/fonts/") else HERE / "static"
        f = (base / (u.path.removeprefix("/fonts/") if u.path.startswith("/fonts/") else u.path.lstrip("/") or "index.html")).resolve()
        if not f.is_relative_to(base.resolve()) or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        self._send(200, f.read_bytes(), KINDS.get(f.suffix) or mimetypes.guess_type(f.name)[0] or "application/octet-stream")

    def do_POST(self):
        if not self._local():
            return None
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        if u.path not in api.POST or n > 2_000_000 or "json" not in (self.headers.get("Content-Type") or ""):
            return self._send(404, b"not found", "text/plain")
        self._json(u.path, "", self.rfile.read(n).decode("utf-8", "replace"))

    def log_message(self, *a):
        pass


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        """A page that is closed or reloaded drops its open connections. That is no error, so it is not printed."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--open", action="store_true", help="run on open data although TBO's catalogue is here")
    args = ap.parse_args()
    at = f"Canon is running at http://127.0.0.1:{args.port}/"
    if args.open or not (ROOT / "data/processed/room_books.pkl").exists():
        from app.open_engine import OpenEngine
        E = OpenEngine()
        api.use(E)
        print(f"Open data: {len(E.stays):,} real hotels of Dubai; suppliers, rooms and prices are invented. TBO's catalogue is private and not part of the repository.\n{at}", flush=True)
    else:
        print("loading the catalogue ...", flush=True)
        from app.engine import Engine
        E = Engine()
        E.invent()
        api.use(E)
        print(f"{len(E.hotels):,} TBO hotels, {sum(E.listed.values()):,} room names loaded in {E.loaded_s} s\n{at}", flush=True)
        threading.Thread(target=E.prepare, daemon=True).start()
    Server(("127.0.0.1", args.port), Handler).serve_forever()
