# Round 1, as a record

What Team Hent-AI handed in for the idea round of VoyageHack 4.0 on 20 Nov 2026. Round 2 is in [submission/round2/](../round2/README.md).

| File | What it is |
|---|---|
| `Canon_Round1_v3.pdf`, `Canon_Round1_v3.pptx` | The deck: cover, two content slides, closing slide |
| `demo/index.html` | The validation demo: a static page with real pipeline results. It works offline. Round 2 still uses its map outline of Dubai (`demo/basemap.js`, © OpenStreetMap contributors) |
| `figures/`, `screens/`, `qa_v3/` | Charts, stills of the demo, renders of the slides |
| `numbers.json` | Every number of the deck and the demo, with the kind of truth behind it |

## What changed in Round 2

- **One feature, done well.** Round 1 covered hotels, rooms and tours on open data in 12 cities. Round 2 does hotels and rooms, on the world's open lodging data and on TBO's own catalogue. The Round 1 plans for tours, offer choice and ranking were set aside.
- **No review queue.** Round 1 sent uncertain pairs to a person. In Round 2 a fixed rule settles every case.
- **Other truth, other data.** Round 1 measured against shared Wikidata IDs, phones and URLs, and with a simulated second supplier. So its accuracy figures cannot be compared with Round 2's.

The reports behind the Round 1 numbers: [reports/models/README.md](../../reports/models/README.md), "Round 1 and experiments".

## Rebuilding

```powershell
.venv\Scripts\python.exe -X utf8 scripts\figures\round1_figures.py     # charts and numbers.json
.venv\Scripts\python.exe -X utf8 scripts\demo\build_demo_data.py       # demo/data.js
.venv\Scripts\python.exe -X utf8 scripts\demo\build_basemap.py         # demo/basemap.js
cd scripts\deck; npm install; node build_round1_deck_v3.js              # the deck
powershell -ExecutionPolicy Bypass -File render.ps1 -Deck Canon_Round1_v3.pptx -Out qa_v3 -Width 2000 -Height 1125 -Pdf   # renders and PDF
```
