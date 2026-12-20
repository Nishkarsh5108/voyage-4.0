"""Does a room judge make better rooms on whole hotels? Compared by the rules of reports/models/pair_llm_protocol.md, section "Rooms".

Every version is today's small room model, with the judge's score as one more feature or without it. All rules of canon/roomgroup.py stay. A hotel is always grouped by models that never
saw it: threshold and test hotels by models of the training hotels, a training hotel by models fitted without its third. Photos and sizes are read only to check the result.

Input : data/interim/{tbo_rooms,room_pairs}.parquet, data/interim/pair_llm/room_<judge>_{0,1,2}.parquet, data/interim/room_vec_*.npy (our earlier e5 encoder, for comparison)
Output: reports/models/pair_llm_rooms.json (counts only)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_rooms_report.py --judge bge --judge qwen06 [--judge bge+qwen06] [--no-e5] [--threshold-only]
"""
import argparse
import hashlib
import json
import re
import sys
import time
from itertools import combinations
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.roomgroup import PAIR_FEATURES, HotelRooms, family_key, group  # noqa: E402
from canon.rooms import normalise  # noqa: E402
from canon.verify import FAR, MIN_COVER, MIN_SHARED, SAME, SET_MIN, check_hotel  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--judge", action="append", default=[])
ap.add_argument("--real", action="append", default=[], help="version trained on the labels of real decisions (pair_llm_rooms_evidence.py): none for today's features alone, or a judge")
ap.add_argument("--no-e5", action="store_true")
ap.add_argument("--threshold-only", action="store_true", help="while developing: threshold hotels only, the other hotels stay closed")
ap.add_argument("--ai", action="append", default=[], choices=["first", "second"], help="also compare with the AI judges; the second set once, at the very end")
ap.add_argument("--fixed", action="append", default=[], metavar="VERSION=STOP", help="stopping point fixed in the protocol instead of chosen, with the --real or --judge name, for example mmbert_real:photos=0.8")
ap.add_argument("--smoke", type=int, default=0, help="only this many labelled hotels, two threads: checks the code, the numbers mean nothing")
ap.add_argument("--out", default="reports/models/pair_llm_rooms.json")
a = ap.parse_args()
T0 = time.time()
log = lambda *x: print(f"[{time.time() - T0:5.0f}s]", *x, flush=True)  # noqa: E731
STOPS, LEAST, THREADS = (0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98), 0 if a.smoke else 20, 2 if a.smoke else 6  # the rule of room_choose.py: at least 20 checkable merges
bucket = lambda c: int(hashlib.md5(c.encode()).hexdigest()[:8], 16) % 100  # noqa: E731  split of room_truth.py
fold_of = lambda c: int(hashlib.md5(("fold" + c).encode()).hexdigest()[:8], 16) % 3  # noqa: E731  thirds of room_encoders.py
R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name", "ft", "imgs"])
P = pd.read_parquet(ROOT / "data/interim/room_pairs.parquet")
P["fold"] = P["code"].map(fold_of)
if a.smoke:
    few = np.random.default_rng(0).permutation(P["code"].unique())[:a.smoke]
    R, P = R[R["code"].isin(few)], P[P["code"].isin(few)].reset_index(drop=True)
G = {c: g for c, g in R.groupby("code", sort=True) if g["name"].nunique() > 1}
E = pd.read_parquet(ROOT / "data/interim/pair_llm/room_evidence_pairs.parquet") if a.real else None
if a.real:
    E = E[E["code"].isin(set(P["code"]))].reset_index(drop=True) if a.smoke else E
    E["fold"] = E["code"].map(fold_of)
    E["w"] = 1 / E.groupby("family_pair")["y"].transform("size")  # one vote for each pair of families, however many names it has
    E_PHOTO = E[(E["y"] == 0) | (E["kind"] == "photos")].reset_index(drop=True)  # positives proved by photos only
JUDGES = sorted({j for x in a.judge + [r.split(":")[0] for r in a.real] for j in x.split("+")} - {"e5", "none"})
LOOK: dict = {}
for j in JUDGES:
    S = [pd.read_parquet(ROOT / f"data/interim/pair_llm/room_{j}_{f}.parquet") for f in range(3)]
    assert all((s["name_a"] == S[0]["name_a"]).all() and (s["code"] == S[0]["code"]).all() for s in S)
    Z, code = np.column_stack([s["logit"] for s in S]), S[0]["code"].to_numpy()
    tr = np.array([bucket(c) < 60 for c in code])
    z = np.where(tr, Z[np.arange(len(Z)), [fold_of(c) for c in code]], Z.mean(1))
    d: dict = {}
    for c, x, w, v in zip(code, S[0]["name_a"], S[0]["name_b"], z):
        d.setdefault(c, {})[x, w] = float(v)
    LOOK[j] = d
