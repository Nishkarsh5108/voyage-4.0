"""The heavier judge for hotels: stack a judge's score on today's model, and compare by the rules of reports/models/pair_llm_protocol.md.

dev    choose: development tiles only (train tiles, group 4), stacker cross-fitted by tile
save   write the stacker of each version, with its bars from the threshold tiles, for use outside this script (data/processed/pair_llm/stack.json)
open   final: stacker fitted on the development pairs, threshold from the threshold tiles, result on the test tiles with bootstrap ranges by tile. Once per finalist

Judges are the files <name>_scores.parquet (and <name>_sealed_test.parquet) of kaggle/pair_llm/judge.py.
Input : data/interim/pair_llm/export/{pairs,records}.parquet, data/interim/pair_llm/scores/
Output: reports/models/pair_llm_dev.json, reports/models/pair_llm.json
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_report.py dev --judge zero_bge_reranker_v2_m3 [--judge ...]
"""
import argparse
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.pair_llm import CHEAP, cheap_features, in_band, kind_of  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["cheap", "dev", "save", "open"])
ap.add_argument("--judge", action="append", default=[], help="name of a judge, or several joined by + to use them together")
ap.add_argument("--out", default="")
ap.add_argument("--rehearse", action="store_true", help="try 'open' without the test tiles: half of the threshold tiles play the test. The sealed files are not read and the numbers mean nothing")
a = ap.parse_args()
D = ROOT / "data/interim/pair_llm"
TODAY = 0.7540075182914734  # 95 % precision on the threshold tiles, reports/models/scale.json
P = pd.read_parquet(D / "export/pairs.parquet")
P["band"] = in_band(P.p)
P["role"] = np.select([(P.part == 0) & (P.fold != 4), P.part == 0, P.part == 1], ["train", "dev", "thr"], "test")
FEATS = [c for c in P if c.startswith("f_") and c != "f_same_source"]
RIVALS = [c for c in P if c.startswith(("rival_", "likely_"))]
LGB = dict(objective="binary", verbose=-1, seed=7, num_threads=6, deterministic=True, force_row_wise=True)


