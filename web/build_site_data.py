"""Build everything the website draws or quotes, for web/static/. No number on the page is typed by hand.

numbers.json   every quoted figure, copied from reports/models/*.json
landing.json   Dubai's open hotel listings before and after today's matcher: canon/scale.py with the model in data/processed/scale, then the second look of
               canon/pair_llm.py at the uncertain pairs between Overture and OpenStreetMap, the two sources it was tested on
story.json     real candidate pairs, pair evidence, room names read by canon/, and the search page of section 02
py/            exact copies of the canon/ files that the page runs inside the visitor's browser (section 04)

What is open data: hotel names and positions (Overture, OpenStreetMap, Wikidata, Wikivoyage). What is invented, and tagged so on the page: room names, prices and
which supplier sells what. TBO's records never enter these files; about TBO's catalogue the page only says counts.

Input : data/interim/listings.parquet, data/processed/world_demo.parquet, data/processed/scale/*, data/processed/room_group/*, reports/models/*.json,
        submission/round1/demo/basemap.js (OpenStreetMap coast and roads), data/processed/pair_llm/* (our language model; it runs in .venv-llm, requirements-judge.txt)
Usage : .venv\\Scripts\\python.exe -X utf8 web\\build_site_data.py
"""
import json
import random
import shutil
import sys
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd
from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "web")]
from canon.address import held_back, plain, same_behind_a_chain  # noqa: E402
from canon.pair_llm import BAND, SecondLook, ask, clean, fields, in_band, metres, rivals, say  # noqa: E402
from canon.scale import FEATURES, NORMALISE_SQL, HotelIndex, veto  # noqa: E402
from canon.plans import Plans  # noqa: E402
from canon.serve import Catalogue, build_book  # noqa: E402
from playground import group_names, read_name  # noqa: E402

OUT = ROOT / "web/static"
SRC = ["overture", "osm", "wikidata", "wikivoyage"]


def report(name):
    return json.loads((ROOT / f"reports/models/{name}.json").read_text(encoding="utf-8"))


def write(path, obj):
    (OUT / path).parent.mkdir(parents=True, exist_ok=True)
    (OUT / path).write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(path, f"{(OUT / path).stat().st_size / 1e3:.0f} kB")


# ============================================================================ Dubai, matched by today's Canon inside the world's records
con = duckdb.connect()
D = con.execute(f"""SELECT * REPLACE (CASE WHEN length(post) < 3 THEN 0::UBIGINT ELSE hash(post) END AS post) FROM (
    SELECT source, src_id, name, {NORMALISE_SQL.format(c='name')} AS nn, lat, lon, upper(regexp_replace(coalesce(postcode, ''), '\\W', '', 'g')) AS post
    FROM '{(ROOT / "data/interim/listings.parquet").as_posix()}' WHERE city = 'dubai' AND kind = 'lodging' AND in_bbox AND lat IS NOT NULL)
    WHERE length(nn) > 0 ORDER BY source, src_id""").df()
W = pd.read_parquet(ROOT / "data/processed/world_demo.parquet")  # the rest of the world tells how rare a word is elsewhere
W = W[~(W["lat"].between(24.5, 25.6) & W["lon"].between(54.7, 55.8))]
n = len(D)
D["src"] = D["source"].map(SRC.index)
I = HotelIndex(np.concatenate([D["nn"], W["nn"]]), np.concatenate([D["lat"], W["lat"]]).astype(float), np.concatenate([D["lon"], W["lon"]]).astype(float),
               np.concatenate([D["src"], W["source"]]).astype("int16"), np.concatenate([D["post"], W["post"]]).astype("uint64"))
C = I.candidates(queries=np.arange(n))
F = I.features(C)
M = lgb.Booster(model_file=str(ROOT / "data/processed/scale/pair_model.lgb"))
cols = [FEATURES.index(f) for f in M.feature_name()]
P = M.predict(F[:, cols])
S = report("scale")
T95, T99 = S["quality"]["ours"]["at_95"]["threshold"], S["quality"]["ours"]["at_99"]["threshold"]
nn, names = D["nn"].to_numpy(), D["name"].to_numpy()
A, B = C["a"], C["b"]
assert max(A.max(), B.max()) < n, "a pair leaves the city"

