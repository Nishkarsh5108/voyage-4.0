"""One full-city availability search on TBO staging, sent the documented way (chunks of 100 hotel codes, in parallel).

Saves the merged response to data/raw/tbo/search/city_<key>_<checkin>.json.gz (gitignored) and prints the per-request latency.
This is the payload the search-time merge has to handle, so it is the input for the latency benchmark.

    .venv\\Scripts\\python.exe -X utf8 scripts\\download\\tbo_search_probe.py --city dubai --checkin 2027-01-20 --nights 2

Read-only: Search only. No PreBook or Book. Keep --workers small; this is a shared staging server.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.tbo import TBOHotelClient  # noqa: E402

RAW = ROOT / "data" / "raw" / "tbo"
LISTS = {"dubai": "hotels_dubai_115936", "delhi": "hotels_delhi_130443"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="dubai", choices=sorted(LISTS))
    ap.add_argument("--checkin", default="2027-01-20")
    ap.add_argument("--nights", type=int, default=2)
    ap.add_argument("--adults", type=int, default=2)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()

    with gzip.open(RAW / f"{LISTS[a.city]}.json.gz", "rt", encoding="utf-8") as f:
        codes = [h["HotelCode"] for h in json.load(f) if h.get("HotelName")]
    co = (dt.date.fromisoformat(a.checkin) + dt.timedelta(days=a.nights)).isoformat()
    c = TBOHotelClient()
    t = time.perf_counter()
    res = c.search_city(codes, a.checkin, co, workers=a.workers, adults=a.adults)
    wall = time.perf_counter() - t

    out = RAW / "search" / f"city_{a.city}_{a.checkin}.json.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt", encoding="utf-8") as f:
        json.dump({"city": a.city, "checkin": a.checkin, "checkout": co, "adults": a.adults, "hotels_asked": len(codes),
                   "wall_s": wall, "calls": [(m, s, st, b) for m, s, st, b in c.calls], "results": res}, f, ensure_ascii=False)
    lat = sorted(s for m, s, st, b in c.calls)
    print(f"{a.city}: {len(codes)} codes in {len(lat)} requests ({a.workers} in parallel), {wall:.1f}s wall; "
          f"request latency median {lat[len(lat) // 2]:.1f}s, max {lat[-1]:.1f}s; "
          f"{len(res)} hotels with rooms, {sum(len(h['Rooms']) for h in res)} rooms -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
