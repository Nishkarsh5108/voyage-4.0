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

Written 20 Dec 2026, before the first room judge was trained. Everything runs on the laptop, because TBO's data does not leave it.

**What the judge reads:** the hotel's name and the two room names. Not the stated size, the photos or the room description (it repeats the size): those are the evidence.

**What it would have to read:** grouping compares 2,020,501 pairs of room families in TBO's catalogue, and the rules forbid all but 83,295 of them. The judge reads only those.

**Split** by a hash of the hotel code, unchanged: 60 % train, 15 % threshold, 25 % test. The judge is trained three times, each time without a third of the training hotels, as
`room_encoders.py` does. Its score becomes one more feature of today's room model. All rules and vetoes of `canon/roomgroup.py` stay.

**A fair way to check more than 121 groups.**
1. Training hotels count as well, when they are grouped by models that never saw them: the judge and the small model on top are both fitted without the third that is being grouped. Today's
   model is measured in exactly the same way. That gives 5,713 hotels instead of 1,666. The hand-written rules were made on the training hotels; they are the same for both sides.
2. The unit is one join: two differently worded families put into one room. Photos or sizes confirm it, contradict it, or say nothing (`canon/verify.py`, unchanged). A group with five
   wordings gives up to ten such checks instead of one.

**Stopping point:** chosen on the threshold hotels by the rule already used in `room_choose.py`, for each version by itself.

**"Better" means**, on the 5,713 hotels, with 2,000 bootstrap draws of whole hotels:
1. more confirmed joins, and the 95 % range of the difference stays above zero;
2. the contradicted share of the checkable joins is not higher, and the upper end of the 95 % range of the difference is at most 2 points.
The 1,666 test hotels are also shown alone and may not point the other way. Pair average precision is reported but decides nothing: on 16 Dec it was better for a version that was not better on whole hotels.

**AI judges:** the first set of answers while developing, the second once at the end.

## Changes

- 20 Dec, before any judge was trained: the cheap control is fitted on the same training pairs as the judge, then stacked the same way. The first wording would have given it only the development pairs, which would have been unfair to it.
- 20 Dec, 06:25, rooms, while the test hotels were still closed: only 601 of the 53,100 room labels in use are pairs that the rules allow to be joined. `scripts/train/pair_llm_rooms_evidence.py`
  labels 19,785 allowed name pairs with the limits of `canon/verify.py`. Two versions are added for the final comparison: today's features trained on these labels (the control without a language
  model), and the same with the room judge. Because labels and check now use the same kind of evidence, only hotels whose labels a version never saw count, which the cross-fitting already
  ensures. The grid of stopping points got finer (0.75, 0.85, 0.93, 0.97, 0.98 added) for every version. The rule that chooses among them did not change.
- The room judge counts as worth its cost only if it beats that control by the same rule, not only today's model.
- 20 Dec, 06:30, rooms, test hotels still closed: TBO lists some hotels under two codes. Hotels with a copy in another part (`scripts/train/pair_llm_rooms_twins.py`) are left out of the check, for every version.
- 20 Dec, 07:15, rooms, test hotels still closed: an agreeing size is weaker proof than we assumed. Rooms with contradicting class words state the same size in 32 % of the cases and share photos in 15 %
  (`reports/models/pair_llm_rooms_proof.json`, training hotels). So "better" now also asks that the joins **proved by photos** rise, with the range above zero, and the share of joins whose sizes are far
  apart is shown.
- The one room candidate is mmBERT-small trained on the real decisions, on top of today's features, with positives proved by photos. It was chosen on the threshold hotels. Two controls without a
  language model are opened with it: the same labels, and the labels that also accept an agreeing size. The judge is "worth its cost" if it beats the control with the same labels.

- 20 Dec, 07:55, hotels, test tiles still sealed: in a random look at 12 development pairs that the judges join with confidence and the labels call different, all 12 are the same hotel, some of them written in two
  scripts. Two phone numbers for one hotel make a wrong label. The main rule stays as it is, on the labels as they are. One secondary check is added: from the test tiles, 100 random pairs that only the final
  candidate joins and 100 that only today's model joins, each at its own 95 % bar, are mixed, stripped of scores and decisions, and judged from the text and the distance alone by an AI judge. These are AI
  labels of open data, not human ones. The check is reported next to the main result and cannot replace it.

- 20 Dec, 09:25, hotels, test tiles still sealed and the distilled students not yet scored: the two final candidates are fixed as follows. **Large:** the 4B judge stacked with the cheap control. **Small:** one
  mmBERT-small stacked with the cheap control, namely the distilled student if its average precision on the development tiles, stacked the same way, is above that of `small_s11`, which had no teacher (0.98576), and
  `small_s11` otherwise. No average of several models, because on the development tiles three were no better than one. Each candidate without the cheap control, the control itself and today's model are shown with them.

- 20 Dec, 10:15: the students are scored on the development tiles. `student_small` reaches 0.98619 and `small_s11` 0.98576, so the rule above makes `student_small` the small candidate. **The hotel test is opened now,
  once, with `judge_4b` and `student_small`.**

## Room result, opened on 20 Dec, 07:34

The room candidate does **not** pass: joins proved by photos rise from 202 to 1,093, but the contradicted share rises from 7.3 % to 8.6 % (range of the difference -2.0 to +4.4 points), and the rule allows no
rise. Neither control passes either. Anything read from the curve of stopping points after this moment is a lead, not a result.
- Written down now, before the second set of AI-judge answers is opened: the follow-up setting is the same judge with the stricter stopping point 0.8, and the control (labels of real decisions) with 0.9. The second
  set may speak for or against them once, at the very end. It cannot turn the "no" above into a "yes".

## Hotel result, opened on 20 Dec, 10:33

Both candidates **pass**. `student_small` with the cheap control against today's model: average precision +0.65 points (0.53 to 0.83), recall at 95 % precision +5.40 points (4.20 to 7.36), with 95.1 % precision reached
on the test tiles. Against the control without a language model: +0.14 (0.10 to 0.19) and +0.55 (0.38 to 0.79), so by the rule the judge is also worth its cost. The control alone already brings +0.51 and +4.85.

## In use, 20 Dec, and one correction

The hotel part is now in Canon (`canon/pair_llm.py`); from the same judge scores the library gives exactly the results that were tested, on all
108,462 test pairs, and the judge on the laptop, reading each pair once as in the test, decides 6,000 of 6,000 development and threshold pairs as it did on Kaggle. In TBO's own list the judge works alone, without the cheap checks, because
their rival features transferred less well there. Joining still needs today's bar, so no pair was joined or parted by it.

**Correction:** the 244 extra pairs reported for TBO's list were counted before Canon's vetoes and address rules had been asked about pairs that today's model scores below 0.5, because the build never asked about those.
Now every pair the judge would join or propose is put to the rules first: 16 are forbidden, 4 were already one hotel through another code, 224 are left. Of the 10 that the AI judges had seen and supported, 7 are left
(found from the keys alone, the second set of answers was not read again). The test on open data is not touched by this: it compares scores, for every version without rules.

## Added 24 Dec: where TBO's data was read

The sentence above, that TBO's data does not leave the laptop, holds for every model that was trained or run here. The blind check is the exception: its two sets, one file of 400 pairs each, were read by outside AI models (the AI judges).
