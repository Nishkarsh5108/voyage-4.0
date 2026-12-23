# Claims ledger, Round 2

Every claim and number that may go on a slide, in the video or into an answer to a judge. For each one: where it comes from (file → key), what it was measured against, and the qualifier it needs.
The deck generator reads every value from the file named here and stops if a key is missing or has changed shape. **A number that is not in this ledger does not go on a slide.**

Files are in `reports/models/` unless a path is given. "Points" means percentage points.

## A. Ledger

### Hotels, open data of the world

| # | Claim | Value | File → key | Measured against | Qualifier it needs |
|---|---|---|---|---|---|
| H1 | Real records matched in one run | 3,876,097 (3,063,219 Overture + 812,878 OSM), 246 countries | `scale.json` → `records.total`, `.overture`, `.osm`, `.countries` | Real open data | "Open data standing in for supplier lists" |
| H2 | Time and machine | 133.8 s, 4 CPU threads, no GPU, 10.9 GB | `scale.json` → `speed[records=3876097,threads=4].total_s`, `.rss_gb`; `machine.cpu_threads` | Kaggle CPU machine | "First model alone, at its strictest setting; no second look in this run" |
| H3 | Hotels after matching | 3,661,008 | `scale.json` → `end_to_end.canonical_hotels` | Output | As H2 |
| H4 | Grows with the hotels, not their square | 100k → 2.9 s, 1M → 32.3 s, 3.88M → 133.8 s | `scale.json` → `speed[]` (real rows) | Real data | — |
| H5 | With simulated suppliers | 11,628,291 records in 971.9 s, 17.1 GB | `scale.json` → `speed[data contains "2 simulated"]` | Real records + 2 simulated copies | **Hatched:** "simulated suppliers copy real records under other names and pins" |
| H6 | A new supplier against the index | 100,000 new records in 4.57 s; 1,000 in 0.97 s | `scale.json` → `incremental[]` | Real data | "Against the 3.88 M index" |
| H7 | Blocking recall | 97.6 % of true pairs kept, 1.6 pairs per record | `scale.json` → `end_to_end.blocking_recall`, `.pairs_per_record` | Phone/website truth | — |
| H8 | Accuracy, first model | AP 0.974; recall at 95 % precision 88.7 % | `scale.json` → `quality.ours.average_precision`, `.at_95.recall` | Phones and websites, never shown to the model; 108,462 pairs in held-out map tiles | "Truth has errors, so precision is a lower estimate" |
| H9 | Against text methods | Fuzzy token set AP 0.915 / 79.7 %; Jaro-Winkler 0.901 / 67.3 %; fuzzy ratio 0.892 / 61.7 % | `scale.json` → `quality["fuzzy token set, distance-damped"]` etc. | Same | "Distance-damped, same pairs" |
| H10 | Against a downloaded language model | e5-small AP 0.943, ours 0.975 on the same 20,000 pairs; e5 reads 91 names/s on CPU | `scale.json` → `embedding_baseline` | Same truth, sample of 20,000 | "Sample of 20,000 pairs" |
| H11 | At 99 % precision no method is ahead | 138 of 142 "errors" have the same words in both names | `scale.json` → `wrong_at_99` | Same | Say why: label noise. Quote 95 %, not 99 % |
| H12 | Second look | Recall at 95 % precision 88.7 → 93.5 % (simple checks) → **94.1 %** (checks + our model); +5.4 points (4.2 to 7.4) | `pair_llm.json` → `results.today`, `results["cheap: fields and rivals"]`, `results["student_small, with cheap"]`, `against_today[...]` | Same truth, test tiles opened once, rules written before (`pair_llm_protocol.md`) | **"Most of the gain is the simple checks; the language model adds +0.55 points (0.38 to 0.79)"** |
| H13 | Share of pairs the second look reads | 22.7 % (1,392,230 of 6,145,228) | `pair_llm.md` "Cost"; `pair_llm_protocol.md` | World run's candidate pairs | "Not run on the world; offline only" |

### Hotels, TBO's catalogue

