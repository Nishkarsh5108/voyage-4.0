"""Search time: merge every supplier's answer into one card per hotel, one block per room category and one line per rate plan, using only precomputed tables.

Offline (slow, on static content)                 Search time (fast, per request)
  canon/scale.py      which codes are one hotel     -> one dictionary lookup per hotel
  canon/roomgroup.py  which names are one room      -> one dictionary lookup per offer
  canon/plans.py      meals and cancellation       -> one dictionary lookup per offer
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

from canon.plans import SHIFT, Plans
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
    as_sent: dict = field(default_factory=dict)      # the exact spelling a supplier sent -> family << SHIFT, filled as searches come in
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


def split_off(B: RoomBook, names) -> int:
    """Give these names of one family a family of their own (canon/verify.py found evidence against the merge)."""
    P = [parse_room(split_perks(n)[0]) for n in names]
    fam = len(B.family_titles)
    B.family_titles.append(Counter(family_title(p, B.own, capacity(p)) for p in P).most_common(1)[0][0])
    for n, p in zip(names, P):
        B.by_key[family_key(p, capacity(p), B.own)] = fam
        B.by_name[n.lower().strip()] = B.by_name[n.lower()] = B.slot(fam, version(p))
    B.as_sent.clear()
    return fam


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
        self.plans: dict = {}                              # guests -> Plans

    def bed_and_view(self, cid, name: str) -> str:
        """Bed, view and the like of one offer. Asked only for offers that are shown: looking it up for all of them would cost a third of the search time."""
        B = self.books[cid]
        return B.slots[B.by_name[name.lower().strip()]][1]

    def merge(self, answers, guests: int = 2) -> list[tuple]:
        """answers: iterable of (supplier, [(code, [(room name, total fare, meal, refundable, booking code, ...), ...]), ...]).

        Returns hotel cards (price, hotel, rooms). A room is (price, title, plans, family), a plan ((meals, cancellation), offers) and an offer
        (price, supplier, what the supplier sent). Everything is sorted by price, so the first offer is the one a line shows. Two suppliers of one plan
        may sell different beds: `bed_and_view` tells which one an offer is for, and whoever shows a price has to show that as well.
        """
        cards: dict = {}
        plans = self.plans.get(guests)
        if plans is None:
            plans = self.plans[guests] = Plans(guests)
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
                for r in rooms:                            # runs a million times for 70 suppliers: try costs nothing when the key is there
                    try:
                        s = known[r[0]]
                    except KeyError:
                        slot, seen = B.place(r[0])
                        s = known[r[0]] = B.slots[slot][0] << SHIFT
                        if not seen:
                            unseen[(cid, r[0])] += 1
                    p = plans[r[3]][r[2]]
                    if p < 0:
                        p = plans.from_name(r[0], r[2], r[3])
                    k = s + p
                    try:
                        card[k].append((r[1], sup, r))
                    except KeyError:
                        card[k] = [(r[1], sup, r)]
        out, titles, low = [], plans.titles, (1 << SHIFT) - 1
        for cid, card in cards.items():
            if not card:                                   # a supplier named the hotel and sent no room: nothing to sell
                continue
            B = books[cid]
            fams: dict = {}
            for k, offers in card.items():
                if len(offers) > 1:
                    offers.sort(key=_price)
                fams.setdefault(k >> SHIFT, []).append((offers[0][0], titles[k & low], offers))
            rooms = []
            for f, ps in fams.items():
                if len(ps) > 1:
                    ps.sort(key=_first)
                rooms.append((ps[0][0], B.family_titles[f], [(title, offers) for _, title, offers in ps], f))
            if len(rooms) > 1:
                rooms.sort(key=_first)
            out.append((rooms[0][0], cid, rooms))
        out.sort(key=_first)
        return out


_price = _first = itemgetter(0)


def to_json(cards, cat: Catalogue, limit: int = 50) -> bytes:
    """The first page of cards as the JSON a website would receive."""
    return json.dumps([{"hotel": cat.names.get(cid, ""), "from": price, "rooms": [
        {"room": title, "from": p, "plans": [{"meals": m, "cancellation": c, "offers": [{"supplier": s, "price": q, "bed_and_view": cat.bed_and_view(cid, r[0])} for q, s, r in offers[:5]],
                                              "offers_total": len(offers)} for (m, c), offers in plans]} for p, title, plans, _ in rooms]} for price, cid, rooms in cards[:limit]],
                      separators=(",", ":")).encode()
