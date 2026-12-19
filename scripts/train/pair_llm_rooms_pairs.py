"""Every pair of room names a room judge has to read: the labelled pairs, and the pairs that grouping compares and the rules of canon/roomgroup.py do not forbid,
at most four for two families of names.

Input : data/interim/{tbo_rooms,room_pairs}.parquet
Output: data/interim/pair_llm/room_need.parquet (code, hotel, name_a, name_b with name_a < name_b; local only, TBO data)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_rooms_pairs.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import canon.roomgroup as rg  # noqa: E402

got: dict = {}
agglomerate = rg._agglomerate


def watch(S, X, size, stop):
    got["X"], got["size"] = X, size
    return agglomerate(S, X, size, stop)


rg._agglomerate = watch


class Watched(rg.HotelRooms):
    def features(self, a, b):
        got["a"], got["b"] = np.asarray(a), np.asarray(b)
        return np.zeros((len(got["a"]), 1), dtype=np.float32)


R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name"])
rows, nodes = [], 0
for code, g in R.groupby("code", sort=True):
    names = sorted(g["name"].unique())
    if len(names) < 2:
        continue
    H = Watched(g["hotel"].iloc[0], names)
    got.clear()
    rg.group(H, lambda F: np.full(len(F), 0.5), 0.999)
    if "a" not in got:
        continue
    u, v = np.triu_indices(len(got["X"]), 1)
    k = np.minimum(got["size"], rg.REPS).astype(int)
    free = got["X"][u, v] == 0
    per = k[u] * k[v]
    assert per.sum() == len(got["a"])
    nodes += int(free.sum())
    # the judge reads at most two names of each family against two of the other, the two that carry it with the least extra detail
    place = np.concatenate([np.arange(n) for n in per]) if len(per) else np.empty(0, int)
    width = np.repeat(k[v], per)
    keep = np.repeat(free, per) & (place // width < 2) & (place % width < 2)
    rows += [(code, H.hotel, *sorted((names[i], names[j]))) for i, j in zip(got["a"][keep], got["b"][keep])]
N = pd.DataFrame(rows, columns=["code", "hotel", "name_a", "name_b"])
P = pd.read_parquet(ROOT / "data/interim/room_pairs.parquet", columns=["code", "name_a", "name_b"])
P["hotel"] = P["code"].map(R.drop_duplicates("code").set_index("code")["hotel"])
P[["name_a", "name_b"]] = [sorted(x) for x in zip(P["name_a"], P["name_b"])]
out = pd.concat([N.assign(grouping=True), P.assign(grouping=False)[["code", "hotel", "name_a", "name_b", "grouping"]]]).sort_values("grouping", ascending=False, kind="stable")
out = out.drop_duplicates(["code", "name_a", "name_b"]).sort_values(["code", "name_a", "name_b"]).reset_index(drop=True)
(ROOT / "data/interim/pair_llm").mkdir(exist_ok=True)
out.to_parquet(ROOT / "data/interim/pair_llm/room_need.parquet", index=False)
print(f"{nodes:,} allowed family pairs, {len(N):,} name pairs for grouping, {len(out):,} distinct with the labelled ones; {out.drop_duplicates(['hotel', 'name_a', 'name_b']).shape[0]:,} distinct texts")