| # | Claim | Value | File → key | Measured against | Qualifier it needs |
|---|---|---|---|---|---|
| T1 | Codes become hotels | 10,938 codes → 10,694 hotels: 244 extra codes (Delhi 204, Dubai 40) | `tbo_hotels.json` → `by_threshold.at_99.tbo_codes`, `.canonical_hotels`, `.codes_that_are_extra`, `.by_city_extra` | Output at the 99 % setting | "Codes with a map pin; TBO staging, Dubai and Delhi". The model was trained on open data only |
| T2 | Rules on top | 14 pairs above the bar kept apart (page 8, flat 3, tower 1, address 1, postcode 1); chain rule joins 108 pairs | `tbo_hotels.json` → `by_threshold.at_99.held_back_by_the_guard`, `.joined_by_the_chain_rule` | Output | — |
| T3 | Blind AI check, second set | Hotel joins 80 of 80 judged right (93 to 100 %); chain-rule joins 100 % (89 to 100 %) | `ai_labels_second.json` → `one_per_maker` | 3 AI judges (one per maker), blind to Canon | **"AI judges, not people"**, always |
| T4 | What each step adds (strict bar) | Model alone 164 extra codes; equal names within 200 m 157; with name + address rules 150; with the chain rule 244 | `ablation_tbo.json` → `steps.at_99.*.extra_codes`, `["exact name within 200 m, no model"]` | Output | **Do not sell the model as beating equal names here.** The chain rule brings the rest |
| T5 | Second look in TBO's list | Joins nothing by itself; 224 more pairs likely, which stay two hotels | `tbo_hotels.json` → `second_look`; `pair_llm.md` (corrected 224) | AI judges saw 7 of them, all supported | "Listed, not joined. No review queue" |

### Rooms

| # | Claim | Value | File → key | Measured against | Qualifier it needs |
|---|---|---|---|---|---|
| R1 | Scale of the room problem | 213,115 room entries over 2,788 Dubai hotels; up to 3,017 entries for one hotel; 134 hotels list over 500 | `reports/eda/tbo_staging.md` (from `scripts/eda/eda_tbo.py`) | TBO staging catalogue | Counts only, no names |
| R2 | Pair accuracy | AP 0.870 (rules + hotel context, in use); Jaro-Winkler 0.682; fuzzy token set 0.559; e5-base as downloaded 0.512 | `room_group.json` → `pairwise[...].average_precision` | Shared rare photos and stated sizes, never shown to the model; 13,068 pairs in held-out hotels | "Truth from photos and sizes, which contain errors" |
| R3 | Whole hotels | 9 of 121 checkable merges contradicted (7.4 %, range 4 to 14 %); noise floor 8.6 % | `room_choice.json` → `test_hotels.rules.contradicted`, `.checkable`, `.noise_share` | Same evidence, test hotels | "No more than names that say the same words" |
| R4 | Catalogue verdicts | 226,000 names (225,863), 6,596 hotels. Groups: same facts 20,052; photos 174; sizes 119; nothing to check 2,051; two sizes 596; single 23,467; split by rule 4; names without a type 28,705 | `room_evidence.json` → `all.groups`, `split_by_rule`, `names_without_a_stated_type`, `distinct_names`, `hotels` | Evidence rules of `canon/verify.py` | "Nothing waits for a person" |
| R5 | The facts read from the name carry the model | AP 0.870 → 0.745 without them (−12.5 points, −14.8 to −10.3) | `ablation_rooms.json` → `pairs.without features["facts read from the name ..."]` | Same as R2 | "Measured after the decisions" |
| R6 | Rules matter | Contradicted share of joins 7.3 % with all rules, 15.8 % without any, 11.3 % without the telling facts | `ablation_rooms.json` → `hotels[...].contradicted_share_of_joins` | 3,068 cross-fitted hotels | Name the population: "3,068 hotels grouped by models that never saw them" |
| R7 | Rarity weighting and misspelling repair | −0.05 points (−0.57 to +0.43); −0.07 (−0.26 to +0.16) | `ablation_rooms.json` → `pairs.without a reading step[...]` | Same as R2 | **Not a selling point**; say "no measurable effect" if asked |
| R8 | Triple rule | Sizes over 20 % apart in 32 % of "triple vs no triple" pairs (44 % in the other hotels), against 8 to 10 % for names that say the same | `room_rules.json` (report §6) | Stated sizes | "Some rooms are shown twice; that is the price" |
| R9 | Live offers land in the dictionary | Dubai: 72.1 % known room in new wording, 17.1 % known wording, 1.9 % new room, 8.0 % no type stated | `serve.json` → `where_live_offers_land.dubai` | One saved live search | "One saved search per city" |

### Search time, cost and the second look