if not a.no_e5 or any("e5" in x.split(":")[0].split("+") for x in a.judge + a.real):
    vn = {n: i for i, n in enumerate(pd.read_parquet(ROOT / "data/interim/room_vec_names.parquet")["name"])}
    V = [np.load(ROOT / f"data/interim/room_vec_{f}.npy", mmap_mode="r") for f in range(3)]


class Hotel(HotelRooms):
    """Remembers its features, so that several stopping points cost one run of the model."""

    def prepare(self, code, extra):
        self.code, self.extra, self.memo = code, extra, {}
        own = set(normalise(self.hotel or "").split())
        ids: dict = {}
        self.node = np.array([ids.setdefault(family_key(p, int(c), own), len(ids)) for p, c in zip(self.parsed, self.cap)])
        return self

    def column(self, name, x, y):
        if name == "e5":
            ix = [vn[n] for n in self.names]
            vec = [np.asarray(V[f][ix], dtype=np.float32) for f in ([fold_of(self.code)] if bucket(self.code) < 60 else range(3))]
            return np.mean([np.einsum("ij,ij->i", v[x], v[y]) for v in vec], axis=0)
        d, n = LOOK[name].get(self.code, {}), self.names
        z = np.array([d.get((n[i], n[j]) if n[i] < n[j] else (n[j], n[i]), np.nan) for i, j in zip(x, y)])
        gap = np.isnan(z)
        if gap.any() and not gap.all():  # the judge read two names of each family; they speak for the rest of it
            k = self.node[x].astype(np.int64) * len(n) + self.node[y]
            z = np.where(gap, pd.Series(z).groupby(k).transform("mean").to_numpy(), z)
        return z

    def features(self, x, y):
        x, y = np.asarray(x), np.asarray(y)
        key = (len(x), int(x.sum()), int(y.sum()))
        if key not in self.memo:
            F = self._slot_features(x, y)
            self.memo[key] = np.column_stack([F] + [self.column(e, x, y) for e in self.extra]) if self.extra else F
        return self.memo[key]


PRM = dict(objective="binary", learning_rate=0.03, num_leaves=31, min_data_in_leaf=60, feature_fraction=0.7, bagging_fraction=0.8, bagging_freq=1, lambda_l2=2.0,
           verbose=-1, seed=7, deterministic=True, force_row_wise=True, num_threads=THREADS)  # as in room_group.py


def models(extra, P):
    """Model of all training hotels, and three that each leave one third out. Same recipe as room_group.py."""
    H = {c: Hotel(G[c]["hotel"].iloc[0], sorted(G[c]["name"].unique())).prepare(c, extra) for c in sorted(P["code"].unique())}
    at = {c: {n: i for i, n in enumerate(h.names)} for c, h in H.items()}
    Q = P.assign(ia=[at[c][n] for c, n in zip(P["code"], P["name_a"])], ib=[at[c][n] for c, n in zip(P["code"], P["name_b"])]).sort_values(["code", "ia", "ib"], kind="stable").reset_index(drop=True)
    X = np.vstack([H[c].features(g["ia"], g["ib"]) for c, g in Q.groupby("code", sort=True)])
    y, s, f, w = Q["y"].to_numpy(), Q["split"].to_numpy(), Q["fold"].to_numpy(), Q["w"].to_numpy() if "w" in Q else np.ones(len(Q))
    va, names = s == "val", PAIR_FEATURES + extra

    def fit(tr):
        return lgb.train(PRM, lgb.Dataset(X[tr], y[tr], weight=w[tr], feature_name=names), 2000, valid_sets=[lgb.Dataset(X[va], y[va], weight=w[va])], callbacks=[lgb.early_stopping(80, verbose=False)])
    full = fit(s == "train")
    r = {"pair_average_precision_threshold_hotels": round(float(average_precision_score(y[va], full.predict(X[va]), sample_weight=w[va])), 4)}
    if not a.threshold_only:
        r["pair_average_precision_test_hotels"] = round(float(average_precision_score(y[s == "test"], full.predict(X[s == "test"]), sample_weight=w[s == "test"])), 4)
    return {"full": full, **({} if a.threshold_only and not a.ai else {k: fit((s == "train") & (f != k)) for k in range(3)})}, r


