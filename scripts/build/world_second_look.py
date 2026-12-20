"""The second look for the demo's "match them now" button: our judge reads the uncertain pairs beforehand, the live run only looks the answers up.

Only pairs between the two sources, because that is what the second look was tested on (reports/models/pair_llm.md). Open data only; the judge runs on this machine.

Input : data/processed/world_demo.parquet (scripts/build/world_demo.py) and the folder it was made from, data/processed/scale/pair_model.lgb, data/processed/pair_llm/
Output: data/processed/world_second_look.parquet: rows a and b of world_demo.parquet, p of the first model (the live run uses an answer only when its own p is the same), score, join, and both texts
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\world_second_look.py [--data data/interim/scale_smoke]
"""
import argparse
import sys
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.pair_llm import SecondLook, ask, clean, fields, in_band, metres, rivals, say  # noqa: E402
from canon.scale import FEATURES, HotelIndex  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", default=str(ROOT / "data/interim/scale_smoke"))
d = Path(ap.parse_args().data).as_posix()
D = pd.read_parquet(ROOT / "data/processed/world_demo.parquet")
M = lgb.Booster(model_file=str(ROOT / "data/processed/scale/pair_model.lgb"))
I = HotelIndex(D["nn"].to_numpy(), *(D[c].to_numpy(copy=True) for c in ("lat", "lon", "source", "post")))
C = I.candidates()
F = I.features(C)
A, B, S = C["a"], C["b"], D["source"].to_numpy()
p = M.predict(F[:, [FEATURES.index(f) for f in M.feature_name()]], num_threads=0).astype(np.float32)
k = np.flatnonzero(in_band(p) & (S[A] != S[B]))

con = duckdb.connect()
T = con.execute(f"""SELECT 0::SMALLINT AS source, src_id, array_to_string(alt_names, ' | ') AS alt, category, street, NULL::VARCHAR AS no, addr_city AS city, postcode, country, brand, NULL::VARCHAR AS stars
  FROM '{d}/overture_lodging.parquet' UNION ALL
  SELECT 1::SMALLINT, o, en, tourism, street, no, city, post, NULL, brand, stars FROM '{d}/osm_lodging.parquet'""").df()
used = np.unique(np.concatenate([A[k], B[k]]))
R = D.iloc[used][["source", "src_id", "name"]].assign(row=used).merge(T, on=["source", "src_id"], how="left", validate="1:1", indicator=True).set_index("row")
assert (R.pop("_merge") == "both").all(), "world_demo.parquet was made from another folder"
for c in ("name", "alt", "street"):
    R[c] = [clean(x) for x in R[c]]
text = {r[0]: say(fields(*r[1:])) for r in R[["name", "alt", "category", "street", "no", "city", "postcode", "country", "brand", "stars"]].itertuples()}
ta, tb = [text[i] for i in A[k]], [text[i] for i in B[k]]

L = SecondLook(checks=True)
check = L.check(p[k], F[k], R.loc[A[k]].reset_index(drop=True), R.loc[B[k]].reset_index(drop=True), {c: v[k] for c, v in rivals(A, B, p, S).items()})
z = L.score(p[k], F[k], ask(ta, tb, [metres(x) for x in F[k, 0]]), check)
pd.DataFrame({"a": A[k], "b": B[k], "p": p[k], "score": z.astype(np.float32), "join": z >= L.bars[0.95], "text_a": ta, "text_b": tb}).to_parquet(ROOT / "data/processed/world_second_look.parquet", index=False)
t = 0.7540075182914734  # the first model's own bar at 95 % precision, reports/models/scale.json
print(f"{len(p):,} pairs, {len(k):,} uncertain ones between the two sources read; joined by the first model alone {int((p[k] >= t).sum()):,}, with the second look {int((z >= L.bars[0.95]).sum()):,}")
