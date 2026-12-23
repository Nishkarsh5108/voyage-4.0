"""Builds submission/round2/supporting/ and the ZIP for Unstop's "supporting documents" field, from files in the repository.

Each PDF is rendered from its Markdown source by headless Microsoft Edge (or the Chromium in CANON_BROWSER), in the deck's type and colours, so the PDFs never drift from the
documents they come from. What a document marks as "team only", such as the notes for recording the video, is left out here. Links to files of the repository point to the public repository on GitHub. Three pages are written here:
the index, the ablations (from the three ablation result files, no number typed) and the test report (pytest, run now). The claims
register (xlsx) is written from data/deck_numbers.json, the register the deck itself is built from.

Usage: .venv\\Scripts\\python.exe -X utf8 submission\\round2\\tools\\build_supporting.py [--skip-tests]
       elsewhere: CANON_BROWSER=<path to a Chromium> python submission/round2/tools/build_supporting.py (tests run with that Python)
Output: submission/round2/supporting/*.pdf, *.xlsx, appendix/*.pdf; submission/round2/Canon_Round2_supporting.zip
"""
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import xlsxwriter
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[3]
R2 = ROOT / "submission/round2"
OUT = R2 / "supporting"
GEN = R2 / "docs"  # Markdown written by this script (index, ablations, tests)
REPO = "https://github.com/Nishkarsh5108/voyage-4.0/blob/main/"
# the browser that prints the PDFs: Edge on the team's Windows laptop; elsewhere set CANON_BROWSER to a Chromium (headless, no sandbox)
EDGE = Path(os.environ.get("CANON_BROWSER", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"))
EDGE_EXTRA = [] if os.name == "nt" else ["--no-sandbox"]
VENV_PY = ROOT / ".venv/Scripts/python.exe"
PY = VENV_PY if VENV_PY.exists() else Path(sys.executable)  # the project's environment on Windows, this interpreter elsewhere
ENV_TXT = "the project's Python environment (`.venv`)" if PY == VENV_PY else f"Python {sys.version.split()[0]} on {sys.platform}"
TODAY = dt.date.today().isoformat()
M = ROOT / "reports/models"
md = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table").enable("strikethrough")

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font-family: "Franklin Gothic Book", Arial, Helvetica, sans-serif; color: #15140F; font-size: 10.5pt; line-height: 1.42; }
/* Franklin Gothic Book has no bold cut of its own: without this the browser smears the regular one */
@font-face { font-family: "Real bold"; src: local("Franklin Gothic Demi"), local("Franklin Gothic Medium"); font-weight: bold; }
strong, b { font-family: "Real bold", "Franklin Gothic Book", Arial, Helvetica, sans-serif; }
h1, h2, h3, h4 { font-family: "Franklin Gothic Medium", Arial, Helvetica, sans-serif; font-weight: normal; line-height: 1.2; break-after: avoid; }
h1 { font-size: 21pt; margin: 0 0 4pt; } h2 { font-size: 14pt; margin: 18pt 0 6pt; border-top: 0.75pt solid #15140F; padding-top: 6pt; }
h3 { font-size: 12pt; margin: 14pt 0 4pt; } h4 { font-size: 11pt; margin: 12pt 0 4pt; }
.src { color: #4F4B43; font-size: 9.5pt; margin: 0 0 14pt; border-bottom: 0.75pt solid #D9D4C9; padding-bottom: 8pt; }
a { color: #C03A00; text-decoration: none; }
code, pre { font-family: Consolas, "Courier New", monospace; font-size: 9.5pt; }
pre { background: #F3F1EC; padding: 6pt 8pt; white-space: pre-wrap; word-break: break-word; }
table { border-collapse: collapse; margin: 6pt 0 10pt; font-size: 9.5pt; width: 100%; }
th, td { border-bottom: 0.5pt solid #D9D4C9; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { font-family: "Franklin Gothic Medium", Arial, sans-serif; font-weight: normal; border-bottom: 0.75pt solid #15140F; }
blockquote { margin: 6pt 0; padding-left: 10pt; border-left: 2pt solid #FF4F00; color: #4F4B43; }
.time { white-space: nowrap; }
tr, li, img { break-inside: avoid; } img { display: block; max-width: 100%; margin: 6pt 0 10pt; }
"""


def link_fix(body: str, src: Path | None) -> str:
    """Relative links in a repository document point to the file on GitHub; in-page anchors stay."""
    def fix(m):
        href = m.group(1)
        if re.match(r"^(https?:|mailto:|#)", href) or src is None:
            return m.group(0)
        p = (src.parent / href.split("#")[0]).resolve()
        try:
            rel = p.relative_to(ROOT).as_posix()
        except ValueError:
            return m.group(0)
        return f'href="{REPO}{rel}"'
    body = re.sub(r'href="([^"]+)"', fix, body)
    return body if src is None else re.sub(r'(<img src=")(?!https?:|file:)([^"]+)"', lambda m: f'{m[1]}{(src.parent / m[2]).resolve().as_uri()}"', body)  # pictures are read from the disk


def pdf(title: str, markdown: str, dst: Path, src: Path | None, note: str) -> None:
    body = link_fix(md.render(markdown), src)
    body = re.sub(r"(\d+:\d\d –) (?=\d+:\d\d)", r"<span class='time'>\1</span> ", body)  # in a narrow column a time range breaks after its dash, never before it
    page = (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{html.escape(title)}</title><style>{CSS}</style></head><body>"
            f"<p class='src'>Canon · VoyageHack 4.0, Round 2 · {html.escape(note)}</p>{body}</body></html>")
    with tempfile.TemporaryDirectory() as tmp:
        h = Path(tmp) / "page.html"
        h.write_text(page, encoding="utf-8")
        dst.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", *EDGE_EXTRA, "--no-pdf-header-footer", f"--user-data-dir={Path(tmp) / 'edge'}",
                            f"--print-to-pdf={dst}", h.as_uri()], capture_output=True, text=True, timeout=180)
        assert dst.exists() and dst.stat().st_size > 2000, f"{dst.name}: Edge wrote no PDF ({r.stderr[-300:]})"
    print(f"  {dst.relative_to(R2)}  {dst.stat().st_size:,} bytes")


def for_judges(text: str) -> str:
    """The document without what stands between <!-- team only --> and <!-- /team only -->, and without the marks that only those notes explain."""
    text = re.sub(r"<!-- team only -->.*?<!-- /team only -->\s*", "", text, flags=re.S).replace(" *can go* |", " |")
    left = [n for n in ("team only -->", "*can go*", "**Do not say:**") if n in text]
    assert not left, f"a note to the team is still in the document: {left}"
    return text


def from_repo(rel: str, dst: str, note: str, drop_title: bool = False) -> None:
    src = ROOT / rel
    text = for_judges(src.read_text(encoding="utf-8"))
    pdf(dst, text, OUT / f"{dst}.pdf", src, f"{note} Source: {rel}, as of {TODAY}.")


# ------------------------------------------------------------------ ablations, from the result files
def pts(r):  # [change, low, high] in points
    return f"{r[0]:+.2f} ({r[1]:+.2f} to {r[2]:+.2f})"


def ablations() -> str:
    H, R, T = (json.loads((M / f"ablation_{k}.json").read_text(encoding="utf-8")) for k in ("hotels", "rooms", "tbo"))
    L = ["# What each part is worth: ablations", "",
         "Written by `submission/round2/tools/build_supporting.py` from `reports/models/ablation_hotels.json`, `ablation_rooms.json` and `ablation_tbo.json`. "
         "One part is taken away at a time. The ablations ran after every decision was made (20 Dec 2026), so nothing was chosen from them. "
         "Ranges are 95% bootstraps over whole map tiles (hotels) or hotels (rooms).", "",
         "## Hotels: open data, test map tiles", "",
         f"Train tiles {H['pairs']['train']:,} pairs, threshold tiles {H['pairs']['threshold']:,}, test tiles {H['pairs']['test']:,}. Truth: phones and websites, which no model reads.", "",
         "| Version | Average precision | Change, points | Recall at 95% precision | Change, points |", "|---|---:|---:|---:|---:|"]
    f = H["full model"]
    L.append(f"| **full model, in use** | {f['average_precision']:.4f} | | {100 * f['recall_at_95']:.1f}% | |")
    for grp, title in (("without", "without "), ("only", "only "), ("other models", "")):
        for n, r in H[grp].items():
            L.append(f"| {title}{n} | {r['average_precision']:.4f} | {pts(r['average_precision_change_points'])} | {100 * r['recall_at_95']:.1f}% | {pts(r['recall_at_95_change_points'])} |")
    for n, r in H["training tiles"].items():
        L.append(f"| trained on {n} of the train tiles ({r['tiles']} tiles) | {r['average_precision']:.4f} | {pts(r['average_precision_change_points'])} | {100 * r['recall_at_95']:.1f}% | {pts(r['recall_at_95_change_points'])} |")
    rs = H["split at random instead of by map tile"]
    L += ["", f"**Why map tiles:** split at random instead, the same model shows {100 * rs['recall_at_95']:.1f}% at 95% precision ({rs['test_pairs']:,} test pairs): neighbours leak between train and test. "
          "That figure is never quoted as a result.", "",
          "### The second look: where its band starts", "", H['band']['note'][0].upper() + H['band']['note'][1:] + ".", "", "| Band starts at | Pairs read | Average precision | Recall at 95% |", "|---|---:|---:|---:|"]
    for n, r in H["band"].items():
        if n != "note":
            L.append(f"| {n} | {r['pairs_read']:,} | {r['average_precision']:.4f} | {100 * r['recall_at_95_on_the_curve']:.1f}% |")
    L += ["", "### The vetoes: what they cost", "", "Pairs the model accepts but a veto forbids, and how many of those phones or websites say are one hotel. "
          "The vetoes cost a little recall on open data; they stay because a wrong join costs a refund.", "",
          "| Bar | Veto | Pairs forbidden | Same by phone or website |", "|---|---|---:|---:|"]
    for bar, v in H["veto"].items():
        for k, r in v["forbidden"].items():
            L.append(f"| {bar} | {k} | {r['pairs']:,} | {100 * r['same_by_phone_or_website']:.0f}% |")
    b = H["blocking"]
    L += ["", "### Candidates: blocking settings", "", f"{b['records']:,} records, {b['true_pairs']:,} true pairs ({b['true_pairs_within_1_km']:,} within 1 km).", "",
          "| Setting | True pairs kept | Kept within 1 km | Pairs per record |", "|---|---:|---:|---:|"]
    for n, r in b["settings"].items():
        L.append(f"| {n} | {100 * r['true_pairs_kept']:.1f}% | {100 * r['kept_within_1_km']:.1f}% | {r['pairs_per_record']:.2f} |")
    P = R["pairs"]
    L += ["", "## Rooms", "", f"Pairs: shared rare photos and stated sizes as truth, held-out hotels. {R['what']}.", "",
          "| Taken away | Average precision | Change, points |", "|---|---:|---:|", f"| **nothing (in use)** | {P['full model']['average_precision']:.3f} | |"]
    for grp in ("without features", "without a reading step"):
        for n, r in P[grp].items():
            L.append(f"| {n} | {r['average_precision']:.3f} | {pts(r['change_points'])} |")
    L += ["", "Weighing words by rarity and repairing misspellings show no measurable effect on these pairs.", "",
          f"Whole hotels: {R['hotels_checked']:,} hotels, each grouped by models that never saw it (cross-fitting). A join is contradicted when photos or sizes speak against it.", "",
          "| Rules | Joins | Proved by photos | Contradicted | Contradicted share | Range |", "|---|---:|---:|---:|---:|---|"]
    for n, r in R["hotels"].items():
        lo, hi = r["contradicted_share_range"]
        L.append(f"| {n} | {r['joins']:,} | {r['confirmed_by_photos']:,} | {r['contradicted']:,} | {100 * r['contradicted_share_of_joins']:.1f}% | {100 * lo:.1f} to {100 * hi:.1f}% |")
    L += ["", "## TBO's own list: what each step adds", "", f"{T['tbo_codes']:,} TBO codes with a map pin, Dubai and Delhi. The model was trained on open data only.", "",
          "| Bar | Step | Pairs joined | Hotels | Extra codes | Phone agrees | Phone differs |", "|---|---|---:|---:|---:|---:|---:|"]
    for bar, steps in T["steps"].items():
        for n, r in steps.items():
            L.append(f"| {bar.replace('at_', '')}% | {n} | {r['pairs_joined']:,} | {r['hotels']:,} | {r['extra_codes']:,} | {r['phone_agrees']:,} | {r['phone_differs']:,} |")
    e = T["exact name within 200 m, no model"]
    L += [f"| | exact name within 200 m, no model | {e['pairs_joined']:,} | | {e['extra_codes']:,} | {e['phone_agrees']:,} | {e['phone_differs']:,} |", "",
          "At the strict bar the model alone finds about as many extra codes as equal names do. The name and address rules hold flats, towers and pages apart; "
          "the chain rule (one hotel listed again under a chain's prefix) brings the rest. Phones are weak evidence in TBO's list, because many entries carry a call centre's number."]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ test report
def tests(skip: bool) -> str:
    if skip:
        old = GEN / "12 Test report.md"
        assert old.exists(), "no earlier test report to reuse"
        return old.read_text(encoding="utf-8")
    t = dt.datetime.now()
    r = subprocess.run([str(PY), "-X", "utf8", "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True, timeout=1200)
    out = (r.stdout + r.stderr).strip()
    last = out.splitlines()[-1] if out else ""
    assert r.returncode == 0, f"tests failed: {last}"
    return (f"# Test report\n\nRun on {t:%d %b %Y, %H:%M} by `submission/round2/tools/build_supporting.py`: `pytest -q` in the repository root, "
            f"with {ENV_TXT}.\n\n**Result: {last}**\n\nThe tests cover the hotel matcher, the address and chain rules, "
            "the room parser and grouping, the evidence rules, rate plans and the search-time merge (`tests/`).\n\n## Output\n\n```\n" + out[-6000:] + "\n```\n")


# ------------------------------------------------------------------ claims register
def register(dst: Path) -> None:
    reg = json.loads((R2 / "data/deck_numbers.json").read_text(encoding="utf-8"))
    wb = xlsxwriter.Workbook(str(dst))
    head = wb.add_format({"bold": True, "bottom": 1, "text_wrap": True, "valign": "top"})
    wrap = wb.add_format({"text_wrap": True, "valign": "top"})
    readme = wb.add_worksheet("Read me")
    readme.set_column(0, 0, 110)
    for i, t in enumerate([
        "Canon, Round 2 deck: every number on the slides and in the speaker notes, with where it comes from.",
        "Written from submission/round2/data/deck_numbers.json, the register the deck generator (tools/build_deck.js) fills as it places each number.",
        "Source: a result file and its key, a regular expression in a generated report, or arithmetic over other registered numbers (shown as '= ...').",
        "tools/check_deck.py reads every source again, checks each number as formatted, and checks the rendered PDF: no number on a slide is missing from here.",
        "What may be claimed and how: submission/round2/CLAIMS.md. Layout numbers (step numbers, axis ticks, dates) are left out.",
        f"Written on {TODAY}."]):
        readme.write(i, 0, t, wrap)
    for name, rows in (("On the slides", [e for e in reg["slides"] if e["kind"] != "label"]), ("In the notes", reg["notes"])):
        ws = wb.add_worksheet(name)
        cols = [("Slide", 7), ("Shown as", 14), ("Value in the source", 16), ("Source", 70), ("Measured against", 48), ("Name in the register", 18)]
        for c, (h, w) in enumerate(cols):
            ws.write(0, c, h, head)
            ws.set_column(c, c, w, wrap)
        for i, e in enumerate(rows, start=1):
            ref = reg["refs"][e["name"]]
            src = (f"{ref['file']} → " + " → ".join(json.dumps(k) if isinstance(k, dict) else str(k) for k in ref["path"])) if ref.get("path") is not None else \
                (f"{ref['file']} /{ref['md']}/" if ref.get("md") else f"= {ref['derived']}")
            ws.write_row(i, 0, [e["slide"], e["text"], ref["value"], src, ref.get("against", ""), e["name"]])
        ws.freeze_panes(1, 0)
        ws.autofilter(0, 0, len(rows), len(cols) - 1)
    wb.close()
    print(f"  {dst.relative_to(R2)}  {dst.stat().st_size:,} bytes")


# ------------------------------------------------------------------ the folder
DOCS = [  # file, source, what it answers, judging point
    ("01 Overview and how to run", "README.md", "What Canon is, how to run the demo app and rebuild every result, and the licence of every library, model, font and dataset.", "Working prototype; feasibility"),
    ("02 Architecture", "docs/architecture.md", "How each part works, the trade-offs we made, and what we do not claim.", "Algorithms and technology; feasibility"),
    ("03 Results", "reports/round2_results.md", "Every Round 2 result with what it was measured against: scale, accuracy, rooms, evidence, search time, independent judges.", "Scalability; validation"),
    ("04 Second look, test protocol", "reports/models/pair_llm_protocol.md", "The rules for testing the language model, written before the test was opened.", "Validation"),
    ("05 Second look, results and cost", "reports/models/pair_llm.md", "What the small language model adds, what it costs per million pairs, its typical mistakes, and why it is not used for rooms.", "Performance and cost; innovation"),
    ("06 Ablations", None, "What each part is worth, one part taken away at a time.", "Algorithms and technology"),
    ("07 Model index", "reports/models/README.md", "Every model, its truth and its result; Round 1 models kept apart.", "Algorithms and technology"),
    ("08 Data sources and licences", "reports/data-sources.md", "Every data source, its licence and how it is used.", "Feasibility; adoption risk"),
    ("09 Video script", "submission/round2/VIDEO_SCRIPT.md", "The video's shot list and narration, and its key terms in plain words.", "Presentation"),
    ("10 Deck check", "submission/round2/qa/check_report.md", "The script check of every number on the slides against its source file.", "Validation"),
    ("13 Market and business case", "docs/market.md", "Why TBO keeps its mapping vendor and runs Canon beside it: what Vervotech and GIATA publish, where Canon differs and where it is weaker, the shadow check, and the business case with the formulas TBO can price.", "Business impact; feasibility"),
]


def main() -> None:
    skip = "--skip-tests" in sys.argv
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    GEN.mkdir(exist_ok=True)
    print("supporting documents:")
    (GEN / "06 Ablations.md").write_text(ablations(), encoding="utf-8")
    (GEN / "12 Test report.md").write_text(tests(skip), encoding="utf-8")
    for name, rel, what, _ in DOCS:
        if rel is None:
            pdf(name, (GEN / f"{name}.md").read_text(encoding="utf-8"), OUT / f"{name}.pdf", GEN / f"{name}.md", f"Written from the ablation result files on {TODAY}.")
        else:
            from_repo(rel, name, "")
    register(OUT / "11 Claims register.xlsx")
    pdf("12 Test report", (GEN / "12 Test report.md").read_text(encoding="utf-8"), OUT / "12 Test report.pdf", GEN / "12 Test report.md", f"Run on {TODAY}.")
    # appendix: the Round 1 deck, so the change to Round 2 can be seen
    (OUT / "appendix").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "submission/round1/Canon_Round1_v3.pdf", OUT / "appendix" / "A2 Round 1 deck.pdf")
    print("  appendix/A2 Round 1 deck.pdf (copied)")
    # the index
    idx = ["# Canon, Round 2: supporting documents", "",
           "Team Hent-AI · VoyageHack 4.0, Multi-Supplier Optimization. The deck (`Canon_Round2.pdf`) is the summary; these documents are the evidence behind it. "
           "Every one is also in the public repository: https://github.com/Nishkarsh5108/voyage-4.0", "",
           "| Document | What it answers | Judging point |", "|---|---|---|"]
    rows = [(n, w, j) for n, _, w, j in DOCS] + [
        ("11 Claims register (xlsx)", "Every number on the slides and in the notes, with its source file and key and what it was measured against.", "Validation"),
        ("12 Test report", "The test suite, run on the day these documents were built.", "Working prototype")]
    idx += [f"| {n} | {w} | {j} |" for n, w, j in sorted(rows)]
    idx += [
            "| appendix / A2 Round 1 deck | What we submitted in Round 1, so the change to Round 2 can be seen. | Context |", "",
            "**What is real and what is simulated.** Hotel matching is measured on real open data (Overture, OpenStreetMap) and on TBO's staging catalogue for Dubai and Delhi. "
            "TBO's search returns one merged stream and never names a supplier, so every figure with more than one supplier uses simulated suppliers, and says so. "
            "TBO's data appears in these documents as counts only."]
    (GEN / "00 Index.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    pdf("00 Index", (GEN / "00 Index.md").read_text(encoding="utf-8"), OUT / "00 Index.pdf", GEN / "00 Index.md", f"Built on {TODAY}.")
    # the ZIP
    z = R2 / "Canon_Round2_supporting.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        for p in sorted(OUT.rglob("*")):
            if p.is_file():
                f.write(p, Path("Canon_Round2_supporting") / p.relative_to(OUT))
    print(f"{z.relative_to(ROOT)}  {z.stat().st_size:,} bytes, {sum(1 for p in OUT.rglob('*') if p.is_file())} files")


if __name__ == "__main__":
    main()
