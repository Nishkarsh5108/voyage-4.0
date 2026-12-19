"""Search time: merge every supplier's answer into one card per hotel, one block per room, using only precomputed tables.

Offline (slow, on static content)                 Search time (fast, per request)
  canon/scale.py      which codes are one hotel     -> one dictionary lookup per hotel
  canon/roomgroup.py  which names are one room      -> one dictionary lookup per offer
  parser              names never seen before       -> read by the rule parser once, placed by family key, and queued for the next offline run

No model and no network call runs here. A room name that cannot be placed is shown under its own name, never attached to a guess.

`build_book` makes the room dictionary of one canonical hotel. `Catalogue.merge` takes the supplier answers of one search.
"""
from __future__ import annotations

import json
from operator import itemgetter
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np

from canon.rooms import normalise, parse_room
from canon.roomgroup import HotelRooms, family_key, group, is_vague, proper, split_perks, version

TITLE = {"room": "Room", "suite": "Suite", "studio": "Studio", "apartment": "Apartment", "run_of_house": "Room assigned at check-in"}
NUMWORD = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}
CLASS_ORDER = ["grand", "super deluxe", "semi deluxe", "royal", "presidential", "executive", "club", "premium", "luxury", "signature", "privilege", "prestige", "business",
               "superior", "deluxe", "classic", "comfort", "standard", "economy", "family", "junior", "master", "honeymoon", "heritage", "small", "large", "regular", "cosy"]
CAP = {"triple": 3, "quadruple": 4, "quintuple": 5, "sextuple": 6}


def capacity(p) -> int:
    return max([CAP.get(b, 0) for b in p.beds] or [0])


def family_title(p, own: set, cap: int) -> str:
    """A plain title from the slots: "Grand Deluxe Family Room", "Two Bedroom Palm Suite"."""
    w = [c.title() for c in CLASS_ORDER if c in p.room_class]
    if p.bedrooms:
        w.append(f"{NUMWORD.get(p.bedrooms, p.bedrooms)} Bedroom")
    said = p.residual.split()                        # in the order the supplier wrote them
    own_words = sorted(proper(p, own), key=lambda t: said.index(t) if t in said else 99)
    w += [t.title() for t in own_words if t.title() not in " ".join(w).split()][:3]
    w += [{3: "Triple", 4: "Quadruple", 5: "Quintuple", 6: "Six-Person"}[cap]] if cap else []
    t = " ".join(w + [TITLE.get(p.room_type, p.room_type.title())])
    if "corner" in p.features:
        t = "Corner " + t
    return t + "".join(x for f, x in (("private_pool", " with Private Pool"), ("terrace", " with Terrace"), ("shared_bathroom", " with Shared Bathroom"), ("larger", ", Larger Area"),
                                        ("connecting", ", Connecting Rooms"), ("no_window", ", No Window"), ("day_use", ", Day Use Only")) if f in p.features)


def vague_title(p) -> str:
    return "Suite, type not stated" if p.room_type == "suite" else "Room type not stated"


def version_title(v: tuple) -> str:
    beds, view, feats = v
    out = []
    names = [b for b in beds if not b.startswith("x")]
    count = next((b[1:] for b in beds if b.startswith("x")), "")
    if names:
        out.append((count + " " if count else "") + " / ".join(names) + " bed" + ("s" if count else ""))
    if view:
        out.append("with a view" if view == "view" else view.replace("+", " and ") + " view")
    return ", ".join(out + [f.replace("_", " ") for f in feats]) or "bed and view not stated"


@dataclass
class RoomBook:
    """Room dictionary of one canonical hotel."""
    own: set
    by_name: dict = field(default_factory=dict)      # raw name (lower case) -> slot
    as_sent: dict = field(default_factory=dict)      # the exact spelling a supplier sent -> slot, filled as searches come in
    by_key: dict = field(default_factory=dict)       # family key -> family
    by_family: dict = field(default_factory=dict)    # (family, version) -> slot
    family_titles: list = field(default_factory=list)
    slots: list = field(default_factory=list)        # slot -> (family or -1, version title)

    def slot(self, fam: int, ver: tuple) -> int:
        k = (fam, ver)
        s = self.by_family.get(k)
        if s is None:
            s = self.by_family[k] = len(self.slots)
            self.slots.append((fam, version_title(ver)))
        return s

    def place(self, name: str) -> tuple[int, bool]:
        """(slot, True when the name was already in the dictionary)"""
        k = name.lower().strip()
        s = self.by_name.get(k)
        if s is not None:
            return s, True
        p = parse_room(split_perks(name)[0])
        fk = family_key(p, capacity(p), self.own)
        fam = self.by_key.get(fk)
        if fam is None:
            fam = self.by_key[fk] = len(self.family_titles)
            self.family_titles.append(vague_title(p) if is_vague(fk) else family_title(p, self.own, capacity(p)))
        s = self.by_name[k] = self.by_name[name.lower()] = self.slot(fam, version(p))
        return s, False


