# Canon

**VoyageHack 4.0 · Multi-Supplier Optimization.**

Every supplier describes the same hotel and the same room in its own words. Canon works out when they mean the same thing, shows each hotel
and room once with all suppliers' offers underneath, and shows the evidence for every merge.

**Where to start**

| If you want | Open |
|---|---|
| The summary, in 10 slides | [Canon_Round2.pdf](submission/round2/Canon_Round2.pdf) |
| The story with moving pictures, and a box to try room names | https://voyage-story-demo.vercel.app |
| Every result, with what it was measured against | [reports/round2_results.md](reports/round2_results.md) |
| Everything in one document: the problem, the data, every model and rule, how each was tested, the software | [docs/guide.md](docs/guide.md) |
| The deck, the supporting documents and the scripts that build and check them | [submission/round2/](submission/round2/README.md) |

**Round 2 is hotels only**, in two parts:

| Part | When it runs | What it does |
|---|---|---|
| **Prepare** | offline, on static content | Matches hotels across suppliers, lets a small language model of our own read the uncertain pairs again, and turns each hotel's room names into a room dictionary: room, version (bed, view), offer |
| **Merge** | at every search | Looks up hotel codes and room names, groups the offers, reads a name it has never seen with rules. No model call, no network call |

## The demo app

```bash
.venv\Scripts\python.exe -X utf8 app\server.py
```

Open http://127.0.0.1:8770/. The server only answers on this computer. It starts in about 20 seconds.

| Tab | What to try |
|---|---|
| **Search** | A saved or live search on TBO's staging API. The city is a chart: every hotel stands on it as its cheapest price, and once in the list beside it. Drag the slider up to 70 suppliers: the extra ones are simulated, their hotels and room names are real. Open a hotel: on the left what the suppliers sent, on the right each room category once, under it one line per rate plan (meals and cancellation) with the best price; pick a bed or view, or open a line to see every supplier |
| **How cases are settled** | Every room group has a verdict from photos and stated sizes, and a fixed rule acts on it: nothing waits for a person. The model groups by names and sees neither photos nor sizes; while grouping, sizes may only forbid a merge. Every square on the page is one room: click it to see the evidence |
| **Try your own names** | Paste room names. Canon groups them by category, then by meals and cancellation, and shows which word gave which fact |
| **Scale and accuracy** | Press Start to match 905,000 real hotel records on your own machine. The matches light up on the map, in amber where only the second look found them. Our language model read the uncertain pairs beforehand, the run looks its answers up. Below are the benchmarks |

![The tab Try your own names: 21 supplier names on the left, a thread from each one to its room and rate plan on the right](submission/round2/figures/app_try_full.png)

![The tab Scale and accuracy after a run: the matches between OpenStreetMap and Overture Maps, from Florida to Peru. Map data © OpenStreetMap contributors and Overture Maps](submission/round2/figures/app_world.png)

The app needs `data/`, which is not in the repository because it holds TBO's catalogue. With access to TBO's staging API (credentials file as described
in [canon/tbo.py](canon/tbo.py)), rebuild it in this order:

```bash
pip install -r requirements-pipeline.txt
python -X utf8 scripts/download/tbo_static.py --details      # TBO hotels and rooms, about 20 minutes
python -X utf8 scripts/download/tbo_search_probe.py          # one saved city search
python -X utf8 scripts/download/global_lodging.py            # open hotel records of the world
python -X utf8 scripts/train/scale_benchmark.py --out data/processed/scale   # hotel model and scale benchmark; kaggle/scale runs it in the cloud
python -X utf8 scripts/build/tbo_hotels.py                   # TBO codes that are one hotel; the language model needs requirements-judge.txt in .venv-llm
python -X utf8 scripts/build/room_truth.py                   # room labels from photos and sizes
python -X utf8 scripts/train/room_encoders.py                # GPU, only for the comparison with language models
python -X utf8 scripts/train/room_group.py --vec --emb data/interim/room_emb.npz
python -X utf8 scripts/train/room_choose.py                  # picks the version that evidence contradicts least
python -X utf8 scripts/build/room_books.py                   # the room dictionaries
python -X utf8 scripts/build/room_evidence.py                # a verdict for every room group; splits the ones the evidence contradicts
python -X utf8 scripts/train/room_rules.py                   # checks the rules for room names against photos and sizes
python -X utf8 scripts/build/world_demo.py --data data/raw/global   # records for the Start button
python -X utf8 scripts/build/world_second_look.py --data data/raw/global   # the language model's answers for it; without this file the button works as before, without the second look
```