COLS = ("names", "joined_groups", "checkable_groups", "contradicted_groups", "names_in_joined_groups", "same_words", "same_words_two_sizes", "joins", "confirmed", "contradicted", "confirmed_by_photos", "both_state_a_size", "sizes_far_apart")


def joins(parts):
    """Pairs of differently worded families inside one room, with the limits of canon/verify.py: all, confirmed, contradicted, and three stricter counts. An agreeing size alone is weak
    proof: rooms known to be different state the same size 32 % of the time (pair_llm_rooms_proof.py). Photos are stronger, and sizes far apart count against a join."""
    ok = bad = pics = sized = far = 0
    for p, q in combinations(parts, 2):
        both, least = len(p["photos"] & q["photos"]), min(len(p["photos"]), len(q["photos"]))
        ratio = min(p["size"], q["size"]) / max(p["size"], q["size"]) if p["size"] and q["size"] else 0.0
        sized += ratio > 0
        far += 0 < ratio < FAR
        if ratio and (ratio < FAR or (ratio < SAME and least >= SET_MIN and not both)):
            bad += 1
        elif (both >= MIN_SHARED and both >= MIN_COVER * least) or ratio >= SAME:
            ok += 1
            pics += both >= MIN_SHARED and both >= MIN_COVER * least
    return len(parts) * (len(parts) - 1) // 2, ok, bad, pics, sized, far


def run(M, extra, codes):
    """Counts per hotel and stopping point."""
    out = np.zeros((len(STOPS), len(codes), len(COLS)), dtype=np.int32)
    for h, c in enumerate(codes):
        g = G[c]
        H = Hotel(g["hotel"].iloc[0], sorted(g["name"].unique())).prepare(c, extra)
        m, memo = M[fold_of(c)] if bucket(c) < 60 else M["full"], {}
        own = set(normalise(H.hotel or "").split())
        K = {n: family_key(p, int(x), own) for n, p, x in zip(H.names, H.parsed, H.cap)}
        entries = list(zip(g["name"], g["ft"], g["imgs"]))

        def score(F):
            if "p" not in memo:
                memo["p"] = m.predict(F, num_threads=THREADS)
            return memo["p"]
        last = None
        for i, t in enumerate(STOPS):
            lab = group(H, score, t)
            if last is not None and (lab == last).all():
                out[i, h] = out[i - 1, h]
                continue
            last = lab
            L = dict(zip(H.names, lab))
            E = check_hotel(entries, lambda n: None if L[n] < 0 else int(L[n]), K.get)
            r = dict.fromkeys(COLS, 0)
            r["names"] = len(lab)
            for v in E.values():
                if len(v["parts"]) > 1:
                    n, ok, bad, pics, sized, far = joins(v["parts"])
                    r["confirmed_by_photos"] += pics
                    r["both_state_a_size"] += sized
                    r["sizes_far_apart"] += far
                    r["joined_groups"] += 1
                    r["names_in_joined_groups"] += v["names"]
                    r["checkable_groups"] += bool(v["links"] or v["against"])
                    r["contradicted_groups"] += bool(v["against"])
                    r["joins"] += n
                    r["confirmed"] += ok
                    r["contradicted"] += bad
                elif v["names"] > 1 and v["parts"][0]["size"]:
                    r["same_words"] += 1
                    r["same_words_two_sizes"] += bool(v["inside"])
            out[i, h] = [r[k] for k in COLS]
    return out


def total(x):
    s = dict(zip(COLS, (int(v) for v in x.sum(0))))
    return {**s, "contradicted_share_of_groups": round(s["contradicted_groups"] / max(s["checkable_groups"], 1), 4), "noise_share": round(s["same_words_two_sizes"] / max(s["same_words"], 1), 4),
            "sizes_far_apart_share": round(s["sizes_far_apart"] / max(s["both_state_a_size"], 1), 4),
            "contradicted_share_of_joins": round(s["contradicted"] / max(s["confirmed"] + s["contradicted"], 1), 4)}


