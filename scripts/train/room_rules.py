"""Does the evidence back the rules in canon/roomgroup.py that keep two room names apart when only one of them says "triple", "terrace" ...?

Judges who read only the text often call such names one room. Photos and sizes can settle it, and neither is read by the rules:
  labels  the photo-and-size labels (scripts/build/room_truth.py): pairs with the same type, class and bedrooms that differ in this one fact, how many are one room
  sizes   every two names of a hotel that both state a size and whose family keys differ in this one fact: how often the sizes are more than 20 % apart.
          No photo and no sampling involved. Averaged over hotels, so that one hotel with many names does not decide it.
The line "nothing" is the yardstick: names that differ in none of these facts.

The rules were written from the training hotels; the other hotels are shown apart as a check. Counts only, no names.
Input : data/interim/{room_pairs,tbo_rooms}.parquet
Output: reports/models/room_rules.json
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\room_rules.py
"""
import hashlib
import json
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.roomgroup import TELLING_FEATS, TELLING_WORDS, key_of, telling  # noqa: E402

R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name", "ft"])
HOTEL = R.drop_duplicates("code").set_index("code")["hotel"].to_dict()
is_train = lambda c: int(hashlib.md5(c.encode()).hexdigest()[:8], 16) % 100 < 60  # noqa: E731  same split as room_truth.py
memo: dict = {}


def key(name: str, code: str) -> tuple:
    if (name, code) not in memo:
        memo[name, code] = key_of(name, HOTEL[code])
    return memo[name, code]


def rest(k: tuple) -> tuple:
    """The family key without the facts the rules look at."""
    typ, cls, brm, words, cap, feats = k
    return typ, cls, brm, frozenset(w for w in words if w not in TELLING_WORDS), 0 if cap == 3 else cap, frozenset(f for f in feats if f not in TELLING_FEATS)


def one_fact(a: tuple, b: tuple) -> str | None:
    """The one fact that only one of the two says, "nothing" when there is none, None when there are several."""
    d = telling(a) ^ telling(b)
    return "nothing" if not d else next(iter(d)) if len(d) == 1 else None


def from_labels(P: pd.DataFrame) -> dict:
    C = defaultdict(lambda: [0, 0, set()])
    for r in P.itertuples():
        a, b = key(r.name_a, r.code), key(r.name_b, r.code)
        if a[:3] == b[:3] and (f := one_fact(a, b)) and {a[4], b[4]} in ({0}, {3}, {0, 3}):
            C[f][0 if r.y else 1] += 1
            C[f][2].add(r.code)
    return {f: {"one_room": y, "different": n, "share_one_room": round(y / (y + n), 3), "hotels": len(h)} for f, (y, n, h) in C.items()}


def from_sizes(Q: pd.DataFrame) -> dict:
    C = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for code, g in Q.groupby("code"):
        size = g.groupby("name")["ft"].median()
        group = defaultdict(list)
        for n in size.index:
            group[rest(key(n, code))].append(n)
        for names in group.values():
            for a, b in combinations(names, 2):
                if a.lower() != b.lower() and (f := one_fact(key(a, code), key(b, code))):
                    x = C[f][code]
                    x[0] += min(size[a], size[b]) / max(size[a], size[b]) < .8
                    x[1] += 1
    return {f: {"pairs": sum(n for _, n in h.values()), "hotels": len(h), "sizes_differ": round(float(sum(k for k, _ in h.values()) / sum(n for _, n in h.values())), 3),
                "sizes_differ_mean_of_hotels": round(float(sum(k / n for k, n in h.values()) / len(h)), 3)} for f, h in C.items()}


P = pd.read_parquet(ROOT / "data/interim/room_pairs.parquet", columns=["code", "name_a", "name_b", "y", "split"])
Q = R[R["ft"] > 0]
res = {}
for part, want in (("training_hotels", True), ("other_hotels", False)):
    a, b = from_labels(P[(P["split"] == "train") == want]), from_sizes(Q[Q["code"].map(is_train) == want])
    res[part] = {f: {"labels": a.get(f), "sizes": b.get(f)} for f in sorted(set(a) | set(b), key=lambda f: -(b.get(f) or {"pairs": 0})["pairs"])}
    print(part)
    for f, x in res[part].items():
        print(f"  {f:16s} labels {x['labels']}\n  {'':16s} sizes  {x['sizes']}")
(ROOT / "reports/models/room_rules.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
