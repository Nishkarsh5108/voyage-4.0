"""Which room model and which stopping point go into use? Decided by evidence on the merges they really make.

For the threshold hotels (never the test hotels) every version groups all names, without seeing photos or sizes. canon/verify.py then counts how many
groups that join different wording photos or sizes can judge, and how many they contradict. The pair labels of room_group.py cannot show this: they
only cover names that carry both photos and sizes, not the merges made.

Suppliers mistype sizes, so some contradiction is noise. Its level is measured on groups whose names all say the same words: the share that still
states two clearly different sizes. Rule: among versions with at least 20 checkable merges that are contradicted no more often than that, take the one
that joins the most names. (A first rule, a fixed 8 % limit without a minimum count, picked a setting that joins almost nothing.) The test hotels are
scored only with the chosen stopping point.

Output: reports/models/room_choice.json, and "in_use" in data/processed/room_group/meta.json
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\room_choose.py
"""
import hashlib
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.roomgroup import HotelRooms, family_key, group  # noqa: E402
from canon.rooms import normalise  # noqa: E402
from canon.verify import check_hotel  # noqa: E402

LEAST = 20
G = ROOT / "data/processed/room_group"
R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "hotel", "name", "ft", "imgs"])
h = R["code"].map(lambda c: int(hashlib.md5(c.encode()).hexdigest()[:8], 16) % 100)
vn = {n: i for i, n in enumerate(pd.read_parquet(ROOT / "data/interim/room_vec_names.parquet")["name"])}
V = [np.load(ROOT / f"data/interim/room_vec_{f}.npy", mmap_mode="r") for f in range(3)]
MODEL = {"rules": lgb.Booster(model_file=str(G / "model_rules.lgb")), "encoder": lgb.Booster(model_file=str(G / "model.lgb"))}


def load(mask):
    out = []
    for _, g in R[mask].groupby("code", sort=True):
        nm = sorted(g["name"].unique())
        H = HotelRooms(g["hotel"].iloc[0], nm)
        ix = [vn[n] for n in nm]
        out.append((H, [np.asarray(v[ix], dtype=np.float32) for v in V], list(zip(g["name"], g["ft"], g["imgs"])), set(normalise(g["hotel"].iloc[0] or "").split())))
    return out


def judge(hotels, which, t):
    m = MODEL[which]
    s = dict(names=0, room_groups=0, joined_groups=0, checkable=0, contradicted=0, names_in_joined_groups=0, same_words=0, same_words_two_sizes=0)
    for H, vec, entries, own in hotels:
        H.vec = vec if which == "encoder" else None
        lab = group(H, lambda F: m.predict(F, num_threads=6), t)
        L, K = dict(zip(H.names, lab)), {n: family_key(p, int(c), own) for n, p, c in zip(H.names, H.parsed, H.cap)}
        E = check_hotel(entries, lambda n: None if L[n] < 0 else int(L[n]), K.get)
        s["names"] += len(lab)
        s["room_groups"] += len(E)
        for v in E.values():
            if len(v["parts"]) > 1:
                s["joined_groups"] += 1
                s["names_in_joined_groups"] += v["names"]
                s["checkable"] += bool(v["links"] or v["against"])
                s["contradicted"] += bool(v["against"])
            elif v["names"] > 1 and v["parts"][0]["size"]:
                s["same_words"] += 1
                s["same_words_two_sizes"] += bool(v["inside"])
    return {**s, "contradicted_share": round(s["contradicted"] / max(s["checkable"], 1), 4), "noise_share": round(s["same_words_two_sizes"] / max(s["same_words"], 1), 4)}


val, res = load((h >= 60) & (h < 75)), []
for which in MODEL:
    for t in (0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.98):
        res.append({"version": which, "stop": t, **judge(val, which, t)})
        print(res[-1], flush=True)
ok = [r for r in res if r["checkable"] >= LEAST and r["contradicted_share"] <= r["noise_share"]]
best = max(ok, key=lambda r: r["names_in_joined_groups"]) if ok else min((r for r in res if r["checkable"] >= LEAST), key=lambda r: r["contradicted_share"])
test = load(h >= 75)
out = {"rule": f"at least {LEAST} checkable merges, contradicted no more often than groups of one wording, then the most names joined", "threshold_hotels": res,
       "chosen": {"version": best["version"], "stop": best["stop"]}, "test_hotels": {w: judge(test, w, best["stop"]) for w in MODEL}}
print("chosen", out["chosen"])
for w, r in out["test_hotels"].items():
    print("test hotels", w, r)
(ROOT / "reports/models/room_choice.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
meta = json.loads((G / "meta.json").read_text(encoding="utf-8"))
(G / "meta.json").write_text(json.dumps({**meta, "in_use": out["chosen"]}), encoding="utf-8")
