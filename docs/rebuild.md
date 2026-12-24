# Rebuilding Canon

The live demo, the version of it in this repository and the tests need nothing from this page: see [the README](../README.md#the-demo-app).
This page is for rebuilding the models, the room dictionaries, the results and the website from the original data.

Run every command from the repository root. `-X utf8` matters on Windows, because hotel names include Arabic, Thai and Hindi.

## 1. Set up

Canon is built with Python 3.12, and its library versions are pinned.

```bash
python -m venv .venv                              # then activate it
pip install -r requirements-pipeline.txt
```

The language model for the second look has an environment of its own, `.venv-llm`, so that the rest of Canon stays free of PyTorch. Install `requirements-judge.txt` there.
Without a graphics card it reads about 40 pairs a second instead of 1,500. Its training is in [kaggle/pair_llm/](../kaggle/pair_llm/), and the trained model goes to `data/processed/pair_llm`.

Everything that is downloaded or built goes to `data/`, which is never committed:

| Folder | What it holds |
|---|---|
| `data/raw/` | Downloads |
| `data/interim/` | What one script passes to the next |
| `data/processed/` | What the app and the reports read |

## 2. The hotel model and the worldwide test

```bash
python -X utf8 scripts/download/global_lodging.py                            # every place to stay in Overture Maps and OpenStreetMap
python -X utf8 scripts/train/scale_benchmark.py --out data/processed/scale   # trains the hotel model, measures accuracy and speed
python -X utf8 scripts/build/world_demo.py --data data/raw/global            # 905,000 of these records, for the live run in the app
python -X utf8 scripts/build/world_second_look.py --data data/raw/global     # the language model's answers for that run
```

The published figures come from a Kaggle machine with 4 CPU threads and 31 GB of memory: [kaggle/scale/](../kaggle/scale/) builds that run from the same code.

## 3. The two cities in the open sources

TBO's staging catalogue covers Dubai and Delhi. These steps fetch the same two cities from four open sources and bring them into one table. The website, the demo on open data and the checks of TBO's list use it.

```bash
python -X utf8 scripts/download/overture_places.py --cities dubai,delhi
python -X utf8 scripts/download/osm_geofabrik.py --cities dubai,delhi
python -X utf8 scripts/download/wikidata_bbox.py --cities dubai,delhi
python -X utf8 scripts/download/wikidata_class_labels.py
python -X utf8 scripts/download/wikivoyage_listings.py --cities dubai,delhi
python -X utf8 scripts/build/build_listings.py
```

## 4. The app on TBO's catalogue

This part needs access to TBO's staging API. [canon/tbo.py](../canon/tbo.py) says where it looks for the credentials; keep that file outside the repository.

```bash
python -X utf8 scripts/download/tbo_static.py --details      # hotels and rooms, about 20 minutes
python -X utf8 scripts/download/tbo_search_probe.py --city dubai   # one saved search; again with --city delhi
python -X utf8 scripts/build/tbo_hotels.py                   # which TBO codes are one hotel; needs the language model
python -X utf8 scripts/build/room_truth.py                   # room labels from photos and sizes
python -X utf8 scripts/train/room_encoders.py                # needs a GPU; only for the comparison with language models
python -X utf8 scripts/train/room_group.py --vec --emb data/interim/room_emb.npz
python -X utf8 scripts/train/room_choose.py                  # takes the version that the evidence contradicts least
python -X utf8 scripts/build/room_books.py                   # the room dictionaries
python -X utf8 scripts/build/room_evidence.py                # a verdict for every room group; splits what the evidence contradicts
python -X utf8 scripts/train/room_rules.py                   # tests the rules for room names against photos and sizes
```

`python -X utf8 app/server.py` then starts on TBO's catalogue, in about 20 seconds, at http://127.0.0.1:8770. It answers this computer only, and it can only read from TBO: nothing in it can book.
With `--open` it runs on the open data instead.

The results page is written from the runs with `python -X utf8 scripts/figures/round2_report.py`.

## 5. The demo on open data

The demo needs no build to run. After a change, these two write it again:

```bash
python -X utf8 app/build_open.py     # the hotels, and the invented suppliers, rooms and prices: app/static/open/dubai.json
python -X utf8 web/build_demo.py     # copies the app and the Python it runs to web/static/, for the browser version
```

The first one uses the listings from section 3, the room model from section 4 and the website's data from section 6.

## 6. The website

```bash
python -X utf8 web/serve.py          # http://127.0.0.1:8766
```

The site is plain HTML, CSS and JavaScript in `web/static/`, without a build step. Browsers block its data files when `index.html` is opened from disk, so it needs this small server.

| File | What it does |
|---|---|
| `web/build_site_data.py` | Writes every figure and example on the page. The figures are copied from `reports/models/*.json`, so none is typed by hand |
| `web/playground.py` | Reads and groups the names typed into section 04 |
| `web/build_demo.py` | Puts the demo app on the site, under `/demo` |
| `web/static/py/` | Exact copies of the Python files that run in the visitor's browser. A test fails if one differs from its original |
| `vercel.json` | Tells the host, Vercel, that the site is in `web/static`. Every push to `main` is published |

## 7. The slides and the supporting documents

[submission/round2/README.md](../submission/round2/README.md#how-it-is-built-and-checked) lists the scripts that build and check them.

## When something does not work

| What you see | What to do |
|---|---|
| "Could not load site data" on the website | Start `web/serve.py` instead of opening `index.html` from disk |
| A script or the app says that a file is missing | An earlier step has not run yet. The steps above are in the order they need |
| "the judge cannot run, missing ..." | Create `.venv-llm` and put the trained model in `data/processed/pair_llm` (section 1). Only `tbo_hotels.py`, `world_second_look.py` and the website's data need it |
