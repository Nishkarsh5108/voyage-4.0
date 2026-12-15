"""Takes over the results of the worldwide hotel benchmark that ran on Kaggle (kaggle/scale) and looks at its errors.

At the strictest setting the labels, not the methods, become the limit: one hotel often has two phone numbers on file. So this counts how many of the
"wrong" merges there carry the same words in both names (order, accents and punctuation aside).

Input : kaggle/scale/output/{scale.json,pair_model.lgb,errors.csv}
Output: data/processed/scale/{scale.json,pair_model.lgb,errors.csv}, reports/models/scale.json
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\collect_scale.py
"""
import json
import re
import shutil
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC, DST = ROOT / "kaggle/scale/output", ROOT / "data/processed/scale"
DST.mkdir(parents=True, exist_ok=True)
for f in ("pair_model.lgb", "errors.csv"):
    shutil.copy2(SRC / f, DST / f)
S = json.loads((SRC / "scale.json").read_text(encoding="utf-8"))
E = pd.read_csv(SRC / "errors.csv")
E = E[E.kind == "accepted, keys disagree"]


def words(x: str) -> tuple:
    x = "".join(c for c in unicodedata.normalize("NFKD", x.lower()) if not unicodedata.combining(c)).replace("'", "").replace("’", "")
    return tuple(sorted(re.findall(r"\w+", x)))


same = [words(a) == words(b) for a, b in zip(E.name_a, E.name_b)]
S["wrong_at_99"] = {"accepted": S["quality"]["ours"]["at_99"]["accepted"], "keys_disagree": len(E), "same_words_in_both_names": int(sum(same)), "median_metres": float(E.dist_m.median())}
print(S["wrong_at_99"])
print(E[[not s for s in same]][["name_a", "name_b", "dist_m"]].to_string(index=False, max_colwidth=50))
for p in (DST / "scale.json", ROOT / "reports/models/scale.json"):
    p.write_text(json.dumps(S, indent=1), encoding="utf-8")