def build_book(hotel: str, names: list, model, t: float, size_ft=None, vec=None) -> RoomBook:
    names = list(names)
    H = HotelRooms(hotel, names)
    H.vec = vec
    lab = group(H, model, t, size_ft) if len(names) else np.empty(0, dtype=np.int64)
    B = RoomBook(own=set(normalise(hotel or "").split()))
    fam_of = {}
    votes = defaultdict(Counter)
    for i, l in enumerate(lab):
        votes[int(l)][family_title(H.parsed[i], B.own, int(H.cap[i]))] += 1
    for l in sorted(votes, key=lambda z: (z < 0, z)):
        fam_of[l] = len(B.family_titles)
        B.family_titles.append(vague_title(H.parsed[np.flatnonzero(lab == l)[0]]) if l < 0 else max(votes[l].items(), key=lambda z: (z[1], -len(z[0]), z[0]))[0])
    for i, l in enumerate(lab):
        f = fam_of[int(l)]
        B.by_key.setdefault(family_key(H.parsed[i], int(H.cap[i]), B.own), f)
        B.by_name[names[i].lower().strip()] = B.by_name[names[i].lower()] = B.slot(f, version(H.parsed[i]))
    return B


class Catalogue:
    """The tables one search needs. hotels: (supplier, code) -> canonical id; books: canonical id -> RoomBook."""

    def __init__(self, hotels: dict, books: dict, names: dict):
        self.hotels, self.books, self.names = hotels, books, names
        self.new_names = Counter()

    def merge(self, answers) -> list[dict]:
        """answers: iterable of (supplier, [(code, [(room name, total fare, meal, refundable, booking code), ...]), ...]).

        Returns hotel cards, cheapest first; inside a card the rooms, inside a room the versions with their offers, all cheapest first.
        """
        cards: dict = {}
        get, books, unseen = self.hotels.get, self.books, self.new_names
        for sup, hotels in answers:
            for code, rooms in hotels:
                cid = get((sup, code))
                if cid is None:
                    cid = (sup, code)                      # unknown hotel: its own card, and a job for the offline run
                    if cid not in books:
                        books[cid] = RoomBook(own=set())
                    unseen[cid] += 1
                card = cards.get(cid)
                if card is None:
                    card = cards[cid] = {}
                B = books.get(cid)
                if B is None:
                    B = books[cid] = RoomBook(own=set(normalise(self.names.get(cid, "")).split()))
                known = B.as_sent
                for r in rooms:
                    s = known.get(r[0])
                    if s is None:
                        s, seen = B.place(r[0])
                        known[r[0]] = s
                        if not seen:
                            unseen[(cid, r[0])] += 1
                    o = card.get(s)
                    if o is None:
                        card[s] = [(r[1], sup, r)]
                    else:
                        o.append((r[1], sup, r))
        out = []
        for cid, card in cards.items():
            B = books[cid]
            fams: dict = {}
            for s, offers in card.items():
                if len(offers) > 1:
                    offers.sort(key=_price)
                fams.setdefault(B.slots[s][0], []).append((offers[0][0], s, offers))
            rooms = []
            for f, vs in fams.items():
                if len(vs) > 1:
                    vs.sort(key=_first)
                rooms.append((vs[0][0], B.family_titles[f], [(B.slots[s][1], offers) for _, s, offers in vs], f))
            if len(rooms) > 1:
                rooms.sort(key=_first)
            out.append((rooms[0][0], cid, rooms))
        out.sort(key=_first)
        return out


_price = _first = itemgetter(0)


def to_json(cards, names: dict, limit: int = 50) -> bytes:
    """The first page of cards as the JSON a website would receive."""
    return json.dumps([{"hotel": names.get(cid, ""), "from": price, "rooms": [
        {"room": title, "from": p, "versions": [{"version": v, "offers": [{"supplier": s, "price": q, "meal": r[2], "refundable": r[3]} for q, s, r in offers[:5]],
                                                 "offers_total": len(offers)} for v, offers in vs]} for p, title, vs, _ in rooms]} for price, cid, rooms in cards[:limit]],
                      separators=(",", ":")).encode()
