# Market impact: hand-over

Written 21 Dec 2026, for the team, while the laptop was off.

**Update, 22 Dec 2026.** At the team's request the deck was redesigned and the market work put into it: slides 8 and 9 are new, slides 1 and 10 changed, and `CLAIMS.md` has rows M1 to M7. The work was then pushed to `main` as a fast-forward, as asked. Section 4.0 lists what changed. The rest of this page is as written on 21 Dec, except that $4.37 is corrected to $4.36 (the file says 4.3646).

**Branch:** `market-impact`.
- The brief asked for `market-impact` if a name could be chosen. This session could push only to the branch above, so all work is there.
- On 21 Dec nothing was pushed to `main`. On 22 Dec the team asked for the updated deck on `main`, and the branch was pushed there as a fast-forward. Nothing was force-pushed, and no pull request was opened.
- On 21 Dec the deck (`submission/round2/Canon_Round2.*`, `tools/build_deck.js`) and `submission/round2/CLAIMS.md` were **not edited**, and the proposed lines went into section 4. On 22 Dec they were applied (section 4.0).

**Before you merge:**
- All 130 tests pass: the 111 that were there, plus 19 new.
- Every commit on the branch carries the team's name, read from `main`'s last commit, and no tool line. Check with `git log main..HEAD --format='%an%n%B'`.

## 1. What was built

| # | Piece | Files | Tests | Result file | Status |
|---|---|---|---|---|---|
| 1 | Market page: what TBO needs, what the vendors publish, where Canon differs, where it is weaker, positioning, business case, sources | `docs/market.md` | — | — | done |
| 2 | Hotel IDs that survive a rebuild (carried over, redirects for merges, never reissued) | `canon/stable_ids.py`, `scripts/train/stable_ids_churn.py` | `tests/test_stable_ids.py` (10) | `reports/models/stable_ids.json` | measured on real Dubai open records with simulated refresh changes |
| 3 | Crosswalk against a vendor's table, settled by fixed rules (no queue) | `canon/crosswalk.py`, `scripts/train/crosswalk_shadow.py` | `tests/test_crosswalk.py` (6) | `reports/models/crosswalk.json` | run on two **synthetic** vendor tables |
| 4 | The shadow check as a command for the team's machine: TBO IDs carried over each refresh, plus the vendor's export if given; counts-only report | `scripts/build/shadow_check.py` | `tests/test_shadow_check.py` (2) | `reports/models/shadow_check.json` (written when run on the laptop) | built, tested on invented files, **not run on TBO data** (it is not on this machine) |
| 5 | Business-impact file: every figure with its inputs, arithmetic and kind | `scripts/train/market_impact.py` | — | `reports/models/market_impact.json` | done |
| 6 | Kaggle kernel: ID churn between two real Overture releases at world size | `kaggle/stable_ids/`, `scripts/train/stable_ids_releases.py` | `tests/test_stable_ids_releases.py` (1) | `metrics_stable_ids_releases.json` (kernel output) | **ready, not run**: api.kaggle.com is blocked here (section 5) |

**Small changes to existing code (defaults unchanged):**
- `scripts/download/global_lodging.py` takes `--release` and `--out`.
- `canon/crosswalk.read_vendor` also takes a DataFrame.

## 2. Every number, with its source file

**Kinds:**
- **M**: measured on real data;
- **S**: simulated (suppliers or changes) or on synthetic tables;
- **E**: estimate, a measured number times a price or rate that is not ours;
- **L**: a vendor's list price;
- **X**: an outside fact (URL in `docs/market.md`, Sources; all read 21 Dec 2026 through search excerpts).

### 2.1 Existing results the market page uses (unchanged)

