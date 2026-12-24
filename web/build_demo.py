"""Put the demo app on the website: web/static/demo/ gets the app's pages, web/static/py/ the Python they run in the visitor's browser. Exact copies; tests/test_app.py fails if one differs.

Usage : python web/build_demo.py          after a change in app/static, app/{core,open_engine,api}.py or the files of canon/ below
The pages are the same as those of app/server.py. Without a server they start app/static/js/worker.js, which runs app/api.py on open data (app/open_engine.py).
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES, SITE, PY = ROOT / "app/static", ROOT / "web/static/demo", ROOT / "web/static/py"
REPORTS = ("scale", "serve", "room_group", "room_choice", "room_evidence", "tbo_hotels", "pair_llm")     # what the tab "Scale and accuracy" quotes, see scale() in app/api.py


def copies() -> dict:
    """copy -> original"""
    out = {SITE / p.relative_to(PAGES): p for p in sorted(PAGES.rglob("*")) if p.is_file() and p.name != "delhi.bin"}      # the open data covers Dubai only
    out |= {PY / f"canon/{f}.py": ROOT / f"canon/{f}.py" for f in ("__init__", "_trace", "rooms", "roomgroup", "plans", "serve", "verify")}
    out |= {PY / f"app/{f}.py": ROOT / f"app/{f}.py" for f in ("core", "open_engine", "api")}
    out[PY / "playground.py"] = ROOT / "web/playground.py"
    return out


def reports() -> str:
    return json.dumps({k: json.loads((ROOT / f"reports/models/{k}.json").read_text(encoding="utf-8")) for k in REPORTS}, separators=(",", ":"))


if __name__ == "__main__":
    shutil.rmtree(SITE, ignore_errors=True)
    for to, of in copies().items():
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(of, to)
    (SITE / "reports.json").write_text(reports(), encoding="utf-8", newline="\n")
    files = [p for p in (*SITE.rglob("*"), *PY.rglob("*.py")) if p.is_file()]
    print(f"{len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.1f} MB: web/static/demo and web/static/py")
