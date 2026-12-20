"""What is each part of the hotel matcher worth? Take one part away, train again, and measure on the same test tiles.

Nothing here chooses a setting. The test tiles were opened long before, and Canon's model, bars and rules stay as they are.

features   the 21 features of canon/scale.py in groups, and other models on the same features
data       fewer training tiles; pairs split at random instead of by map tile
veto       the name rules of canon/scale.py on top of the model
band       how many uncertain pairs the second look has to read
blocking   settings of the candidate search, on the 904,919 real records of the demo (all of OpenStreetMap that was loaded, one part of Overture)

Input : data/interim/pair_llm/export/{pairs,records}.parquet, data/interim/pair_llm/final_scores.parquet, data/interim/scale_smoke/
Output: reports/models/ablation_hotels.json
Usage : .venv\\Scripts\\python.exe scripts\\twice.py --out reports/models/ablation_hotels.json -- scripts\\train\\ablation_hotels.py
"""
import json
import sys
import tempfile
import time
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.scale import FEATURES, NORMALISE_SQL, veto  # noqa: E402

T0 = time.time()
log = lambda *x: print(f"[{time.time() - T0:5.0f}s]", *x, flush=True)  # noqa: E731
D = ROOT / "data/interim/pair_llm"
P = pd.read_parquet(D / "export/pairs.parquet")
COLS = [f for f in FEATURES if f != "same_source"]
X, y, part, tile = P[["f_" + f for f in COLS]].to_numpy(np.float32), P["y"].to_numpy(), P["part"].to_numpy(), P["t5"].to_numpy()
tr, ca, te = (np.flatnonzero(part == k) for k in (0, 1, 2))
# as in scripts/train/scale_benchmark.py
PARAMS = dict(objective="binary", learning_rate=0.06, num_leaves=63, min_data_in_leaf=200, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, verbose=-1, seed=7, num_threads=6,
              deterministic=True, force_row_wise=True)


def fit(cols, rows=tr, stop=ca):
    return lgb.train(PARAMS, lgb.Dataset(X[rows][:, cols], y[rows]), 1500, valid_sets=[lgb.Dataset(X[stop][:, cols], y[stop])], callbacks=[lgb.early_stopping(60, verbose=False)])


def bar(yy, s, target):
    o = np.argsort(-s, kind="stable")
    ok = np.flatnonzero(np.cumsum(yy[o]) / np.arange(1, len(o) + 1) >= target)
    return float(s[o[ok[-1]]]) if len(ok) else np.inf


def measure(yt, st, t):
    k = st >= t
    return {"average_precision": round(float(average_precision_score(yt, st)), 5), "recall_at_95": round(float(yt[k].sum() / yt.sum()), 5), "precision_reached": round(float(yt[k].mean()), 5)}


ut, ti = np.unique(tile[te], return_inverse=True)
in_tile = [np.flatnonzero(ti == k) for k in range(len(ut))]
DRAWS = [np.concatenate([in_tile[k] for k in np.random.default_rng(11 + i).integers(0, len(ut), len(ut))]) for i in range(400)]
base = None


def drawn(s, t):
    yt, out = y[te], []
    for ix in DRAWS:
        k = s[ix] >= t
        out.append((average_precision_score(yt[ix], s[ix]), yt[ix][k].sum() / yt[ix].sum()))
    return np.array(out)


def result(s_ca, s_te, compare=True):
    """Bar from the threshold tiles, result on the test tiles, difference to the full model with a 95 % range over whole map tiles."""
    global base
    t = bar(y[ca], s_ca, 0.95)
    r, d = measure(y[te], s_te, t), drawn(s_te, t)
    if base is None:
        base = (r, d)
    elif compare:
        for i, k in enumerate(("average_precision", "recall_at_95")):
            lo, hi = np.percentile(d[:, i] - base[1][:, i], (2.5, 97.5))
            r[k + "_change_points"] = [round(100 * (r[k] - base[0][k]), 2), round(100 * lo, 2), round(100 * hi, 2)]
    return r