| Number | Value | File → key | Kind |
|---|---|---|---|
| World records, time, threads | 3,876,097 in 133.8 s on 4 CPU threads, no GPU | `scale.json` → `records.total`, `speed[...]` | M |
| Recall at 95 % precision | 88.7 % first model; 94.1 % with the second look | `scale.json` → `quality.ours.at_95`; `pair_llm.json` → `results["student_small, with cheap"]` | M |
| Recall at 99 % precision | 45.1 % first model; fuzzy ratio 45.6 %; 48.5 % with the second look | `scale.json` → `quality.*.at_99`; `pair_llm.json` | M |
| TBO codes → hotels | 10,938 → 10,694, 244 extra | `tbo_hotels.json` → `by_threshold.at_99` | M |
| Joined pairs with same / different phone | 61 / 58 of 256 | `tbo_hotels.json` → `by_threshold.at_99.phone_agrees`, `.phone_differs`, `.tbo_pairs_accepted` | M |
| Duplicate groups also matched in open data | 89 of 227 | `tbo_hotels.json` → `by_threshold.at_99.duplicate_groups_also_matched_outside` | M |
| TBO Dubai search | 3,029 offers → 634 cards, 1,220 room blocks, 2,192 lines; 9.9 ms median, 16.4 ms p99; 104.7 searches/s/core | `serve.json` → `real_search` | M |
| Room verdicts | 226,000 names, 6,596 hotels; groups: facts 20,052, photos 174, sizes 119, two sizes 596, names only 2,051, single 23,467; 4 split | `room_evidence.json` | M |
| A new supplier against the index | 100,000 codes in 4.57 s | `scale.json` → `incremental` | M |
| Second look speed | 1,204 pairs/s on a T4; 40.4 pairs/s on the laptop CPU | `pair_llm.md` Cost; `pair_llm_speed.json` | M |

### 2.2 New: stable IDs (`reports/models/stable_ids.json`)

Share of codes in both builds whose hotel ID changed. Mean of 5 seeds, range in brackets.

| Second build | Carried over | Union-find root (before this branch) | Smallest code | Codes in hotels whose codes changed | Kind |
|---|---|---|---|---|---|
| Same records, another order | 0 % | 99.96 % (99.92–100) | 0 % | 0 % | M |
| Refresh 1 % | 0.26 % (0.24–0.32) | 80.4 % (71.8–89.8) | 0.70 % | 1.93 % | S |
| Refresh 5 % | 0.68 % (0.63–0.79) | 93.8 % (87.7–97.4) | 2.80 % | 7.29 % | S |
| Refresh 10 % | 1.02 % (0.69–1.17) | 95.95 % (93.3–98.6) | 5.25 % | 13.46 % | S |
| Model retrained (bootstrap) | 1.12 % (0.89–1.29) | 4.66 % | 1.25 % | 2.69 % | S |

**Other stable-ID numbers:**
- Old IDs now naming another hotel: 0 with carried IDs in every scenario. With union-find roots: 3,006.6 of 3,893 when the order changes, and 2,843 after a 5 % refresh. Keys: `scenarios[...][scheme].old_ids_now_naming_another_hotel`. **M / S**.
- Unchanged hotels keeping their ID: 100 % carried, against 0.03 % with roots when the order changes. Key: `.unchanged_hotels_kept`. **M**.
- Stand-in model: reproduces Canon's joins on all 14,407 candidate pairs, both ways. Key: `stand_in`. **M**.
- World size, synthetic labels (3,876,097 codes, 3,661,008 hotels, this 4-vCPU container), key `world_size_timing`. **S**:
  - first IDs 30.3 s;
  - carry-over after a 5 % refresh 35.6 s;
  - 2.8 GB of memory;
  - events: kept 3,302,678; kept with records changed 152,397; gone 173,208; new 96,873; merged 32,725; split 34.

### 2.3 New: crosswalk (`reports/models/crosswalk.json`), all on synthetic vendor tables

| Number | Value | Key | Kind |
|---|---|---|---|
| Vendor A: planted wrong joins a rule forbids, split on the page | 40 of 40 (41 codes; unit 31, number 6, serviced 3, no name 1) | `vendor_a_planted_errors.recovered`, `.served.rules_that_split` | S |
| Vendor A: planted wrong joins with no rule, left as the vendor has them | 20 of 20 | `.recovered.wrong_joins_without_a_rule_left_as_the_vendor_has_them` | S |
| Vendor A: planted missed joins listed as "Canon joins not applied" | 40 of 40 | `.recovered.missed_joins_listed_as_canon_joins_not_applied` | S |
| Vendor A: unmapped codes | 103; 45 had mapped siblings, all 45 placed with them; 58 alone on a Canon card | `.recovered` | S |
| Vendor A: Canon's pairwise precision / recall against it | 0.969 / 0.937 | `.pairs` | S |
| Vendor A: properties reproduced exactly | 3,675 of 3,815 | `.properties` | S |
| Vendor A: cards served / vendor alone / Canon alone | 3,964 / 3,969 / 3,944 | `.served` | S |
| Vendor B (equal name within 200 m): precision / recall against it | 0.535 / 0.997 | `vendor_b_same_name_within_200m.pairs` | S |
| Vendor B: Canon joins not applied / pairs only Canon joins | 496 / 920 | `.served`, `.pairs` | S |
| Vendor B: cards served / vendor alone | 4,469 / 4,467 | `.served` | S |

