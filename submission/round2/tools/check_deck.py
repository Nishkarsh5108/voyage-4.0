"""Checks the Round 2 deck against its sources, by script and not by eye.

1. Every registered number (data/deck_numbers.json, written by tools/build_deck.js) is read again from its result file: a JSON key, a regular
   expression in a generated report, or arithmetic over other registered numbers. Its value must be the same, and the text on the slide must
   be that value as formatted (rounding included).
2. The rendered PDF (PowerPoint's export of the deck) is read page by page. Every number that stands alone on a page must be one the register
   puts on that slide; every registered number must appear on its page.
3. The .pptx itself: every slide has speaker notes, no text is set below 10.5 pt, and only the deck's fonts are named.
4. The video script: every number in its "Say" column is a number of the deck, or one that the website or the demo app shows (read from their files).

Writes qa/check_report.md and exits non-zero on any failure.
Usage: .venv\\Scripts\\python.exe -X utf8 submission\\round2\\tools\\check_deck.py
"""
import json
import math
import re
import sys
import zipfile
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[3]
R2 = ROOT / "submission/round2"
REG = json.loads((R2 / "data/deck_numbers.json").read_text(encoding="utf-8"))
DECK = ROOT / REG["deck"]
PDF = DECK.with_suffix(".pdf")
TOKEN = re.compile(r"(?<![A-Za-z\d])\d+(?:[.,]\d+)*(?![A-Za-z\d])")
FONTS = {"Franklin Gothic Medium", "Franklin Gothic Book", "Consolas"}
MIN_SZ = 1050  # hundredths of a point
fail: list[str] = []
log: list[str] = []


def follow(obj, path):
    for k in path:
        if isinstance(k, dict):
            hit = [e for e in obj if all(e.get(a) == b for a, b in k.items())]
            assert len(hit) == 1, f"{path}: {len(hit)} elements match {k}"
            obj = hit[0]
        else:
            obj = obj[k]
    return obj


# 1. recompute every reference from its source
cache: dict = {}
val: dict = {}
pending = dict(REG["refs"])
while pending:
    progressed = False
    for name, r in list(pending.items()):
        if r.get("file") and r.get("path") is not None:
            f = ROOT / r["file"]
            cache.setdefault(f, json.loads(f.read_text(encoding="utf-8")))
            v = follow(cache[f], r["path"])
        elif r.get("md"):
            text = (ROOT / r["file"]).read_text(encoding="utf-8")
            m = re.search(r["md"], text)
            assert m, f"{name}: /{r['md']}/ not found in {r['file']}"
            v = float(m.group(r["group"]).replace(",", ""))
        elif r.get("derived"):
            names = set(re.findall(r"[A-Za-z_]\w*", r["derived"])) - {"sqrt"}
            if not names <= set(val):
                continue
            v = eval(r["derived"], {"__builtins__": {}, "sqrt": math.sqrt}, {k: val[k] for k in names})  # noqa: S307 (our own register)
        else:
            raise SystemExit(f"{name}: no source")
        if not isinstance(v, (int, float)) or abs(v - r["value"]) > 1e-9 * max(1, abs(v)):
            fail.append(f"value: {name} is {v!r} in its source, {r['value']!r} in the register")
        val[name] = v
        del pending[name]
        progressed = True
    if not progressed:
        raise SystemExit(f"cannot resolve: {sorted(pending)}")
log.append(f"{len(val)} numbers read again from their sources")

ABS = {"pt1", "pt2", "abs1"}


def as_shown(e) -> None:
    t = e["text"].replace("−", "-").replace("$", "").replace("%", "").replace(",", "")
    m = re.search(r"[-+]?\d+(?:\.\d+)?", t)
    shown = float(m.group())
    want = val[e["name"]] * e["scale"]
    if e["kind"] in ABS:
        want = abs(want)
    if abs(shown - want) > 0.5 * 10 ** -e["decimals"] + 1e-9:
        fail.append(f"format: slide {e['slide']}, {e['name']} shows {e['text']!r} for {want!r}")


slides = [e for e in REG["slides"] if e["kind"] != "label"]
for e in slides + REG["notes"]:
    as_shown(e)
log.append(f"{len(slides)} numbers on slides and {len(REG['notes'])} in the notes match their sources as formatted")

# 2. the rendered PDF
pages = [p.extract_text() or "" for p in PdfReader(str(PDF)).pages]
if len(pages) != 10:
    fail.append(f"pdf: {len(pages)} pages, expected 10")
