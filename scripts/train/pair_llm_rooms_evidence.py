"""Labels for the room decisions Canon really makes: pairs of room families that the rules allow to be joined, with what photos and sizes say about them.

scripts/build/room_truth.py labels all kinds of name pairs, most of which the rules forbid anyway. Here only allowed pairs count, judged with the limits of canon/verify.py:
  1  photos shared by both families, or stated sizes that agree within 8 %
  0  sizes more than 20 % apart, or more than 8 % apart with two full photo sets that share nothing
The result on whole hotels is checked with the same kind of evidence, so a model may only be checked on hotels whose labels it never saw (cross-fitting by hotel).

Output: data/interim/pair_llm/room_evidence_pairs.parquet (local only)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_rooms_evidence.py
"""
import hashlib
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.roomgroup import key_of  # noqa: E402
from canon.verify import FAR, MIN_COVER, MIN_SHARED, SAME, SET_MIN, check_hotel  # noqa: E402

R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name", "ft", "imgs"])
N = pd.read_parquet(ROOT / "data/interim/pair_llm/room_need.parquet")
N = N[N["grouping"]]
split = lambda c: (lambda h: "train" if h < 60 else "val" if h < 75 else "test")(int(hashlib.md5(c.encode()).hexdigest()[:8], 16) % 100)  # noqa: E731  as room_truth.py
G, rows = dict(list(R[R["code"].isin(set(N["code"]))].groupby("code"))), []
for code, pairs in N.groupby("code", sort=True):
    g = G[code]
    K = {n: key_of(n, g["hotel"].iloc[0]) for n in g["name"].unique()}
    parts = next(iter(check_hotel(list(zip(g["name"], g["ft"], g["imgs"])), lambda n: 0, K.get).values()))["parts"]
    at = {n: q for q in parts for n in q["names"]}
    for x, w in zip(pairs["name_a"], pairs["name_b"]):
        p, q = at[x], at[w]
        both, least = len(p["photos"] & q["photos"]), min(len(p["photos"]), len(q["photos"]))
        ratio = min(p["size"], q["size"]) / max(p["size"], q["size"]) if p["size"] and q["size"] else 0.0
        if ratio and (ratio < FAR or (ratio < SAME and least >= SET_MIN and not both)):
            y, why = 0, "size" if ratio < FAR else "size and photos"
        elif both >= MIN_SHARED and both >= MIN_COVER * least:
            y, why = 1, "photos"
        elif ratio >= SAME:
            y, why = 1, "size"
        else:
            continue
        rows.append((code, split(code), x, w, y, why, f"{code}|{id(p)}|{id(q)}"))
E = pd.DataFrame(rows, columns=["code", "split", "name_a", "name_b", "y", "kind", "family_pair"])
E["family_pair"] = pd.factorize(E["family_pair"])[0]
E.to_parquet(ROOT / "data/interim/pair_llm/room_evidence_pairs.parquet", index=False)
print(E.groupby("split").agg(name_pairs=("y", "size"), family_pairs=("family_pair", "nunique"), hotels=("code", "nunique"), same=("y", "mean")))
print(E.groupby(["split", "kind", "y"]).agg(family_pairs=("family_pair", "nunique"), hotels=("code", "nunique")))
P = pd.read_parquet(ROOT / "data/interim/room_pairs.parquet")
known = set(zip(P["code"], P[["name_a", "name_b"]].min(axis=1), P[["name_a", "name_b"]].max(axis=1)))
allowed = set(zip(N["code"], N["name_a"], N["name_b"]))
print("labels in use that are allowed pairs:", len(known & allowed), "of", len(known), "| evidence pairs not yet labelled:", sum(k not in known for k in zip(E["code"], E["name_a"], E["name_b"])))
