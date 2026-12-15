"""Worldwide hotel matching: quality on unseen regions, and speed from 100 k records to more than 10 million.

Data    every lodging record of Overture Places and every named lodging object of OpenStreetMap (scripts/download/global_lodging.py).
Truth   weak but independent of names: an Overture and an OpenStreetMap record within 5 km are the same hotel when they share a phone
        number or web address that exactly one record on each side carries around there. (One owner's phone on five separate flats is
        not evidence, so keys used twice on either side are ignored.) A pair is different when both carry keys and none agree, or when
        one of them has its one-to-one partner elsewhere. The model never sees phones or web addresses.
Split   by 5-degree tiles of the world (60 % train, 15 % threshold, 25 % test); no tile is in two parts.
Speed   whole 1-degree tiles are added until the size is reached, so small runs are as crowded as the full one. Beyond the real records,
        extra suppliers are SIMULATED by rewriting real names and moving the pin; those sizes are reported separately.

Usage : python scale_benchmark.py --data data/raw/global --out reports/models/scale
"""
import argparse
import hashlib
import json
import os
import platform
import re
import sys
import time
from pathlib import Path

import duckdb
import lightgbm as lgb
import numba
import numpy as np
import pandas as pd
import psutil
from rapidfuzz import fuzz
from rapidfuzz.distance import JaroWinkler
from rapidfuzz.process import cpdist
from sklearn.metrics import average_precision_score

if (Path(__file__).resolve().parents[0] / "canon").exists():
    sys.path.insert(0, str(Path(__file__).resolve().parents[0]))
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from canon.scale import FEATURES, NORMALISE_SQL, HotelIndex, _dist  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="data/raw/global")
ap.add_argument("--out", default="reports/models/scale")
ap.add_argument("--max-sim", type=float, default=12e6, help="largest simulated size")
ap.add_argument("--e5", type=int, default=40_000, help="labelled test pairs for the embedding baseline, 0 to skip")
ap.add_argument("--limit", type=int, default=0, help="smoke test: keep only this many records")
a = ap.parse_args()
OUT = Path(a.out)
OUT.mkdir(parents=True, exist_ok=True)
PROC = psutil.Process()
RES = {"machine": {"cpu_threads": os.cpu_count(), "numba_threads": numba.get_num_threads(), "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
                   "cpu": platform.processor(), "python": platform.python_version()}}
try:
    RES["machine"]["cpu"] = re.search(r"model name\s*:\s*(.+)", Path("/proc/cpuinfo").read_text()).group(1)
except Exception:
    pass
T0 = time.time()


def log(*x):
    print(f"[{time.time() - T0:7.0f}s {PROC.memory_info().rss / 2**30:5.1f} GB]", *x, flush=True)


def save():
    (OUT / "scale.json").write_text(json.dumps(RES, indent=1, default=float), encoding="utf-8")


# ====================================================================== records
con = duckdb.connect()
N = NORMALISE_SQL.format
PH = "regexp_replace(string_split({c}, ';')[1], '\\D', '', 'g')"
con.execute(f"""CREATE TABLE r AS
WITH u AS (
  SELECT 0::SMALLINT AS source, src_id, name, {N(c='name')} AS nn, lat, lon, postcode, country, {PH.format(c='phone_raw')} AS ph, lower(website) AS web
  FROM '{a.data}/overture_lodging.parquet'
  UNION ALL
  SELECT 1::SMALLINT, o, name, {N(c='name')}, lat::DOUBLE, lon::DOUBLE, post, NULL, {PH.format(c='coalesce(phone, cphone)')}, lower(coalesce(web, cweb))
  FROM '{a.data}/osm_lodging.parquet')
SELECT *, CASE WHEN length(ph) >= 8 THEN right(ph, 8) END AS phone8,
       nullif(rtrim(regexp_extract(web, '^(?:https?://)?(?:www\\.)?([^?#]+)', 1), '/'), '') AS url,
       nullif(regexp_extract(web, '^(?:https?://)?(?:www\\.)?([^/?#:]+)', 1), '') AS domain,
       upper(regexp_replace(coalesce(postcode, ''), '\\W', '', 'g')) AS post
FROM u WHERE length(nn) > 0 AND lat BETWEEN -85 AND 85 AND lon BETWEEN -180 AND 180
ORDER BY source, src_id""")
D = con.execute("SELECT source, src_id, name, nn, lat, lon, country, phone8, url, domain, CASE WHEN post = '' THEN 0::UBIGINT ELSE hash(post) END AS post FROM r").df()
if a.limit:
    D = D.iloc[np.sort(np.random.default_rng(0).choice(len(D), min(a.limit, len(D)), replace=False))].reset_index(drop=True)
