"""What the demo app does with a search, whatever data it runs on: merge the suppliers' answers, read a name word by word, and lay out the evidence for every join.

Two engines build on it: app/engine.py has TBO's catalogue and its live search, app/open_engine.py has open data that anybody may have. The standard library is enough.
"""
from __future__ import annotations

import gc
import re
import sys
import threading
import time
from collections import defaultdict
from functools import lru_cache
from types import ModuleType

try:
    import numba  # noqa: F401
    import numpy  # noqa: F401
except ImportError:                                                  # the offline half of canon/ needs them, a search does not: two stand-ins let the files load
    sys.modules["numpy"] = ModuleType("numpy")
    sys.modules["numba"] = ModuleType("numba")
    sys.modules["numba"].njit = lambda *a, **k: a[0] if a and callable(a[0]) else (lambda f: f)
    sys.modules["numba"].prange = range

from canon.plans import terms  # noqa: E402
from canon.roomgroup import split_perks  # noqa: E402
from canon.rooms import parse_room  # noqa: E402
from canon.serve import to_json  # noqa: E402
from web.playground import read_name  # noqa: E402

MOST = 70                                                            # suppliers the demo can simulate
# how simulated suppliers write the same terms: (room only, breakfast) in the meal field, or nothing there and everything in the room name
STYLES = [("Room_Only", "BreakFast"), ("RO", "BB"), ("Without breakfast", "Bed & Breakfast"), None]

_terms = lru_cache(maxsize=None)(terms)


_LARGE = re.compile(r"(?i)\blarge(?= (?:twin|double|single)(?: sofa)? beds?\b)")


@lru_cache(maxsize=50_000)
def words(name: str, hotel: str) -> list:
    """Every word of a name as a supplier sent it, with what it says: the room, the version of it (bed, view), the offer, a check, or nothing.

    The parser drops the "large" of a large twin bed, and the reader cannot follow it there. Such a name is read again with that word blanked out."""
    T = read_name(name, hotel)["tokens"] or read_name(_LARGE.sub("     ", name), hotel)["tokens"]
    return [[t["at"], len(t["raw"]), t["lane"], t["means"]] for t in T]


def _plain(v) -> str:
    """A parsed value as a person would write it."""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (list, tuple, set)):
        return ", ".join(_plain(x) for x in v)
    return {"BB": "breakfast", "RO": "room only", "HB": "half board", "FB": "full board", "AI": "all inclusive", "partial": "partly"}.get(str(v), str(v).replace("_", " ").replace("+", " and "))


class Core:
    """An engine has: cat (canon.serve.Catalogue), codes (hotel -> its codes in the lists it came from), hotels (code -> what the list says), evidence and splits
    (canon/verify.py), listed (hotel -> how many room names the lists hold), seen (cities whose names have all been looked at once), lock."""
    open = False                                                     # True: no TBO data, everything may be shown to anybody

    def remember(self) -> None:
        """What the catalogue lists, kept before the first search. The dictionaries take in every name a search brings, invented ones too, so the
        simulation and the counts must not read them later: it would sell its own inventions again, and one search would differ from the next."""
        self.listed = {cid: len(B.by_name) for cid, B in self.cat.books.items()}
        self.sold = {cid: self._sold(cid) for cid in self.cat.books}

    def _sold(self, cid, rooms: int = 8) -> list:
        """Names of the hotel's main rooms: the `rooms` room types that the catalogue lists under the most names."""
        B = self.cat.books[cid]
        by = defaultdict(set)
        for n, s in B.by_name.items():
            if not B.family_titles[B.slots[s][0]].endswith("type not stated"):
                by[B.slots[s][0]].add(n)
        return sorted(n for _, ns in sorted(by.items(), key=lambda z: (-len(z[1]), z[0]))[:rooms] for n in ns)

    def place(self, cid) -> dict:
        """What a card says about a hotel besides its rooms."""
        return self.hotels.get((self.codes.get(cid) or [""])[0], {})

    # ------------------------------------------------------------------------------------------------ search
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