### 2.4 New: business impact (`reports/models/market_impact.json` → `figures`)

| Figure (key) | Value | Arithmetic | Kind |
|---|---|---|---|
| `search_offers_to_rate_plan_lines` | 27.6 % fewer lines | 1 − 2,192 ÷ 3,029 | M |
| `search_offers_per_room_block`, `search_room_blocks_per_card` | 2.48; 1.92 | 3,029 ÷ 1,220; 1,220 ÷ 634 | M |
| `search_duplicate_cards_removed` | 2 | 636 − 634 | M |
| `simulated_{5,20,70}_suppliers_cards_removed` | 55.4 % / 87.9 % / 96.5 % | 1 − cards ÷ hotel answers | S |
| `simulated_{5,20,70}_suppliers_lines` | 49.8 % / 76.6 % / 90.3 % | 1 − lines ÷ offers | S |
| `simulated_typical_search_cards_removed` | 53.2 % | 1 − 936 ÷ 2,000 | S |
| `catalogue_extra_codes_share_at_99` / `_at_95` | 2.23 % / 5.81 % | 244 ÷ 10,938; 636 ÷ 10,938 | M |
| `room_names_per_room_group`, `room_groups_per_hotel`, `room_names_per_hotel` | 4.86; 7.04; 34.3 | 226,000 ÷ 46,459; 46,459 ÷ 6,596; 226,000 ÷ 6,596 | M |
| `world_rebuild_first_model_usd` | $0.0094 | 133.8 s ÷ 3,600 × $0.252/h (AWS r6i.xlarge on demand) | E |
| `world_second_look_usd`, `_hours_one_t4` | $0.17; 0.32 h | 1,392,230 ÷ 1,204 pairs/s; $0.526/h | E |
| `world_second_look_hours_laptop_cpu`, `_share_of_a_cycle` | 9.6 h; 2.7 % of 15 days | 1,392,230 ÷ 40.4 ÷ 3,600; ÷ 360 h | E |
| `refresh_cycles_per_year` | 24.33 | 365 ÷ 15 | E |
| `full_rebuild_compute_usd_per_year` | $4.36 | 24.33 × ($0.0094 + $0.17); people, storage and transfer not in it | E |
| `incremental_100k_new_codes_seconds` | 4.57 s | from `scale.json` | M |
| `search_merge_usd_per_million_searches` | $0.167 | 10⁶ ÷ 104.7 ÷ 3,600 × $0.252 ÷ 4 | E |
| `vendor_list_price_hotel_and_room_mapping_usd_per_year` | $13,176 | 12 × ($499 + $599), before the traffic fee; **not TBO's price** | L |
| `not_computed` | revenue, conversion, bookings, TBO's vendor fee, agent time saved, people | — | — |

### 2.5 Outside facts used most (full list with URLs: `docs/market.md`, Sources)

- **TBO:** renewed with Vervotech, May 2026, terms not disclosed [T1].
- **Vervotech accuracy:** 99.998 % (hub), 99.999 % (home page), 99.99 % (older brochure); 98 % coverage; 400+ suppliers; models trained on 3M+ properties with a content operations team [V1–V5].
- **Vervotech prices:** $499 a month hotel, $599 a month room, $199 a month traffic fee plus $1 per 10 calls [V15]. A blog says $399 a month with "no per-call or per-update fees" [V14]. Room mapping is also offered as a one-time licence of $7,200–36,000 [V17].
- **Vervotech room mapping:** board basis and refundability as evidence; a MatchScore [V6–V8].
- **Vervotech IDs:** stable IDs with updated and deleted feeds [V10–V13].
- **GIATA:** 200M+ supplier codes; `movedTo` for moved properties; 99.99962 %; no public price [G1–G5].

## 3. Measured, simulated, designed

- **Measured on real data.** Every number in 2.1. The "same records, another order" row of 2.2, which uses the real Dubai records and Canon's own grouping.
- **Simulated.**
  - The refresh and retraining rows of 2.2: real records, simulated changes, a stand-in model.
  - The world-size ID timing, which uses synthetic labels.
  - Everything in 2.3: synthetic vendor tables.
  - The multi-supplier rows of 2.4.
