"""Exports the labelled hotel pairs of the worldwide benchmark with the text of both records, for the heavier judge. CPU only, open data only.

Everything that decides a label or a split is the same code as scripts/train/scale_benchmark.py, on the same two files (output of the kernel canon-scale),
so the scores can be compared with the numbers in use: the run stops if the average precision of the model in use is not reproduced on the test tiles.
Phones and websites make the labels here and are not exported. Names are cleaned of web addresses and phone numbers before any model reads them.

Output: pairs.parquet      labelled cross-source pairs: rows a, b, label y, part (0 train, 1 threshold, 2 test), 5-degree tile, 22 features, p, collective features
        extra.parquet      unlabelled uncertain pairs of the train tiles, for distillation
        records.parquet    text of every record used by the two files above
        allpairs.parquet   every candidate pair with p (a, b, p, part)
        export.json        counts, histogram of p, checks
p is the model in use (pair_model.lgb) on threshold and test tiles; on train tiles it comes from 5 copies fitted without the pair's own tile group.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

T0 = time.time()
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "duckdb", "lightgbm", "numba", "pyarrow"], check=True)
import duckdb  # noqa: E402
import lightgbm as lgb  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import average_precision_score  # noqa: E402

from canon.scale import FEATURES, NORMALISE_SQL, HotelIndex  # noqa: E402

OUT = Path("/kaggle/working")
DATA = next(Path("/kaggle/input").rglob("overture_lodging.parquet")).parent
INFO = {}


def log(*x):
    print(f"[{time.time() - T0:6.0f}s]", *x, flush=True)


log("input", DATA, [f.name for f in DATA.iterdir()])
con = duckdb.connect()
N = NORMALISE_SQL.format
PH = "regexp_replace(string_split({c}, ';')[1], '\\D', '', 'g')"
# ---- records, labels and parts: identical to scale_benchmark.py; the extra text columns ride along
con.execute(f"""CREATE TABLE r AS
WITH u AS (
  SELECT 0::SMALLINT AS source, src_id, name, {N(c='name')} AS nn, lat, lon, postcode, country, {PH.format(c='phone_raw')} AS ph, lower(website) AS web,
         array_to_string(alt_names, ' | ') AS alt, category, street, NULL::VARCHAR AS no, addr_city AS city, brand, NULL::VARCHAR AS stars
  FROM '{DATA}/overture_lodging.parquet'
  UNION ALL
  SELECT 1::SMALLINT, o, name, {N(c='name')}, lat::DOUBLE, lon::DOUBLE, post, NULL, {PH.format(c='coalesce(phone, cphone)')}, lower(coalesce(web, cweb)),
         en, tourism, street, no, city, brand, stars
  FROM '{DATA}/osm_lodging.parquet')
SELECT *, CASE WHEN length(ph) >= 8 THEN right(ph, 8) END AS phone8,
       nullif(rtrim(regexp_extract(web, '^(?:https?://)?(?:www\\.)?([^?#]+)', 1), '/'), '') AS url,
       nullif(regexp_extract(web, '^(?:https?://)?(?:www\\.)?([^/?#:]+)', 1), '') AS domain,
       upper(regexp_replace(coalesce(postcode, ''), '\\W', '', 'g')) AS post