RES = {"what": "one part taken away at a time; trained on the train tiles, bar from the threshold tiles, measured on the test tiles; nothing was chosen from this", "pairs": {"train": len(tr), "threshold": len(ca), "test": len(te)}}
ix = lambda *names: [COLS.index(n) for n in names]  # noqa: E731
GROUP = {"letter triples (tri_*)": ix("tri_cos", "tri_contain"),
         "whole words and their local rarity (tok_*)": [i for i, c in enumerate(COLS) if c.startswith("tok_")],
         "unmatched and matched rare words only": ix("tok_unmatched_min", "tok_unmatched_max", "tok_unmatched_top_min", "tok_unmatched_top_max", "tok_matched_weight", "tok_matched_top"),
         "distance (dist_m, log_dist)": ix("dist_m", "log_dist"),
         "neighbourhood (rank_name, rank_geo, density)": ix("rank_name", "rank_geo", "density"),
         "postcode, numbers, kind of place, pin decimals": ix("postcode_eq", "number_conflict", "type_conflict", "coord_decimals_min"),
         "number of words (n_tok_*)": ix("n_tok_min", "n_tok_max")}
everything = list(range(len(COLS)))
S = {}


def trees(nme, cols, rows=tr):
    m = fit(cols, rows)
    S[nme] = (m.predict(X[ca][:, cols]), m.predict(X[te][:, cols]))
    r = {**result(*S[nme]), "trees": m.best_iteration}
    log(nme, r)
    return r


RES["full model"] = trees("full", everything)
RES["without"] = {g: trees(g, [i for i in everything if i not in c]) for g, c in GROUP.items()}
names_only = GROUP["letter triples (tri_*)"] + GROUP["whole words and their local rarity (tok_*)"] + GROUP["number of words (n_tok_*)"]
RES["only"] = {"names (letters and words)": trees("names", sorted(names_only)), "names and distance": trees("names+dist", sorted(names_only + GROUP["distance (dist_m, log_dist)"])),
               "distance and neighbourhood, no names": trees("place", sorted(GROUP["distance (dist_m, log_dist)"] + GROUP["neighbourhood (rank_name, rank_geo, density)"]))}
gaps = np.flatnonzero(np.isnan(X).any(0))  # a tree reads a missing value as it is; the linear model gets a zero and a flag
L = np.column_stack([np.nan_to_num(X), np.isnan(X[:, gaps])])
sc = StandardScaler().fit(L[tr])
lr = LogisticRegression(C=1.0, max_iter=2000).fit(sc.transform(L[tr]), y[tr])
RES["other models"] = {"logistic regression, same features": result(lr.predict_proba(sc.transform(L[ca]))[:, 1], lr.predict_proba(sc.transform(L[te]))[:, 1])}
log("logistic regression", RES["other models"])
RES["training tiles"] = {}
utr = np.random.default_rng(3).permutation(np.unique(tile[tr]))
for share in (0.02, 0.1, 0.3):
    rows = tr[np.isin(tile[tr], utr[:max(1, int(round(share * len(utr))))])]
    RES["training tiles"][f"{share:.0%}"] = {"tiles": int(max(1, round(share * len(utr)))), "pairs": len(rows), **trees(f"{share:.0%} of the training tiles", everything, rows)}

# pairs thrown into one pot and split at random: neighbours of a test pair are then in the training part
r = np.random.default_rng(5).permutation(len(y))
a, b = int(.6 * len(y)), int(.75 * len(y))
r_tr, r_ca, r_te = np.sort(r[:a]), np.sort(r[a:b]), np.sort(r[b:])
m = fit(everything, r_tr, r_ca)
RES["split at random instead of by map tile"] = {"test_pairs": len(r_te), **measure(y[r_te], m.predict(X[r_te]), bar(y[r_ca], m.predict(X[r_ca]), 0.95))}
log("random split", RES["split at random instead of by map tile"])

# the name rules on top of the full model
R = pd.read_parquet(D / "export/records.parquet", columns=["id", "name"])
con = duckdb.connect()
con.register("r", R)
nn = con.execute(f"SELECT id, {NORMALISE_SQL.format(c='name')} AS nn FROM r").df().set_index("id")["nn"]
na, nb = nn.loc[P.a.to_numpy()[te]].to_numpy(), nn.loc[P.b.to_numpy()[te]].to_numpy()
s, RES["veto"] = S["full"][1], {}
for nme, target in (("at the 95% bar", 0.95), ("at the 99% bar", 0.99)):
    t = bar(y[ca], S["full"][0], target)
    k = np.flatnonzero(s >= t)
    why = np.array([veto(u, v) for u, v in zip(na[k], nb[k])], dtype=object)
    yt = y[te]
    RES["veto"][nme] = {"joined": len(k), "precision": round(float(yt[k].mean()), 5), "recall": round(float(yt[k].sum() / yt.sum()), 5), "forbidden": {w: {"pairs": int((why == w).sum()), "same_by_phone_or_website": round(float(yt[k][why == w].mean()), 4)}
                        for w in sorted(set(why) - {""})}, "joined_with_rules": int((why == "").sum()), "precision_with_rules": round(float(yt[k][why == ""].mean()), 5), "recall_with_rules": round(float(yt[k][why == ""].sum() / yt.sum()), 5)}
