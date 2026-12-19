# Heavier judge: rules of the test, written before any training

Written 20 Dec 2026, before the first judge was trained or scored. Changes after this point are listed at the end with the reason.

## Hotels

**Pairs.** The labelled pairs of `scripts/train/scale_benchmark.py`, rebuilt by `kaggle/pair_llm/export.py` from the same two open files. Check: today's model gives
average precision 0.97434 on 108,462 test pairs, the figure in `scale.json`. Labels come from phones and websites. Those fields are not exported, and web addresses and
phone numbers are removed from names and addresses, so no model can read them.

**Split** by 5-degree map tiles, unchanged (60 / 15 / 25). The train part is divided once more by tile, so that nothing is tuned on threshold or test tiles:

| Use | Tiles | Pairs |
|---|---:|---:|
| train the judge: train tiles, groups 0 to 3 | 309 | 258,819 |
| development: compare recipes, fit the stacker (train tiles, group 4) | 79 | 55,755 |
| thresholds only | 115 | 59,913 |
| test, opened once per final candidate | 173 | 108,462 |

On train tiles today's score is out of fold: five copies of today's model, each fitted without the tile group it scores.

**The uncertain band** is 0.05 <= p < 0.9872. The upper end is today's bar for joining without a person. Below 0.05 lie 1.2 % of the true pairs of the train tiles and 73 % of all
candidate pairs. The band holds 1,392,230 of the 6,145,228 candidate pairs of the world run, 22.7 %. The judge reads only these; every other pair keeps today's score.

**Final score of a candidate.** A small stacker (LightGBM, the same settings for every candidate) reads today's score, today's features and the judge's score. It is fitted on the development
pairs inside the band. Outside the band today's score stands.

**Controls.** The same stacker without a judge, and with cheap extras that need no language model: address, postcode, brand and kind of place compared by simple string functions, and how strong
the rival candidates of both records are. Today's model reads none of these. Without this control, a gain could come from the address field and be credited to the language model.

**Metrics**, against today's model on the same pairs:
1. average precision over all labelled pairs;
2. recall at the lowest threshold that keeps 95 % precision on the threshold tiles, with the precision reached on the test tiles next to it;
3. as a check on 2, recall where the test curve itself crosses 95 % precision;
4. inside the band: average precision and area under the ROC curve.

**"Better" means:** 1 and 2 both rise on the test tiles, and the 95 % range of both differences stays above zero (2,000 bootstrap draws of whole map tiles, the same draws for both models). If 2 rises while the
precision reached is more than 0.5 points below today's, 3 must rise as well, with its range above zero.
**"The language model is worth its cost" means:** the same comparison against the cheap control, not only against today's model.

**At most two final candidates** open the test part: the large judge and the small one distilled from it. The cheap control is opened with them.

**99 % precision is reported, not judged:** 138 of the 142 "errors" of today's model there have the same words in both names.

## Hotels of TBO

No training. Runs on the laptop only. Every veto, every rule of `canon/address.py` and the join bar stay active on top of the judge. Reported: how many of the 2,522 pairs with p >= 0.3 the judge would join in addition, and
- how often phone numbers agree or differ on those pairs (phones that few hotels share);
- the first set of AI-judge answers while developing, the second set once at the very end. These are AI labels, not human ones, and they are never trained on.

## Rooms

Written before the first room model is trained; see the section added below.

## Changes

None so far.
