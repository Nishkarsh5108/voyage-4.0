"""Scores Canon's decisions against independent judges: people from the label page, and AI judges that read the same pairs as text.

People  data/processed/labels/canon-labels-<name>.json   -> reports/models/human_labels.json
AI      data/processed/labels/ai-labels.json             -> reports/models/ai_labels.json   (scripts/build/label_batches.py)
        data/processed/labels/answers/<judge>*.txt       -> further AI judges: their replies to pairs_for_other_ais.json, saved as they came, in one file or several

With more than one AI judge the majority of those that were sure counts, a tie is "cannot tell", and the judges' agreement with each other is reported.
Our own judge is judge A. data/processed/labels/judges.json gives the others their names, {"names": {"<file name>": "judge B"}}, one letter for each maker and the same
letter in every set; a second model of one maker is "judge A2". Votes of one maker are less independent than they look, so two more results are written: without
judge A, and with one judge for each maker. The last one is the fair way to compare two sets, because both then have the same kind of jury.

"today" puts the present Canon against the same answers. Rules made because of a set have seen its answers, so this is no blind test. It shows what they cost.

Neither sees Canon's decision or score. The two are never mixed: the AI answers are not called human labels, and the pairs both judged show how far the
AI agrees with a person. For every kind of decision: the share that the judge supports, with a 95 % Wilson interval, "cannot tell" left out.
"Same room" and "same room type, other bed or view" both support a join, because Canon shows beds and views apart inside a room.

Counts only are written to reports/. Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\score_labels.py [second]
"second" scores the pairs in data/processed/labels/second/ into reports/models/{human,ai}_labels_second.json.
"""
import json
import math
import pickle
import re
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SET = sys.argv[1] if len(sys.argv) > 1 else ""
L, TAIL = ROOT / "data/processed/labels" / SET, f"_{SET}" if SET else ""
K = pd.read_parquet(L / "key.parquet").set_index("id")
page = (L / "label_page.html").read_text(encoding="utf-8")


def load(f: Path) -> dict:
    d = json.loads(f.read_text(encoding="utf-8"))
    if f'V="{d["version"]}"' not in page:
        sys.exit(f"{f.name} was made with another version of the page; its pairs do not match the key.")
    return d


CHOICES = {"room": ("same", "version", "different", "unsure"), "hotel": ("same", "part", "different", "unsure")}


def replies() -> dict:
    """Judge -> {id: answer} from saved replies. Reads every {"id": ..., "answer": ...} in the text, whatever stands around it."""
    out: dict = {}
    for f in sorted([*L.glob("answers/*.txt"), *L.glob("answers/*.json"), *L.glob("answers/*.md")]):
        who, got, bad = re.split(r"[-_. ]?\d*$", f.stem)[0].lower(), {}, 0
        for m in re.findall(r"\{[^{}]*\"id\"[^{}]*\}", f.read_text(encoding="utf-8-sig")):
            try:
                x = json.loads(m, strict=False)
                ok = x["id"] in K.index and str(x["answer"]).lower() in CHOICES[x["id"].split("-")[0]]
            except (ValueError, KeyError):
                ok = False
            if ok:
                got[x["id"]] = str(x["answer"]).lower()
            bad += not ok
        print(f"{f.name}: {len(got)} answers for judge '{who}'" + (f", {bad} unreadable" if bad else ""))
        out.setdefault(who, {}).update(got)
    for who, a in out.items():
        if len(a) < len(K):
            print(f"{who}: {len(K) - len(a)} pairs missing, for example {[i for i in K.index if i not in a][:5]}")
    return out


def majority(judges: list) -> dict:
    """One answer per pair from several judges: does most of those that were sure say join? A tie is unsure."""
    out = {}
    for i in K.index:
        v = Counter(yes(i, a[i]) for a in judges if i in a)
        if v:
            out[i] = "same" if v[True] > v[False] else "different" if v[False] > v[True] else "unsure"
    return out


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


