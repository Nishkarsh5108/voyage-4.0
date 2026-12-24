"""What the demo's pages ask for: functions from a query to plain data. app/server.py answers with them over HTTP; on the website the same file runs inside the visitor's
browser (app/static/js/worker.js). `use` says which engine they ask: app/engine.py with TBO's catalogue, or app/open_engine.py with open data."""
import json
import threading
import time
import traceback
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs

from app.core import MOST, Core, words
from canon.roomgroup import split_perks
from canon.rooms import parse_room

ROOT = Path(__file__).resolve().parents[1]
E: Core | None = None
SEARCHES: dict = {}                      # id -> {"cards", "answers", "at"}; the last few only
LOCK = threading.Lock()


def use(engine) -> None:
    global E
    E = engine


def _hotel(cid) -> dict:
    h = E.place(cid)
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
        (res, answers), seen = E.suppliers(city, n), city in E.seen
    cards, ms, first = E.merge(answers, res["adults"], seen)
    feeds = [[len(hs), sum(len(rs) for _, rs in hs)] for _, hs in answers]
    out = {"city": city, "suppliers": n, "merge_ms": ms, "first_ms": first, "before": {"hotel_answers": sum(f[0] for f in feeds), "offers": sum(f[1] for f in feeds)},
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


GET = {"/api/status": lambda q: E.status(), "/api/search": search, "/api/hotel": hotel, "/api/suppliers": lambda q: {"feeds": E.feeds(q.get("city", "dubai"))}, "/api/cases": lambda q: E.cases(),
       "/api/evidence": lambda q: E.room_evidence(q["cid"], int(q["family"])), "/api/scale": scale, "/api/world": lambda q: E.world, "/api/world/parts": lambda q: E.world_parts}
BYTES = {"/api/world/points": lambda: E.world_points(), "/api/world/pairs": lambda: E.world_pairs.tobytes()}
POST = {"/api/try": lambda b: E.try_rooms(str(b.get("hotel", ""))[:200], [str(x)[:300] for x in b.get("names", [])]), "/api/world": lambda b: E.world_start()}


def answer(path: str, query: str = "", body: str | None = None) -> tuple[int, str]:
    """(status, JSON) for one request; `body` is the JSON that a POST carries."""
    try:
        fn, arg = (GET[path], {k: v[0] for k, v in parse_qs(query).items()}) if body is None else (POST[path], json.loads(body))
        return 200, json.dumps(fn(arg), ensure_ascii=False)
    except (KeyError, ValueError) as e:
        return 400, json.dumps({"error": str(e.args[0]) if e.args else "Bad request"})
    except Exception as e:  # noqa: BLE001  the page shows the sentence, the console the details
        traceback.print_exc()
        return 502, json.dumps({"error": f"That did not work: {type(e).__name__}. The saved search still does."})
