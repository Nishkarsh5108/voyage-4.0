# What each part is worth: ablations

Written by `submission/round2/tools/build_supporting.py` from `reports/models/ablation_hotels.json`, `ablation_rooms.json` and `ablation_tbo.json`. One part is taken away at a time. The ablations ran after every decision was made (20 Dec 2026), so nothing was chosen from them. Ranges are 95% bootstraps over whole map tiles (hotels) or hotels (rooms).

## Hotels: open data, test map tiles

Train tiles 314,574 pairs, threshold tiles 59,913, test tiles 108,462. Truth: phones and websites, which no model reads.

| Version | Average precision | Change, points | Recall at 95% precision | Change, points |
|---|---:|---:|---:|---:|
| **full model, in use** | 0.9743 | | 88.7% | |
| without letter triples (tri_*) | 0.9734 | -0.09 (-0.14 to -0.06) | 88.0% | -0.69 (-0.92 to -0.47) |
| without whole words and their local rarity (tok_*) | 0.9728 | -0.15 (-0.22 to -0.11) | 87.3% | -1.35 (-1.62 to -1.11) |
| without unmatched and matched rare words only | 0.9731 | -0.12 (-0.17 to -0.09) | 87.9% | -0.84 (-1.00 to -0.68) |
| without distance (dist_m, log_dist) | 0.9707 | -0.36 (-0.50 to -0.27) | 88.3% | -0.38 (-0.58 to -0.23) |
| without neighbourhood (rank_name, rank_geo, density) | 0.9690 | -0.53 (-0.67 to -0.43) | 84.7% | -3.97 (-4.39 to -3.59) |
| without postcode, numbers, kind of place, pin decimals | 0.9738 | -0.05 (-0.10 to -0.02) | 88.5% | -0.17 (-0.30 to -0.06) |
| without number of words (n_tok_*) | 0.9738 | -0.05 (-0.09 to -0.03) | 88.7% | -0.00 (-0.10 to +0.11) |
| only names (letters and words) | 0.9346 | -3.97 (-4.85 to -3.33) | 65.7% | -23.01 (-25.15 to -21.52) |
| only names and distance | 0.9689 | -0.54 (-0.67 to -0.44) | 84.6% | -4.13 (-4.53 to -3.79) |
| only distance and neighbourhood, no names | 0.9411 | -3.33 (-3.74 to -3.02) | 77.8% | -10.87 (-11.97 to -9.73) |
| logistic regression, same features | 0.9648 | -0.96 (-1.21 to -0.76) | 84.8% | -3.92 (-4.49 to -3.44) |
| trained on 2% of the train tiles (8 tiles) | 0.9663 | -0.81 (-1.11 to -0.60) | 82.8% | -5.85 (-6.26 to -5.32) |
| trained on 10% of the train tiles (39 tiles) | 0.9685 | -0.59 (-0.71 to -0.49) | 86.7% | -2.02 (-2.50 to -1.50) |
| trained on 30% of the train tiles (116 tiles) | 0.9715 | -0.28 (-0.35 to -0.23) | 88.2% | -0.53 (-0.88 to -0.11) |

**Why map tiles:** split at random instead, the same model shows 91.3% at 95% precision (120,738 test pairs): neighbours leak between train and test. That figure is never quoted as a result.

### The second look: where its band starts

Test tiles; recall where the curve crosses 95% precision, so that one bar rule serves every row.

| Band starts at | Pairs read | Average precision | Recall at 95% |
|---|---:|---:|---:|
| from 0.05 | 27,803 | 0.9808 | 94.3% |
| from 0.1 | 24,924 | 0.9803 | 94.2% |
| from 0.2 | 22,266 | 0.9795 | 94.0% |
| from 0.3 | 20,769 | 0.9790 | 93.5% |
| from 0.5 | 18,764 | 0.9782 | 92.3% |
| from 0.75 | 16,538 | 0.9773 | 90.6% |
| from 1.0 | 0 | 0.9743 | 88.8% |

### The vetoes: what they cost

Pairs the model accepts but a veto forbids, and how many of those phones or websites say are one hotel. The vetoes cost a little recall on open data; they stay because a wrong join costs a refund.

| Bar | Veto | Pairs forbidden | Same by phone or website |
|---|---|---:|---:|
| at the 95% bar | no_name | 19 | 89% |
| at the 95% bar | number | 10 | 100% |
| at the 95% bar | serviced | 189 | 94% |
| at the 95% bar | unit | 146 | 90% |
| at the 99% bar | no_name | 6 | 100% |
| at the 99% bar | unit | 1 | 100% |

### Candidates: blocking settings

