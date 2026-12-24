# Round 2 submission

Team Hent-AI (Nishkarsh Singhal, Hirak Biswas) · VoyageHack 4.0, Multi-Supplier Optimization.

| File | What it is |
|---|---|
| [Canon_Round2.pdf](Canon_Round2.pdf) | The deck: 10 slides, cover and closing slide included |
| [Canon_Round2.pptx](Canon_Round2.pptx) | The same deck as native, editable shapes, with speaker notes |
| [Canon_Round2_supporting.zip](Canon_Round2_supporting.zip) | The supporting documents, index first. Unpacked: [supporting/](supporting/) |
| [VIDEO.md](VIDEO.md) | A guide to the video: what it shows minute by minute, what is real in it and what is simulated |
| [CLAIMS.md](CLAIMS.md) | Every claim on the slides and in the video, with its source file, its truth and its qualifier |

- **The live demo**, in your browser: https://voyage-story-demo.vercel.app/demo/. It is the demo app on open data. How to run it on your own computer: [README.md, "The demo app"](../../README.md#the-demo-app)
- **The video**, with the app on TBO's catalogue: https://youtu.be/zYxz0RzNBjU
- **The website**: https://voyage-story-demo.vercel.app

## Since Round 1

| Round 1 (20 Nov) | Round 2 |
|---|---|
| Open data in 12 city boxes, 327,856 listings | The world's open lodging data: 3.9 million records from 246 countries, matched on CPUs |
| No TBO data | TBO's staging API: Dubai and Delhi, 10,938 codes with a map pin, about 226,000 room names |
| Rooms tested on one simulated second supplier | TBO's real room lists, every group with a verdict from fixed rules |
| Weak labels and a review queue | Truth that no model reads (phones, websites, photos, sizes), held-out map tiles and hotels, three blind AI judges; no manual review |
| A static validation page | A working app: live TBO search, rate plans, the evidence behind every block |
| Hotels, rooms and tours | One feature done well: hotels and rooms. Tours, offer choice and ranking were set aside |

Round 1's accuracy figures are not compared with Round 2's: the truth and the data changed.

## Where each point is answered

| Point | Where |
|---|---|
| The problem | Slide 2 |
| Architecture and the algorithms used | Slides 3 to 5 |
| Validation | Slides 4 and 6 |
| Scale to millions of hotels | Slide 7 |
| Performance and cost | Slides 7 and 8 |
| Business impact | Slide 8: the lines an agent reads, the compute bill, the formula TBO can price with its own numbers |
| Canon beside a mapping vendor | Slide 9: TBO keeps its vendor, and Canon checks it at every refresh. Sources in [docs/market.md](../../docs/market.md) |
| Feasibility, and a working demo | Slides 3 and 9, the video and the live demo |
| Room names such as STANDARD, STNDRD, STD | Slide 5, the app's "Try your own names" and the website's try-it box |
| No manual review | Slide 6 |

## The deck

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

Status is shown by form on every slide: solid = measured on real data, hatched = simulated (suppliers beyond TBO, a refresh, a vendor table), outline = designed, not built.

## How it is built and checked

| File | What it does |
|---|---|
| [tools/build_deck.js](tools/build_deck.js) | Builds the deck (pptxgenjs, installed in `scripts/deck/`). Every number is read from a result file through one register; the generator stops if a key is missing, if a text holds a number that was not registered for its slide, if any text is below 10.5 pt, or if a text could overflow its box with substituted fonts. Writes [data/deck_numbers.json](data/deck_numbers.json) |
| [tools/check_deck.py](tools/check_deck.py) | Reads every source again, checks each number as formatted, then reads the rendered PDF: every number on every page must be a registered one, and every registered one must be there. Also checks notes, sizes and fonts, and the numbers in the guide to the video. Report: [qa/check_report.md](qa/check_report.md) |
| [tools/build_supporting.py](tools/build_supporting.py) | Renders the supporting documents to PDF from their Markdown with headless Edge (or any Chromium named in `CANON_BROWSER`), writes the ablations page and the test report, the claims register (xlsx) and the ZIP |
| [tools/example_rooms.py](tools/example_rooms.py) | The demo app's invented hotel, grouped by the room model in use (slide 5): [data/example_rooms.json](data/example_rooms.json) |
| [tools/tbo_counts.py](tools/tbo_counts.py) | How TBO's Dubai room entries spread over hotels, as counts only (slide 2): [data/tbo_room_counts.json](data/tbo_room_counts.json) |
| [tools/app_counts.py](tools/app_counts.py) | What the demo app shows, as counts only, from the app's own functions: [data/app_counts.json](data/app_counts.json) |
| [tools/dubai_map.py](tools/dubai_map.py) | The cover's map: Dubai's open lodging records from the website's own data, orange where Canon joins records into one hotel. Writes [figures/dubai_records.png](figures/dubai_records.png) and its counts, [data/dubai_map.json](data/dubai_map.json). Open data only |
| [qa/](qa/) | Every slide as a picture, rendered by PowerPoint, and the check report |

Rebuild, from the repository root (the tools' Python packages are in [tools/requirements.txt](tools/requirements.txt); the second line needs PowerPoint):

```
node submission\round2\tools\build_deck.js
powershell -ExecutionPolicy Bypass -File scripts\deck\render.ps1 -Deck <full path>\submission\round2\Canon_Round2.pptx -Out <full path>\submission\round2\qa -Pdf
.venv\Scripts\python.exe -X utf8 submission\round2\tools\check_deck.py
.venv\Scripts\python.exe -X utf8 submission\round2\tools\build_supporting.py
```

- `$env:CANON_FONTS = "substitute"` before the first command writes a copy set in Arial and Courier New to `qa_fonts/`, to see the deck as a viewer without the Office fonts shows it.
- Without PowerPoint, LibreOffice renders the PDF: `soffice --headless --convert-to pdf Canon_Round2.pptx`. Map Franklin Gothic Book and Medium to Libre Franklin (400 and 600) and Consolas to a monospaced font in fontconfig first.
- The three data scripts (`app_counts.py`, `example_rooms.py`, `tbo_counts.py`) read TBO's catalogue and the models from `data/` (local only); run them through `scripts/twice.py` as their docstrings say.
