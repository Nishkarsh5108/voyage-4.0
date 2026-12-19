"""One HTML file for the people who judge Canon's decisions. No installation: open it, press 1 to 4, send back the answers file.

Rooms    from hotels the room model never trained on, at most two pairs per hotel, drawn from what Canon actually decided:
           joined, different wording   the model's own work; a wrong one sells one room and delivers another
           joined, same facts          the rules' work
           kept apart, close           the most alike pair of two rooms Canon kept apart
           kept apart, random          two rooms of one hotel
Hotels   pairs of TBO codes: joined, and the best-scored ones kept apart
The page does not show which group a pair comes from, nor any score. Answers are scored by scripts/train/score_labels.py.

Input : data/processed/{room_books,room_evidence}.pkl, data/interim/tbo_rooms.parquet, data/processed/{tbo_pairs,tbo_canonical}.parquet
Output: data/processed/labels/<set>/label_page.html and key.parquet (do not open before labelling). Local only: holds TBO names.
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\label_page.py [--set second --seed 2027]
Every set but the first leaves out every pair of the first set: rules made because of those pairs must be judged on others.
"""
import argparse
import glob
import gzip
import hashlib
import json
import pickle
import random
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
ap = argparse.ArgumentParser()
ap.add_argument("--set", default="first")
ap.add_argument("--seed", type=int, default=2026)
ap.add_argument("--replace", action="store_true")
ARG = ap.parse_args()
OUT = ROOT / "data/processed/labels" / ARG.set
OUT.mkdir(parents=True, exist_ok=True)
if any(f for g in ("canon-labels-*.json", "our_judge.json", "answers/*") for f in OUT.glob(g)) and not ARG.replace:
    sys.exit("Answers exist for the page that is there now; a new page would orphan them. Use --replace to go on.")
rnd = random.Random(ARG.seed)
old = pd.read_parquet(OUT.parent / "first/key.parquet") if ARG.set != "first" else pd.DataFrame(columns=["a", "b"])
seen = {frozenset((a.lower(), b.lower())) for a, b in zip(old["a"], old["b"])}
N = {"joined, different wording": 110, "joined, same facts": 60, "kept apart, close": 80, "kept apart, random": 30}
NH = {"joined": 50, "joined by the chain rule": 30, "kept apart, close": 40}

D = pickle.load(open(ROOT / "data/processed/room_books.pkl", "rb"))
E = pickle.load(open(ROOT / "data/processed/room_evidence.pkl", "rb"))
R = pd.read_parquet(ROOT / "data/interim/tbo_rooms.parquet", columns=["code", "name", "ft", "imgs", "desc"])
R["cid"] = [D["hotels"][("tbo", c)] for c in R["code"]]
is_test = lambda c: int(hashlib.md5(c.encode()).hexdigest()[:8], 16) % 100 >= 75  # noqa: E731  same split as room_truth.py
test = [c for c in sorted(E) if is_test(c)]
info = defaultdict(lambda: {"ft": 0, "photos": [], "desc": ""})
for r in R[R["cid"].isin(set(test))].itertuples():
    x = info[(r.cid, r.name)]
    x["ft"] = x["ft"] or int(r.ft)
    x["photos"] = x["photos"] or [u for u in list(r.imgs)[:4]]
    x["desc"] = x["desc"] or (r.desc or "")[:260]


def draws(kind):
    """Every candidate pair of one kind, one per room group or per hotel, in random order."""
    out = []
    for c in test:
        B, H = D["books"][c], E[c]
        if kind == "joined, different wording":
            out += [(c, *(rnd.choice(sorted(q["names"])) for q in rnd.sample(v["parts"], 2))) for v in H.values() if len(v["parts"]) > 1]
        elif kind == "joined, same facts":
            out += [(c, *rnd.sample(sorted(q["names"]), 2)) for v in H.values() for q in v["parts"] if len({n.lower() for n in q["names"]}) > 1]
        elif len(H) > 1:
            fs = sorted(H)
            if kind == "kept apart, random":
                f, g = rnd.sample(fs, 2)
            else:
                best = [(fuzz.token_sort_ratio(B.family_titles[f], B.family_titles[g]), f, g) for i, f in enumerate(fs[:60]) for g in fs[i + 1:60]]
                best = [x for x in best if x[0] >= 70]
                if not best:
                    continue
                _, f, g = rnd.choice(sorted(best, reverse=True)[:5])
            out.append((c, *(rnd.choice(sorted(n for q in H[k]["parts"] for n in q["names"])) for k in (f, g))))
    rnd.shuffle(out)
    return out


