"""The demo app on open data: what runs on the website and in every copy of this repository, because TBO's catalogue is private.

The hotels of Dubai are real, and so is the work of finding out which listings are one hotel: they come from four open lists (Overture Maps, OpenStreetMap, Wikidata,
Wikivoyage). The suppliers, their rooms and their prices are invented. Everything is in app/static/open/dubai.json, written by app/build_open.py. The room dictionaries in it
were prepared by Canon's room model, as they are for TBO's catalogue; the merge, the evidence and "Try your own names" run now. Nothing but the standard library is needed.
"""
from __future__ import annotations

import json
import random
import threading
import time
from collections import defaultdict
from pathlib import Path

from app.core import MOST, STYLES, Core, _terms, words               # first: it lets canon/ load without numpy
from canon.plans import NO_CANCEL, NO_MEALS, terms
from canon.roomgroup import family_key, split_perks
from canon.rooms import normalise, parse_room
from canon.serve import Catalogue, RoomBook, capacity
from canon.verify import check_hotel

PACK = Path(__file__).resolve().parent / "static/open/dubai.json"
LISTS = ["Overture Maps", "OpenStreetMap", "Wikidata", "Wikivoyage"]
WAYS, TERSE = 11, (1, 3, 9)                                          # ways to write a room, see app/build_open.py; the short ones, to which some suppliers add the terms


class Evidence(dict):
    """hotel -> its room groups with their verdicts, worked out by canon/verify.py when somebody asks for the hotel."""

    def __init__(self, engine):
        super().__init__()
        self.engine = engine

    def get(self, cid, default=None):
        return self[cid] if cid in self.engine.stays else default

    def __missing__(self, cid):
        B, h = self.engine.cat.books[cid], self.engine.stays[cid]
        slot = {n: s for n, _, _, s, *_ in h["names"]}

        def family_of(n):
            f = B.slots[slot[n]][0]
            return None if B.family_titles[f].endswith("type not stated") else f

        def key_of(n):
            p = parse_room(split_perks(n)[0])
            return family_key(p, capacity(p), B.own)
        self[cid] = v = check_hotel([(n, z, ()) for n, _, _, _, *zs in h["names"] for z in zs], family_of, key_of)
        return v


