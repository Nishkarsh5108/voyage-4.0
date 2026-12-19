"""What would the heavier judge change in TBO's own hotel list? Nothing is trained here and nothing leaves the laptop.

pairs   the uncertain TBO pairs, built as in scripts/build/tbo_hotels.py, with the text a judge reads (.venv)
score   a judge reads them (.venv-llm)
report  the stacker of scripts/train/pair_llm_report.py on top, every veto, rule and address check of Canon kept; counts only (.venv)

Checks: phone numbers that at most two hotels of the list share (no model here reads phones), and the answers of the AI judges, which are not human labels. The second set of answers is
read only with --second, once, at the very end.
Input : data/raw/tbo, data/raw/{overture,osm}, data/processed/{scale,labels}, data/interim/pair_llm/export/pairs.parquet
Output: data/interim/pair_llm/tbo_*.parquet (local only), reports/models/pair_llm_tbo.json (counts only)
Usage : python -X utf8 scripts/train/pair_llm_tbo.py pairs
        python -X utf8 scripts/train/pair_llm_tbo.py score --judge judge_4b --folder data/processed/pair_llm/judge_4b --base Qwen/Qwen3-Reranker-4B --four-bit
        python -X utf8 scripts/train/pair_llm_tbo.py report --judge judge_4b [--judge student] [--second]
"""
import argparse
import glob
import gzip
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.pair_llm import fields, in_band, metres, say  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["pairs", "score", "report"])
ap.add_argument("--judge", action="append", default=[])
ap.add_argument("--folder", default="")
ap.add_argument("--base", default="")
ap.add_argument("--four-bit", action="store_true")
ap.add_argument("--second", action="store_true")
ap.add_argument("--out", default="reports/models/pair_llm_tbo.json")
a = ap.parse_args()
D = ROOT / "data/interim/pair_llm"