# ---- the second look: simple checks and our language model read the uncertain pairs between Overture and OpenStreetMap again, as in the test (reports/models/pair_llm.md)
src = D["src"].to_numpy()
two = np.flatnonzero((src[A] < 2) & (src[B] < 2))                                  # rivals are counted among these two sources only, as in the test
unsure = two[in_band(P[two]) & (src[A[two]] != src[B[two]])]
raw = con.execute(f"""SELECT 'overture' AS source, id AS src_id, array_to_string(map_values(names.common), ' | ') AS alt, array_to_string(taxonomy.hierarchy, '/') AS category, addresses[1].freeform AS street, NULL::VARCHAR AS no,
        addresses[1].locality AS city, addresses[1].postcode AS postcode, addresses[1].country AS country, brand.names.primary AS brand, NULL::VARCHAR AS stars
    FROM '{(ROOT / "data/raw/overture/dubai.parquet").as_posix()}' UNION ALL
    SELECT 'osm', osm_type || '/' || osm_id, tags['name:en'], tags['tourism'], tags['addr:street'], tags['addr:housenumber'], tags['addr:city'], tags['addr:postcode'], NULL, tags['brand'], tags['stars']
    FROM '{(ROOT / "data/raw/osm/dubai.parquet").as_posix()}'""").df()                # the same fields as scripts/build/world_second_look.py, from the city's own files
R = D[["source", "src_id", "name"]].merge(raw, on=["source", "src_id"], how="left", validate="1:1", indicator=True)
assert (R["_merge"] == "both")[src < 2].all(), "a listing is missing from the raw files"
for c in ("name", "alt", "street"):
    R[c] = [clean(x) for x in R[c]]
text = [say(fields(*r[1:])) for r in R[["name", "alt", "category", "street", "no", "city", "postcode", "country", "brand", "stars"]].itertuples()]
L = SecondLook(checks=True)
riv = {c: v[np.isin(two, unsure)] for c, v in rivals(A[two], B[two], P[two].astype(np.float32), src).items()}
check = L.check(P[unsure].astype(np.float32), F[unsure], R.loc[A[unsure]].reset_index(drop=True), R.loc[B[unsure]].reset_index(drop=True), riv)
Z, first = P.copy(), P >= T95
Z[unsure] = L.score(P[unsure], F[unsure], ask([text[k] for k in A[unsure]], [text[k] for k in B[unsure]], [metres(x) for x in F[unsure, 0]]), check)
yes = first.copy()
yes[unsure] = Z[unsure] >= L.bars[0.95]
why = np.array([veto(nn[a], nn[b]) if p >= 0.5 or y else "" for a, b, p, y in zip(A, B, P, yes)], dtype=object)
before = pd.factorize(I.cluster(C, np.where(why != "", 0, P), T95)[0][:n])[0]      # what the first model alone would make of the city
lab, _ = I.cluster(C, np.where(yes & (why == ""), Z, 0), 1e-6)
D["cl"] = pd.factorize(lab[:n])[0]
joined = np.flatnonzero(yes & (why == "") & (D["cl"].to_numpy()[A] == D["cl"].to_numpy()[B]))
cent = D.groupby("cl").agg(lat=("lat", "mean"), lon=("lon", "mean"), n=("src", "size")).sort_index()
won, lost = np.flatnonzero(yes & ~first & (why == "")), np.flatnonzero(first & ~yes & (why == ""))
print(f"Dubai: {n} listings, {len(A)} pairs scored, {len(unsure)} read again, {len(won)} joined and {len(lost)} taken apart by the second look, {int((why != '').sum())} held back, "
      f"{len(cent)} hotels (first model alone {before.max() + 1})")


def thin_line(pts, tol):
    ls = LineString([(lo, la) for la, lo in pts]).simplify(tol, preserve_topology=False)
    return [round(v, 5) for xy in ls.coords for v in xy]


bm = (ROOT / "submission/round1/demo/basemap.js").read_text(encoding="utf-8")
bm = json.loads(bm[bm.index("=") + 1:].strip().rstrip(";"))
w, s, e, nth = float(D["lon"].min()) - .02, float(D["lat"].min()) - .02, float(D["lon"].max()) + .02, float(D["lat"].max()) + .02
base = {k: [x for x in (thin_line(x, tol) for x in bm[k] if len(x) >= 2 and any(w <= lo <= e and s <= la <= nth for la, lo in x)) if len(x) >= 4]
        for k, tol in (("coast", .00012), ("water", .00015), ("major", .0002))}