def lgt(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


if a.mode == "cheap":  # the control: a second tree model on the judge's training pairs, with every field the judge reads, and no language model
    R = pd.read_parquet(D / "export/records.parquet").set_index("id")
    C = cheap_features(R.loc[P.a], R.loc[P.b])
    kinds = {k: i for i, k in enumerate(sorted({kind_of(c) for c in R.category.unique()}))}
    C[:, CHEAP.index("kind_a")], C[:, CHEAP.index("kind_b")] = [kinds[kind_of(c)] for c in R.category.loc[P.a]], [kinds[kind_of(c)] for c in R.category.loc[P.b]]
    C = pd.DataFrame(C, columns=CHEAP)
    out = P[["a", "b"]].copy()
    tr = (P.role == "train").to_numpy()
    inner = P.fold.to_numpy() == 3  # early stopping on one training group
    for nme, cols in (("cheap_fields", CHEAP), ("cheap_fields_rivals", CHEAP + RIVALS)):
        X = pd.concat([P[["p"] + FEATS + RIVALS], C], axis=1)[["p"] + FEATS + cols]
        cat = [c for c in ("kind_a", "kind_b") if c in cols]
        prm = {**LGB, "learning_rate": 0.04, "num_leaves": 47, "min_data_in_leaf": 150, "feature_fraction": 0.7, "bagging_fraction": 0.8, "bagging_freq": 1}
        m = lgb.train(prm, lgb.Dataset(X[tr & ~inner], P.y[tr & ~inner], categorical_feature=cat), 1500, valid_sets=[lgb.Dataset(X[tr & inner], P.y[tr & inner], categorical_feature=cat)],
                      callbacks=[lgb.early_stopping(60, verbose=False)])
        m = lgb.train(prm, lgb.Dataset(X[tr], P.y[tr], categorical_feature=cat), int(m.best_iteration * 1.2))
        out[nme] = lgt(m.predict(X))
        imp = sorted(zip(X.columns, m.feature_importance("gain")), key=lambda z: -z[1])[:12]
        print(nme, "trees", m.num_trees(), [(k, round(v / sum(m.feature_importance("gain")), 3)) for k, v in imp])
        m.save_model(str(ROOT / f"data/processed/pair_llm/{nme}.lgb"))
    out.to_parquet(D / "cheap.parquet", index=False)
    (ROOT / "data/processed/pair_llm/kinds.json").write_text(json.dumps(kinds), encoding="utf-8")
    raise SystemExit

P = P.merge(pd.read_parquet(D / "cheap.parquet"), on=["a", "b"], how="left", validate="1:1")
JUDGES = sorted({j for x in a.judge for j in x.split("+")})
for j in JUDGES:
    S = pd.concat([pd.read_parquet(f) for s in (["scores", "sealed_test"] if a.mode == "open" and not a.rehearse else ["scores"]) if (f := D / f"scores/{j}_{s}.parquet").exists()])
    P = P.merge(S[["a", "b", "logit"]].rename(columns={"logit": j}), on=["a", "b"], how="left", validate="1:1")
P["lp"] = lgt(P.p)
y = P.y.to_numpy()
VARIANTS = {"today": None, "stacker alone": [], "cheap: fields": ["cheap_fields"], "cheap: fields and rivals": ["cheap_fields_rivals"]}
for x in a.judge:
    VARIANTS[f"{x}"] = x.split("+")
    VARIANTS[f"{x}, with cheap"] = x.split("+") + ["cheap_fields_rivals"]
STACK = {**LGB, "learning_rate": 0.03, "num_leaves": 7, "min_data_in_leaf": 80, "feature_fraction": 0.6, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 5.0}
FEW = ["lp", "f_dist_m", "f_tok_cos", "f_tri_contain", "f_tok_unmatched_max", "f_density", "f_number_conflict", "f_n_tok_min"]


def stackers(cols, fit):
    """Five small models learnt on `fit`, alike except for the seed. The score columns of judges are in log odds and may only push one way."""
    X = P[FEW + cols]
    mono = [1 if c in cols or c == "lp" else 0 for c in X]
    return [lgb.train({**STACK, "seed": s, "monotone_constraints": mono}, lgb.Dataset(X.iloc[fit], y[fit]), 220) for s in range(5)]


def stack(cols, fit, use):
    X = P[FEW + cols].iloc[use]
    return np.mean([m.predict(X) for m in stackers(cols, fit)], axis=0)


def final_score(cols, fit, use):
    """Today's score, replaced inside the band by the stacker."""
    z = P.p.to_numpy()[use].astype(float).copy()
    b = P.band.to_numpy()[use]
    if cols is not None and b.any():
        z[b] = stack(cols, fit, use[b])
    return z


def lowest(y_, z, target=0.95):
    o = np.argsort(-z, kind="stable")
    ok = np.flatnonzero(np.cumsum(y_[o]) / np.arange(1, len(o) + 1) >= target)
    return float(z[o[ok[-1]]]) if len(ok) else np.inf


def curve_recall(y_, z, target=0.95):
    t = lowest(y_, z, target)
    return float(y_[z >= t].sum() / y_.sum())


def measure(y_, z, band, t=None):
    r = {"average_precision": float(average_precision_score(y_, z)), "band_average_precision": float(average_precision_score(y_[band], z[band])),
         "band_auc": float(roc_auc_score(y_[band], z[band])), "recall_where_curve_has_95": curve_recall(y_, z), "recall_where_curve_has_99": curve_recall(y_, z, 0.99)}
    if t is not None:
        k = z >= t
        r.update(threshold=t, precision_at_threshold=float(y_[k].mean()), recall_at_threshold=float(y_[k].sum() / y_.sum()), accepted=int(k.sum()))
    return {k: round(v, 5) if isinstance(v, float) else v for k, v in r.items()}


dev = np.flatnonzero(P.role == "dev")
band = P.band.to_numpy()
fit_all = dev[band[dev]]
if a.mode == "dev":
    tile = P.t5.to_numpy()[dev]
    ut = np.unique(tile)
    part = np.random.default_rng(5).permutation(len(ut)) % 5
    cv = part[np.searchsorted(ut, tile)]
    res = {}
    for nme, cols in VARIANTS.items():
        z = np.empty(len(dev))
        for k in range(5):
            z[cv == k] = final_score(cols, fit_all[cv[band[dev]] != k], dev[cv == k])
        res[nme] = measure(y[dev], z, band[dev])
        print(f"{nme:60}", res[nme], flush=True)
    f = ROOT / (a.out or "reports/models/pair_llm_dev.json")
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"what": "development tiles only (train tiles, group 4), stacker cross-fitted by tile; used to choose, not a result", "pairs": len(dev), "in_band": int(len(fit_all)), "variants": {}}
    old["variants"].update(res)
    f.write_text(json.dumps(old, indent=1), encoding="utf-8")
    raise SystemExit

