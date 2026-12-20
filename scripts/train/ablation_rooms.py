"""What is each part of the room matcher worth? Take one part away and measure again.

Nothing here chooses a setting: Canon's model, stopping point and rules stay as they are.

pairs   the room model without one group of its features, or with one reading step switched off: average precision on the labelled pairs of the test hotels
hotels  whole hotels grouped without one of the rules, or without the model. Same 3,068 hotels, models that never saw the hotel and checks by photos and sizes as in
        scripts/train/pair_llm_rooms_report.py, whose result for the version in use is reproduced first

Input : data/interim/{tbo_rooms,room_pairs}.parquet, data/interim/pair_llm/room_twins.parquet
Output: reports/models/ablation_rooms.json (counts only)
Usage : .venv\\Scripts\\python.exe scripts\\twice.py --out reports/models/ablation_rooms.json -- scripts\\train\\ablation_rooms.py
"""
import inspect
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import canon.roomgroup as rg  # noqa: E402
import canon.rooms as rooms  # noqa: E402

REPORT = ROOT / "scripts/train/pair_llm_rooms_report.py"
argv, sys.argv = sys.argv, [str(REPORT), "--no-e5"]
N = {"__file__": str(REPORT), "__name__": "ablation"}
exec(compile(REPORT.read_text(encoding="utf-8").split("\nVERSIONS = ")[0], str(REPORT), "exec"), N)  # data, models(), run() and the choice of hotels
sys.argv = argv
P, G, Hotel, log, PRM, FEATS = N["P"], N["G"], N["Hotel"], N["log"], N["PRM"], rg.PAIR_FEATURES
RES = {"what": "one part taken away at a time; nothing was chosen from this", "pairs": {}, "hotels": {}}

# ------------------------------------------------------------------------------------------------- labelled pairs
ORIGINAL = {"_weights": rg._weights, "split_perks": rg.split_perks, "repair": rooms.repair}


def table():
    """Features of all labelled pairs, as the code stands at this moment."""
    H = {c: rg.HotelRooms(G[c]["hotel"].iloc[0], sorted(G[c]["name"].unique())) for c in sorted(P["code"].unique())}
    at = {c: {n: i for i, n in enumerate(h.names)} for c, h in H.items()}
    Q = P.assign(ia=[at[c][n] for c, n in zip(P["code"], P["name_a"])], ib=[at[c][n] for c, n in zip(P["code"], P["name_b"])]).sort_values(["code", "ia", "ib"], kind="stable").reset_index(drop=True)
    return Q, np.vstack([H[c].features(g["ia"], g["ib"]) for c, g in Q.groupby("code", sort=True)])


Q, X = table()
y, split, code = Q["y"].to_numpy(), Q["split"].to_numpy(), Q["code"].to_numpy()
tr, va, te = (np.flatnonzero(split == s) for s in ("train", "val", "test"))
hotels, hi = np.unique(code[te], return_inverse=True)
rows = [np.flatnonzero(hi == k) for k in range(len(hotels))]
DRAWS = [np.concatenate([rows[k] for k in np.random.default_rng(11 + i).integers(0, len(hotels), len(hotels))]) for i in range(1000)]
base = None


def score(M, cols, nme):
    global base
    m = lgb.train(PRM, lgb.Dataset(M[tr][:, cols], y[tr]), 2000, valid_sets=[lgb.Dataset(M[va][:, cols], y[va])], callbacks=[lgb.early_stopping(80, verbose=False)])
    s = m.predict(M[te][:, cols])
    d = np.array([average_precision_score(y[te][i], s[i]) for i in DRAWS])
    r = {"average_precision": round(float(average_precision_score(y[te], s)), 4)}
    if base is None:
        base = (r, d)
    else:
        r["change_points"] = [round(100 * (r["average_precision"] - base[0]["average_precision"]), 2), *(round(100 * float(v), 2) for v in np.percentile(d - base[1], (2.5, 97.5)))]
    log(nme, r)
    return r


ix = lambda *n: [FEATS.index(k) for k in n]  # noqa: E731
GROUP = {"facts read from the name (type, class, bedrooms, beds, view, guests, features)": ix("type_rel", "class_rel", "class_extra", "bedrooms_rel", "beds_rel", "view_rel", "capacity_rel", "feat_diff", "feat_diff_strong"),
         "type, class and bedrooms only": ix("type_rel", "class_rel", "class_extra", "bedrooms_rel"),
         "bed and view only": ix("beds_rel", "view_rel"),
         "left-over words": ix("name_cos", "name_contain", "name_unmatched_min", "name_unmatched_max", "name_unmatched_top_min", "name_unmatched_top_max"),
         "all words and letter triples": ix("all_cos", "tri_cos", "tri_contain"),
         "how much the name says (words, generic)": ix("n_words_min", "n_words_max", "generic_min", "generic_max"),
         "the hotel's list (size, share of type and class)": ix("log_rooms", "type_share", "class_share")}