write("data/landing.json", {
    "sources": SRC, "bbox": [w, s, e, nth], "lat": D["lat"].round(5).tolist(), "lon": D["lon"].round(5).tolist(), "src": D["src"].tolist(), "name": D["name"].tolist(),
    "cl": D["cl"].tolist(), "clusters": {"lat": cent["lat"].round(5).tolist(), "lon": cent["lon"].round(5).tolist(), "n": cent["n"].tolist()},
    "edges": [[int(A[k]), int(B[k])] for k in joined], "basemap": base})

# ============================================================================ 03.1 candidates in one real neighbourhood
box = dict(s=25.066, n=25.094, w=55.126, e=55.154)  # Dubai Marina and the JBR walk
ib = np.flatnonzero(D["lat"].between(box["s"], box["n"]) & D["lon"].between(box["w"], box["e"]))
at = {int(r): i for i, r in enumerate(ib)}
inside = [k for k in range(len(A)) if int(A[k]) in at and int(B[k]) in at]
blocking = {"box": box, "lat": D["lat"].iloc[ib].round(6).tolist(), "lon": D["lon"].iloc[ib].round(6).tolist(), "src": D["src"].iloc[ib].tolist(), "name": D["name"].iloc[ib].tolist(),
            "cand": [[at[int(A[k])], at[int(B[k])], int(C["rank_geo"][k] > 0) | 2 * int(C["rank_name"][k] > 0), int(k in set(joined))] for k in inside], "k_name": 5, "k_geo": 2}
print(f"Marina: {len(ib)} listings, {len(inside)} pairs")

# ============================================================================ 03.2 three pairs the model scored
SAY = {"joined": "joined", "held": "kept apart by a rule", "apart": "kept apart"}


def pair(x, y, verdict):
    hit = [k for k in range(len(A)) if {names[A[k]], names[B[k]]} == {x, y}]
    k = max(hit, key=lambda q: P[q])
    c = M.predict(F[[k]][:, cols], pred_contrib=True)[0]
    got = "held" if why[k] else "joined" if yes[k] and first[k] else "apart" if not yes[k] and not first[k] else "second look"
    assert got == verdict, (x, y, got, P[k])
    f = dict(zip(FEATURES, (None if np.isnan(v) else round(float(v), 4) for v in F[k])))
    return {"a": {"name": names[A[k]], "src": SRC[D["src"].iloc[A[k]]]}, "b": {"name": names[B[k]], "src": SRC[D["src"].iloc[B[k]]]}, "p": round(float(P[k]), 4), "verdict": verdict,
            "say": SAY[verdict], "veto": why[k], "f": f, "contrib": {g: round(float(v), 3) for g, v in zip(M.feature_name(), c[:-1])}, "bias": round(float(c[-1]), 3)}


pairs = [pair("Anantara The Palm Dubai Resort", "Anantara Dubai The Palm Resort & Spa", "joined"),
         pair("Savoy Central Hotel", "Savoy Central Hotel Apartments", "held"),
         pair("Rose Tower", "Rose Rayhaan by Rotana", "apart")]

# ============================================================================ 03.3 the second look (real pairs, picked by hand to show the kinds of case)
def again(x, y, verdict):
    k = next(q for q in unsure if {names[A[q]], names[B[q]]} == {x, y})
    got = ("rule" if why[k] else "joined" if not first[k] else "still joined") if yes[k] else "apart" if first[k] else "still apart"
    assert got == verdict, (x, y, got, P[k], Z[k])
    side = lambda i: {"name": names[i], "src": SRC[src[i]], "also": R["alt"][i] if R["alt"][i].lower() != names[i].lower() else "",  # noqa: E731
                      "street": " ".join(x for x in (R["street"][i], R["no"][i]) if isinstance(x, str)).strip(" -,")}
    return {"a": side(A[k]), "b": side(B[k]), "m": round(float(F[k, 0])), "p": round(float(P[k]), 2), "z": round(float(Z[k]), 2), "verdict": verdict}


