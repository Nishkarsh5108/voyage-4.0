"""Writes submission/round2/data/example_rooms.json: the demo app's own invented example ("Try your own names"), grouped by Canon's room model in use.

The hotel and its names are invented and read from app/static/js/try.js (SAMPLE and HOTEL), so nothing here is typed again.
The grouping is the app's own code (app.engine.Engine.try_rooms) with the room model in use (data/processed/room_group), without loading
TBO's catalogue. No TBO name is in the output. Timing is left out, so two runs give the same file (scripts/twice.py).

Usage: .venv\\Scripts\\python.exe -X utf8 scripts\\twice.py --out submission\\round2\\data\\example_rooms.json -- submission\\round2\\tools\\example_rooms.py
"""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import lightgbm as lgb  # noqa: E402

from app.engine import Engine  # noqa: E402

js = (ROOT / "app/static/js/try.js").read_text(encoding="utf-8")
m = re.search(r"const SAMPLE = (\[.*?\])\.join", js, re.S)
h = re.search(r'const HOTEL = "([^"]+)"', js)
assert m and h, "the app's example (SAMPLE, HOTEL) was not found in app/static/js/try.js"
names = json.loads(m.group(1))
G = ROOT / "data/processed/room_group"
eng = SimpleNamespace(rules=lgb.Booster(model_file=str(G / "model_rules.lgb")), meta=json.loads((G / "meta.json").read_text(encoding="utf-8")), facts=Engine.facts)
out = Engine.try_rooms(eng, h.group(1), names)
out.pop("ms")
for k in (k for r in out["rooms"] for v in r["versions"] for k in v["names"]):
    k.pop("words")  # only the page needs them, to colour the words
out = {"source": "app/static/js/try.js SAMPLE, grouped by app.engine.Engine.try_rooms with data/processed/room_group (model in use)",
       "invented": True, "hotel": h.group(1), "stop": eng.meta["in_use"]["stop"], **out}
dst = ROOT / "submission/round2/data/example_rooms.json"
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{out['names']} names -> {len(out['rooms'])} rooms: {dst}")
