"""What TBO's staging Hotel API data looks like: hotel lists, hotel details, room lists, a live search probe.

Reads data/raw/tbo/ (from scripts/download/tbo_static.py) and writes reports/eda/tbo_staging.{md,json}.
The report carries aggregates only: no hotel codes or records leave data/ (TBO data stays private; the repo is public).

    .venv\\Scripts\\python.exe -I -X utf8 scripts\\eda\\eda_tbo.py
"""
from __future__ import annotations

import collections
import gzip
import json
import re
import sys
from pathlib import Path

import numpy as np
from rapidfuzz import fuzz
from sklearn.neighbors import BallTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.rooms import parse_room  # noqa: E402

RAW = ROOT / "data" / "raw" / "tbo"
OUT = ROOT / "reports" / "eda"
CITIES = {"dubai": "hotels_dubai_115936", "delhi": "hotels_delhi_130443"}


def load(p: Path):
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())).strip()


def q(a, ps=(50, 90, 99)):
    a = np.asarray(a, dtype=float)
    return {f"p{p}": float(np.percentile(a, p)) for p in ps} | {"max": float(a.max()), "mean": float(a.mean())} if len(a) else {}


def hotel_pairs(H: list[dict], radius_m=150.0, min_ts=90) -> dict:
    """Naive duplicate rule inside one TBO city list: different hotel codes, < radius_m apart, name token-set >= min_ts."""
    H = [h for h in H if h.get("HotelName") and h.get("Latitude") not in (None, "")]
    lat = np.array([float(h["Latitude"]) for h in H])
    lon = np.array([float(h["Longitude"]) for h in H])
    ok = np.abs(lat) > 0.1
    nn = [norm(h["HotelName"]) for h in H]
    tree = BallTree(np.radians(np.c_[lat, lon]), metric="haversine")
    idx, dist = tree.query_radius(np.radians(np.c_[lat, lon]), r=radius_m / 6371000, return_distance=True)
    n_pairs = same_xy = same_name_xy = 0
    involved = set()
    for i, (js, ds) in enumerate(zip(idx, dist)):
        for j, d in zip(js, ds):
            if j > i and ok[i] and ok[j] and fuzz.token_set_ratio(nn[i], nn[j]) >= min_ts:
                n_pairs += 1
                involved.update((i, j))
                same_xy += d * 6371000 < 1
                same_name_xy += (d * 6371000 < 1) and nn[i] == nn[j]
    return {"hotels_with_coords": int(ok.sum()), "candidate_pairs": n_pairs, "hotels_in_a_pair": len(involved),
            "pairs_same_coordinates": int(same_xy), "pairs_same_name_and_coordinates": int(same_name_xy)}


def main() -> None:
    res = {"cities": {}}
    for key, stem in CITIES.items():
        H = load(RAW / f"{stem}.json.gz")
        r = {"hotel_list": len(H), "missing_name": sum(not h.get("HotelName") for h in H),
             "city_names_in_list": collections.Counter((h.get("CityName") or "").strip() for h in H).most_common(8),
             "rating": dict(collections.Counter(h.get("HotelRating") for h in H)), "pairs": hotel_pairs(H)}
        D = [x for p in sorted((RAW / f"details_{key}").glob("*.json.gz")) for x in load(p)]
        if D:
            rooms = [h.get("RoomDetails") or [] for h in D]
            n = np.array([len(x) for x in rooms])
            uniq = np.array([len({norm(y.get("RoomName", "")) for y in x}) for x in rooms])
            # parser signatures on hotels with a room list (cap the per-hotel work for speed: every name is parsed)
            sig = np.array([len({parse_room(y.get("RoomName", "")).signature() for y in x}) if x else 0 for x in rooms])
            has = n > 0
            r["details"] = {
                "hotels_with_details": len(D),
                "fields_present": {f: int(sum(bool(h.get(f)) for h in D)) for f in
                                   ("PhoneNumber", "Email", "HotelWebsiteUrl", "Map", "Images", "HotelFacilities", "Description")},
                "images_per_hotel": q([len(h.get("Images") or []) for h in D]),
                "hotels_with_room_list": int(has.sum()),
                "room_entries_total": int(n.sum()),
                "room_entries_per_hotel": q(n[has]),
                "unique_room_names_per_hotel": q(uniq[has]),
                "parser_signatures_per_hotel": q(sig[has]),
                "hotels_over_100_room_entries": int((n > 100).sum()),
                "hotels_over_500_room_entries": int((n > 500).sum()),
                "room_size_given": int(sum(1 for x in rooms for y in x if str(y.get("RoomSize", "")).strip() not in ("", "0 ft", "0"))),
            }
        res["cities"][key] = r
        print(key, json.dumps(r, default=str)[:400])

    city_runs = sorted((RAW / "search").glob("city_*.json.gz"))
    if city_runs:
        run = load(city_runs[-1])
        S = run["results"]
        lat = [c[1] for c in run["calls"]]
        keys = sorted({k for h in S for rm in h["Rooms"] for k in rm})
        tails = collections.Counter("!".join(rm["BookingCode"].split("!TB!")[3:]) for h in S for rm in h["Rooms"])
        res["search_probe"] = {"city": run["city"], "stay": f"{run['checkin']} to {run['checkout']}, {run['adults']} adults",
                               "hotels_asked": run["hotels_asked"], "requests": len(lat), "wall_s": run["wall_s"],
                               "request_latency_s": q(lat), "hotels_with_rooms": len(S),
                               "rooms_per_hotel": q([len(h["Rooms"]) for h in S]), "rooms_total": sum(len(h["Rooms"]) for h in S),
                               "room_fields": keys, "supplier_field_present": any("upplier" in k for k in keys),
                               "booking_code_tails": tails.most_common(5)}

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tbo_staging.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    write_md(res)


