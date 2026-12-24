# The second look: results and cost

The pairs our fast hotel model is unsure about are read again by a language model. This page calls that model a "judge"; the "AI judges" are outside models that only checked Canon's decisions.

Written by `scripts/train/pair_llm_page.py` from the result files. The rules were fixed before training: [pair_llm_protocol.md](pair_llm_protocol.md). What others did: [docs/second_look_research.md](../../docs/second_look_research.md).

## Answer

**Hotels: yes.** A small open model that we trained and run ourselves passes the rule we wrote before the test. On map tiles no model had seen, we find 94.1% of the true pairs at 95% precision, today 88.7%: +5.40 points (+4.20 to +7.36). Average precision: +0.65 points (+0.53 to +0.83).

**Most of that gain needs no language model.** Comparing addresses, brands and rival candidates with simple rules brings 90% of the gain in recall. The judge adds +0.55 points (+0.38 to +0.79) on top: small, but above zero.

**Rooms: no.** The room judge proves far more joins by photos (1,093 against 202 today), but the share of joins that photos or sizes contradict is 8.6% against 7.3%, and our rule allows no rise. The range of that difference (-2.00 to +4.37 points) includes zero, so this is "not proven", not "proven worse".

**TBO's own list: no automatic change.** At today's bar for joining without a person the judge adds nothing, 256 pairs stay 256. At the lower 95% bar it finds 224 more pairs likely. The AI judges had seen 7 of these and support all 7. That is few, so these pairs stay two hotels and are only listed.

**In Canon since 20 Dec 2026, hotels only** (`canon/pair_llm.py`, `scripts/build/tbo_hotels.py`), in the demo app's live run (`scripts/build/world_second_look.py`) and on the website's map of Dubai (`web/build_site_data.py`). On TBO's list every veto and address rule stays on top, in the other two the vetoes on names. Rooms are unchanged.

**Correction, 20 Dec:** this page first said 244 pairs. Canon's rules had not been asked about pairs that today's model scores below 0.5. Now they are: 16 of the 244 are forbidden by a rule and 4 are already one hotel through another code.

**In one sentence:** "For the 23% of pairs our fast model is unsure about, we trained our own small open model. It reads 1,511 pairs a second on a laptop, costs about 12 cents per million pairs on a rented card, and together with better address checks it lifts the true matches we find from 89% to 94% at the same precision."

## What we tried

- **As downloaded:** Qwen3-Reranker 4B and 0.6B, bge-reranker-v2-m3. On hotels none beats today's model. On rooms bge and the 0.6B stay far behind it: average precision 0.58 and 0.52 on the threshold hotels, today's model 0.87.
- **Trained on open hotel data:** our old recipe (xlm-roberta-base), bge, mmBERT small and base, and the 4B with LoRA. On the development tiles the 4B was best by a little. mmBERT-small, taught by it, was level with it at 1/29 of the size.
- **Trained on TBO rooms, on this laptop only:** bge, Qwen 0.6B and 4B, mmBERT small and base. In a short trial on one part of the hotels the small ones were as good as the 4B.
- **A finding on the way:** only 601 of the 53,100 room labels in use are pairs that Canon's rules allow to be joined at all. Labels on the pairs that matter help more than any language model did.

## Hotels, test tiles

108,462 labelled pairs in 173 map tiles that no model was trained or tuned on; 27,803 of them are uncertain. Truth: phones and websites, which no model reads. The range is a 95% bootstrap over whole map tiles.

| Version | Average precision | Change against today, points | Recall at 95% precision | Change against today, points | Precision reached | Average precision, uncertain pairs only |
|---|---:|---:|---:|---:|---:|---:|
| today's model | 0.9743 | - | 88.7% | - | 95.0% | 0.9254 |
| today's features, fitted once more | 0.9744 | +0.00 (-0.02 to +0.02) | 88.1% | -0.56 (-0.77 to -0.36) | 95.1% | 0.9268 |
| cheap control: address, brand and kind compared by simple rules | 0.9768 | +0.24 (+0.18 to +0.35) | 91.0% | +2.26 (+1.49 to +3.51) | 95.0% | 0.9371 |
| cheap control, plus how strong the rival candidates are | 0.9794 | +0.51 (+0.43 to +0.64) | 93.5% | +4.85 (+3.78 to +6.59) | 95.0% | 0.9476 |
| large judge (Qwen3-Reranker-4B) | 0.9786 | +0.43 (+0.32 to +0.59) | 92.2% | +3.47 (+2.37 to +5.19) | 95.1% | 0.9454 |
| large judge + cheap control | 0.9809 | +0.66 (+0.54 to +0.85) | 94.3% | +5.61 (+4.38 to +7.60) | 95.0% | 0.9553 |
| small judge (mmBERT-small, taught by the large one) | 0.9785 | +0.41 (+0.32 to +0.57) | 91.9% | +3.22 (+2.13 to +4.98) | 95.1% | 0.9442 |
| **small judge + cheap control** | 0.9808 | +0.65 (+0.53 to +0.83) | 94.1% | +5.40 (+4.20 to +7.36) | 95.1% | 0.9543 |

