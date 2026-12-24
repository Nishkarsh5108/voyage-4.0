"""Everything the demo app needs, loaded once: TBO's static catalogue, the room dictionaries, the evidence, and a live search.

Prices come from TBO's staging Search API, live or from a saved answer. TBO returns one merged stream and never names a supplier, so the
many-supplier view is a simulation, marked as such everywhere: each simulated supplier sells a random part of the same hotels, under its own codes,
with room names taken from that hotel's real TBO list, prices near the real ones, and meals and cancellation written in its own way.
"""
from __future__ import annotations

import datetime as dt
import gc
import glob
import gzip
import json
import pickle
import random
import re
import threading
import time
from collections import defaultdict
from functools import cached_property, lru_cache
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from canon.pair_llm import answers, in_band
from canon.plans import NO_CANCEL, NO_MEALS, terms
from canon.roomgroup import split_perks
from canon.rooms import parse_room
from canon.scale import FEATURES, HotelIndex, veto
from canon.serve import Catalogue, build_book, to_json
from web.playground import read_name

ROOT = Path(__file__).resolve().parents[1]
CITIES = {"dubai": 115936, "delhi": 130443}
MOST = 70                                                            # suppliers the demo can simulate, TBO included
# how simulated suppliers write the same terms: (room only, breakfast) in the meal field, or nothing there and everything in the room name
STYLES = [("Room_Only", "BreakFast"), ("RO", "BB"), ("Without breakfast", "Bed & Breakfast"), None]

_terms = lru_cache(maxsize=None)(terms)


_PAX = re.compile(r"(?i)\b(\d)\s?(adts?|ad|pax)\b")
_LARGE = re.compile(r"(?i)\blarge(?= (?:twin|double|single)(?: sofa)? beds?\b)")


@lru_cache(maxsize=50_000)
def words(name: str, hotel: str) -> list:
    """Every word of a name as a supplier sent it, with what it says: the room, the version of it (bed, view), the offer, a check, or nothing.

    The reader finds no place for words that the parser rewrites ("2ad" to "2 adults", the "large" of a large twin bed). Such a name is
    read with those words written out, and every word is put back where it stands in the supplier's text."""
    T = read_name(name, hotel)["tokens"]
    if T:
        return [[t["at"], len(t["raw"]), t["lane"], t["means"]] for t in T]
    text, where, at = "", [], 0                                      # where[i]: the place in the supplier's text of character i of `text`
    plain = _LARGE.sub("     ", name)
    for m in _PAX.finditer(plain):
        text += plain[at:m.start()] + m[1] + " adults"
        where += [*range(at, m.start()), m.start(1), m.start(1)] + [m.start(2)] * 5 + [m.end(2) - 1]
        at = m.end()
    text, where = text + plain[at:], where + [*range(at, len(plain))]
    return [[where[t["at"]], where[t["at"] + len(t["raw"]) - 1] + 1 - where[t["at"]], t["lane"], t["means"]] for t in read_name(text, hotel)["tokens"]]


def _plain(v) -> str:
    """A parsed value as a person would write it."""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (list, tuple, set)):
        return ", ".join(_plain(x) for x in v)
    return {"BB": "breakfast", "RO": "room only", "HB": "half board", "FB": "full board", "AI": "all inclusive", "partial": "partly"}.get(str(v), str(v).replace("_", " ").replace("+", " and "))


def free_until(room: dict) -> str:
    """The last day on which an offer can be cancelled free of charge, as TBO's own policy steps give it; empty for a non-refundable offer."""
    if not room.get("IsRefundable"):
        return ""
    first = min((dt.datetime.strptime(c["FromDate"], "%d-%m-%Y %H:%M:%S") for c in room.get("CancelPolicies") or [] if c["CancellationCharge"] > 0), default=None)
    return (first - dt.timedelta(seconds=1)).date().isoformat() if first else ""


def _jl(p):
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        return json.load(fh)


