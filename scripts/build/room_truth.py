"""Weak truth for grouping a hotel's room names, taken from evidence that is NOT the room name.

TBO's static catalogue lists the same physical room many times under different names. Two entries of one hotel are labelled
  same room family      both state a size and the sizes agree within 3 %, and they share at least two photos that are rare in the hotel
                        (photos on more than 8 entries are hotel-wide pictures and are ignored), covering 60 % of the smaller photo set
  different room family both state a size and have photos, the sizes differ by more than 20 %, and no photo at all is shared
Everything else stays unlabelled. "Family" is on purpose: king and twin versions of one room often share photos and size, so
bed type is decided by rules (see canon/roomgroup.py), not by this label.

Negatives are half random pairs of the hotel and half the pairs with the most similar names, because random pairs are too easy.
Hotels are split 60/15/25 into train/val/test by a hash of the hotel code; no hotel is in two splits.

Input : data/raw/tbo/details_*/*.json.gz (scripts/download/tbo_static.py --details)
Output: data/interim/tbo_rooms.parquet, data/interim/room_pairs.parquet (gitignored: TBO data, not for publication)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\room_truth.py
"""
import collections
import glob
import gzip
import hashlib
import itertools
import json
import random
from pathlib import Path

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

ROOT = Path(__file__).resolve().parents[2]
HUB, MIN_SHARED, MIN_COVER, SAME_SIZE, DIFF_SIZE, PER_HOTEL = 8, 2, .6, .97, .80, 40


def load_rooms() -> pd.DataFrame:
    rows = []
    for city in ("dubai", "delhi"):
        for p in sorted(glob.glob(str(ROOT / f"data/raw/tbo/details_{city}/*.json.gz"))):
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                for h in json.load(fh):
                    for r in h.get("RoomDetails") or []:
                        rows.append((city, str(h["HotelCode"]), h.get("HotelName") or "", r["RoomId"], (r["RoomName"] or "").strip(),
                                     r.get("RoomSize"), r.get("RoomDescription") or "", r.get("imageURL") or []))
    R = pd.DataFrame(rows, columns="city code hotel rid name size desc imgs".split())
    R["ft"] = pd.to_numeric(R["size"].str.extract(r"(\d+)")[0], errors="coerce").fillna(0)
    R.loc[R.ft < 60, "ft"] = 0  # below 60 sq ft it is a typing error or a size in square metres
    return R[R["name"].str.len() > 0].reset_index(drop=True)


def split_of(code: str) -> str:
    h = int(hashlib.md5(code.encode()).hexdigest()[:8], 16) % 100
    return "train" if h < 60 else "val" if h < 75 else "test"


def pairs_of(g: pd.DataFrame) -> list[tuple]:
    out, inv = [], collections.defaultdict(list)
    ids, names, ft = g.index.to_numpy(), g["name"].to_dict(), g["ft"].to_dict()
    imgs = {i: set(L) for i, L in zip(g.index, g["imgs"])}
    for i in ids:
        for u in imgs[i]:
            inv[u].append(i)
    rare = {i: {u for u in imgs[i] if len(inv[u]) <= HUB} for i in ids}
    shared = collections.Counter()
    for u, I in inv.items():
        if 2 <= len(I) <= HUB:
            shared.update(itertools.combinations(sorted(I), 2))
    seen = set()
    for (a, b), k in sorted(shared.items()):  # sorted: set order changes between runs
        na, nb = names[a].lower(), names[b].lower()
        key = (min(na, nb), max(na, nb))
        if na == nb or key in seen or k < MIN_SHARED or k / min(len(rare[a]), len(rare[b])) < MIN_COVER or not (ft[a] and ft[b]):
            continue
        if min(ft[a], ft[b]) / max(ft[a], ft[b]) >= SAME_SIZE:
            seen.add(key)
            out.append((a, b, 1, "photo+size"))
    S = [i for i in ids if ft[i] and imgs[i]]
    if len(S) > 1:
        sizes = np.array([ft[i] for i in S])
        ratio = np.minimum.outer(sizes, sizes) / np.maximum.outer(sizes, sizes)
        sim = process.cdist([names[i].lower() for i in S], [names[i].lower() for i in S], scorer=fuzz.token_set_ratio, dtype=np.uint8)
        A, B = np.where(np.triu(ratio < DIFF_SIZE, 1))
        order = np.argsort(-sim[A, B].astype(int), kind="stable")
        rnd = random.Random(int(g["code"].iloc[0]))
        rand = list(range(len(A)))
        rnd.shuffle(rand)
        for kind, idx in (("hard", order), ("random", rand)):
            n = 0
            for j in idx:
                if n >= PER_HOTEL:
                    break
                a, b = S[A[j]], S[B[j]]
                key = tuple(sorted((names[a].lower(), names[b].lower())))
                if key[0] == key[1] or key in seen or imgs[a] & imgs[b]:
                    continue
                seen.add(key)
                out.append((a, b, 0, kind))
                n += 1
    return out


def main() -> None:
    R = load_rooms()
    R.to_parquet(ROOT / "data/interim/tbo_rooms.parquet")
    rows = []
    for code, g in R.groupby("code", sort=True):
        if len(g) > 1:
            rows += [(code, split_of(code), *p) for p in pairs_of(g)]
    P = pd.DataFrame(rows, columns=["code", "split", "a", "b", "y", "kind"])
    for s in "ab":
        P[f"name_{s}"] = R["name"].reindex(P[s]).to_numpy()
        P[f"ft_{s}"] = R["ft"].reindex(P[s]).to_numpy()
    # one name pair must not carry both labels inside a hotel
    key = P["code"] + "|" + P[["name_a", "name_b"]].min(axis=1).str.lower() + "|" + P[["name_a", "name_b"]].max(axis=1).str.lower()
    both = P.groupby(key)["y"].transform("nunique") > 1
    P = P[~both].reset_index(drop=True)
    P.to_parquet(ROOT / "data/interim/room_pairs.parquet")
    print(f"{len(R):,} room entries, {R.code.nunique():,} hotels; {int(both.sum())} contradictory pairs dropped")
    print(P.groupby(["split", "kind"]).agg(pairs=("y", "size"), hotels=("code", "nunique")).to_string())


if __name__ == "__main__":
    main()
