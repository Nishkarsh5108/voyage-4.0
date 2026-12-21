"""Writes submission/round2/data/tbo_room_counts.json: how TBO's room entries spread over the hotels of each city, as counts only.

Reads TBO's staging catalogue in data/raw/tbo/details_<city>/ (scripts/download/tbo_static.py), the same files as scripts/eda/eda_tbo.py.
The output holds no hotel code, name or room name: per city, the room-entry counts of the hotels that list more than 500 entries (sorted,
without their codes) and the totals of the other size classes. The deck checks its totals against reports/eda/tbo_staging.json.

Usage: .venv\\Scripts\\python.exe -X utf8 scripts\\twice.py --out submission\\round2\\data\\tbo_room_counts.json -- submission\\round2\\tools\\tbo_counts.py
"""
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data/raw/tbo"
CLASSES = [("over 500", 501, None), ("101 to 500", 101, 500), ("11 to 100", 11, 100), ("2 to 10", 2, 10), ("1", 1, 1)]

out = {"source": "data/raw/tbo/details_<city>/*.json.gz, TBO staging catalogue; counts only", "cities": {}}
for city in ("dubai", "delhi"):
    files = sorted((RAW / f"details_{city}").glob("*.json.gz"))
    assert files, f"no TBO details for {city}"
    n = []
    for p in files:
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            n += [len(h.get("RoomDetails") or []) for h in json.load(fh)]
    listed = sorted((x for x in n if x > 0), reverse=True)
    c = {"hotels": len(n), "hotels_with_room_list": len(listed), "room_entries_total": sum(listed), "classes": []}
    for name, lo, hi in CLASSES:
        xs = [x for x in listed if x >= lo and (hi is None or x <= hi)]
        c["classes"].append({"entries_per_hotel": name, "hotels": len(xs), "entries": sum(xs)})
    c["over_500_each"] = [x for x in listed if x > 500]
    out["cities"][city] = c
dst = ROOT / "submission/round2/data/tbo_room_counts.json"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(json.dumps(out, indent=1), encoding="utf-8")
print({k: (v["hotels_with_room_list"], v["room_entries_total"]) for k, v in out["cities"].items()})