D["post"] = D["post"].astype(np.uint64)
RES["records"] = {"overture": int((D.source == 0).sum()), "osm": int((D.source == 1).sum()), "total": len(D), "countries": int(D.country.nunique()),
                  "with_phone": float(D.phone8.notna().mean()), "with_url": float(D.url.notna().mean())}
log("records", RES["records"])
save()

lat, lon = D.lat.to_numpy(float), D.lon.to_numpy(float)
t1 = (np.floor(lat + 90) * 360 + np.floor(lon + 180)).astype(np.int64)
t5 = (np.floor((lat + 90) / 5) * 72 + np.floor((lon + 180) / 5)).astype(np.int64)
part_of = {t: int(hashlib.md5(str(t).encode()).hexdigest()[:8], 16) % 100 for t in np.unique(t5)}
h = np.array([part_of[t] for t in t5])
part = np.where(h < 60, 0, np.where(h < 75, 1, 2)).astype(np.int8)


SRC = D.source.to_numpy()


def key_codes(col):
    """(code, one): integer code of a key (0 = none), and the same code only where one Overture and one OSM record of a 0.2-degree tile carry it."""
    code = pd.factorize(D[col])[0].astype(np.int64) + 1
    t02 = (np.floor((lat + 90) * 5) * 1800 + np.floor((lon + 180) * 5)).astype(np.int64)
    g = pd.DataFrame({"t": t02, "c": code, "o": SRC == 0, "m": SRC == 1}).groupby(["t", "c"])
    one = (code > 0) & (g["o"].transform("sum").to_numpy() == 1) & (g["m"].transform("sum").to_numpy() == 1)
    return code, np.where(one, code, 0)


ph, ph1 = key_codes("phone8")
url, url1 = key_codes("url")
dom = pd.factorize(D["domain"])[0] + 1


def truth_pairs():
    """Every one-to-one key pair within 5 km, whether or not blocking found it."""
    con.register("k", pd.DataFrame({"i": np.arange(len(D), dtype=np.int32), "s": SRC, "ph": ph1, "url": url1, "lat": lat, "lon": lon}))
    q = " UNION ".join(f"SELECT least(x.i, y.i) AS a, greatest(x.i, y.i) AS b FROM k x JOIN k y ON x.{c} = y.{c} AND x.s = 0 AND y.s = 1 AND x.{c} > 0 "
                       f"AND abs(x.lat - y.lat) < 0.05 AND 111195 * sqrt(pow((x.lon - y.lon) * cos(radians(x.lat)), 2) + pow(x.lat - y.lat, 2)) <= 5000"
                       for c in ("ph", "url"))
    return con.execute(q).df()