second = [again("فندق موسكو", "Moscow Hotel", "joined"), again("Waldorf Astoria Dubai International Financial Centre", "Waldorf Astoria", "joined"),
          again("InterContinental Dubai Festival City", "Club Lounge, 26th Floor, Intercontinental Hotel, Dubai", "apart"), again("Jumeirah Zabeel Saray", "Zabeel Saray Gym", "apart"),
          again("Savoy Central Hotel Apartments", "Savoy Central Hotel", "rule")]

# ============================================================================ 03.4 what never merges on its own (the rules answer, the examples are invented)
guards = []
for a, b, aa, ab in [("Marina View Tower Block 5", "Marina View Tower Block 6", "", ""), ("Palm Crest Hotel", "Palm Crest Hotel Residences", "", ""),
                     ("2BR near the Fountain", "2 Bedroom by the Fountain", "", ""), ("The Guest House", "Old Town Guest House", "", ""),
                     ("Harbour Stay", "Harbour Stay", "Tower 3, Quay Road", "Tower 5, Quay Road")]:
    r = veto(plain(a), plain(b)) or held_back(plain(a), plain(b), plain(aa), plain(ab))
    assert r, (a, b)
    guards.append({"a": a, "b": b, "aa": aa, "ab": ab, "why": r})
chain = {"a": "OYO 10412 Hotel Marigold", "b": "Marigold Hotel", "aa": "27 Lake Road", "ab": "27, Lake Road, Block C"}
chain["joined"] = bool(same_behind_a_chain(plain(chain["a"]), plain(chain["b"]), plain(chain["aa"]), plain(chain["ab"]), 40.0))
assert chain["joined"]

# ============================================================================ 03.5 and 03.6 rooms
FOCUS = ["DLX KING RM SEA VIEW - BB - 20% off spa", "Executive Suite with Terrace, 2 Twin Beds (Free Cancellation)", "STNDRD DBL CV NRF"]
LIST = ["Deluxe Room, 1 King Bed, Sea View", "DLX KING SV - BB", "Delux Twin Room, City View", "DELUXE ROOM KING SEA VIEW 15% off on F&B", "Executive Suite", "EXEC STE SV - HB",
        "Triple Executive Suite", "STNDRD RM", "Standard Double Room Non Smoking", "Deluxe Room with Private Pool", "Run of House", "Room"]
HOTEL = "Marigold Bay Hotel"
groups = group_names(HOTEL, LIST)

# ============================================================================ 02 one search: real hotel names, invented rooms and prices
meta = json.loads((ROOT / "data/processed/room_group/meta.json").read_text(encoding="utf-8"))
R = lgb.Booster(model_file=str(ROOT / "data/processed/room_group/model_rules.lgb"))
SHOW = ["The Ritz-Carlton, Dubai", "Sheraton Jumeirah Beach Resort", "Grosvenor House Hotel", "Radisson BLU Residence", "InterContinental Dubai Marina", "Armada BlueBay"]
WORDS = {"deluxe": ("Deluxe Room", "DLX RM"), "superior": ("Superior Room", "SUP RM"), "executive": ("Executive Suite", "EXEC STE"), "one": ("One Bedroom Suite", "1 BEDROOM STE"),
         "premium": ("Premium Room", "PREM RM")}
WORTH = {"superior": 1, "deluxe": 1.15, "premium": 1.3, "executive": 1.8, "one": 2.1}
BED = {"king": ("1 King Bed", "KING", "King"), "twin": ("2 Twin Beds", "TWN", "Twin")}
VIEW = {"sea": ("Sea View", "SV"), "city": ("City View", "CV")}


def spelled(style, room, bed, view):
    full, short = WORDS[room]
    b, v = BED[bed], VIEW[view]
    return [f"{full}, {b[0]}, {v[0]}", f"{short} {b[1]} {v[1]} - BB", f"{full} {b[2]} with {v[0]} (Free Cancellation)", f"{full.upper()} {b[2].upper()} {v[0].upper()} 15% off on F&B"][style]


