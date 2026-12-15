"""Train and test our room-family model: are two room names of one hotel the same room?

Truth  photo and size agreement inside TBO's static catalogue (scripts/build/room_truth.py); names are never used to make a label.
       The labels are weak: small hotels reuse one photo set for sibling rooms, so perfect agreement with them is not the goal.
Split  by hotel: 60 % train, 15 % threshold, 25 % test.
The size and the photos are NOT given to the model, here or in the clustering that is scored.

Input : data/interim/{tbo_rooms,room_pairs}.parquet
Output: data/processed/room_group/{model.lgb,meta.json}, reports/models/room_group.json (aggregates only)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\room_group.py [--emb data/interim/room_emb.npz]
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.rooms import normalise, parse_room  # noqa: E402
from canon.roomgroup import PAIR_FEATURES, HotelRooms, group  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--emb", default="", help="npz with vectors of encoders as downloaded (baselines)")
ap.add_argument("--vec", action="store_true", help="use the cross-fitted encoder of scripts/train/room_encoders.py as one more feature")
a = ap.parse_args()
OUT = ROOT / "data/processed/room_group"
OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()
log = lambda *x: print(f"[{time.time() - T0:5.0f}s]", *x, flush=True)  # noqa: E731

R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name"])
P = pd.read_parquet(ROOT / "data/interim/room_pairs.parquet")
need = set(P["code"])
H = {c: HotelRooms(g["hotel"].iloc[0], sorted(g["name"].unique())) for c, g in R[R["code"].isin(need)].groupby("code", sort=True)}
pos = {c: {n: i for i, n in enumerate(h.names)} for c, h in H.items()}
P["ia"] = [pos[c][n] for c, n in zip(P["code"], P["name_a"])]
P["ib"] = [pos[c][n] for c, n in zip(P["code"], P["name_b"])]
P = P.sort_values(["code", "ia", "ib"], kind="stable").reset_index(drop=True)
X = np.vstack([H[c].features(g["ia"], g["ib"]) for c, g in P.groupby("code", sort=True)])
y = P["y"].to_numpy()
tr, va, te = (np.flatnonzero(P["split"] == s) for s in ("train", "val", "test"))
log(f"{len(H):,} hotels, pairs train {len(tr):,} val {len(va):,} test {len(te):,}")
PRM = dict(objective="binary", learning_rate=0.03, num_leaves=31, min_data_in_leaf=60, feature_fraction=0.7, bagging_fraction=0.8, bagging_freq=1, lambda_l2=2.0,
           verbose=-1, seed=7, deterministic=True, force_row_wise=True, num_threads=6)


def fit(M, names):
    return lgb.train(PRM, lgb.Dataset(M[tr], y[tr], feature_name=names), 2000, valid_sets=[lgb.Dataset(M[va], y[va])], callbacks=[lgb.early_stopping(80, verbose=False)])


def scores(sv, st):
    """Average precision, and precision / recall at the threshold with the best F1 on the threshold hotels."""
    o = np.argsort(-sv, kind="stable")
    tp = np.cumsum(y[va][o])
    f1 = 2 * tp / (np.arange(1, len(o) + 1) + y[va].sum())
    t = float(sv[o[int(np.argmax(f1))]])
    k = st >= t
    prec, rec = float(y[te][k].mean()), float(y[te][k].sum() / y[te].sum())
    hard = P["kind"].to_numpy()[te] != "random"
    return {"average_precision": float(average_precision_score(y[te], st)), "ap_hard_pairs": float(average_precision_score(y[te][hard], st[hard])),
            "threshold": t, "precision": prec, "recall": rec, "f1": 2 * prec * rec / (prec + rec)}


RES = {"hotels": len(H), "pairs": {"train": len(tr), "val": len(va), "test": len(te)}, "test_positive_share": float(y[te].mean()), "pairwise": {}, "grouping": {}}
Q = RES["pairwise"]
M = M_RULES = fit(X, PAIR_FEATURES)
p = M.predict(X)
Q["ours, rules and hotel context only"] = scores(p[va], p[te])
FEATS = PAIR_FEATURES
if a.vec:
    vn = {n: i for i, n in enumerate(pd.read_parquet(ROOT / "data/interim/room_vec_names.parquet")["name"])}
    V = [np.load(ROOT / f"data/interim/room_vec_{f}.npy").astype(np.float32) for f in range(3)]
    fold = P["code"].map(lambda c: int(hashlib.md5(("fold" + c).encode()).hexdigest()[:8], 16) % 3).to_numpy()
    ra, rb = np.array([vn[n] for n in P["name_a"]]), np.array([vn[n] for n in P["name_b"]])
    cos = np.column_stack([(v[ra] * v[rb]).sum(1) for v in V])
    c = np.where(P["split"] == "train", cos[np.arange(len(P)), fold], cos.mean(1)).astype(np.float32)  # train pairs: the encoder that never saw the hotel
    Q["our encoder alone"] = scores(c[va], c[te])
    X = np.column_stack([X, c])
    FEATS = PAIR_FEATURES + ["encoder_cos"]
    M = fit(X, FEATS)
    p = M.predict(X)
    for h, r in H.items():
        ix = [vn[n] for n in r.names]
        r.vec = [v[ix] for v in V]
    Q["ours, with our encoder"] = scores(p[va], p[te])
OURS = "ours, with our encoder" if a.vec else "ours, rules and hotel context only"
ctx = [i for i, f in enumerate(PAIR_FEATURES) if f not in ("log_rooms", "type_share", "class_share")]
na, nb = P["name_a"].map(normalise).tolist(), P["name_b"].map(normalise).tolist()
for nme, fn in (("fuzzy ratio", fuzz.ratio), ("fuzzy token set", fuzz.token_set_ratio), ("Jaro-Winkler", JaroWinkler.normalized_similarity)):
    s = np.array([fn(u, v) for u, v in zip(na, nb)], dtype=float)
    Q[nme] = scores(s[va], s[te])
sig = {n: parse_room(n).signature() for n in set(P["name_a"]) | set(P["name_b"])}
s = np.array([float(sig[u] == sig[v]) for u, v in zip(P["name_a"], P["name_b"])])
Q["Round 1 parser, equal signature"] = {"precision": float(y[te][s[te] == 1].mean()), "recall": float(s[te][y[te] == 1].mean())}
if a.emb:
    Z = np.load(a.emb, allow_pickle=True)
    ids = {n: i for i, n in enumerate(Z["names"])}
    ra, rb = np.array([ids[n] for n in P["name_a"]]), np.array([ids[n] for n in P["name_b"]])
    for k in [k for k in Z.files if k != "names"]:
        c = (Z[k][ra] * Z[k][rb]).sum(1)
        Q[f"encoder {k}"] = scores(c[va], c[te])
for k, v in Q.items():
    log(f"{k:42}", {z: round(w, 4) for z, w in v.items()})

# grouping whole hotels, scored on the labelled pairs of test hotels
predict = lambda F: M.predict(F, num_threads=6)  # noqa: E731


def grouped(split_ix, t, model=None, tag="full"):
    """Labels of every hotel of a split, then: share of labelled 'same' pairs put together, and how often a joined labelled pair is 'same'."""
    same, sub, n_names, n_fam, n_un = np.zeros(len(split_ix), bool), P.iloc[split_ix], 0, 0, 0
    at = 0
    for c, g in sub.groupby("code", sort=True):
        lab = LAB.get((c, t, tag))
        if lab is None:
            lab = LAB[(c, t, tag)] = group(H[c], model or predict, t)
        same[at:at + len(g)] = (lab[g["ia"]] == lab[g["ib"]]) & (lab[g["ia"]] >= 0)  # two names without a stated type are never claimed to be one room
        at += len(g)
        n_names += len(lab)
        n_fam += len(np.unique(lab[lab >= 0]))
        n_un += int((lab < 0).sum())
    yy = sub["y"].to_numpy()
    return {"precision": float(yy[same].mean()), "recall": float(same[yy == 1].mean()), "different_pairs_joined": float(same[yy == 0].mean()), "names": n_names, "families": n_fam,
            "unspecified_names": n_un}


LAB: dict = {}
grid = {}
for t in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
    grid[t] = grouped(va, t)
    log("threshold hotels, stop at", t, {k: round(v, 4) for k, v in grid[t].items()})
# a wrong merge sells one room and delivers another, a missed merge only shows one room type twice: precision counts double (F0.5)
f05 = {t: 1.25 * g["precision"] * g["recall"] / (0.25 * g["precision"] + g["recall"]) for t, g in grid.items()}
T = max(f05, key=f05.get)
RES["grouping"] = {"stop_probability": T, "chosen_by": "F0.5 on the threshold hotels", "threshold_hotels": {str(k): v for k, v in grid.items()}, "test": grouped(te, T)}
log("test hotels, stop at", T, RES["grouping"]["test"])
RES["importance"] = dict(sorted(zip(FEATS, (M.feature_importance("gain") / M.feature_importance("gain").sum()).round(4).tolist()), key=lambda z: -z[1]))
log("importance", dict(list(RES["importance"].items())[:12]))
if a.vec:  # names outside the catalogue have no stored vector: the same choice for the model that works on words and facts alone
    for r in H.values():
        r.vec = None
    rules = lambda F: M_RULES.predict(F, num_threads=6)  # noqa: E731
    g2 = {t: grouped(va, t, rules, "rules") for t in (0.4, 0.5, 0.6, 0.7, 0.8, 0.9)}
    T2 = max(g2, key=lambda t: 1.25 * g2[t]["precision"] * g2[t]["recall"] / (0.25 * g2[t]["precision"] + g2[t]["recall"]))
    RES["grouping_rules_only"] = {"stop_probability": T2, "threshold_hotels": {str(k): v for k, v in g2.items()}, "test": grouped(te, T2, rules, "rules")}
    log("rules only, test hotels, stop at", T2, RES["grouping_rules_only"]["test"])
    M_RULES.save_model(str(OUT / "model_rules.lgb"))
M.save_model(str(OUT / "model.lgb"))
(OUT / "meta.json").write_text(json.dumps({"stop_probability": T, "stop_probability_rules": RES.get("grouping_rules_only", {}).get("stop_probability", T), "pair_threshold": Q[OURS]["threshold"], "features": FEATS}), encoding="utf-8")
(ROOT / "reports/models/room_group.json").write_text(json.dumps(RES, indent=1), encoding="utf-8")
P.assign(p=p).iloc[te].to_parquet(ROOT / "data/interim/room_pairs_scored.parquet")