def labels(A, B, d, TP):
    """1 one-to-one key pair, 0 different, -1 no evidence. Only pairs of different sources are labelled."""
    cross = SRC[A] != SRC[B]
    key = A.astype(np.int64) * len(D) + B
    same = np.isin(key, TP.a.to_numpy(np.int64) * len(D) + TP.b.to_numpy(np.int64))
    any_eq = ((ph[A] > 0) & (ph[A] == ph[B])) | ((dom[A] > 0) & (dom[A] == dom[B]))
    has = np.zeros(len(D), dtype=bool)
    has[TP.a], has[TP.b] = True, True
    both_differ = (ph[A] > 0) & (ph[B] > 0) & (ph[A] != ph[B]) & (dom[A] > 0) & (dom[B] > 0) & (dom[A] != dom[B])
    other = (has[A] | has[B]) & (((ph[A] > 0) & (ph[B] > 0)) | ((dom[A] > 0) & (dom[B] > 0)))
    return np.where(cross & same, 1, np.where(cross & ~any_eq & (both_differ | other), 0, -1)).astype(np.int8)


# a simulated supplier: every record again, name rewritten the way feeds do it, pin moved (60 m, 2 % of them 2 km)
ABB = {"hotel": "htl", "apartments": "apts", "apartment": "apt", "residence": "res", "saint": "st", "international": "intl", "and": "", "the": "", "guest": "gst",
       "resort": "rst", "beach": "bch", "centre": "ctr", "center": "ctr", "street": "st"}


def rewrite(x, r):
    w = x.split()
    if r[0] < .35:
        w = [ABB.get(z, z) for z in w]
    if r[1] < .25 and len(w) > 2:
        w.pop(int(r[2] * len(w)))
    if r[3] < .20:
        k = int(r[2] * len(w)) % len(w)
        if len(w[k]) > 4:
            j = 1 + int(r[4] * (len(w[k]) - 2))
            w[k] = w[k][:j] + w[k][j + 1:]
    if r[5] < .15:
        w = w[::-1]
    return " ".join(z for z in w if z) or x


def simulate(seed):
    g = np.random.default_rng(seed)
    R = g.random((len(D), 6))
    nm = np.array([rewrite(x, r) for x, r in zip(D.nn.to_numpy(), R)], dtype=object)
    far = g.random(len(D)) < .02
    sd = np.where(far, 2000.0, 60.0)
    return nm, np.clip(lat + g.normal(size=len(D)) * sd / 111195, -85, 85), np.clip(lon + g.normal(size=len(D)) * sd / 111195 / np.cos(np.radians(lat)), -180, 180)


# ====================================================================== quality
log("index")
I = HotelIndex(D.nn.to_numpy(), lat, lon, D.source.to_numpy(), D.post.to_numpy())
C = I.candidates()
F = I.features(C)
A, B = C["a"], C["b"]
log(f"{len(A):,} candidate pairs")
TP = truth_pairs()
y = labels(A, B, F[:, 0], TP)
amb = (y == 0) & (I.name_h[A] == I.name_h[B]) & (F[:, 0] < 50)  # same name on the same spot but different phones: the label is the likelier error
same_part = part[A] == part[B]
# in training only, set aside same-name pairs with different keys up to 300 m: more often a second phone line than a second hotel
amb_tr = amb | ((y == 0) & (I.name_h[A] == I.name_h[B]) & (F[:, 0] < 300))
tr = np.flatnonzero((y >= 0) & ~amb_tr & same_part & (part[A] == 0))
ca = np.flatnonzero((y >= 0) & ~amb & same_part & (part[A] == 1))
te = np.flatnonzero((y >= 0) & ~amb & same_part & (part[A] == 2))
rng = np.random.default_rng(0)
if len(tr) > 3_000_000:
    tr = np.sort(rng.choice(tr, 3_000_000, replace=False))
log("labelled pairs: train", len(tr), "threshold", len(ca), "test", len(te), "| set aside as ambiguous", int(amb.sum()))
PARAMS = dict(objective="binary", learning_rate=0.06, num_leaves=63, min_data_in_leaf=200, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1,
              verbose=-1, seed=7, num_threads=os.cpu_count(), deterministic=True, force_row_wise=True)


