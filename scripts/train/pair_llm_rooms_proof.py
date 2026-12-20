"""How much does it prove when two room names of a hotel state the same size, or share photos? Measured on rooms that are known to be different.

Known different: same kind of room and bedrooms, but class words that contradict each other ("Deluxe" against "Superior"). The rules never join those. If their sizes often agree anyway,
an agreeing size is weak proof for a join. Training hotels only, one vote for each hotel.
Output: reports/models/pair_llm_rooms_proof.json (counts only)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_rooms_proof.py
"""
import hashlib
import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.roomgroup import is_vague, key_of  # noqa: E402
from canon.verify import FAR, MIN_COVER, MIN_SHARED, SAME, check_hotel  # noqa: E402

R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name", "ft", "imgs"])
R = R[[int(hashlib.md5(c.encode()).hexdigest()[:8], 16) % 100 < 60 for c in R["code"]]]
rows = []
for code, g in R.groupby("code", sort=True):
    K = {n: key_of(n, g["hotel"].iloc[0]) for n in g["name"].unique()}
    E = check_hotel(list(zip(g["name"], g["ft"], g["imgs"])), lambda n: None if is_vague(K[n]) else 0, K.get)
    for p, q in combinations(next(iter(E.values()))["parts"] if E else [], 2):
        a, b = K[min(p["names"])], K[min(q["names"])]
        if a[0] != b[0] or a[2] != b[2]:
            continue
        x, y = set(a[1]), set(b[1])
        kind = "known different: class words contradict" if x - y and y - x else "allowed: class words equal" if x == y else "allowed: one name adds a class word" if x and y else None
        if kind is None:
            continue
        ratio = min(p["size"], q["size"]) / max(p["size"], q["size"]) if p["size"] and q["size"] else None
        both, least = len(p["photos"] & q["photos"]), min(len(p["photos"]), len(q["photos"]))
        rows.append((code, kind, ratio, (both >= MIN_SHARED and both >= MIN_COVER * least) if least >= MIN_SHARED else None))
T = pd.DataFrame(rows, columns=["code", "kind", "ratio", "photos"])
res = {}
for k, t in T.groupby("kind"):
    s, f = t[t["ratio"].notna()], t[t["photos"].notna()]
    mean = lambda x, v: round(float(pd.Series(np.asarray(v, dtype=float), index=x["code"]).groupby(level=0).mean().mean()), 3)  # noqa: E731
    res[k] = {"pairs_with_sizes": len(s), "hotels_with_sizes": int(s["code"].nunique()), "sizes_agree": mean(s, s["ratio"] >= SAME), "sizes_far_apart": mean(s, s["ratio"] < FAR),
              "pairs_with_photos": len(f), "hotels_with_photos": int(f["code"].nunique()), "photos_shared": mean(f, f["photos"])}
    print(k, res[k])
(ROOT / "reports/models/pair_llm_rooms_proof.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
