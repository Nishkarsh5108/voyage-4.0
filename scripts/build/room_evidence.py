"""Checks every room group of every TBO hotel against photos and stated sizes, which the model is not shown when it groups names, and splits the groups
they speak against. No step waits for a person.

Input : data/processed/room_books.pkl, data/interim/tbo_rooms.parquet, data/processed/tbo_canonical.parquet (optional)
Output: data/processed/room_evidence.pkl (per hotel, local only), reports/models/room_evidence.json (counts only), room_books.pkl with the splits (not with --blind)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\room_evidence.py [--blind]
The dictionary in use lets stated sizes stop a merge, so sizes can hardly contradict it afterwards. --blind checks the version built without
sizes (room_books.py --blind) and is the number to quote for how often the evidence disagrees with the model.
"""
import argparse
import hashlib
import json
import pickle
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.roomgroup import family_key, split_perks  # noqa: E402
from canon.rooms import parse_room  # noqa: E402
from canon.serve import capacity, split_off  # noqa: E402
from canon.verify import check_hotel, split as take_apart, summary  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--blind", action="store_true")
TAG = "_blind" if ap.parse_args().blind else ""
D = pickle.load(open(ROOT / f"data/processed/room_books{TAG}.pkl", "rb"))
R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "name", "ft", "imgs"])
R["cid"] = [D["hotels"][("tbo", c)] for c in R["code"]]
out, vague_n, names_n = {}, 0, 0
splits = D.setdefault("splits", [])  # (hotel, family, new family); kept in the file, so running this twice gives the same counts
split = lambda c: "test" if int(hashlib.md5(c.encode()).hexdigest()[:8], 16) % 100 >= 75 else "other"  # noqa: E731  same split as room_truth.py
for cid, g in R.groupby("cid", sort=True):
    B = D["books"][cid]

    def family_of(n, B=B):
        f = B.slots[B.by_name[n.lower()]][0]
        return None if B.family_titles[f].endswith("type not stated") else f

    def key_of(n, B=B):
        p = parse_room(split_perks(n)[0])
        return family_key(p, capacity(p), B.own)

    distinct = g["name"].unique()
    vague_n += sum(family_of(n) is None for n in distinct)
    names_n += len(distinct)
    entries = list(zip(g["name"], g["ft"], g["imgs"]))
    out[cid] = check_hotel(entries, family_of, key_of)
    if not TAG:
        for f in [f for f, v in out[cid].items() if v["verdict"] == "conflict"]:
            v = out[cid][f]
            splits += [(cid, f, split_off(B, sorted(n for i in part for n in v["parts"][i]["names"]))) for part in take_apart(v)[1:]]
            out[cid] = check_hotel(entries, family_of, key_of)
with open(ROOT / f"data/processed/room_evidence{TAG}.pkl", "wb") as fh:
    pickle.dump(out, fh, protocol=5)
if not TAG:
    with open(ROOT / "data/processed/room_books.pkl", "wb") as fh:
        pickle.dump(D, fh, protocol=5)
res = {"hotels": len(out), "split_by_rule": len(splits), "distinct_names": names_n, "names_without_a_stated_type": vague_n, "all": summary(out.values()),
       "test_hotels_only": summary(v for c, v in out.items() if split(c) == "test")}
for part in ("all", "test_hotels_only"):  # of the groups that join different wording and that photos or sizes can judge, how many are contradicted?
    V = [v for c, H in out.items() if part == "all" or split(c) == "test" for v in H.values()]
    wide = [v for v in V if len(v["parts"]) > 1]
    res[part]["groups_joining_different_wording"] = len(wide)
    res[part]["of_those_checkable"] = sum(bool(v["links"] or v["against"]) for v in wide)
    res[part]["of_those_contradicted"] = sum(bool(v["against"]) for v in wide)
    res[part]["groups_with_two_sizes"] = sum(bool(v["inside"]) for v in V)
    res[part]["groups_of_one_wording_with_any_size"] = sum(len(v["parts"]) == 1 and v["names"] > 1 and v["parts"][0]["size"] > 0 for v in V)
(ROOT / f"reports/models/room_evidence{TAG}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
