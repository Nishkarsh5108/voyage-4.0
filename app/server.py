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
from app.engine import Engine  # noqa: E402
from canon.roomgroup import split_perks  # noqa: E402
from canon.rooms import parse_room  # noqa: E402

E: Engine | None = None
SEARCHES: dict = {}                      # id -> {"res", "cards", "suppliers"}; the last few only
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


def search(q: dict) -> dict:
    city, n = q.get("city", "dubai"), max(1, min(70, int(q.get("suppliers", 1))))
    if q.get("mode") == "live":
        res = E.live(city, q["checkin"], max(1, min(14, int(q.get("nights", 2)))), max(1, min(4, int(q.get("adults", 2)))), max(100, min(1000, int(q.get("hotels", 400)))))
    else:
        res = E.saved(city)
        if res is None:
            raise ValueError(f"There is no saved search for {city}. Use a live search.")
    answers = E.simulate(res, n) if n > 1 else E.answers(res)
    cards, ms = E.merge(answers, res["adults"])
    sid = f"s{int(time.time() * 1000)}"
    with LOCK:
        SEARCHES[sid] = {"cards": {str(c[1]): c for c in cards}, "at": time.time()}
        for old in sorted(SEARCHES, key=lambda k: SEARCHES[k]["at"])[:-6]:
            del SEARCHES[old]
    rows = [(sup, c, rs) for sup, hs in answers for c, rs in hs]
    out = []
    for price, cid, rooms in cards[:200]:
        offers = [o for _, _, ps, _ in rooms for _, os in ps for o in os]
        out.append({**_hotel(cid), "from": price, "rooms": len(rooms), "plans": sum(len(r[2]) for r in rooms), "offers": len(offers), "suppliers": len({o[1] for o in offers}), "first": _titles(rooms)[:3]})
    return {"id": sid, "city": city, "checkin": res["checkin"], "checkout": res["checkout"], "adults": res["adults"], "mode": q.get("mode", "saved"), "wait_s": res["wall_s"],
            "hotels_asked": res["hotels_asked"], "suppliers": n, "merge_ms": ms, "before": {"hotel_answers": len(rows), "offers": sum(len(r[2]) for r in rows)},
            "after": {"hotels": len(cards), "rooms": sum(len(c[2]) for c in cards), "plans": sum(len(r[2]) for c in cards for r in c[2])}, "cards": out}


def hotel(q: dict) -> dict:
    s = SEARCHES.get(q.get("search", ""))
    if not s or q["cid"] not in s["cards"]:
        raise KeyError("This search has expired. Search again.")
    _, cid, rooms = s["cards"][q["cid"]]
    B = E.cat.books[cid]
    ev = E.evidence.get(cid, {})
    out = []
    for (price, _, ps, f), title in zip(rooms, _titles(rooms)):
        v = ev.get(f)
        out.append({"room": title, "family": f, "from": price, "verdict": "vague" if title.endswith("type not stated") else v["verdict"] if v else "unseen", "merged": v["names"] if v else 0,
                    "sizes": E.sizes(cid, f), "photo": E.photo(cid, f), "plans": [
                        {"meals": m, "cancel": c, "offers": [{"supplier": sup, "price": p, "name": r[0], "version": E.cat.bed_and_view(cid, r[0]), "until": r[5], "sent": " / ".join(x for x in (str(r[2] or "").replace("_", " "),
                         {True: "refundable", False: "not refundable"}.get(r[3], "")) if x)} for p, sup, r in os]} for (m, c), os in ps]})
    raw = [f"{r[0]}  |  {r[2] or ''}  |  {'' if r[3] is None else 'refundable' if r[3] else 'not refundable'}" for _, _, ps, _ in rooms for _, os in ps for _, _, r in os]
    return {**_hotel(cid), "rooms": out, "raw_names": raw, "match": E.hotel_evidence(cid), "static": {"names": E.listed.get(cid, 0), "rooms": len(B.family_titles)}}


def scale(_q) -> dict:
    out = {}
    for k in ("scale", "serve", "room_group", "room_choice", "room_evidence", "tbo_hotels", "pair_llm"):
        p = ROOT / f"reports/models/{k}.json"
        if p.exists():
            out[k] = json.loads(p.read_text(encoding="utf-8"))
    return out


GET = {"/api/status": lambda q: {"hotels": len(E.hotels), "pinned": sum(1 for h in E.hotels.values() if h["lat"] or h["lon"]), "canonical": len(E.codes), "names": sum(E.listed.values()), "loaded_s": E.loaded_s},
       "/api/search": search, "/api/hotel": hotel, "/api/evidence": lambda q: E.room_evidence(q["cid"], int(q["family"])), "/api/examples": lambda q: E.examples(), "/api/scale": scale, "/api/world": lambda q: E.world}


POST = {"/api/try": lambda b: E.try_rooms(str(b.get("hotel", ""))[:200], [str(x)[:300] for x in b.get("names", [])]), "/api/world": lambda b: E.world_start()}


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
        base = ROOT / "web/static/fonts" if u.path.startswith("/fonts/") else HERE / "static"
        f = (base / (u.path.removeprefix("/fonts/") if u.path.startswith("/fonts/") else u.path.lstrip("/") or "index.html")).resolve()
        if not f.is_relative_to(base.resolve()) or not f.is_file():
            return self._send(404, b"not found", "text/plain")
        self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")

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


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    port = ap.parse_args().port
    print("loading the catalogue ...", flush=True)
    E = Engine()
    print(f"{len(E.hotels):,} TBO hotels, {sum(E.listed.values()):,} room names loaded in {E.loaded_s} s\nCanon is running at http://127.0.0.1:{port}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
