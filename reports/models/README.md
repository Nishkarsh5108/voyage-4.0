# Models: what each one is, what it was measured against, and how it compares

Every number below comes from a script in this repository and the report next to it. The "Truth" column says what each was
measured against; none of the matching numbers comes from hand labels.

## Round 2: what Canon uses today

All results with their ranges: [round2_results.md](../round2_results.md).

| Task | Model | Truth | Result | Report |
|---|---|---|---|---|
| Hotels of the world | A small tree model with 21 features of our own (`canon/scale.py`) | Phones and websites, never shown to the model; map tiles held out | Average precision 0.974, the best text method 0.915; at 95% precision it finds 88.7% of the true pairs, the best text method 79.7%. 3.9 million records in 134 s on 4 CPU threads | `scale.json` |
| Hotels, the uncertain pairs | The tree model of `canon/scale.py`, then a second look: simple checks of address, brand and rivals, and mmBERT-small taught by our fine-tuned Qwen3-Reranker-4B | Phones and websites, never shown to a model; map tiles held out, opened once | Recall at 95% precision 88.7% -> **94.1%** (checks alone 93.5%). The same idea for rooms did not pass | `pair_llm.md` |
| Hotels in TBO's own list | The same two steps at the strictest setting, plus name and address rules (`canon/address.py`) | Three AI judges, blind; not human labels | 10,938 codes are 10,694 hotels; 80 of 80 judged joins are right. The second look joins nothing more here by itself | `tbo_hotels.json`, `ai_labels_second.json` |
| Rooms inside one hotel | Rules read the name (`canon/rooms.py`), a small tree model joins different wording (`canon/roomgroup.py`) | Shared rare photos and stated sizes, never shown to the model; hotels held out | Average precision 0.870, Jaro-Winkler 0.682; 9 of 121 checkable merges contradicted, no more than names that say the same | `room_group.json`, `room_choice.json` |
| Rooms, with a language model | e5-small and mmBERT-small, fine-tuned by us | The same | Not in use: no better on whole hotels by the rule set before the test | `room_choice.json`, `pair_llm.md` |
| Search time | No model: table lookups and rules (`canon/serve.py`) | Timed on one laptop core | 70 simulated suppliers, 952,410 offers, in 1.3 s | `serve.json` |

**What each part is worth.** One part is taken away at a time and the rest is measured again on the same test data: `ablation_hotels.json`, `ablation_rooms.json` and `ablation_tbo.json`, written by the
scripts of the same names in `scripts/train/`. They were run after the decisions were taken, so they explain Canon and chose nothing.

## Round 1 and experiments: not used in Round 2

Kept as a record. The website and the demo app use none of these models; the rules for room names were the start of today's, which have changed since.

| Task | Model | Truth | Result | Report |
|---|---|---|---|---|
| Place matching, public benchmark | v2: fine-tuned multilingual-e5 retrieval + ~60 pair features + collective second stage (XGBoost) + xlm-roberta-base cross-encoder on the uncertain band | Foursquare competition labels, research use; 570k-record half never trained on | IoU **0.9165** (GBDT stages 0.897, v1 recipe 0.842, best rule 0.760); published 1st place: 0.875 GBDT stage, 0.9166 final (their CV) | `fsq_v2.md` |
| Hotel / attraction matching, 4 open sources, 12 cities | Stage 1: LightGBM pair model (the website ran this in Round 1). Stage 2: + collective features. Stage 3: + xlm-roberta-base cross-encoder | Weak labels: shared Wikidata ID, or rare phone / URL plus proximity; each city held out | AP 0.976 -> **0.982** (stage 2) -> **0.983** (stage 3); recall at 99% precision 61% -> 70%; precision at 95% recall 89% -> 94% | `city_matcher.md`, `city_matcher_stage2.md`, `city_matcher_xenc.md` |
| Two real Indian OTA feeds | Stage-1 city model, no retraining | None (counts only) | 484 Goibibo hotels with a MakeMyTrip twin | `ota_matcher.md` |
| Room / rate mapping | Attribute parser (`canon/rooms.py`), then multilingual-e5 for what the parser leaves | Real room lists of 1,484 hotels, simulated second supplier | Correct mappings: parser 95.9% at 100% precision; **parser + embedding 99.8% at 99.8%**; embedding alone 80.7%; best fuzzy 59.6% | `rooms.md`, `rooms_semantic.md` |
| Sightseeing typed relations | Rules (`canon/activities.py`) + open LLM (Qwen2.5-7B-Instruct) | Real Klook products, simulated second supplier | In-sample (rules tuned there) 96.4%. **Held-out phrasings: rules 74.2%, LLM 87.4%, cascade 87.2%** | `activities.md`, `activities_heldout.md`, `activities_llm.md` |
| Offer choice, ranking | Designed, not built | — | No number | — |

## Where the state of the art is, and where this sits

- **Place / POI matching.** The reference is Kaggle's Foursquare Location Matching (2022, 1,079 teams). Winning pipelines retrieve candidates
  by distance and by multilingual name embeddings, filter with a GBDT on ~100 similarity features, then re-rank with large multilingual
  transformers (xlm-roberta-large, mdeberta-v3) and merge matches transitively. The v2 pipeline follows the same structure at smaller cost:
  one fine-tuned e5-small retriever, a two-stage GBDT and one base-size cross-encoder instead of a large-model ensemble. Its GBDT stages
  score 0.897 (the winner reported 0.875 for its GBDT stage), and with the cross-encoder it reaches 0.9165, level with the winner's final
  0.9166. The CV splits differ, so read this as the same league, not a ranking.
- **Entity matching in general.** Pre-trained cross-encoders (Ditto and its successors) are the established supervised baseline;
  recent work shows fine-tuned small models and prompted open LLMs matching large proprietary ones on standard benchmarks. Both appear here:
  our own fine-tuned judge for uncertain hotel pairs (Round 2), an xlm-roberta cross-encoder for places and a prompted 7B open model for tour relations (Round 1).
- **Design choice.** Cheap, explainable stages settle most pairs (91% of Foursquare candidates are rejected below p = 0.02 by the GBDT), and
  the transformer or LLM only sees the uncertain band. That keeps the expensive models proportional to the hard cases, not to the catalogue.

## Not measured yet

- Hotel matching against human labels. Round 2 has two sets of 400 pairs judged by AI models (`ai_labels_first.json`, `ai_labels_second.json`) and 117 room pairs answered by one person (`human_labels_first.json`); no person has judged hotel pairs.
- Rooms across a real second supplier. TBO's search returns one merged stream, so every further supplier is simulated.
- Hotel IDs across two real refreshes, and the shadow check on a real vendor file ([docs/market.md](../../docs/market.md)).
- The second look on the whole world run, which used the first model alone.
- Offer choice, ranking and sightseeing, which are not part of Round 2.