def fit(cols, Xe=None, ye=None):
    X, t = F[tr][:, cols], y[tr]
    if Xe is not None:
        X, t = np.vstack([X, Xe[:, cols]]), np.concatenate([t, ye])
    return lgb.train(PARAMS, lgb.Dataset(X, t, feature_name=[FEATURES[c] for c in cols]), 1500,
                     valid_sets=[lgb.Dataset(F[ca][:, cols], y[ca])], callbacks=[lgb.early_stopping(60, verbose=False)])


def predict(model, X, cols, chunk=2_000_000):
    out = np.empty(len(X), dtype=np.float32)
    for s in range(0, len(X), chunk):
        out[s:s + chunk] = model.predict(X[s:s + chunk][:, cols], num_threads=numba.get_num_threads())
    return out


def supplier_copies():
    """Training pairs from a simulated supplier over the train tiles. A copy keeps the labels of its original, so only names and pins change."""
    nm, la, lo = simulate(99)
    ids = np.unique(np.concatenate([A[tr], B[tr]]))
    ids = ids[part[ids] == 0]
    o = np.concatenate([np.arange(len(D)), ids])
    J = HotelIndex(np.concatenate([D.nn.to_numpy(), nm[ids]]), np.concatenate([lat, la[ids]]), np.concatenate([lon, lo[ids]]),
                   np.concatenate([SRC, np.full(len(ids), 9, dtype=np.int16)]), np.concatenate([D.post.to_numpy(), np.zeros(len(ids), dtype=np.uint64)]))
    c = J.candidates(queries=np.arange(len(D), len(o), dtype=np.int32))
    G = J.features(c)
    oa, ob = o[c["a"]], o[c["b"]]
    key = np.minimum(oa, ob).astype(np.int64) * len(D) + np.maximum(oa, ob)
    known = A[tr].astype(np.int64) * len(D) + B[tr]
    so = np.argsort(known)
    pos = np.clip(np.searchsorted(known[so], key), 0, len(known) - 1)
    lab = np.where(oa == ob, 1, np.where(known[so][pos] == key, y[tr][so][pos], -1))
    k = np.flatnonzero(lab >= 0)
    own = k[oa[k] == ob[k]]
    rest = k[oa[k] != ob[k]]
    share = y[tr].mean()  # keep the real share of positives: copies of the same record are easy and would inflate it
    want = int(max(share * len(rest) - lab[rest].sum(), 0) / (1 - share))
    own = rng.choice(own, min(len(own), want), replace=False)
    k = np.sort(np.concatenate([own, rest]))
    return G[k], lab[k].astype(np.int8)


allc = [i for i, f in enumerate(FEATURES) if f != "same_source"]  # labels exist for cross-source pairs only
M0 = fit(allc)
Xe, ye = supplier_copies()
log("simulated-supplier training pairs", len(ye), "positive share", round(float(ye.mean()), 3))
M1 = fit(allc, Xe, ye)
ll = {}
for nme, m in (("real pairs only", M0), ("with simulated supplier copies", M1)):
    ll[nme] = float(average_precision_score(y[ca], predict(m, F[ca], allc)))
RES["model_choice_on_threshold_tiles"] = ll
M = M1 if ll["with simulated supplier copies"] >= ll["real pairs only"] - 0.001 else M0  # robustness to feed noise is worth a tie
log("model choice", ll, "->", "copies" if M is M1 else "real only")
M.save_model(str(OUT / "pair_model.lgb"))
p = predict(M, F, allc)


def threshold(score, target):
    """Lowest score at which the threshold tiles reach the target precision."""
    o = np.argsort(-score, kind="stable")
    yy = y[ca][o]
    prec = np.cumsum(yy) / np.arange(1, len(yy) + 1)
    ok = np.flatnonzero(prec >= target)
    return float(score[o[ok[-1]]]) if len(ok) else float("inf")


def at(score_te, t):
    s = score_te >= t
    tp = int((s & (y[te] == 1)).sum())
    return {"threshold": t, "precision": tp / max(int(s.sum()), 1), "recall": tp / max(int((y[te] == 1).sum()), 1), "accepted": int(s.sum())}