The same versions against the control without a language model (cheap: fields and rivals):

| Version | Average precision, points | Recall at 95% precision, points |
|---|---:|---:|
| large judge (Qwen3-Reranker-4B) | -0.08 (-0.14 to -0.01) | -1.38 (-1.79 to -1.08) |
| large judge + cheap control | +0.15 (+0.11 to +0.21) | +0.76 (+0.54 to +1.05) |
| small judge (mmBERT-small, taught by the large one) | -0.10 (-0.14 to -0.04) | -1.63 (-2.00 to -1.35) |
| **small judge + cheap control** | +0.14 (+0.10 to +0.19) | +0.55 (+0.38 to +0.79) |

**Where the two versions disagree, who is right?** 200 such pairs from the test tiles, judged by an AI model from the text and the distance, without knowing who had decided what. These are AI labels, not human ones.

| Pairs | In the test tiles | Judged | Same hotel, of those it could decide | 95% range | Same by phone and website |
|---|---:|---:|---:|---:|---:|
| only the judge joins | 2,368 | 100 | 97% | 91% to 99% | 87% |
| only today's model joins | 439 | 100 | 78% | 68% to 86% | 34% |

The phone and website labels are often wrong where the models disagree, because one hotel can have two phone numbers. So the gain above is more likely too small than too large.

## Rooms, whole hotels

3,068 TBO hotels, each grouped by models that never saw it (910 of them are the test hotels; 247 listed twice are left out). A join is two differently worded names put into one room. No model reads photos or sizes; they check the result. Photos are the stronger proof: rooms known to be different still state the same size in 32% of the cases.

| Version | Joins proved by photos | Confirmed by photos or size | Contradicted | Contradicted share | Sizes far apart, of joins with two sizes |
|---|---:|---:|---:|---:|---:|
| today's room model | 202 | 344 | 27 | 7.3% | 24 of 291 (8.2%) |
| cheap control: today's room model, trained on the decisions it really makes | 697 | 1,095 | 92 | 7.8% | 79 of 719 (11.0%) |
| the same, matches proved by photos only | 831 | 1,201 | 120 | 9.1% | 102 of 729 (14.0%) |
| **room judge** (mmBERT-small) on top of it | 1,093 | 1,843 | 174 | 8.6% | 151 of 1,266 (11.9%) |

Differences with 95% ranges (bootstrap over whole hotels):

| Version | Compared with | Proved by photos | Contradicted share, points | Better by our rule |
|---|---|---:|---:|---|
| cheap control: today's room model, trained on the decisions it really makes | today's room model | +495 (+410 to +583) | +0.47 (-3.25 to +3.45) | no |
| the same, matches proved by photos only | today's room model | +629 (+537 to +724) | +1.80 (-1.91 to +4.82) | no |
| **room judge** (mmBERT-small) on top of it | today's room model | +891 (+770 to +1,013) | +1.35 (-2.00 to +4.37) | no |
| **room judge** (mmBERT-small) on top of it | cheap control: today's room model, trained on the decisions it really makes | +396 (+318 to +483) | +0.88 (-0.91 to +2.93) | no |
| **room judge** (mmBERT-small) on top of it | the same, matches proved by photos only | +262 (+199 to +329) | -0.45 (-2.71 to +2.12) | no |

The AI judges' second set of answers, opened once at the end, with a stricter stopping point for the room judge that we had written down before:

| Version | Joins they support | Joins they reject | Apart, but they would join |
|---|---:|---:|---:|
| today's room model, stop 0.7 | 149 | 19 | 36 |
| cheap control: today's room model, trained on the decisions it really makes, stop 0.9 | 107 | 13 | 78 |
| **room judge** (mmBERT-small) on top of it, stop 0.8 | 117 | 11 | 68 |

Those pairs were drawn from today's Canon, which favours today's joins. Support is about the same for all three. It does not change the "no".

## TBO's own hotel list

7,622 of 26,629 pairs are uncertain; 6,807 of them are not already settled by a veto, an address check or the chain rule. Joined today: 256. Phones count only when at most two hotels share them, and they are a weak truth here: they speak against half of today's joins too, which the AI judges support without exception. The AI judges' answers are not human labels.

| At the 95% bar | New joins | Phones agree / differ | AI judges support / reject, all joins they saw (today 141 / 0) |
|---|---:|---:|---:|
| cheap control: address, brand and kind compared by simple rules | 309 | 14 / 34 | 151 / 3 |
| cheap control, plus how strong the rival candidates are | 415 | 15 / 32 | 153 / 7 |
| small judge (mmBERT-small, taught by the large one) | 244 | 18 / 31 | 151 / 0 |
| **small judge + cheap control** | 434 | 14 / 23 | 150 / 4 |
| large judge (Qwen3-Reranker-4B) | 295 | 17 / 36 | 152 / 2 |
| today's model with a lower bar, as many joins as the small judge | 244 | 9 / 32 | 148 / 3 |

