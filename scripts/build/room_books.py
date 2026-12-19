"""Offline step: the room dictionary of every TBO hotel (names -> room family and version), for canon/serve.py.

Input : data/interim/tbo_rooms.parquet, data/processed/room_group/{model_rules.lgb,meta.json}
        data/processed/tbo_canonical.parquet when it exists (which TBO codes are one hotel), otherwise every code is its own hotel
Output: data/processed/room_books.pkl, data/processed/room_books_stats.json (local only: TBO data)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\room_books.py [--blind]
--blind: stated sizes may not stop a merge; writes room_books_blind.* , used only to measure how often photos and sizes contradict the model
"""
import argparse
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

ap = argparse.ArgumentParser()
ap.add_argument("--blind", action="store_true")
BLIND = ap.parse_args().blind
TAG = "room_books_blind" if BLIND else "room_books"
t0 = time.time()
R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name", "ft", "city"])
G = ROOT / "data/processed/room_group"
meta = json.loads((G / "meta.json").read_text(encoding="utf-8"))
M = lgb.Booster(model_file=str(G / "model_rules.lgb"))
can = ROOT / "data/processed/tbo_canonical.parquet"
if can.exists():
    c = pd.read_parquet(can)
    to = dict(zip(c["code"].astype(str), c["canonical"].astype(str)))
else:
    to = {}
R["cid"] = R["code"].map(lambda c: to.get(c, c))
# The model without the encoder is in use (scripts/train/room_choose.py): its merges are contradicted as rarely as those of the one with the encoder,
# it needs no GPU and no stored vectors, and it reads a name it has never seen exactly like a name of the catalogue.
if meta["in_use"]["version"] != "rules":
    sys.exit("room_choose.py chose the encoder version; this script builds with the rules version only")
predict = lambda F: M.predict(F, num_threads=6)  # noqa: E731
books, names, n_names, n_fam, rows = {}, {}, 0, 0, []
for cid, g in R.groupby("cid", sort=True):
    nm = sorted(g["name"].unique())
    ft = g[g["ft"] > 0].groupby("name")["ft"].median().reindex(nm).fillna(0).to_numpy()
    hotel = g["hotel"].mode().iloc[0]
    B = build_book(hotel, nm, predict, meta["in_use"]["stop"], None if BLIND else ft)
    books[cid], names[cid] = B, hotel
    placed = sum(1 for t in B.family_titles if not t.endswith("type not stated"))
    rows.append((cid, g["city"].iloc[0], len(g), len(nm), placed, len(B.slots)))
S = pd.DataFrame(rows, columns=["cid", "city", "entries", "names", "families", "versions"])
hotels = {("tbo", c): to.get(c, c) for c in [*R["code"].unique(), *to]}  # also codes without a room list: they can be duplicates too
with open(ROOT / f"data/processed/{TAG}.pkl", "wb") as fh:
    pickle.dump({"hotels": hotels, "books": books, "names": names}, fh, protocol=5)
big = S[S["entries"] > 500]
out = {"hotels": len(S), "entries": int(S.entries.sum()), "distinct_names": int(S.names.sum()), "families": int(S.families.sum()), "versions": int(S.versions.sum()),
       "seconds": round(time.time() - t0, 1),
       "hotels_over_500_entries": {"hotels": len(big), "entries_median": float(big.entries.median()), "families_median": float(big.families.median()), "versions_median": float(big.versions.median()),
                                   "families_max": int(big.families.max())}}
(ROOT / f"data/processed/{TAG}_stats.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
S.to_parquet(ROOT / f"data/processed/{TAG}_sizes.parquet")
print(json.dumps(out, indent=1))