thr, te = np.flatnonzero(P.role == "thr"), np.flatnonzero(P.role == "test")
if a.mode == "save":
    f = ROOT / "data/processed/pair_llm/stack.json"
    out = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    for nme, cols in VARIANTS.items():
        if cols is not None:
            z = final_score(cols, fit_all, thr)
            out[nme] = {"columns": FEW + cols, "bars": {str(t): lowest(y[thr], z, t) for t in (0.95, 0.98, 0.99)}, "models": [m.model_to_string() for m in stackers(cols, fit_all)]}
            print(nme, out[nme]["bars"])
    f.write_text(json.dumps(out), encoding="utf-8")
    raise SystemExit
if a.rehearse:
    half = P.t5.to_numpy()[thr] % 2 == 0
    thr, te = thr[half], thr[~half]
    a.out = a.out or "data/interim/pair_llm/rehearsal.json"
for j in JUDGES:
    miss = P[j].isna().to_numpy() & band
    assert not miss[te].any() and not miss[thr].any() and not miss[fit_all].any(), f"{j}: scores missing"
Z, T, res = {}, {}, {}
for nme, cols in VARIANTS.items():
    T[nme] = TODAY if cols is None else lowest(y[thr], final_score(cols, fit_all, thr))
    Z[nme] = final_score(cols, fit_all, te)
    res[nme] = measure(y[te], Z[nme], band[te], T[nme])
    print(f"{nme:60}", res[nme], flush=True)
keep = P.iloc[te][["a", "b", "y", "t5", "p", "band", "f_dist_m"]].reset_index(drop=True)
pd.concat([keep, pd.DataFrame(Z)], axis=1).to_parquet(D / ("rehearsal_scores.parquet" if a.rehearse else "final_scores.parquet"), index=False)
tiles = P.t5.to_numpy()[te]
ut, ti = np.unique(tiles, return_inverse=True)
rows = [np.flatnonzero(ti == k) for k in range(len(ut))]
rng = np.random.default_rng(11)
draws = {n: [] for n in VARIANTS}
for _ in range(2000):
    ix = np.concatenate([rows[k] for k in rng.integers(0, len(ut), len(ut))])
    yy = y[te][ix]
    for n in VARIANTS:
        z = Z[n][ix]
        k = z >= T[n]
        draws[n].append((average_precision_score(yy, z), yy[k].sum() / yy.sum(), yy[k].mean(), curve_recall(yy, z)))
draws = {n: np.array(v) for n, v in draws.items()}
KEYS = ("average_precision", "recall_at_threshold", "precision_at_threshold", "recall_where_curve_has_95")


def versus(n, base):
    d = draws[n] - draws[base]
    return {k: {"difference": round(res[n][k] - res[base][k], 5), "range_95": [round(float(v), 5) for v in np.percentile(d[:, i], (2.5, 97.5))]} for i, k in enumerate(KEYS)}


out = {"protocol": "reports/models/pair_llm_protocol.md", "pairs": len(te), "tiles": len(ut), "in_band": int(band[te].sum()), "results": res, "ranges": {n: {k: [round(float(v), 5) for v in np.percentile(draws[n][:, i], (2.5, 97.5))] for i, k in enumerate(KEYS)} for n in VARIANTS},
       "against_today": {n: versus(n, "today") for n in VARIANTS if n != "today"},
       "against_cheap_control": {n: versus(n, "cheap: fields and rivals") for n in VARIANTS if n not in ("today", "stacker alone", "cheap: fields", "cheap: fields and rivals")}}
(ROOT / (a.out or "reports/models/pair_llm.json")).write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps({"today": out["against_today"], "cheap": out["against_cheap_control"]}, indent=1))
