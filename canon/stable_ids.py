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


def first_run(keys, groups, run: str = "run1") -> Registry:
    """IDs for a first build: every group gets a new one."""
    reg, _, _ = carry_over(None, keys, groups, run)
    return reg


def carry_over(prev: Registry | None, keys, groups, run: str):
    """IDs for this run's groups, carried over from `prev` where the records agree.

    keys    one key per record of this run (supplier and code, e.g. "tbo:1234567")
    groups  any label per record; records with the same label are one hotel
    Returns (registry for the next run, events per ID, counts).
    Keys, groups and IDs are turned into integers once; the rest is array work, so a world-sized run takes seconds, not minutes.
    """
    keys = np.asarray(pd.Series(keys, dtype=object).astype(str), dtype=object)
    if prev is None:
        prev = Registry(pd.DataFrame({"key": pd.Series([], dtype=object), "hotel_id": pd.Series([], dtype=object)}), pd.DataFrame({c: [] for c in ID_COLUMNS}), "")
    pk = prev.records["key"].to_numpy(dtype=object)
    ph = prev.records["hotel_id"].to_numpy(dtype=object)
    code, uniq = pd.factorize(np.concatenate([keys, pk]), sort=True)       # sorted, so "smallest key" means the same in every run
    ck, pc = code[: len(keys)], code[len(keys):]
    if len(np.unique(ck)) != len(ck):
        raise ValueError("a record key is listed twice in one run")
    lab = pd.factorize(np.asarray(groups))[0]
    gmin = np.full(lab.max() + 1 if len(lab) else 0, np.iinfo(np.int64).max, dtype=np.int64)
    np.minimum.at(gmin, lab, ck)
    gk, gi = np.unique(gmin[lab], return_inverse=True)                     # group index, ordered by the group's smallest key
    G = len(gk)
    gsize = np.bincount(gi, minlength=G)

    ids = prev.ids.copy()
    hc, huniq = pd.factorize(ph)
    H = len(huniq)
    old_size = np.bincount(hc, minlength=H)
    seq_of = ids.set_index("hotel_id")["seq"].reindex(huniq).to_numpy(dtype=np.int64) if H else np.zeros(0, dtype=np.int64)

    # 1. shared records of every (group, previous ID)
    h_of_key = np.full(len(uniq), -1, dtype=np.int64)
    h_of_key[pc] = hc
    hcur = h_of_key[ck]
    both = hcur >= 0
    pair, n = np.unique(gi[both].astype(np.int64) * max(H, 1) + hcur[both], return_counts=True)
    Pg, Ph = pair // max(H, 1), pair % max(H, 1)
    order = np.lexsort((Pg, seq_of[Ph], -n / gsize[Pg], -n / old_size[Ph], -n))
    Pg, Ph, n = Pg[order], Ph[order], n[order]

    # 2. strongest first; a pair alone on both sides cannot clash with another, so only the rest needs the loop
    got = np.full(G, -1, dtype=np.int64)
    used = np.zeros(H, dtype=bool)
    alone = (np.bincount(Pg, minlength=G)[Pg] == 1) & (np.bincount(Ph, minlength=H)[Ph] == 1)
    got[Pg[alone]] = Ph[alone]
    used[Ph[alone]] = True
    for g, h in zip(Pg[~alone].tolist(), Ph[~alone].tolist()):
        if got[g] < 0 and not used[h]:
            got[g] = h
            used[h] = True

    # 3. new IDs, in key order so the salts do not depend on anything else
    taken = set(ids["hotel_id"])
    fresh = np.flatnonzero(got < 0)
    first = np.full(G, -1, dtype=np.int64)                                   # for a split: the old ID most of the group came from
    fg, fi = np.unique(Pg, return_index=True)
    first[fg] = Ph[fi]
    born = []
    for g in fresh.tolist():
        cid = mint(uniq[gk[g]], taken)
        taken.add(cid)
        born.append(cid)
    name = np.empty(G, dtype=object)
    carried_g = np.flatnonzero(got >= 0)
    name[carried_g] = huniq[got[carried_g]]
    name[fresh] = born
    src = np.array([huniq[h] if h >= 0 else "" for h in first[fresh].tolist()], dtype=object)

    # 4. what happened to every previous ID
    n_got = np.zeros(G, dtype=np.int64)
    key_got = got[Pg] == Ph
    n_got[Pg[key_got]] = n[key_got]
    same = (n_got[carried_g] == old_size[got[carried_g]]) & (n_got[carried_g] == gsize[carried_g])
    hold = np.full(H, -1, dtype=np.int64)                                    # the group that holds most of an old ID's codes
    o2 = np.lexsort((Pg, -n, Ph))
    hh, hi = np.unique(Ph[o2], return_index=True)
    hold[hh] = Pg[o2][hi]
    lost = np.flatnonzero(~used)
    to = np.array([name[hold[h]] if hold[h] >= 0 else "" for h in lost.tolist()], dtype=object)
    lost_ids = np.asarray(huniq, dtype=object)[lost]
    if len(lost):
        r = pd.DataFrame({"redirect": to, "why": np.where(to != "", "merged into " + to.astype(str), "gone: none of its codes is listed")}, index=lost_ids)
        m = ids["hotel_id"].isin(r.index).to_numpy()
        ids.loc[m, "status"] = "retired"
        ids.loc[m, "retired"] = run
        ids.loc[m, "redirect"] = r["redirect"].reindex(ids.loc[m, "hotel_id"]).to_numpy()
        ids.loc[m, "why"] = r["why"].reindex(ids.loc[m, "hotel_id"]).to_numpy()
    if len(fresh):
        seq = int(ids["seq"].max()) + 1 if len(ids) else 0
        new = pd.DataFrame({"hotel_id": born, "seq": np.arange(seq, seq + len(fresh), dtype=np.int64), "status": "active", "born": run, "retired": "",
                            "redirect": "", "why": np.where(src != "", "split from " + src.astype(str), "new")})
        ids = pd.concat([ids, new], ignore_index=True) if len(ids) else new
    ids = ids[ID_COLUMNS].astype({"seq": np.int64})
    ev = pd.concat([pd.DataFrame({"hotel_id": name[carried_g], "event": np.where(same, "kept", "kept, records changed"), "other": ""}),
                    pd.DataFrame({"hotel_id": lost_ids, "event": np.where(to != "", "merged", "gone"), "other": to}),
                    pd.DataFrame({"hotel_id": born, "event": np.where(src != "", "split", "new"), "other": src})], ignore_index=True)
    nb = int(both.sum())
    counts = {"records": len(keys), "records_in_both_runs": nb, "records_new": len(keys) - nb, "records_gone": len(pk) - nb, "hotels": int(G),
              **{f"ids_{k}": int(v) for k, v in ev["event"].value_counts().items()}}
    o = np.argsort(ck, kind="stable")
    reg = Registry(pd.DataFrame({"key": keys[o], "hotel_id": name[gi[o]]}), ids, run)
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