def report(name, score_ca, score_te):
    r = {"average_precision": float(average_precision_score(y[te], score_te))}
    for tg in (0.95, 0.98, 0.99):
        r[f"at_{int(tg * 100)}"] = at(score_te, threshold(score_ca, tg))
    Q[name] = r
    log(name, {k: (round(v, 4) if isinstance(v, float) else {q: round(w, 4) for q, w in v.items()}) for k, v in r.items()})


Q = RES["quality"] = {}
RES["labels"] = {"train": len(tr), "threshold": len(ca), "test": len(te), "test_positive_share": float(y[te].mean()), "ambiguous_set_aside": int(amb.sum())}
report("ours", p[ca], p[te])
report("ours, real training pairs only", predict(M0, F[ca], allc), predict(M0, F[te], allc))
# how much the neighbourhood weighting and the unmatched-word features are worth
drop = {"tok_unmatched_min", "tok_unmatched_max", "tok_unmatched_top_min", "tok_unmatched_top_max", "tok_matched_weight", "tok_matched_top"}
c2 = [i for i in allc if FEATURES[i] not in drop]
m2 = fit(c2, *((Xe, ye) if M is M1 else (None, None)))
report("ours, without the unmatched-word evidence", m2.predict(F[ca][:, c2]), m2.predict(F[te][:, c2]))
nn = D.nn.to_numpy()
keep = np.concatenate([ca, te])
for nme, sc in (("fuzzy token set, distance-damped", fuzz.token_set_ratio), ("fuzzy ratio, distance-damped", fuzz.ratio), ("Jaro-Winkler, distance-damped", JaroWinkler.normalized_similarity)):
    s = cpdist(nn[A[keep]], nn[B[keep]], scorer=sc, workers=-1, dtype=np.float32)
    s = s / (100.0 if s.max() > 1.5 else 1.0) * np.exp(-F[keep, 0] / 1000)
    report(nme, s[:len(ca)], s[len(ca):])
ex = ((I.name_h[A] == I.name_h[B]) & (F[:, 0] <= 200)).astype(np.float32)
tp = int((ex[te] * (y[te] == 1)).sum())
Q["exact name within 200 m"] = {"precision": tp / max(int(ex[te].sum()), 1), "recall": tp / max(int((y[te] == 1).sum()), 1)}
save()

# recall counted against every key pair, including the ones blocking never proposed
TP = TP[(part[TP.a] == 2) & (part[TP.b] == 2)]
pk = A.astype(np.int64) * len(D) + B
tk = TP.a.to_numpy(np.int64) * len(D) + TP.b.to_numpy(np.int64)
found = np.isin(tk, pk)
T99 = Q["ours"]["at_99"]["threshold"]
T95 = Q["ours"]["at_95"]["threshold"]
cl, refused = I.cluster(C, p, T99)
cl95, _ = I.cluster(C, p, T95)
td = np.array([_dist(lat[i], lon[i], lat[j], lon[j]) for i, j in zip(TP.a, TP.b)])
near = td <= I.radius
lab0 = te[y[te] == 0]
RES["end_to_end"] = {
    "truth_pairs": len(tk), "blocking_recall": float(found.mean()), "truth_within_1km_share": float(near.mean()), "blocking_recall_within_1km": float(found[near].mean()),
    "pairs_per_record": len(A) / len(D), "pairs_looked_at_per_record": C["looked_at"] / len(D),
    "cluster_recall_at_99": float((cl[TP.a] == cl[TP.b]).mean()), "cluster_recall_at_95": float((cl95[TP.a] == cl95[TP.b]).mean()),
    "labelled_different_pairs_in_one_cluster": float((cl[A[lab0]] == cl[B[lab0]]).mean()), "canonical_hotels": int(len(np.unique(cl))),
    "records_merged_share": float(1 - len(np.unique(cl)) / len(D)), "refused_too_spread": int(refused),
    "band_between_95_and_99_share_of_pairs": float(((p >= T95) & (p < T99)).mean())}
