"""The demo app on open data, and its copy on the website. Run: python -m pytest -q tests"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import api  # noqa: E402
from app.open_engine import LISTS, PACK, OpenEngine  # noqa: E402
from web.build_demo import SITE, copies, reports  # noqa: E402


@pytest.fixture(scope="module")
def E():
    engine = OpenEngine()
    api.use(engine)
    return engine


def ask(path, query="", body=None):
    code, text = api.answer(path, query, body and json.dumps(body))
    return code, json.loads(text)


@pytest.mark.parametrize("n", [1, 12, 70])
def test_a_search_shows_every_hotel_once_and_loses_no_offer(E, n):
    code, r = ask("/api/search", f"city=dubai&suppliers={n}")
    feeds = ask("/api/suppliers")[1]["feeds"][:n]
    assert code == 200 and r["before"] == {"hotel_answers": sum(f[0] for f in feeds), "offers": sum(f[1] for f in feeds)}
    assert len({c["cid"] for c in r["cards"]}) == len(r["cards"]) == r["after"]["hotels"] <= len(E.stays)
    assert sum(c["offers"] for c in r["cards"]) == r["before"]["offers"]


def test_a_hotel_page_and_its_evidence(E):
    s = ask("/api/search", "city=dubai&suppliers=12")[1]
    for card in s["cards"][::60]:
        code, h = ask("/api/hotel", f"search={s['id']}&cid={card['cid']}")
        assert code == 200 and len(h["lines"]) == card["offers"] == sum(len(p["offers"]) for r in h["rooms"] for p in r["plans"])
        assert len(h["match"]["codes"]) >= 2 and {c["code"] for c in h["match"]["codes"]} <= set(LISTS)
        for r in h["rooms"]:
            if r["merged"] > 1:
                code, v = ask("/api/evidence", f"cid={card['cid']}&family={r['family']}")
                assert code == 200 and v["verdict"] == r["verdict"] and sum(len(p["names"]) + p["more"] for p in v["parts"]) == r["merged"]


def test_every_case_can_be_opened(E):
    x = ask("/api/cases")[1]
    for hotel, family, kind, title, n, _ in ([r[1], r[2], r[0], r[3], r[4], r[5]] for r in x["rows"][::97]):
        v = ask("/api/evidence", f"cid={x['hotels'][hotel][0]}&family={family}")[1]
        assert v["title"] == title and v["verdict"] == x["kinds"][kind] and v["names"] == n


def test_names_typed_by_a_visitor(E):
    r = ask("/api/try", body={"hotel": "Pearl Hotel", "names": ["2BR Suite", "Two Bedroom Suite - BB", "Run of House"]})[1]
    assert r["names"] == 3 and len(r["rooms"]) == 2


def test_wrong_questions_get_a_sentence(E):
    for path, query in (("/api/search", "city=paris"), ("/api/hotel", "search=none&cid=h1"), ("/api/nothing", ""), ("/api/evidence", "cid=h1")):
        code, r = ask(path, query)
        assert code == 400 and r["error"]


def test_the_demo_needs_no_package():
    """Python alone (-S leaves every installed package out), as in a fresh copy of the repository."""
    code = "import sys; sys.path.insert(0, '.'); from app import api; from app.open_engine import OpenEngine; api.use(OpenEngine()); print(api.answer('/api/search', 'city=dubai&suppliers=3')[0], 'numpy' in sys.modules and hasattr(sys.modules['numpy'], 'array'))"
    r = subprocess.run([sys.executable, "-X", "utf8", "-S", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.stdout.split() == ["200", "False"], r.stderr


def test_the_open_data_is_open():
    P = json.loads(PACK.read_text(encoding="utf-8"))
    for h in P["hotels"]:
        assert len({x[0] for x in h["lists"]}) >= 2 and all(0 <= x[0] < len(LISTS) for x in h["lists"])                # known to at least two of the four open lists
        assert h["name"] in {x[1].strip('" ').replace(" , ", ", ") for x in h["lists"]}                                # and the name is one of theirs


def test_the_website_has_exact_copies():
    here = copies()
    for to, of in here.items():
        same = to.read_bytes() == of.read_bytes() if of.suffix == ".bin" else to.read_text(encoding="utf-8") == of.read_text(encoding="utf-8")
        assert same, f"{of.relative_to(ROOT)} changed: run web/build_demo.py"
    assert (SITE / "reports.json").read_text(encoding="utf-8") == reports(), "a report changed: run web/build_demo.py"
    there = {p for d in (SITE, ROOT / "web/static/py") for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert there == {*here, SITE / "reports.json"}
