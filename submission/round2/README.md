# Round 2 submission

VoyageHack 4.0, Multi-Supplier Optimization, "Prototype Submission Round" (closes 24 Dec 2026, 11:59 PM IST). Unstop asks for "a 10-slide presentation, along with their code, supporting documents, and/or a video pitch". The cover and the closing slide count: 10 slides in all.

## What goes where on Unstop

| Field | File |
|---|---|
| Presentation (pdf or pptx) | [Canon_Round2.pdf](Canon_Round2.pdf) (fonts embedded), or [Canon_Round2.pptx](Canon_Round2.pptx) |
| Video (mp4, optional) | Recorded from [VIDEO_SCRIPT.md](VIDEO_SCRIPT.md): the website for the problem, the method and the proof, then the app, then the business case; slides 2, 8 and 9 come in for their numbers. It shows TBO's hotel names and photos, so it is uploaded to Unstop only and never committed (`.gitignore`) |
| GitHub URL | https://github.com/Nishkarsh5108/voyage-4.0 |
| Supporting documents (zip) | [Canon_Round2_supporting.zip](Canon_Round2_supporting.zip): the folder [supporting/](supporting/), index first |
| Problem statement | Multi-Supplier Optimization |

## Since Round 1

| Round 1 (20 Nov) | Round 2 |
|---|---|
| Open data in 12 city boxes, 327,856 listings | The world's open lodging data: 3.9 million records from 246 countries, matched on CPUs |
| No TBO data | TBO's staging API: Dubai and Delhi, 10,938 codes with a map pin, about 226,000 room names |
| Rooms tested on one simulated second supplier | TBO's real room lists, every group with a verdict from fixed rules |
| Weak labels and a review queue | Truth that no model reads (phones, websites, photos, sizes), held-out map tiles and hotels, three blind AI judges; no manual review |
| A static validation page | A working app: live TBO search, rate plans, the evidence behind every block |

Round 1's accuracy figures are not compared with Round 2's: the truth and the data changed.

## What TBO's mentor asked for, and where it is answered