log("end to end", RES["end_to_end"])
RES["importance"] = dict(sorted(zip([FEATURES[i] for i in allc], (M.feature_importance("gain") / M.feature_importance("gain").sum()).round(4).tolist()), key=lambda z: -z[1]))
# examples of the model's mistakes against the labels, public data only
bad = te[(p[te] >= T99) & (y[te] == 0)]
bad = bad[np.argsort(-p[bad])][:400]
miss = te[(p[te] < T95) & (y[te] == 1)]
miss = miss[rng.permutation(len(miss))[:400]]
pd.concat([pd.DataFrame({"kind": k, "name_a": D.name.to_numpy()[A[i]], "name_b": D.name.to_numpy()[B[i]], "dist_m": F[i, 0].round(), "p": p[i]})
           for k, i in (("accepted, keys disagree", bad), ("missed, keys agree", miss))]).to_csv(OUT / "errors.csv", index=False)
save()

# off-the-shelf embedding model on a sample of the same test pairs
if a.e5:
    try:
        import torch
        from transformers import AutoModel, AutoTokenizer
        tk_, m_ = AutoTokenizer.from_pretrained("intfloat/multilingual-e5-small"), AutoModel.from_pretrained("intfloat/multilingual-e5-small").eval()
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        m_.to(dev)
        half = a.e5 // 2
        sc_, st_ = np.sort(rng.choice(ca, min(half, len(ca)), replace=False)), np.sort(rng.choice(te, min(half, len(te)), replace=False))
        ids = np.unique(np.concatenate([A[sc_], B[sc_], A[st_], B[st_]]))
        E, t = [], time.time()
        raw = D.name.to_numpy()[ids]
        with torch.inference_mode():
            for s in range(0, len(ids), 256):
                b = tk_(["query: " + x for x in raw[s:s + 256]], padding=True, truncation=True, max_length=40, return_tensors="pt").to(dev)
                o, mask = m_(**b).last_hidden_state, b["attention_mask"][..., None]
                E.append(torch.nn.functional.normalize((o * mask).sum(1) / mask.sum(1), dim=1).cpu().numpy())
        E = np.vstack(E)
        sec = time.time() - t
        cos = lambda ix: (E[np.searchsorted(ids, A[ix])] * E[np.searchsorted(ids, B[ix])]).sum(1) * np.exp(-F[ix, 0] / 1000)  # noqa: E731
        yc, yt = y[sc_], y[st_]
        res = {"sample_pairs": len(st_), "device": dev, "names_per_second": len(ids) / sec}
        for nme, s1, s2 in (("multilingual-e5-small, distance-damped", cos(sc_), cos(st_)), ("ours on the same pairs", p[sc_], p[st_])):
            o = np.argsort(-s1, kind="stable")
            pr = np.cumsum(yc[o]) / np.arange(1, len(o) + 1)
            ok = np.flatnonzero(pr >= .99)
            t = s1[o[ok[-1]]] if len(ok) else np.inf
            acc = s2 >= t
            res[nme] = {"average_precision": float(average_precision_score(yt, s2)), "precision_at_99": float(yt[acc].mean()) if acc.any() else None,
                        "recall_at_99": float((acc & (yt == 1)).sum() / max((yt == 1).sum(), 1))}
        RES["embedding_baseline"] = res
        log("e5", res)
    except Exception as e:  # the baseline is optional; say why it is missing
        RES["embedding_baseline"] = {"error": f"{type(e).__name__}: {e}"}
        log("e5 baseline failed", RES["embedding_baseline"])
    save()

pd.DataFrame({"source": D.source, "src_id": D.src_id, "canonical": cl}).to_parquet(OUT / "clusters.parquet", index=False)
del F, p, C, A, B, pk, Xe, ye

# ====================================================================== speed
order = np.argsort(np.array([int(hashlib.md5(f"s{t}".encode()).hexdigest()[:8], 16) for t in np.unique(t1)])[np.unique(t1, return_inverse=True)[1]], kind="stable")


