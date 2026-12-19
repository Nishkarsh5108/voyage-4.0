"""How fast does a judge read pairs on the laptop, and what would a million pairs cost? Run it alone on an idle machine; the load before the run is written next to the result.

Real uncertain pairs of the open data's development tiles, in their natural mix of lengths. Tokenising is part of the time. Three runs, the median counts.
Output: reports/models/pair_llm_speed.json (one entry per judge and device)
Usage : .venv-llm\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_speed.py --judge student_small --folder data/processed/pair_llm/student_small --pairs 20000 [--device cpu] [--base ID --four-bit]
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.pair_llm import Judge, fields, in_band, metres, say  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--judge", required=True)
ap.add_argument("--folder", required=True)
ap.add_argument("--base", default="")
ap.add_argument("--four-bit", action="store_true")
ap.add_argument("--device", default="")
ap.add_argument("--pairs", type=int, default=20_000)
ap.add_argument("--batch", type=int, default=128)
a = ap.parse_args()
import torch  # noqa: E402

try:
    import psutil
    load = psutil.cpu_percent(3)
except ImportError:
    load = None
E = ROOT / "data/interim/pair_llm/export"
P = pd.read_parquet(E / "pairs.parquet", columns=["a", "b", "p", "part", "fold", "f_dist_m"])
P = P[in_band(P.p) & (P.part == 0) & (P.fold == 4)]
P = P.sample(a.pairs, replace=a.pairs > len(P), random_state=1)
R = pd.read_parquet(E / "records.parquet").set_index("id").loc[sorted(set(P.a) | set(P.b)), ["name", "alt", "category", "street", "no", "city", "postcode", "country", "brand", "stars"]]
T = {i: say(fields(*r)) for i, r in zip(R.index, R.itertuples(index=False))}
A, B, D = [T[i] for i in P.a], [T[i] for i in P.b], [metres(d) for d in P.f_dist_m]
J = Judge(ROOT / a.folder, base=a.base, four_bit=a.four_bit, device=a.device)
J.score(A[:500], B[:500], D[:500], batch=a.batch)  # warm up
times = []
for _ in range(3):
    t = time.perf_counter()
    z = J.score(A, B, D, batch=a.batch)
    times.append(time.perf_counter() - t)
assert np.isfinite(z).all()
size = sum(q.numel() for q in J.m.parameters())
res = {"pairs": a.pairs, "device": torch.cuda.get_device_name() if J.dev == "cuda" else "cpu", "torch_threads": torch.get_num_threads(), "seconds": [round(t, 2) for t in times],
       "pairs_per_second": round(a.pairs / float(np.median(times)), 1), "hours_per_million_pairs": round(1e6 / (a.pairs / float(np.median(times))) / 3600, 3),
       "parameters_million": round(size / 1e6, 1), "gpu_memory_gb": round(torch.cuda.max_memory_allocated() / 2**30, 2) if J.dev == "cuda" else None, "cpu_load_before_percent": load}
f = ROOT / "reports/models/pair_llm_speed.json"
old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
old[f"{a.judge}, {'laptop GPU' if J.dev == 'cuda' else 'laptop CPU'}"] = res
f.write_text(json.dumps(old, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