| # | Claim | Value | File → key | Measured against | Qualifier it needs |
|---|---|---|---|---|---|
| S1 | Real search merge | TBO whole Dubai: 3,029 offers, 9.9 ms median (16.4 ms slowest 1 %), 104.7 searches/s/core | `serve.json` → `real_search` | One laptop core, i5-13420H, 20 Dec | "Laptop 18 % busy; waiting for suppliers not included" |
| S2 | Many suppliers | 5 suppliers: 68,155 offers in 152.8 ms; 20 suppliers: 272,205 in 437.0 ms; 70 suppliers: 952,410 in 1,272.8 ms | `serve.json` → `simulated[]` | Same | **Hatched:** "suppliers beyond TBO simulated" |
| S3 | No model and no network at search time | — | `canon/serve.py` docstring; `docs/architecture.md` | Code | — |
| C1 | Language model speed and cost | mmBERT-small 1,511 pairs/s on a laptop GPU (RTX 4050), 40 on CPU; $0.12 per million pairs on a rented T4; $0.17 for the world run's uncertain pairs | `pair_llm_speed.json`; `pair_llm.md` "Cost" | Measured runs; AWS g4dn.xlarge on-demand $0.526/h on 20 Dec | "Machines we control; no paid API" |
| C2 | Teacher's cost | Qwen3-Reranker-4B: $6.51 per million pairs | `pair_llm.md` "Cost" | Same | "Not run by Canon" |

### Independent judges (rooms)

| # | Claim | Value | File → key | Measured against | Qualifier it needs |
|---|---|---|---|---|---|
| J1 | Room joins, as they occur | 95.4 % (88 to 98 %) second set; 96.8 % (90 to 98 %) first set, same judges | `ai_labels_second.json` → `one_per_maker.all_rooms_joined`; `ai_labels_first.json` → `one_per_maker` | 3 AI judges, one per maker, blind | **"Rooms did not change by more than chance"**; AI judges, not people |
| J2 | Different-wording joins | 84.4 % (76 to 90 %) second set | `ai_labels_second.json` → `one_per_maker.decisions` | Same | Same |
| J3 | One person | 117 room pairs; agrees with AI 80.0 %, kappa 0.53 | `human_labels_first.json`; report §6 | One team member, partly helped by an AI chat | "Not a hotel specialist"; never call it human labelling of hotels |

### Market work: hotel IDs, the shadow check, the business case (slides 8 to 10)

| # | Claim | Value | File → key | Measured against | Qualifier it needs |
|---|---|---|---|---|---|
| M1 | IDs kept across rebuilds | 0.68 % of codes change hotel ID after a 5 % refresh (0.63 to 0.79 over 5 runs), against 93.8 % with the label Canon wrote before and 2.8 % with the smallest supplier code; 0 old IDs name another hotel, against 2,843 | `stable_ids.json` → `scenarios["refresh 5 %"]["carried over"].records_changed_share`, `.old_ids_now_naming_another_hotel`; the same for `"union-find root (today)"` and `"smallest code"` | Real Dubai open records (5,187 records, 3,893 hotels), simulated refresh, stand-in model | **Hatched: "simulated refresh"**; not yet two real releases |
| M2 | Same records, another order | 0 % of IDs change with carried IDs, 99.96 % with the old label | `stable_ids.json` → `scenarios["same records, another order"]` | Real Dubai open records | — |
| M3 | Shadow check on a vendor table | 40 of 40 planted rule-breaking joins split; 20 of 20 rule-free wrong joins left as the vendor has them; 40 of 40 missed joins listed for the vendor; 45 of 103 unmapped codes placed with their hotel's other codes | `crosswalk.json` → `vendor_a_planted_errors.planted`, `.recovered` | **Synthetic vendor table** with planted errors, on Canon's Dubai open-data hotels | **Hatched: "synthetic vendor table; no real vendor file read"** |
| M4 | Compute a year | $4.36: 24.33 refreshes a year × ($0.0094 world rebuild with the first model + $0.17 second look) | `market_impact.json` → `figures.full_rebuild_compute_usd_per_year`, `.refresh_cycles_per_year`, `.world_rebuild_first_model_usd`, `.world_second_look_usd` | Measured run times at AWS on-demand prices, read 20 and 21 Dec 2026 | "Estimate; people, storage and transfer not included" |
| M5 | Second look without a GPU | 9.6 h on a laptop CPU for the world's uncertain pairs, 2.7 % of a refresh | `market_impact.json` → `figures.world_second_look_hours_laptop_cpu`, `.world_second_look_laptop_cpu_share_of_a_cycle` | Measured pairs per second × pair count | "Estimate from measured speed" |
| M6 | Lines an agent reads | TBO's whole Dubai answer: 3,029 offers → 2,192 rate-plan lines, 27.6 % fewer; hotel cards removed with simulated suppliers: 55.4 % (5), 87.9 % (20), 96.5 % (70); $0.167 of compute per million searches | `market_impact.json` → `figures.search_offers_to_rate_plan_lines`, `.simulated_{5,20,70}_suppliers_cards_removed`, `.search_merge_usd_per_million_searches` | One saved TBO search; suppliers beyond TBO simulated | "Lines on the page, not revenue"; the supplier figures hatched |
| M7 | The vendors' own claims | Vervotech: "99.998% at scale", 400+ suppliers, list price $499 + $599 a month; GIATA: "99.99962%" for MultiCodes, more than 200 million supplier codes. TBO renewed with Vervotech in May 2026 | `docs/market.md` → [V1], [V15], [G1], [G3], [T1] | The vendors' own pages and a trade report, read 21 Dec 2026 through search excerpts | "The vendor's own claim; the test set is not described". Never set beside Canon's numbers as like for like |