def ai_votes(which):
    """Room pairs of one label set with the majority of the AI judges that were sure: (hotel code, name, name, decision of Canon when drawn, would join). These are AI labels, not human ones."""
    L = ROOT / "data/processed/labels" / which
    K = pd.read_parquet(L / "key.parquet")
    K = K[K["id"].str.startswith("room")]
    said = [{i: v["answer"] for i, v in json.loads((L / "our_judge.json").read_text(encoding="utf-8"))["answers"].items()}]
    for f in sorted((L / "answers").glob("*.*")):
        got = {}
        for x in re.findall(r"\{[^{}]*\"id\"[^{}]*\}", f.read_text(encoding="utf-8-sig")):
            try:
                x = json.loads(x, strict=False)
                got[x["id"]] = str(x["answer"]).lower()
            except (ValueError, KeyError):
                pass
        said.append(got)
    can = pd.read_parquet(ROOT / "data/processed/tbo_canonical.parquet")
    of = can.groupby("canonical")["code"].apply(list).to_dict()
    names = {c: set(g["name"]) for c, g in G.items()}
    out, lost = [], 0
    for r in K.itertuples():
        v = [s[r.id] in ("same", "version") for s in said if r.id in s and s[r.id] != "unsure"]
        code = next((c for c in of.get(str(r.cid), [str(r.cid)]) if r.a in names.get(c, ()) and r.b in names.get(c, ())), None)
        if not v or 2 * sum(v) == len(v) or code is None:
            lost += 1
        else:
            out.append((code, r.a, r.b, r.kind, 2 * sum(v) > len(v)))
    return out, lost


def against_ai(M, extra, stop, votes):
    """What this version does with the pairs the AI judges decided. Each hotel is grouped by a model that never saw it."""
    r, lab = {"joined, judges agree": 0, "joined, judges do not": 0, "apart, judges agree": 0, "apart, judges would join": 0}, {}
    for code, x, y, _, yes in votes:
        if code not in lab:
            g = G[code]
            H = Hotel(g["hotel"].iloc[0], sorted(g["name"].unique())).prepare(code, extra)
            m = M[fold_of(code)] if bucket(code) < 60 else M["full"]
            lab[code] = dict(zip(H.names, group(H, lambda F, m=m: m.predict(F, num_threads=THREADS), stop)))
        j = lab[code][x] == lab[code][y] and lab[code][x] >= 0
        r[("joined, " if j else "apart, ") + (("judges agree" if yes else "judges do not") if j else ("judges would join" if yes else "judges agree"))] += 1
    return r


def choose(rows):
    """The rule of room_choose.py, for one version by itself."""
    ok = [r for r in rows if r["checkable_groups"] >= LEAST and r["contradicted_share_of_groups"] <= r["noise_share"]]
    return max(ok, key=lambda r: r["names_in_joined_groups"])["stop"] if ok else min((r for r in rows if r["checkable_groups"] >= LEAST), key=lambda r: r["contradicted_share_of_groups"])["stop"]


val = [c for c in G if 60 <= bucket(c) < 75]
twin = pd.read_parquet(ROOT / "data/interim/pair_llm/room_twins.parquet")
twin = set(twin["code"][twin["mixed"]])  # TBO lists some hotels twice; a copy of a hotel in another part is no fair check
rest = [c for c in G if not 60 <= bucket(c) < 75 and c not in twin]
is_test = np.array([bucket(c) >= 75 for c in rest])
VERSIONS = {"in use": ([], P), **({} if a.no_e5 else {"earlier e5 encoder": (["e5"], P)}), **{x: (x.split("+"), P) for x in a.judge},
            **{("today's features" if x.split(":")[0] == "none" else x.split(":")[0]) + ", labels of real decisions" + (", positives by photos" if x.endswith(":photos") else ""):
               ([] if x.split(":")[0] == "none" else x.split(":")[0].split("+"), E_PHOTO if x.endswith(":photos") else E) for x in a.real}}
