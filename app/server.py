"""Canon demo: one search, every supplier, each hotel and room once, and the evidence for every merge.

Usage : .venv\\Scripts\\python.exe -X utf8 app\\server.py [--port 8770]
Binds 127.0.0.1 only. Reads TBO data from data/ (never published); live searches use the credentials file described in canon/tbo.py and only ever
read: nothing here can book.
"""
import argparse
import json
import mimetypes
import sys
import threading
import time
import traceback
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from app.engine import MOST, Engine, words  # noqa: E402
from canon.roomgroup import split_perks  # noqa: E402
from canon.rooms import parse_room  # noqa: E402

E: Engine | None = None
SEARCHES: dict = {}                      # id -> {"cards", "answers", "at"}; the last few only
LOCK = threading.Lock()


def _hotel(cid) -> dict:
    c = (E.codes.get(cid) or [""])[0]
    h = E.hotels.get(c, {})
    return {"cid": cid if isinstance(cid, str) else "/".join(cid), "name": E.cat.names.get(cid) or h.get("name", ""), "stars": h.get("stars", 0), "address": h.get("address", ""), "image": h.get("image", ""),
            "lat": h.get("lat", 0), "lon": h.get("lon", 0), "codes": len(E.codes.get(cid, []))}


def _titles(rooms) -> list:
    """Room titles of one hotel. Two rooms can share a title when only one of them has a kitchen or a jacuzzi: that one then says so, if every offer in it does."""
    often, out = Counter(r[1] for r in rooms), []
    for _, title, plans, _ in rooms:
        if often[title] > 1 and not title.endswith("type not stated"):
            said = [parse_room(split_perks(o[2][0])[0]).features for _, offers in plans for o in offers]
            title += "".join(f" with {x.title()}" for x in ("kitchen", "jacuzzi") if all(x in f for f in said))
        out.append(title)
    return out


def _own(answers):
    """(supplier's place in the search, hotel, what it sent), in the order the answers came in."""
    at = E.cat.hotels.get
    for i, (sup, hs) in enumerate(answers):
        for c, rs in hs:
            yield i, at((sup, c), (sup, c)), rs


def _digit(k: int) -> str:
    """A small count or index as one character, so that a string can carry one number per offer. The page takes 48 off again."""
    return chr(48 + min(k, 50_000))


def search(q: dict) -> dict:
    """One search. With light=1 only the counts and the price of each hotel, for the supplier control while it is being dragged."""
    city, n = q.get("city", "dubai"), max(1, min(MOST, int(q.get("suppliers", 1))))
    if q.get("mode") == "live":
        res, seen = E.live(city, q["checkin"], max(1, min(14, int(q.get("nights", 2)))), max(1, min(4, int(q.get("adults", 2)))), max(100, min(1000, int(q.get("hotels", 400))))), False
        answers = E.simulate(res, n) if n > 1 else E.answers(res)
    else:
        (res, every), seen = E.suppliers(city), city in E.seen
        answers = every[:n]
    cards, ms = E.merge(answers, res["adults"], seen)
    feeds = [[len(hs), sum(len(rs) for _, rs in hs)] for _, hs in answers]
    out = {"city": city, "suppliers": n, "merge_ms": ms, "before": {"hotel_answers": sum(f[0] for f in feeds), "offers": sum(f[1] for f in feeds)},
           "after": {"hotels": len(cards), "rooms": sum(len(c[2]) for c in cards), "plans": sum(len(r[2]) for c in cards for r in c[2])}}
    if q.get("light"):
        return {**out, "prices": {str(c[1]): c[0] for c in cards}}
    sid = f"s{int(time.time() * 1000)}"
    with LOCK:
        SEARCHES[sid] = {"cards": {str(c[1]): c for c in cards}, "answers": answers, "at": time.time()}
        for old in sorted(SEARCHES, key=lambda k: SEARCHES[k]["at"])[:-6]:
            del SEARCHES[old]
    room_of = {id(r): i for _, _, rooms in cards for i, (_, _, ps, _) in enumerate(rooms) for _, os in ps for _, _, r in os}      # the merge keeps what a supplier sent, so every line finds its room
    lines, sent = {}, {}
    for i, cid, rs in _own(answers):
        lines.setdefault(cid, []).extend(_digit(room_of[id(r)]) for r in rs)
        by = sent.setdefault(cid, [0] * n)
        by[i] += len(rs)
    rows = [{**_hotel(cid), "from": price, "rooms": len(rooms), "plans": sum(len(r[2]) for r in rooms), "offers": len(lines[cid]), "suppliers": sum(1 for k in sent[cid] if k), "first": list(dict.fromkeys(r[1] for r in rooms))[:3],
             "lines": "".join(lines[cid]), "sent": "".join(map(_digit, sent[cid]))} for price, cid, rooms in cards]
    return {**out, "id": sid, "checkin": res["checkin"], "checkout": res["checkout"], "adults": res["adults"], "mode": q.get("mode", "saved"), "wait_s": res["wall_s"], "hotels_asked": res["hotels_asked"], "feeds": feeds, "cards": rows}


