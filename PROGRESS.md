# PROGRESS — Multi-Supplier Optimization build log / resume guide

This file is the hand-over between sessions. If a session ends mid-way, read this top to bottom,
then pick up at the first unchecked item under **Next steps**. Keep it updated as work lands.

Statement chosen: **Multi-Supplier Optimization** (see `research/02-multi-supplier-optimization.md`).
Round 1 (idea round) was submitted on 20 Nov and **cleared**; its package is in `submission/round1/` (see its README).
**Round 2 (prototype) closes 24 Dec 2026, 11:59 PM IST**: a 10-slide deck, code, supporting documents and/or a video pitch.
Finale 8 Jan 2027. **Start with "Round 2" below**: it holds the mentor's brief and the plan.

## Round 2 — prototype (2–24 Dec 2026)

### What the TBO mentor asked for (briefing call, 4 Dec)

- Be clear about the problem statement.
- Judging, in the mentor's words: the **algorithms and technology** used (the major criterion); a **working demo is required**;
  **scalability matters most** (millions of hotels and sightseeing products); **a way to validate** every result; **business impact**.
  Performance matters. There is no fixed metric: judging is subjective.
- **"Focus on one feature and do your best in it."** Hotels or sightseeing, not both.
- Display format: copy what B2C travel sites show (one card per hotel, offers and rooms underneath); do not restrict it to TBO's format.
- **TBO will share its API** for testing and comparison. Access is requested by email to the TBO contact, naming which API
  is needed (asked for on 14 Dec).
- External APIs for entity resolution are allowed; what counts is scalability and cost.
- **"RPM hits for all suppliers", clarified by the mentor on 14 Dec:** every search queries all suppliers, so requests per minute
  are high and **our code must be fast enough for that load**. Caching to avoid querying suppliers on similar searches is
  **out of scope**: do not pitch fewer supplier calls. The design answer is "heavy offline, light online" (item A).
- **Loss when a different name is shown and then booked**: a wrong hotel or room mapping turns into a dispute or a refund, so
  precision at the auto-merge threshold is a money number.

**Checked against a transcript of the call (15 Dec; transcribed locally, kept under `data/private/`, never commit it).** It confirms the
notes above and adds or sharpens:
- "Most of the selections are based on these two things only": **scalability and validation**. In short form the mentor listed four:
  feasibility, technical architecture, scalability, validation.
- **The scale bar is explicit:** a solution that works for 50,000 or 1 lakh hotels is not enough; TBO has millions.
- **Validation means a mechanism, not a score:** for a hotel and the rooms mapped to it, something must show "yes, this is the correct
  result". So every room group needs its evidence (photos, size, bed, view) visible, not only a benchmark table.
- **The demo must be a working application.** Slides or static HTML files do not count as a demonstration.
- **Finale format:** at most 15 minutes per team, about 5 of them for explanation and the rest for the demo, then 5 to 10 minutes of questions.
- **The mentor's own example of the room problem:** 70 suppliers, and "standard" arrives as `STANDARD`, `STNDRD` or `STD`. Misspelt and
  abbreviated names must work, not only the abbreviations in our list.
- **Cost:** a model that burns many tokens to build the static mapping counts against a team. Our per-million cost is a selling point.
- Any external API or LLM is allowed. Trade-offs belong in the document.
- About 40 teams of 294 on this statement reached Round 2. There is no fixed number of finalists: every prototype that meets the bar goes on.

### TBO staging API (access since 14 Dec)

- **Credentials** are in `C:\Users\nishk\.tbo\hackathon.env` (outside the repo; `TBO_ENV_FILE` overrides the path). Never print,
  log or commit them; `.gitignore` also blocks `*.env`. The air API credentials in that file are not used (hotels only).
- **Client:** `canon/tbo.py`, read-only on purpose: CountryList, CityList, TBOHotelCodeList, HotelCodeList, HotelDetails, Search.
  PreBook / Book / voucher / cancel are not wrapped: they hold or create bookings. Basic auth over HTTPS (the http URL from the
  email is upgraded; HTTPS works). Quirk: TBOHotelCodeList wants `CityCode` as a string and rejects a JSON boolean flag (400).
- **Docs** (read 14 Dec): https://apidoc.tektravels.com/hotelnew/ . What matters for us:
  - Static data flow CountryList → CityList → TBOHotelCodeList → HotelDetails; meant to be downloaded and **refreshed every 15 days**
    (supports the offline-mapping design). **Staging serves static data for Dubai (city 115936) and Delhi (130443) only.**
  - Search takes **at most 100 hotel codes per request; a city search is sent as parallel chunks of 100**: this is the RPM load.
  - TBO's own guide: *"Now it is mandatory to implement the de-dupe functionality at your end for the certification process."*
    TBO asks every API client to de-duplicate. Quote it in the deck.
  - HotelDetails with `IsRoomDetailRequired` returns each hotel's room list (RoomId, RoomName, RoomSize, description, images);
    search rooms carry a RoomID that maps to it.
  - International destinations accept Indian nationality only on this account (`GuestNationality: IN`).