PLAN = Plans()
MEAL, FREE = {"RO": ("Room_Only", "RO", "", "Without breakfast"), "BB": ("BreakFast", "", "", "Bed & Breakfast")}, (True, False)  # as suppliers A to D write it; "" = in the name
rng, terms_rng = random.Random(4), random.Random(8)
search = []
for h, title in enumerate(SHOW):
    cl = int(D.loc[D["name"] == title, "cl"].mode().iloc[0])
    mem = D[D["cl"] == cl].drop_duplicates("src").sort_values("src")
    kinds = rng.sample([("deluxe", "king", "sea"), ("deluxe", "twin", "city"), ("executive", "king", "sea"), ("one", "king", "sea"), ("premium", "twin", "sea"), ("superior", "king", "city")], 2)
    kinds.sort(key=lambda k: WORTH[k[0]])
    start, offers = rng.randrange(420, 860, 10), []
    for i, m in enumerate(mem.itertuples()):
        for j, k in enumerate(kinds):
            if j == 0 or i == 1 or rng.random() < .55:
                offers.append({"src": int(m.src), "hotel": m.name, "room": spelled(m.src, *k), "price": int(round((start * WORTH[k[0]]) * rng.uniform(.95, 1.09)))})
    book = build_book(title, [o["room"] for o in offers], lambda X: R.predict(X), meta["in_use"]["stop"])
    for o in offers:
        f, v = book.slots[book.by_name[o["room"].lower()]]
        o["block"], o["version"] = book.family_titles[f], v
    for b in {o["block"]: 0 for o in offers}:                  # two plans per room, so that suppliers share them as they do on a booking site
        two = terms_rng.sample([(m, c) for m in MEAL for c in FREE], 2)
        for o in (o for o in offers if o["block"] == b):
            m, c = terms_rng.choice(two)
            if o["src"] == 1:
                m = "BB"                                        # supplier B says "BB" in the name, supplier C "(Free Cancellation)"
            if o["src"] == 2:
                c = True
            sent = (MEAL[m][o["src"]], None if o["src"] == 2 else c)
            if o["src"] == 2:
                sent = ("Room_Only" if m == "RO" else "BreakFast", None)
            k = PLAN[sent[1]][sent[0]]
            o["plan"] = list(PLAN.titles[k if k >= 0 else PLAN.from_name(o["room"], *sent)])
            o["price"] = int(round(o["price"] * (1.07 if o["plan"][0] == "Breakfast" else 1) * (1.06 if o["plan"][1] == "Free cancellation" else 1)))
            assert "not stated" not in " ".join(o["plan"]), o
    assert len({o["block"] for o in offers}) == len({k[0] for k in kinds}), (title, [(o["room"], o["block"]) for o in offers])
    search.append({"hotel": title, "offers": offers})
print("search page:", len(search), "hotels,", sum(len(x["offers"]) for x in search), "offers")

# ============================================================================ 03.7 one category, many terms (invented offers, merged by canon/serve.py)
SENT = [("A", "Executive Suite", 980, "Room_Only", False), ("B", "EXEC STE - BB - NRF", 1065, "", None), ("C", "Executive Suite, 1 King Bed", 1010, "Without breakfast", False),
        ("D", "EXECUTIVE SUITE KING", 1120, "Bed & Breakfast", True), ("E", "Exec Suite with Breakfast (Free Cancellation)", 1150, "", None),
        ("F", "Executive Suite", 1045, "BreakFast", False), ("G", "EXEC STE KING - RO - Refundable", 1035, "", None)]
cat = Catalogue({(s, "1"): "H" for s, *_ in SENT}, {}, {"H": HOTEL})
cards = cat.merge([(s, [("1", [(n, p, m, c, i)])]) for i, (s, n, p, m, c) in enumerate(SENT)])
assert len(cards) == 1 and len(cards[0][2]) == 1, "the seven offers are one category"
plans = {"room": cards[0][2][0][1], "offers": [{"supplier": s, "name": n, "price": p, "sent": " · ".join(x for x in (m.replace("_", " "), {True: "refundable", False: "not refundable"}.get(c, "")) if x),
                                                "tokens": read_name(n)["tokens"]} for s, n, p, m, c in SENT],
         "plans": [{"meals": m, "cancel": c, "from": o[0][0], "offers": [x[2][4] for x in o], "version": cat.bed_and_view("H", o[0][2][0])} for (m, c), o in cards[0][2][0][2]]}

