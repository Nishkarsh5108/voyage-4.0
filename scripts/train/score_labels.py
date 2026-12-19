"""Scores Canon's decisions against independent judges: people from the label page, and AI judges that read the same pairs as text.

People  data/processed/labels/canon-labels-<name>.json   -> reports/models/human_labels.json
AI      data/processed/labels/ai-labels.json             -> reports/models/ai_labels.json   (scripts/build/label_batches.py)

Neither sees Canon's decision or score. The two are never mixed: the AI answers are not called human labels, and the pairs both judged show how far the
AI agrees with a person. For every kind of decision: the share that the judge supports, with a 95 % Wilson interval, "cannot tell" left out.
"Same room" and "same room type, other bed or view" both support a join, because Canon shows beds and views apart inside a room.

Counts only are written to reports/. Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\score_labels.py
"""
import json
import math
import sys
from itertools import combinations
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
L = ROOT / "data/processed/labels"
K = pd.read_parquet(L / "key.parquet").set_index("id")
page = (L / "label_page.html").read_text(encoding="utf-8")


def load(f: Path) -> dict:
    d = json.loads(f.read_text(encoding="utf-8"))
    if f'V="{d["version"]}"' not in page:
        sys.exit(f"{f.name} was made with another version of the page; its pairs do not match the key.")
    return d


def yes(i, v):
    """Does this answer support a join? None when the judge could not tell."""
    return None if v == "unsure" else v in (("same", "version") if i.startswith("room") else ("same",))


def wilson(k, n, z=1.96):
    if not n:
        return None
    p, d = k / n, 1 + z * z / n
    m, h = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((m - h) / d, 4), round((m + h) / d, 4)]


def share(right, wrong):
    n = right + wrong
    return {"share_right": round(right / n, 4) if n else None, "interval_95": wilson(right, n)}


def decisions(judges: list) -> dict:
    out = {}
    for kind, g in K.groupby("kind"):
        right = wrong = split = unsure = 0
        for i in g.index:
            said = [yes(i, a[i]) for a in judges if i in a]
            v = {x for x in said if x is not None}
            if not v:
                unsure += bool(said)
            elif len(v) > 1:
                split += 1
            elif v.pop() == ("joined" in kind):
                right += 1
            else:
                wrong += 1
        out[kind] = {"right": right, "wrong": wrong, "judges_disagree": split, "cannot_tell": unsure, **share(right, wrong), "population": int(g["population"].iloc[0])}
    return out


def agreement(x: dict, y: dict) -> dict | None:
    """On the question that matters to Canon: join or not. Pairs on which either could not tell are counted apart."""
    both = [(yes(i, x[i]), yes(i, y[i])) for i in x if i in y]
    sure = [b for b in both if None not in b]
    if not sure:
        return None
    n, po = len(sure), sum(a == b for a, b in sure) / len(sure)
    pa, pb = sum(a for a, _ in sure) / n, sum(b for _, b in sure) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return {"pairs_judged_by_both": len(both), "both_sure": n, "agree": round(po, 4), "interval_95": wilson(sum(a == b for a, b in sure), n), "kappa": round((po - pe) / (1 - pe), 4) if pe < 1 else None,
            "first_joins_second_not": sum(a and not b for a, b in sure), "second_joins_first_not": sum(b and not a for a, b in sure)}


def weighted(ks: list) -> dict:
    """Share over several kinds, each counted as often as it occurs; the interval joins the kinds' own intervals (MOVER)."""
    total = sum(k["population"] for k in ks)
    w = [(k["population"] / total, k["share_right"], *k["interval_95"]) for k in ks]
    p = sum(a * b for a, b, _, _ in w)
    return {"population": total, "share_right": round(p, 4), "interval_95": [round(p - math.sqrt(sum((a * (b - lo)) ** 2 for a, b, lo, _ in w)), 4),
                                                                             round(p + math.sqrt(sum((a * (hi - b)) ** 2 for a, b, _, hi in w)), 4)]}


def where_both_agree(x: dict, y: dict) -> dict:
    """Pairs on which two judges give the same answer are the safest truth there is here, and the easiest pairs too."""
    v = [yes(i, x[i]) == ("joined" in K.kind[i]) for i in x if i in y and yes(i, x[i]) is not None and yes(i, x[i]) == yes(i, y[i])]
    return {"both_give_the_same_answer": len(v), "of_these_canon_agrees": sum(v)}


def save(name: str, d: dict) -> None:
    (ROOT / f"reports/models/{name}.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
    print(name, json.dumps(d, indent=1))


P = {d["who"]: d["answers"] for d in map(load, sorted(L.glob("canon-labels-*.json")))}
if P:
    res = {"people": len(P), "answers": {f"person {i + 1}": len(a) for i, a in enumerate(P.values())}, "decisions": decisions(list(P.values()))}
    for x, y in combinations(P, 2):
        if g := agreement(P[x], P[y]):
            res["agreement"] = g
    save("human_labels", res)

if (L / "ai-labels.json").exists():
    raw = load(L / "ai-labels.json")["answers"]
    A = {i: v["answer"] for i, v in raw.items()}
    D = decisions([A])
    res = {"answers": len(A), "decisions": D, "by_confidence": {}}
    for c in ("high", "medium", "low"):
        ids = [i for i, v in raw.items() if v["confidence"] == c]
        v = [yes(i, A[i]) == ("joined" in K.kind[i]) for i in ids if yes(i, A[i]) is not None]
        res["by_confidence"][c] = {"answers": len(ids), "supports_canon": sum(v), "against": len(v) - sum(v), **share(sum(v), len(v) - sum(v))}
    # the page holds many more hard joins than the catalogue does, so the share for all joins weighs each kind by how often it occurs
    for what, kinds in (("rooms", ("joined, different wording", "joined, same facts")), ("hotels", ("hotels joined",))):
        res[f"all_{what}_joined"] = weighted([D[k] for k in kinds if D[k]["share_right"] is not None])
    res["against_a_person"] = [{**g, **where_both_agree(a, A)} for a in P.values() if (g := agreement(a, A))]
    save("ai_labels", res)
