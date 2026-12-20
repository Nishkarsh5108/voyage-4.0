"""Hotels that TBO lists twice, so that a room model is never checked on a copy of a hotel it learnt from.

Two codes are twins when Canon joins them as one hotel, or when their room lists share at least three photos that hang in at most five hotels.
"mixed" marks a hotel with a twin in another part (threshold, test, or another third of the training hotels). scripts/train/pair_llm_rooms_report.py leaves those out of the check.

Output: data/interim/pair_llm/room_twins.parquet (local only)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_rooms_twins.py
"""
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

ROOT = Path(__file__).resolve().parents[2]
R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "imgs"])
canonical = pd.read_parquet(ROOT / "data/processed/tbo_canonical.parquet").set_index("code")["canonical"]
X = R.explode("imgs").dropna().drop_duplicates()
n = X.groupby("imgs")["code"].transform("nunique")
S = X[(n > 1) & (n <= 5)]
m = S.merge(S, on="imgs")
m = m[m["code_x"] < m["code_y"]].groupby(["code_x", "code_y"]).size()
photo = m[m >= 3].reset_index()
codes = sorted(R["code"].unique())
at = {c: i for i, c in enumerate(codes)}
groups = [g for g in pd.Series(codes).groupby(pd.Series(codes).map(canonical).fillna(pd.Series(codes)).to_numpy()).apply(list) if len(g) > 1]
a = [at[c] for c in photo["code_x"]] + [at[g[0]] for g in groups for _ in g[1:]]
b = [at[c] for c in photo["code_y"]] + [at[c] for g in groups for c in g[1:]]
_, fam = connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(len(codes),) * 2), directed=False)
h = lambda s: int(hashlib.md5(s.encode()).hexdigest()[:8], 16)  # noqa: E731  split of room_truth.py, thirds of room_encoders.py
part = ["threshold" if 60 <= h(c) % 100 < 75 else "test" if h(c) % 100 >= 75 else f"train{h('fold' + c) % 3}" for c in codes]
D = pd.DataFrame({"code": codes, "family": fam, "part": part})
D["mixed"] = D.groupby("family")["part"].transform("nunique") > 1
D.to_parquet(ROOT / "data/interim/pair_llm/room_twins.parquet", index=False)
print(f"{len(D):,} hotels, {int((D.groupby('family')['code'].transform('size') > 1).sum())} with a twin, {int(D['mixed'].sum())} with a twin in another part")