def write_md(res: dict) -> None:
    L = ["# TBO staging Hotel API: what the data looks like", "",
         "Built by `scripts/eda/eda_tbo.py` from `data/raw/tbo/` (`scripts/download/tbo_static.py`). Staging serves static content for",
         "two cities only, Dubai and Delhi. Aggregates only: TBO records stay in `data/` and are not published.", ""]
    for key, r in res["cities"].items():
        p = r["pairs"]
        L += [f"## {key.title()}", "",
              f"- Hotel list: **{r['hotel_list']:,}** hotel codes ({r['missing_name']} without a name). City names inside the list: "
              + ", ".join(f"{n or '(blank)'} {c}" for n, c in r["city_names_in_list"]) + ".",
              f"- Naive duplicate rule inside TBO's own list (different codes, under 150 m apart, name token-set >= 90): "
              f"**{p['candidate_pairs']:,} candidate pairs** touching {p['hotels_in_a_pair']:,} hotels; {p['pairs_same_coordinates']:,} pairs share "
              f"exact coordinates, {p['pairs_same_name_and_coordinates']:,} share name and coordinates. Not all are duplicates: hotel vs its "
              "residences or serviced apartments is a different product. This is the pool the matcher has to judge."]
        d = r.get("details")
        if d:
            e, u, s = d["room_entries_per_hotel"], d["unique_room_names_per_hotel"], d["parser_signatures_per_hotel"]
            L += [f"- Hotel details for {d['hotels_with_details']:,} hotels; {d['hotels_with_room_list']:,} carry a room list, "
                  f"**{d['room_entries_total']:,} room entries** in all.",
                  f"- Room entries per hotel: median {e['p50']:.0f}, p90 {e['p90']:.0f}, max **{e['max']:.0f}**; "
                  f"{d['hotels_over_100_room_entries']:,} hotels list over 100, {d['hotels_over_500_room_entries']:,} over 500. "
                  f"Distinct names per hotel: p90 {u['p90']:.0f}, max {u['max']:.0f}. The exact-signature room parser still leaves p90 "
                  f"{s['p90']:.0f} and max {s['max']:.0f} groups per hotel: far more room types than any hotel has, so grouping "
                  "room names inside a hotel is the open problem.",
                  f"- Fields present: " + ", ".join(f"{k} {v:,}" for k, v in d["fields_present"].items()) + "."]
        L.append("")
    sp = res.get("search_probe")
    if sp:
        lt = sp["request_latency_s"]
        L += ["## Live search, one full city", "",
              f"- {sp['city'].title()}, {sp['stay']}: {sp['hotels_asked']:,} hotel codes sent the documented way, {sp['requests']} requests "
              f"of up to 100 codes, 4 in parallel: **{sp['wall_s']:.0f} s wall**; per request median {lt['p50']:.1f} s, max {lt['max']:.1f} s.",
              f"- {sp['hotels_with_rooms']:,} hotels returned rooms ({sp['rooms_total']:,} rooms); rooms per hotel median "
              f"{sp['rooms_per_hotel']['p50']:.0f}, max {sp['rooms_per_hotel']['max']:.0f}. Staging availability is thin: few hotels answer.",
              f"- Room fields: {', '.join(sp['room_fields'])}. **Supplier field present: {sp['supplier_field_present']}**; "
              f"booking-code tails: {sp['booking_code_tails']}. Search results are TBO's merged view: they do not say which supplier "
              "a rate comes from.", ""]
    (OUT / "tbo_staging.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