VOTES = {w: ai_votes(w) for w in a.ai}
SHORT = {**{x: x for x in a.judge}, **{x: n for x, n in zip(a.real, [k for k in VERSIONS if "labels of real decisions" in k])}}
FIXED = {SHORT[k]: float(v) for k, v in (f.rsplit("=", 1) for f in a.fixed)}
res, D = {"hotels": {"threshold": len(val), "checked": len(rest), "of_those_test": int(is_test.sum()), "left_out_as_twins": sum(c in twin for c in G)}, "versions": {}}, {}
for nme, (extra, labels) in VERSIONS.items():
    M, r = models(extra, labels)
    rows = [{"stop": t, **total(x)} for t, x in zip(STOPS, run(M, extra, val))]
    r["threshold_hotels"], r["stop"] = rows, FIXED.get(nme) or choose(rows)
    log(nme, r["pair_average_precision_threshold_hotels"], "stop", r["stop"], [(q["stop"], q["confirmed"], q["contradicted"], q["confirmed_by_photos"], q["both_state_a_size"], q["sizes_far_apart"]) for q in rows])
    if a.ai:
        r["ai_judges"] = {w: {**against_ai(M, extra, r["stop"], v), "not used": lost} for w, (v, lost) in VOTES.items()}
        log(nme, "AI judges", r["ai_judges"])
    if not a.threshold_only:
        x = run(M, extra, rest)
        i = STOPS.index(r["stop"])
        D[nme] = x[i]
        r["all_checked_hotels"], r["test_hotels"], r["training_hotels_by_models_that_never_saw_them"] = total(x[i]), total(x[i][is_test]), total(x[i][~is_test])
        r["all_checked_hotels_by_stop"] = [{"stop": t, **{k: v for k, v in total(z).items() if k in ("joins", "confirmed", "contradicted", "contradicted_share_of_joins", "joined_groups")}} for t, z in zip(STOPS, x)]
        log(nme, "all", r["all_checked_hotels"])
        log(nme, "test", r["test_hotels"])
    if not a.smoke:  # kept outside data/processed/room_group, so that Canon's defaults stay as they are
        f = ROOT / "data/processed/pair_llm" / ("rooms_" + re.sub(r"[^a-z0-9]+", "_", nme.lower()).strip("_"))
        M["full"].save_model(str(f) + ".lgb")
        Path(str(f) + ".json").write_text(json.dumps({"version": nme, "features": PAIR_FEATURES + extra, "stop_probability": r["stop"]}), encoding="utf-8")
    res["versions"][nme] = r
if not a.threshold_only:
    rng, n = np.random.default_rng(11), len(rest)
    W = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(2000)])
    KEEP = [COLS.index(k) for k in ("confirmed", "contradicted", "confirmed_by_photos", "sizes_far_apart", "both_state_a_size")]

    def draw(nme, keep):
        s = (W * keep) @ D[nme][:, KEEP]
        return {"confirmed_joins": s[:, 0], "contradicted_share": s[:, 1] / np.maximum(s[:, 0] + s[:, 1], 1), "joins_proved_by_photos": s[:, 2], "sizes_far_apart_share": s[:, 3] / np.maximum(s[:, 4], 1)}

    def versus(nme, base, part, keep):
        now, was, x, w = draw(nme, keep), draw(base, keep), res["versions"][nme][part], res["versions"][base][part]
        col = {"confirmed_joins": "confirmed", "contradicted_share": "contradicted_share_of_joins", "joins_proved_by_photos": "confirmed_by_photos", "sizes_far_apart_share": "sizes_far_apart_share"}
        return {k: {"difference": round(x[c] - w[c], 4), "range_95": [round(float(v), 4) for v in np.percentile(now[k] - was[k], (2.5, 97.5))]} for k, c in col.items()}

    def compare(nme, base):
        v = {part: versus(nme, base, part, keep) for part, keep in (("all_checked_hotels", np.ones(n, int)), ("test_hotels", is_test.astype(int)))}
        q = v["all_checked_hotels"]
        v["better_by_the_protocol"] = bool(q["confirmed_joins"]["range_95"][0] > 0 and q["joins_proved_by_photos"]["range_95"][0] > 0 and q["contradicted_share"]["difference"] <= 0
                                           and q["contradicted_share"]["range_95"][1] <= 0.02 and v["test_hotels"]["confirmed_joins"]["difference"] >= 0)
        return v
    controls = [x for x in D if x.startswith("today's features")]
    res["against_in_use"] = {x: compare(x, "in use") for x in D if x != "in use"}
    res["against_the_control"] = {x: {c: compare(x, c) for c in controls} for x in D if x != "in use" and x not in controls}
    log(json.dumps({"in use": res["against_in_use"], "control": res["against_the_control"]}))
(ROOT / a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
log("done")