- **Findings** (`reports/eda/tbo_staging.md`, aggregates only, from `scripts/eda/eda_tbo.py`; full-city search probe from
  `scripts/download/tbo_search_probe.py`: Dubai, 5,323 codes in 54 parallel requests, 29 s wall, 636 hotels with rooms):
  - Search results show **no supplier**: room fields are Name, BookingCode, Inclusion, DayRates, TotalFare, TotalTax,
    CancelPolicies, MealType, IsRefundable, Supplements, WithTransfers, RoomPromotion; every booking code ends `N!AFF!`.
    TBO's API is already the merged view, so cross-supplier matching cannot be tested on live search.
  - But **TBO's own static catalogue still holds both dedup problems**: Dubai's list has 5,338 codes and about 1,600 naive
    duplicate candidate pairs (some real, some hotel vs residences; Delhi: 5,647 codes, 583 pairs); and **room lists run to hundreds
    or thousands of entries per hotel**: Dubai has 213,115 room entries over 2,788 hotels, 134 hotels list over 500 and the
    largest 3,017 (one Palm Jumeirah resort: 2,131 entries, 1,849 distinct names). Today's exact-signature parser only gets
    that to 1,554 groups. **Grouping room names inside a hotel is the core algorithm problem for Round 2.**
  - Dubai and Delhi are both in the 12-city open-data benchmark, so TBO becomes a fifth source there and Wikidata / OSM / Overture
    give independent evidence for TBO's own duplicates.
- Raw data: `data/raw/tbo/` (gitignored). Rebuild: `scripts\download\tbo_static.py --details` (~20 min, one request at a time).

**Room grouping inside a hotel: first experiments (14 Dec, on the 4 largest Dubai room lists, 972–2,131 entries each).**
- Exact parser signature: 2,131 → 1,554 groups. Dropping leftover name tokens: → 864. Only type + class + bedrooms + view: → 239
  (still several times the real number of room types, and too coarse to be safe). So rules alone will not do it.
- Parser vocabulary gaps seen in the leftovers: "sea palm view" (palm as a view), occupancy codes `2ad`, `2pax`, `3pax`, `4ad`,
  `sextuple`, `multiple` bed, `corner location`, `no smoking`, and the hotel's own brand words ("fairmont", "gold" as a club tier).
- Weak-label idea: 15–25% of room entries carry images; entries that share an image URL are often the same room, but some images
  are shared by 150–200 entries (hotel-wide photos), like the hub phones in the city data. Use only rare images as evidence.
- **Lexicon update done (14 Dec, `canon/rooms.py`):** occupancy codes (`2pax`, `2ad`), "no smoking" (was read as smoking),
  corner rooms, landmark views (palm, marina, creek, fountain, burj, ...), two views with or without "and" (kept as a sorted
  pair), sextuple beds, "multiple" / "location" as stop words. Round 1 room benchmark re-run: precision unchanged (99.99%),
  parser coverage 95.69% -> 95.69% (2 of 50,310 rewrites), real-string coverage slightly up; numbers.json left as it was.
