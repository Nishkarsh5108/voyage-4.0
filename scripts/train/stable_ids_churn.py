"""How many hotel IDs change between two builds: carried-over IDs (canon/stable_ids.py) against the IDs Canon uses today.

Records  web/static/data/landing.json: Dubai's 5,187 open lodging records (Overture, OpenStreetMap, Wikidata, Wikivoyage) and the hotel Canon put
         each one in. Real names and pins. The trained pair model is not in the repository (data/ is not committed), so the runs below use a
         STAND-IN: a small LightGBM fitted to Canon's own published Dubai decisions on canon/scale.py's features, with the merge rules of
         canon/scale.py (`veto`) applied as in the site build. How closely it reproduces Canon's hotels is reported next to the results.
Runs     run 1 is a build; run 2 is a rebuild after one of these changes, each repeated over 5 seeds:
           same records, another order       supplier files arrive in another order; nothing else changes
           refresh 1 % / 5 % / 10 %          that share of codes arrives (real records held out of run 1), that share leaves, and that share is
                                             edited (name rewritten the way feeds do it, or pin moved about 60 m). SIMULATED changes on real records
           model retrained                   the stand-in is fitted again on a bootstrap sample; same records
ID schemes  carried over (canon/stable_ids.py), union-find root (what HotelIndex.cluster returns today), smallest code of the hotel.
Scale    carry-over timed at the world run's size (3,876,097 codes, 3,661,008 hotels, reports/models/scale.json) on SYNTHETIC group labels.

Usage : python scripts/train/stable_ids_churn.py [--out reports/models/stable_ids.json] [--no-scale]
"""
import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd
import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.scale import FEATURES, NORMALISE_SQL, HotelIndex, veto  # noqa: E402
from canon.stable_ids import carry_over, churn, first_run  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=str(ROOT / "reports/models/stable_ids.json"))
ap.add_argument("--seeds", type=int, default=5)
ap.add_argument("--no-scale", action="store_true")
a = ap.parse_args()
T0 = time.time()

L = json.loads((ROOT / "web/static/data/landing.json").read_text(encoding="utf-8"))
SRC = L["sources"]
D = pd.DataFrame({"name": L["name"], "lat": L["lat"], "lon": L["lon"], "src": L["src"], "canon": L["cl"]})
D["key"] = [f"{SRC[s]}:{i:05d}" for i, s in enumerate(D["src"])]        # landing.json carries no supplier codes; the position stands in for one
con = duckdb.connect()
con.register("d", D[["name"]])
D["nn"] = con.execute(f"SELECT {NORMALISE_SQL.format(c='name')} FROM d").df().iloc[:, 0].to_numpy()
COLS = [i for i, f in enumerate(FEATURES) if f != "same_source"]
PARAMS = dict(objective="binary", learning_rate=0.08, num_leaves=31, min_data_in_leaf=20, verbose=-1, num_threads=4, deterministic=True, force_row_wise=True)

# a simulated feed edit, the same rewrite scripts/train/scale_benchmark.py uses for simulated suppliers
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


def pairs(R):
    I = HotelIndex(R["nn"].to_numpy(), R["lat"].to_numpy(float), R["lon"].to_numpy(float), R["src"].to_numpy(np.int16))
    C = I.candidates()
    return I, C, I.features(C)


def fit(R, seed=0, bootstrap=False):
    """The stand-in: learns which candidate pairs Canon put in one hotel."""
    I, C, F = pairs(R)
    y = (R["canon"].to_numpy()[C["a"]] == R["canon"].to_numpy()[C["b"]]).astype(int)
    ix = np.arange(len(y)) if not bootstrap else np.sort(np.random.default_rng(seed).integers(0, len(y), len(y)))
    return lgb.train({**PARAMS, "seed": seed}, lgb.Dataset(F[ix][:, COLS], y[ix]), 200)


def build(R, model):
    """One build: candidates, stand-in scores, merge rules, union-find. Returns union-find roots (as today) per record."""
    I, C, F = pairs(R)
    p = model.predict(F[:, COLS], num_threads=4)
    nn = R["nn"].to_numpy()
    held = np.array([bool(veto(nn[x], nn[y])) if q >= 0.5 else False for x, y, q in zip(C["a"], C["b"], p)])
    root, _ = I.cluster(C, np.where(held, 0.0, p), 0.5)
    return root


def schemes(R, root):
    """The three ID schemes for one build, as key -> id tables."""
    keys = R["key"].to_numpy()
    tab = pd.DataFrame({"key": keys, "root": root})
    tab["smallest"] = tab.groupby("root")["key"].transform("min")
    return tab