log("veto", json.dumps(RES["veto"]))

# the second look with a narrower band: outside it the first model's score stands
F = pd.read_parquet(D / "final_scores.parquet")
p, z, yf = F["p"].to_numpy(), F["student_small, with cheap"].to_numpy(), F["y"].to_numpy()
hi, RES["band"] = 0.9872176051139832, {"note": "test tiles; recall where the curve crosses 95% precision, so that one bar rule serves every row"}
for lo in (0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0):
    k = (p >= lo) & (p < hi)
    q = np.where(k, z, p)
    t = bar(yf, q, 0.95)
    RES["band"][f"from {lo}"] = {"pairs_read": int(k.sum()), "average_precision": round(float(average_precision_score(yf, q)), 5), "recall_at_95_on_the_curve": round(float(yf[q >= t].sum() / yf.sum()), 5)}
log("band", json.dumps(RES["band"]))

# candidate search
src = (ROOT / "scripts/train/scale_benchmark.py").read_text(encoding="utf-8").split("# ====================================================================== quality")[0]
with tempfile.TemporaryDirectory() as tmp:
    argv, sys.argv = sys.argv, ["scale_benchmark.py", "--data", (ROOT / "data/interim/scale_smoke").as_posix(), "--out", tmp]
    G = {"__file__": str(ROOT / "scripts/train/scale_benchmark.py"), "__name__": "ablation"}
    exec(compile(src, "scale_benchmark.py", "exec"), G)
    sys.argv = argv
    G["con"].close()
    G["con"] = duckdb.connect()
    TP, N, DD = G["truth_pairs"](), len(G["D"]), G["D"]
    key = TP.a.to_numpy(np.int64) * N + TP.b.to_numpy(np.int64)
    near = 111195 * np.hypot((G["lon"][TP.a] - G["lon"][TP.b]) * np.cos(np.radians(G["lat"][TP.a])), G["lat"][TP.a] - G["lat"][TP.b]) <= 1000
    B = RES["blocking"] = {"records": N, "true_pairs": len(TP), "true_pairs_within_1_km": int(near.sum()), "settings": {}}
    for nme, radius, kw in (("in use: 1 km, 5 by name, 2 by distance, same name further away", 1000.0, {}), ("radius 500 m", 500.0, {}), ("radius 250 m", 250.0, {}), ("1 by name", 1000.0, {"k_name": 1}),
                            ("2 by name", 1000.0, {"k_name": 2}), ("10 by name", 1000.0, {"k_name": 10}), ("none by distance", 1000.0, {"k_geo": 0}), ("10 by distance", 1000.0, {"k_geo": 10}),
                            ("without same name further away", 1000.0, {"far": False})):
        I = G["HotelIndex"](DD.nn.to_numpy(), G["lat"], G["lon"], DD.source.to_numpy(), DD.post.to_numpy(), radius=radius)
        C = I.candidates(**kw)
        u, v = np.minimum(C["a"], C["b"]).astype(np.int64), np.maximum(C["a"], C["b"])
        f = np.isin(key, u * N + v)
        B["settings"][nme] = {"true_pairs_kept": round(float(f.mean()), 4), "kept_within_1_km": round(float(f[near].mean()), 4), "pairs_per_record": round(len(u) / N, 3), "looked_at_per_record": round(C["looked_at"] / N, 1)}
        log(nme, B["settings"][nme])
    # no names at all: the 7 nearest records within 1 km, found without Canon's code (points on a globe of 6,371 km)
    la, lo = np.radians(G["lat"]), np.radians(G["lon"])
    xyz = 6371000 * np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])
    _, k = cKDTree(xyz).query(xyz, k=8, distance_upper_bound=1000.0, workers=6)
    u, v = np.repeat(np.arange(N), 8), k.ravel()
    ok = (v < N) & (u != v)
    q = np.unique(np.minimum(u, v)[ok].astype(np.int64) * N + np.maximum(u, v)[ok])
    f = np.isin(key, q)
    B["settings"]["no names: the 7 nearest within 1 km"] = {"true_pairs_kept": round(float(f.mean()), 4), "kept_within_1_km": round(float(f[near].mean()), 4), "pairs_per_record": round(len(q) / N, 3)}
    log("7 nearest", B["settings"]["no names: the 7 nearest within 1 km"])
(ROOT / "reports/models/ablation_hotels.json").write_text(json.dumps(RES, indent=1), encoding="utf-8")
log("done")
