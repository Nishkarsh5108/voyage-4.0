"""Ten typical mistakes of the heavier judge on the test tiles, public data only (Overture and OpenStreetMap), after the test part has been opened by pair_llm_report.py open.

Five pairs it would join although phone or website say otherwise, five it would keep apart although they agree. Taken at fixed ranks among the most confident mistakes, not picked by hand.
Input : data/interim/pair_llm/{final_scores.parquet,export/records.parquet}
Output: reports/models/pair_llm_mistakes.json
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_mistakes.py --version "<name of the final candidate>"
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.pair_llm import fields, metres, say  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--version", required=True)
ap.add_argument("--rehearse", action="store_true", help="try it on the rehearsal scores; nothing is written to reports/")
a = ap.parse_args()
D = ROOT / "data/interim/pair_llm"
F = pd.read_parquet(D / ("rehearsal_scores.parquet" if a.rehearse else "final_scores.parquet"))
bar = json.loads((D / "rehearsal.json" if a.rehearse else ROOT / "reports/models/pair_llm.json").read_text(encoding="utf-8"))["results"][a.version]["threshold"]
R = pd.read_parquet(D / "export/records.parquet").set_index("id")
text = lambda i: say(fields(*R.loc[i, ["name", "alt", "category", "street", "no", "city", "postcode", "country", "brand", "stars"]]))  # noqa: E731
F = F[F.band]
out = {"joined, but phone or website differ": F[(F[a.version] >= bar) & (F.y == 0)].sort_values(a.version, ascending=False),
       "kept apart, but phone or website agree": F[(F[a.version] < bar) & (F.y == 1)].sort_values(a.version)}
res = {"version": a.version, "counts": {k: len(v) for k, v in out.items()}, "examples": {}}
for k, v in out.items():
    v = v.iloc[np.linspace(0, len(v) - 1, 12).astype(int)[1:11:2]] if len(v) >= 12 else v.head(5)
    res["examples"][k] = [{"a": text(r.a), "b": text(r.b), "pins_apart": metres(r.f_dist_m), "today": round(float(r.p), 3), "with_the_judge": round(float(getattr(r, "score")), 3)}
                          for r in v.rename(columns={a.version: "score"}).itertuples()]
(D / "rehearsal_mistakes.json" if a.rehearse else ROOT / "reports/models/pair_llm_mistakes.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(res, indent=1, ensure_ascii=False))