def compare(R1, b1, R2, b2, reg1, run):
    reg2, ev, counts = carry_over(reg1, R2["key"].to_numpy(), b2["root"].to_numpy(), run)
    out = {"carried over": churn(reg1.records, reg2.records),
           "union-find root (today)": churn(b1.rename(columns={"root": "hotel_id"}), b2.rename(columns={"root": "hotel_id"})),
           "smallest code": churn(b1.rename(columns={"smallest": "hotel_id"}), b2.rename(columns={"smallest": "hotel_id"}))}
    # how many codes listed in both runs sit in a hotel whose codes changed at all (no scheme can keep every one of these on the old ID)
    m = b1[["key", "root"]].merge(b2[["key", "root"]], on="key", suffixes=("1", "2"))
    s1 = b1.groupby("root")["key"].apply(frozenset)
    s2 = set(b2.groupby("root")["key"].apply(frozenset))
    moved = ~m["root1"].map(lambda r: s1[r] in s2)
    return out, {k: v for k, v in counts.items() if k.startswith("ids_") or k.startswith("records")}, float(moved.mean())


RES = {"what": "hotel ID churn between two builds; real Dubai open records, stand-in pair model, simulated refresh changes",
       "records": {"total": len(D), "by_source": {SRC[s]: int(n) for s, n in D["src"].value_counts().sort_index().items()}, "canon_hotels": int(D["canon"].nunique())},
       "machine": {"cpu": platform.processor() or platform.machine(), "cpu_threads": os.cpu_count(), "python": platform.python_version()}}

# ---------------------------------------------------------------- the stand-in and how close it is to Canon's own hotels
model = fit(D)
root = build(D, model)
cp = pd.factorize(root)[0]
I, C, _ = pairs(D)
same_canon = D["canon"].to_numpy()[C["a"]] == D["canon"].to_numpy()[C["b"]]
same_ours = cp[C["a"]] == cp[C["b"]]
RES["stand_in"] = {"what": "LightGBM fitted to Canon's published Dubai hotels (landing.json `cl`) on canon/scale.py's 21 pair features; canon/scale.py's veto applied",
                   "candidate_pairs": int(len(same_canon)), "hotels": int(len(set(cp))),
                   "pairs_joined_by_canon_also_joined": float(same_ours[same_canon].mean()),
                   "pairs_joined_by_stand_in_also_joined_by_canon": float(same_canon[same_ours].mean()) if same_ours.any() else None}
print("stand-in", RES["stand_in"], flush=True)

SC = RES["scenarios"] = {}


def summarise(rows):
    """Mean and range over seeds of every number."""
    keys = rows[0].keys()
    out = {}
    for k in keys:
        if isinstance(rows[0][k], dict):
            out[k] = summarise([r[k] for r in rows])
        else:
            v = np.array([r[k] for r in rows], dtype=float)
            out[k] = {"mean": float(v.mean()), "min": float(v.min()), "max": float(v.max())}
    return out


# ---------------------------------------------------------------- same records, another order
rows = []
for seed in range(a.seeds):
    perm = np.random.default_rng(100 + seed).permutation(len(D))
    R1 = D.iloc[np.sort(perm)].reset_index(drop=True)
    R2 = D.iloc[perm].reset_index(drop=True)
    b1, b2 = schemes(R1, build(R1, model)), schemes(R2, build(R2, model))
    reg1 = first_run(R1["key"].to_numpy(), b1["root"].to_numpy(), "run1")
    out, counts, moved = compare(R1, b1, R2, b2, reg1, "run2")
    rows.append({**out, "events": counts, "codes_in_hotels_whose_codes_changed": {"share": moved}})
SC["same records, another order"] = summarise(rows)
print("order", {k: v["records_changed_share"]["mean"] for k, v in SC["same records, another order"].items() if "records_changed_share" in v}, flush=True)

