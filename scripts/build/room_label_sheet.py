"""A blind sheet for people: are these two room names of one hotel the same room?

The photo-and-size labels are noisy, so the number that goes into the pitch must come from people. 300 pairs from test hotels, at most two per hotel,
spread over the model's whole score range: most where it is sure, because that is where an automatic merge would happen. The scores stay in a
separate key file that the labellers must not open.

Output: data/processed/room_group/room_label_sheet.csv      for labelling (opens in Excel)
        data/processed/room_group/room_label_sheet_key.csv  scores and strata, do not show to the labellers
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\room_label_sheet.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/processed/room_group"
P = pd.read_parquet(ROOT / "data/interim/room_pairs_scored.parquet")
R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel"]).drop_duplicates("code").set_index("code")["hotel"]
P = P[~((P["name_a"].str.lower() == P["name_b"].str.lower()))].sample(frac=1, random_state=20).reset_index(drop=True)
BANDS = [(0.9, 1.01, 80), (0.7, 0.9, 70), (0.4, 0.7, 70), (0.15, 0.4, 50), (0, 0.15, 30)]
used, parts = {}, []
for lo, hi, n in BANDS:
    got = []
    for r in P[(P["p"] >= lo) & (P["p"] < hi)].itertuples():
        if used.get(r.code, 0) < 2:
            used[r.code] = used.get(r.code, 0) + 1
            got.append(r.Index)
            if len(got) == n:
                break
    parts.append(P.loc[got].assign(band=f"{lo}-{min(hi, 1)}", band_size=int(((P["p"] >= lo) & (P["p"] < hi)).sum())))
S = pd.concat(parts).sample(frac=1, random_state=21).reset_index(drop=True)
swap = np.random.default_rng(22).random(len(S)) < .5
a, b = np.where(swap, S["name_b"], S["name_a"]), np.where(swap, S["name_a"], S["name_b"])
pd.DataFrame({"id": np.arange(1, len(S) + 1), "hotel": S["code"].map(R), "room A": a, "room B": b, "same room type? (y / n / ?)": "", "would a guest mind getting B after booking A? (y / n / ?)": "",
              "note": ""}).to_csv(OUT / "room_label_sheet.csv", index=False, encoding="utf-8-sig")
S.assign(id=np.arange(1, len(S) + 1))[["id", "code", "p", "y", "kind", "band", "band_size"]].to_csv(OUT / "room_label_sheet_key.csv", index=False)
print(S.groupby("band").size().to_dict(), "hotels", S["code"].nunique())
