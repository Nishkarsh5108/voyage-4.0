"""Serve the website (web/static/) on this machine as Vercel does online: plain files, no build step, no API.

Usage : .venv\\Scripts\\python.exe -X utf8 web\\serve.py [--port 8766]
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".py": "text/plain; charset=utf-8", ".woff2": "font/woff2"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # always show the last edit
        super().end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    port = ap.parse_args().port
    print(f"http://127.0.0.1:{port}/  (Ctrl+C to stop)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(Path(__file__).parent / "static"))).serve_forever()
