"""Which TBO hotel codes are the same hotel? The worldwide matcher applied to TBO's own Dubai and Delhi lists.

The model (trained by scripts/train/scale_benchmark.py on open data, never on TBO) sees names, pins and postcodes. TBO's addresses and listing pages
may then hold a merge back for a person, or join one hotel under two chain labels (canon/address.py). Phone numbers check what the model merged; the
few pairs where a phone was itself the reason to join are counted apart. Overture and OpenStreetMap hotels of the two cities are matched in the same
run: two TBO codes that land on one outside record are confirmed from a third side.

Input : data/raw/tbo/ (static lists and details), data/raw/{overture,osm}/{dubai,delhi}.parquet, data/processed/scale/{pair_model.lgb,scale.json}
Output: data/processed/tbo_canonical.parquet, data/processed/tbo_pairs.parquet (local only), reports/models/tbo_hotels.json (counts only)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\tbo_hotels.py
"""
import glob
import gzip
import json
import re
import sys
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.address import held_back, out_of_place, plain, same_behind_a_chain  # noqa: E402
from canon.scale import FEATURES, NORMALISE_SQL, HotelIndex, veto  # noqa: E402

rows = []
for city, cid in (("dubai", 115936), ("delhi", 130443)):
    det = {}
    for p in sorted(glob.glob(str(ROOT / f"data/raw/tbo/details_{city}/*.json.gz"))):
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            for h in json.load(fh):
                det[str(h["HotelCode"])] = h
    with gzip.open(ROOT / f"data/raw/tbo/hotels_{city}_{cid}.json.gz", "rt", encoding="utf-8") as fh:
        L = json.load(fh)
    for h in L if isinstance(L, list) else L["Hotels"]:
        c, d = str(h["HotelCode"]), det.get(str(h["HotelCode"]), {})
        web = re.sub(r"^(https?://)?(www\.)?", "", (d.get("HotelWebsiteUrl") or "").lower()).split("?")[0].rstrip("/")
        rows.append((city, "tbo", c, h.get("HotelName") or "", float(h.get("Latitude") or 0), float(h.get("Longitude") or 0), d.get("PinCode") or "",
                     re.sub(r"\D", "", re.split(r"[;,/]", d.get("PhoneNumber") or "")[0])[-8:], web, plain(d.get("Address"))))
T = pd.DataFrame(rows, columns=["city", "src", "code", "name", "lat", "lon", "post", "phone", "web", "addr"])
con = duckdb.connect()
con.execute("INSTALL spatial; LOAD spatial")
for city in ("dubai", "delhi"):
    o = con.execute(f"""SELECT '{city}' AS city, 'overture' AS src, id AS code, names.primary AS name, ST_Y(geometry) AS lat, ST_X(geometry) AS lon,
        coalesce(addresses[1].postcode, '') AS post, right(regexp_replace(coalesce(phones[1], ''), '\\D', '', 'g'), 8) AS phone, '' AS web
        FROM '{(ROOT / 'data/raw/overture' / (city + '.parquet')).as_posix()}' WHERE taxonomy.hierarchy[1] = 'lodging' AND names.primary IS NOT NULL""").df()
    s = con.execute(f"""SELECT '{city}' AS city, 'osm' AS src, osm_type || '/' || osm_id AS code, coalesce(tags['name:en'], tags['name']) AS name, lat, lon,
        coalesce(tags['addr:postcode'], '') AS post, right(regexp_replace(coalesce(tags['phone'], tags['contact:phone'], ''), '\\D', '', 'g'), 8) AS phone, '' AS web
        FROM '{(ROOT / 'data/raw/osm' / (city + '.parquet')).as_posix()}' WHERE coalesce(tags['name:en'], tags['name']) IS NOT NULL
        AND tags['tourism'] IN ('hotel', 'hostel', 'guest_house', 'motel', 'apartment', 'resort', 'chalet')""").df()
    T = pd.concat([T, o, s], ignore_index=True)
con.register("t", T)
T["nn"] = con.execute(f"SELECT {NORMALISE_SQL.format(c='name')} AS nn FROM t").df()["nn"]
T["addr"] = T["addr"].fillna("")
T["npost"] = con.execute("SELECT CASE WHEN length(trim(post)) < 3 THEN 0::UBIGINT ELSE hash(upper(regexp_replace(post, '\\W', '', 'g'))) END AS h FROM t").df()["h"].astype(np.uint64)
T = T[(T["nn"].str.len() > 0) & (T["lat"].abs() > 1)].reset_index(drop=True)