### Only in the video: what the website and the demo app show

| # | Claim | Value | File → key | Measured against | Qualifier it needs |
|---|---|---|---|---|---|
| W1 | Dubai's listings become hotels | 5,187 listings from four open sources → 3,893 hotels | `web/static/numbers.json` → `dubai.listings`, `.hotels` | Real open data | "Real listings", as the page says |
| W2 | Comparisons that looking only at neighbours skips | 7.5 trillion: every record of the world with every other | `web/static/numbers.json` → `world.all_pairs` | Arithmetic over H1 | "Counted, never run" |
| W3 | The website's example search | 31 cards, 6 hotels | `web/static/data/story.json` → `search` | Real hotel names, invented rooms and prices | "The prices here are made up" |
| W4 | The app's stress test | 97,837 offers from 70 suppliers, still 634 hotels; the hotel with the most offers: 306 lines from 53 suppliers → 8 rooms, 24 names in the first | `submission/round2/data/app_counts.json` → `most_suppliers`, `busiest_hotel` | TBO's saved Dubai answer and 69 simulated suppliers | "I simulate more suppliers", always |
| W5 | The app's live run | 904,919 records, 989,959 pairs, 21,850 matches, 1,920 of them only by the second look | `submission/round2/data/app_counts.json` → `live_run` | Open data, on one laptop, about 8 s | "The language model read the uncertain pairs beforehand; the run looks its answers up" |

## B. Can say, say only with a qualifier, don't say

Each rule names its source.

**Can say (measured, the truth is named on the slide):**

- Canon matched 3.9 million real hotel records from 246 countries in about two minutes on 4 CPU threads, with no GPU (H1, H2). Add "first model alone".
- At 95 % precision it finds 88.7 % of the true pairs on map tiles it never saw, against 79.7 % for the best text method (H8, H9). Add "truth: phones and websites, which the model never reads".
- A second look lifts that to 94.1 %, and most of the gain comes from simple checks (H12). The simple checks alone reach 93.5 %: say so when asked.
- In TBO's Dubai and Delhi lists, 10,938 codes are 10,694 hotels (T1).
- Every room group gets a verdict, and a fixed rule settles it: nothing waits for a person (R4; mentor, 20 Dec). Only 1.1 % of names are proved by photos or sizes; say so if asked what "evidence" means.
- At the stricter 99 % setting, the one Canon joins TBO's list at, the first model finds 45.1 % of true pairs, level with fuzzy ratio (45.6 %), and 48.5 % with the second look (slide 4). Say it next to the 95 % figure, never instead of it.
- A search merge takes 9.9 ms for TBO's whole Dubai answer on one laptop core, with no model and no network call (S1, S3).
- TBO's own API guide asks every client to de-duplicate (quote, `docs/tbo_api.md`).
- Room names are read with abbreviations and misspellings (`STD`, `STNDRD`, `SUPERIER`), which the "Try your own names" tab shows live. Do not quote a misspelling accuracy (R7).

**Say only with the qualifier:**

