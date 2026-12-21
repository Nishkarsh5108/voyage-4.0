"""Run beside a mapping vendor: compare Canon's hotel IDs with a vendor's table of supplier codes and property IDs.

A mapping vendor delivers, per supplier code, the property it belongs to (GIATA MultiCodes calls it giataId, Vervotech's mapping export UnicaId).
Canon makes the same kind of table from the same static content (canon/stable_ids.py). This module puts the two side by side.

Tables, one row per supplier code, `key` written "supplier:code":
  canon   key, hotel_id                       Canon's hotels (Registry.records)
  vendor  key, vendor_id                      the vendor's export, read with `read_vendor`
Optional:
  why(key_a, key_b) -> str                    Canon's hard rule against joining two codes, "" if none (canon.scale.veto on the names, canon.address on addresses)
  rooms   hotel_id, room_groups, rate_plans   Canon's room dictionary per hotel, for what Canon adds under a property

`compare` returns the counts and two tables:
  served         one mapping for the search page, made by fixed rules (nobody reviews a queue):
                   both agree                                   as it is
                   vendor joins, a Canon hard rule says apart   the codes Canon keeps apart get their own card: a wrong merge sells the wrong hotel
                   vendor joins, Canon apart with no rule       the vendor's join is kept
                   Canon joins two vendor properties            kept apart, and counted, so the vendor can be told
                   a code the vendor has not mapped             goes where its Canon hotel's other codes went, else to its own Canon hotel
                   a code Canon has no record of                the vendor's property
  disagreements  every code pair the two put differently, with Canon's rule where there is one
"""
from __future__ import annotations

from math import comb

import numpy as np
import pandas as pd


def read_vendor(path, supplier: str, code: str, vendor_id: str, sep: str = ",") -> pd.DataFrame:
    """A vendor export as key, vendor_id. Pass the export's own column names, e.g. vendor_id="UnicaId" or "giataId".

    `path` may also be a DataFrame already read, with those columns as strings."""
    d = path.astype(str) if isinstance(path, pd.DataFrame) else pd.read_csv(path, sep=sep, dtype=str, keep_default_na=False)
    out = pd.DataFrame({"key": d[supplier].str.strip().str.lower() + ":" + d[code].str.strip(), "vendor_id": d[vendor_id].str.strip()})
    out = out[(out["vendor_id"] != "") & ~out["key"].str.endswith(":")]
    if out["key"].duplicated().any():
        raise ValueError("the vendor file maps one supplier code to two properties")
    return out.reset_index(drop=True)


def _pairs_within(sizes) -> int:
    return int(sum(comb(int(n), 2) for n in sizes))


