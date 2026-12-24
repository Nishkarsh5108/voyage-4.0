"""The open data the demo app runs on when TBO's catalogue is not there: app/static/open/dubai.json.

Usage : .venv\\Scripts\\python.exe -X utf8 app\\build_open.py

Real: the hotels, their names, positions and addresses, and which listings are one hotel. They are the listings of Dubai in Overture Maps, OpenStreetMap, Wikidata and
      Wikivoyage as Canon matched them for the website (web/static/data/landing.json, written by web/build_site_data.py). Hotels that at least two of the lists know are taken.
Invented: the suppliers, the room names, the room sizes and the prices. Room names are put together below, in the ways suppliers write them.
Canon's own work on the invented names: the room dictionary of every hotel (canon/serve.py build_book with the room model in use) and the check of every group against the
      stated sizes (canon/verify.py), the same two steps that prepare TBO's catalogue.

Nothing of TBO's is read, except that the room model was trained on the names in its catalogue; the file holds only what the model says about the invented names.

Input : data/interim/listings.parquet, data/processed/{world_demo.parquet,scale/pair_model.lgb,scale/scale.json,room_group/*}, web/static/data/landing.json
"""
import json
import random
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.open_engine import MOST, OpenEngine  # noqa: E402
from canon.pair_llm import clean  # noqa: E402
from canon.roomgroup import family_key, split_perks  # noqa: E402
from canon.rooms import parse_room  # noqa: E402
from canon.scale import FEATURES, NORMALISE_SQL, HotelIndex  # noqa: E402
from canon.serve import build_book, capacity, split_off  # noqa: E402
from canon.verify import check_hotel, split  # noqa: E402

OUT = ROOT / "app/static/open/dubai.json"
SRC = ["overture", "osm", "wikidata", "wikivoyage"]
FRAME = (54.8906, 24.7906, 55.5694, 25.3594)                                             # the chart, app/build_charts.py
KINDS = re.compile(r"hotel|resort|service_apartment|guest_house|motel|sleep|lodging$")
NOT_A_STAY = re.compile(r"former|holiday_rental|campground|cabin|spa$|hostel")
NOT_A_NAME = re.compile(r"hostel|accomm?odation|building|backpack|student|\bhome\b|sharjah|ajman", re.I)       # hostels, staff housing, single flats, and the two neighbours of Dubai
SHARJAH = (25.30, 55.365)                                                                # north and east of here the chart shows Sharjah

# ============================================================================ the invented part
# a room: in full, as a code, square metres, its price against the hotel's cheapest room, the beds it is sold with
HOTEL = [("Standard Room", "STD RM", 24, 1.0, "KT"), ("Superior Room", "SUP RM", 28, 1.14, "KT"), ("Deluxe Room", "DLX RM", 34, 1.32, "KT"), ("Premium Room", "PREM RM", 37, 1.48, "KT"),
         ("Club Room", "CLB RM", 36, 1.72, "KT"), ("Family Room", "FAM RM", 48, 1.75, "K"), ("Triple Room", "TPL RM", 33, 1.36, ""), ("Junior Suite", "JR STE", 50, 1.95, "K"),
         ("Executive Suite", "EXEC STE", 64, 2.4, "K"), ("One Bedroom Suite", "1 BR STE", 74, 2.7, "K"), ("Two Bedroom Suite", "2 BR STE", 118, 4.1, "K"), ("Presidential Suite", "PRESIDENTIAL STE", 210, 8.5, "K")]
FLATS = [("Studio", "STUDIO", 34, 1.0, "KT"), ("Deluxe Studio", "DLX STUDIO", 41, 1.16, "KT"), ("One Bedroom Apartment", "1 BR APT", 58, 1.5, "K"), ("Deluxe One Bedroom Apartment", "DLX 1 BR APT", 66, 1.7, "K"),
         ("Two Bedroom Apartment", "2 BR APT", 96, 2.3, "K"), ("Three Bedroom Apartment", "3 BR APT", 138, 3.1, "K")]