if a.mode == "pairs":
    import duckdb
    import lightgbm as lgb

    from canon.address import plain
    from canon.scale import FEATURES, NORMALISE_SQL, HotelIndex
    rows = []
    for city, cid in (("dubai", 115936), ("delhi", 130443)):  # the same records in the same order as tbo_hotels.py, so that pairs and scores agree with it
        det = {}
        for p in sorted(glob.glob(str(ROOT / f"data/raw/tbo/details_{city}/*.json.gz"))):
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                for h in json.load(fh):
                    det[str(h["HotelCode"])] = h
        with gzip.open(ROOT / f"data/raw/tbo/hotels_{city}_{cid}.json.gz", "rt", encoding="utf-8") as fh:
            L = json.load(fh)
        for h in L if isinstance(L, list) else L["Hotels"]:
            c, d = str(h["HotelCode"]), det.get(str(h["HotelCode"]), {})
            rows.append((city, "tbo", c, h.get("HotelName") or "", float(h.get("Latitude") or 0), float(h.get("Longitude") or 0), d.get("PinCode") or "",
                         re.sub(r"\D", "", re.split(r"[;,/]", d.get("PhoneNumber") or "")[0])[-8:], d.get("Address") or "", d.get("CityName") or "", d.get("CountryCode") or "", str(d.get("HotelRating") or "")))
    T = pd.DataFrame(rows, columns=["city", "src", "code", "name", "lat", "lon", "post", "phone", "address", "town", "country", "stars"])
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial")
    for city in ("dubai", "delhi"):
        o = con.execute(f"""SELECT '{city}' AS city, 'overture' AS src, id AS code, names.primary AS name, ST_Y(geometry) AS lat, ST_X(geometry) AS lon, coalesce(addresses[1].postcode, '') AS post
            FROM '{(ROOT / 'data/raw/overture' / (city + '.parquet')).as_posix()}' WHERE taxonomy.hierarchy[1] = 'lodging' AND names.primary IS NOT NULL""").df()
        s = con.execute(f"""SELECT '{city}' AS city, 'osm' AS src, osm_type || '/' || osm_id AS code, coalesce(tags['name:en'], tags['name']) AS name, lat, lon, coalesce(tags['addr:postcode'], '') AS post
            FROM '{(ROOT / 'data/raw/osm' / (city + '.parquet')).as_posix()}' WHERE coalesce(tags['name:en'], tags['name']) IS NOT NULL
            AND tags['tourism'] IN ('hotel', 'hostel', 'guest_house', 'motel', 'apartment', 'resort', 'chalet')""").df()
        T = pd.concat([T, o, s], ignore_index=True)
    con.register("t", T)
    T["nn"] = con.execute(f"SELECT {NORMALISE_SQL.format(c='name')} AS nn FROM t").df()["nn"]
    T["npost"] = con.execute("SELECT CASE WHEN length(trim(post)) < 3 THEN 0::UBIGINT ELSE hash(upper(regexp_replace(post, '\\W', '', 'g'))) END AS h FROM t").df()["h"].astype(np.uint64)
    T = T[(T["nn"].str.len() > 0) & (T["lat"].abs() > 1)].reset_index(drop=True)
    M = lgb.Booster(model_file=str(ROOT / "data/processed/scale/pair_model.lgb"))
    cols = [FEATURES.index(f) for f in M.feature_name()]
    I = HotelIndex(T["nn"].to_numpy(), T["lat"], T["lon"], T["src"].map({"tbo": 0, "overture": 1, "osm": 2}), T["npost"])
    C = I.candidates()
    F = I.features(C)
    p = M.predict(F[:, cols]).astype(np.float32)
    tbo = (T["src"] == "tbo").to_numpy()
    k = np.flatnonzero(tbo[C["a"]] & tbo[C["b"]])
    A, B = C["a"][k], C["b"][k]
    X = pd.DataFrame({"code_a": T["code"].to_numpy()[A], "code_b": T["code"].to_numpy()[B], "p": p[k], **{"f_" + f: F[k, i] for i, f in enumerate(FEATURES)}})
    old = pd.read_parquet(ROOT / "data/processed/tbo_pairs.parquet")
    assert len(old) == len(X) and (old["code_a"].to_numpy() == X["code_a"].to_numpy()).all() and np.allclose(old["p"], X["p"], atol=1e-6), "not the pairs of tbo_hotels.py"
    X = pd.concat([X, old[["guard", "rule", "agree", "deny"]].reset_index(drop=True)], axis=1)
    rec = T[tbo].set_index("code")
    web = re.compile(r"(https?://\S+|www\.\S+)", re.I)
    tel = re.compile(r"\+?\d[\d\s().-]{8,}\d")
    txt = {c: say(fields(web.sub(" ", r.name_), "", "", tel.sub(" ", web.sub(" ", r.address)), "", r.town if plain(r.town) not in plain(r.address) else "",
                         r.post if r.post and r.post not in r.address else "", r.country, "", r.stars if r.stars in "12345" else "")) for c, r in rec.rename(columns={"name": "name_"}).iterrows()}
    share = rec[rec["phone"].str.len() >= 7].groupby("phone").size()
    few = rec["phone"].map(share).fillna(0).le(2)
    X["rare_phones"] = [bool(few[i] and few[j]) for i, j in zip(X["code_a"], X["code_b"])]
    X["text_a"], X["text_b"], X["far"] = [txt[c] for c in X["code_a"]], [txt[c] for c in X["code_b"]], [metres(d) for d in X["f_dist_m"]]
    X["city"] = rec["city"].reindex(X["code_a"]).to_numpy()
    X.to_parquet(D / "tbo_need.parquet", index=False)
    print(f"{len(X):,} TBO pairs, {int(in_band(X.p).sum()):,} in the band, {int((in_band(X.p) & (X.p >= 0.3)).sum()):,} of them with p >= 0.3")
elif a.mode == "score":
    from canon.pair_llm import Judge
    X = pd.read_parquet(D / "tbo_need.parquet")
    X = X[in_band(X.p)].reset_index(drop=True)
    J = Judge(ROOT / a.folder, base=a.base, four_bit=a.four_bit)
    z = (J.score(X.text_a.tolist(), X.text_b.tolist(), X.far.tolist()) + J.score(X.text_b.tolist(), X.text_a.tolist(), X.far.tolist())) / 2
    assert np.isfinite(z).all()
    X[["code_a", "code_b"]].assign(logit=z).to_parquet(D / f"tbo_{a.judge[0]}.parquet", index=False)
    print(a.judge[0], len(X), "pairs scored")