class Engine:
    def __init__(self):
        t = time.time()
        D = pickle.load(open(ROOT / "data/processed/room_books.pkl", "rb"))
        self.cat = Catalogue(D["hotels"], D["books"], D["names"])
        self.evidence = pickle.load(open(ROOT / "data/processed/room_evidence.pkl", "rb"))
        self.hotels = {}                                             # TBO code -> static facts
        for city, cid in CITIES.items():
            for p in sorted(glob.glob(str(ROOT / f"data/raw/tbo/details_{city}/*.json.gz"))):
                for h in _jl(p):
                    lat, _, lon = (h.get("Map") or "|").partition("|")
                    img = (h.get("Images") or [h.get("Image") or ""])[0]
                    self.hotels[str(h["HotelCode"])] = {
                        "city": city, "name": h.get("HotelName") or "", "stars": int(h.get("HotelRating") or 0), "address": re.sub(r"\s+", " ", h.get("Address") or "").strip(" ,"),
                        "lat": float(lat or 0), "lon": float(lon or 0), "image": img, "phone": h.get("PhoneNumber") or "", "web": h.get("HotelWebsiteUrl") or ""}
        self.remember()
        self.codes = defaultdict(list)                               # canonical id -> its TBO codes
        for c, h in self.hotels.items():
            cid = self.cat.hotels.setdefault(("tbo", c), c)
            self.cat.names.setdefault(cid, h["name"])
            self.codes[cid].append(c)
        pairs = ROOT / "data/processed/tbo_pairs.parquet"
        self.pairs = pd.read_parquet(pairs) if pairs.exists() else None
        G = ROOT / "data/processed/room_group"
        self.meta = json.loads((G / "meta.json").read_text(encoding="utf-8"))
        self.rules = lgb.Booster(model_file=str(G / "model_rules.lgb"))
        self.lock = threading.Lock()
        self.world: dict = {}
        self.world_pairs = np.empty((0, 4), dtype="<f4")
        self.many: dict = {}                                         # city -> (the saved answer, what each of the simulated suppliers would answer)
        self.seen: set = set()                                       # cities whose names have all been looked at once
        self.splits = [(cid, f, new) for cid, f, new in D.get("splits", [])]   # merges undone by the evidence, see scripts/build/room_evidence.py
        self.try_rooms("Warm up", ["Deluxe Room", "DLX KING RM", "Deluxe Suite", "Superior Twin Room"])  # compiles the pair features once
        g = np.random.default_rng(0)
        I = HotelIndex(np.array([f"hotel {i % 40}" for i in range(200)], dtype=object), 25 + g.random(200) * .01, 55 + g.random(200) * .01, (np.arange(200) % 2).astype(np.int16), np.zeros(200, dtype=np.uint64))
        C = I.candidates()
        I.cluster(C, I.features(C)[:, 0].astype("float32"), 1e9)     # and the hotel matcher
        gc.collect()
        gc.freeze()                                                  # the tables never change shape: keep the collector from walking them during a search
        self.loaded_s = round(time.time() - t, 1)

    def remember(self) -> None:
        """What TBO's catalogue lists, kept before the first search. The dictionaries take in every name a search brings, invented ones too, so the
        simulation and the counts must not read them later: it would sell its own inventions again, and one search would differ from the next."""
        self.listed = {cid: len(B.by_name) for cid, B in self.cat.books.items()}
        self.sold = {cid: self._sold(cid) for cid in self.cat.books}

    # ------------------------------------------------------------------------------------------------ search
    def saved(self, city: str):
        f = sorted(glob.glob(str(ROOT / f"data/raw/tbo/search/city_{city}_*.json.gz")))
        return _jl(f[-1]) if f else None

    def live(self, city: str, checkin: str, nights: int, adults: int, hotels: int) -> dict:
        """One real search on TBO's staging API: the `hotels` best known hotels of the city, 100 codes per request, four requests at a time."""
        from canon.tbo import TBOHotelClient
        codes = [c for c, h in self.hotels.items() if h["city"] == city and h["name"]]
        codes.sort(key=lambda c: (-self.listed.get(self.cat.hotels[("tbo", c)], 0), c))
        co = (dt.date.fromisoformat(checkin) + dt.timedelta(days=nights)).isoformat()
        c = TBOHotelClient(timeout=40)
        t = time.perf_counter()
        res = c.search_city(codes[:hotels], checkin, co, workers=4, adults=adults)
        return {"city": city, "checkin": checkin, "checkout": co, "adults": adults, "hotels_asked": min(hotels, len(codes)), "wall_s": time.perf_counter() - t, "results": res}

    def suppliers(self, city: str):
        """The saved answer of a city and what all simulated suppliers would answer. The first n of them are exactly what a run with n would give: they are invented one after the other."""
        if city not in self.many:
            raise ValueError(f"There is no saved search for {city}. Use a live search.")
        return self.many[city]

    def invent(self) -> None:
        """All suppliers of both saved searches, before the first request: a search then only merges, and nothing else runs while the page shows how long that took."""
        for city in CITIES:
            res = self.saved(city)
            if res:
                self.many[city] = (res, self.simulate(res, MOST))
        gc.collect()
        gc.freeze()

    def prepare(self) -> None:
        """Look at every name of the saved searches once, a supplier at a time, so that the first search does not have to. A search that comes in between only waits for one supplier."""
        for city, (res, A) in self.many.items():
            for one in A:
                with self.lock:
                    self.cat.merge([one], res["adults"])
            self.seen.add(city)

    @staticmethod
    def answers(res: dict):
        return [("tbo", [(str(h["HotelCode"]), [(r["Name"][0], r["TotalFare"], r["MealType"], r["IsRefundable"], "", free_until(r)) for r in h["Rooms"]]) for h in res["results"]])]

    def simulate(self, res: dict, suppliers: int, seed: int = 5):
        """The same city answered by more suppliers. Hotels and room names are real, who sells what at which price is invented."""
        rnd, out = random.Random(seed), self.answers(res)
        live = [(c, [r[1] for r in rs]) for c, rs in out[0][1]]
        deadlines = [r[5] for _, rs in out[0][1] for r in rs if r[5]]
        names = {c: self.sold.get(self.cat.hotels.get(("tbo", c)), []) for c, _ in live}
        for s in range(2, suppliers + 1):
            sup, hs, style = f"supplier {s:02d}", [], STYLES[s % len(STYLES)]
            for c, prices in live:
                if rnd.random() > 0.55 or not names.get(c):
                    continue
                own = f"{s:02d}-{c}"
                self.cat.hotels[(sup, own)] = self.cat.hotels[("tbo", c)]
                offers = []
                for _ in range(rnd.randint(2, 6)):
                    name, bb, free = rnd.choice(names[c]), rnd.random() < .5, rnd.random() < .6
                    price, until = round(rnd.choice(prices) * rnd.uniform(.9, 1.15) * (1.08 if bb else 1) * (1.06 if free else 1), 2), rnd.choice(deadlines) if free and deadlines else ""
                    if style:
                        offers.append((name, price, style[bb], free, "", until))
                    else:
                        if any(_terms(name)):                        # a few names of the catalogue state terms themselves: adding others would contradict them
                            continue
                        offers.append((f"{name} - {'BB' if bb else 'RO'} - {'Refundable' if free else 'NRF'}", price, "", None, "", until))
                if offers:
                    hs.append((own, offers))
            out.append((sup, hs))
        return out

    def _sold(self, cid, rooms: int = 8) -> list:
        """Names of the hotel's main rooms: the `rooms` room types that TBO's catalogue lists under the most names."""
        B = self.cat.books[cid]
        by = defaultdict(set)
        for n, s in B.by_name.items():
            if not B.family_titles[B.slots[s][0]].endswith("type not stated"):
                by[B.slots[s][0]].add(n)
        return sorted(n for _, ns in sorted(by.items(), key=lambda z: (-len(z[1]), z[0]))[:rooms] for n in ns)

    def merge(self, answers, guests: int = 2, seen: bool = False) -> tuple[list, float, float | None]:
        """The cards of one search, how long the merge took, and how long it took the first time if the search may bring new room names: the rules read
        a new name once. The garbage collector waits until the merge is done, as in scripts/train/serve_benchmark.py."""
        def once():
            t = time.perf_counter()
            cards = self.cat.merge(answers, guests)
            to_json(cards, self.cat)
            return cards, 1000 * (time.perf_counter() - t)
        with self.lock:
            gc.disable()
            try:
                first = None if seen else once()[1]
                return *once(), first
            finally:
                gc.enable()

    # ------------------------------------------------------------------------------------------------ evidence
    def room_evidence(self, cid, family: int) -> dict:
        v = self.evidence.get(cid, {}).get(family)
        B = self.cat.books.get(cid)
        if B is None or family >= len(B.family_titles):
            return {}
        title = B.family_titles[family]
        out = {"title": title, "verdict": "vague" if title.endswith("type not stated") else "unseen", "names": 0, "parts": [], "links": [], "against": [], "inside": []}
        out["split_from"] = next((B.family_titles[new if f == family else f] for c, f, new in self.splits if c == cid and family in (f, new)), "")
        if not v:
            ns = [n for n, s in B.by_name.items() if B.slots[s][0] == family]
            out["names"], out["parts"] = len(ns), [{"names": ns[:60], "more": max(0, len(ns) - 60), "size": 0, "photos": [], "words": [words(n, self.cat.names.get(cid, "")) for n in ns[:60]]}]
            return out
        out.update(verdict=v["verdict"], names=v["names"], entries=v["entries"], links=v["links"], against=v["against"],
                   inside=[(k, [round(x[0]), x[1]], [round(y[0]), y[1]]) for k, x, y in v["inside"]])
        seen = defaultdict(int)
        for q in v["parts"]:
            for u in q["photos"]:
                seen[u] += 1
        top = 12 if len(v["parts"]) > 1 else 60
        for q in v["parts"]:
            ns = sorted(q["names"], key=lambda n: (len(n), n))
            ph = sorted(q["photos"], key=lambda u: (-seen[u], u))[:4]
            out["parts"].append({"names": ns[:top], "more": max(0, len(ns) - top), "size": round(q["size"]), "photos": [{"url": u, "shared": seen[u] > 1} for u in ph], "n_photos": len(q["photos"]),
                                 "facts": self.facts(ns[0])})
        for q in out["parts"]:
            q["words"] = [words(n, self.cat.names.get(cid, "")) for n in q["names"]]
        return out

    @staticmethod
    def facts(name: str) -> list:
        """Which words of a supplier's name gave which fact: the parser's own trace."""
        core, perks = split_perks(name)
        tr: list = []
        parse_room(core, tr)
        hits = [{"words": h["matched"], "fact": h["attr"].replace("_", " "), "value": _plain(h["value"])} for h in tr if h.get("matched")]
        return hits + [{"words": x, "fact": "offer text", "value": "set aside"} for x in perks]

    def hotel_evidence(self, cid) -> dict:
        cs = self.codes.get(cid, [])
        out = {"codes": [{"code": f"TBO code {i + 1}", **{k: self.hotels[c][k] for k in ("name", "address", "lat", "lon", "phone", "web")}} for i, c in enumerate(cs)], "pairs": []}
        if self.pairs is not None and len(cs) > 1:
            P = self.pairs[self.pairs["code_a"].isin(cs) & self.pairs["code_b"].isin(cs)]
            ix = {c: i + 1 for i, c in enumerate(cs)}
            out["pairs"] = [{"a": ix[r.code_a], "b": ix[r.code_b], "metres": round(float(r.dist_m)), "p": round(float(r.p), 3), "check": "agrees" if r.agree else "differs" if r.deny else "none"}
                            for r in P.itertuples()]
        return out

    def sizes(self, cid, family: int) -> list:
        """The stated sizes of a category as [smallest, largest] in square feet; empty when nobody states one."""
        v = self.evidence.get(cid, {}).get(family)
        if not v:
            return []
        z = [q["size"] for q in v["parts"] if q["size"]] + [x[0] for _, lo, hi in v["inside"] for x in (lo, hi)]
        return [round(min(z)), round(max(z))] if z else []

    def photo(self, cid, family: int) -> str:
        """A photo that only this category carries (hotel-wide pictures were left out when the evidence was built)."""
        v = self.evidence.get(cid, {}).get(family)
        n = defaultdict(int)
        for q in v["parts"] if v else ():
            for u in q["photos"]:
                n[u] += 1
        return min(n, key=lambda u: (-n[u], u)) if n else ""

    def cases(self) -> dict:
        """Every group of the catalogue that joins at least two names, by the verdict of its check, and every group that the rule took apart; the ones with most catalogue entries first."""
        rows = [(v["verdict"], -v["entries"], c, f, v["names"]) for c, H in self.evidence.items() for f, v in H.items() if v["verdict"] != "single"]
        for c, f, new in self.splits:
            both = [v for v in (self.evidence.get(c, {}).get(k) for k in (f, new)) if v]
            rows.append(("conflict", -sum(v["entries"] for v in both), c, f, sum(v["names"] for v in both)))
        rows.sort()
        hotels, kinds = {c: i for i, c in enumerate(dict.fromkeys(r[2] for r in rows))}, list(dict.fromkeys(r[0] for r in rows))
        return {"kinds": kinds, "hotels": [[c, self.cat.names.get(c, "")] for c in hotels], "rows": [[kinds.index(k), hotels[c], f, self.cat.books[c].family_titles[f], n, -e] for k, e, c, f, n in rows]}

    # ------------------------------------------------------------------------------------------------ the world, now
    def world_points(self) -> bytes:
        """Longitude and latitude of every record of the run, in the order of the file."""
        return pd.read_parquet(ROOT / "data/processed/world_demo.parquet", columns=["lon", "lat"]).to_numpy(dtype="<f4").tobytes()

    @cached_property
    def world_parts(self) -> dict:
        """The two sources of the run. The file holds all of OpenStreetMap that was loaded and one part of Overture, so records of both meet only in that part: `frame` is its west, south, east and north (the records on Pacific islands aside)."""
        D = pd.read_parquet(ROOT / "data/processed/world_demo.parquet", columns=["source", "lon", "lat"])
        o = D[D["source"] == 0]
        near = o[o["lon"] > o["lon"].quantile(.03) - 15]
        return {"overture": len(o), "osm": len(D) - len(o), "frame": [round(float(x), 2) for x in (near["lon"].min(), near["lat"].quantile(.002), near["lon"].max(), near["lat"].max())]}

    def world_start(self) -> dict:
        """Match every real hotel record of the demo file from nothing, in the background. world() tells how far it is."""
        with self.lock:
            if not self.world.get("running"):
                self.world = {"running": True, "stages": [], "stage": "Reading the records"}
                threading.Thread(target=self._world, daemon=True).start()
        return self.world

    def _world(self) -> None:
        w = self.world
        try:
            D = pd.read_parquet(ROOT / "data/processed/world_demo.parquet")
            read = ROOT / "data/processed/world_second_look.parquet"         # the judge's answers, scripts/build/world_second_look.py
            R = pd.read_parquet(read) if read.exists() else None
            S = json.loads((ROOT / "data/processed/scale/scale.json").read_text(encoding="utf-8"))
            M = lgb.Booster(model_file=str(ROOT / "data/processed/scale/pair_model.lgb"))
            cols, names, nn, t0 = [FEATURES.index(f) for f in M.feature_name()], D["name"].to_numpy(), D["nn"].to_numpy(), time.perf_counter()
            w["records"], at = len(D), t0

            def done(text, nxt, **k):
                nonlocal at
                now = time.perf_counter()
                w["stages"].append({"text": text, "seconds": round(now - at, 2)})
                at, w["stage"] = now, nxt
                w.update(k)
            w["stage"] = "Reading names and weighing words"
            I = HotelIndex(nn, *(D[c].to_numpy(copy=True) for c in ("lat", "lon", "source", "post")))  # copies: read-only arrays would compile everything again
            done("Read names and weighed every word by how rare it is nearby", "Looking for neighbours")
            C = I.candidates()
            done("Found likely partners on the map", "Scoring", pairs=len(C["a"]))
            F = I.features(C)
            p = M.predict(F[:, cols], num_threads=0).astype("float32")
            done("Scored every pair", "Joining" if R is None else "Looking up the uncertain pairs")
            src, t = D["source"].to_numpy(), S["quality"]["ours"]["at_95"]["threshold"]
            cross, first = src[C["a"]] != src[C["b"]], p >= t
            z, yes = p, first
            if R is not None:
                unsure = (cross & in_band(p)).nonzero()[0]
                where = answers(C["a"][unsure], C["b"][unsure], p[unsure], R, len(D))
                has, where = unsure[where >= 0], where[where >= 0]
                z, yes = p.copy(), first.copy()
                z[has], yes[has] = R["score"].to_numpy()[where], R["join"].to_numpy()[where]
                done(f"Looked up our language model's answers for {len(has):,} uncertain pairs between the two sources", "Joining", unsure=int(len(unsure)), read=int(len(has)))
            kept = np.ones(len(p), dtype=bool)
            for k in (first | yes).nonzero()[0]:                             # the vetoes are asked about every pair that either version would join
                kept[k] = not veto(nn[C["a"][k]], nn[C["b"][k]])
            lab, _ = I.cluster(C, np.where(yes & kept, z, 0).astype("float32"), 1e-6)
            done("Held back risky merges and joined the rest", "")
            good, before = (yes & kept & cross).nonzero()[0], first & kept & cross
            order = good[np.argsort(~before[good], kind="stable")]           # the first model's joins, then the ones only the second look found
            self.world_pairs = np.c_[I.lon[C["a"][order]], I.lat[C["a"][order]], I.lon[C["b"][order]], I.lat[C["b"][order]]].astype("<f4")
            if R is not None:
                won = [k for k in good if not before[k]]
                row = dict(zip(has.tolist(), where.tolist()))
                w.update(without=int(before.sum()), found=len(won), dropped=int((before & ~yes).sum()), second=[
                    {"a": R["text_a"].iat[row[k]], "b": R["text_b"].iat[row[k]], "metres": round(float(F[k, 0])), "p": round(float(p[k]), 3), "z": round(float(z[k]), 3), "lat": round(float(I.lat[C["a"][k]]), 3),
                     "lon": round(float(I.lon[C["a"][k]]), 3)} for k in random.Random(len(D)).sample(won, min(8, len(won)))])
            ex = [k for k in random.Random(len(D)).sample(list(good), min(4000, len(good))) if nn[C["a"][k]] != nn[C["b"][k]]][:14]
            w.update(hotels=int(len(set(lab.tolist()))), joined=int(len(good)), seconds=round(time.perf_counter() - t0, 2), examples=[
                {"a": names[C["a"][k]], "b": names[C["b"][k]], "metres": round(float(F[k, 0])), "p": round(float(z[k]), 3), "lat": round(float(I.lat[C["a"][k]]), 3), "lon": round(float(I.lon[C["a"][k]]), 3)} for k in ex])
        except Exception as e:  # noqa: BLE001  shown on the page
            w["error"] = f"{type(e).__name__}: {e}"
        w["running"] = False

    # ------------------------------------------------------------------------------------------------ paste your own
    def try_rooms(self, hotel: str, names: list) -> dict:
        """Group any pasted room names. They have no stored vector, so this uses the model that works on words and facts alone."""
        names = list(dict.fromkeys(n.strip() for n in names if n.strip()))[:400]
        t = time.perf_counter()
        B = build_book(hotel, names, lambda F: self.rules.predict(F, num_threads=2), self.meta["in_use"]["stop"])
        ms = 1000 * (time.perf_counter() - t)
        rooms = defaultdict(lambda: defaultdict(list))
        for n in names:
            f, v = B.slots[B.by_name[n.lower()]]
            m, c = terms(n)
            rooms[f][v].append({"name": n, "words": words(n, hotel), "facts": self.facts(n), "plan": [m or NO_MEALS, c or NO_CANCEL]})
        return {"ms": ms, "names": len(names), "rooms": [{"room": B.family_titles[f], "versions": [{"version": v, "names": x} for v, x in vs.items()]}
                                                         for f, vs in sorted(rooms.items(), key=lambda z: (B.family_titles[z[0]].endswith("not stated"), z[0]))]}
