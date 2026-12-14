"""Download TBO staging static content (hotel lists and hotel details) for the cities staging serves: Dubai and Delhi.

TBO's docs: static data is meant to be downloaded and refreshed every 15 days; on staging only Delhi (domestic) and Dubai
(international) are offered. Output goes to data/raw/tbo/ (gitignored, never committed: TBO data stays private).

    .venv\\Scripts\\python.exe -X utf8 scripts\\download\\tbo_static.py [--details] [--chunk 50]

Re-runnable: skips files that exist. Requests run one at a time with a pause, to stay light on the staging server.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from canon.tbo import TBOError, TBOHotelClient  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "data" / "raw" / "tbo"
CITIES = {"dubai": ("AE", "Dubai"), "delhi": ("IN", "New Delhi / Delhi")}  # city names as staging spells them


def save(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)


def load(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--details", action="store_true", help="also download HotelDetails (with rooms) for every hotel")
    ap.add_argument("--chunk", type=int, default=50, help="hotel codes per HotelDetails request")
    ap.add_argument("--pause", type=float, default=0.3)
    a = ap.parse_args()
    c = TBOHotelClient()

    for key, (cc, city_name) in CITIES.items():
        cl_path = OUT / f"citylist_{cc}.json.gz"
        if not cl_path.exists():
            save(cl_path, c.city_list(cc))
        cities = load(cl_path)
        exact = [x for x in cities if x["Name"].split(",")[0].strip().lower() == city_name.lower()]  # Delhi: code 130443
        if not exact:
            print(f"{key}: no city named {city_name!r} in {cc}; candidates:",
                  [x for x in cities if key in x["Name"].lower()][:10])
            continue
        code = exact[0]["Code"]
        hl_path = OUT / f"hotels_{key}_{code}.json.gz"
        if not hl_path.exists():
            save(hl_path, c.tbo_hotel_codes(code))
        hotels = load(hl_path)
        print(f"{key}: city {code}, {len(hotels)} hotels in the code list")

        if not a.details:
            continue
        codes = [h["HotelCode"] for h in hotels]
        ddir = OUT / f"details_{key}"
        for i in range(0, len(codes), a.chunk):
            p = ddir / f"{i:06d}.json.gz"
            if p.exists():
                continue
            try:
                save(p, c.hotel_details(codes[i:i + a.chunk], rooms=True))
            except TBOError as e:
                print(f"  chunk {i}: {e}")
            time.sleep(a.pause)
            if (i // a.chunk) % 20 == 0:
                print(f"  {key}: details {i + a.chunk}/{len(codes)}", flush=True)

    lat = [t for m, t, s, b in c.calls]
    if lat:
        lat.sort()
        print(f"{len(lat)} calls, median {lat[len(lat) // 2]:.2f}s, max {lat[-1]:.2f}s")


if __name__ == "__main__":
    main()