def hotel(q: dict) -> dict:
    s = SEARCHES.get(q.get("search", ""))
    if not s or q["cid"] not in s["cards"]:
        raise KeyError("This search has expired. Search again.")
    _, cid, rooms = s["cards"][q["cid"]]
    B = E.cat.books[cid]
    ev, named = E.evidence.get(cid, {}), E.cat.names.get(cid, "")
    out = []
    for (price, _, ps, f), title in zip(rooms, _titles(rooms)):
        v = ev.get(f)
        out.append({"room": title, "family": f, "from": price, "verdict": "vague" if title.endswith("type not stated") else v["verdict"] if v else "unseen", "merged": v["names"] if v else 0,
                    "sizes": E.sizes(cid, f), "photo": E.photo(cid, f), "plans": [
                        {"meals": m, "cancel": c, "offers": [{"supplier": sup, "price": p, "name": r[0], "version": E.cat.bed_and_view(cid, r[0]), "until": r[5], "sent": _terms(r)} for p, sup, r in os]} for (m, c), os in ps]})
    place = {id(r): (i, j) for i, (_, _, ps, _) in enumerate(rooms) for j, (_, os) in enumerate(ps) for _, _, r in os}
    lines = [[i, r[0], _terms(r), r[1], *place[id(r)]] for i, c, rs in _own(s["answers"]) if c == cid for r in rs]
    return {**_hotel(cid), "rooms": out, "lines": lines, "words": {n: words(n, named) for n in {x[1] for x in lines}}, "match": E.hotel_evidence(cid), "static": {"names": E.listed.get(cid, 0), "rooms": len(B.family_titles)}}


def _terms(r) -> str:
    """Meals and cancellation in the supplier's own fields; empty when everything is in the room name."""
    return " / ".join(x for x in (str(r[2] or "").replace("_", " "), {True: "refundable", False: "not refundable"}.get(r[3], "")) if x)


def scale(_q) -> dict:
    out = {}
    for k in ("scale", "serve", "room_group", "room_choice", "room_evidence", "tbo_hotels", "pair_llm"):
        p = ROOT / f"reports/models/{k}.json"
        if p.exists():
            out[k] = json.loads(p.read_text(encoding="utf-8"))
    return out


GET = {"/api/status": lambda q: {"hotels": len(E.hotels), "pinned": sum(1 for h in E.hotels.values() if h["lat"] or h["lon"]), "canonical": len(E.codes), "names": sum(E.listed.values()), "loaded_s": E.loaded_s},
       "/api/search": search, "/api/hotel": hotel,
       "/api/suppliers": lambda q: {"feeds": [[len(hs), sum(len(rs) for _, rs in hs)] for _, hs in E.suppliers(q.get("city", "dubai"))[1]]}, "/api/cases": lambda q: E.cases(), "/api/evidence": lambda q: E.room_evidence(q["cid"], int(q["family"])), "/api/scale": scale, "/api/world": lambda q: E.world, "/api/world/parts": lambda q: E.world_parts}


BYTES = {"/api/world/points": lambda: E.world_points(), "/api/world/pairs": lambda: E.world_pairs.tobytes()}
POST = {"/api/try": lambda b: E.try_rooms(str(b.get("hotel", ""))[:200], [str(x)[:300] for x in b.get("names", [])]), "/api/world": lambda b: E.world_start()}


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

    def _json(self, fn, arg):
        try:
            self._send(200, json.dumps(fn(arg), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        except (KeyError, ValueError) as e:
            self._send(400, json.dumps({"error": str(e.args[0]) if e.args else "Bad request"}).encode(), "application/json; charset=utf-8")
        except Exception as e:  # noqa: BLE001  the page shows the sentence, the console the details
            traceback.print_exc()
            self._send(502, json.dumps({"error": f"That did not work: {type(e).__name__}. The saved search still does."}).encode(), "application/json; charset=utf-8")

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
        if u.path in GET:
            return self._json(GET[u.path], {k: v[0] for k, v in parse_qs(u.query).items()})
        if u.path in BYTES:
            return self._send(200, BYTES[u.path](), "application/octet-stream")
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
        if u.path not in POST or n > 2_000_000 or "json" not in (self.headers.get("Content-Type") or ""):
            return self._send(404, b"not found", "text/plain")
        self._json(lambda raw: POST[u.path](json.loads(raw)), self.rfile.read(n))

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
    port = ap.parse_args().port
    print("loading the catalogue ...", flush=True)
    E = Engine()
    E.invent()
    print(f"{len(E.hotels):,} TBO hotels, {sum(E.listed.values()):,} room names loaded in {E.loaded_s} s\nCanon is running at http://127.0.0.1:{port}/", flush=True)
    threading.Thread(target=E.prepare, daemon=True).start()
    Server(("127.0.0.1", port), Handler).serve_forever()