rows, used = [], defaultdict(int)
for kind, n in N.items():
    pool = draws(kind)
    got = 0
    for c, a, b in pool:
        if got < n and used[c] < 2 and a.lower() != b.lower() and frozenset((a.lower(), b.lower())) not in seen:
            used[c] += 1
            got += 1
            rows.append({"kind": kind, "population": len(pool), "cid": c, "a": a, "b": b} if rnd.random() < .5 else {"kind": kind, "population": len(pool), "cid": c, "a": b, "b": a})
rnd.shuffle(rows)
items = []
for i, r in enumerate(rows):
    r["id"] = f"room-{i + 1}"
    side = lambda n, c=r["cid"]: {"name": n, "size": info[(c, n)]["ft"], "photos": info[(c, n)]["photos"], "text": info[(c, n)]["desc"]}  # noqa: E731
    items.append({"id": r["id"], "type": "room", "hotel": D["names"][r["cid"]], "a": side(r["a"]), "b": side(r["b"])})

hotels = []
if (ROOT / "data/processed/tbo_pairs.parquet").exists() and (ROOT / "data/processed/tbo_canonical.parquet").exists():
    det = {}
    for p in glob.glob(str(ROOT / "data/raw/tbo/details_*/*.json.gz")):
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            for h in json.load(fh):
                det[str(h["HotelCode"])] = h
    can = pd.read_parquet(ROOT / "data/processed/tbo_canonical.parquet").set_index("code")["canonical"].to_dict()
    P = pd.read_parquet(ROOT / "data/processed/tbo_pairs.parquet")
    P["joined"] = [can.get(a) == can.get(b) for a, b in zip(P["code_a"], P["code_b"])]
    near = P[~P["joined"] & (P["p"] >= 0.3)]
    for kind, d in (("joined", P[P["joined"] & ~P["rule"]]), ("joined by the chain rule", P[P["joined"] & P["rule"]]), ("kept apart, close", near)):
        new = d[[frozenset(x) not in seen for x in zip(d["code_a"], d["code_b"])]]
        for r in new.sample(min(NH[kind], len(new)), random_state=ARG.seed).itertuples():
            hotels.append({"kind": "hotels " + kind, "population": len(d), "cid": r.code_a, "a": r.code_a, "b": r.code_b, "metres": round(float(r.dist_m))})
    rnd.shuffle(hotels)
    for i, r in enumerate(hotels):
        r["id"] = f"hotel-{i + 1}"
        side = lambda c: {"name": det[c].get("HotelName"), "address": det[c].get("Address"), "phone": det[c].get("PhoneNumber"), "web": det[c].get("HotelWebsiteUrl"), "stars": det[c].get("HotelRating"),  # noqa: E731
                          "photos": (det[c].get("Images") or [])[:4]}
        items.append({"id": r["id"], "type": "hotel", "metres": r["metres"], "a": side(r["a"]), "b": side(r["b"])})