FROM u WHERE length(nn) > 0 AND lat BETWEEN -85 AND 85 AND lon BETWEEN -180 AND 180
ORDER BY source, src_id""")
D = con.execute("SELECT source, src_id, name, nn, lat, lon, country, phone8, url, domain, CASE WHEN post = '' THEN 0::UBIGINT ELSE hash(post) END AS post, "
                "alt, category, street, no, city, brand, stars, postcode FROM r").df()
con.execute("DROP TABLE r")
D["post"] = D["post"].astype(np.uint64)
log("records", len(D))
lat, lon = D.lat.to_numpy(float), D.lon.to_numpy(float)
t5 = (np.floor((lat + 90) / 5) * 72 + np.floor((lon + 180) / 5)).astype(np.int64)
part_of = {t: int(hashlib.md5(str(t).encode()).hexdigest()[:8], 16) % 100 for t in np.unique(t5)}
h = np.array([part_of[t] for t in t5])
part = np.where(h < 60, 0, np.where(h < 75, 1, 2)).astype(np.int8)
SRC = D.source.to_numpy()


def key_codes(col):
    code = pd.factorize(D[col])[0].astype(np.int64) + 1
    t02 = (np.floor((lat + 90) * 5) * 1800 + np.floor((lon + 180) * 5)).astype(np.int64)
    g = pd.DataFrame({"t": t02, "c": code, "o": SRC == 0, "m": SRC == 1}).groupby(["t", "c"])
    one = (code > 0) & (g["o"].transform("sum").to_numpy() == 1) & (g["m"].transform("sum").to_numpy() == 1)
    return code, np.where(one, code, 0)


ph, ph1 = key_codes("phone8")
url, url1 = key_codes("url")
dom = pd.factorize(D["domain"])[0] + 1
con.register("k", pd.DataFrame({"i": np.arange(len(D), dtype=np.int32), "s": SRC, "ph": ph1, "url": url1, "lat": lat, "lon": lon}))
TP = con.execute(" UNION ".join(
    f"SELECT least(x.i, y.i) AS a, greatest(x.i, y.i) AS b FROM k x JOIN k y ON x.{c} = y.{c} AND x.s = 0 AND y.s = 1 AND x.{c} > 0 "
    f"AND abs(x.lat - y.lat) < 0.05 AND 111195 * sqrt(pow((x.lon - y.lon) * cos(radians(x.lat)), 2) + pow(x.lat - y.lat, 2)) <= 5000" for c in ("ph", "url"))).df()
I = HotelIndex(D.nn.to_numpy(), lat, lon, SRC, D.post.to_numpy())
C = I.candidates()
F = I.features(C)
A, B = C["a"], C["b"]
log(f"{len(A):,} candidate pairs, {len(TP):,} key pairs")
key = A.astype(np.int64) * len(D) + B
same = np.isin(key, TP.a.to_numpy(np.int64) * len(D) + TP.b.to_numpy(np.int64))
any_eq = ((ph[A] > 0) & (ph[A] == ph[B])) | ((dom[A] > 0) & (dom[A] == dom[B]))
has = np.zeros(len(D), dtype=bool)
has[TP.a], has[TP.b] = True, True
both_differ = (ph[A] > 0) & (ph[B] > 0) & (ph[A] != ph[B]) & (dom[A] > 0) & (dom[B] > 0) & (dom[A] != dom[B])
other = (has[A] | has[B]) & (((ph[A] > 0) & (ph[B] > 0)) | ((dom[A] > 0) & (dom[B] > 0)))
cross = SRC[A] != SRC[B]
y = np.where(cross & same, 1, np.where(cross & ~any_eq & (both_differ | other), 0, -1)).astype(np.int8)
eq_name = I.name_h[A] == I.name_h[B]
amb = (y == 0) & eq_name & (F[:, 0] < 50)
amb_tr = amb | ((y == 0) & eq_name & (F[:, 0] < 300))
same_part = part[A] == part[B]
tr = np.flatnonzero((y >= 0) & ~amb_tr & same_part & (part[A] == 0))
ca = np.flatnonzero((y >= 0) & ~amb & same_part & (part[A] == 1))
te = np.flatnonzero((y >= 0) & ~amb & same_part & (part[A] == 2))
# ---- scores of the model in use
allc = [i for i, f in enumerate(FEATURES) if f != "same_source"]
M = lgb.Booster(model_file=str(next(DATA.rglob("pair_model.lgb"))))


def predict(m, X):
    out = np.empty(len(X), dtype=np.float32)
    for s in range(0, len(X), 2_000_000):
        out[s:s + 2_000_000] = m.predict(X[s:s + 2_000_000][:, allc], num_threads=os.cpu_count())
    return out


p = predict(M, F)
check = float(average_precision_score(y[te], p[te]))
INFO["check"] = {"average_precision_test": check, "expected": 0.9743434063375538, "labels": [len(tr), len(ca), len(te)], "expected_labels": [314574, 59913, 108462]}
log("check", INFO["check"])
assert abs(check - 0.9743434063375538) < 2e-4, "the model in use is not reproduced"
PARAMS = dict(objective="binary", learning_rate=0.06, num_leaves=63, min_data_in_leaf=200, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1,
              verbose=-1, seed=7, num_threads=os.cpu_count(), deterministic=True, force_row_wise=True)
fold = np.array([int(hashlib.md5(f"f{t}".encode()).hexdigest()[:8], 16) % 5 for t in np.unique(t5)])[np.unique(t5, return_inverse=True)[1]].astype(np.int8)
q = p.copy()
for k in range(5):
    z = tr[fold[A[tr]] != k]
    m = lgb.train(PARAMS, lgb.Dataset(F[z][:, allc], y[z]), 1500, valid_sets=[lgb.Dataset(F[ca][:, allc], y[ca])], callbacks=[lgb.early_stopping(60, verbose=False)])
    w = np.flatnonzero((part[A] == 0) & (fold[A] == k))
    q[w] = predict(m, F[w])
    log("fold", k, "trees", m.best_iteration, "train pairs", len(z), "scored", len(w))
INFO["average_precision_train_out_of_fold"] = float(average_precision_score(y[tr], q[tr]))


# ---- collective features: how strong the competing candidates of either record are. They read scores only, never labels.
def rivals(q):
    n = len(D)
    e = np.arange(len(A))
    node, peer, pair = np.concatenate([A, B]), np.concatenate([B, A]), np.concatenate([e, e])
    out = {}
    for nme, use in (("x", SRC[node] != SRC[peer]), ("s", SRC[node] == SRC[peer])):  # rivals in the other source, and in the record's own source
        nd, pr = node[use], pair[use]
        o = np.lexsort((-q[pr], nd))
        nd, pr = nd[o], pr[o]
        first = np.r_[True, nd[1:] != nd[:-1]]
        start = np.flatnonzero(first)
        rank = np.arange(len(nd)) - np.repeat(start, np.diff(np.r_[start, len(nd)]))
        b1, b2, cnt = np.zeros(n, np.float32), np.zeros(n, np.float32), np.zeros(n, np.int16)
        b1[nd[rank == 0]] = q[pr[rank == 0]]
        b2[nd[rank == 1]] = q[pr[rank == 1]]
        np.add.at(cnt, nd[q[pr] >= 0.5], 1)
        out[nme] = (b1, b2, cnt)
    res = {}
    for nme, (b1, b2, cnt) in out.items():
        own = cross if nme == "x" else ~cross
        ra = np.where(own & (b1[A] <= q), b2[A], b1[A])
        rb = np.where(own & (b1[B] <= q), b2[B], b1[B])
        res[f"rival_{nme}_max"], res[f"rival_{nme}_min"] = np.maximum(ra, rb), np.minimum(ra, rb)
        res[f"likely_{nme}_max"] = np.maximum(cnt[A], cnt[B]) - (own & (q >= 0.5))
    return pd.DataFrame(res)


G = rivals(q)


def table(ix):
    t = pd.DataFrame({"a": A[ix], "b": B[ix], "y": y[ix], "part": part[A[ix]], "fold": fold[A[ix]], "t5": t5[A[ix]].astype(np.int32), "p": q[ix]})
    for i, f in enumerate(FEATURES):
        t["f_" + f] = F[ix, i]
    return pd.concat([t, G.iloc[ix].reset_index(drop=True)], axis=1)


lab = np.sort(np.concatenate([tr, ca, te]))
P = table(lab)
P.to_parquet(OUT / "pairs.parquet", index=False)
rng = np.random.default_rng(0)
band = np.flatnonzero((part[A] == 0) & same_part & (y < 0) & (q >= 0.02) & (q <= 0.98))
INFO["unlabelled_band_pairs_train_tiles"] = len(band)
X = table(np.sort(rng.choice(band, min(700_000, len(band)), replace=False)))
X.to_parquet(OUT / "extra.parquet", index=False)
pd.DataFrame({"a": A, "b": B, "p": q, "part": np.where(same_part, part[A], -1).astype(np.int8)}).to_parquet(OUT / "allpairs.parquet", index=False)
edges = [0, .001, .01, .02, .05, .1, .3, .5, .7540075182914734, .9, .95, .9872176051139832, .999, 1.0001]
for nme, w in (("all", np.ones(len(A), bool)), ("cross_source", cross), ("same_source", ~cross)):
    INFO[f"p_histogram_{nme}"] = {"edges": edges, "pairs": np.histogram(p[w], edges)[0].tolist()}
URL = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+\.(?:com|net|org|de|fr|it|es|co\.uk|ch|at|nl|eu|info|travel|hotel)\b\S*)", re.I)
TEL = re.compile(r"\+?\d[\d\s().-]{6,}\d")


def clean(s):
    if not isinstance(s, str) or not s:
        return ""
    s = URL.sub(" ", s)
    s = TEL.sub(lambda m: " " if sum(c.isdigit() for c in m.group(0)) >= 8 else m.group(0), s)
    return re.sub(r"\s+", " ", s).strip()


ids = np.unique(np.concatenate([P.a, P.b, X.a, X.b]))
R = D.iloc[ids][["source", "name", "alt", "category", "street", "no", "city", "postcode", "country", "brand", "stars", "lat", "lon"]].copy()
before = R["name"].copy()
for c in ("name", "alt", "street"):
    R[c] = [clean(s) for s in R[c]]
INFO["names_with_web_or_phone_removed"] = int((R["name"] != before.map(lambda s: re.sub(r"\s+", " ", s).strip())).sum())
R.insert(0, "id", ids)
R.to_parquet(OUT / "records.parquet", index=False)
INFO.update(records=len(D), candidate_pairs=len(A), records_written=len(R), extra=len(X), seconds=time.time() - T0)
(OUT / "export.json").write_text(json.dumps(INFO, indent=1))
log("done", INFO)