- **Estimates.** All dollar and hour figures in 2.4 except the list price. Each shows its price and source.
- **Built but not yet run on the real thing:**
  - the shadow check on TBO's list and on a real vendor export (`scripts/build/shadow_check.py`);
  - the release-to-release churn kernel (`kaggle/stable_ids/`).
- **Designed, not built:**
  - the address rules of `canon/address.py` inside the shadow check (only the name rule is wired in);
  - writing carried IDs from `scripts/build/tbo_hotels.py` itself (today `shadow_check.py` carries them over after it);
  - Canon's room dictionary under each vendor property (`compare(rooms=...)` exists, but no per-hotel room table is passed in).

## 4. Deck and ledger lines

### 4.0 What was applied on 22 Dec 2026

- **The look.** White ground; near-black ink with one orange for the number that matters; section heads in sentence case on a hairline; headlines as sentences, broken by hand. The generator now measures text 8 % wider than Arial, so the PDF's stand-in font (below) fits too.
- **Slide 1.** The cover carries a map of Dubai's open lodging records, the website's own data (`tools/dubai_map.py` → `figures/dubai_records.png`, counts in `data/dubai_map.json`). Orange marks the 2,141 of 5,187 records that Canon joins into 847 hotels. No TBO data is on it.
- **Slide 8, new: the business case.** Left, measured: TBO's Dubai answer folds from 3,029 offers to 2,192 rate-plan lines (27.6 % fewer), 1,220 room blocks and 634 cards; cards removed with 5, 20 and 70 simulated suppliers (hatched); TBO's list, 10,938 codes → 10,694 hotels. Right, estimates: a compute bill of $0.0094 + $0.17 per refresh × 24.33 refreshes = $4.36 a year; the second look on a laptop CPU, 9.6 h; the formula from `docs/market.md` 6.4 that TBO can price with its own numbers; the language model's $0.12 against its teacher's $6.51.
- **Slide 9, new: why TBO keeps its vendor.** The vendors' public claims beside Canon's measurements (accuracy, reach, rooms, IDs), with the conclusion that Canon checks the vendor rather than replacing it; the stable-ID chart (93.8 % → 0.68 %, hatched); the shadow check drawn as it runs, its six fixed rules and its synthetic results (40 of 40, 20 of 20, 40 of 40, hatched); then the designed city-by-city switch. Section 4.4's answer is in its speaker notes.
- **The old slide 9 (switch-on in five steps, the app screenshot) is gone.** Its steps live on slide 3 (offline build, two tables) and slide 9 (shadow check, city by city). The app is shown in the video, and the cover and README say how to run it.
- **Slide 10.** Section 4.3's lines, plus the shadow check in the Simulated column.
- **Ledger.** `CLAIMS.md` has rows M1 to M5 as proposed in 4.5 (M4 at $4.36), M6 (lines an agent reads) and M7 (the vendors' own claims), and the "Don't say" changes below.
- **Video script.** Slide 8's line adds the fold and the $4.36; slide 9's line is the vendor answer. About 4 min 25 s now.
- **Checks.** `tools/check_deck.py` passes: 209 numbers on slides and 176 in the notes match their sources, the PDF's 10 pages show only registered numbers, and the video's 29 numbers are all in the deck.
- **The PDF was rendered without PowerPoint.** This container has no Franklin Gothic, so `Canon_Round2.pdf` and `qa/` were rendered by LibreOffice with Libre Franklin standing in, and `qa_fonts/` with Liberation Sans for Arial. The pptx names Franklin Gothic as before. On the Windows laptop, `scripts/deck/render.ps1` gives PowerPoint's own render; run it before uploading if the fonts matter.
- **Supporting documents.** `tools/build_supporting.py` now takes any Chromium through `CANON_BROWSER` and falls back to the running Python for the tests, so the pack was rebuilt here: the video script, deck check, claims register and test report are current (130 tests pass), and `docs/market.md` is in it as "13 Market and business case". Its PDFs were printed by Chromium with Libre Franklin; rebuilding on the laptop with Edge gives Franklin Gothic again.

The subsections below are the 21 Dec proposals, kept as written. The deck generator reads numbers from the files named in `CLAIMS.md`, so a new number needs a ledger row before it goes on a slide.

### 4.1 Slide 9 ("TBO can switch it on city by city, beside today's system")

Step 4 "Shadow run" (status: designed). Replace its text with:

> Canon's page beside today's, on the same searches, shown to no agent. The vendor's mapping is checked code by code by fixed rules; tested on synthetic vendor tables.

### 4.2 Slide 9 speaker notes: replace the last sentence

The current sentence is: "What we do not claim: Canon does not take Vervotech or GIATA IDs today, and it does not keep stable IDs across runs; both would come with integration." Replace it with:

> Canon now reads a mapping vendor's export by its own column names and settles each disagreement by fixed rules: a join a Canon rule forbids is split, a join Canon cannot judge stays as the vendor has it, and Canon's own extra joins are listed for the vendor, not served. On a synthetic vendor table with planted errors it split 40 of 40 rule-breaking joins and left 20 of 20 rule-free ones as they were. Hotel IDs now carry over between builds: after a simulated 5 % refresh of Dubai's open records, 0.68 % of codes change hotel ID against 93.8 % before, and no old ID names another hotel. What we still do not claim: neither has run on TBO's vendor file or on two real refreshes.

### 4.3 Slide 10 ("What is proven, what is simulated, what comes next")

Add to the **Simulated** column:

> Hotel IDs kept across rebuilds: 0.68 % of codes change ID after a 5 % refresh, against 93.8 % before

Add to **Designed, next**, first item:

> TBO's vendor mapping through the shadow check, every refresh

### 4.4 Answer to "Why not Vervotech?" (speaker notes, video, Q&A)

> TBO keeps Vervotech: TBO renewed with Vervotech in May 2026, and at the strict setting Canon finds about half the true pairs. Canon runs beside it on TBO's own machines. Each refresh it checks every vendor join against fixed rules, places codes the vendor has not mapped yet, and adds room and rate-plan lines at search time: 3,029 offers became 2,192 lines in 9.9 ms for TBO's Dubai answer. There is no per-call fee, and the IDs and models belong to TBO.

If asked about money:

> A full world rebuild every 15-day refresh costs about $4.36 of compute a year at AWS on-demand prices: an estimate, without people. We do not claim a saving, because TBO keeps its vendor. We have no revenue or conversion figure; none is measured.

### 4.5 New `CLAIMS.md` rows to add (proposed)

| # | Claim | Value | File → key | Measured against | Qualifier it needs |
|---|---|---|---|---|---|
| M1 | IDs kept across rebuilds | 0.68 % of codes change ID after a 5 % refresh (0.63 to 0.79), 93.8 % with today's labels; 0 old IDs name another hotel | `stable_ids.json` → `scenarios["refresh 5 %"]` | Real Dubai open records, simulated refresh, stand-in model | **"Simulated refresh"**; not yet two real releases |
| M2 | Same records, another order | 0 % change with carried IDs, 99.96 % with today's labels | `stable_ids.json` → `scenarios["same records, another order"]` | Real Dubai open records | — |
| M3 | Shadow check on a vendor table | 40 of 40 planted rule-breaking joins split; 20 of 20 rule-free ones left as the vendor has them; 40 of 40 missed joins listed | `crosswalk.json` → `vendor_a_planted_errors.recovered` | **Synthetic vendor table** | "Synthetic vendor table; no real vendor file read" |
| M4 | Compute a year | $4.36 for a full rebuild every 15 days | `market_impact.json` → `figures.full_rebuild_compute_usd_per_year` | AWS on-demand prices, read 21 Dec 2026 | "Estimate; people, storage and transfer not included" |
| M5 | Second look without a GPU | 9.6 h on a laptop CPU for the world's uncertain pairs, 2.7 % of a refresh | `market_impact.json` → `figures.world_second_look_hours_laptop_cpu` | Measured pairs per second × pair count | "Estimate from measured speed" |

**In "Don't say", replace** "That Canon takes Vervotech or GIATA IDs (no code does) or keeps stable IDs across runs." **with:**

> That Canon has read a real Vervotech or GIATA file (the crosswalk is tested on synthetic tables only), or that IDs are stable across real refreshes (measured on a simulated refresh).

**Add to "Don't say":**

> Any saving against TBO's vendor fee. TBO's terms are not public, and the positioning keeps the vendor.

## 5. Gates and blocks met, and what to run

**Network.**
- This container allowed only kaggle.com, google.com and package registries.
- These hosts refused a direct fetch: vervotech.com, travelweekly.com.au, travolution.com, traveldailynews.com, breakingtravelnews.com, zawya.com, cxtoday.com, hospitalitynet.org, altexsoft.com, docs.travelgate.com, giata.com, gimmonix.com.
- All outside facts were therefore read through search-engine excerpts. Open each link in `docs/market.md` before quoting it.
- Nothing was routed around, and no network setting was changed.

**Kaggle.**
- The kaggle CLI needs api.kaggle.com, which this container's network refused, so nothing was pushed to Kaggle.
- No Kaggle token was printed, logged or written to any file.
- The kernel folder is ready. On the laptop, from the repository root, build the kernel script first:

```bash
python kaggle/stable_ids/build.py
```

Then push it:

```bash
kaggle kernels push -p kaggle/stable_ids
```

When it has finished, pull its output:

```bash
kaggle kernels output anujchaubey/canon-stable-ids -p kaggle/stable_ids/output
```

**Kernel notes:**
- **Account.** `kernel-metadata.json` uses the same account as `canon-scale`. Load that account's token the way the team's build log says. To run it under the other account, change the `id` in `kernel-metadata.json` and in the output command.
- **What it runs.** The kernel downloads OpenStreetMap once and the two newest Overture releases from Overture's S3 bucket, then runs the world build on each, with no simulated suppliers and no embedding baseline.
- **If the S3 listing fails, or a release is gone:** name the releases with `python kaggle/stable_ids/build.py --releases OLD NEW`, for example `--releases 2026-11-19.0 2026-12-17.0`. Those two names are examples, not checked.
- **Expected run time:** two world builds plus downloads, probably under 2 hours on Kaggle's CPU. This is a guess: the earlier world run took 134 s to match, and training and downloads take longer.
- **Output.** `metrics_stable_ids_releases.json` (counts only) matches `.gitignore`'s `kaggle/*/output/metrics*.json`, so it can be committed. Copy it to `reports/models/stable_ids_releases.json` and add a row M8 to the ledger.

**TBO data.**
- None is on this machine, so the shadow check could not run on TBO's list.
- On the laptop, after `scripts/build/tbo_hotels.py`, run:

```bash
python scripts/build/shadow_check.py
```

- Its first run mints the IDs; each later run carries them over and reports churn.
- If TBO can give its vendor's mapping export, add `--vendor`, `--code-col`, `--id-col`, and `--supplier-col` with `--tbo-is` if the export lists several suppliers (`docs/market.md`, section 8).
- Read `reports/models/shadow_check.json` before committing it. It is meant to hold counts only, and the test checks that no code, name or ID appears in it.

## 6. Decisions made, and why

1. **Positioning: shadow check, then complement, not replace.** TBO renewed with Vervotech in May 2026. The vendors claim 99.99 %+ accuracy over 400+ suppliers, and Canon's recall at the strict setting is 45–48 %. A replacement pitch would lose on that.
2. **Stable IDs are presented as parity, not an advantage.** Vervotech and GIATA publish stable IDs with update and delete feeds. Before this branch Canon's IDs were row positions, which is a gap the evaluator could find.
3. **The crosswalk's rule for joins Canon cannot judge: keep the vendor's join.** The mentor ruled out a review queue, and Canon's recall is the weaker side, so only a named hard rule overrides the vendor. The cost is measured and shown: 20 of 20 rule-free wrong joins stay.
4. **No revenue, conversion, saving or people figure.** None is measured. Section 6.4 of `docs/market.md` gives formulas with TBO's own variables instead.
5. **The vendor's list price is shown for scale, labelled as a list price**, and the page says plainly that it is not a saving.
6. **CLAIMS.md and the deck were left alone on 21 Dec.** The ledger drives the deck generator, and the brief said not to edit the deck. On 22 Dec the team asked for the deck to be updated, and section 4 was applied (4.0).
7. **"Data and models in-house" is worded as the ledger requires.** The page does not say TBO's data never left the laptop; it says two files of 400 pairs went to outside AI models for the blind check.
8. **The branch name** is the one this session could push to (see the top).

## 7. Commits on this branch

| Commit | What |
|---|---|
| 3d12185 | Hotel IDs that survive a rebuild, and a crosswalk to a mapping vendor's table |
| 748e5a7 | Measured ID churn between builds, and a business-impact file from the results |
| 23fb8ae | Crosswalk run: planted joins keep their codes in the synthetic vendor file, so all 40 reach it |
| 853bb13 | Shadow check against a vendor's export on the team's machine, counts only |
| 6822d70 | Market page |
| b90d085 | Kaggle kernel, ready to push: hotel ID churn between two real Overture releases |
| 094fee4 | This hand-over, and the market page's pointers to the kernel |
| (22 Dec) | The deck redesigned, with the market work on slides 8 and 9; ledger rows M1 to M7; $4.36 |