904,919 records, 4,996 true pairs (4,855 within 1 km).

| Setting | True pairs kept | Kept within 1 km | Pairs per record |
|---|---:|---:|---:|
| in use: 1 km, 5 by name, 2 by distance, same name further away | 96.6% | 98.5% | 1.09 |
| radius 500 m | 95.4% | 97.3% | 0.87 |
| radius 250 m | 94.5% | 96.3% | 0.69 |
| 1 by name | 95.1% | 96.9% | 0.74 |
| 2 by name | 96.3% | 98.2% | 0.88 |
| 10 by name | 96.6% | 98.6% | 1.24 |
| none by distance | 94.5% | 96.4% | 0.68 |
| 10 by distance | 96.9% | 98.8% | 1.65 |
| without same name further away | 95.7% | 98.5% | 1.08 |
| no names: the 7 nearest within 1 km | 93.5% | 96.2% | 2.71 |

## Rooms

Pairs: shared rare photos and stated sizes as truth, held-out hotels. one part taken away at a time; nothing was chosen from this.

| Taken away | Average precision | Change, points |
|---|---:|---:|
| **nothing (in use)** | 0.870 | |
| facts read from the name (type, class, bedrooms, beds, view, guests, features) | 0.745 | -12.51 (-14.75 to -10.25) |
| type, class and bedrooms only | 0.782 | -8.82 (-10.47 to -7.00) |
| bed and view only | 0.849 | -2.15 (-3.05 to -1.32) |
| left-over words | 0.859 | -1.06 (-1.71 to -0.45) |
| all words and letter triples | 0.861 | -0.86 (-1.59 to -0.14) |
| how much the name says (words, generic) | 0.867 | -0.29 (-0.71 to +0.16) |
| the hotel's list (size, share of type and class) | 0.865 | -0.51 (-1.24 to +0.19) |
| every word weighs the same | 0.870 | -0.05 (-0.57 to +0.43) |
| the hotel's own name counts like any word | 0.871 | +0.08 (-0.11 to +0.29) |
| offer text stays in the name | 0.864 | -0.57 (-1.08 to -0.12) |
| misspelt words are not repaired | 0.869 | -0.07 (-0.26 to +0.16) |

Weighing words by rarity and repairing misspellings show no measurable effect on these pairs: say so if asked.

Whole hotels: 3,068 hotels, each grouped by models that never saw it (cross-fitting). A join is contradicted when photos or sizes speak against it.

| Rules | Joins | Proved by photos | Contradicted | Contradicted share | Range |
|---|---:|---:|---:|---:|---|
| all rules (in use) | 2,911 | 202 | 27 | 7.3% | 4.4 to 11.2% |
| no model: only names that state the same facts | 0 | 0 | 0 | 0.0% | 0.0 to 0.0% |
| without the telling facts (triple, terrace, private pool ...) | 4,334 | 206 | 46 | 11.3% | 7.4 to 16.1% |
| without the rule on class words | 3,180 | 208 | 30 | 7.7% | 4.9 to 11.7% |
| without the rule on room type | 3,067 | 200 | 34 | 9.0% | 5.7 to 13.4% |
| without the rules on bedrooms and guests | 3,428 | 223 | 41 | 10.0% | 6.6 to 14.2% |
| no rule at all, model only | 6,121 | 237 | 77 | 15.8% | 11.4 to 20.9% |

## TBO's own list: what each step adds

10,938 TBO codes with a map pin, Dubai and Delhi. The model was trained on open data only.

| Bar | Step | Pairs joined | Hotels | Extra codes | Phone agrees | Phone differs |
|---|---|---:|---:|---:|---:|---:|
| 99% | model alone | 162 | 10,774 | 164 | 67 | 61 |
| 99% | with the name rules | 162 | 10,774 | 164 | 67 | 61 |
| 99% | with the name and address rules | 147 | 10,788 | 150 | 60 | 58 |
| 99% | with the chain rule too (in use) | 256 | 10,694 | 244 | 80 | 140 |
| 95% | model alone | 763 | 10,080 | 858 | 213 | 311 |
| 95% | with the name rules | 558 | 10,296 | 642 | 147 | 265 |
| 95% | with the name and address rules | 487 | 10,361 | 577 | 129 | 255 |
| 95% | with the chain rule too (in use) | 561 | 10,302 | 636 | 139 | 313 |
| | exact name within 200 m, no model | 167 | | 157 | 68 | 64 |

At the strict bar the model alone finds about as many extra codes as equal names do. The name and address rules hold flats, towers and pages apart; the chain rule (one hotel listed again under a chain's prefix) brings the rest. Phones are weak evidence in TBO's list, because many entries carry a call centre's number.