RESORT = [*HOTEL[2:], ("Deluxe Room with Terrace", "DLX RM TERRACE", 40, 1.6, "KT"), ("Beach Villa", "BEACH VILLA", 190, 6.2, "K")]
OWN_NAMES = ["Serenity", "Oasis", "Pearl", "Orchid", "Falcon", "Jasmine", "Amber", "Zenith", "Mirage", "Saffron"]                # a suite some hotels gave a name of its own
BED = {"K": ("1 King Bed", "KNG", "King"), "T": ("2 Twin Beds", "TWN", "Twin"), "": ("", "", "")}
MISSPELT = {"Standard": "Stndrd", "Superior": "Superier", "Deluxe": "Delux", "Premium": "Premuim", "Executive": "Excutive", "Family": "Familly", "Presidential": "Presidental"}


def spellings(full: str, code: str, bed: str, view: str, size: int, rnd) -> list:
    """One room as eleven kinds of supplier would write it. [(name, kind)], no name twice."""
    b, v, v2 = BED[bed], f"{view} View" if view else "", f"{view.upper()} VW" if view else ""
    j = lambda *x: ", ".join(y for y in x if y)  # noqa: E731
    s = lambda *x: " ".join(y for y in x if y)  # noqa: E731
    offer = rnd.choice(["20% off spa", "15% off on F&B", "Early check-in", "Free airport shuttle"])
    wrong = next((full.replace(k, w) for k, w in MISSPELT.items() if k in full), full)
    X = [j(full, b[0], v), s(code, b[1], {"Sea": "SV", "City": "CV", "Garden": "GV", "Pool": "PV"}.get(view, v2)), s(full, b[2], f"with {v}" if v else ""), s(full, b[2], v).upper(), full, f"{full} ({b[0]})" if bed else f"{full} (2 Adults)",
         j(wrong, f"{b[2]} Bed" if bed else ""), s(full, "-", v or "Non Smoking"), f"{full} {size} sqm", s(code, "2AD"), f"{full} - {offer}"]
    return [(n, k) for k, n in enumerate(X)]


LUXURY = re.compile(r"ritz|four seasons|burj al arab|address|atlantis|bulgari|armani|one&only|regis|waldorf|anantara|fairmont|raffles|versace|mandarin|kempinski|shangri|jumeirah (al|beach|emir|zab|mina)|w dubai|five |lana|nikki", re.I)
KNOWN = re.compile(r"hilton|marriott|sheraton|westin|hyatt|rotana|m[öo]venpick|radisson|sofitel|intercontinental|crowne|pullman|meridien|doubletree|conrad|dusit|taj |grand |swiss[oô]tel|ramada|wyndham|novotel|millennium|address|avani|vida |holiday inn|residence inn|park inn|andaz|edition|rixos|hyde", re.I)
SMALL = re.compile(r"ibis|premier inn|citymax|rove|oyo|express|(?<!holiday )(?<!residence )(?<!park )inn\b|motel|guest", re.I)