This table was made before the correction above. With every rule asked, the small judge's 244 become 224; the other rows would shrink too and were not counted again.

## Cost

Share of candidate pairs that reach the judge in the world run: 22.7% (1,392,230 of 6,145,228).

| Judge and machine | Parameters, million | Pairs per second | Hours per million pairs |
|---|---:|---:|---:|
| small judge (mmBERT-small), laptop GPU | 141 | 1,511 | 0.18 |
| small judge (mmBERT-small), laptop CPU | 141 | 40 | 6.87 |
| large judge (Qwen3-Reranker-4B, 4 bit), laptop GPU | 4,055 | 20 | 13.88 |
| cheap control, no language model, laptop CPU | 0 | 13,056 | 0.02 |

On one Kaggle T4, and what that costs on a rented one ($0.526 an hour for the whole machine, AWS g4dn.xlarge on demand, 20 Dec 2026):

| Judge | Pairs per second on one T4 | US dollars per million pairs read | US dollars for the uncertain pairs of the world run |
|---|---:|---:|---:|
| judge_4b (Qwen/Qwen3-Reranker-4B) | 22 | 6.51 | 9.06 |
| judge_bge (BAAI/bge-reranker-v2-m3) | 366 | 0.40 | 0.56 |
| student_small (jhu-clsp/mmBERT-small) | 1,204 | 0.12 | 0.17 |

All of them run on machines we control. No paid API and no token price is involved, and no search waits for them.

Licences: mmBERT-small MIT, Qwen3-Reranker and bge-reranker-v2-m3 Apache-2.0. Training data for the hotel judge: Overture (CDLA-Permissive-2.0) and OpenStreetMap (ODbL). No Foursquare data was used.

## Ten typical mistakes

Public data. Taken at fixed ranks among the most confident mistakes, not picked by hand.

**Joined, but phone or website differ** (1,527 in all)

| First record | Second record | Pins apart | Today | With the judge |
|---|---|---:|---:|---:|
| Rodeway Inn & Suites Omak - Okanogan [Choice Hotels] / motel / 122 N Main St, 98841 Omak, US | Rodeway Inn & Suites / motel / Main Street North 122, 98841 Omak | 30 m | 0.96 | 0.96 |
| Timhotel Odessa Montparnasse / hotel / 8 Rue d'Odessa, 75014 Paris, FR | Timhotel / hotel / Rue d'Odessa 8, Paris | 10 m | 0.60 | 0.93 |
| Country Inn and Suites by Radisson / hotel / 5997 E Valley Center Rd, 59715 Bozeman, US | Country Inn & Suites / hotel / East Valley Center Road 5997, 59715 Bozeman | 10 m | 0.92 | 0.90 |
| Pelion Esties / 25ης Μαρτίου 44, 370 10 Μηλιές, GR | Pelion-Villas / chalet / 25ης Μαρτίου 44, 37010 Καλά Νερά | 10 m | 0.77 | 0.85 |
| Mountain View Hotel Karaoglanoglu / hotel / Orhan Dural Stadyumum Yani, Karaoglanoglu, Girne, Turkey, 99320 Karaoğlanoğlu, CY | Mountain View Hotel / hotel / Mete Adanir Stadyumu | 20 m | 0.89 | 0.78 |

**Kept apart, but phone or website agree** (1,585 in all)

| First record | Second record | Pins apart | Today | With the judge |
|---|---|---:|---:|---:|
| Icelandair Hotel Akureyri / hotel / Þingvallastræti 23, 600 Akureyrarbær, IS | Berjaya Akureyri Hotel [Iceland Hotel Collection by Berjaya] / hotel / Þingvallastræti 21, 600 Akureyri | 20 m | 0.12 | 0.10 |
| Casa rural cal Rei / holiday rental home / Carrer Travessera, 16, 25726 Lles de Cerdanya, ES | Cal Rei - Turisme Rural / chalet / Carrer la Travessera 16, 25726 Lles de Cerdanya | 10 m | 0.34 | 0.21 |
| Hotel Argo / hotel / 85700 Κάρπαθος, GR | Cavo Marelia / hotel | 10 m | 0.42 | 0.36 |
| カオサン東京オリガミ / hostel / 浅草3-4-12, 111-0032 Taitō, JP | Khaosan Tokyo Origami / hostel / 12, 111-0032 台東区 | 10 m | 0.15 | 0.48 |
| Αγγέλων Καταφύγιο / resort / Ασπραγγέλους, 44007 Ioánnina, GR | Αγγέλων Καταφύγιο / hotel | 2.3 km | 0.72 | 0.58 |
