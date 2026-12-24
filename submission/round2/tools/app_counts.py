"""Writes submission/round2/data/app_counts.json: the counts the demo app shows, so that tools/check_deck.py can check the numbers of the guide to the video.

Asks the app's own functions (app/server.py) for what its pages show: the saved Dubai answer with TBO alone and with 69 simulated suppliers beside
it, the hotel with the most offers (the first one under "Sort: Most offers"), and the live run on open data. Counts only: no hotel code, hotel
name or room name is written, and no run time, because that differs from run to run.

Usage: .venv\\Scripts\\python.exe -X utf8 scripts\\twice.py --out submission\\round2\\data\\app_counts.json -- submission\\round2\\tools\\app_counts.py
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from app import server  # noqa: E402
from app.engine import MOST, Engine  # noqa: E402

E = server.E = Engine()
E.invent()
out = {"source": "app/server.py on TBO's saved Dubai answer; suppliers beyond TBO are simulated; live_run on open data. Counts only"}
for key, n in (("tbo_alone", 1), ("most_suppliers", MOST)):
    s = server.search({"city": "dubai", "suppliers": str(n)})
    out[key] = {"suppliers": s["suppliers"], "offers": s["before"]["offers"], **s["after"]}
top = max(s["cards"], key=lambda c: c["offers"])
h = server.hotel({"search": s["id"], "cid": top["cid"]})
out["busiest_hotel"] = {"suppliers": top["suppliers"], "lines": len(h["lines"]), "rooms": len(h["rooms"]), "plans": sum(len(r["plans"]) for r in h["rooms"]), "names_in_its_first_room": h["rooms"][0]["merged"]}
E.world_start()
while E.world.get("running"):
    time.sleep(.2)
assert "error" not in E.world, E.world["error"]
out["live_run"] = {"records": E.world["records"], "pairs": E.world["pairs"], "matches": E.world["joined"], "only_the_second_look": E.world["found"]}
dst = ROOT / "submission/round2/data/app_counts.json"
dst.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
print(json.dumps(out))