unexplained = 0
for i, text in enumerate(pages, start=1):
    flat = re.sub(r"\s+", " ", text)
    ok = set()
    for e in REG["slides"]:
        if e["slide"] == i:
            ok.update(TOKEN.findall(e["text"]))
    for t in TOKEN.findall(flat):
        if t not in ok:
            unexplained += 1
            fail.append(f"pdf: slide {i} shows the number {t!r}, which the register does not put there")
    for e in REG["slides"]:
        if e["slide"] == i and e["kind"] != "label":
            for t in TOKEN.findall(e["text"]):
                if t not in TOKEN.findall(flat):
                    fail.append(f"pdf: slide {i} lacks {e['text']!r} ({e['name']})")
log.append(f"pdf: {len(pages)} pages read; every number on them is a registered one" if not unexplained else f"pdf: {unexplained} unexplained numbers")

# 3. the pptx: notes, sizes, fonts
with zipfile.ZipFile(DECK) as z:
    names = z.namelist()
    sl = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.search(r"\d+", n.split("/")[-1]).group()))
    for n in sl:
        k = int(re.search(r"(\d+)\.xml", n).group(1))
        x = z.read(n).decode("utf-8")
        rel = z.read(n.replace("slides/", "slides/_rels/") + ".rels").decode("utf-8")
        note = re.search(r'Target="\.\./notesSlides/(notesSlide\d+\.xml)"', rel)
        if not note:
            fail.append(f"pptx: slide {k} has no speaker notes")
        else:
            nx = z.read("ppt/notesSlides/" + note.group(1)).decode("utf-8")
            words = len(re.sub(r"<[^>]+>", " ", nx).split())
            if words < 60:
                fail.append(f"pptx: slide {k} notes are short ({words} words)")
        for sz in map(int, re.findall(r'\bsz="(\d+)"', x)):
            if sz < MIN_SZ:
                fail.append(f"pptx: slide {k} sets text at {sz / 100} pt")
        for face in set(re.findall(r'typeface="([^"]+)"', x)):
            if face not in FONTS:
                fail.append(f"pptx: slide {k} names the font {face!r}")
    for n in (n for n in names if re.fullmatch(r"ppt/charts/chart\d+\.xml", n)):
        x = z.read(n).decode("utf-8")
        for sz in map(int, re.findall(r'\bsz="(\d+)"', x)):
            if sz < MIN_SZ:
                fail.append(f"pptx: {n} sets text at {sz / 100} pt")
log.append(f"pptx: {len(sl)} slides, each with notes; no text below {MIN_SZ / 100} pt; fonts {sorted(FONTS)}")

# 4. the video script: every number it speaks is a number of the deck (slides or notes), or one the website or the app shows, rounded as it is said
web, story = (json.loads((ROOT / "web/static" / f).read_text(encoding="utf-8")) for f in ("numbers.json", "data/story.json"))
app = json.loads((R2 / "data/app_counts.json").read_text(encoding="utf-8"))  # written by tools/app_counts.py
said = {"3,893": web["dubai"]["hotels"], "31": sum(len(h["offers"]) for h in story["search"]), "6": len(story["search"]), "7.5": web["world"]["all_pairs"] / 1e12,
        "634": app["most_suppliers"]["hotels"], "70": app["most_suppliers"]["suppliers"], "98,000": app["most_suppliers"]["offers"],
        "53": app["busiest_hotel"]["suppliers"], "306": app["busiest_hotel"]["lines"], "8": app["busiest_hotel"]["rooms"], "24": app["busiest_hotel"]["names_in_its_first_room"],
        "900,000": app["live_run"]["records"], "21,850": app["live_run"]["matches"]}
for t, v in said.items():
    digits = t.replace(",", "")
    step = 10 ** -len(digits.split(".")[1]) if "." in digits else 10 ** (len(digits) - len(digits.rstrip("0")))
    if abs(float(digits) - v) > step / 2:
        fail.append(f"video: {t} is said for {v!r}")
known = {t for e in REG["slides"] + REG["notes"] for t in TOKEN.findall(e["text"])} | set(said)
spoken = 0
for line in (R2 / "VIDEO_SCRIPT.md").read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) == 3 and re.match(r"\d+:\d\d", cells[0]):
        for t in TOKEN.findall(cells[2]):
            spoken += 1
            if t not in known:
                fail.append(f"video: {cells[0]} says {t!r}, which is no number of the deck, the website or the app")
log.append(f"video script: {spoken} spoken numbers, each one a number of the deck, the website or the app")

out = R2 / "qa" / "check_report.md"
out.parent.mkdir(exist_ok=True)
out.write_text("# Deck check\n\nWritten by `submission/round2/tools/check_deck.py`.\n\n" + "\n".join(f"- {x}" for x in log) +
               ("\n\n## Failures\n\n" + "\n".join(f"- {x}" for x in fail) if fail else "\n\nNo failures.") + "\n", encoding="utf-8")
print("\n".join(log))
print("\n".join(fail) if fail else "no failures")
sys.exit(1 if fail else 0)