`python -m pytest -q tests` checks the behaviour the demo relies on; it needs no data.

**Which folder is what:**

| Folder | What it is |
|---|---|
| `canon/` | The library. Round 2: `scale.py` (hotels), `address.py` (what addresses say about a pair), `pair_llm.py` (the second look at uncertain hotel pairs), `rooms.py` (reads a room name), `roomgroup.py` (groups a hotel's names), `plans.py` (rate plans: meals and cancellation), `verify.py` (evidence), `serve.py` (search time), `tbo.py` (read-only API client) |
| `app/` | The Round 2 demo app. `build_charts.py` draws its charts of Dubai and Delhi from open data |
| `scripts/` | Downloads, builds, training, reports |
| `kaggle/` | The runs that need more memory or a GPU than the laptop has |
| `reports/` | Results, generated from the runs |
| `docs/` | The architecture, the market, TBO's API as Canon uses it, what others did for the second look, and the one-document guide (`docs/guide.md`) |
| `ps/` | The problem statement |
| `data/` | Local only, never committed: `raw/` (downloads), `interim/` (what scripts pass to each other), `processed/` (what the app and the reports read), `archive/` (old backups and logs that nothing reads) |
| `web/` | The public story website. Described below |
| `submission/round2/` | The Round 2 submission: the 10-slide deck (pptx and pdf), a guide to the video, the supporting documents and their ZIP, and the scripts that build and check them |
| `submission/round1/` | What was handed in for Round 1, as a record. Of it, only the map outline of Dubai is still used |

## The website

https://voyage-story-demo.vercel.app tells the story in six sections: Dubai's duplicate listings, the problem, the method in nine steps (the second look is step 3.3), a box to try any room names, the
proof, and what it means for TBO. It is the story, not the demo: the demo app above works on TBO's own data.

To see it on this computer (nothing else is needed after cloning):

```bash
.venv\Scripts\python.exe -X utf8 web\serve.py
```

Open http://127.0.0.1:8766/. Opening `index.html` by double-clicking does not work, because browsers block the data files then.

| File | What it is |
|---|---|
| `web/static/` | The whole site: plain HTML, CSS and JavaScript, no build step |
| `web/build_site_data.py` | Writes every figure and example on the page. Run it again after a benchmark, so that the page never disagrees with the reports. It matches Dubai with the second look, so it needs our language model in `.venv-llm` |
| `web/playground.py` | Reads and groups the names typed in section 04 |
| `web/static/py/` | Exact copies of the `canon/` files that section 04 runs inside the visitor's browser. A test fails if they differ from the originals |

- Every figure comes from `web/static/numbers.json`, which is copied from `reports/models/*.json`. No number is typed by hand.
- Hotel names and positions on the page are open data. Room names and prices are invented and tagged so. Of TBO's catalogue the page shows counts only.
- Section 04 downloads Python for the browser from cdn.jsdelivr.net when a visitor changes a name. What they type stays in the browser.
- Every push to `main` publishes the site again. `vercel.json` tells Vercel that the page is in `web/static`; without it a push replaces the site with an empty one.

## What is measured, and what is not

[reports/round2_results.md](reports/round2_results.md) says for every number what it was measured against. In short:

- **Hotels** are measured against shared phone numbers and websites, which the model never sees, in parts of the world held out from training.
- **Rooms** are measured against shared photos and stated sizes, which the model never sees, in hotels held out from training.
- **A second check by AI judges** on TBO's catalogue. They are not people, and the report says so.
- **Simulated:** every supplier beyond TBO's one merged stream, because the test API does not name its suppliers.

The architecture is in [docs/architecture.md](docs/architecture.md). What TBO's API guide says, and what Canon relies on from it, is in [docs/tbo_api.md](docs/tbo_api.md).

## When something does not work

| What you see | What to do |
|---|---|
| "Could not load site data" | Start `web\serve.py`; do not open `web/static/index.html` from disk |
| The demo app says that a file is missing | `data/` is not in the repository, because it holds TBO's catalogue: run the commands above in that order |
| "the judge cannot run, missing" | Create `.venv-llm` from `requirements-judge.txt`, and train the model with `kaggle/pair_llm/` (it goes to `data/processed/pair_llm`). Only the hotel builds and the website's data need it, not the app and not the finished website |
| Odd characters in a Windows console | Keep `-X utf8`; hotel names include Arabic, Thai and Hindi |

## Licences

Every library, model, font and dataset that Canon runs on or ships allows commercial use. Data that does not is used for benchmarks only, and no model trained on it is part of Canon.
The versions are those in the `requirements*.txt` files; the licence is the one each package states for that version.

**Python libraries**

| Library | Licence | | Library | Licence |
|---|---|---|---|---|
| numpy | BSD-3-Clause | | duckdb | MIT |
| pandas | BSD-3-Clause | | overturemaps | MIT |
| pyarrow | Apache-2.0 | | mwparserfromhell | MIT |
| scikit-learn | BSD-3-Clause | | huggingface-hub | Apache-2.0 |
| lightgbm | MIT | | kaggle | Apache-2.0 |
| rapidfuzz | MIT | | matplotlib | Matplotlib licence (PSF-based) |
| joblib | BSD-3-Clause | | seaborn | BSD-3-Clause |
| shapely | BSD-3-Clause | | scipy | BSD-3-Clause |
| numba | BSD-2-Clause | | psutil | BSD-3-Clause |
| requests | Apache-2.0 | | pytest | MIT |
| torch (`.venv-llm`) | BSD-3-Clause, with bundled Apache-2.0, MIT and BSL-1.0 parts | | transformers (`.venv-llm`) | Apache-2.0 |

**Models**

| Model | Licence | What it does in Canon |
|---|---|---|
| Our hotel model (LightGBM) | ours | Scores hotel pairs. Trained on Overture and OpenStreetMap only |
| [mmBERT-small](https://huggingface.co/jhu-clsp/mmBERT-small) | MIT | The second look at uncertain hotel pairs, after our fine-tuning. Runs offline only |
| [Qwen3-Reranker-4B](https://huggingface.co/Qwen/Qwen3-Reranker-4B) | Apache-2.0 | Fine-tuned by us as the teacher of mmBERT-small. Not run by Canon |
| [bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3) | Apache-2.0 | Compared as a teacher, not taken |
| [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), [-base](https://huggingface.co/intfloat/multilingual-e5-base) | MIT | Compared for hotels and rooms. The fine-tuned room encoder is not in use |
| [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) | Apache-2.0 | Round 1 sightseeing experiment only |

The AI judges in [reports/round2_results.md](reports/round2_results.md) were used only to check Canon's decisions. Canon calls none of them.

**Website, fonts and tools**

| What | Licence | Where |
|---|---|---|
| Archivo, IBM Plex Sans and Mono | SIL Open Font License 1.1 | `web/static/fonts/`, licence files next to them |
| Pyodide 0.29.5 | MPL-2.0 | Loaded from cdn.jsdelivr.net by the website's try-it box |
| PptxGenJS | MIT | Builds the decks (`scripts/deck/`, `submission/round2/tools/`) |
| markdown-it-py, XlsxWriter, pypdf | MIT, BSD-2-Clause, BSD-3-Clause | Build and check the Round 2 supporting documents (`submission/round2/tools/`) |
| Leaflet 1.9.4 | BSD-2-Clause | Round 1 demo only |

**Data**

| Data | Licence | Use |
|---|---|---|
| Overture Maps Places | CDLA-Permissive-2.0 | Training and testing the hotel model; the world-scale run; the demo app's charts |
| OpenStreetMap | ODbL, © OpenStreetMap contributors | Training and testing the hotel model; the website's map of Dubai; the demo app's chart of Dubai |
| Wikidata | CC0 | Website and Round 1 |
| Wikivoyage | CC BY-SA | Website and Round 1 |
| TBO's staging catalogue and searches | Given to hackathon teams by TBO | The demo app and the TBO results. Not in this repository |
| Foursquare Location Matching (Kaggle 2022) | Competition terms, research only | Benchmark only. No model trained on it is shipped |
| Klook crawl, Viator sample | None stated, research only | Round 1 sightseeing benchmark only |

More on every source in `reports/data-sources.md`.

## Coding assistant

The code, reports and submission documents were written with help from Claude Code (Anthropic).
