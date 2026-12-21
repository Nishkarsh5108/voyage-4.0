"""Hotel ID churn between two real builds: Canon run on two Overture releases at world size, with the same OpenStreetMap download.

Each build is scripts/train/scale_benchmark.py's whole run (its own model, trained on its own release), so the churn here is that of a
full rebuild from new data, the dearest case. Three ID schemes are compared on the same two builds:
  carried over            canon/stable_ids.py: the ID passes to the new hotel holding most of its codes
  union-find root (today) the label scale_benchmark.py writes, a row position
  smallest code           the smallest supplier code of the hotel
Keys are "overture:<GERS id>" and "osm:<object>"; a code whose ID Overture changed between releases counts as one gone and one new.

Input : two clusters.parquet written by scale_benchmark.py (source, src_id, canonical), the older one first
Output: one JSON, counts only
Usage : python scripts/train/stable_ids_releases.py --old A/clusters.parquet --new B/clusters.parquet --labels 2026-11-19.0 2026-12-17.0 --out metrics.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve()
for up in (HERE.parents[0], HERE.parents[2]):
    if (up / "canon").exists():
        sys.path.insert(0, str(up))
        break
from canon.stable_ids import carry_over, churn, first_run  # noqa: E402

SOURCES = np.array(["overture:", "osm:"], dtype=object)


def table(path) -> pd.DataFrame:
    d = pd.read_parquet(path)
    key = SOURCES[d["source"].to_numpy().astype(int)] + d["src_id"].astype(str).to_numpy(dtype=object)
    t = pd.DataFrame({"key": key, "root": d["canonical"].astype(np.int64).to_numpy()})
    t["smallest"] = t.groupby("root")["key"].transform("min")
    return t


def changed_hotels_share(b1: pd.DataFrame, b2: pd.DataFrame) -> float:
    """Share of codes in both builds whose hotel's codes changed at all: no scheme can keep every one of these on its old ID."""
    m = b1[["key", "root"]].merge(b2[["key", "root"]], on="key", suffixes=("1", "2"))
    s1, s2 = b1.groupby("root").size(), b2.groupby("root").size()
    n = m.groupby(["root1", "root2"])["key"].transform("size").to_numpy()
    same = (s1.reindex(m["root1"]).to_numpy() == n) & (s2.reindex(m["root2"]).to_numpy() == n)
    return float(1 - same.mean()) if len(m) else 0.0


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--labels", nargs=2, default=["old", "new"], help="names of the two builds, e.g. the Overture releases")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    b1, b2 = table(a.old), table(a.new)
    k1, k2 = set(b1["key"]), set(b2["key"])
    both = k1 & k2
    res = {"what": "hotel ID churn between two real builds of Canon, one per Overture release, same OpenStreetMap download; each build trains its own model",
           "builds": a.labels,
           "records": {"old": len(b1), "new": len(b2), "in_both": len(both), "only_old": len(k1 - k2), "only_new": len(k2 - k1),
                       "overture_in_both": sum(k.startswith("overture:") for k in both), "osm_in_both": sum(k.startswith("osm:") for k in both)},
           "hotels": {"old": int(b1["root"].nunique()), "new": int(b2["root"].nunique())},
           "machine": {"cpu": platform.processor() or platform.machine(), "cpu_threads": os.cpu_count(), "python": platform.python_version()}}

    t = time.perf_counter()
    reg1 = first_run(b1["key"].to_numpy(), b1["root"].to_numpy(), a.labels[0])
    t1 = time.perf_counter()
    reg2, ev, counts = carry_over(reg1, b2["key"].to_numpy(), b2["root"].to_numpy(), a.labels[1])
    t2 = time.perf_counter()
    res["seconds"] = {"first_ids": t1 - t, "carry_over": t2 - t1}
    res["events"] = {k: int(v) for k, v in counts.items()}
    res["schemes"] = {"carried over": churn(reg1.records, reg2.records),
                      "union-find root (today)": churn(b1.rename(columns={"root": "hotel_id"}), b2.rename(columns={"root": "hotel_id"})),
                      "smallest code": churn(b1.drop(columns="root").rename(columns={"smallest": "hotel_id"}),
                                             b2.drop(columns="root").rename(columns={"smallest": "hotel_id"}))}
    res["codes_in_hotels_whose_codes_changed"] = changed_hotels_share(b1, b2)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1), flush=True)
    return res


if __name__ == "__main__":
    main()
