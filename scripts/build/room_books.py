"""Offline step: the room dictionary of every TBO hotel (names -> room family and version), for canon/serve.py.

Input : data/interim/tbo_rooms.parquet, data/processed/room_group/{model.lgb,meta.json}, the cross-fitted name vectors
        data/processed/tbo_canonical.parquet when it exists (which TBO codes are one hotel), otherwise every code is its own hotel
Output: data/processed/room_books.pkl, data/processed/room_books_stats.json (local only: TBO data)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\room_books.py
"""
import json
import pickle
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.serve import build_book  # noqa: E402

t0 = time.time()
R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name", "ft", "city"])
G = ROOT / "data/processed/room_group"
meta = json.loads((G / "meta.json").read_text(encoding="utf-8"))
M = lgb.Booster(model_file=str(G / "model.lgb"))
can = ROOT / "data/processed/tbo_canonical.parquet"
if can.exists():
    c = pd.read_parquet(can)
    to = dict(zip(c["code"].astype(str), c["canonical"].astype(str)))
else:
    to = {}
R["cid"] = R["code"].map(lambda c: to.get(c, c))
V = None
if "encoder_cos" in meta["features"]:
    vn = {n: i for i, n in enumerate(pd.read_parquet(ROOT / "data/interim/room_vec_names.parquet")["name"])}
    V = [np.load(ROOT / f"data/interim/room_vec_{f}.npy", mmap_mode="r") for f in range(3)]
predict = lambda F: M.predict(F, num_threads=6)  # noqa: E731
books, names, n_names, n_fam, rows = {}, {}, 0, 0, []
for cid, g in R.groupby("cid", sort=True):
    nm = sorted(g["name"].unique())
    ft = g[g["ft"] > 0].groupby("name")["ft"].median().reindex(nm).fillna(0).to_numpy()
    hotel = g["hotel"].mode().iloc[0]
    vec = None
    if V is not None:
        ix = [vn[n] for n in nm]
        vec = [np.asarray(v[ix], dtype=np.float32) for v in V]
    B = build_book(hotel, nm, predict, meta["stop_probability"], ft, vec)
    books[cid], names[cid] = B, hotel
    placed = sum(1 for t in B.family_titles if not t.endswith("type not stated"))
    rows.append((cid, g["city"].iloc[0], len(g), len(nm), placed, len(B.slots)))
S = pd.DataFrame(rows, columns=["cid", "city", "entries", "names", "families", "versions"])
hotels = {("tbo", c): to.get(c, c) for c in R["code"].unique()}
with open(ROOT / "data/processed/room_books.pkl", "wb") as fh:
    pickle.dump({"hotels": hotels, "books": books, "names": names}, fh, protocol=5)
big = S[S["entries"] > 500]
out = {"hotels": len(S), "entries": int(S.entries.sum()), "distinct_names": int(S.names.sum()), "families": int(S.families.sum()), "versions": int(S.versions.sum()),
       "seconds": round(time.time() - t0, 1),
       "hotels_over_500_entries": {"hotels": len(big), "entries_median": float(big.entries.median()), "families_median": float(big.families.median()), "versions_median": float(big.versions.median()),
                                   "families_max": int(big.families.max())}}
(ROOT / "data/processed/room_books_stats.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
S.to_parquet(ROOT / "data/processed/room_books_sizes.parquet")
print(json.dumps(out, indent=1))