def run(names, la, lo, src, post, repeat=3):
    """Median stage times over `repeat` full runs; also checks that every run produced the same clusters."""
    rows, digests = [], set()
    for _ in range(repeat):
        t = [time.perf_counter()]
        ix = HotelIndex(names, la, lo, src, post)
        t.append(time.perf_counter())
        c = ix.candidates()
        t.append(time.perf_counter())
        f = ix.features(c)
        t.append(time.perf_counter())
        q = predict(M, f, allc)
        t.append(time.perf_counter())
        k, _ = ix.cluster(c, q, T99)
        t.append(time.perf_counter())
        rows.append(np.diff(t))
        digests.add(hashlib.sha256(k.tobytes()).hexdigest())
    s = np.median(rows, axis=0)
    return {"records": len(la), "pairs": len(c["a"]), "encode_s": s[0], "candidates_s": s[1], "features_s": s[2], "model_s": s[3], "cluster_s": s[4],
            "total_s": float(np.median(np.sum(rows, axis=1))), "records_per_s": len(la) / float(np.median(np.sum(rows, axis=1))),
            "rss_gb": PROC.memory_info().rss / 2**30, "same_result_every_run": len(digests) == 1}, ix


names, src, post = D.nn.to_numpy(), D.source.to_numpy(), D.post.to_numpy()
S = RES["speed"] = []
for n in [x for x in (100_000, 300_000, 1_000_000, 2_000_000) if x < len(D)] + [len(D)]:
    ix_ = np.sort(order[:n])
    r, ix = run(names[ix_], lat[ix_], lon[ix_], src[ix_], post[ix_])
    S.append({**r, "data": "real", "threads": numba.get_num_threads()})
    log(S[-1])
    save()
# a new supplier feed against the standing index
RES["incremental"] = []
for n in (1_000, 10_000, 100_000):
    if n < len(D):
        q = np.sort(rng.choice(len(D), n, replace=False)).astype(np.int32)
        ts = []
        for _ in range(3):
            t = time.perf_counter()
            c = ix.candidates(queries=q)
            predict(M, ix.features(c), allc)
            ts.append(time.perf_counter() - t)
        RES["incremental"].append({"new_records": n, "index_records": len(D), "seconds": float(np.median(ts))})
        log(RES["incremental"][-1])
del ix
# one core, for cost per million
n1 = min(1_000_000, len(D))
ix_ = np.sort(order[:n1])
k = numba.get_num_threads()
numba.set_num_threads(1)
r, _ = run(names[ix_], lat[ix_], lon[ix_], src[ix_], post[ix_], repeat=1)
S.append({**r, "data": "real", "threads": 1})
numba.set_num_threads(k)
log(S[-1])
save()

# simulated extra suppliers
parts = [(names, lat, lon, src)]
k = 1
while (k + 1) * len(D) <= a.max_sim + len(D) / 2:
    nm, la, lo = simulate(k)
    parts.append((nm, la, lo, np.full(len(D), 1 + k, dtype=np.int16)))
    k += 1
    Nn, La, Lo, Sr = (np.concatenate([q[j] for q in parts]) for j in range(4))
    try:
        r, ix = run(Nn, La, Lo, Sr, None, repeat=1)
    except MemoryError:
        log("out of memory at", len(La))
        break
    c = ix.candidates()
    cl_, _ = ix.cluster(c, predict(M, ix.features(c), allc), T99)
    base = np.arange(len(D))
    last = (k - 1) * len(D) + base
    S.append({**r, "data": f"{len(D):,} real + {k - 1} simulated suppliers", "threads": numba.get_num_threads(),
              "simulated_supplier_found_its_hotel": float((cl_[last] == cl_[base]).mean())})
    log(S[-1])
    save()
    del ix, c, cl_
RES["seconds_total"] = time.time() - T0
save()
log("done")