def invent(i: int, h: dict) -> dict:
    """Rooms, their names in the suppliers' lists, sizes and a price level for one hotel. The hotel's number is the seed, so a second run gives the same."""
    rnd = random.Random(7000 + i)
    kinds, name = " ".join(h["kinds"]), h["name"]
    flats = "apartment" in kinds or bool(re.search(r"apartment|residence|suites", name, re.I))
    sort = FLATS if flats and not re.search(r"\bhotel (?!apart)", name + " ", re.I) else RESORT if "resort" in kinds or LUXURY.search(name) else HOTEL
    night = rnd.uniform(230, 620) if LUXURY.search(name) else rnd.uniform(130, 260) if sort is RESORT else rnd.uniform(32, 62) if SMALL.search(name) else rnd.uniform(88, 175) if KNOWN.search(name) else rnd.uniform(40, 120)
    most = 5 if sort is FLATS else 8
    pool = [r for r in sort if r[0] != "Beach Villa" or "Sea" in h["views"]]
    rooms = sorted(rnd.sample(pool, min(len(pool), rnd.randint(3 if most < 6 else 4, most))), key=lambda r: r[3])
    if sort in (HOTEL, RESORT) and rnd.random() < .4:                                    # a suite with a name of its own, which some lists describe further
        w = rnd.choice([x for x in OWN_NAMES if x.lower() not in name.lower()])
        rooms.append((f"{w} Suite", f"{w.upper()} STE", rnd.randrange(66, 130), rnd.uniform(3, 5), "K"))
    names = []
    for r, (full, code, m2, worth, beds) in enumerate(rooms):
        m2 = round(m2 * rnd.uniform(.88, 1.14))
        some = [b for b in beds] or [""]
        view = rnd.choice(h["views"]) if rnd.random() < .62 else ""
        X = [x for b in some for v in dict.fromkeys(("", view)) for x in spellings(full, code, b, v, m2, rnd)]
        if full.split()[0] in OWN_NAMES:
            X += [(f"{full} King with Balcony", 2)]
        if sort is RESORT and full in ("Deluxe Room", "Premium Room") and rnd.random() < .5:                    # other words for the same room
            X += [(full.replace(" Room", " Resort Room"), 4), (full.replace(" Room", " Resort Room, 1 King Bed"), 0)]
        X = list(dict((n.lower(), (n, k)) for n, k in X).values())
        rnd.shuffle(X)
        for n, k in X[:rnd.randint(7, 11)]:
            said = []
            for _ in range(rnd.randint(1, 3)):                                           # the suppliers that list this name, and the size they state for it
                off = rnd.uniform(1.27, 1.45) if rnd.random() < .004 else rnd.uniform(.975, 1.025)
                said.append(round(m2 * 10.764 * off) if rnd.random() < .55 else 0)
            names.append((n, r, k, said))
    if rnd.random() < .4:                                                                # a room that the supplier assigns later: its name says nothing
        names.append((rnd.choice(["Run of House", "ROH", "Room", "Room (2 Adults)"]), len(rooms), rnd.choice((1, 4, 5, 9)), [0]))
    return {"night": round(night), "worth": [round(r[3], 2) for r in rooms] + [.93], "names": names}


# ============================================================================ the real part
def hotels() -> tuple:
    L = json.loads((ROOT / "web/static/data/landing.json").read_text(encoding="utf-8"))
    con = duckdb.connect()
    D = con.execute(f"""SELECT * REPLACE (CASE WHEN length(post) < 3 THEN 0::UBIGINT ELSE hash(post) END AS post) FROM (
        SELECT source, src_id, name, {NORMALISE_SQL.format(c='name')} AS nn, lat, lon, category, street, addr_city, phone8, domain, url_key, stars, upper(regexp_replace(coalesce(postcode, ''), '\\W', '', 'g')) AS post
        FROM '{(ROOT / "data/interim/listings.parquet").as_posix()}' WHERE city = 'dubai' AND kind = 'lodging' AND in_bbox AND lat IS NOT NULL)
        WHERE length(nn) > 0 ORDER BY source, src_id""").df()
    assert D["name"].tolist() == L["name"] and D["source"].map(SRC.index).tolist() == L["src"], "landing.json was made from other listings: run web/build_site_data.py"
    D["cl"], D["src"] = L["cl"], L["src"]
    # how sure the hotel model was about each pair, inside the world's records as for the website
    W = pd.read_parquet(ROOT / "data/processed/world_demo.parquet")
    W = W[~(W["lat"].between(24.5, 25.6) & W["lon"].between(54.7, 55.8))]
    I = HotelIndex(np.concatenate([D["nn"], W["nn"]]), np.concatenate([D["lat"], W["lat"]]).astype(float), np.concatenate([D["lon"], W["lon"]]).astype(float),
                   np.concatenate([D["src"], W["source"]]).astype("int16"), np.concatenate([D["post"], W["post"]]).astype("uint64"))
    C = I.candidates(queries=np.arange(len(D)))
    F = I.features(C)
    M = lgb.Booster(model_file=str(ROOT / "data/processed/scale/pair_model.lgb"))
    P = M.predict(F[:, [FEATURES.index(f) for f in M.feature_name()]])
    sure = {(int(a), int(b)): (float(d), float(p)) for a, b, d, p in zip(C["a"], C["b"], F[:, 0], P)}
    t = json.loads((ROOT / "data/processed/scale/scale.json").read_text(encoding="utf-8"))["quality"]["ours"]["at_95"]["threshold"]
    return D, sure, t