def compare(canon: pd.DataFrame, vendor: pd.DataFrame, why=None, rooms: pd.DataFrame | None = None, max_pairs_per_property: int = 200):
    """Counts, the served mapping and the disagreements between Canon and a vendor."""
    c = canon[["key", "hotel_id"]].astype(str)
    v = vendor[["key", "vendor_id"]].astype(str)
    m = c.merge(v, on="key", how="outer", indicator=True)
    both = m[m["_merge"] == "both"].drop(columns="_merge")
    only_canon = m[m["_merge"] == "left_only"].drop(columns="_merge")
    only_vendor = m[m["_merge"] == "right_only"].drop(columns="_merge")

    # ---- pairs of codes, among codes both map
    pv = _pairs_within(both.groupby("vendor_id").size())
    pc = _pairs_within(both.groupby("hotel_id").size())
    pb = _pairs_within(both.groupby(["vendor_id", "hotel_id"]).size())
    pairs = {"joined_by_vendor": pv, "joined_by_canon": pc, "joined_by_both": pb, "only_vendor_joins": pv - pb, "only_canon_joins": pc - pb,
             "canon_precision_against_vendor": pb / pc if pc else None, "canon_recall_against_vendor": pb / pv if pv else None}

    # ---- properties
    hv = both.groupby("vendor_id")["hotel_id"].nunique()
    vh = both.groupby("hotel_id")["vendor_id"].nunique()
    cell = both.groupby(["vendor_id", "hotel_id"]).size()
    exact = [vid for vid, k in hv.items() if k == 1 and vh[cell.loc[vid].index[0]] == 1]
    props = {"vendor_properties": int(len(hv)), "canon_hotels": int(len(vh)), "reproduced_exactly": len(exact),
             "split_by_canon": int((hv > 1).sum()), "canon_hotels_joining_vendor_properties": int((vh > 1).sum())}

    # ---- disagreements and the served mapping
    rows, served = [], []
    split_off, kept_parts = {}, 0
    for vid, g in both[both["vendor_id"].isin(hv.index[hv > 1])].groupby("vendor_id"):
        parts = g.groupby("hotel_id")["key"].apply(list)
        order = sorted(parts.index, key=lambda h: (-len(parts[h]), h))
        anchor = order[0]
        for h in order[1:]:
            ruled = ""
            n = 0
            for ka in parts[anchor]:
                for kb in parts[h]:
                    r = why(ka, kb) if why else ""
                    if n < max_pairs_per_property:
                        rows.append({"kind": "vendor joins, Canon apart", "vendor_id": vid, "key_a": ka, "key_b": kb, "hotel_a": anchor, "hotel_b": h, "canon_rule": r})
                        n += 1
                    ruled = ruled or r
            if ruled:
                split_off[(vid, h)] = ruled
            else:
                kept_parts += 1
    for hid, g in both[both["hotel_id"].isin(vh.index[vh > 1])].groupby("hotel_id"):
        parts = g.groupby("vendor_id")["key"].apply(list)
        order = sorted(parts.index, key=lambda x: (-len(parts[x]), x))
        for x in order[1:]:
            rows.append({"kind": "Canon joins, vendor apart", "vendor_id": f"{order[0]} + {x}", "key_a": parts[order[0]][0], "key_b": parts[x][0],
                         "hotel_a": hid, "hotel_b": hid, "canon_rule": ""})
    dis = pd.DataFrame(rows, columns=["kind", "vendor_id", "key_a", "key_b", "hotel_a", "hotel_b", "canon_rule"])

    b = both.copy()
    b["rule"] = [split_off.get((x, h), "") for x, h in zip(b["vendor_id"], b["hotel_id"])]
    b["card"] = np.where(b["rule"] != "", "canon:" + b["hotel_id"], "vendor:" + b["vendor_id"])
    b["how"] = np.where(b["rule"] != "", "split by a Canon rule", "vendor")
    served.append(b[["key", "card", "how", "rule"]])
    # a code only Canon maps goes where most of its Canon hotel's other codes went, after the rules above
    major = b.groupby(["hotel_id", "card"]).size().reset_index(name="n").sort_values(["hotel_id", "n", "card"], ascending=[True, False, True])
    major = major.drop_duplicates("hotel_id").set_index("hotel_id")["card"]
    oc = only_canon.copy()
    oc["to"] = oc["hotel_id"].map(major)
    oc["vid"] = oc["to"].where(oc["to"].fillna("").str.startswith("vendor:"))
    oc["card"] = oc["to"].fillna("canon:" + oc["hotel_id"])
    oc["how"] = np.where(oc["vid"].notna(), "not mapped by the vendor; joined to a vendor property by Canon", "not mapped by the vendor; Canon's own hotel")
    oc["rule"] = ""
    served.append(oc[["key", "card", "how", "rule"]])
    ov = only_vendor.copy()
    ov["card"], ov["how"], ov["rule"] = "vendor:" + ov["vendor_id"], "no Canon record", ""
    served.append(ov[["key", "card", "how", "rule"]])
    served = pd.concat(served, ignore_index=True).sort_values("key", kind="stable").reset_index(drop=True)

    split_codes = int((b["rule"] != "").sum())
    rules = b.loc[b["rule"] != "", "rule"].value_counts().to_dict()
    out = {
        "codes": {"canon": int(len(c)), "vendor": int(len(v)), "both": int(len(both)), "only_canon": int(len(only_canon)), "only_vendor": int(len(only_vendor))},
        "pairs": pairs, "properties": props,
        "served": {"cards": int(served["card"].nunique()), "cards_vendor_alone": int(v["vendor_id"].nunique() + only_canon["key"].nunique()),
                   "cards_canon_alone": int(c["hotel_id"].nunique() + only_vendor["key"].nunique()),
                   "codes_split_off_by_a_canon_rule": split_codes, "vendor_properties_split_by_a_canon_rule": int(len({x for x, _ in split_off})),
                   "rules_that_split": {k: int(v_) for k, v_ in rules.items()},
                   "vendor_joins_kept_although_canon_apart": kept_parts,
                   "canon_joins_not_applied": int(props["canon_hotels_joining_vendor_properties"]),
                   "unmapped_codes_joined_to_a_vendor_property": int(oc["vid"].notna().sum()), "unmapped_codes_on_a_canon_card": int(oc["vid"].isna().sum())},
    }
    if rooms is not None and len(rooms):
        r = rooms.set_index("hotel_id")
        hs = both["hotel_id"].unique()
        rr = r.reindex(hs).dropna()
        out["rooms_under_matched_properties"] = {"hotels_with_a_room_dictionary": int(len(rr)), "room_groups": int(rr["room_groups"].sum()),
                                                 "rate_plans": int(rr["rate_plans"].sum()) if "rate_plans" in rr else None}
    return out, served, dis