else:
    import lightgbm as lgb
    X = pd.read_parquet(D / "tbo_need.parquet")
    S = json.loads((ROOT / "data/processed/pair_llm/stack.json").read_text(encoding="utf-8"))
    X["lp"] = np.log(np.clip(X.p.astype(float), 1e-6, 1 - 1e-6) / (1 - np.clip(X.p.astype(float), 1e-6, 1 - 1e-6)))
    band, TOP = in_band(X.p), 0.9872176051139832
    free = (X.guard == "") & ~X.rule  # a veto or an address check sends a pair to a person, the chain rule joins it: the judge changes neither
    now = ((X.p >= TOP) & (X.guard == "")) | X.rule
    res = {"pairs": len(X), "in_band": int(band.sum()), "in_band_and_free_to_decide": int((band & free).sum()), "joined_today": int(now.sum()), "p_at_least_0.3": int((X.p >= 0.3).sum()), "judges": {}}

    def phones(k):
        r = k & X.rare_phones
        return {"pairs": int(k.sum()), "phones_agree": int((r & X.agree).sum()), "phones_differ": int((r & X.deny).sum())}

    def votes(which, join):
        """The AI judges' majority on the hotel pairs of one label set: what do they say about the pairs that this version joins in addition, and about those it leaves apart?"""
        L = ROOT / "data/processed/labels" / which
        K = pd.read_parquet(L / "key.parquet")
        K = K[K.id.str.startswith("hotel")].set_index("id")
        said = [{i: v["answer"] for i, v in json.loads((L / "our_judge.json").read_text(encoding="utf-8"))["answers"].items()}]
        for f in sorted((L / "answers").glob("*.*")):
            got = {}
            for m in re.findall(r"\{[^{}]*\"id\"[^{}]*\}", f.read_text(encoding="utf-8-sig")):
                try:
                    x = json.loads(m, strict=False)
                    got[x["id"]] = str(x["answer"]).lower()
                except (ValueError, KeyError):
                    pass
            said.append(got)
        at = {tuple(sorted(c)): j for c, j in zip(zip(X.code_a, X.code_b), join)}
        out = {"joined, judges agree": 0, "joined, judges do not": 0, "apart, judges agree": 0, "apart, judges would join": 0, "cannot tell": 0, "pair not a candidate": 0}
        for i, r in K.iterrows():
            v = [s[i] == "same" for s in said if i in s and s[i] != "unsure"]
            j = at.get(tuple(sorted((str(r.a), str(r.b)))))
            if j is None:
                out["pair not a candidate"] += 1
            elif not v or sum(v) * 2 == len(v):
                out["cannot tell"] += 1
            else:
                yes = sum(v) * 2 > len(v)
                out[("joined, " if j else "apart, ") + (("judges agree" if yes else "judges do not") if j else ("judges would join" if yes else "judges agree"))] += 1
        return out

    SETS = ["first"] + (["second"] if a.second else [])
    res["today"] = {"joined": phones(now), "ai_judges": {w: votes(w, now) for w in SETS}}
    for j in a.judge:
        X = X.drop(columns=[c for c in X if c == j]).merge(pd.read_parquet(D / f"tbo_{j}.parquet").rename(columns={"logit": j}), on=["code_a", "code_b"], how="left", validate="1:1")
        s = S[j]
        z = X.p.to_numpy(float).copy()
        z[band] = np.mean([lgb.Booster(model_str=m).predict(X.loc[band, s["columns"]]) for m in s["models"]], axis=0)
        r = res["judges"][j] = {}
        for nme, bar in {"today's bar": TOP, **{f"{t} precision on open data": b for t, b in s["bars"].items()}}.items():
            join = now | (band & free & (z >= bar))
            r[nme] = {"bar": bar, "joined": int(join.sum()), "new": phones(join & ~now), "ai_judges": {w: votes(w, join) for w in SETS}}
        # today's model with a lower bar that joins as many new pairs: is the judge's choice better than simply daring more?
        n, k = r["0.95 precision on open data"]["new"]["pairs"], np.asarray(band & free)
        m = np.zeros(len(X), bool)
        m[np.flatnonzero(k)[np.argsort(-X.p.to_numpy()[k], kind="stable")][:n]] = True
        r["today's model daring as much as the 0.95 bar"] = {"new": phones(pd.Series(m)), "ai_judges": {w: votes(w, now | m) for w in SETS}}
        print(j, json.dumps(r, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "judges"}, indent=1))
    (ROOT / a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