every = list(range(len(FEATS)))
RES["pairs"]["full model"] = score(X, every, "full")
RES["pairs"]["without features"] = {g: score(X, [i for i in every if i not in c], g) for g, c in GROUP.items()}


def flat(lists, own, n, cap=rg.MAX_W):
    h, c, w = ORIGINAL["_weights"](lists, own, n, cap)
    return h, c, (w > 0).astype(np.float32)


RES["pairs"]["without a reading step"] = {}
for nme, change in (("every word weighs the same", {"_weights": flat}), ("the hotel's own name counts like any word", {"_weights": lambda l, own, n, cap=rg.MAX_W: ORIGINAL["_weights"](l, set(), n, cap)}),
                    ("offer text stays in the name", {"split_perks": lambda raw: (raw, [])}), ("misspelt words are not repaired", {"repair": lambda t: t})):
    for k, f in change.items():
        setattr(rooms if k == "repair" else rg, k, f)
    Z, M = table()
    assert (Z["name_a"].to_numpy() == Q["name_a"].to_numpy()).all() and (Z["name_b"].to_numpy() == Q["name_b"].to_numpy()).all()
    RES["pairs"]["without a reading step"][nme] = {**score(M, every, nme), "pairs_with_other_features": int((np.abs(M - X) > 1e-6).any(1).sum())}
    for k in change:
        setattr(rooms if k == "repair" else rg, k, ORIGINAL[k])

# ------------------------------------------------------------------------------------------------- whole hotels
SRC = inspect.getsource(rg.group)
LINE = {"type": "        X = ty[:, None] != ty[None, :]\n", "bedrooms and guests": "        for z in (br, cp):\n            X |= (z[:, None] != z[None, :]) & (z[:, None] > 0) & (z[None, :] > 0)\n",
        "two bedrooms against none": "        X |= (np.maximum(br[:, None], br[None, :]) >= 2) & (np.minimum(br[:, None], br[None, :]) == 0)\n",
        "class": "        X |= ((both != cl[:, None]) & (both != cl[None, :])) | ((cl[:, None] == 0) != (cl[None, :] == 0))\n", "telling": "        X |= tell[:, None] != tell[None, :]\n"}
assert all(SRC.count(v) == 1 for v in LINE.values()), "canon/roomgroup.py has changed: update the lines above"


def without(*rules):
    s = SRC
    for r in rules:
        s = s.replace(LINE[r], "        X = np.zeros((m, m), dtype=bool)\n" if r == "type" else "")
    d = dict(vars(rg))
    exec(s, d)
    return d["group"]


groups = []  # rooms per hotel, counted on the side


def counted(f, t_fixed=None):
    def g(H, model, t, size_ft=None):
        lab = f(H, model, t_fixed or t)
        groups.append(len(np.unique(lab[lab >= 0])))
        return lab
    return g


rest = [c for c in G if not 60 <= N["bucket"](c) < 75 and c not in N["twin"]]
N["STOPS"] = (0.7,)
MODELS, r0 = N["models"]([], P)
log("models", r0)
COLS = N["COLS"]
rng, n = np.random.default_rng(11), len(rest)
W = np.stack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(2000)])
first = None
for nme, f in (("all rules (in use)", counted(rg.group)), ("no model: only names that state the same facts", counted(rg.group, 1 - 1e-9)), ("without the telling facts (triple, terrace, private pool ...)", counted(without("telling"))),
               ("without the rule on class words", counted(without("class"))), ("without the rule on room type", counted(without("type"))),
               ("without the rules on bedrooms and guests", counted(without("bedrooms and guests", "two bedrooms against none"))), ("no rule at all, model only", counted(without(*LINE)))):
    groups.clear()
    N["group"] = f
    x = N["run"](MODELS, [], rest)[0]
    t = N["total"](x)
    r = {"names": t["names"], "room_categories": int(sum(groups)), **{k: t[k] for k in ("joins", "confirmed", "confirmed_by_photos", "contradicted", "contradicted_share_of_joins")}}
    ok, bad = (W @ x[:, COLS.index(k)] for k in ("confirmed", "contradicted"))
    share = bad / np.maximum(ok + bad, 1)
    r["contradicted_share_range"] = [round(float(v), 4) for v in np.percentile(share, (2.5, 97.5))]
    if first is None:
        first = (r, share)
        assert (r["confirmed"], r["contradicted"], r["confirmed_by_photos"]) == (344, 27, 202), "the published result for the version in use is not reproduced"
    else:
        r["contradicted_share_change_points"] = [round(100 * (r["contradicted_share_of_joins"] - first[0]["contradicted_share_of_joins"]), 2), *(round(100 * float(v), 2) for v in np.percentile(share - first[1], (2.5, 97.5)))]
    RES["hotels"][nme] = r
    log(nme, r)
RES["hotels_checked"] = n
(ROOT / "reports/models/ablation_rooms.json").write_text(json.dumps(RES, indent=1), encoding="utf-8")
log("done")