- Next: (1) strip the hotel's own brand words from room names; (2) group within each hotel by constrained clustering (bed type, bedrooms and view must
  agree; embedding similarity of name + description for the rest); (3) hand-label the room groups of ~10 hotels as truth
  (the teammate's labelling task alongside the 400-pair sheet); (4) report entries → room types per hotel and precision.

### Decision: one vertical — HOTELS (the hotel API was requested on 14 Dec and work started on it)

Chosen: **hotels** (property + room mapping). Reasons: every judging signal above points at what is already strongest
(algorithms level with the Foursquare 1st place; open data at millions of records exists today for a scale test; labelled benchmarks
and label sheets ready), and both business phrases are hotel-shaped. Sightseeing has the better market story
(`research/06-market-gap.md`) but its evidence today is a simulated second supplier over 192 Klook products, and 11 days is short
for real data + validation + a scale proof. Main risk with hotels: TBO already buys hotel mapping (Vervotech); the answer is
in-house, open models, cheap on CPU, room level, and fewer supplier calls. Record the decision here once made.

### State on 16 Dec (read this first)

**Results:** `reports/round2_results.md`, generated by `scripts/figures/round2_report.py` from `reports/models/*.json`. Never type a number by hand.
**Demo app:** `app/server.py`, http://127.0.0.1:8770/ (README has the tour). Round 1's site in `web/` is untouched.

How it works, in the order it runs (README lists the commands):
1. **Hotels, offline** (`canon/scale.py`): map grid + names, 22 pair features with words weighed by how rare they are *nearby*, LightGBM, clustering with a
   spread limit, and `veto()`: single flats, differing numbers and "Residences" next to a hotel are never merged automatically. Trained on open data with
   phone and website as truth, which the model is not shown. Full run on Kaggle (`kaggle/scale`, 4 CPU threads, done 16 Dec):
   3.88 million real records and 11.6 million with simulated suppliers; numbers in the report, section 1. `scripts/build/collect_scale.py` takes the results over. The demo's
   Start button matches 905,000 real records on the laptop in about 7 s.
2. **Rooms, offline** (`canon/roomgroup.py`): offer text split off, name read by the rules, then **family** (type, class, bedrooms, proper words, capacity,
   corner / terrace / larger / private pool ...) -> **version** (bed, view, smoking, balcony) -> **offers**. Names with one family key start together; a small
   model with words weighed inside the hotel joins different wording. Names without a type ("Room", "Run of House", "Room City View") are never guessed.
3. **Evidence** (`canon/verify.py`): photos and stated sizes give every group a verdict. The model sees neither. In the dictionary build a large size gap may forbid a merge, so
   the accuracy figures come from groups built without any sizes. This is the validation
   mechanism the mentor asked for. Groups with evidence against them, then merges that only names support, go to the review queue in the app.
4. **Search time** (`canon/serve.py`): dictionary lookups; a new name is read by the rules and keeps its own room if nothing matches. No model, no network.

Decisions taken from data, so nobody has to argue them again:
- **King / twin and city / sea view are versions, corner / terrace / larger area are rooms.** Within one family, names that differ in bed or view state clearly
  different sizes no more often than any two names (about 10 %); corner 48 %, terrace 27 %, larger 23 % (training hotels).
- **The small room model is in use, not the one with the language model.** The encoder (e5-small fine-tuned by us) ranks single pairs a little better, but on whole hotels
  its merges are contradicted about as often, and both sit at the noise floor of names that say the same words (report, section 3). Too few cases to tell them apart.
  The small one needs no GPU and treats unseen names like known ones.
- **The stopping point (0.8) comes from the evidence, not from F1** (`scripts/train/room_choose.py`). F1 and F0.5 on the photo-and-size pairs chose settings
  whose merges were contradicted 16 to 21 % of the time: those pairs only cover names that carry photos and sizes.
- **At the 99 % setting no hotel method beats another, because the labels are wrong there:** 138 of our 142 "errors" have the same words in both names. Compare methods at 95 %
  (we keep 88.7 % of the true pairs, the best text method 79.7 %) and by average precision.
- **TBO's own duplicates: only the 99 % setting merges by itself** (164 extra codes). The band below it holds many true ones (one hotel under an OYO or FabHotel prefix) and real traps
  ("Colonels Retreat" and "Colonels Retreat 2"), so it belongs to a person. The app has no review page for hotel pairs yet, only for rooms.
- The photo-and-size labels are noisy. **The number for the pitch must come from people.**

**Waiting for people:** open `data/processed/labels/label_page.html` (built by `scripts/build/label_page.py`; one file, works on any computer, holds TBO names, so share it
privately), save the answers file into `data/processed/labels/`, run `scripts/train/score_labels.py`. Do not open `key.parquet` before labelling.

### Plan (hotels; adjust if the decision goes the other way)

Bottleneck found on 13 Dec: blocking in `canon/match.py: block()` works one city at a time and compares every name in a city
against every name of the other source (a sparse matrix product, quadratic in city size), then aggregates with Python lambdas.
That is fine for 12 cities and will not reach millions. The Foursquare v2 kernel already has a scalable retriever (fine-tuned e5 +
nearest-neighbour search) to borrow from.

- [ ] **A. Scale (the top criterion).** Partition by geo tiles (H3 or similar) instead of cities; nearest-neighbour name retrieval
      (FAISS or hnswlib) instead of the per-city product; vectorised aggregation; an incremental mode (a new supplier feed is matched
      against the existing index, not re-run from scratch). Benchmark on Overture lodging well beyond the 12 city boxes (country or
      global extracts, a few million records) plus Foursquare 1.14 M. Report: records per minute, peak memory, cost per million
      records on one CPU machine, runtime from 100 k to 1 M to 5 M, share of pairs that reach an expensive model.
      **Search-time path (from the 14 Dec clarification).** Every search returns every supplier's results, so the merge has to run
      at high RPM. Heavy matching (models, cross-encoder) runs offline on static content and produces lookup tables: supplier hotel
      ID → canonical hotel, and per canonical hotel a room dictionary. At search time: table lookups, group offers per canonical
      hotel and room, the rule-based room parser only for unseen room names, no model calls on the hot path; unknown hotels go to
      the offline queue. Measure p50 / p99 latency per search (e.g. 5 suppliers × 2,000 hotels) and searches per second per core.
      In the pitch, call these precomputed mappings of static content, never "caching" (caching search results is out of scope).
- [ ] **B. Validation.** (1) Public labelled benchmark: Foursquare IoU 0.917 (done). (2) Human labels: the 400-pair city sheet and the
      280-pair OTA sheet (split between the two team members), then precision and recall against people, not weak keys.
      (3) TBO API data: run on TBO's hotel list for 2–3 cities, hand-check a sample of flagged duplicates and room mappings.
- [ ] **C. Rooms on real strings (now the core algorithm item).** TBO's own room lists run to thousands of entries per hotel
      (see "TBO staging API" above). Group them into the hotel's real room types: parser lexicon, constrained clustering, embeddings;
      hand-label ~10 hotels' room groups; report entries → room types and precision at the auto-merge threshold (the "different
      name shown, then booked" loss). Then map search-result rooms (RoomID) onto the groups at search time.
- [ ] **D. Business impact.** Duplicate cards removed per search page; expected wrong merges per million at the chosen threshold
      (the "different name shown, then booked" loss); the search load one machine can carry at the measured latency.
      (Supplier calls saved is out of scope: the mentor ruled out reducing supplier queries.)
- [ ] **E. Working demo.** Reuse the website workbench, hotels only: city or TBO API pull → B2C-style canonical hotel cards → evidence
      for each merge → room matrix → scale dashboard. Host it so judges can click it (static site on Vercel exists; the API needs a
      host or precomputed runs).
- [ ] **F. Deliverables.** 10-slide deck, video, README (run steps, licences, AI assistants used), architecture and validation docs.
      Freeze numbers by 20 Dec; deck and demo 21–22 Dec; record and submit 23 Dec; 24 Dec is buffer only.

Dropped for Round 2 (one-feature rule): sightseeing, ranking (Expedia data), image enrichment, the full offer simulator.
They stay on a roadmap slide as designed, not built.

## Ground rules for whoever continues

- **Commit as you go, on `main`** (user's instruction, 14 and 15 Dec; Round 1 used the branch `round1-spike`), in small logical commits.
  Do not push unless asked. **Commits carry the user's name only: no co-author or tool trailers in commit messages** (user's instruction, 14 Nov).
- **Compute.** Check before heavy work: `nvidia-smi` and CPU load. On 14 Nov at 03:05 the machine was busy with someone else's training
  job (never kill or throttle it); by 08:05 it was idle. When it is free, local runs are fine. When it is busy, do only downloads and
  memory-bounded DuckDB work locally and send training to Kaggle kernels.
- **This machine's memory is faulty (found 15 Dec).** A standard-library test under load found 19 corrupted 32 MB blocks in about 16,500
  checks; Windows blue-screened on 13 and 14 Dec with memory errors. Files on disk and `git fsck` were clean. Until the memory is replaced:
  no large local jobs; run every local job that produces a number **twice and compare** (`scripts/twice.py`); run scale tests on Kaggle,
  which downloads the open data itself.
- **TBO data stays on this machine.** It was requested for this hackathon only, so by default it is not uploaded to
  Kaggle or any other service (a cautious reading of the request email; the user can decide otherwise).
- **Kaggle credentials.** Use `C:\Users\nishk\.kaggle\kaggle-api_friend.txt` (the friend's account) first.
  Fall back to `C:\Users\nishk\.kaggle\kaggle API.txt` (the user's account) only when the friend's quota is exhausted.
  Do not use any other credential file. Load it per command, never print it:
  `$env:KAGGLE_API_TOKEN = (Get-Content "C:\Users\nishk\.kaggle\kaggle-api_friend.txt" -Raw).Trim()`
- **Do not route around access gates.** If a source returns 403 or needs terms accepted, record it under
  Blockers and move on. No re-uploaded copies of gated data, no trying other credentials.
- **Python.** `.venv\Scripts\python.exe` (uv, CPython 3.12) for everything except GPU work. It has no torch.
  GPU scripts run with an existing conda env, read-only (install nothing into it):
  `C:\Users\nishk\anaconda3\envs\torch_gpu\python.exe` (torch + CUDA, transformers).
  Run scripts that read downloaded files with `-I -X utf8`.
- **Other tools on this machine.** Node 22 (deck generator, `scripts/deck`), Microsoft Edge (headless screenshots of the demo),
  PowerPoint (renders slides for visual checks). No LibreOffice.
- `data/` is gitignored: each downloaded source lives in `data/raw/<source>/`; nothing under `data/` is ever committed.
- **Report numbers honestly.** Matching numbers come from weak labels, room and sightseeing numbers from a simulated second supplier,
  the offer panel is a simulation. Say so wherever a number is quoted. `submission/round1/VIDEO_SCRIPT.md` lists what may be claimed.

## Layout

```
canon/              the library: match.py (blocking + pair features), rooms.py (room / rate parser), activities.py (typed relations)
scripts/download/   one script per source (re-runnable, skips what exists)
scripts/build/      build_listings.py (canonical listing table), embed_names.py (multilingual name vectors, GPU, experiment only)
scripts/eda/        EDA scripts -> reports/eda/<name>.md + .json + figures; common.py holds the chart style
scripts/train/      city_matcher.py, ota_matcher.py, rooms_benchmark.py, activities_benchmark.py, report_fsq.py
scripts/demo/       build_demo_data.py (-> submission/round1/demo/data.js), build_basemap.py (-> submission/round1/demo/basemap.js, offline map), screenshots.ps1 (-> submission/round1/screens)
scripts/figures/    round1_figures.py (-> submission/round1/figures + numbers.json)
scripts/deck/       build_round1_deck.js (pptxgenjs), render.ps1
kaggle/             kernel folders pushed with `kaggle kernels push -p kaggle/<name>`
submission/round1/demo/  index.html + data.js: the Round 1 validation demo to screen-record (moved here from demo/ on 20 Nov)
reports/            data-sources.md, eda/, models/
submission/round1/  deck, video script, figures, screens, numbers.json, README
data/raw|interim|processed   (gitignored)
```

## Status (last updated 20 Nov 2026, 10:45; deck v3 under Phase 4; tonight's model work is under "Overnight ML upgrade" below)

### Phase 1 — data sources: DONE

Full assessment: **`reports/data-sources.md`**. Nine sources downloaded (about 1.1 GB): Overture Places, OpenStreetMap, Wikidata,
Wikivoyage (all for 12 cities), Foursquare Location Matching, 515K Booking.com reviews, MakeMyTrip, Goibibo, Klook crawl, Viator sample.
Cities: dubai, bangkok, singapore (core) · delhi, mumbai, goa (India) · london, paris, amsterdam, barcelona, vienna, milan (Europe).

Rebuild order from nothing: `scripts/download/*.py` → `scripts/download/wikidata_class_labels.py` → `scripts/build/build_listings.py`
→ EDA scripts → training scripts → `scripts/figures`, `scripts/demo`, `scripts/deck`.

### Blockers — need the user

1. **Expedia ICDM 2013** (`expedia-personalized-sort`): the download returns 403 for both Kaggle accounts.
   Someone must open https://www.kaggle.com/competitions/expedia-personalized-sort/rules and accept the rules with the account
   whose token is used. Then: `kaggle competitions download -c expedia-personalized-sort -f data.zip -p data/raw/expedia_icdm2013`.
   **The whole ranking track (LambdaMART, position-bias correction, duplicate collapsing) waits on this.**
2. ~~Deck placeholders~~ Done on v3 (20 Nov): Team Hent-AI, Nishkarsh Singhal and Hirak Biswas; link `github.com/Nishkarsh5108/voyage-4.0`
   (the user's choice). They are the generator's defaults now; `CANON_TEAM` / `CANON_LINK` still override them.
3. **Viator Basic Access / Hotelbeds evaluation keys** need a human sign-up. Product-level sightseeing data is the thinnest part of the data.
4. **Human labels.** `data/processed/city_matcher/label_sheet.csv` holds 400 pairs to label (same / part-of or variant / different / unsure);
   `data/processed/ota_matcher/label_sheet.csv` holds 280 for the two OTA feeds. The `_key.csv` files hold buckets and model scores:
   do not show them to the labeller.

### Phase 2 — EDA: DONE

| Report | Headline |
|---|---|
| `reports/eda/foursquare_lm.md` | 1.14 M records, 950 K true pairs; 12 % of duplicates sit more than 1 km from their place; a shared phone alone is a match 88 % of the time |
| `reports/eda/city_sources.md` | 99,691 lodging + 228,165 attraction listings from 4 sources; 34,482 key-linked cross-source pairs; hub phones (one number on 761 Goa listings) |
| `reports/eda/ota_hotels.md` | 587 of 4,000 Goibibo hotels have a likely MakeMyTrip twin by a naive rule; same hotel's pins differ by a median of 74 m |
| `reports/eda/rooms.md` | 2,383 room strings; 285 cover 90 % of bookings; 9 % carry a rate or package term |
| `reports/eda/sightseeing.md` | 192 Klook products with 467 options; product-level public data is thin |

### Phase 3 — models

| Model | Script | Status | Result |
|---|---|---|---|
| A. Pair model on Foursquare LM | `kaggle/fsq_pair_model/train.py` (private Kaggle CPU kernel `canon-fsq-pair-model`, 22 min) | done → `reports/models/fsq_pair_model.md` | Unseen places: cluster IoU **0.878** vs 0.74-0.78 for rule baselines. Blocking caps the score at 0.959 (20% world; at competition density this recipe scores 0.842) |
| A2. Foursquare v2 (20 Nov) | `kaggle/fsq_v2/stage1.py` + `kaggle/fsq_v2_xenc/stage2.py` (Kaggle T4) | done → `reports/models/fsq_v2.md` | 570k-record held-out half: **IoU 0.9165** (GBDT stages 0.897); published 1st place 0.9166 (their CV) |
| B. Cross-source city matcher | `scripts/train/city_matcher.py` (local, ~8 min); stage 2 `city_matcher_stage2.py`; stage 3 `kaggle/city_xenc` | done → `reports/models/city_matcher*.md` (stage 2/3: AP 0.976 -> 0.982 -> 0.983) | Leave-one-city-out, weak labels: at the rule's precision the model finds **88 % of matches vs 58 %** for a name + distance rule (Bangkok 91 % vs 27 %); 61 % recall at 99 % precision; AUC 0.994 |
| B2. Transfer to two real OTA feeds | `scripts/train/ota_matcher.py` | done → `reports/models/ota_matcher.md` | No retraining: 546 accepted pairs, 484 Goibibo hotels with a MakeMyTrip twin. No labels yet |
| C. Room / rate parser | `canon/rooms.py`, `scripts/train/rooms_benchmark.py` | done → `reports/models/rooms.md` | Simulated second supplier on 1,484 real hotels: **96 % of renamed rooms mapped** vs 60 % for the best fuzzy matcher |
| D. Sightseeing typed relations | `canon/activities.py`, `scripts/train/activities_benchmark.py` | done, first pass → `reports/models/activities.md` | Simulated second supplier, in-sample: 96 % accuracy over four relations; a deduplicator merges 95 % of variants and 100 % of combos |
| E. Offer arbitration (RAEP) | demo panel only (`submission/round1/demo/index.html`, tab 5) | simulation, not a result | — |
| F. Ranking | — | **blocked** on Expedia rules | — |

Things to know:

- Model B's truth is **weak labels**: positives share a Wikidata QID, or a rare phone / URL plus proximity; negatives carry two different
  QIDs, or different rare phones and different domains. Phone, URL and QID are never model features.
- 242 "negatives" with the same name within 50 m were set aside as ambiguous (Wikidata duplicates, two phone numbers for one hotel).
  With them counted as non-matches, recall at 99 % precision falls from 61 % to 4 %: the top of the ranking is that sensitive to label noise.
- Multilingual name embeddings (`--emb`) were tried and not adopted: no measurable gain. The experiment table is in the model B report.
- Model D's rules were adjusted after reading errors on its own test set, so its score is in-sample. Its output on real Klook option
  pairs still shows mistakes; the report prints them.
- `scripts/train/city_matcher.py` saves `data/processed/city_matcher/{model.lgb, featurizer_no_emb.joblib}`; `ota_matcher.py` loads both.

### Phase 4 — Round 1 package: BUILT

`submission/round1/`: `Canon_Round1.pptx` (cover, two content slides, thank-you, speaker notes), `VIDEO_SCRIPT.md`, `figures/`, `screens/`,
`numbers.json`, `README.md`. Validation demo to screen-record: `submission/round1/demo/index.html` (six tabs; simulated parts are tagged on screen).
The demo uses no map tile server: tile.openstreetmap.org blocks pages opened as local files and CARTO needs an API key, so the map is drawn
from OSM data bundled in `submission/round1/demo/basemap.js` and Leaflet is vendored in `submission/round1/demo/vendor/`. Do not add a tile layer back.
Every number in the deck is read from `numbers.json`; rebuild steps are in the package README.

**Deck v3 (20 Nov, morning): `submission/round1/Canon_Round1_v3.pptx`** (+ `.pdf`, renders in `qa_v3/`), from `scripts/deck/build_round1_deck_v3.js`.
Same content discipline, new look matching the website: paper-white, near-black ink, one signal orange; Franklin Gothic + Consolas (ship with
Office on Windows and Mac). Slide 2 "It is not deduplication. It is a product graph.": the graph drawn with the three real examples (Atlantis in
four sources and two scripts, `TWN PARTIAL SV HB NRF` split into room and rate, the Universal Studios family), the 9-stage pipeline as a spine
with the cascade to scale, and "What is new" as four numbered mechanisms. Slide 3 "It already runs on real data. TBO can start it in shadow
mode.": dumbbell of the 12 held-out cities, a table of everything else with its truth, then impact / feasibility / adoption. Status by form
(solid / hatched / outline), one legend. It shows the 20 Nov results (Foursquare 0.917 level with 1st place; tours 74% -> 87% on new phrasings
beside the in-sample 96%). Example details come from `submission/round1/demo/data.js`; the generator asserts they still match what is drawn and that no block runs
off a slide. `render.ps1` now takes `-Deck`, `-Out`, `-Pdf` (run it with `-ExecutionPolicy Bypass`; the machine's policy blocks scripts).
Speaker notes follow `VIDEO_SCRIPT.md`'s time codes; the script now points at slide 3 for its numbers. `Canon_Round1.pptx` is untouched.

Deck v3 overlap pass (20 Nov, 10:45; the user saw text overlapping). Cause: a viewer without Franklin Gothic and Consolas substitutes wider
fonts, and text sized for the Office fonts wrapped into its neighbours (confirmed by rendering a copy with Arial and Courier New swapped in:
about a dozen collisions). Fix: the generator now measures text with Arial's advance widths (+5%) and monospace at 0.6 em, so every box
holds the widest likely substitute; one-line labels are set not to wrap; it stops if any text block needs more lines than its box holds.
Texts were trimmed to fit, the tour rows got more room, the three relation lines now meet node A at three heights (the arrowhead used to sit
on the other two), and slide 2's legend is split: relations under the graph, status stacked under the pipeline. Checked by rendering both
the real deck and the font-swapped copy (Arial / Courier New) through PowerPoint: no collisions on any slide in either.
To repeat the check: swap the font names in a copy of the pptx (any zip tool), render it with `render.ps1`, and look.

### Phase 5 — public website: BUILT (19 Nov 2026)

One command, offline, binds 127.0.0.1 only: `.venv\Scripts\python.exe -X utf8 web\serve.py` → http://127.0.0.1:8765/
(`--port` to change it). Rebuild the story data after any model re-run: `.venv\Scripts\python.exe -I -X utf8 web\build_site_data.py`.

- `web/static/`: no build step. Vanilla ES modules, hand-written WebGL2 map (`js/gl.js`), fonts self-hosted (Archivo variable for display,
  IBM Plex Mono + Plex Sans Arabic / Thai / Devanagari for raw supplier strings). Sections: landing collapse (5,187 → 4,074 from real
  clusters), the Marina problem, the method story (8 beats), the workbench (ink-dark), evidence, adoption.
- Every quoted figure is a `data-n` binding into `/numbers.json` (served live from `submission/round1/numbers.json`); an in-browser audit
  found 24 bindings, 0 mismatches. Simulated parts are hatched and tagged; truth tags on every evidence number.
- `web/serve.py` + `web/api/`: the API in `web/API.md` around `canon/` (details and checks in `web/api/README.md`).
  New library pieces: `canon/cascade.py` (key rules, routing, constrained union-find, mirroring city_matcher.py), `canon/_trace.py` and an
  optional `trace=` on `parse_room` / `parse_activity` (old vs new outputs identical on all real strings and benchmark rewrites).
- `scripts/train/loco_models.py` rebuilds the 12 leave-one-city-out boosters (into `data/processed/city_matcher/loco/`, ~30 s); they
  reproduce the stored out-of-city scores exactly, so preset runs score labelled pairs out of city, as the evaluation did.
- Parity: a live Dubai run reproduces pairs.parquet (42,605 candidates, features and p identical) and 5,187 → 4,074; London reproduces
  10,169 lodging entities; the OTA preset reproduces ota_matcher.py's bands. The browser worker's union-find matches the server's entity
  count on Dubai, London and an upload. London end to end takes ~150 s (blocking ~95 s); Dubai ~15 s.
- Review answers from the workbench go to `data/processed/web_review/answers.csv` (created on first answer); label sheets are never touched.
- Known limits: one run computes at a time; upload sources outside the four training sources reach the model as an unknown `src_pair`;
  only Dubai has a bundled basemap (other cities draw on a plain ground).

## Overnight ML upgrade (20 Nov)

User's request (night of 19-20 Nov): audit the models behind the website for placeholders, benchmark them against the state of the art,
implement stronger models (Kaggle GPU on the user's own account, `nishkarshsinghal`, token in `C:\Users\nishk\.kaggle\kaggle API.txt`),
keep this file current, commit and **push** to `origin round1-spike` without asking. Commits: user's name only, no trailers.
A one-shot scheduled task (`voyage-overnight-ml-resume`, 06:15 IST) resumes this list if the session stopped at the usage limit;
it does nothing if `data/interim/overnight_heartbeat.txt` was touched in the last 40 minutes.

Audit findings (01:30): **no placeholder models.** The website's API loads the real LightGBM pair model (`model.lgb`) and the 12
leave-one-city-out boosters; simulated parts (offer prices / reliability, the second supplier for rooms and tours) are tagged on the page.
The weak spots are evidence, not code: city-matcher truth is weak labels, rooms / tours use a simulated second supplier, the tours score is
in-sample, there is no transformer stage, ranking is blocked (Expedia still returns the rules 403 on the user's account, re-checked 01:50).

State of the art used as the reference: Foursquare Location Matching (Kaggle 2022, 1,079 teams). The 1st-place write-up reports CV IoU
**0.875** for its LightGBM stage, **0.911** with xlm-roberta-large + mdeberta-v3 + CatBoost, **0.9166** with post-processing; its candidate
generation (100 geo + 100 multilingual-BERT name neighbours, cut to ~40) has a max IoU of 0.979. Leaderboard scores are inflated by a
train/test leak, so CV is the comparable figure. (Source: 1st-place write-up, via a repost; the 7th-place write-up reports a 0.9778 retrieval ceiling.)

- [x] `kaggle/fsq_v2/stage1.py`: v2 pipeline. 50/50 place split (each world ~570k records, competition density), cross-fitted A<->B,
      thresholds picked on A and reported on B. Retrieval: geo pool 100 -> 10 nearest + 10 most name-similar by a multilingual-e5-small
      encoder fine-tuned (InfoNCE, idea from the Amazon BER v7 pipeline) on the *other* world + country-wide encoder search (top 6 within
      100 km) + exact name. ~60 pair features, stage-2 XGBoost on collective features (competing candidates, ranks, two-hop support),
      per-record match lists with two-hop completion. Also re-runs the **v1 recipe at the same density** as the before/after baseline.
      Smoke test passed locally (30k places). Kaggle kernel `nishkarshsinghal/canon-fsq-v2-stage1` (T4) pushed ~01:25.
      **Result (77 min on one T4, world B = 570,024 records): v1 recipe 0.842 -> v2 stage 1 0.887 -> v2 stage 2 0.897 IoU**
      (best rule 0.760; pair AUC 0.992; swap check 0.898). Retrieval ceiling 0.983 direct / 0.994 with closure (v1 retrieval: 0.941).
      Published 1st place CV: 0.875 GBDT stage, 0.911 with transformers, 0.9166 with post-processing. Note: v1's 0.878 on the deck
      was measured on a 20% world (sparser, easier); the same recipe scores 0.842 at competition density.
- [x] `kaggle/fsq_v2_xenc/stage2.py`: cross-encoder (xlm-roberta-base) re-ranks the uncertain band (0.01 <= p <= 0.99, ~8% of
      candidates), one direction per T4, then blend / stacker chosen on A. Kernel `canon-fsq-v2-xenc` pushed 02:47 (~2 h expected).
- [x] `reports/models/fsq_v2.md` from `scripts/train/report_fsq_v2.py` (stage 1 results in; re-run it after the cross-encoder lands).
- [x] `canon-fsq-v2-xenc` finished (125 min on two T4s; band = 10.5% of candidates, ~0.9M pairs per half). **IoU 0.8970 -> 0.9165 on
      world B** (stack chosen on A; swap check 0.9183 on A). Cross-encoder AUC inside the band 0.948 vs 0.931 for the GBDT. Published 1st
      place: 0.9166 with post-processing (their CV, different folds: "level with", not "beat"). Report, numbers.json and the v2 deck updated.
      Only `metrics_stage2.json` was pulled (the full output is ~1.5 GB of pair files; pull with `--file-pattern` if needed).
- [x] `scripts/train/city_matcher_stage2.py`: collective second stage for the 12-city matcher, strict nested leave-one-city-out
      (132 nested boosters, ~5 min locally). **Pooled AP 0.976 -> 0.982, recall at 99% precision 61.4% -> 69.8%, precision at 95%
      recall 88.8% -> 92.7%; AP up in 11 of 12 cities.** Dubai's recall at 99% precision drops (50% -> 3%): its top-scored "non-matches"
      are duplicate Wikidata items of one place (Latin vs Arabic names), i.e. label noise; the report lists them. The website still
      runs stage 1 (wiring stage 2 into the live preset runs would change the landing counts the deck quotes: not done on deadline day).
- [x] `scripts/train/rooms_semantic_baseline.py` (GPU env): zero-shot multilingual-e5 small/base matchers on the exact 50,310 renamed
      strings (rooms_benchmark.py now saves them; its own output is byte-identical). Thresholds on 20% of hotels, scores on 80%:
      parser 95.9% correct at 100% precision; e5-small alone 80.7% at 99.0%; **parser then e5-small 99.8% correct at 99.8% precision**.
- [x] `scripts/train/activities_heldout.py`: new rewrite templates written after the rules were frozen, run once.
      **Rules score 74.2% accuracy / macro-F1 0.742 held out vs 96.4% in-sample**; "private tour" and "guided tour" phrasings fail.
      Rules were not changed after seeing this.
- [x] `kaggle/activities_llm/relate_llm.py`: Qwen2.5-7B-Instruct (Apache-2.0), 4 in-sample shots, letter log-probs (deterministic),
      kernel `canon-activities-llm` (10 min on T4 x2; dataset `nishkarshsinghal/canon-activity-pairs`). Report by
      `scripts/train/activities_llm_report.py` -> `reports/models/activities_llm.md`: **held out, rules 74.2%, LLM 87.4%, cascade 87.2%**
      (cascade policy cross-fitted on product halves of the held-out set; the kernel's own in-sample-chosen cascade, 75.9%, is not used).
      LLM wins on private / transfer / fast-track / time phrasings, loses on meals (57% vs 81%).
- [x] City matcher stage 3 (done 02:35, 34 min on T4 x2): **AP 0.9824 -> 0.9833, precision at 95% recall 92.7% -> 93.5%, band AUC
      0.969 -> 0.972; cross-encoder alone matches the stage-1 GBDT (AP 0.975); Dubai AP 0.965 -> 0.976.** Report
      `reports/models/city_matcher_xenc.md`. `scripts/train/city_xenc_data.py` builds dataset `nishkarshsinghal/canon-city-pairs` (labelled pairs,
      record text without phone / URL / QID); kernel `canon-city-xenc` (`kaggle/city_xenc/city_xenc.py`, pushed 02:00) fine-tunes
      xlm-roberta-base leave-4-cities-out (3 folds) and stacks it on stage 2; writes `city_matcher_xenc.md` + `metrics_city_xenc.json`.
      Pull with `kaggle kernels output nishkarshsinghal/canon-city-xenc -p kaggle/city_xenc/output`, copy the md to reports/models.
- [x] `scripts/figures/v2_numbers.py`: adds `fsq_v2`, `matching_stage2`, `rooms_semantic`, `sightseeing_heldout` to numbers.json
      (asserts no existing key changes; round1_figures.py calls it too). `scripts/train/report_fsq_v2.py` writes the Foursquare report.
- [x] Website evidence (`web/static/js/evidence.js`): Foursquare cell switches to v2 vs published 1st place when `fsq_v2` exists;
      three new cells (stage-2 matcher, tours held out, rooms cascade) appear only when their keys exist; the in-sample caveat now
      quotes the held-out score.
- [x] New numbers under new keys in `numbers.json`; website evidence shows them (checked in a local preview on port 8766: 9 cells).
- [x] `reports/models/README.md`: one-page model index (task, model, truth, result, state-of-the-art comparison).
- [x] `submission/round1/VIDEO_SCRIPT.md`: optional "New since 20 Nov" lines, with what each may be called.
- [x] Deck variant: `CANON_DECK_V2=1 node scripts/deck/build_round1_deck.js` -> `submission/round1/Canon_Round1_v2.pptx` (tours card shows
      held-out 87% vs 74%; "Also measured" line shows Foursquare v2). `Canon_Round1.pptx` is unchanged. **User decides which to submit**
      (the video should match the deck). Rebuild v2 after the Foursquare cross-encoder lands if its IoU rounds differently.

## Next steps

Round 2 work is the checklist under "Round 2" at the top of this file; start there. The items below are from Round 1 and are kept
for reference; the ones that still matter (labels, blocking) are folded into the Round 2 plan.

- [ ] User: look at `Canon_Round1_v3.pptx` (renders in `submission/round1/qa_v3/`) and pick v3 or the first deck. Once v3 is chosen,
      it may replace `Canon_Round1.pptx` (not done: the user asked to see it first).
- [x] Deck placeholders filled on v3 (team, members, repository link).
- [ ] User: record the video from `VIDEO_SCRIPT.md`, check Unstop's upload format, submit by 20 Nov 11:59 PM IST.
- [ ] User: accept the Expedia rules on Kaggle. Then model F: Expedia EDA, LambdaMART vs inverse-propensity-weighted, NDCG@5 on the
      random-order slice, duplicate injection. If it lands before the 20th, add one number to slide 3 (v3 deck) and the script.
- [ ] Label the 400-pair sheet, then report model B against human labels and re-pick the accept threshold.
- [ ] Model A v2 on Kaggle: more blocking generators to lift the 0.959 ceiling; then a cross-encoder for the uncertain band (GPU).
- [ ] Model D on a second real supplier (Viator Basic Access) and a held-out set.
- [ ] Model E: supplier-reliability simulator with a cheapest-price baseline, reported with intervals.
- [ ] Round 2 scaffolding: review console, API, tests.