S = json.loads((ROOT / "data/processed/scale/scale.json").read_text(encoding="utf-8"))
M = lgb.Booster(model_file=str(ROOT / "data/processed/scale/pair_model.lgb"))
cols = [FEATURES.index(f) for f in M.feature_name()]
I = HotelIndex(T["nn"].to_numpy(), T["lat"], T["lon"], T["src"].map({"tbo": 0, "overture": 1, "osm": 2}), T["npost"])
C = I.candidates()
F = I.features(C)
p = M.predict(F[:, cols]).astype(np.float32)
A, B = C["a"], C["b"]
nn = T["nn"].to_numpy()
why = np.array([veto(nn[i], nn[j]) if q >= 0.5 else "" for i, j, q in zip(A, B, p)], dtype=object)
tbo = (T["src"] == "tbo").to_numpy()
pair = tbo[A] & tbo[B]
pn, addr, web, ph = [plain(x) for x in T["name"]], T["addr"].to_numpy(), T["web"].to_numpy(), T["phone"].to_numpy()
wrong_pin = out_of_place(T["post"], T["lat"], T["lon"]) & tbo
shared = T[tbo].groupby("phone").size().to_dict()
for k in np.flatnonzero(pair & (p >= 0.5) & (why == "")):
    i, j = A[k], B[k]
    why[k] = "postcode" if wrong_pin[i] != wrong_pin[j] else held_back(pn[i], pn[j], addr[i], addr[j], web[i], web[j])
same_phone = np.array([len(ph[i]) >= 7 and ph[i] == ph[j] for i, j in zip(A, B)])
chain = np.zeros(len(A), dtype=bool)
for k in np.flatnonzero(pair):
    i, j = A[k], B[k]
    chain[k] = wrong_pin[i] == wrong_pin[j] and same_behind_a_chain(pn[i], pn[j], addr[i], addr[j], float(F[k, 0]), bool(same_phone[k]) and shared[ph[i]] <= 4)
top = S["quality"]["ours"]["at_99"]["threshold"]
by_rule = chain & ((p < top) | (why != ""))
why[chain] = ""
raw_p, p = p, np.where(chain, 1, np.where(why != "", 0, p)).astype(np.float32)
res = {"records": T.groupby(["city", "src"]).size().unstack().to_dict("index"), "by_threshold": {}}
both = (np.char.str_len(ph[A].astype(str)) >= 7) & (np.char.str_len(ph[B].astype(str)) >= 7)
agree, deny = both & same_phone, both & ~same_phone
for nme in ("at_99", "at_95"):
    t = S["quality"]["ours"][nme]["threshold"]
    lab, _ = I.cluster(C, p, t)
    k = pair & (p >= t)
    sub = T[tbo].assign(c=lab[tbo])
    size = sub.groupby("c").size()
    outside = pd.DataFrame({"c": lab[~tbo], "n": 1}).groupby("c").size()
    d = sub[sub["c"].map(size) > 1]
    res["by_threshold"][nme] = {"threshold": t, "tbo_pairs_accepted": int(k.sum()), "joined_by_the_chain_rule": int((k & chain & (raw_p < t)).sum()),
                                "phone_agrees": int((k & agree & (raw_p >= t)).sum()), "phone_differs": int((k & deny & (raw_p >= t)).sum()),
                                "held_back_by_the_guard": pd.Series(why[pair & (raw_p >= t) & (why != "")]).value_counts().to_dict(),
                                "tbo_codes": int(tbo.sum()), "canonical_hotels": int(len(size)), "codes_that_are_extra": int(tbo.sum() - len(size)),
                                "codes_in_a_duplicate_group": int(len(d)), "duplicate_groups_also_matched_outside": int(sum(c in outside.index for c in d["c"].unique())),
                                "duplicate_groups": int(d["c"].nunique()), "by_city_extra": (sub.groupby("city").size() - sub.groupby("city")["c"].nunique()).to_dict()}
    print(nme, json.dumps(res["by_threshold"][nme]))
    if nme == "at_99":
        first = sub.groupby("c")["code"].transform("min")
        sub.assign(canonical=first)[["city", "code", "canonical"]].to_parquet(ROOT / "data/processed/tbo_canonical.parquet", index=False)
# how many TBO pairs with one phone number does the engine join? Many are flats of one operator, so this is not a recall
key = pair & agree
res["tbo_pairs_with_equal_phone_among_candidates"] = int(key.sum())
res["of_those_accepted"] = {n: float((p[key] >= S["quality"]["ours"][n]["threshold"]).mean()) for n in ("at_99", "at_95")}
pd.DataFrame({"a": T["name"].to_numpy()[A[pair]], "b": T["name"].to_numpy()[B[pair]], "code_a": T["code"].to_numpy()[A[pair]], "code_b": T["code"].to_numpy()[B[pair]],
              "dist_m": F[pair, 0], "p": raw_p[pair], "guard": why[pair], "rule": by_rule[pair], "agree": agree[pair], "deny": deny[pair]}).to_parquet(ROOT / "data/processed/tbo_pairs.parquet", index=False)
(ROOT / "reports/models/tbo_hotels.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in res.items() if k != "by_threshold"}))
