# Canon and the hotel-mapping market

Why TBO would run Canon when it already pays a mapping vendor, what that is worth, and what was built to make the case measurable.

**How to read this page.**
- Every outside fact carries a source number, listed in [Sources](#sources) with its URL. Every page listed there was opened on 24 Dec 2026, and what this document quotes was found on it.
- Every Canon number names its result file in `reports/models/` and says what kind of number it is:
  - **measured**: from a real run;
  - **simulated**: from simulated suppliers or simulated changes;
  - **estimate**: a measured number times a price or rate that is not ours;
  - **list price**: a vendor's published price, not what TBO pays;
  - **designed**: written down, not built.
- No revenue, conversion or booking figure appears here. None is measured.

## Contents

1. [What TBO needs](#1-what-tbo-needs)
2. [What the vendors offer, from public sources](#2-what-the-vendors-offer-from-public-sources)
3. [Where Canon is measurably different](#3-where-canon-is-measurably-different)
4. [Canon's limits today](#4-canons-limits-today)
5. [Positioning: shadow check first, then complement](#5-positioning-shadow-check-first-then-complement)
6. [Business case](#6-business-case)
7. [Hotel IDs that survive a rebuild](#7-hotel-ids-that-survive-a-rebuild)
8. [The shadow check against a vendor's table](#8-the-shadow-check-against-a-vendors-table)
9. [The business-impact file](#9-the-business-impact-file)
10. [What is still open](#10-what-is-still-open)
11. [Sources](#sources)

## 1. What TBO needs

**From the problem statement** (`ps/Multi Supplier Optimization.pdf`), the hotel part:

> "Identify and consolidate duplicate hotel listings across suppliers, map equivalent room types, enrich property content and images, and enable accurate comparison of bookable options based on price, availability, cancellation policies, payment terms, and supplier reliability."

Its objective ends with "drive higher booking conversion". Nothing here measures conversion.

**From TBO's API guide** (`docs/tbo_api.md`):
- Static data (country, city, hotel codes, hotel details with room lists) is meant to be downloaded and refreshed every 15 days.
- A search takes at most 100 hotel codes per request.
- "Now it is mandatory to implement the de-dupe functionality at your end for the certification process." Every client of TBO's API has to remove duplicates itself.

**What TBO already buys.**
- In May 2026 TBO renewed its hotel-mapping partnership with Vervotech. The financial terms were not disclosed [T1].
- TBO's co-founder Gaurav Bhatnagar is quoted: "Consistency in hotel data is fundamental to how we operate." [T1]
- The report names the reason: mapping "capable of managing multi-language content, regional variations and diverse supplier inputs" [T3].

**So the question is not whether TBO needs mapping: it pays for it.** The question is what a second, in-house view adds, what it costs, and what it does not do. TBO has Vervotech and should keep it. The rest of this page is about what Canon adds beside it.

## 2. What the vendors offer, from public sources

Only what a public source states. Where the sources do not mention something, this page says "the pages read do not say", not that the vendor lacks it.

### Vervotech

| Topic | What the public sources say | Source |
|---|---|---|
| Hotel mapping accuracy | "runs at 99.998% mapping accuracy" (product hub); 99.999% (hotel mapping page, a blog post); 99% (home page). The pages do not say what the figures were measured against | [V1], [V18], [V3], [V2] |
| Coverage | "up to 98% coverage" (blog); 400+ suppliers; models "trained on 3M+ properties" | [V3], [V1] |
| Method | "combines deterministic rules (geocoding, name fuzzy-matching, address resolution) with ML models trained on 3M+ properties and continuously updated by our content operations team" | [V1] |
| Latency | "<500ms p99 for mapping calls" | [V1] |
| Room mapping | Groups the rooms of several providers for one hotel into standard categories, with standardised names, bed types, views and amenities. Room name and provider are required; description, beds, view, board basis and refundability are optional evidence | [V6], [V7] |
| Room confidence | A MatchScore starts at 100 and loses points for penalties; most mapped rates score above 90; the threshold is "up to your product". Rooms without enough signal form their own group. File-based runs return no score | [V8] |
| Room customising | Views and bed types can be merged by the client (for example Sea View and Oceanfront into Ocean View) | [V9] |
| IDs and refresh | A unique Vervotech ID per hotel. Incremental endpoints return mappings updated or deleted since a date. Deleted means a supplier disabled a property, or duplicates were merged, which is called rare. A CSV export carries a `UnicaId` column and `ModifiedOn` | [V10], [V11], [V12], [V13] |
| Delivery | Both offline and API delivery | [V14] |
| Price | See the price block below | [V15], [V16], [V14], [V17], [V18] |
| Public customers | TBO (renewal, May 2026); HotelPlanner (renewal, July 2021, "over 50+ million supplier codes from over 225 leading hotel data suppliers"); Akbar Travels (case study titled "Choosing Vervotech Over In-house Mappings", and room mapping from August 2022); TravClan; Travelxp | [T1], [V19], [V22], [V23], [V24] |

**Price.**
- The pricing hub lists hotel mapping at $499 a month and room mapping at $599 a month [V15].
- It adds a traffic fee of $199 a month plus $1 per 10 API calls [V15].
- It offers package discounts of 20 % at 4 suppliers, 30 % at 10 and 50 % at 30 or more, and a 7-day trial [V15].
- A blog post says the base hotel module starts at $399 a month with "Unlimited sync (no per-call or per-update fees)" [V14].
- The room-mapping page says room mapping "ranges from $7200 to $36000", with a one-time licence fee [V17].
- These pages do not agree with each other. They may describe different plans or different dates. **What TBO pays is not public.**

### GIATA

| Topic | What the public sources say | Source |
|---|---|---|
| Size | "around 1.2 million properties and 124 million booking codes", in an industry overview of March 2023 | [G2] |
| Accuracy | GIATA "claims to have 99.998 percent mapping accuracy", in the same overview; it does not say what the figure was measured against | [G2] |
| IDs and refresh | Property lists keyed by `giataId`; an inactive flag; a moved property carries its new GIATA ID in `movedTo` | [G5] |
| Rooms | Room mapping is described as an "algorithm underpinned by a dictionary" | [G2] |
| Distribution | MultiCodes is offered inside TravelgateX, Qtech, WBE, ANIXE, Juniper and others | [G2] |
| Price | No public price was found | — |

### The range of claims

The same overview puts it in one line: "mapping providers claim to achieve 99.99 to 99.999 percent of mapping accuracy" [G2]. None of the pages describes a test set.

### In-house mapping at large travel companies

- No public engineering write-up on hotel mapping was found from Expedia, Booking.com, Agoda, MakeMyTrip or Trip.com.
- The public build-or-buy material is written by vendors. It lists what in-house needs: a matching engine, a master property and room database, continuous re-matching, accuracy monitoring and human review of ambiguous cases [O4].
- One public buyer story: Akbar Travels moved from in-house mappings to Vervotech [V22]. No public case of the reverse was found. It is one more reason to run Canon beside the vendor, not instead of it.

## 3. Where Canon is measurably different

Each row gives Canon's measured number, its file, and what the vendor sources say on the same point. Where the vendors work the same way, the row says parity.

| Point | Canon, measured | Vendor sources say | Different or parity |
|---|---|---|---|
| **Rooms and rate plans at search time** | TBO's whole Dubai answer: 3,029 offers → 634 hotel cards, 1,220 room blocks, 2,192 rate-plan lines, in 9.9 ms median on one laptop core (16.4 ms slowest 1 %) once its room names have been seen, 257 ms the first time, with no model and no network call (`serve.json` → `real_search`). **measured** | Vervotech's room mapping also reads board basis and refundability as evidence [V7]. The pages read do not say whether offers are folded into rate-plan lines in the client's search path | Different in where it runs: inside TBO's search, as a lookup in memory. Not claimed as more accurate |
| **A verdict on every room group** | 226,000 room names in 6,596 hotels. Every group gets a verdict from fixed evidence rules (`room_evidence.json`): same facts 20,052; photos 174; sizes 119; two sizes 596; names only 2,051; single 23,467; 4 split by a rule. **measured**. Only 1.1 % of names are proved by photos or sizes | Vervotech returns a MatchScore per mapped rate, but none for file-based runs [V8] | Different in kind: Canon names the evidence (photo, size, stated facts, nothing to check); the vendor gives a score. In Canon nothing waits for a person |
| **Hotel joins carry their evidence** | TBO's list at the strict setting: 244 extra codes. 14 pairs above the bar are kept apart by a rule; 108 are joined by the chain rule; of the 256 joined pairs, 61 share a phone number and 58 have different ones; 89 of 227 duplicate groups are also matched in open data (`tbo_hotels.json` → `by_threshold.at_99`). Each pair's evidence is kept with it. **measured** | Rules and models, kept up by a content operations team [V1]. The pages read do not say what reason a client sees per join | Different in that each join's reason sits in TBO's own files |
| **CPU, no per-call fee** | 3.88 M records matched in 133.8 s on 4 CPU threads, no GPU (`scale.json`). The second look on the world's 1.39 M uncertain pairs: 0.32 h on one T4, or 9.6 h on a laptop CPU, which is 2.7 % of a 15-day refresh (`market_impact.json`). **measured** (build), **estimate** (second look at world size) | One pricing page lists $1 per 10 API calls [V15]; another says the base module has no per-call fee [V14] | Different: Canon runs on TBO's machines, so there is nothing to meter. The people who run it are not costed here (section 6) |
| **Data and models in-house** | The models were trained on open data; TBO's catalogue was matched on one laptop; the models are files, and no paid API is called. For the blind check, two files of 400 pairs were read by outside AI models | The vendor's models are trained on 3M+ properties and maintained by its team [V1] | Different: TBO owns the model and can retrain it. The vendor's model has seen far more hotels |
| **Offline build, search-time lookup** | 100,000 new codes matched against the 3.88 M index in 4.57 s (`scale.json` → `incremental`). **measured** | Offline and API delivery [V14]; incremental update endpoints [V10], [V11] | **Parity.** The vendors work this way too |
| **IDs that survive a rebuild** (section 7) | After a simulated 5 % refresh, 0.68 % of codes change hotel ID, and no old ID names another hotel (`stable_ids.json`). **simulated** | Vervotech IDs with updated and deleted feeds [V10], [V11], [V13]; GIATA's `movedTo` [G5] | **Parity.** Canon's first IDs were row positions and did not survive a rebuild |
| **Reads a vendor's table** (section 8) | Compares a vendor export with Canon code by code and settles every disagreement by fixed rules. Tested only on synthetic tables (`crosswalk.json`). **simulated** | — | New: a second opinion on the vendor, not a feature the vendor would sell |

## 4. Canon's limits today

- **Accuracy at the strict setting.**
  - At 99 % precision, the setting Canon joins TBO's list at, the first model finds 45.1 % of true pairs, level with fuzzy ratio (45.6 %). With the second look it finds 48.5 % (`scale.json` → `quality`; `pair_llm.json`).
  - At 95 % precision it finds 88.7 %, and 94.1 % with the second look.
  - Vendors claim 99.99 % or more and up to 98 % coverage [V1], [V3], [G2]. The pages do not describe the test sets, so the numbers cannot be compared directly.
  - The strict setting is a choice: a wrong join costs a refund, and a missed one shows a hotel twice.
- **Truth with errors, and no people.**
  - Canon's hotel truth is phone numbers and websites, which contain errors.
  - The independent checks are AI judges, not people ([results, section 6](../reports/round2_results.md#6-independent-judges)).
  - Of 40 sampled close pairs Canon kept apart, the AI judges call 10 one hotel.
- **One real supplier.**
  - Canon has seen one real supplier stream: TBO staging, Dubai and Delhi. Every other supplier is simulated.
  - Vendors list 400+ suppliers' code systems [V1], and HotelPlanner alone brought 50+ million supplier codes [V19].
- **No content team, by design.**
  - There is no manual review queue, because at millions of hotels nobody could work through one. What no rule catches stays as it is.
  - In the shadow check, 20 of 20 planted wrong joins that no rule forbids are left as the vendor has them (section 8).
  - Vervotech's models are "continuously updated by our content operations team" [V1].
- **Thin room evidence.**
  - Only 1.1 % of room names are proved by photos or sizes.
  - On test hotels, 7.4 % of checkable room merges are contradicted, against a noise floor of 8.6 % (`room_choice.json`).
- **Not in production.**
  - The search merge is measured on one laptop core with one saved search per city, not under TBO's load.
  - `scripts/build/tbo_hotels.py` writes the smallest code as a hotel's label, and `scripts/build/shadow_check.py` carries the IDs over after it.
- **Open-data licences need review.**
  - Overture (CDLA-Permissive-2.0) and OpenStreetMap (ODbL), as credited on the website, need TBO's legal review before production use.
- **People are not costed.**
  - Running Canon needs engineers. This page does not estimate their cost, because nothing here measures it.

## 5. Positioning: shadow check first, then complement

**Canon does not replace TBO's vendor.** It runs as a shadow check first, and grows into a complement where it is measurably different.

**Why not replace.**
- TBO renewed with Vervotech in May 2026 [T1].
- The vendors connect hundreds of suppliers, and Vervotech's models are kept up by a content operations team [V1]. Canon has matched one real supplier so far.
- What TBO pays is not public, so nobody outside can say what a replacement would save.

**Step 1, shadow check (section 8).** Each 15-day refresh, on TBO's own machine, Canon reads the vendor's export and compares it with its own hotels, code by code. Fixed rules settle every disagreement, and nobody works through a queue:

| The two disagree like this | Served on TBO's page | Why |
|---|---|---|
| Both agree | as it is | — |
| Vendor joins two codes, a Canon hard rule says apart (one is a flat, the numbers differ, one is serviced apartments, one has no name) | the codes Canon keeps apart get their own card | a wrong merge sells the wrong hotel |
| Vendor joins, Canon apart, no rule | the vendor's join | the vendor has seen far more suppliers |
| Canon joins two vendor properties | kept apart, counted, and sent to the vendor as a file | precision first, and the vendor can correct its own table |
| A code the vendor has not mapped yet | where its Canon hotel's other codes went, else on its own Canon card | Canon covers the gap until the vendor's next file |
| A code Canon has no record of | the vendor's property | — |

**Step 2, complement.** Canon owns the layer the vendor's hotel ID does not reach in TBO's search path: room blocks and rate-plan lines at search time, with a verdict on each room group. Canon also owns IDs TBO controls, which carry over between refreshes (section 7).

**What would change this.** Two things, both measured on TBO's machine:
- the shadow check's counts on TBO's real vendor export;
- a sample of the rule splits checked offline against the same evidence Canon uses (phones, websites, photos).

If Canon's rule splits are mostly right, the shadow check is worth running by itself. If they are mostly wrong, the rules need work before anything else.

**In short**
> TBO keeps Vervotech. Canon runs beside it on TBO's own machines: it checks every vendor join against fixed rules each refresh, fills codes the vendor has not mapped yet, and adds room and rate-plan lines at search time. It has no per-call fee, and the IDs and models belong to TBO.

## 6. Business case

All figures come from `reports/models/market_impact.json`, which `scripts/train/market_impact.py` computes from the result files. Each figure in that file lists its inputs (file, key, value) and its arithmetic.

### 6.1 What Canon costs to run, per 15-day refresh and per year (estimates)

| Figure | Value | Arithmetic | Kind |
|---|---|---|---|
| World rebuild, first model | $0.0094 | 133.8 s ÷ 3,600 × $0.252 an hour (AWS r6i.xlarge on demand [P1]; the run was on a Kaggle 4-thread CPU and is priced as if it had run on an r6i.xlarge) | estimate |
| Second look on the world's uncertain pairs | $0.17, 0.32 h | 1,392,230 pairs ÷ 1,204 pairs/s on one T4, at $0.526 an hour (`pair_llm.md`, Cost) | estimate |
| The same second look on a laptop CPU, no GPU | 9.6 h, 2.7 % of a refresh | 1,392,230 ÷ 40.4 pairs/s ÷ 3,600; 9.6 h ÷ (15 × 24 h) | estimate |
| Refresh cycles a year | 24.33 | 365 ÷ 15 days (`docs/tbo_api.md`) | estimate |
| Compute for a full rebuild every cycle, a year | $4.36 | 24.33 × ($0.0094 + $0.17) | estimate |
| Search merge per million searches | $0.167 | 1,000,000 ÷ 104.7 searches a second per core ÷ 3,600 × $0.252 ÷ 4 vCPU | estimate |
| A new supplier's 100,000 codes against the index | 4.57 s | `scale.json` → `incremental` | measured |

**Not in these figures:** people, storage, data transfer, room-dictionary builds, and the waiting time for suppliers at search time.

**The point is not that compute is cheap.** The point is that compute is not the cost that decides. The engineers who run Canon decide it, and they are not costed here.

### 6.2 A vendor's list price, for scale only

**$13,176 a year** = 12 × ($499 + $599), the entry hotel and room plans on Vervotech's pricing page [V15], before its traffic fee. **list price.**
- This is not TBO's price; TBO's terms are not public [T1].
- In the positioning above TBO keeps its vendor, so **this is not a saving and is not presented as one.**
- Room mapping may instead be a one-time licence of $7,200 to $36,000 [V17].

### 6.3 What Canon changes on the page

| Figure | Value | Arithmetic and file | Kind |
|---|---|---|---|
| Lines an agent reads, TBO's whole Dubai search | 27.6 % fewer than offers | 1 − 2,192 rate-plan lines ÷ 3,029 offers (`serve.json`) | measured |
| Offers per room block; room blocks per card | 2.48; 1.92 | 3,029 ÷ 1,220; 1,220 ÷ 634 | measured |
| Duplicate cards removed in TBO's stream | 2 of 636 | 636 − 634. TBO's stream already comes as one list, so few repeat | measured |
| Fewer cards, 5 / 20 / 70 suppliers | 55.4 % / 87.9 % / 96.5 % | 1 − cards ÷ hotel answers (`serve.json` → `simulated`) | **simulated** |
| Fewer lines than offers, 5 / 20 / 70 suppliers | 49.8 % / 76.6 % / 90.3 % | 1 − rate-plan lines ÷ offers | **simulated** |
| Second codes for one hotel in TBO's list | 244 of 10,938 (2.2 %) at the 99 % setting | `tbo_hotels.json` → `by_threshold.at_99` | measured |
| Room names per room group; groups per hotel | 4.86; 7.04 | 226,000 ÷ 46,459; 46,459 ÷ 6,596 (`room_evidence.json`) | measured |

### 6.4 What TBO can compute with its own numbers

These are formulas, not results. Every variable is TBO's, and no value is guessed here.

- **Cost of the wrong-hotel bookings the shadow check prevents, per year** ≈ 24.33 × R × w × b × c, where:
  - R = codes split off a vendor property by a Canon rule in one cycle (the shadow check's `codes_split_off_by_a_canon_rule`);
  - w = share of those that really are different hotels, from an offline sample;
  - b = bookings per code per cycle;
  - c = cost of one wrong-hotel booking (refund, rebooking, agent time).
- **Codes sold sooner** ≈ U × d, where:
  - U = codes the vendor has not mapped that Canon places with their hotel (`unmapped_codes_joined_to_a_vendor_property`);
  - d = days until the vendor's next file.
- **Agent reading time** ≈ S × (offers − lines) × t, where:
  - S = searches a year;
  - offers − lines = the measured fold per search;
  - t = seconds an agent spends per line.

**Not computed anywhere:** revenue, conversion, bookings, TBO's vendor fee, agent time saved, and the people needed to run Canon (`market_impact.json` → `not_computed`).

## 7. Hotel IDs that survive a rebuild

**Code:** `canon/stable_ids.py`. **Tests:** `tests/test_stable_ids.py` (10). **Result:** `reports/models/stable_ids.json`, from `scripts/train/stable_ids_churn.py`.

**The problem.** Canon's hotel label was the union-find root of its cluster, which is a row position. Read the same records in another order and almost every hotel gets another label. Some old labels then name a different hotel. A stored booking, report or vendor crosswalk would point at the wrong place.

**What the code does.**
- Each new build's hotels inherit the ID of the previous hotel they share the most codes with. Ties are broken the same way every time.
- An ID passes to one new hotel at most. A new hotel gets a new ID, made from its smallest code; an ID is never issued twice.
- An ID whose codes all went into another hotel is retired with "merged into" and a redirect. An ID none of whose codes are listed any more is retired as "gone".
- A split keeps the ID on the bigger part and records "split from" on the other.
- Every change is an event: kept; kept, records changed; merged; split; new; gone. This is the same shape as a vendor's updated and deleted feeds [V10], [V11], and GIATA's `movedTo` [G5].

**How it was measured.**
- Data: the 5,187 real Dubai open records on the website (Overture 3,383, OSM 1,132, Wikidata 640, Wikivoyage 32), which Canon groups into 3,893 hotels.
- A stand-in pair model was fitted to Canon's published hotels; on the 14,407 candidate pairs it reproduces all of Canon's joins and no others.
- Each scenario runs with 5 seeds. The refresh scenarios simulate:
  - arrivals, drawn from held-out real records;
  - departures;
  - names rewritten by the same rewriter as the benchmark's simulated suppliers;
  - pins moved about 60 m.
- Three ID schemes are compared on the same two builds.

**Share of codes in both builds whose hotel ID changed** (mean of 5 seeds; range in brackets):

| Second build | Carried over (in use) | Union-find root (before) | Smallest code | Codes in hotels whose codes changed at all | Kind |
|---|---|---|---|---|---|
| Same records, another order | **0 %** | 99.96 % | 0 % | 0 % | measured |
| Refresh, 1 % of records | **0.26 %** (0.24–0.32) | 80.4 % | 0.70 % | 1.9 % | simulated |
| Refresh, 5 % | **0.68 %** (0.63–0.79) | 93.8 % | 2.80 % | 7.3 % | simulated |
| Refresh, 10 % | **1.02 %** (0.69–1.17) | 96.0 % | 5.25 % | 13.5 % | simulated |
| Model retrained (bootstrap) | **1.12 %** (0.89–1.29) | 4.66 % | 1.25 % | 2.7 % | simulated |

**Results.**
- **Old IDs that now name another hotel:** 0 in every scenario with carried IDs. With union-find roots it is about 3,007 of 3,893 when the order changes, and 2,843 after a 5 % refresh.
- **Unchanged hotels:** 100 % keep their ID in every scenario with carried IDs, against 0.03 % with union-find roots when the order changes.
- **At world size** (synthetic labels of the world run's size: 3,876,097 codes, 3,661,008 hotels; one Python process on a machine with 4 virtual CPUs):
  - first IDs take 30.3 s;
  - carrying them over after a 5 % refresh takes 35.6 s, at 2.8 GB of memory;
  - the world build itself takes 133.8 s, for comparison.

**Limits.**
- The refresh changes are simulated, and the model is a stand-in.
- Churn across two real Overture releases at world size has not been measured. The kernel that measures it is ready in `kaggle/stable_ids/` (`scripts/train/stable_ids_releases.py`, tested on small invented builds).

## 8. The shadow check against a vendor's table

**Code:** `canon/crosswalk.py`, `scripts/build/shadow_check.py`. **Tests:** `tests/test_crosswalk.py` (6), `tests/test_shadow_check.py` (2). **Result:** `reports/models/crosswalk.json`, from `scripts/train/crosswalk_shadow.py`.

**No real vendor file was available, so both vendor tables below are synthetic, and marked so.** The code reads an export by its own column names, such as `UnicaId` [V13] or `giataId` [G5]. It writes the counts, the served mapping and every disagreement, using the fixed rules of section 5.

**Vendor A: Canon's Dubai hotels with planted errors (synthetic, seed 42).** It plants:
- 40 wrong joins that a Canon rule forbids;
- 20 wrong joins under 100 m that no rule forbids;
- 40 missed joins;
- 103 codes the vendor has not mapped;
- 51 codes Canon has no record of.

| Planted | Recovered by the fixed rules |
|---|---|
| 40 wrong joins a Canon rule forbids | **40 of 40** split on the page (41 codes); rules: unit 31, number 6, serviced 3, no name 1 |
| 20 wrong joins no rule forbids | 20 of 20 **left as the vendor has them**. This is the cost of having no review queue |
| 40 joins the vendor missed | 40 of 40 counted as "Canon joins not applied", kept apart, ready to send to the vendor |
| 103 codes the vendor has not mapped | 45 had mapped codes in the same Canon hotel, and all 45 were placed with them; 58 were alone in their Canon hotel and got Canon's own card |

Against vendor A, Canon's pairwise precision is 0.969 and its recall 0.937. Of 3,815 vendor properties, 3,675 are reproduced exactly. The page serves 3,964 cards, against 3,969 from the vendor alone and 3,944 from Canon alone.

**Vendor B: a coarse vendor (synthetic): two codes are one property when their normalised names are equal and the pins are within 200 m.**
- Canon joins 920 pairs that vendor B does not.
- 496 Canon hotels span more than one vendor-B property. These are counted, not applied.
- The page keeps vendor B's 4,467 properties, plus 2 codes split off by the "no name" rule.

This is what the shadow check looks like when the vendor is the weaker side: Canon's extra joins are listed for the vendor, not served.

**With TBO's real export, on TBO's machine** (nothing is sent anywhere; the report holds counts only):

```bash
python scripts/build/shadow_check.py --vendor path/to/export.csv --code-col SupplierHotelCode --id-col UnicaId --supplier-col ProviderName --tbo-is TBO
```

Replace the column names with the export's own. Without `--supplier-col`, every row is taken to be a TBO code. The counts go to `reports/models/shadow_check.json`. The served mapping, the disagreements and the ID registry stay in `data/processed/`, which git ignores.

**Limits.**
- Synthetic tables only.
- The rule used on TBO's list is the name rule (`canon.scale.veto`); the address rules of `canon/address.py` are not wired in.
- The rules catch only what they name. Wrong joins without a rule stay.

## 9. The business-impact file

**Code:** `scripts/train/market_impact.py`. **Result:** `reports/models/market_impact.json`.

- Every figure carries its value, unit, kind (measured, simulated, estimate, list price), arithmetic, and inputs (file, key, value).
- The figures are recomputed from the result files on each run, so a new measurement changes the business case without hand edits.
- The outside prices (AWS on demand, Vervotech's list price, TBO's 15-day refresh) are constants at the top of the script, each with its source.
- A list `not_computed` names what the file does not claim.

## 10. What is still open

- **Prices.** Vervotech's pages disagree with each other. GIATA's price is not public. TBO's terms are not disclosed.
- **Accuracy claims.** The pages read do not describe the vendors' test sets, so no vendor figure is compared with Canon's as if on the same truth.
- **In-house mapping at the large travel companies.** No public engineering write-up was found.
- **World-scale ID churn between two real Overture releases.** The kernel is ready in `kaggle/stable_ids/`; the run has not been made.
- **A real vendor export.** None was available. Running the shadow check on TBO's export is the first step.

## Sources

Every page was opened on 24 Dec 2026.

**TBO**
- [T1] Travel Weekly (AU), "TBO renews deal to clean up hotel data across supplier feeds", 12 May 2026. https://travelweekly.com.au/tbo-renews-deal-to-clean-up-hotel-data-across-supplier-feeds/
- [T3] Travel Trade Journal, TBO renews partnership with Vervotech. https://traveltradejournal.com/tbo-renews-partnership-with-vervotech-to-scale-ai-driven-hotel-mapping-across-global-network/

**Vervotech**
- [V1] Hotel ID mapping hub. https://www.vervotech.com/hub/hotel-id-mapping/
- [V2] Home page. https://vervotech.com/
- [V3] Blog, "Hotel mapping accuracy vs coverage". https://vervotech.com/blog/hotel-mapping-accuracy-vs-coverage-whats-more-important/
- [V6] Docs, map rooms (v2.0). https://docs.vervotech.com/map-rooms-16946068e0
- [V7] Docs, preparing your request data. https://docs.vervotech.com/preparing-your-request-data-2432585m0
- [V8] Docs, FAQ (MatchScore). https://docs.vervotech.com/faq-2431665m0
- [V9] Docs, room mapping customisations. https://docs.vervotech.com/room-mapping-customizations-2432588m0
- [V10] Docs, get updated mappings. https://docs.vervotech.com/get-updated-mappings-16383685e0
- [V11] Docs, get deleted mappings. https://docs.vervotech.com/get-deleted-mappings-16383686e0
- [V12] Docs, get all Vervotech IDs. https://docs.vervotech.com/get-all-vervotech-ids-16383691e0
- [V13] Docs, export mappings file. https://docs.vervotech.com/export-mappings-file-16383690e0
- [V14] Blog, "Hotel mapping API pricing: what nobody tells you". https://vervotech.com/blog/hotel-mapping-api-pricing-what-nobody-tells-you/
- [V15] Pricing hub. https://www.vervotech.com/hub/hotel-mapping-api-pricing/
- [V16] Pricing page. https://vervotech.com/pricing/
- [V17] Room mapping page. https://vervotech.com/room-mapping/
- [V18] Hotel mapping page. https://vervotech.com/hotel-mapping/
- [V19] PR Newswire, partnership renewal with HotelPlanner, July 2021. https://prnewswire.com/news-releases/using-ai-to-elevate-customer-experience--vervotech-announces-tech-partnership-renewal-with-hotelplanner-a-leading-travel-technology-platform-301326082.html
- [V22] Case study, Akbar Travels. https://vervotech.com/case-study/choosing-vervotech-over-in-house-mappings-helps-akbar-travels-to-increase-mapping-accuracy-and-efficiency/ ; room mapping, Aug 2022: https://vervotech.com/news/vervotech-preferred-again-this-time-for-room-mapping-by-akbar-travels/
- [V23] Case study, TravClan. https://vervotech.com/case-study/how-travclan-improved-booking-revenues-with-vervotechs-profit-maximizer/
- [V24] Travelxp. https://vervotech.com/news/travelxp-integrates-vervotech-to-enhance-its-hotel-booking-platform/

**GIATA**
- [G2] AltexSoft, "How GIATA, Gimmonix, Vervotech, and Other Solutions Work" (hotel mapping tools), last updated 15 Mar 2023. https://www.altexsoft.com/blog/hotel-mapping-tools-how-giata-gimmonix-databindr-and-other-solutions-work/
- [G5] MultiCodes web service specs. https://multicodes.giatamedia.com/webservice/specs/

**Others**
- [O4] Zentrumhub, build vs buy hotel mapping (a vendor). https://www.zentrumhub.com/blog/build-vs-buy-hotel-mapping/

**Prices**
- [P1] AWS r6i.xlarge (4 vCPU, 32 GiB), on demand, us-east-1, Linux, $0.252 an hour. https://instances.vantage.sh/aws/ec2/r6i.xlarge
- AWS g4dn.xlarge, $0.526 an hour, as read for `reports/models/pair_llm.md` on 20 Dec 2026.