pd.DataFrame(rows + hotels).to_parquet(OUT / "key.parquet", index=False)

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Canon: same or not?</title><style>
body{margin:0;background:#f4f1ea;color:#15140f;font:16px/1.5 "Segoe UI",Arial,sans-serif}main{max-width:1080px;margin:0 auto;padding:22px}h1{font-size:22px;margin:0 0 4px}.q{color:#57534a}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:16px 0}.side{background:#fffdf9;border:1px solid #ddd7ca;border-radius:10px;padding:16px}.side b{font-size:18px;display:block;overflow-wrap:anywhere}.side p{margin:6px 0;font-size:14px;color:#57534a}
.ph{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:10px}.ph img{width:100%;height:120px;object-fit:cover;border-radius:6px;background:#e6e0d3}
.ans{display:flex;flex-wrap:wrap;gap:10px}button{font:inherit;padding:11px 16px;border-radius:8px;border:1px solid #bdb6a6;background:#fffdf9;cursor:pointer}button:hover{background:#efeadf}button.on{background:#15140f;color:#fff}.go{background:#c03a00;color:#fff;border:0}.go:hover{background:#a33100}
input{font:inherit;padding:9px;border:1px solid #bdb6a6;border-radius:6px}.foot{display:flex;gap:10px;align-items:center;margin-top:20px;flex-wrap:wrap}.foot span{margin-right:auto}</style></head><body><main id="m"></main><script>
const ITEMS=__ITEMS__,V="__VERSION__",m=document.getElementById("m"),esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const CH={room:[["same","Same room"],["version","Same room type, other bed or view"],["different","Different room types"],["unsure","Cannot tell"]],hotel:[["same","Same hotel"],["part","Same building, separate business or flat"],["different","Different hotels"],["unsure","Cannot tell"]]};
const mem={},store={get:k=>{try{return localStorage.getItem(k)}catch(e){return mem[k]??null}},set:(k,v)=>{mem[k]=v;try{localStorage.setItem(k,v)}catch(e){}}};let who=store.get("canon-who")||"",A={},at=0;const key=()=>"canon-labels-"+V+"-"+who;
function load(){try{A=JSON.parse(store.get(key())||"{}")}catch(e){A={}}at=ITEMS.findIndex(x=>!A[x.id]);if(at<0)at=ITEMS.length}
function start(){m.innerHTML=`<h1>Same or not?</h1><p>You will see two names at a time, first rooms of one hotel, then hotels. Say what a guest would say. If both names could be the same room but one of them says more, that is the same room. You may look the hotel up on the web. Please do not discuss answers with the other person before both of you are done.</p><p>Answers are kept in this browser as you go, so you can stop and come back.</p><form id="f"><input id="w" placeholder="Your first name" value="${esc(who)}" required> <button class="go">Start</button></form>`;document.getElementById("f").onsubmit=e=>{e.preventDefault();who=document.getElementById("w").value.trim().toLowerCase();store.set("canon-who",who);load();draw()}}
const side=x=>`<div class="side"><b>${esc(x.name)}</b>${x.size?`<p>${x.size} sq ft</p>`:""}${x.address?`<p>${esc(x.address)}</p>`:""}${x.phone?`<p>Phone ${esc(x.phone)}</p>`:""}${x.web?`<p>${esc(x.web)}</p>`:""}${x.text?`<p>${esc(x.text.replace(/<[^>]+>/g," "))}</p>`:""}${x.photos.length?`<div class="ph">${x.photos.map(u=>`<img alt="" src="${esc(u)}">`).join("")}</div>`:""}</div>`;
function draw(){const n=Object.keys(A).length;if(at>=ITEMS.length){m.innerHTML=`<h1>All ${ITEMS.length} done. Thank you.</h1><p>Save the answers file and send it back.</p><button class="go" id="s">Save answers</button>`;document.getElementById("s").onclick=save;return}
const x=ITEMS[at];m.innerHTML=`<h1>${x.type==="room"?"Are these the same room?":"Are these the same hotel?"}</h1><p class="q">${x.type==="room"?esc(x.hotel):x.metres+" m apart on the map"}</p><div class="two">${side(x.a)}${side(x.b)}</div><div class="ans">${CH[x.type].map(([k,t],i)=>`<button data-k="${k}" class="${A[x.id]===k?"on":""}">${i+1}. ${t}</button>`).join("")}</div><div class="foot"><span>${at+1} of ${ITEMS.length}, ${n} answered</span><button id="b">Back</button><button id="n">Skip</button><button id="s">Save answers</button></div>`;
for(const b of m.querySelectorAll("[data-k]"))b.onclick=()=>say(b.dataset.k);document.getElementById("b").onclick=()=>{at=Math.max(0,at-1);draw()};document.getElementById("n").onclick=()=>{at++;draw()};document.getElementById("s").onclick=save}
function say(k){A[ITEMS[at].id]=k;store.set(key(),JSON.stringify(A));at++;draw()}
function save(){const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify({version:V,who,answers:A},null,1)],{type:"application/json"}));a.download=`canon-labels-${who}.json`;a.click()}
addEventListener("keydown",e=>{if(e.target.tagName==="INPUT"||at>=ITEMS.length||!document.querySelector(".ans"))return;const i="1234".indexOf(e.key);if(i>=0)say(CH[ITEMS[at].type][i][0]);if(e.key==="ArrowLeft"){at=Math.max(0,at-1);draw()}if(e.key==="ArrowRight"){at++;draw()}});start();
</script></body></html>"""
data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
version = hashlib.md5(data.encode()).hexdigest()[:8]
(OUT / "label_page.html").write_text(PAGE.replace("__VERSION__", version).replace("__ITEMS__", data), encoding="utf-8")
print("version", version, "|", pd.DataFrame(rows + hotels).groupby("kind").agg(pairs=("id", "size"), population=("population", "first")).to_dict("index"))