| Asked for | Where |
|---|---|
| Problem clarity | Slide 2 |
| Architecture and the algorithms used | Slides 3 to 5 |
| Validation | Slides 4 and 6 |
| Scale to millions of hotels | Slide 7 |
| Performance and cost | Slides 7 and 8 |
| Business impact | Slide 8: the lines an agent reads, the compute bill, the formula TBO can price with its own numbers |
| Why not a mapping vendor (the evaluator's question) | Slide 9: TBO keeps its vendor, and Canon checks it at every refresh. Sources in [docs/market.md](../../docs/market.md) |
| Feasibility, and a working demo | Slides 3 and 9, the video and the app |
| One feature, done well | Hotels and rooms only; slide 10 lists what was left out |
| Room names such as STANDARD, STNDRD, STD | Slide 5, the app's "Try your own names" and the website's try-it box |
| No manual review | Slide 6 |

## The deck

Ten slides, in the order the finale will follow: problem → method → proof → demo → business case → beside the vendor.

1. Canon: one card per hotel, one block per room, one line per rate plan, across every supplier
2. Duplicates already sit inside TBO's own catalogue, where a wrong match costs a refund
3. All the heavy work happens offline, so a search only looks things up
4. Canon finds 94% of true hotel matches at 95% precision, on map tiles it never saw
5. Thousands of supplier names become a hotel's real rooms, with bed and view always shown
6. Every room group gets a verdict from fixed rules, so no merge waits for a reviewer
7. It runs at TBO's scale on ordinary CPUs: millions of hotels offline, 9.9 ms for TBO's Dubai answer
8. On TBO's Dubai answer an agent reads 28% fewer lines, and a full rebuild costs $4.36 of compute a year
9. TBO keeps its mapping vendor; Canon runs beside it each refresh, checking every vendor join by fixed rules
10. What is proven, what is simulated, what comes next

Status is shown by form on every slide: solid = measured on real data, hatched = simulated (suppliers beyond TBO, a refresh, a vendor table), outline = designed, not built. Every slide has speaker notes with each number's qualifier and the follow-up answers a judge is likely to ask for.

## How it is built and checked

| File | What it does |
|---|---|
| [CLAIMS.md](CLAIMS.md) | Written before any slide: the claims ledger, what may be said and with which qualifier |
| [tools/build_deck.js](tools/build_deck.js) | Builds the deck with the Round 1 toolchain (pptxgenjs from `scripts/deck/`). Every number is read from a result file through one register; the generator stops if a key is missing, if a text holds a number that was not registered for its slide, if any text is below 10.5 pt, or if a text could overflow its box with substituted fonts. Writes [data/deck_numbers.json](data/deck_numbers.json) |
| [tools/check_deck.py](tools/check_deck.py) | Reads every source again, checks each number as formatted, then reads the rendered PDF: every number on every page must be a registered one, and every registered one must be there. Also checks notes, sizes and fonts, and that every number spoken in the video script is a number of the deck, the website or the app. Report: [qa/check_report.md](qa/check_report.md) |
| [tools/example_rooms.py](tools/example_rooms.py) | The demo app's invented hotel, grouped by the room model in use (slide 5): [data/example_rooms.json](data/example_rooms.json) |
| [tools/tbo_counts.py](tools/tbo_counts.py) | How TBO's Dubai room entries spread over hotels, as counts only (slide 2): [data/tbo_room_counts.json](data/tbo_room_counts.json) |
| [tools/app_counts.py](tools/app_counts.py) | What the demo app shows in the video, as counts only, from the app's own functions: [data/app_counts.json](data/app_counts.json) |
| [tools/build_supporting.py](tools/build_supporting.py) | Renders the supporting documents to PDF from their Markdown with headless Edge (or any Chromium named in `CANON_BROWSER`), writes the ablations page and the test report, the claims register (xlsx) and the ZIP. What a document marks as `team only`, such as the notes for recording the video, is left out |
| [tools/dubai_map.py](tools/dubai_map.py) | The cover's map: Dubai's open lodging records from the website's own data, orange where Canon joins records into one hotel. Writes [figures/dubai_records.png](figures/dubai_records.png) and its counts, [data/dubai_map.json](data/dubai_map.json). Open data only |
| [figures/](figures/) | The cover's map, and an app screenshot ("Try your own names": invented names only) that the deck no longer uses |
| [qa/](qa/), [qa_fonts/](qa_fonts/) | Renders of every slide, with the deck's fonts and with Arial and Courier New in their place. Rendered on 22 Dec 2026 by LibreOffice, with Libre Franklin standing in for Franklin Gothic and Liberation Sans for Arial, because that machine had no Office fonts |

Rebuild, from the repository root (the tools' Python packages are in [tools/requirements.txt](tools/requirements.txt)). The render below needs PowerPoint, and gives the deck's own fonts:

```
node submission\round2\tools\build_deck.js
powershell -ExecutionPolicy Bypass -File scripts\deck\render.ps1 -Deck <full path>\submission\round2\Canon_Round2.pptx -Out <full path>\submission\round2\qa -Pdf
.venv\Scripts\python.exe -X utf8 submission\round2\tools\check_deck.py
.venv\Scripts\python.exe -X utf8 submission\round2\tools\build_supporting.py
```

`$env:CANON_FONTS = "substitute"` before the first command writes the copy set in Arial and Courier New to `qa_fonts/`.
`python submission/round2/tools/dubai_map.py` redraws the cover's map from `web/static/data/landing.json`.

Without PowerPoint, LibreOffice renders the PDF: `soffice --headless --convert-to pdf Canon_Round2.pptx`. Map Franklin Gothic Book and Medium to Libre Franklin (400 and 600) and Consolas to a monospaced font in fontconfig first, or LibreOffice falls back to a font of other widths. The generator measures text 8 % wider than Arial, so Libre Franklin fits. The current `Canon_Round2.pdf` was made this way; `check_deck.py` passes on it.
The three data scripts (`app_counts.py`, `example_rooms.py`, `tbo_counts.py`) read TBO's catalogue and the models from `data/` (local only); run them through `scripts/twice.py` as their docstrings say.

## Supporting documents

[supporting/00 Index.pdf](supporting/) maps each document to the judging point it answers: overview and how to run, architecture, results, the second look's protocol and its results and cost, ablations, model index, data sources and licences, the video script, the deck check, the claims register (xlsx), a test report, and the market and business case (`docs/market.md`). The appendix holds the Round 1 deck, so the change to Round 2 can be seen.

