"""What does each step do to TBO's own hotel list? The steps of scripts/build/tbo_hotels.py, switched on one after the other.

Runs that script up to the second look, so the data, the scores and the rules are exactly those of Canon. The second look itself joins nothing in this list (reports/models/tbo_hotels.json).
Phones are a weak check here: many entries carry a call centre. Counts only, and nothing was chosen from this.

Output: reports/models/ablation_tbo.json
Usage : .venv\\Scripts\\python.exe scripts\\twice.py --out reports/models/ablation_tbo.json -- scripts\\train\\ablation_tbo.py
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "scripts/build/tbo_hotels.py"
N = {"__file__": str(BUILD), "__name__": "ablation"}
exec(compile(BUILD.read_text(encoding="utf-8").split("\n# the second look:")[0], str(BUILD), "exec"), N)
I, C, F, p, why, chain, pair, tbo, T, A, B, nn, S = (N[k] for k in ("I", "C", "F", "p", "why", "chain", "pair", "tbo", "T", "A", "B", "nn", "S"))
pn, addr, web, wrong_pin, ph = (N[k] for k in ("pn", "addr", "web", "wrong_pin", "ph"))
both = np.array([len(ph[i]) >= 7 and len(ph[j]) >= 7 for i, j in zip(A, B)])
same = both & N["same_phone"]
res = {"tbo_codes": int(tbo.sum()), "steps": {}}
name_rule = np.array([N["veto"](nn[i], nn[j]) if q >= 0.5 else "" for i, j, q in zip(A, B, p)], dtype=object) != ""
address_rule = np.zeros(len(p), dtype=bool)
for k in np.flatnonzero(pair & (p >= 0.5) & ~name_rule):
    i, j = A[k], B[k]
    address_rule[k] = wrong_pin[i] != wrong_pin[j] or N["held_back"](pn[i], pn[j], addr[i], addr[j], web[i], web[j]) != ""
for bar in ("at_99", "at_95"):
    t = S["quality"]["ours"][bar]["threshold"]
    out = res["steps"][bar] = {}
    for nme, q in (("model alone", p), ("with the name rules", np.where(name_rule, 0, p)), ("with the name and address rules", np.where(name_rule | address_rule, 0, p)),
                   ("with the chain rule too (in use)", np.where(chain, 1, np.where(name_rule | address_rule, 0, p)))):
        q = np.asarray(q, dtype=np.float32)
        lab, _ = I.cluster(C, q, t)
        k = pair & (q >= t)
        out[nme] = {"pairs_joined": int(k.sum()), "hotels": int(len(np.unique(lab[tbo]))), "extra_codes": int(tbo.sum() - len(np.unique(lab[tbo]))), "phone_agrees": int((k & same).sum()), "phone_differs": int((k & both & ~same).sum())}
        print(bar, nme, out[nme], flush=True)
exact = pair & np.array([nn[i] == nn[j] for i, j in zip(A, B)]) & (F[:, 0] <= 200)
lab, _ = I.cluster(C, exact.astype(np.float32), 0.5)
res["exact name within 200 m, no model"] = {"pairs_joined": int(exact.sum()), "extra_codes": int(tbo.sum() - len(np.unique(lab[tbo]))), "phone_agrees": int((exact & same).sum()), "phone_differs": int((exact & both & ~same).sum())}
print(res["exact name within 200 m, no model"])
(ROOT / "reports/models/ablation_tbo.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