- Anything with more than one supplier: "simulated beyond TBO's single merged stream" (`docs/architecture.md`, "What we do not claim"; `docs/tbo_api.md`).
- 70 suppliers in 1.3 s: "simulated suppliers, real hotels and room names" (S2).
- AI-judge figures: "AI judges, blind to Canon's decisions, not people". Never call them human labels.
- Room join support 95.4 %: add "rooms did not change by more than chance", and that joins of differently worded names are 84.4 % (92 of 109 judged right).
- 7.4 % / 7.3 % contradicted: name the population.
- Hotels kept apart: of 40 sampled close pairs Canon kept apart, the AI judges call 10 one hotel (population 2,296). Say it next to "80 of 80 joins right".
- $0.12 per million pairs: "on a rented T4 at on-demand price, 20 Dec; offline only".
- 11.6 million records: "two simulated suppliers copying the real records" (H5).
- 224 more likely pairs in TBO's list: "listed, not joined; they stay two hotels" (mentor, 20 Dec: no manual review).
- TBO keeps its mapping vendor, and Canon checks every vendor join by fixed rules at each refresh: "tested on a synthetic vendor table; no real vendor file read" (M3).
- Hotel IDs survive a rebuild (0.68 % change after a 5 % refresh): "simulated refresh" (M1).
- $4.36 of compute a year: "estimate; people, storage and transfer not included" (M4). Never call it a saving.
- Vendor accuracy figures (99.998 %, 99.99962 %): "the vendor's own claim; the test set is not described" (M7).

**Don't say:**

- Any Round 1 accuracy number: Foursquare 0.917, 96 % renamed rooms, 99.8 %, tours 74 → 87 %, 88 % vs 58 % on 12 cities, 73 % of 1.23 M pairs. Round 1's scope counts (12 cities, 327,856 open listings, from `submission/round1/numbers.json`) may be shown as scope on slide 10's "Since Round 1" line, never as accuracy.
- "Caching", or "fewer supplier calls" (mentor, 14 Dec). Say "precomputed mappings of static content".
- "Human-validated", "hand-labelled hotels", or any hotel accuracy "against people" (`reports/models/README.md`, "Not measured yet").
- That weighing words by rarity inside the hotel makes the room model good (R7, `reports/models/ablation_rooms.json`).
- That the model beats equal names on TBO's list at the strict bar (T4).
- That rooms got better after the 19 Dec fixes (J1).
- A random-split figure (91.3 %) (`reports/models/ablation_hotels.json`).
- That the world run used the second look.
- Any rupee or dollar figure for TBO's whole operation, conversion uplift or revenue. None is measured.
- That payment terms, supplier reliability, ranking, images or sightseeing are built. All are designed only (slide 10, "Designed, next").
- That Canon has read a real Vervotech or GIATA file (the crosswalk is tested on synthetic tables only), or that IDs are stable across real refreshes (measured on a simulated refresh).
- Any saving against TBO's vendor fee. TBO's terms are not public, and the positioning keeps the vendor.
- That Canon is more accurate than Vervotech or GIATA, or less: their test sets are not described (M7). Say what each side states.
- A value for R, w, b or c in slide 8's formula. Those are TBO's numbers; none is guessed.
- "TBO's data never left the laptop." Say instead: training and builds ran on the laptop; two files of 400 pairs went to outside AI models for the blind check.
- "99.9 %" or "100 % accurate" for anything except "80 of 80 judged hotel joins", and that one with its range.

## C. What may be shown on a public slide

The deck is public: it is committed and linked from the repository.

- **TBO's catalogue: counts only.** No TBO hotel names, addresses, phone numbers, photos or room-name lists from TBO's data. The rule is the website's: "Of TBO's catalogue the page shows counts only."
- **App screenshots:** only the tabs without TBO records: "Try your own names" (invented hotel and names), "Scale and accuracy" (open data) and the table in "How cases are settled" (counts). The search and hotel pages show TBO names and photos, so they appear only in the video, never on a slide.
- **Open data examples** (Overture, OpenStreetMap) may be shown with credit (ODbL, CDLA-Permissive-2.0).
- **Maps:** open data only, with its credit, as on the cover (`figures/dubai_records.png`, from the website's own data by `tools/dubai_map.py`). Never a map of TBO's pins.
- **Room and price examples** are invented and say so, as on the website.
- **No credentials, file paths of credential files, or account names.**
