"""Canonical hotel IDs that survive a rebuild.

`HotelIndex.cluster` labels every record with the union-find root of its group. That number is a row position, so it changes whenever a
supplier file adds, drops or reorders a record: after a 15-day refresh almost every hotel would get a new number. Everything downstream keys
on the hotel ID (the room dictionary, bookings and their audit trail, reports, a crosswalk to a mapping vendor), so the ID has to carry over.

carry_over(previous registry, this run's record keys and groups) gives every group an ID:

  1. For every pair (group of this run, ID of the last run), count the records they share. A record is a supplier code: `source:code`.
  2. Strongest pairs first, each ID goes to at most one group and each group takes at most one ID. Strongest means: more shared records,
     then a larger share of the old hotel, then a larger share of the new group, then the older ID; the rest of the order is by key, so the
     answer never depends on the order the records arrive in.
  3. A group that takes no ID gets a new one, made from a hash of its smallest record key. An ID is never issued twice, so a retired ID is
     never given to a different hotel.
  4. An ID that is not carried over is retired. If some of its records are still listed it points to the hotel that holds most of them
     (`merged`), the way a mapping vendor reports a merged property; if none is, it is `gone`. `resolve` follows these pointers.

Guarantees (tests/test_stable_ids.py): the same groups give the same IDs whatever the record order and group labels; a hotel whose records did
not change keeps its ID whatever happens around it; no ID is issued twice. No model and no threshold is involved: this only names the groups
that scale.py and the rules have already formed.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"   # Crockford base 32: no I, L, O or U, so an ID read out over the phone is not misheard
PREFIX = "CH"
ID_COLUMNS = ["hotel_id", "seq", "status", "born", "retired", "redirect", "why"]


def mint(seed: str, taken) -> str:
    """A new ID from a hash of `seed` (10 characters, 50 bits), salted until it is not in `taken`."""
    salt = 0
    while True:
        v = int.from_bytes(hashlib.blake2b(f"{seed}#{salt}".encode(), digest_size=8).digest(), "big") >> 14
        cid = PREFIX + "".join(ALPHABET[(v >> (5 * k)) & 31] for k in range(9, -1, -1))
        if cid not in taken:
            return cid
        salt += 1


@dataclass
class Registry:
    """What one run hands to the next.

    records  key -> hotel_id, one row per supplier code listed in this run
    ids      every ID ever issued: hotel_id, seq (issue order), status (active | retired), born and retired (run labels), redirect, why
    run      label of the run that made it
    """
    records: pd.DataFrame
    ids: pd.DataFrame
    run: str

    def save(self, folder) -> None:
        from pathlib import Path
        p = Path(folder)
        p.mkdir(parents=True, exist_ok=True)
        self.records.to_parquet(p / "records.parquet", index=False)
        self.ids.to_parquet(p / "ids.parquet", index=False)
        (p / "run.txt").write_text(self.run, encoding="utf-8")

    @classmethod
    def load(cls, folder) -> "Registry":
        from pathlib import Path
        p = Path(folder)
        return cls(pd.read_parquet(p / "records.parquet"), pd.read_parquet(p / "ids.parquet"), (p / "run.txt").read_text(encoding="utf-8").strip())

    def resolve(self, hotel_id: str) -> str:
        """The active ID a (possibly retired) ID now stands for, or '' when its hotel is gone."""
        red = dict(zip(self.ids["hotel_id"], self.ids["redirect"]))
        status = dict(zip(self.ids["hotel_id"], self.ids["status"]))
        seen = set()
        while hotel_id and status.get(hotel_id) == "retired" and hotel_id not in seen:
            seen.add(hotel_id)
            hotel_id = red.get(hotel_id, "")
        return hotel_id if status.get(hotel_id) == "active" else ""


def _groups(keys, groups) -> pd.DataFrame:
    """key, g (the group's smallest key, so the group label the caller used does not matter), size."""
    cur = pd.DataFrame({"key": pd.Series(keys, dtype=str).to_numpy(), "label": np.asarray(groups)})
    if cur["key"].duplicated().any():
        raise ValueError("a record key is listed twice in one run")
    cur["g"] = cur.groupby("label")["key"].transform("min")
    cur["size"] = cur.groupby("g")["key"].transform("size")
    return cur[["key", "g", "size"]]


def first_run(keys, groups, run: str = "run1") -> Registry:
    """IDs for a first build: every group gets a new one."""
    reg, _, _ = carry_over(None, keys, groups, run)
    return reg


def carry_over(prev: Registry | None, keys, groups, run: str):
    """IDs for this run's groups, carried over from `prev` where the records agree.

    keys    one key per record of this run (supplier and code, e.g. "tbo:1234567")
    groups  any label per record; records with the same label are one hotel
    Returns (registry for the next run, events per ID, counts).
    """
    cur = _groups(keys, groups)
    gsize = cur.drop_duplicates("g").set_index("g")["size"]
    if prev is None:
        prev = Registry(pd.DataFrame({"key": pd.Series([], dtype=str), "hotel_id": pd.Series([], dtype=str)}), pd.DataFrame({c: [] for c in ID_COLUMNS}), "")
    ids = prev.ids.copy()
    taken = set(ids["hotel_id"])
    active_prev = ids.loc[ids["status"] == "active", ["hotel_id", "seq"]]
    old_size = prev.records.groupby("hotel_id").size()

    # 1. shared records of every (group, previous ID)
    both = cur.merge(prev.records, on="key", how="inner")
    pairs = both.groupby(["g", "hotel_id"]).size().rename("n").reset_index()
    pairs["old_share"] = pairs["n"] / pairs["hotel_id"].map(old_size).to_numpy()
    pairs["new_share"] = pairs["n"] / pairs["g"].map(gsize).to_numpy()
    pairs["seq"] = pairs["hotel_id"].map(active_prev.set_index("hotel_id")["seq"]).to_numpy()
    pairs = pairs.sort_values(["n", "old_share", "new_share", "seq", "hotel_id", "g"], ascending=[False, False, False, True, True, True], kind="stable")

    # 2. strongest first; a pair alone on both sides cannot clash with another, so only the rest needs the loop
    alone = ~pairs["g"].duplicated(keep=False) & ~pairs["hotel_id"].duplicated(keep=False)
    got = dict(zip(pairs.loc[alone, "g"], pairs.loc[alone, "hotel_id"]))
    used = set(got.values())
    for g, h in zip(pairs.loc[~alone, "g"].to_numpy(), pairs.loc[~alone, "hotel_id"].to_numpy()):
        if g not in got and h not in used:
            got[g] = h
            used.add(h)

    # 3. new IDs, in key order so the salts do not depend on anything else
    seq = int(ids["seq"].max()) + 1 if len(ids) else 0
    biggest_from = pairs.drop_duplicates("g").set_index("g")["hotel_id"]     # for a split: the old ID most of the group came from
    fresh = sorted(set(gsize.index) - set(got))
    born_ids, born_why = [], []
    for g in fresh:
        cid = mint(g, taken)
        taken.add(cid)
        got[g] = cid
        born_ids.append(cid)
    src = biggest_from.reindex(fresh).fillna("").to_numpy(dtype=object) if fresh else np.array([], dtype=object)
    cur["hotel_id"] = cur["g"].map(got)

    # 4. what happened to every previous ID
    act = active_prev["hotel_id"].to_numpy(dtype=object)
    act_set = set(act)
    carried = pd.Series({h: g for g, h in got.items() if h in act_set}, dtype=object)
    n_of = pairs.set_index(["g", "hotel_id"])["n"]
    kept = pd.DataFrame({"hotel_id": carried.index.to_numpy(dtype=object), "g": carried.to_numpy(dtype=object)})
    if len(kept):
        n = n_of.reindex(pd.MultiIndex.from_arrays([kept["g"], kept["hotel_id"]])).to_numpy()
        same = (n == kept["hotel_id"].map(old_size).to_numpy()) & (n == kept["g"].map(gsize).to_numpy())
        kept["event"] = np.where(same, "kept", "kept, records changed")
    else:
        kept["event"] = []
    holds = pairs.sort_values(["hotel_id", "n", "g"], ascending=[True, False, True], kind="stable").drop_duplicates("hotel_id").set_index("hotel_id")["g"]
    lost = pd.Series(act, dtype=object)
    lost = lost[~lost.isin(kept["hotel_id"])].reset_index(drop=True)
    to = lost.map(holds).map(got)
    merged = to.notna()
    retire = pd.DataFrame({"hotel_id": lost.to_numpy(dtype=object), "redirect": to.fillna("").to_numpy(dtype=object)})
    retire["why"] = np.where(merged, "merged into " + retire["redirect"], "gone: none of its codes is listed")
    if len(retire):
        m = ids["hotel_id"].isin(retire["hotel_id"])
        r = retire.set_index("hotel_id")
        ids.loc[m, "status"] = "retired"
        ids.loc[m, "retired"] = run
        ids.loc[m, "redirect"] = ids.loc[m, "hotel_id"].map(r["redirect"]).to_numpy()
        ids.loc[m, "why"] = ids.loc[m, "hotel_id"].map(r["why"]).to_numpy()
    if fresh:
        born = pd.DataFrame({"hotel_id": born_ids, "seq": np.arange(seq, seq + len(fresh), dtype=np.int64), "status": "active", "born": run, "retired": "",
                             "redirect": "", "why": np.where(src != "", "split from " + src.astype(str), "new")})
        ids = pd.concat([ids, born], ignore_index=True) if len(ids) else born
    ids = ids[ID_COLUMNS].astype({"seq": np.int64})
    ev = pd.concat([kept[["hotel_id", "event"]].assign(other=""),
                    pd.DataFrame({"hotel_id": retire["hotel_id"], "event": np.where(merged, "merged", "gone"), "other": retire["redirect"]}),
                    pd.DataFrame({"hotel_id": born_ids, "event": np.where(src != "", "split", "new"), "other": src})], ignore_index=True)
    counts = {"records": len(cur), "records_in_both_runs": len(both), "records_new": len(cur) - len(both), "records_gone": len(prev.records) - len(both),
              "hotels": int(len(gsize)), **{f"ids_{k}": int(v) for k, v in ev["event"].value_counts().items()}}
    reg = Registry(cur[["key", "hotel_id"]].sort_values("key", kind="stable").reset_index(drop=True), ids, run)
    return reg, ev, counts


def churn(prev_records: pd.DataFrame, cur_records: pd.DataFrame, id_col: str = "hotel_id") -> dict:
    """How many records listed in both runs changed hotel ID, and how many of the old run's hotels kept theirs.

    Works for any ID scheme (carried-over IDs, union-find roots, smallest keys), so the schemes can be compared on the same runs.
    `unchanged_hotels_kept`: of the old hotels whose records form exactly the same group in the new run, the share whose ID is the same.
    """
    a = prev_records[["key", id_col]].rename(columns={id_col: "a"}).astype({"a": str})
    b = cur_records[["key", id_col]].rename(columns={id_col: "b"}).astype({"b": str})
    m = a.merge(b, on="key", how="inner")
    changed = m["a"] != m["b"]
    size_a, size_b = a.groupby("a").size(), b.groupby("b").size()
    per = m.groupby("a").agg(n=("key", "size"), groups=("b", "nunique"), b=("b", "first"))
    same = per[(per["groups"] == 1) & (per["n"] == size_a.reindex(per.index).to_numpy()) & (per["n"] == size_b.reindex(per["b"]).to_numpy())]
    # an old ID that is still in use but now names a hotel holding none of its old codes: a stored booking or report would point at another hotel
    still = size_a.index[size_a.index.isin(size_b.index)]
    shared = m.loc[~changed, "a"].unique()
    reused = int((~still.isin(shared)).sum())
    return {"records_in_both": int(len(m)), "records_changed_id": int(changed.sum()), "records_changed_share": float(changed.mean()) if len(m) else 0.0,
            "old_hotels": int(len(size_a)), "old_hotels_whose_id_is_still_used": float(len(still) / len(size_a)) if len(size_a) else 0.0,
            "old_ids_now_naming_another_hotel": reused, "old_ids_now_naming_another_hotel_share": float(reused / len(size_a)) if len(size_a) else 0.0,
            "unchanged_hotels": int(len(same)), "unchanged_hotels_kept": float((same.index == same["b"]).mean()) if len(same) else 1.0}
