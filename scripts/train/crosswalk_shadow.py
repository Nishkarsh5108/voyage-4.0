"""Canon beside a mapping vendor: the crosswalk of canon/crosswalk.py on Dubai's open records, against two SYNTHETIC vendor files.

No vendor's real mapping is available to us, so both vendor files are made here and are marked synthetic everywhere they are reported.

Records    web/static/data/landing.json: Dubai's 5,187 open lodging records and the hotel Canon put each in (real names and pins, Canon's
           published decisions). Canon's IDs come from canon/stable_ids.py. Canon's hard rule is canon/scale.py's `veto` on the names (the
           address rules need addresses, which landing.json does not carry).
Vendor A   "Canon with planted errors": Canon's own hotels, then, at random, with seeds,
             40 wrong joins of two nearby hotels whose names Canon's rule keeps apart ("Block 5" and "Block 6", a flat and its tower),
             20 wrong joins of two nearby hotels with no such rule,
             40 missed joins (one code of a hotel left as a property of its own),
             2 % of codes not mapped (Vervotech states 98 % coverage, see docs/market.md),
             1 % of codes from a supplier Canon has no records of.
           Tests whether the crosswalk finds and settles each kind as its rules say.
Vendor B   "same name within 200 m": an independent simple rule over the same records, to show the report on a mapping Canon did not make.

Usage : python scripts/train/crosswalk_shadow.py [--out reports/models/crosswalk.json]
"""
import argparse
import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.crosswalk import compare  # noqa: E402
from canon.scale import NORMALISE_SQL, HotelIndex, _dist, veto  # noqa: E402
from canon.stable_ids import first_run  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=str(ROOT / "reports/models/crosswalk.json"))
a = ap.parse_args()

L = json.loads((ROOT / "web/static/data/landing.json").read_text(encoding="utf-8"))
SRC = L["sources"]
D = pd.DataFrame({"name": L["name"], "lat": L["lat"], "lon": L["lon"], "src": L["src"], "canon": L["cl"]})
D["key"] = [f"{SRC[s]}:{i:05d}" for i, s in enumerate(D["src"])]
con = duckdb.connect()
con.register("d", D[["name"]])
D["nn"] = con.execute(f"SELECT {NORMALISE_SQL.format(c='name')} FROM d").df().iloc[:, 0].to_numpy()
nn = dict(zip(D["key"], D["nn"]))
keys = D["key"].to_numpy()

reg = first_run(keys, D["canon"].to_numpy(), "dubai")
canon = reg.records
hid = dict(zip(canon["key"], canon["hotel_id"]))


def why(x, y):
    return veto(nn[x], nn[y]) if x in nn and y in nn else ""


I = HotelIndex(D["nn"].to_numpy(), D["lat"].to_numpy(float), D["lon"].to_numpy(float), D["src"].to_numpy(np.int16))
C = I.candidates()
A, B = C["a"], C["b"]
dist = np.array([_dist(D.lat[x], D.lon[x], D.lat[y], D.lon[y]) for x, y in zip(A, B)])
cl = D["canon"].to_numpy()
apart = cl[A] != cl[B]
ruled = np.array([bool(veto(D.nn[x], D.nn[y])) for x, y in zip(A, B)])
RES = {"what": "crosswalk between Canon's Dubai hotels and two SYNTHETIC vendor mappings; no real vendor file was available",
       "records": int(len(D)), "canon_hotels": int(D["canon"].nunique())}

# ------------------------------------------------------------------ vendor A: Canon with planted errors
g = np.random.default_rng(42)
vid = {k: f"V{c:05d}" for k, c in zip(keys, cl)}
taken = set()


def pick(mask, n):
    out = []
    for i in g.permutation(np.flatnonzero(mask)):
        x, y = cl[A[i]], cl[B[i]]
        if x in taken or y in taken:
            continue
        taken.update((x, y))
        out.append(i)
        if len(out) == n:
            break
    return out


planted_rule = pick(apart & ruled & (dist < 300), 40)
planted_plain = pick(apart & ~ruled & (dist < 100), 20)
for i in planted_rule + planted_plain:            # the vendor joins hotel B into hotel A
    va, vb = vid[keys[A[i]]], vid[keys[B[i]]]
    for k in keys[cl == cl[B[i]]]:
        vid[k] = va