def latin(s: str) -> bool:
    return bool(re.search(r"[A-Za-z]{3}", s)) and s.isprintable() and sum(ord(c) > 0x24F for c in s) == 0


def views_at(lat: float, lon: float) -> list:
    """Views that make sense where the hotel stands."""
    v = ["City", "City", "Garden", "Pool"]
    if 25.064 < lat < 25.094 and 55.12 < lon < 55.155:
        v = ["Marina", "Marina", "Sea", "City"]
    elif 25.094 <= lat < 25.15 and 55.10 < lon < 55.17:
        v = ["Sea", "Sea", "Palm", "Garden"]
    elif 25.18 < lat < 25.21 and 55.25 < lon < 55.30:
        v = ["Burj", "Fountain", "City", "City"]
    elif 25.235 < lat < 25.28 and 55.29 < lon < 55.345:
        v = ["Creek", "Creek", "City", "City"]
    elif lon < 55.27 - (25.24 - lat) * .95:                                              # near the open coast, which runs from the south-west to the north-east
        v = ["Sea", "City", "Garden", "Pool"]
    return v


def main():
    D, sure, t95 = hotels()
    meta = json.loads((ROOT / "data/processed/room_group/meta.json").read_text(encoding="utf-8"))
    model = lgb.Booster(model_file=str(ROOT / "data/processed/room_group/model_rules.lgb"))
    versions, out, right, tally = {}, [], Counter(), Counter()
    w, s, e, n = FRAME
    for _, g in D.groupby("cl", sort=True):
        g = g[g["lat"].between(s, n) & g["lon"].between(w, e)]
        kinds = [str(k) for k in g["category"]]
        if g["src"].nunique() < 2 or not any(KINDS.search(k) for k in kinds) or any(NOT_A_STAY.search(k) for k in kinds):
            continue
        g = g[~g.duplicated(["src", "nn"])]
        g = g.assign(name=[x.strip('" ').replace(" , ", ", ") for x in g["name"]])
        good = [x for x in g["name"] if latin(x) and len(x) <= 60]
        if not good or g["src"].nunique() < 2:
            continue
        good = [x for x in good if x.lower() not in {h["name"].lower() for h in out}] or good             # two houses of one chain: the second takes the name that tells it apart
        often = Counter(x.lower() for x in good)
        name = max(good, key=lambda x: (often[x.lower()], x[0].isupper() and not x.isupper(), "dubai" not in x.lower(), bool(re.search(r"hotel|resort|apartment|suites", x, re.I)), len(x)))
        if any(NOT_A_NAME.search(x) for x in g["name"]) or (g["lat"].mean() > SHARJAH[0] and g["lon"].mean() > SHARJAH[1]):
            continue
        rows = list(g.itertuples())
        streets = [clean(r.street) for r in rows if isinstance(r.street, str) and latin(r.street)]
        street = max((x for x in streets if 6 <= len(x) <= 70), key=len, default="")
        lists = [[int(r.src), r.name, round(r.lat, 5), round(r.lon, 5), clean(r.street)[:80] if isinstance(r.street, str) else "", r.domain if isinstance(r.domain, str) else ""] for r in rows]
        pairs = []
        for i, j in combinations(range(len(rows)), 2):
            a, b = rows[i], rows[j]
            q = sure.get((a.Index, b.Index)) or sure.get((b.Index, a.Index))
            if q is None:
                continue
            both = [(x, y) for x, y in ((a.phone8, b.phone8), (a.url_key, b.url_key)) if isinstance(x, str) and isinstance(y, str)]
            pairs.append([i, j, round(q[0]), round(q[1], 3), "agrees" if any(x == y for x, y in both) else "differs" if both else "none", int(q[1] < t95)])
        lat, lon = float(g["lat"].mean()), float(g["lon"].mean())
        h = {"name": name, "stars": int(g["stars"].max()) if g["stars"].notna().any() else 0, "address": street, "lat": round(lat, 5), "lon": round(lon, 5), "lists": lists, "pairs": pairs,
             "kinds": kinds, "views": views_at(lat, lon)}
        h |= invent(len(out), h)
        # Canon's own two steps on the invented names: group them into rooms, then check every group against the stated sizes
        names = [x[0] for x in h["names"]]
        med = lambda v: float(sorted(v)[len(v) // 2]) if v else 0.0  # noqa: E731
        B = build_book(name, names, lambda X: model.predict(X, num_threads=4), meta["in_use"]["stop"], size_ft=[med([z for z in x[3] if z]) for x in h["names"]])
        fam = lambda q, B=B: None if B.family_titles[B.slots[B.by_name[q.lower()]][0]].endswith("type not stated") else B.slots[B.by_name[q.lower()]][0]  # noqa: E731

        def key(q, B=B):
            p = parse_room(split_perks(q)[0])
            return family_key(p, capacity(p), B.own)
        entries = [(x[0], z, ()) for x in h["names"] for z in x[3]]
        E = check_hotel(entries, fam, key)
        h["splits"] = []
        for f in [f for f, v in E.items() if v["verdict"] == "conflict"]:
            v = E[f]
            h["splits"] += [[f, split_off(B, sorted(q for k in part for q in v["parts"][k]["names"]))] for part in split(v)[1:]]
        E = check_hotel(entries, fam, key)
        tally.update(v["verdict"] for v in E.values())
        h["titles"], h["slots"] = B.family_titles, [[f, versions.setdefault(v, len(versions))] for f, v in B.slots]
        h["names"] = [[q, r, k, B.by_name[q.lower()], *z] for q, r, k, z in h["names"]]
        for (_, r1, _, s1, *_), (_, r2, _, s2, *_) in combinations(h["names"], 2):
            same = B.slots[s1][0] == B.slots[s2][0]
            right[("one room" if r1 == r2 else "two rooms") + (", joined" if same else ", apart")] += 1
        del h["kinds"], h["views"]
        out.append(h)
    pack = {"about": "Hotels: real, from Overture Maps (CDLA-Permissive-2.0), OpenStreetMap (ODbL, (c) OpenStreetMap contributors), Wikidata (CC0) and Wikivoyage (CC BY-SA 4.0), matched by Canon. "
                     "Suppliers, room names, room sizes and prices: invented. Written by app/build_open.py. Nothing of TBO's is in this file.",
            "city": "dubai", "checkin": "2027-01-20", "checkout": "2027-01-22", "adults": 2, "listings": len(D), "matched": int(D["cl"].nunique()), "versions": list(versions), "hotels": out}
    E = OpenEngine(pack)
    pack["feeds"] = [[len(hs), sum(len(rs) for _, rs in hs)] for _, hs in E.suppliers("dubai", MOST)[1]]
    pack["cases"] = {**E.count_cases(), "vague": sum(h["titles"][h["slots"][q[3]][0]].endswith("type not stated") for h in out for q in h["names"])}
    pack["hotels"] = pack.pop("hotels")                                                  # the long part last
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(pack, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(f"{OUT.relative_to(ROOT)}: {OUT.stat().st_size / 1e6:.2f} MB, {len(out)} hotels, {sum(len(h['lists']) for h in out)} listings, {sum(len(h['names']) for h in out):,} room names, {sum(len(h['titles']) for h in out):,} rooms")
    print("verdicts:", dict(tally), "| pairs of invented names:", dict(right))
    print("first model below its bar, joined by the second look or through a third listing:", sum(p[5] for h in out for p in h["pairs"]), "of", sum(len(h["pairs"]) for h in out), "pairs")
    print("offers of 1, 12 and", MOST, "suppliers:", *(f"{sum(f[1] for f in pack['feeds'][:k]):,}" for k in (1, 12, MOST)))
    wrong = defaultdict(list)
    for h in out:
        by = defaultdict(set)
        for q in h["names"]:
            by[q[1]].add(h["slots"][q[3]][0])
        for r, fs in by.items():
            if len(fs) > 1:
                wrong[" / ".join(sorted(h["titles"][f] for f in fs))].append(h["name"])
    print("rooms shown as several:", Counter({k: len(v) for k, v in wrong.items()}).most_common(12))


if __name__ == "__main__":
    main()