PRESETS = [{"label": "One suite, many terms", "hotel": HOTEL, "names": ["Executive Suite with Breakfast", "EXEC STE - BB - NRF", "Executive Suite without breakfast", "Executive Suite - RO - Non Refundable",
                                                                        "EXECUTIVE SUITE KING - Breakfast - Free Cancellation", "Exec Suite, bed and breakfast, refundable", "Executive Suite half board", "Executive Suite"]},
           {"label": "One hotel, five suppliers", "hotel": HOTEL, "names": LIST},
           {"label": "Codes and typos", "hotel": "Harbour Light Hotel", "names": ["STD DBL", "STANDARD ROOM DOUBLE", "Stndrd Double Rm - RO", "SUP TWN GV HB", "Superier Twin Room, Garden View", "FAM RM 4 PAX",
                                                                               "Family Room (2 adults + 2 children)", "JR STE KING OV", "Junior Suite Ocean View, King Bed - non refundable"]},
           {"label": "Almost the same", "hotel": "Palm Crest Hotel", "names": ["Deluxe Room", "Deluxe Room, Connecting Rooms", "Deluxe Room with Terrace", "Deluxe Triple Room", "Deluxe Room - Day Use", "Grand Deluxe Room",
                                                                               "Two Bedroom Suite", "One Bedroom Suite", "Suite"]}]
for x in PRESETS:
    x["rooms"] = group_names(x["hotel"], x["names"])
write("data/story.json", {"sources": SRC, "t_join": T95, "t_sure": T99, "blocking": blocking, "pairs": pairs, "second": second, "guards": guards, "chain": chain,
                          "names": [read_name(x) | {"room": group_names("", [x])[0]["room"]} for x in FOCUS], "list": {"hotel": HOTEL, "names": LIST, "rooms": groups}, "plans": plans,
                          "search": search, "presets": PRESETS})

# ============================================================================ numbers.json
Q, E, RG, RC, RE, SV, TH = S["quality"], S["end_to_end"], report("room_group"), report("room_choice"), report("room_evidence"), report("serve"), report("tbo_hotels")
J1, J2 = report("ai_labels_first")["one_per_maker"], report("ai_labels_second")["one_per_maker"]
rules = report("room_rules")["other_hotels"]
J, speed = report("pair_llm"), report("pair_llm_speed")
recall = lambda k: J["results"][k]["recall_at_threshold"]  # noqa: E731
X = json.loads((ROOT / "data/interim/pair_llm/export/export.json").read_text(encoding="utf-8"))["p_histogram_all"]  # how sure the first model was about every pair of the world run
UNSURE = sum(k for k, lo in zip(X["pairs"], X["edges"]) if BAND[0] <= lo < BAND[1])
per_s = speed["small judge (mmBERT-small), laptop GPU"]["pairs_per_second"]
full = next(x for x in S["speed"] if x["records"] == S["records"]["total"] and x["threads"] == 4)
h99 = TH["by_threshold"]["at_99"]
ev, tested = RE["all"], RC["test_hotels"][RC["chosen"]["version"]]


def joins(J, keys):
    d = [J["decisions"][k] for k in keys if k in J["decisions"]]
    return {"right": sum(x["right"] for x in d), "judged": sum(x["right"] + x["wrong"] for x in d)}


def all_joins(J, what):
    x = J[f"all_{what}_joined"]
    return {"share": x["share_right"], "low": x["interval_95"][0], "high": x["interval_95"][1]}