sizes = D.groupby("canon").size()
multi = [c for c in sizes.index[sizes >= 2] if c not in taken]
missed = g.choice(multi, 40, replace=False)
missed_keys = []
for c in missed:                                  # the vendor leaves one code of the hotel on its own
    k = sorted(keys[cl == c])[-1]
    vid[k] = f"V-own-{k}"
    missed_keys.append(k)
planted_hotels = {cl[A[i]] for i in planted_rule + planted_plain} | {cl[B[i]] for i in planted_rule + planted_plain}
free = [k for k, c in zip(keys, cl) if k not in set(missed_keys) and c not in planted_hotels]   # planted joins keep their codes in the vendor file
unmapped = set(g.choice(free, int(0.02 * len(keys)), replace=False))
vendor = pd.DataFrame({"key": [k for k in keys if k not in unmapped], "vendor_id": [vid[k] for k in keys if k not in unmapped]})
extra = pd.DataFrame({"key": [f"other:{i:05d}" for i in range(int(0.01 * len(keys)))], "vendor_id": [f"VX{i:05d}" for i in range(int(0.01 * len(keys)))]})
vendor = pd.concat([vendor, extra], ignore_index=True)
out, served, dis = compare(canon, vendor, why=why)
card = dict(zip(served["key"], served["card"]))
found_rule = sum(card[keys[A[i]]] != card[keys[B[i]]] for i in planted_rule)
kept_plain = sum(card[keys[A[i]]] == card[keys[B[i]]] for i in planted_plain)
mapped = set(vendor["key"])
sib = {k: [x for x in keys[cl == cl[np.flatnonzero(keys == k)[0]]] if x != k and x in mapped] for k in unmapped}
with_sib = [k for k in unmapped if sib[k]]
placed = sum(1 for k in with_sib if card[k] == pd.Series([card[x] for x in sib[k]]).mode().sort_values().iloc[0])
RES["vendor_a_planted_errors"] = {
    **out,
    "planted": {"wrong_joins_a_canon_rule_forbids": len(planted_rule), "wrong_joins_without_a_rule": len(planted_plain), "missed_joins": len(missed_keys),
                "codes_not_mapped": len(unmapped), "codes_canon_has_no_record_of": len(extra)},
    "recovered": {"wrong_joins_a_canon_rule_forbids_split_on_the_page": found_rule,
                  "wrong_joins_without_a_rule_left_as_the_vendor_has_them": kept_plain,
                  "missed_joins_listed_as_canon_joins_not_applied": int(sum(1 for k in missed_keys if card[k] == f"vendor:V-own-{k}")),
                  "unmapped_codes": len(unmapped), "unmapped_codes_whose_canon_hotel_has_mapped_codes": len(with_sib),
                  "of_those_placed_with_those_codes": int(placed), "unmapped_codes_alone_in_their_canon_hotel": len(unmapped) - len(with_sib)},
    "rules_seen_in_planted_joins": pd.Series([veto(D.nn[A[i]], D.nn[B[i]]) for i in planted_rule]).value_counts().to_dict()}
print("vendor A", json.dumps(RES["vendor_a_planted_errors"]["recovered"]), json.dumps(RES["vendor_a_planted_errors"]["served"]), flush=True)

# ------------------------------------------------------------------ vendor B: same normalised name within 200 m
same = (I.name_h[A] == I.name_h[B]) & (dist <= 200)
parent = np.arange(len(D))


def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


for x, y in zip(A[same], B[same]):
    rx, ry = find(x), find(y)
    if rx != ry:
        parent[max(rx, ry)] = min(rx, ry)
vb = pd.DataFrame({"key": keys, "vendor_id": [f"N{find(i):05d}" for i in range(len(D))]})
out_b, served_b, dis_b = compare(canon, vb, why=why)
RES["vendor_b_same_name_within_200m"] = {**out_b, "what": "SYNTHETIC vendor: two codes are one property when their normalised names are equal and the pins are at most 200 m apart"}
print("vendor B", json.dumps(out_b["pairs"]), json.dumps(out_b["served"]), flush=True)

Path(a.out).write_text(json.dumps(RES, indent=1, default=int), encoding="utf-8")
print("written", a.out)
