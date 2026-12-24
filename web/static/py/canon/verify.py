"""Does anything besides the names say that a room group is right?

The model decides from names. It is shown neither photos nor stated sizes, so they can check its work afterwards (a large size gap may forbid a merge; see roomgroup.group). Every group of
one hotel gets a verdict with its reasons. Nobody has to look at them: with millions of hotels nobody could. A fixed rule settles each case:

  photos      the names differ in wording and shared photos tie all of them together: independent proof
  facts       all names state the same room facts (type, class, bedrooms, proper words, capacity) and nothing speaks against it
  sizes       different wording, no shared photos for at least one part, but the stated sizes agree within 8 %
  names_only  different wording and nothing to check with: no photos or sizes on one side. The model's probability is all there is
  conflict    evidence against a merge of different wording: stated sizes more than 20 % apart, or sizes more than 8 % apart and two full photo sets with
              nothing in common. The merge is undone (`split`): when in doubt, two categories
  two_sizes   every name says the same, but the stated sizes are more than 20 % apart. It stays one category, because no name could tell a guest which of
              the two is meant, and the category shows the whole range of sizes
  single      one name only, nothing was merged

A photo counts only when it is rare in the hotel (on at most 8 room entries): lobby and pool pictures hang on every room.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

HUB, MIN_SHARED, MIN_COVER, SET_MIN = 8, 2, 0.6, 3
SAME, FAR = 0.92, 0.80
VERDICTS = ("conflict", "two_sizes", "names_only", "sizes", "facts", "photos", "single")


def _median(v):
    v = sorted(v)
    return float(v[len(v) // 2]) if v else 0.0


def check_hotel(entries: list, family_of, key_of) -> dict:
    """entries: [(room name, size in sq ft or 0, photo urls)]; family_of(name) -> family or None; key_of(name) -> family key.

    Returns family -> {"verdict", "names", "entries", "parts": [{"key", "names", "size", "photos"}], "links": [(part, part, reason, detail)], "against": [...]}.
    """
    hang = defaultdict(int)
    for _, _, imgs in entries:
        for u in set(imgs):
            hang[u] += 1
    part: dict = {}
    fams = defaultdict(list)
    for name, ft, imgs in entries:
        f = family_of(name)
        if f is None:
            continue
        k = (f, key_of(name))
        q = part.get(k)
        if q is None:
            q = part[k] = {"names": set(), "sizes": [], "by_name": defaultdict(list), "photos": set(), "entries": 0}
            fams[f].append(q)
        q["names"].add(name)
        q["entries"] += 1
        if ft:
            q["sizes"].append(float(ft))
            q["by_name"][name].append(float(ft))
        q["photos"].update(u for u in set(imgs) if hang[u] <= HUB)
    return {f: _judge(ps) for f, ps in fams.items()}


def _judge(ps: list) -> dict:
    n = len(ps)
    inside = []
    for k, q in enumerate(ps):
        q["size"] = _median(q["sizes"])
        z = sorted((_median(v), n) for n, v in q.pop("by_name").items())
        if z and z[0][0] < FAR * z[-1][0]:  # same words, different rooms? "Deluxe Room" of 300 and of 450 square feet
            inside.append((k, z[0], z[-1]))
    names = sum(len(q["names"]) for q in ps)
    out = {"names": names, "entries": sum(q["entries"] for q in ps), "parts": ps, "links": [], "against": [], "inside": inside}
    if n == 1:
        out["verdict"] = "single" if names == 1 else "two_sizes" if inside else "facts"
        return out
    root = list(range(n))

    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x

    soft = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = ps[i], ps[j]
            both = len(a["photos"] & b["photos"])
            least = min(len(a["photos"]), len(b["photos"]))
            ratio = min(a["size"], b["size"]) / max(a["size"], b["size"]) if a["size"] and b["size"] else 0.0
            if both >= MIN_SHARED and both >= MIN_COVER * least and not (ratio and ratio < FAR):
                root[find(i)] = find(j)
                out["links"].append((i, j, "photos", both))
            elif ratio >= SAME:
                soft.append((i, j))
            if ratio and (ratio < FAR or (ratio < SAME and least >= SET_MIN and not a["photos"] & b["photos"])):
                out["against"].append((i, j, round(a["size"]), round(b["size"]), both))
    proved = len({find(i) for i in range(n)}) == 1
    for i, j in soft:
        if find(i) != find(j):
            root[find(i)] = find(j)
            out["links"].append((i, j, "size", round(ps[i]["size"])))
    joined = len({find(i) for i in range(n)}) == 1
    out["verdict"] = "conflict" if out["against"] else "two_sizes" if inside else "photos" if proved else "sizes" if joined else "names_only"
    return out


def split(v: dict) -> list:
    """The parts of a contradicted group, sorted into groups without a contradiction inside: the part with most entries first, each into the first group it fits."""
    bad = {frozenset(x[:2]) for x in v["against"]}
    groups: list = []
    for i in sorted(range(len(v["parts"])), key=lambda i: (-v["parts"][i]["entries"], i)):
        g = next((g for g in groups if not any(frozenset((i, j)) in bad for j in g)), None)
        if g is None:
            groups.append([i])
        else:
            g.append(i)
    return groups


def summary(results) -> dict:
    """Counts over many hotels: groups and names by verdict."""
    g, m = defaultdict(int), defaultdict(int)
    for r in results:
        for v in r.values():
            g[v["verdict"]] += 1
            m[v["verdict"]] += v["names"]
    return {"groups": dict(g), "names": dict(m)}