def today(m: dict) -> dict:
    """The present Canon on the same pairs: what it still joins or keeps apart, and what it now decides the other way, against the judges' answers."""
    sys.path.insert(0, str(ROOT))
    from canon.roomgroup import key_of, telling
    E = pickle.loads((ROOT / "data/processed/room_evidence.pkl").read_bytes())
    hotel = pickle.loads((ROOT / "data/processed/room_books.pkl").read_bytes())["names"]
    can = pd.read_parquet(ROOT / "data/processed/tbo_canonical.parquet").set_index("code")["canonical"].to_dict()
    word = lambda v: "cannot_tell" if v is None else "judges_join" if v else "judges_keep_apart"  # noqa: E731
    out, why = {}, {"only one name says triple": Counter(), "another reason": Counter()}
    for i, r in K.iterrows():
        if i.startswith("hotel"):
            now = can.get(r.a) == can.get(r.b)
        else:
            of = {n: f for f, v in E[r.cid].items() for q in v["parts"] for n in q["names"]}
            now = of[r.a] == of[r.b]
        was, v = "joined" in r.kind, word(yes(i, m[i]) if i in m else None)
        out.setdefault(r.kind, {"joined": Counter(), "apart": Counter()})["joined" if now else "apart"][v] += 1
        if was and not now and i.startswith("room"):
            t = telling(key_of(r.a, hotel[r.cid])) ^ telling(key_of(r.b, hotel[r.cid]))
            why["only one name says triple" if t == {"triple"} else "another reason"][v] += 1
    return {"decisions": out, "room_joins_given_up": why}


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


def joins(D: dict) -> dict:
    """The page holds many more hard joins than the catalogue does, so the share for all joins weighs each kind by how often it occurs."""
    return {f"all_{what}_joined": weighted([D[k] for k in kinds if k in D and D[k]["share_right"] is not None])
            for what, kinds in (("rooms", ("joined, different wording", "joined, same facts")), ("hotels", ("hotels joined", "hotels joined by the chain rule")))}


def save(name: str, d: dict) -> None:
    (ROOT / f"reports/models/{name}.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
    print(name, json.dumps(d, indent=1))


P = {d["who"]: d["answers"] for d in map(load, sorted(L.glob("canon-labels-*.json")))}
if P:
    res = {"people": len(P), "answers": {f"person {i + 1}": len(a) for i, a in enumerate(P.values())}, "decisions": decisions(list(P.values()))}
    for x, y in combinations(P, 2):
        if g := agreement(P[x], P[y]):
            res["agreement"] = g
    save("human_labels" + TAIL, res)

if (L / "ai-labels.json").exists():
    raw = load(L / "ai-labels.json")["answers"]
    J = {"ours": {i: v["answer"] for i, v in raw.items()}, **replies()}
    about = json.loads(f.read_text(encoding="utf-8")) if (f := ROOT / "data/processed/labels/judges.json").exists() else {}
    number = {w: "judge A" if w == "ours" else about.get("names", {}).get(w, f"judge {k}") for k, w in enumerate(J, 1)}
    assert len(set(number.values())) == len(J), "two judges of one set have the same name in judges.json"
    print("names used in the report:", number)
    J = {number[w]: a for w, a in J.items()}
    A = J["judge A"] if len(J) == 1 else majority(list(J.values()))
    D = decisions([A])
    res = {"answers": len(A), "judges": len(J), "decisions": D, **joins(D), "by_confidence": {}}
    if len(J) > 1:
        res["each_judge"] = {w: {"answers": len(a), "decisions": (d := decisions([a])), **joins(d)} for w, a in J.items()}
        for name, jury in (("without_judge_A", [a for w, a in J.items() if w != "judge A"]), ("one_per_maker", [a for w, a in J.items() if not w[-1].isdigit()])):
            d = decisions([majority(jury)])
            res[name] = {"judges": len(jury), "decisions": d, **joins(d)}
        res["same_maker"] = [g for x in about.get("same_maker", []) if len(g := [number[w] for w in x if w in number]) > 1]
        res["judges_with_each_other"] = {f"{x} and {y}": agreement(J[x], J[y]) for x, y in combinations(J, 2)}
        a = [len({yes(i, j[i]) for j in J.values() if i in j and yes(i, j[i]) is not None}) for i in K.index]
        res["pairs_where_all_sure_judges_agree"] = sum(x == 1 for x in a)
    for c in ("high", "medium", "low"):
        ids = [i for i, v in raw.items() if v["confidence"] == c]
        v = [yes(i, J["judge A"][i]) == ("joined" in K.kind[i]) for i in ids if yes(i, J["judge A"][i]) is not None]
        res["by_confidence"][c] = {"answers": len(ids), "supports_canon": sum(v), "against": len(v) - sum(v), **share(sum(v), len(v) - sum(v))}
    res["today"] = today(A)
    res["against_a_person"] = [{**g, **where_both_agree(a, A)} for a in P.values() if (g := agreement(a, A))]
    save("ai_labels" + TAIL, res)
