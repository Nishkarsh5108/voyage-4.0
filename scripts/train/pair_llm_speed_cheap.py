"""Speed of the control without a language model: string comparisons of every field plus a tree model, on the laptop's CPU. Run it alone on an idle machine.

Real uncertain pairs of the open data. Three runs, the median counts. Output: one more entry in reports/models/pair_llm_speed.json
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_speed_cheap.py
"""
import json
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.pair_llm import CHEAP, cheap_features, in_band  # noqa: E402

N = 100_000
load = psutil.cpu_percent(3)
E = ROOT / "data/interim/pair_llm/export"
P = pd.read_parquet(E / "extra.parquet")
P = P[in_band(P.p)].sample(N, random_state=1).reset_index(drop=True)
R = pd.read_parquet(E / "records.parquet").set_index("id")
M = lgb.Booster(model_file=str(ROOT / "data/processed/pair_llm/cheap_fields_rivals.lgb"))
cheap_features(R.loc[P.a[:500]], R.loc[P.b[:500]])  # warm up
times = []
for _ in range(3):
    t = time.perf_counter()
    C = cheap_features(R.loc[P.a], R.loc[P.b])
    C[:, CHEAP.index("kind_a")] = C[:, CHEAP.index("kind_b")] = 0
    z = M.predict(pd.concat([P, pd.DataFrame(C, columns=CHEAP)], axis=1)[M.feature_name()], num_threads=12)
    times.append(time.perf_counter() - t)
assert np.isfinite(z).all()
v = N / float(np.median(times))
res = {"pairs": N, "device": "cpu", "seconds": [round(t, 2) for t in times], "pairs_per_second": round(v, 1), "hours_per_million_pairs": round(1e6 / v / 3600, 3), "parameters_million": 0, "gpu_memory_gb": None,
       "cpu_load_before_percent": load}
f = ROOT / "reports/models/pair_llm_speed.json"
old = json.loads(f.read_text(encoding="utf-8"))
old["cheap control, no language model, laptop CPU"] = res
f.write_text(json.dumps(old, indent=1), encoding="utf-8")
print(json.dumps(res))