HOT = ["hotels joined", "hotels joined by the chain rule"]
A2 = report("ai_labels_second")["judges_with_each_other"].values()
numbers = {
    "world": {"records": S["records"]["total"], "countries": S["records"]["countries"], "hotels": E["canonical_hotels"], "seconds": full["total_s"], "per_second": full["records_per_s"], "threads": full["threads"],
              "pairs": full["pairs"], "pairs_per_record": E["pairs_per_record"], "all_pairs": S["records"]["total"] * (S["records"]["total"] - 1) / 2, "found": E["blocking_recall"],
              "most": max(x["records"] for x in S["speed"]), "most_seconds": max((x["records"], x["total_s"]) for x in S["speed"])[1],
              "speed": [{"records": x["records"], "seconds": x["total_s"], "real": x["data"] == "real"} for x in S["speed"] if x["threads"] == 4],
              "new_feed": [{"records": x.get("new_records", x.get("records")), "seconds": x.get("total_s", x.get("seconds"))} for x in S["incremental"]]},
    "quality": {"test_pairs": S["labels"]["test"], "features": len(M.feature_name()), "rows": [{"name": k, "ap": Q[v]["average_precision"], "recall": Q[v]["at_95"]["recall"]} for k, v in
                (("Canon", "ours"), ("Fuzzy token set", "fuzzy token set, distance-damped"), ("Jaro-Winkler", "Jaro-Winkler, distance-damped"), ("Fuzzy ratio", "fuzzy ratio, distance-damped"))],
                "language_model_ap": S["embedding_baseline"]["multilingual-e5-small, distance-damped"]["average_precision"], "same_pairs_ap": S["embedding_baseline"]["ours on the same pairs"]["average_precision"],
                "language_model_names_per_second": S["embedding_baseline"]["names_per_second"]},
    "second": {"test_pairs": J["pairs"], "unsure": J["in_band"], "first": recall("today"), "checks": recall("cheap: fields and rivals"), "both": recall("student_small, with cheap"),
               "gain": J["against_today"]["student_small, with cheap"]["recall_at_threshold"]["difference"], "model_adds": J["against_cheap_control"]["student_small, with cheap"]["recall_at_threshold"]["difference"],
               "per_second": per_s, "world_pairs": UNSURE, "world_share": UNSURE / full["pairs"], "world_minutes": UNSURE / per_s / 60, "tbo_possible": TH["second_look"]["possible_pairs"],
               "read": len(unsure), "won": len(won), "lost": len(lost), "by_rule": int((yes & ~first & (why != "")).sum())},
    "tbo": {"codes": h99["tbo_codes"], "hotels": h99["canonical_hotels"], "extra": h99["codes_that_are_extra"], "held": sum(h99["held_back_by_the_guard"].values()), "room_names": RE["distinct_names"],
            "room_hotels": RE["hotels"], "no_type": RE["names_without_a_stated_type"], "chain": h99["joined_by_the_chain_rule"]},
    "rooms": {"test_pairs": RG["pairs"]["test"], "rows": [{"name": k, "ap": RG["pairwise"][v]["average_precision"]} for k, v in
              (("Canon", "ours, rules and hotel context only"), ("Jaro-Winkler", "Jaro-Winkler"), ("Fuzzy token set", "fuzzy token set"), ("e5-base, as downloaded", "encoder e5-base, as downloaded"))],
              "checkable": tested["checkable"], "contradicted": tested["contradicted"], "contradicted_share": tested["contradicted_share"], "noise": tested["noise_share"],
              "verdicts": ev["groups"], "groups": sum(ev["groups"].values()), "split": RE["split_by_rule"], "two_sizes": ev["groups"]["two_sizes"],
              "triple_sizes_differ": rules["triple"]["sizes"]["sizes_differ_mean_of_hotels"], "usual_sizes_differ": rules["nothing"]["sizes"]["sizes_differ_mean_of_hotels"]},
    "judges": {"pairs": report("ai_labels_second")["answers"], "judges": J2["judges"], "hotels_before": joins(J1, HOT), "hotels_after": joins(J2, HOT), "rooms_before": all_joins(J1, "rooms"), "rooms_after": all_joins(J2, "rooms"),
               "agree_low": min(x["agree"] for x in A2), "agree_high": max(x["agree"] for x in A2)},
    "search": {"rows": [{"suppliers": x["suppliers"], "offers": x["offers"], "ms": x["p50_ms"], "hotels": x["cards"], "rooms": x["room_blocks"], "plans": x["rate_plans"], "real": x is SV["real_search"]} for x in [SV["real_search"], *SV["simulated"]]],
               "typical_ms": SV["typical_2000_hotel_answers"]["p50_ms"], "typical_offers": SV["typical_2000_hotel_answers"]["offers"], "first_ms": SV["real_search_first_sight_ms"]},
    "dubai": {"listings": n, "hotels": len(cent), "hotels_first": int(before.max() + 1), "pairs": len(A), "held": int((why != "").sum())},
}
write("numbers.json", numbers)

# ============================================================================ the Python that runs in the visitor's browser
for f in ("__init__", "_trace", "rooms", "roomgroup", "plans", "serve"):
    (OUT / "py/canon").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / f"canon/{f}.py", OUT / f"py/canon/{f}.py")
shutil.copyfile(ROOT / "web/playground.py", OUT / "py/playground.py")
print("copied the rules into web/static/py")