class OpenEngine(Core):
    open = True

    def __init__(self, pack: dict | None = None):
        t = time.time()
        P = self.pack = pack or json.loads(PACK.read_text(encoding="utf-8"))
        self.stays = {f"h{i}": h for i, h in enumerate(P["hotels"])}
        books, names = {}, {}
        for cid, h in self.stays.items():
            names[cid] = h["name"]
            books[cid] = RoomBook(own=set(normalise(h["name"]).split()), by_name={n.lower(): s for n, _, _, s, *_ in h["names"]},
                                  family_titles=list(h["titles"]), slots=[(f, P["versions"][v]) for f, v in h["slots"]])
        self.cat = Catalogue({}, books, names)
        self.codes = {cid: [f"{cid}.{k}" for k in range(len(h["lists"]))] for cid, h in self.stays.items()}
        self.hotels = {f"{cid}.{k}": x for cid, h in self.stays.items() for k, x in enumerate(h["lists"])}
        self.listed = {cid: len(B.by_name) for cid, B in books.items()}
        self.splits = [(cid, f, new) for cid, h in self.stays.items() for f, new in h["splits"]]
        self.evidence, self.lock = Evidence(self), threading.Lock()
        self.many: list = []                                         # what supplier 1, 2, 3 ... answers, as far as anybody asked
        self.seen = {P["city"]}                                      # every name is in the prepared dictionaries
        self.loaded_s = round(time.time() - t, 1)

    def place(self, cid) -> dict:
        h = self.stays.get(cid, {})
        return {k: h.get(k, d) for k, d in (("name", ""), ("stars", 0), ("address", ""), ("lat", 0), ("lon", 0))}

    def status(self) -> dict:
        P = self.pack
        return {"open": True, "listings": P["listings"], "matched": P["matched"], "hotels": len(self.stays), "names": sum(self.listed.values()), "loaded_s": self.loaded_s}

    # ------------------------------------------------------------------------------------------------ search
    def supplier(self, s: int) -> tuple:
        """What supplier number s answers: some of the hotels, each under the code of one of its listings, with rooms in its own spelling. Every supplier is drawn from its own
        number, so the first n are the same whatever the slider says."""
        rnd, P = random.Random(9000 + s), self.pack
        ways, style, share, dear = rnd.sample(range(WAYS), 4), STYLES[s % len(STYLES)], rnd.uniform(.3, .75), rnd.uniform(.94, 1.07)
        ways = set(ways) if style else set(TERSE)
        sup, hs, plans = f"supplier {s:02d}", [], self.plans_known()
        day = P["checkin"][:8]
        for cid, h in self.stays.items():
            if rnd.random() > share:
                continue
            pool = [x for x in h["names"] if x[2] in ways]
            if not pool:
                continue
            own, by_name, offers = f"{s:02d}-{cid}.{rnd.randrange(len(h['lists']))}", self.cat.books[cid].by_name, []
            self.cat.hotels[(sup, own)] = cid
            for _ in range(rnd.randint(2, 6)):
                (name, r, _, slot, *_), bb, free = rnd.choice(pool), rnd.random() < .5, rnd.random() < .6
                price = round(2 * h["night"] * h["worth"][r] * dear * rnd.uniform(.94, 1.09) * (1.08 if bb else 1) * (1.06 if free else 1), 2)
                until = f"{day}{rnd.randint(9, 18):02d}" if free else ""
                if style:
                    offers.append((name, price, style[bb], free, "", until))
                else:                                                # the terms stand in the name and nowhere else; the prepared dictionary knows such a name as well
                    name = f"{name} - {'BB' if bb else 'RO'} - {'Refundable' if free else 'NRF'}"
                    by_name.setdefault(name.lower(), slot)
                    plans._names.setdefault((name, "", None), plans.number(*_terms(name)))
                    offers.append((name, price, "", None, "", until))
            hs.append((own, offers))
        return sup, hs

    def plans_known(self):
        """The rate plans of a search, see canon/plans.py."""
        from canon.plans import Plans
        return self.cat.plans.setdefault(self.pack["adults"], Plans(self.pack["adults"]))

    def suppliers(self, city: str, n: int = MOST):
        """The search and what the first n suppliers answer."""
        P = self.pack
        if city != P["city"]:
            raise ValueError("The open data covers Dubai only.")
        while len(self.many) < n:
            self.many.append(self.supplier(len(self.many) + 1))
        return {"checkin": P["checkin"], "checkout": P["checkout"], "adults": P["adults"], "wall_s": 0, "hotels_asked": len(self.stays)}, self.many[:n]

    def feeds(self, city: str) -> list:
        """How many hotels and offers each supplier sends: counted when the data was built, so that the page can show it before all of them are drawn."""
        return self.pack["feeds"]

    def live(self, *_):
        raise ValueError("Live prices need access to TBO's API. This version runs on open data.")

    # ------------------------------------------------------------------------------------------------ evidence
    def hotel_evidence(self, cid) -> dict:
        h = self.stays[cid]
        return {"codes": [{"code": LISTS[src], "name": name, "address": street, "lat": lat, "lon": lon, "web": web} for src, name, lat, lon, street, web in h["lists"]],
                "pairs": [{"a": i + 1, "b": j + 1, "metres": m, "p": p, "check": check, "second": bool(low)} for i, j, m, p, check, low in h["pairs"]]}

    def count_cases(self) -> dict:
        """The squares of the page "How cases are settled", counted once when the data is built."""
        for cid in self.stays:
            self.evidence[cid]
        c = Core.cases(self)
        return {**c, "hotels": [cid for cid, _ in c["hotels"]]}

    def cases(self) -> dict:
        c = self.pack["cases"]
        return {**c, "hotels": [[cid, self.cat.names[cid]] for cid in c["hotels"]]}

    # ------------------------------------------------------------------------------------------------ paste your own
    def try_rooms(self, hotel: str, names: list) -> dict:
        """Group any pasted room names by the rules alone: the half of Canon that reads a name it has never seen while a search runs."""
        names = list(dict.fromkeys(n.strip() for n in names if n.strip()))[:400]
        t = time.perf_counter()
        B = RoomBook(own=set(normalise(hotel).split()))
        for n in names:
            B.place(n)
        ms = 1000 * (time.perf_counter() - t)
        rooms = defaultdict(lambda: defaultdict(list))
        for n in names:
            f, v = B.slots[B.by_name[n.lower()]]
            m, c = terms(n)
            rooms[f][v].append({"name": n, "words": words(n, hotel), "facts": self.facts(n), "plan": [m or NO_MEALS, c or NO_CANCEL]})
        return {"ms": ms, "names": len(names), "rooms": [{"room": B.family_titles[f], "versions": [{"version": v, "names": x} for v, x in vs.items()]}
                                                         for f, vs in sorted(rooms.items(), key=lambda z: (B.family_titles[z[0]].endswith("not stated"), z[0]))]}