# ---------------------------------------------------------------- simulated refresh on real records
rng0 = np.random.default_rng(7)
later = np.zeros(len(D), dtype=bool)
later[rng0.choice(len(D), int(0.10 * len(D)), replace=False)] = True     # real records that are only listed from run 2 on
for rate in (0.01, 0.05, 0.10):
    rows = []
    for seed in range(a.seeds):
        g = np.random.default_rng(1000 * int(rate * 100) + seed)
        base = np.flatnonzero(~later)
        R1 = D.iloc[base].reset_index(drop=True)
        n = len(R1)
        leave = g.choice(n, int(rate * n), replace=False)
        stay = np.setdiff1d(np.arange(n), leave)
        R2 = R1.iloc[stay].copy()
        edit = g.choice(len(R2), int(rate * n), replace=False)
        r = g.random((len(edit), 7))
        name_edit = r[:, 6] < 0.5
        nn = R2["nn"].to_numpy().copy()
        la, lo = R2["lat"].to_numpy(float).copy(), R2["lon"].to_numpy(float).copy()
        for k, e in enumerate(edit):
            if name_edit[k]:
                nn[e] = rewrite(nn[e], r[k])
            else:
                la[e] += g.normal() * 60 / 111195
                lo[e] += g.normal() * 60 / 111195 / np.cos(np.radians(la[e]))
        R2["nn"], R2["lat"], R2["lon"] = nn, la, lo
        arrive = D.iloc[g.choice(np.flatnonzero(later), min(int(rate * n), int(later.sum())), replace=False)]
        R2 = pd.concat([R2, arrive]).sort_values("key", kind="stable").reset_index(drop=True)
        b1, b2 = schemes(R1, build(R1, model)), schemes(R2, build(R2, model))
        reg1 = first_run(R1["key"].to_numpy(), b1["root"].to_numpy(), "run1")
        out, counts, moved = compare(R1, b1, R2, b2, reg1, "run2")
        rows.append({**out, "events": counts, "codes_in_hotels_whose_codes_changed": {"share": moved},
                     "changes": {"arrived": len(arrive), "left": len(leave), "names_rewritten": int(name_edit.sum()), "pins_moved": int((~name_edit).sum()), "run1_codes": n}})
    SC[f"refresh {int(rate * 100)} %"] = summarise(rows)
    print(f"refresh {rate}", {k: v["records_changed_share"]["mean"] for k, v in SC[f"refresh {int(rate * 100)} %"].items() if "records_changed_share" in v}, flush=True)

# ---------------------------------------------------------------- the model is retrained, nothing else changes
rows = []
for seed in range(a.seeds):
    m2 = fit(D, seed=seed + 1, bootstrap=True)
    b1, b2 = schemes(D, build(D, model)), schemes(D, build(D, m2))
    reg1 = first_run(D["key"].to_numpy(), b1["root"].to_numpy(), "run1")
    out, counts, moved = compare(D, b1, D, b2, reg1, "run2")
    rows.append({**out, "events": counts, "codes_in_hotels_whose_codes_changed": {"share": moved}})
SC["model retrained"] = summarise(rows)
print("retrained", {k: v["records_changed_share"]["mean"] for k, v in SC["model retrained"].items() if "records_changed_share" in v}, flush=True)

# ---------------------------------------------------------------- the step at world size, synthetic labels
if not a.no_scale:
    S = json.loads((ROOT / "reports/models/scale.json").read_text(encoding="utf-8"))
    n, hotels = S["records"]["total"], S["end_to_end"]["canonical_hotels"]
    g = np.random.default_rng(0)
    lab = np.arange(n)
    joiners = g.choice(n, n - hotels, replace=False)                      # codes that join another hotel, so that n codes make `hotels` hotels
    rest = np.setdiff1d(np.arange(n), joiners)
    lab[joiners] = g.choice(rest, len(joiners))
    keys = np.array([f"s{i % 7}:{i:08d}" for i in range(n)], dtype=object)
    proc = psutil.Process()
    t = time.perf_counter()
    reg1 = first_run(keys, lab, "run1")
    t_first = time.perf_counter() - t
    # a 5 % refresh: 5 % of codes leave, 5 % arrive (half join a hotel), 1 % of hotels split or merge
    leave = g.random(n) < 0.05
    k2, l2 = keys[~leave], lab[~leave].copy()
    flip = g.choice(len(l2), int(0.01 * len(l2)), replace=False)
    l2[flip] = g.choice(l2, len(flip))
    m = int(0.05 * n)
    new_keys = np.array([f"s9:{i:08d}" for i in range(m)], dtype=object)
    new_lab = np.where(g.random(m) < 0.5, g.choice(l2, m), n + np.arange(m))
    t = time.perf_counter()
    reg2, ev, counts = carry_over(reg1, np.concatenate([k2, new_keys]), np.concatenate([l2, new_lab]), "run2")
    t_carry = time.perf_counter() - t
    RES["world_size_timing"] = {"what": "SYNTHETIC group labels at the size of the world run; times on this machine, one Python process",
                                "codes": n, "hotels": hotels, "first_build_ids_s": t_first, "carry_over_after_5pct_refresh_s": t_carry,
                                "rss_gb": proc.memory_info().rss / 2**30, "events": {k: v for k, v in counts.items() if k.startswith("ids_")},
                                "world_build_s_for_comparison": next(r["total_s"] for r in S["speed"] if r["records"] == n and r["threads"] == 4)}
    print("world size", RES["world_size_timing"], flush=True)

RES["seconds_total"] = time.time() - T0
Path(a.out).write_text(json.dumps(RES, indent=1), encoding="utf-8")
print("written", a.out, f"{time.time() - T0:.0f}s")
