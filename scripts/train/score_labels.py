"""Scores Canon's decisions against people's answers from the label page.

Put the files canon-labels-<name>.json into data/processed/labels/ and run this. For every kind of decision: how often people agree with it, with a
95 % Wilson interval, "cannot tell" left out. With two people: how often they agree with each other and Cohen's kappa, and pairs on which they
disagree are left out of the main number and reported separately.

For rooms "same room" and "same room type, other bed or view" both support a join, because Canon shows beds and views apart inside a room.

Output: reports/models/human_labels.json (counts only)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\score_labels.py
"""
import glob
import json
import math
import sys
from itertools import combinations
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
L = ROOT / "data/processed/labels"
K = pd.read_parquet(L / "key.parquet").set_index("id")
files = sorted(glob.glob(str(L / "canon-labels-*.json")))
if not files:
    sys.exit("No answers yet: put canon-labels-<name>.json into data/processed/labels/")
page = (L / "label_page.html").read_text(encoding="utf-8")
A = {}
for f in files:
    d = json.loads(Path(f).read_text(encoding="utf-8"))
    if f'V="{d["version"]}"' not in page:
        sys.exit(f"{Path(f).name} was made with another version of the page; its pairs do not match the key.")
    A[d["who"]] = d["answers"]
yes = lambda i, v: None if v == "unsure" else v in (("same", "version") if i.startswith("room") else ("same",))  # noqa: E731


def wilson(k, n, z=1.96):
    if not n:
        return None
    p, d = k / n, 1 + z * z / n
    m, h = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((m - h) / d, 4), round((m + h) / d, 4)]


res = {"people": len(A), "answers": {f"person {i + 1}": len(a) for i, a in enumerate(A.values())}, "decisions": {}}
for kind, g in K.groupby("kind"):
    right = wrong = split = unsure = 0
    for i in g.index:
        v = [yes(i, a[i]) for a in A.values() if i in a]
        v = [x for x in v if x is not None]
        if not v:
            unsure += any(i in a for a in A.values())
        elif len(set(v)) > 1:
            split += 1
        elif v[0] == ("joined" in kind):
            right += 1
        else:
            wrong += 1
    n = right + wrong
    res["decisions"][kind] = {"right": right, "wrong": wrong, "people_disagree": split, "cannot_tell": unsure, "share_right": round(right / n, 4) if n else None, "interval_95": wilson(right, n),
                              "population": int(g["population"].iloc[0])}
for x, y in combinations(A, 2):
    both = [(yes(i, A[x][i]), yes(i, A[y][i])) for i in A[x] if i in A[y]]
    both = [b for b in both if None not in b]
    if both:
        po = sum(a == b for a, b in both) / len(both)
        pa, pb = sum(a for a, _ in both) / len(both), sum(b for _, b in both) / len(both)
        pe = pa * pb + (1 - pa) * (1 - pb)
        res["agreement"] = {"pairs": len(both), "agree": round(po, 4), "kappa": round((po - pe) / (1 - pe), 4) if pe < 1 else None}
(ROOT / "reports/models/human_labels.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
