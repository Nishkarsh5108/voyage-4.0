"""How long does one search take to merge, on one processor core, and how many searches a second does that allow?

Real search    the saved answer of TBO's staging API for all of Dubai (one night pair, two adults).
Simulated      S suppliers answer the same city search at once. Each sells a random 40 % of the catalogue's hotels under its own hotel codes and names
               5 rooms per hotel with names drawn from that hotel's real list, at random prices. Supplier behaviour is invented; hotels and names are real.
First sight    the same search when no live room name has been seen before, so each new name is read by the parser once.

Every offer is placed by hotel, room category, meals and cancellation. Times cover merging and writing the first page (50 hotels) as JSON. Waiting for suppliers and parsing their JSON are not included; the second is
measured separately. Run it on an otherwise idle machine.

Output: reports/models/serve.json
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\serve_benchmark.py
"""
import copy
import gc
import gzip
import json
import pickle
import random
import time
from collections import Counter
from pathlib import Path
import sys

import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.roomgroup import family_key, is_vague, split_perks  # noqa: E402
from canon.rooms import parse_room  # noqa: E402
from canon.serve import Catalogue, capacity, to_json  # noqa: E402

D = pickle.load(open(ROOT / "data/processed/room_books.pkl", "rb"))
fresh = lambda: Catalogue(dict(D["hotels"]), copy.deepcopy(D["books"]), D["names"])  # noqa: E731
gc.collect()
gc.freeze()  # as in the app: the loaded tables are kept out of the garbage collector's way
RES = {"cpu": "one core of this laptop (Intel i5-13420H)", "cpu_load_before": psutil.cpu_percent(1.0)}


def clock(cat, answers, runs):
    ts = []
    gc.collect()
    gc.disable()
    for _ in range(runs):
        t = time.perf_counter()
        cards = cat.merge(answers)
        to_json(cards, cat)
        ts.append(1000 * (time.perf_counter() - t))
    gc.enable()
    offers = sum(len(r) for _, hs in answers for _, r in hs)
    ts = np.array(ts)
    return {"suppliers": len(answers), "hotel_answers": sum(len(h) for _, h in answers), "offers": offers, "cards": len(cards),
            "room_blocks": sum(len(c[2]) for c in cards), "rate_plans": sum(len(r[2]) for c in cards for r in c[2]), "p50_ms": float(np.percentile(ts, 50)), "p99_ms": float(np.percentile(ts, 99)),
            "searches_per_second_per_core": float(1000 / ts.mean()), "runs": runs}


raw = gzip.open(ROOT / "data/raw/tbo/search/city_dubai_2027-01-20.json.gz", "rt", encoding="utf-8").read()
t = time.perf_counter()
real = json.loads(raw)
RES["json_parsing_ms"] = 1000 * (time.perf_counter() - t)
answer = [("tbo", [(str(h["HotelCode"]), [(r["Name"][0], r["TotalFare"], r["MealType"], r["IsRefundable"], r["BookingCode"]) for r in h["Rooms"]]) for h in real["results"]])]


def landing(path) -> dict:
    """Where the offers of one saved live search land: the dictionaries were built from static content only, before any search."""
    n = Counter()
    for h in json.load(gzip.open(path, "rt", encoding="utf-8"))["results"]:
        b = D["books"].get(D["hotels"].get(("tbo", str(h["HotelCode"]))))
        for r in h["Rooms"]:
            x = r["Name"][0]
            if b is None:
                n["hotel without a room list"] += 1
            elif x.lower().strip() in b.by_name:
                n["known room, known wording"] += 1
            else:
                p = parse_room(split_perks(x)[0])
                k = family_key(p, capacity(p), b.own)
                n["no room type stated" if is_vague(k) else "known room, new wording" if k in b.by_key else "new room"] += 1
    return {"offers": sum(n.values()), **{k: v / sum(n.values()) for k, v in n.most_common()}}


RES["where_live_offers_land"] = {c: landing(ROOT / f"data/raw/tbo/search/city_{c}_2027-01-20.json.gz") for c in ("dubai", "delhi")}
first = []
for _ in range(5):
    c = fresh()
    from canon import rooms
    rooms.repair.cache_clear()
    t = time.perf_counter()
    c.merge(answer)
    first.append(1000 * (time.perf_counter() - t))
RES["real_search_first_sight_ms"] = float(np.median(first))
cat = fresh()
cat.merge(answer)
RES["real_search"] = clock(cat, answer, 300)
print(json.dumps(RES, indent=1), flush=True)

rnd = random.Random(11)
codes = [c for (s, c), cid in D["hotels"].items() if cid in D["books"]]
lists = {}
for c in codes:
    b = D["books"][D["hotels"][("tbo", c)]]
    lists[c] = sorted(b.by_name)
cat = fresh()
sims = []
for s in range(70):
    sup = f"s{s:02d}"
    hs = []
    for c in codes:
        if rnd.random() < .4:
            own = f"{sup}-{c}"
            cat.hotels[(sup, own)] = D["hotels"][("tbo", c)]
            hs.append((own, [(rnd.choice(lists[c]), round(rnd.uniform(40, 900), 2), rnd.choice(("Room_Only", "BreakFast")), rnd.random() < .5, "x") for _ in range(5)]))
    sims.append((sup, hs))
RES["simulated"] = []
for n, runs in ((5, 60), (20, 30), (70, 15)):
    cat.merge(sims[:n])
    RES["simulated"].append(clock(cat, sims[:n], runs))
    print(RES["simulated"][-1], flush=True)
# a typical results page: 2,000 hotel answers in total instead of a whole city per supplier
few = [(s, h[:400]) for s, h in sims[:5]]
cat.merge(few)
RES["typical_2000_hotel_answers"] = clock(cat, few, 200)
print(RES["typical_2000_hotel_answers"])
(ROOT / "reports/models/serve.json").write_text(json.dumps(RES, indent=1), encoding="utf-8")
