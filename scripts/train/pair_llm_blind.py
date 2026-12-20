"""Who is right where today's model and the heavier judge decide differently? A blind check on open data, see reports/models/pair_llm_protocol.md.

draw   after the test tiles are open: 100 random pairs that only the candidate joins and 100 that only today's model joins, mixed, without scores or decisions
score  reads the answers (same / different / unsure) and only then looks up who had decided what
Input : data/interim/pair_llm/{final_scores.parquet,export/records.parquet}, reports/models/pair_llm.json
Output: data/interim/pair_llm/blind/{pairs.txt,key.parquet,answers.txt}, reports/models/pair_llm_blind.json
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_blind.py draw|score --version "<final candidate>"
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.pair_llm import fields, metres, say  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["draw", "score"])
ap.add_argument("--version", required=True)
ap.add_argument("--each", type=int, default=100)
ap.add_argument("--rehearse", action="store_true", help="try it on the rehearsal scores, in a folder of its own")
a = ap.parse_args()
W = ROOT / ("data/interim/pair_llm/blind_rehearsal" if a.rehearse else "data/interim/pair_llm/blind")
SCORES = ROOT / f"data/interim/pair_llm/{'rehearsal_scores' if a.rehearse else 'final_scores'}.parquet"
RESULT = ROOT / ("data/interim/pair_llm/rehearsal.json" if a.rehearse else "reports/models/pair_llm.json")
W.mkdir(exist_ok=True)
if a.mode == "draw":
    if (W / "key.parquet").exists():
        sys.exit("already drawn; a second draw would not be blind")
    F = pd.read_parquet(SCORES)
    bar = {v: r["threshold"] for v, r in json.loads(RESULT.read_text(encoding="utf-8"))["results"].items()}
    new, old = F[a.version] >= bar[a.version], F["today"] >= bar["today"]
    sets = {"only the judge joins": F[new & ~old], "only today's model joins": F[old & ~new]}
    K = pd.concat([g.sample(min(a.each, len(g)), random_state=5).assign(who=k, population=len(g)) for k, g in sets.items()])
    K = K.sample(frac=1, random_state=17).reset_index(drop=True)
    K[["a", "b", "y", "who", "population"]].to_parquet(W / "key.parquet")
    R = pd.read_parquet(ROOT / "data/interim/pair_llm/export/records.parquet").set_index("id")
    text = lambda i: say(fields(*R.loc[i, ["name", "alt", "category", "street", "no", "city", "postcode", "country", "brand", "stars"]]))  # noqa: E731
    (W / "pairs.txt").write_text("\n".join(f"{k}. [{metres(r.f_dist_m)}]\n   A: {text(r.a)}\n   B: {text(r.b)}" for k, r in enumerate(K.itertuples(), 1)), encoding="utf-8")
    print({k: len(g) for k, g in sets.items()}, "->", len(K), "pairs in", W / "pairs.txt")
else:
    K = pd.read_parquet(W / "key.parquet")
    got = {int(k): v.lower() for k, v in re.findall(r"^\s*(\d+)\s*[:.]\s*(same|different|unsure)\b", (W / "answers.txt").read_text(encoding="utf-8"), re.M | re.I)}
    assert sorted(got) == list(range(1, len(K) + 1)), "an answer is missing"
    K["said"] = [got[k] for k in range(1, len(K) + 1)]
    res = {"version": a.version, "judge": "one AI judge (Claude), from the text and the distance, blind to scores and decisions; not a human label"}
    for who, g in K.groupby("who"):
        n, k = int((g.said != "unsure").sum()), int((g.said == "same").sum())
        p, d, z = k / max(n, 1), 1 + 1.96**2 / max(n, 1), 1.96
        m, h = p + z * z / (2 * max(n, 1)), z * math.sqrt(p * (1 - p) / max(n, 1) + z * z / (4 * max(n, 1) ** 2))
        res[who] = {"pairs_in_test": int(g.population.iloc[0]), "judged": len(g), "same": k, "different": n - k, "unsure": len(g) - n, "share_same": round(p, 4), "interval_95": [round((m - h) / d, 4), round((m + h) / d, 4)],
                    "share_same_by_the_phone_and_website_labels": round(float(g.y.mean()), 4)}
    (W / "result.json" if a.rehearse else ROOT / "reports/models/pair_llm_blind.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
