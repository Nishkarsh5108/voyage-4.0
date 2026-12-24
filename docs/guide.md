# Canon, explained: the whole project in one document

This document explains Canon from start to finish: the problem, the data, every model and rule, how each one was tested, the software around them, and how the project was built. It is written for readers who know machine learning (classifiers, precision and recall, train and test splits, fine-tuning) and know less about software engineering or the travel trade. Travel and software words are explained where they first appear, and the [glossary](#16-glossary) at the end collects them.

Every number here comes from a result file in [`reports/`](../reports/), named next to it or in [reports/round2_results.md](../reports/round2_results.md), which is generated from those files. Numbers that come from simulated suppliers, simulated changes or AI judges say so wherever they appear.

## Contents

1. [The problem](#1-the-problem)
2. [What Canon does](#2-what-canon-does)
3. [The data](#3-the-data)
4. [How we know a match is right](#4-how-we-know-a-match-is-right)
5. [Hotels: matching step by step](#5-hotels-matching-step-by-step)
6. [The second look: a small language model for the uncertain pairs](#6-the-second-look-a-small-language-model-for-the-uncertain-pairs)
7. [TBO's own hotel list](#7-tbos-own-hotel-list)
8. [Rooms: from thousands of names to a hotel's real rooms](#8-rooms-from-thousands-of-names-to-a-hotels-real-rooms)
9. [At search time](#9-at-search-time)
10. [Scale and cost](#10-scale-and-cost)
11. [Beside a mapping vendor](#11-beside-a-mapping-vendor)
12. [The software around the models](#12-the-software-around-the-models)
13. [How the project was built](#13-how-the-project-was-built)
14. [What is not claimed](#14-what-is-not-claimed)
15. [Questions people ask](#15-questions-people-ask)
16. [Glossary](#16-glossary)
17. [Where to read more](#17-where-to-read-more)

## 1. The problem

TBO is a travel distribution company. Travel agents book hotels for their customers through its platform, and TBO gets those hotels from many **suppliers**: wholesalers and bed banks, companies that hold contracts with hotels and resell their rooms.

When an agent searches for "Dubai, 20 to 22 January, two adults", TBO asks every supplier at once. Each supplier answers with its own hotel codes and its own room names, so the same hotel comes back several times and the same room comes back under many names:

```
supplier 1   DLX KING RM SEA VIEW - BB - 20% off spa
supplier 2   Deluxe King Room, Sea View, Bed & Breakfast
supplier 3   Deluxe Room King Bed Sea View
```

If nothing is matched, the agent sees one hotel as several cards and one room as dozens of lines at different prices. If something is matched wrongly, the agent books a room the customer did not ask for, and TBO pays a refund. TBO's own API guide makes matching a condition of certification: *"Now it is mandatory to implement the de-dupe functionality at your end for the certification process"* ([docs/tbo_api.md](tbo_api.md)).

The problem shows even inside TBO's own catalogue. In its test catalogue, Dubai alone has 5,338 hotel codes and 213,115 room entries spread over 2,788 hotels. One hotel lists 3,017 room entries, and 134 hotels list more than 500 ([reports/eda/tbo_staging.md](../reports/eda/tbo_staging.md)).

Two kinds of data are involved:

- **Static content** is what a supplier says about a hotel: its name, address, map pin, photos and list of rooms. It changes slowly. TBO's guide says to download it and refresh it every 15 days.
- **Search results** are prices and availability for given dates. They are fetched live at every search.

Canon is Team Hent-AI's entry to VoyageHack 4.0, TBO's hackathon, for the problem statement "Multi-Supplier Optimization". Round 1, on 20 Nov 2026, was an idea round. Round 2, the working prototype, closes on 24 Dec 2026. Round 2 does one feature, hotels and rooms, with no queue of matches waiting for a person to review. What it has to show is a working demo, scale to millions of hotels, validation, performance and cost.

## 2. What Canon does

Canon turns every supplier's answer into one card per hotel, one block per room category and one line per **rate plan**, with every supplier's offer behind the line it belongs to. A rate plan is one way of selling a room: with or without breakfast, refundable or not.

It works in two halves:

```mermaid
flowchart LR
  subgraph prepare["Prepare: offline, on static content, at every refresh"]
    H["1. Hotels<br/>which supplier codes are one hotel"] --> R["2. Rooms<br/>which room names are one room"]
    R --> E["3. Evidence<br/>photos and sizes check every room group"]
  end
  subgraph merge["Merge: at every search"]
    M["4. Look up hotel, room and terms<br/>and group the offers"]
  end
  H -- "code → hotel" --> M
  R -- "name → room and version" --> M
  M --> P["one card per hotel<br/>one block per room<br/>one line per rate plan"]
```

The split follows from the data. Static content changes every 15 days, while searches arrive all the time and must be answered in milliseconds. So all the slow work (models, comparisons, checks) runs when static content arrives, and it produces two tables: supplier hotel code → Canon hotel, and room name → room and version. At search time Canon only looks things up in those tables and applies rules. No model runs and no network call is made. Search results themselves are never stored or reused: what is prepared is a mapping of static content.

One room category on the page then looks like this (an invented example from [docs/architecture.md](architecture.md)):

```
Executive Suite
  Room only, non-refundable          980   bed not stated   2 offers
  Room only, free cancellation     1,035   king bed         1 offer
  Breakfast, non-refundable        1,045   bed not stated   2 offers
  Breakfast, free cancellation     1,120   king bed         2 offers
```

Throughout, Canon keeps two things apart when in doubt: a room shown twice costs the agent one more line to read, while a wrong merge sells one room, delivers another and costs a refund.

## 3. The data

### 3.1 Open data, to train and to test

To train a matcher and to measure it, you need the same hotels described independently by two sources. TBO's test system cannot give that: it returns one merged stream that never names a supplier, and it covers two cities. So Canon learnt from open map data, where two independent sources describe the same hotels the way two suppliers would, with different names, spellings and map pins.

- **Overture Maps Places** is an open dataset of places collected from providers such as Meta, Microsoft and Foursquare. Licence: CDLA-Permissive-2.0.
- **OpenStreetMap** is the map drawn by volunteers. Licence: ODbL, © OpenStreetMap contributors.

The world set holds every lodging record of both: 3,876,097 records from 246 countries, of which 3,063,219 come from Overture and 812,878 from OpenStreetMap ([scale.json](../reports/models/scale.json)). About two thirds of the records carry a phone number and half carry a website, which is what makes testing possible (section 4). Wikidata and Wikivoyage were used only for the website and for Round 1.

Both licences allow commercial use. OpenStreetMap's carries attribution and share-alike duties for derived databases, and both need TBO's legal review before production use.

### 3.2 TBO's test system

TBO gave hackathon teams access to its **staging API**, a test copy of its hotel system that programs can call. It serves static content for Dubai and Delhi only: 10,985 hotel codes (5,338 in Dubai, 5,647 in Delhi), with each hotel's room list, room sizes and photos. It also answers live searches. A search takes at most 100 hotel codes, so a whole-city search goes out as many requests of 100 in parallel: Dubai took 54 requests and 29 seconds.

Canon's client for it, [`canon/tbo.py`](../canon/tbo.py), is read-only on purpose. It wraps the static-content and search calls and none of the calls that hold or create a booking. The login details live in a file outside the repository.

TBO's data is handled under fixed rules:

- it is never committed to the repository (the folder `data/` is excluded from git);
- public files show it as counts only: no hotel names, addresses, phone numbers or photos;
- training and builds on it ran on the team's laptop, and the Kaggle runs use open data only;
- two files of 400 pairs went to outside AI models for the blind check described in section 4.5.

### 3.3 Research-only data from Round 1

Round 1 also used benchmarks whose terms allow research use only, such as the Foursquare Location Matching competition data and, for tours, a Klook crawl and a Viator sample. They were used as benchmarks only, and no model trained on them is part of Canon ([reports/data-sources.md](../reports/data-sources.md)).

## 4. How we know a match is right

### 4.1 No labels, and no reviewers

Nobody has labelled millions of hotel pairs, and at TBO's scale nobody could review the matches by hand. So the labels have to come from somewhere else, and every decision Canon makes has to be settled by a fixed rule.

### 4.2 Labels from evidence the model never sees

The idea is to label pairs with evidence that the model is never shown. The labels are then independent of what the model reads, and a good score cannot come from the model reading its own answer.

**Hotels.** An Overture record and an OpenStreetMap record within 5 km of each other are labelled the same hotel when they share a phone number or web address that exactly one record on each side carries in that area. A key that appears twice on one side is ignored, because one owner's phone on five flats proves nothing. A pair is labelled different when both records carry keys and none agree, or when one of them has its one-to-one partner elsewhere ([scripts/train/scale_benchmark.py](../scripts/train/scale_benchmark.py)). The model never reads phones or websites, and they are cut out of every text the language model reads.

**Rooms.** Inside one hotel, two room entries are labelled the same room when both state a size, the sizes agree within 3 %, and they share at least two photos that are rare in the hotel, covering 60 % of the smaller photo set. They are labelled different when the sizes differ by more than 20 % and they share no photo. A photo that hangs on more than 8 entries of one hotel is a lobby or pool picture and does not count ([scripts/build/room_truth.py](../scripts/build/room_truth.py)). The room model never sees photos or sizes. Sizes enter in one place only, a grouping rule that never joins two names whose stated sizes are far apart, and the accuracy figures are measured on groups built without that rule.

**The weakness.** These labels contain errors. A hotel can have two phone numbers, a supplier can mistype a size, and small hotels reuse one photo set for sibling rooms. So any precision measured against them is a lower estimate. At very high precision the labels, and no longer the model, become the limit: at the 99 % setting, 138 of the 142 pairs counted as wrong have the same words in both names and lie a median of 62 m apart, most likely one hotel with two phone numbers on file. That is why the 95 % setting is the fairer comparison between methods.

### 4.3 Splits that stop leakage

Neighbouring hotels share street names, chains and data errors. If test pairs sat next to training pairs, the model would partly have seen the test. So hotel pairs are split by **5-degree map tiles**, cells of 5 degrees of latitude and longitude, about 550 km from north to south: 60 % of the tiles train the model, 15 % set its thresholds and 25 % test it, and no tile is in two parts. Rooms are split by hotel in the same proportions. A random split gives higher scores, and those scores are not quoted anywhere.

For hotels this gives 314,574 labelled training pairs, 59,913 threshold pairs and 108,462 test pairs in 173 test tiles. 31.8 % of the test pairs are true matches ([scale.json](../reports/models/scale.json)). Thresholds are always chosen on the threshold tiles, never on the test tiles.

### 4.4 Rules written before the test

For the larger experiments the rules of the test were written down before training: what counts as "better", which controls run beside the candidate, how many candidates may open the test set (two at most) and which confidence ranges must stay above zero. Every change made later is listed with its time and its reason. The protocol for the second look is [reports/models/pair_llm_protocol.md](../reports/models/pair_llm_protocol.md).

Ranges in this document are 95 % bootstrap ranges: the test set is resampled 2,000 times by whole map tiles (or whole hotels for rooms), because pairs in one tile are not independent of each other.

### 4.5 Independent checks: blind AI judges and one person

On TBO's catalogue, 400 of Canon's decisions as of 16 Dec were judged from their text by four AI language models, each working on its own, in batches of ten that each started fresh, without seeing Canon's decision, its score or the kind of pair. After fixes, 400 new pairs were judged by three models, one from each of three makers. **These judges are not people**, and every number from them says so. Canon itself never calls them.

One team member, not a hotel specialist and at times helped by an AI chat, also answered 117 room pairs. Where both could decide, the person and the AI judges agree on 80.0 % of the pairs (kappa 0.53), which shows that "the same room" is partly a matter of judgement when one name says more than the other. Details: [round2_results.md, section 6](../reports/round2_results.md#6-independent-judges).

### 4.6 The metrics

- **Precision**: of the pairs Canon joins, the share that are truly one hotel.
- **Recall**: of the true pairs, the share Canon joins.
- **Recall at 95 % precision**: the threshold is set so that precision on the threshold tiles is 95 %, and recall is then read on the test tiles. The same at 99 %.
- **Average precision (AP)**: the area under the precision-recall curve, a summary over all thresholds.

Two settings are reported. The 95 % setting compares methods fairly. The 99 % setting is the strict bar Canon uses to join TBO's list, where no person checks the joins.

## 5. Hotels: matching step by step

The code is [`canon/scale.py`](../canon/scale.py). It runs in one process on ordinary CPUs.

```mermaid
flowchart LR
  A["records:<br/>name, pin, postcode"] --> B["clean and<br/>encode names"]
  B --> C["weigh words by<br/>local rarity"]
  C --> D["blocking:<br/>a few candidates<br/>per record"]
  D --> F["21 features<br/>per pair"]
  F --> G["LightGBM:<br/>probability"]
  G --> J["join strongest first,<br/>with vetoes"]
  J --> K["hotels"]
```

### 5.1 Clean and encode names

Names are lower-cased, accents are removed, "&" becomes "and" and punctuation goes. Each name then becomes two sorted lists of hashed numbers: one for its words and one for its letter triples ("hil", "ilt", "lto" and so on for "hilton"). Hashing turns text into integers that compiled code can compare very fast. The comparison code is compiled to machine code with Numba, which matters when there are millions of records.

### 5.2 Weigh words by how rare they are around the hotel

A word that many nearby hotels share says little. "Marina" says almost nothing in Dubai, where many hotels carry it, and is strong evidence where few do. So every word and letter triple is weighted by how rare it is inside its half-degree tile (about 55 km from north to south), smoothed towards its rarity in the whole world. This is the IDF weighting of search engines, computed per neighbourhood.

### 5.3 Blocking: candidates without comparing everything

Comparing every record with every other is impossible at 3.9 million records: that would be about 7.5 trillion pairs. **Blocking** picks a few candidates for each record:

1. The map is cut into a grid of cells 0.01° high, about 1.1 km.
2. Each record looks only at records within 1 km and keeps the 5 most alike by name and the 2 nearest.
3. Records with the same cleaned name up to 30 km apart are added, because some suppliers put the pin kilometres off.

The work per record now depends on how crowded its neighbourhood is, and no longer on the size of the world. On the test data, blocking keeps 97.6 % of the true pairs (99.0 % of those within 1 km) while producing 1.6 candidate pairs per record.

### 5.4 Evidence for each pair: 21 features

Each candidate pair is described by 21 numbers:

| Group | What is measured | Why |
|---|---|---|
| Distance | metres apart, and its logarithm | pins of one hotel are usually close |
| Name overlap | cosine and containment of the weighted words, the same for letter triples | how much of the two names agree |
| Words that disagree | weight of the unmatched words on each side, and of the rarest unmatched word | in "Hilton Garden Inn" against "Hilton Grand Vacations" the disagreeing words carry the signal |
| Words that agree | weight of the matched words, and of the rarest matched word | a shared rare word is strong evidence |
| Name length | number of words on each side | short names are riskier |
| Conflicts | different numbers in the names; a different kind of place (hotel, hostel, apartment, resort and so on) | "Tower 1" is not "Tower 2" |
| Postcode | equal or not, when both state one | an independent field |
| Neighbourhood | rank of the pair among each record's candidates, by name and by distance; how many hotels stand nearby | a pair that is each other's best candidate is more likely one hotel |
| Pin precision | how many decimals the coordinates have | a pin given with two decimals can be off by several hundred metres |

Phones and websites are deliberately not features: they are the labels. Measured by gain, the trained model leans most on letter-triple containment (56 % of the gain), word cosine (13 %) and distance (11 %) ([scale.json](../reports/models/scale.json), `importance`).

### 5.5 The model: gradient-boosted trees

The classifier is **LightGBM**, a gradient-boosted decision tree library: many small decision trees, each one correcting the errors of the trees before it. Settings: binary objective, 63 leaves per tree, learning rate 0.06, and at most 1,500 trees with early stopping on the threshold tiles (it stopped at 162). It outputs the probability that two records are one hotel.

Boosted trees were chosen over a large neural network because they run on CPUs (the world's 6.1 million candidate pairs are scored inside a two-minute run on 4 threads), they give the same answer on every run, and they are the usual strong choice for tabular features like these. The same features in a logistic regression lose 3.92 points of recall at 95 % precision ([ablation_hotels.json](../reports/models/ablation_hotels.json)).

### 5.6 From pairs to hotels

Pairs above the bar are joined into groups with **union-find**, a standard data structure that tracks which items belong together as pairs are added: if the pairs A-B and B-C are accepted, A, B and C become one hotel. Pairs are joined strongest first, and a join that would stretch one hotel over more than 1.5 km is refused.

### 5.7 Joins that never happen, whatever the score

Some mistakes look like matches to any name model. Four rules, called vetoes, forbid them ([`veto` in canon/scale.py](../canon/scale.py)):

| Veto | Example (invented) | Why |
|---|---|---|
| no name | one record is only called "Hotel" or "The Guest House" | nothing says which hotel it is |
| unit | "2BR near Dubai Mall" | operators list many near-identical flats in one tower |
| number | "Block 5" and "Block 6"; "OYO 5342" and "OYO 8989" | different buildings or different listings |
| serviced | "Marina Hotel" and "Marina Hotel Residences" | hotels often run serviced apartments next door |

The vetoes cost a little on open data. At the 95 % bar they forbid 364 pairs, most of which the phone-and-website labels call one place, and recall drops from 88.7 % to 87.7 % ([ablation_hotels.json](../reports/models/ablation_hotels.json), `veto`). They stay because each one guards against a wrong booking, which costs more than a missed join.

### 5.8 Address rules, for supplier catalogues

Open data rarely states full addresses, so the model does not read them. A supplier's own catalogue usually does, and [`canon/address.py`](../canon/address.py) uses them after the model has scored a pair:

- **held back**: the names agree but the addresses name two flats, two towers or two places, so the pair stays apart;
- **same behind a chain**: "OYO 12345 Hotel Marigold" and "Marigold Hotel" at the same street number are one hotel under two labels, and are joined;
- **out of place**: the postcode belongs to another region than the postcodes around the pin, so the pin is wrong and nearness proves nothing.

### 5.9 Results on open data

Test tiles, 108,462 pairs, truth from phones and websites ([round2_results.md, section 1](../reports/round2_results.md#1-hotels-matching-at-the-scale-of-the-world)):

| Method | Average precision | Recall at 95 % precision | Recall at 99 % precision |
|---|---:|---:|---:|
| Canon's model | 0.974 | 88.7 % | 45.1 % |
| fuzzy token set, distance-damped | 0.915 | 79.7 % | 0.0 % |
| Jaro-Winkler, distance-damped | 0.901 | 67.3 % | 45.5 % |
| fuzzy ratio, distance-damped | 0.892 | 61.7 % | 45.6 % |

The string methods are the usual baselines for name matching, damped by distance so that they see the pins too. A downloaded embedding model, multilingual-e5-small, with the same distance rule reaches an average precision of 0.943 on a sample of 20,000 of these pairs, against 0.975 for Canon's model, and reads 91 names a second without a GPU. At 99 % precision no method is ahead, for the label reason given in section 4.2.

### 5.10 What each part is worth

Each row takes one part away, retrains and measures again on the same test tiles ([ablation_hotels.json](../reports/models/ablation_hotels.json)). These runs were made after the design decisions, so they explain the model and chose nothing.

| Version | Recall at 95 % precision | Change, points |
|---|---:|---:|
| full model | 88.7 % | |
| without the neighbourhood features | 84.7 % | −3.97 |
| without words and their local rarity | 87.3 % | −1.35 |
| without letter triples | 88.0 % | −0.69 |
| without distance | 88.3 % | −0.38 |
| names only: no distance, no neighbourhood | 65.7 % | −23.01 |
| no names: distance and neighbourhood only | 77.8 % | −10.87 |
| logistic regression on the same features | 84.8 % | −3.92 |
| trained on 10 % of the training tiles | 86.7 % | −2.02 |

Names carry most of the signal. Of the other features, the neighbourhood group (is this pair each other's best candidate?) adds the most, and a tenth of the training tiles already comes within about 2 points of the full model.

## 6. The second look: a small language model for the uncertain pairs

The code is [`canon/pair_llm.py`](../canon/pair_llm.py), the training code is in [`kaggle/pair_llm/`](../kaggle/pair_llm/), and the full report is [reports/models/pair_llm.md](../reports/models/pair_llm.md).

### 6.1 Which pairs get a second look

The tree model is sure about most pairs. Pairs with a probability from 0.05 up to 0.9872 count as uncertain; the upper end is the bar for joining without a person. Below 0.05 lie 73 % of all candidate pairs and only 1.2 % of the true pairs of the training tiles. The uncertain band holds 22.7 % of the candidate pairs of the world run (1,392,230 of 6,145,228) and 27,803 of the 108,462 test pairs. Every other pair keeps the tree model's score.

### 6.2 What a judge reads

Both records as short text, and the distance between their pins. Phones and web addresses are removed. For the large model a pair reads like this (open data, from the report's list of typical mistakes):

```
Same property? Pins 10 m apart.
A: Timhotel Odessa Montparnasse | hotel | 8 Rue d'Odessa, 75014 Paris, FR
B: Timhotel | hotel | Rue d'Odessa 8, Paris
Answer (yes or no):
```

### 6.3 The teacher: Qwen3-Reranker-4B, fine-tuned with LoRA

Qwen3-Reranker-4B is an open model with 4 billion parameters, built to say "yes" or "no" to whether a document answers a query; its score is the odds of "yes" against "no". Downloaded as it is, it did not beat the tree model on hotels, so it was fine-tuned with **LoRA**, which trains small low-rank adapter matrices (rank 16) inside the attention and feed-forward layers and leaves the 4 billion original weights frozen.

The training pairs were the uncertain pairs of the training tiles plus 40,000 easy pairs from outside the band. Three things made the model sturdier: labels softened slightly (label smoothing of 0.05), the two records shown in random order, and 15 % of the pairs losing one field (the kind of place, the address or the distance) so that the model copes with sparse records. It was trained on two T4 GPUs on Kaggle, for up to 1.5 epochs, and then scored 150,000 unlabelled uncertain pairs of the training tiles for the next step.

### 6.4 The student: mmBERT-small, by distillation

The teacher is slow: 22 pairs a second on one T4. So a small multilingual encoder, mmBERT-small (141 million parameters, MIT licence), was trained to imitate it. This is **knowledge distillation**. On labelled pairs the student's target is 30 % the (slightly smoothed) label and 70 % the teacher's probability; on the unlabelled pairs the teacher scored, it is the teacher's probability alone. The student is a **cross-encoder**: it reads both records together as one sentence pair, with the distance written in front, and outputs one score. All of its weights are trained, for up to 3 epochs, and its score on the development tiles is checked every quarter epoch so that the best weights are kept.

The student ended level with the teacher on the development tiles at 1/29 of its size. Against the same small model trained without a teacher, the gain from distillation was small: an average precision of 0.98619 against 0.98576 on the development tiles, after the stacking described next. The rule written before the test said to take the better of the two, so the distilled student went forward.

### 6.5 Stacking, and a control that keeps the experiment honest

The judge does not replace the tree model. A small **stacker**, another LightGBM, reads the tree model's score, its 21 features and the judge's score, and gives the final probability inside the band. It is fitted on development tiles: a fifth of the training tiles, kept apart for this.

Beside it runs a **cheap control**: the same stacker with no language model, given simple string comparisons of the fields the judge reads (street, house number, postcode, city, brand, kind of place) and the strength of each record's rival candidates. Without this control, a gain that comes from reading the address at all could be credited to the language model.

### 6.6 Results

Test tiles, opened once, truth from phones and websites, ranges by bootstrap over whole tiles:

| Version | Recall at 95 % precision | Change, points (95 % range) | Average precision |
|---|---:|---:|---:|
| tree model alone | 88.7 % | | 0.9743 |
| with the cheap control | 93.5 % | +4.9 (+3.8 to +6.6) | 0.9794 |
| with the cheap control and the student judge | 94.1 % | +5.4 (+4.2 to +7.4) | 0.9808 |

Most of the gain comes from the simple checks: comparing addresses, brands and rival candidates brings 90 % of the gain in recall. The language model adds +0.55 points (+0.38 to +0.79) on top: small, and above zero, which is what the protocol asked for. The large teacher with the same control reached 94.3 %, so the student gives up very little.

Where the old and new versions disagree, the phone labels themselves are often wrong. An AI judge reading only the text and the distance, blind to who decided what, looked at 100 pairs from each side: of the pairs only the new version joins, it called 97 % one hotel (91 % to 99 %); of the pairs only the old model joins, 78 % (68 % to 86 %). These are AI labels, not human ones, but they suggest the measured gain is too small rather than too large.

### 6.7 Cost

| Judge | Machine | Pairs per second | US dollars per million pairs |
|---|---|---:|---:|
| student (mmBERT-small) | laptop GPU, RTX 4050 | 1,511 | |
| student (mmBERT-small) | laptop CPU | 40 | |
| student (mmBERT-small) | one rented T4 | 1,204 | 0.12 |
| teacher (Qwen3-Reranker-4B) | one rented T4 | 22 | 6.51 |

The rented price is AWS g4dn.xlarge on demand, $0.526 an hour, on 20 Dec 2026. Reading the uncertain pairs of the whole world run would cost $0.17. There is no paid API and no price per token, and no search waits for the model.

### 6.8 Where it is used, and where it is not

- In TBO's list (section 7) it reads the uncertain pairs that no rule has settled, and every veto and address rule stays on top of it.
- In the demo app's "match them now" run and on the website's map of Dubai, its answers are prepared beforehand and looked up, and the vetoes on names stay on top.
- It was not used in the 3.9-million-record world run: that timing is for the tree model alone.
- It is not used for rooms: the same idea was tried there and failed the rule written before the test (section 8.5).

## 7. TBO's own hotel list

The hotel model, trained on open data only, was applied to TBO's Dubai and Delhi lists by [scripts/build/tbo_hotels.py](../scripts/build/tbo_hotels.py).

At the 99 % bar, the 10,938 codes the run reads become 10,694 hotels: 244 codes are extra copies of a hotel that is already listed (204 in Delhi, 40 in Dubai). On top of the model, 14 pairs above the bar are kept apart by rule (different booking-site pages 8, flat 3, tower 1, address 1, postcode 1), and 108 pairs are joined by the chain rule.

What each step adds at the strict bar ([ablation_tbo.json](../reports/models/ablation_tbo.json)):

| Step | Extra codes found |
|---|---:|
| the exact same name within 200 m, no model | 157 |
| the model alone | 164 |
| the model with the name and address rules | 150 |
| the same plus the chain rule (in use) | 244 |

On TBO's list at the strict bar, then, the model alone finds about as many copies as equal names do, and the chain rule takes the count from 150 to 244. The model's advantage over string methods is measured on open data at the 95 % setting (section 5.9).

In the second blind set, the AI judges saw 80 of the hotel joins and called all 80 right (range 93 % to 100 %), and called right every chain-rule join they saw (range 89 % to 100 %). These are AI judges, not people. Of 40 close pairs that Canon kept apart, they called 10 one hotel.

The second look read the 6,807 uncertain pairs that no rule had settled. None reached the 99 % bar, so it joined nothing by itself. At the 95 % bar it finds 224 more pairs likely to be one hotel; the AI judges had seen 7 of them and support all 7. These pairs are listed and stay two hotels, because nobody reviews them. For the same reason the 95 % setting, which would join 636 extra codes instead of 244, is not used. Phone numbers are weak evidence in this list: many entries carry a call centre's or a brand's number, and phones speak against half of the joins in use, which the AI judges support without exception.

## 8. Rooms: from thousands of names to a hotel's real rooms

### 8.1 Three levels in one string

| Level | From `DLX KING RM SEA VIEW - BB - 20% off spa` | Rule |
|---|---|---|
| Room | Deluxe Room | what a guest books; different rooms are never merged |
| Version | king bed, sea view | always shown, so two versions are never confused |
| Offer | breakfast, 20 % off the spa, price, refund terms | belongs to the offer; meals and cancellation make the rate plan |

Which words make a different room, and which only make a version, was measured: names that differ only in bed or view do not state different sizes more often than any two names of one room, while corner rooms, rooms with a terrace and "larger area" do.

### 8.2 Reading a name with rules

[`canon/rooms.py`](../canon/rooms.py) reads a room string with a lexicon of room words, abbreviations and common misspellings (`STD`, `STNDRD`, `SUPERIER`, `DLX`, `SV` for sea view):

```python
>>> p = parse_room("DLX DBL SV - BB - NRF")
>>> p.room_class, p.beds, p.view, p.board, p.refundable
(('deluxe',), ('double',), 'sea', 'BB', False)
```

[`canon/roomgroup.py`](../canon/roomgroup.py) first strips the offer text ("15% off on F&B", "non refundable") from each name, and the rules then fill slots: room type, class, bedrooms, beds, view, capacity and special features. A name that does not say which room it is ("Room", "Run of House") is marked unspecified and never guessed. A string the lexicon cannot place cleanly is flagged by its left-over words and a confidence; nothing in this step calls a model.

### 8.3 The room model

Names that state the same facts start out in one group. A second LightGBM model then decides whether two differently worded groups are the same room. Its 25 features compare the slots (same type? same class? same number of bedrooms?), the word overlap and the size of the hotel's room list. Each word is also weighed by how well it separates *this hotel's* rooms, because "gold" is decoration in one hotel and a club floor in another.

It was trained on the photo-and-size labels of the training hotels (33,922 pairs) and tested on 13,068 pairs from hotels it never saw. Half of the negative pairs are random pairs of the hotel and half are the pairs with the most similar names, because random pairs are too easy.

| Method | Average precision |
|---|---:|
| the same model plus our fine-tuned e5 encoder | 0.895 |
| Canon's room model: rules and hotel context (in use) | 0.870 |
| Jaro-Winkler | 0.682 |
| fuzzy token set | 0.559 |
| e5-base embeddings, as downloaded | 0.512 |

The facts read by the rules carry the model: without them, average precision falls from 0.870 to 0.745 ([ablation_rooms.json](../reports/models/ablation_rooms.json)). Stripping the offer text first is worth about half a point. The per-hotel word weighting and the misspelling repair, on the other hand, have no measurable effect on these test pairs.

### 8.4 Grouping a hotel's names

Groups are built bottom-up by **average-link clustering**: the two most similar groups are merged first, then the next two, until the model's probability falls below a stopping point of 0.7. Two groups are never merged across a contradiction: a different room type, a different number of bedrooms or guests, class words that differ or are stated on one side only, stated sizes more than 20 % apart, or a telling fact on one side only (studio, shared bathroom, private pool, day use, triple, terrace and others).

These rules do real work. On 3,068 hotels grouped by models that never saw them, 7.3 % of the joins are contradicted by photos or sizes with all rules on, 11.3 % without the telling facts and 15.8 % with no rule at all ([ablation_rooms.json](../reports/models/ablation_rooms.json)).

The stopping point was chosen on other hotels than the test hotels, by a rule in [scripts/train/room_choose.py](../scripts/train/room_choose.py). A first version of that rule, a fixed 8 % limit with no minimum count, picked a setting that joined almost nothing and was replaced; the test hotels are scored only with the setting finally chosen.

The "triple" rule shows why the rules lean on evidence. The AI judges, reading text only, would join 17 of the 18 such pairs they saw, but in the training hotels the stated sizes of such pairs are more than 20 % apart in 32 % of the cases, against 8 % for pairs that differ in no such fact. So they stay apart, and some rooms are shown twice; the other way round, a guest who booked three beds could get a room with one.

### 8.5 Why the language-model versions are not used for rooms

The fine-tuned e5 encoder scores better on pairs (0.895 against 0.870), but pair scores only cover names that carry photos and sizes. On whole test hotels, grouped without photos or sizes and then checked, the version in use had 9 of 121 checkable merges contradicted (7.4 %, range 4 % to 14 %), and the encoder version 12 of 111 (10.8 %, range 6 % to 18 %). Names that say exactly the same words already state two clearly different sizes in 8.6 % of the cases (147 of 1,700), a noise floor caused by mistyped sizes. With this few checkable merges neither version can be told apart from the other or from the noise, so the simpler one stays: it needs no GPU and treats a name it has never seen like any other.

The second-look idea of section 6 was also tried for rooms, under a rule written before the test: more joins proved by photos, and no rise in the share of contradicted joins. The room judge proved far more joins by photos (1,093 against 202), but its contradicted share was 8.6 % against 7.3 %, with a range of the difference from −2.0 to +4.4 points. That fails the rule, so it is not used. Because the range includes zero, the honest reading is "not proven better", which is weaker than "proven worse".

One finding along the way: only 601 of the 53,100 room labels in use were pairs that Canon's rules allow to be joined at all. Labels on the pairs that matter helped more than any language model did.

### 8.6 A verdict for every room group

[`canon/verify.py`](../canon/verify.py) checks every room group of every hotel against the evidence the model never saw, and a fixed rule acts on each verdict:

| Verdict | What the evidence says | What happens |
|---|---|---|
| photos | the names differ in wording, and shared rare photos tie them together | one category |
| facts | every name states the same room facts | one category |
| sizes | different wording, and the stated sizes agree within 8 % | one category |
| names only | different wording, and nothing to check with | one category, if the model was sure enough |
| conflict | sizes more than 20 % apart, or more than 8 % apart with two full photo sets that share nothing | the merge is undone: two categories |
| two sizes | every name says the same, but two sizes more than 20 % apart are stated | one category showing the range of sizes, because no name could tell a guest which is meant |
| single | one name only | nothing to check |

Nothing waits for a person.

### 8.7 The catalogue's verdicts

TBO's catalogue holds about 226,000 distinct room names in 6,596 hotels ([room_evidence.json](../reports/models/room_evidence.json)):

| Verdict | Room groups | Names |
|---|---:|---:|
| same room facts in every name | 20,052 | 147,166 |
| different wording, proved by shared photos | 174 | 1,385 |
| different wording, stated sizes agree | 119 | 1,035 |
| different wording, nothing to check with | 2,051 | 11,781 |
| same words, two sizes stated | 596 | 12,461 |
| one name, nothing merged | 23,467 | 23,467 |

Four groups that joined different wording were contradicted by sizes or photos, and the rule split them. 28,705 names state no room type and are shown as the supplier wrote them. Only 1.1 % of the names are proved by photos or sizes, so in most groups "evidence" means that the names state the same facts.

### 8.8 Rate plans

Inside a room category, offers differ by meals and cancellation, so those two make the rate plan ([`canon/plans.py`](../canon/plans.py)). Suppliers write terms in fields ("BreakFast", "BB", "Bed & Breakfast", refundable yes or no) or only inside the room name ("EXEC STE - BB - NRF"). A field counts before the name, because the field is what gets booked. Terms nobody states are shown as not stated: "without breakfast" is never read as breakfast, "partially refundable" is not free cancellation, and breakfast for two is not breakfast for three guests. The date until which cancelling is free comes from the supplier's own policy and is shown with the offer.

## 9. At search time

### 9.1 What happens to each offer

[`canon/serve.py`](../canon/serve.py) takes every supplier's answer to one search and, for each offer:

1. looks up the hotel code, to find the Canon hotel;
2. looks up the room name, to find the room and version;
3. reads the meals and cancellation terms, to find the rate plan;
4. adds the offer to its line, with the best price in front and every other supplier behind it.

A room name not yet in the dictionary is read by the rules once: it is placed if its facts match a known room, shown under its own name if they do not, and handed to the next offline run. An unknown hotel gets its own card. The tables are plain data, so they can be copied to as many machines as the load needs, and those machines never have to talk to each other.

### 9.2 Speed

On one core of a laptop (Intel i5-13420H), merging and writing the first page of results, without the time spent waiting for suppliers ([serve.json](../reports/models/serve.json)):

| Search | Offers | Hotel cards | Room blocks | Rate-plan lines | Median |
|---|---:|---:|---:|---:|---:|
| TBO, all of Dubai | 3,029 | 634 | 1,220 | 2,192 | 9.9 ms |
| 5 suppliers, whole city (simulated) | 68,155 | 6,085 | 14,971 | 34,204 | 152.8 ms |
| 20 suppliers, whole city (simulated) | 272,205 | 6,596 | 23,961 | 63,757 | 437.0 ms |
| 70 suppliers, whole city (simulated) | 952,410 | 6,596 | 33,246 | 92,059 | 1,272.8 ms |

These are the times once the room names of an answer have been seen. The rules read a new name once: the first time, when every new name still has to be read, TBO's Dubai answer takes 257 ms. The laptop was 18 % busy with other work just before the timing.

### 9.3 Do live offers land in the dictionary?

The dictionaries are built from static content before any search. In one saved live search per city:

| City | Offers | Known room, known wording | Known room, new wording | New room | No room type stated | Hotel without a room list |
|---|---:|---:|---:|---:|---:|---:|
| Dubai | 3,029 | 17.1 % | 72.1 % | 1.9 % | 8.0 % | 0.9 % |
| Delhi | 2,117 | 10.5 % | 83.1 % | 2.2 % | 3.6 % | 0.6 % |

Most live room names are worded differently from the static list while stating the same facts as a known room, which is why rules read every new name.

### 9.4 Simulated suppliers

TBO's test search returns one merged stream and never names a supplier, so a search across many suppliers cannot be observed. The demo simulates the other suppliers ([app/engine.py](../app/engine.py)): each one sells a random part of the same hotels under its own codes, with room names taken from that hotel's real TBO list, prices near the real ones, and meals and cancellation written its own way. The hotels and room names are real; who sells what at which price is invented. Every number with more than one supplier is marked simulated.

## 10. Scale and cost

### 10.1 The world run

All 3,876,097 open lodging records went through one process on a Kaggle CPU machine with 4 threads and 31 GB of memory, no GPU, with the tree model alone ([scale.json](../reports/models/scale.json)):

| Records | Candidate pairs | Seconds | Memory (GB) |
|---|---:|---:|---:|
| 100,000 | 172,486 | 2.9 | 7.0 |
| 1,000,000 | 1,587,990 | 32.3 | 7.8 |
| 3,876,097 | 6,145,228 | 133.8 | 10.9 |
| 11,628,291 (two simulated suppliers added) | 31,615,047 | 971.9 | 17.1 |

Time grows roughly in step with the number of records, because blocking keeps the work for each record local. The run ends with 3,661,008 hotels. A new supplier's list is matched against the finished index without redoing it: 100,000 new records take 4.57 seconds, and 1,000 take 0.97.

### 10.2 What it costs

Every model runs on machines TBO would control, so there is no paid API and no fee per call.

- The second look costs $0.12 per million pairs on a rented T4, or $0.17 for the uncertain pairs of the whole world run. Without a GPU, those pairs take 9.6 hours on a laptop CPU, 2.7 % of a 15-day refresh.
- A full world rebuild with both models at every 15-day refresh comes to about $4.36 of compute a year at AWS on-demand prices. This is an estimate, and people, storage and data transfer are not in it ([market_impact.json](../reports/models/market_impact.json)).
- The search merge comes to about $0.167 of compute per million searches, also an estimate.

## 11. Beside a mapping vendor

The full page is [docs/market.md](market.md), with a source for every outside fact.

### 11.1 Why TBO would run Canon at all

Hotel mapping is sold by specialist vendors, and TBO renewed its hotel-mapping partnership with Vervotech in May 2026. Vervotech's own pages claim "99.998% at scale" and 400+ suppliers; an industry overview of March 2023 gives GIATA's claim as 99.998 % and its size as about 124 million booking codes. Those are the vendors' own claims, and the pages do not say what the figures were measured against, so they cannot be set beside Canon's numbers. On Canon's side: at the strict setting it finds about half of the true pairs (48.5 % with the second look), it has seen one real supplier, and it has no content team by design.

So Canon runs beside the vendor: it checks the vendor's joins at every refresh and adds the room and rate-plan layer at search time.

### 11.2 Hotel IDs that survive a rebuild

Union-find labels each hotel with a row position, which changes whenever a supplier file adds, drops or reorders a record. Bookings, room dictionaries and reports all key on the hotel ID, so the ID has to carry over between builds. [`canon/stable_ids.py`](../canon/stable_ids.py) gives each new group the old ID it shares the most supplier codes with, strongest pairs first and one ID per group. A group with no old ID gets a new one made from a hash of its smallest code. IDs are never issued twice, and a retired ID points to the hotel that now holds most of its codes.

On Dubai's 5,187 open records, with a simulated 5 % refresh and a stand-in matcher (what is tested is the naming, not the matching), 0.68 % of codes change hotel ID, against 93.8 % with the old row-position labels and 2.8 % with "smallest supplier code" labels, and no old ID comes back naming another hotel, against 2,843 with the old labels ([stable_ids.json](../reports/models/stable_ids.json)). The refresh is simulated. A run on two real Overture releases is prepared in [kaggle/stable_ids/](../kaggle/stable_ids/) and has not been run yet.

### 11.3 The shadow check

At every refresh, on TBO's own machine, Canon would compare the vendor's export (supplier code → vendor property) with its own hotels, code by code, and fixed rules would settle every disagreement ([`canon/crosswalk.py`](../canon/crosswalk.py)):

| When the two disagree | TBO's page shows |
|---|---|
| they agree | the vendor's card |
| the vendor joins two codes, a Canon rule says apart | the codes split onto their own cards |
| the vendor joins, Canon keeps apart, no rule | the vendor's join |
| Canon joins two vendor properties | no change; the pair is listed for the vendor |
| a code the vendor has not mapped yet | the card where its Canon hotel's other codes went, or a card of its own |
| a code Canon has no record of | the vendor's card |

On a synthetic vendor table with planted errors ([crosswalk.json](../reports/models/crosswalk.json)): 40 of 40 rule-breaking joins were split, 20 of 20 wrong joins that no rule forbids were left as the vendor has them (the cost of having no review queue), 40 of 40 missed joins were listed for the vendor, and 45 of 103 unmapped codes were placed with their hotel's other codes. No real vendor file has been read. The script for TBO's machine is [scripts/build/shadow_check.py](../scripts/build/shadow_check.py).

### 11.4 The business case

Measured on TBO's whole Dubai answer, 3,029 offers become 2,192 rate-plan lines, 27.6 % fewer lines for an agent to read, under 634 hotel cards and 1,220 room blocks. With simulated suppliers the share of hotel cards removed grows: 55.4 % with 5 suppliers, 87.9 % with 20 and 96.5 % with 70.

No revenue, conversion or saving is claimed, because none is measured. What TBO could compute with its own numbers is the cost of the wrong-hotel bookings the shadow check prevents in a year: about 24.33 × R × w × b × c. Here 24.33 is the number of 15-day refreshes in a year, R the codes a Canon rule splits off at each refresh, w the share of those that are truly different hotels, b the bookings per code per refresh and c the cost of one wrong booking ([docs/market.md, section 6.4](market.md#64-what-tbo-can-compute-with-its-own-numbers)).

## 12. The software around the models

### 12.1 Where things are

| Folder | What it holds |
|---|---|
| `canon/` | the library: hotels (`scale.py`, `address.py`, `pair_llm.py`), rooms (`rooms.py`, `roomgroup.py`, `plans.py`, `verify.py`), search time (`serve.py`), IDs and the vendor check (`stable_ids.py`, `crosswalk.py`), TBO's client (`tbo.py`) |
| `scripts/` | downloads, builds, training and report scripts |
| `kaggle/` | the runs that need more memory or a GPU than the laptop has |
| `reports/` | results: JSON files written by the runs, and Markdown pages generated from them |
| `app/` | the demo app |
| `web/` | the public website |
| `tests/` | automated tests |
| `docs/` | architecture, market, TBO's API, what others did for the second look, and this guide |
| `submission/` | what was handed in for each round, with the code that builds it |
| `data/` | local only and never committed: downloads, intermediate files and TBO's catalogue |

### 12.2 Tools, and why each one

| Tool | What it is | What Canon uses it for |
|---|---|---|
| Python 3.12 | the main programming language | the library, the scripts and the app's server |
| NumPy, pandas, PyArrow | arrays, tables, and the Parquet file format | data moves between scripts as Parquet files, a compressed column-wise table format |
| Numba | compiles Python loops into machine code | blocking and pair features over millions of records |
| LightGBM | gradient-boosted trees | the hotel model, the room model and the stackers |
| DuckDB | an SQL database that runs inside the program and reads Parquet directly | cleaning names and filtering large downloads |
| RapidFuzz | fast string similarity | the string baselines and the cheap control |
| scikit-learn | standard machine-learning helpers | metrics and the logistic-regression baseline |
| PyTorch, Hugging Face Transformers, PEFT | deep learning | training and running the language models; LoRA comes from PEFT |
| pytest | runs automated tests | the 145 tests |
| PptxGenJS (Node.js) | builds PowerPoint files from code | the Round 2 deck |
| Pyodide | Python compiled to run inside a web browser | the live demo and the website's try-it box run Canon's own code in the visitor's browser |
| Vercel | hosting for static websites | publishes the website on every push to `main` |
| Kaggle | free cloud notebooks with CPUs and GPUs | the world run and the language-model training |

### 12.3 Two Python environments

An environment is a folder holding one Python and the exact library versions a project needs, so that two projects on one machine do not disturb each other. Canon has two:

- `.venv`, from `requirements.txt` and `requirements-pipeline.txt`: the library, the app and the builds;
- `.venv-llm`, from `requirements-judge.txt`: PyTorch and the language model.

The split keeps PyTorch out of Canon itself. Only the offline second look needs it, and the code that runs at search time stays small.

### 12.4 Kaggle

Kaggle runs notebooks ("kernels") on its own machines. Canon's kernels are built by a script that pastes the repository's own modules into one file ([kaggle/scale/build.py](../kaggle/scale/build.py), [kaggle/pair_llm/push.py](../kaggle/pair_llm/push.py)), so the cloud runs exactly the committed code. The kernels work on open data only, and no TBO data goes there.

- `kaggle/scale`: the world benchmark, on a CPU machine.
- `kaggle/pair_llm`: exporting the labelled pairs, then training and scoring the judges on GPUs.
- `kaggle/stable_ids`: hotel-ID churn between two real Overture releases, ready but not yet run.
- The other folders hold Round 1's experiments.

### 12.5 The demo app

[`app/`](../app/) runs in two versions. The live demo at https://voyage-story-demo.vercel.app/demo/ works on open data and runs entirely in the visitor's browser. The full app is a small web server on the user's own computer that answers only there, at http://127.0.0.1:8770/, and works on TBO's catalogue. Both have four tabs:

- **Search**: a saved or live TBO search on a chart of the city, where every hotel stands as its cheapest price, with a slider up to 70 suppliers (the extra ones simulated). A hotel's page shows what the suppliers sent on the left and each room category once on the right, with one line per rate plan and a thread from every offer to its line.
- **How cases are settled**: the verdict for every room group, one square per room, and the evidence behind each.
- **Try your own names**: paste room names and see them read and grouped.
- **Scale and accuracy**: the benchmarks. In the full app, press Start to match 905,000 real open hotel records on your own machine and watch the matches light up on the map.

The full app needs `data/`, which holds TBO's catalogue and is not in the repository. It can only read from TBO: nothing in it can book.

Without `data/` the same command, `python app/server.py`, starts the version on open data. Its 647 hotels in Dubai are real and come from Overture Maps, OpenStreetMap, Wikidata and Wikivoyage. The suppliers, their room names, room sizes and prices are invented, and the pages say so. Their room dictionaries were built by Canon's own code ([`app/build_open.py`](../app/build_open.py)). In the browser, Python itself is loaded through Pyodide and runs the same files.

The charts of Dubai and Delhi are in `app/static/map/`; `app/build_charts.py` draws them from OpenStreetMap and Overture Maps.

### 12.6 The website

https://voyage-story-demo.vercel.app tells the story in six sections: Dubai's duplicate listings, the problem, the method, a box to try any room names, the proof, and what it means for TBO. It is plain HTML, CSS and JavaScript with no build step, in [`web/static/`](../web/static/). Every figure on it comes from `numbers.json`, which [`web/build_site_data.py`](../web/build_site_data.py) copies from `reports/models/*.json`, so no number is typed by hand. Hotel names and positions on the page are open data, room names and prices are invented and tagged so, and TBO's catalogue appears as counts only. The try-it box runs exact copies of Canon's room code in the visitor's browser through Pyodide, and a test fails if those copies ever differ from the originals.

### 12.7 Tests and reproducibility

- `python -m pytest -q tests` runs 145 tests covering the hotel matcher, the address and chain rules, the room parser and grouping, the evidence rules, rate plans, the search-time merge, stable IDs, the shadow check and the demo on open data. They need no data.
- Reports are generated from the result files ([scripts/figures/round2_report.py](../scripts/figures/round2_report.py)), the website copies its numbers from them, and the deck reads every number from them through one register that a checker reads again.
- [scripts/twice.py](../scripts/twice.py) runs a build twice and accepts its output only when both runs agree, which guards against silent memory errors on a faulty machine. That only works with deterministic code, so LightGBM runs in deterministic mode and sorts are stable.

### 12.8 The submission

[submission/round2/](../submission/round2/README.md) holds the 10-slide deck and the supporting documents, both built by code, and a guide to the video. [CLAIMS.md](../submission/round2/CLAIMS.md) lists every claim on the slides and in the video, with its source file and the qualifier it carries. The deck generator stops if a number is not registered, and `check_deck.py` reads every number again from its source and from the rendered PDF.

## 13. How the project was built

### 13.1 Timeline

| Date (2026) | What happened |
|---|---|
| 4 Nov | Research on the problem statements; Multi-Supplier Optimization chosen |
| 14 Nov | Public datasets tried and downloaded ([reports/data-sources.md](../reports/data-sources.md)) |
| 20 Nov | Round 1 handed in: a two-slide deck, a video and a validation demo, on open data in 12 city boxes (327,856 listings), covering hotels, rooms and tours |
| Round 2 | The scope: hotels and rooms only, no manual review queue, a working demo, scale to millions, validation, performance and cost |
| 14 Dec | TBO's API documentation read, with the staging access TBO gave the teams ([docs/tbo_api.md](tbo_api.md)) |
| 16 Dec | Canon's decisions as of this day drawn for the first blind AI-judge set (400 pairs) |
| 19 Dec | Rules fixed against the kinds of mistakes the judges showed. A second blind set of 400 new pairs was then drawn from the corrected Canon |
| 20 Dec | The second look: protocol written, judges trained on Kaggle, test opened once, added to Canon |
| 21 Dec | Market work: the vendors' public claims, stable hotel IDs, the shadow check, the business-impact file |
| 22 Dec | Round 2 deck redesigned with the market work |
| 24 Dec | Round 2 closes |

The repository's git history starts on 3 Nov 2026 and shows each of these steps.

### 13.2 How the work was done

A few habits shaped every part:

- **Truth that the model never reads.** Phones and websites for hotels, photos and sizes for rooms. They are never features.
- **Held-out regions and hotels.** Split by map tile and by hotel, with thresholds chosen on a separate part.
- **Rules before results.** What "better" means was written down before a test set was opened, and later changes are logged with the reason.
- **Controls beside every new model.** The cheap control showed that most of the second look's gain needed no language model.
- **No number typed by hand.** Reports, website and deck all read the result files.
- **Simulated is always marked.** Anything with more than one supplier, and the hotel-ID refresh, carries the word.
- **TBO's data as counts only** in anything public.

### 13.3 Round 1 and what changed

Round 1 proposed a wider system: a product graph with typed relations (same, variant, includes, different) over hotels, rooms and tours, offer arbitration by supplier reliability, and ranking. It was measured on open data in 12 city boxes, with weak labels and a queue for human review. Round 1's accuracy figures are not compared with Round 2's, because the truth and the data changed. Its records are in [reports/models/README.md](../reports/models/README.md).

For Round 2 the scope narrowed to hotels and rooms, done well: the world's open lodging data instead of 12 cities, TBO's real catalogue and live search, truth that no model reads, held-out tiles and hotels, blind AI judges, no manual review, and a working app.

### 13.4 Tried and left out

| Tried | Result | Decision |
|---|---|---|
| e5 embeddings for hotel names | average precision 0.943 against 0.975 for the tree model, on a sample of 20,000 pairs | not used |
| Qwen3-Reranker-4B as the judge itself | accurate, but 22 pairs a second on a T4 | kept as the teacher only |
| bge-reranker-v2-m3, Qwen3-Reranker-0.6B, xlm-roberta-base and mmBERT-base as the judge, as downloaded or trained | on the development tiles the fine-tuned 4B was best by a little, and mmBERT-small taught by it was level with it | not used |
| fine-tuned e5 room encoder | better on pairs, no better on whole hotels | kept as a benchmark |
| a language-model judge for rooms | failed the rule written before the test | not used |
| the 95 % setting for TBO's list | more joins, but nobody would review them | the 99 % setting is used |
| the first rule for the room stopping point | picked a setting that joined almost nothing | replaced; the test hotels were scored only with the final rule |

One correction was published openly: the second look's extra pairs in TBO's list were first reported as 244, before Canon's rules had been asked about every one of them. With every rule asked, 16 are forbidden by a rule and 4 are already one hotel through another code, so 224 remain.

## 14. What is not claimed

- **One real supplier.** TBO's test system returns one merged stream; every other supplier is simulated: real hotels and room names, invented sellers and prices.
- **AI judges are not people.** The independent check is by AI models, and one person on 117 room pairs; the person judged room pairs only.
- **The truth has errors.** Phones, websites, photos and sizes are imperfect labels, so precision figures are lower estimates.
- **Strict-setting recall.** At 99 % precision Canon finds about half the true pairs (48.5 % with the second look).
- **Thin room evidence.** Only 1.1 % of room names are proved by photos or sizes.
- **Not in production.** The search merge was timed on one laptop core, on a saved TBO search and on simulated ones, not under TBO's load.
- **Simulated refresh, synthetic vendor table.** The hotel-ID results come from a simulated refresh, and the shadow check was tested on synthetic vendor tables only.
- **No money figures.** No revenue, conversion or saving is measured. The $4.36 a year is a compute estimate without people, storage or transfer.
- **No comparison with the vendors' accuracy.** Their test sets are not described, so Canon is called neither more nor less accurate.
- **Designed, not built.** Payment terms, supplier reliability, ranking, images and sightseeing.

## 15. Questions people ask

**Why not just compare names with fuzzy string matching?** Because the best of those methods finds 79.7 % of the true pairs at 95 % precision, against 88.7 % for Canon's model and 94.1 % with the second look (section 5.9).

**Why not ask a large language model about every pair?** Cost and speed. The world run has 6.1 million candidate pairs and TBO refreshes every 15 days. The tree model scores all of them on CPUs in about two minutes, and only the uncertain 22.7 % go to a small model of our own, offline.

**Why LightGBM?** The features are tabular, boosted trees are strong on tabular data, it runs on CPUs, and a run gives the same answer every time. A logistic regression on the same features loses 3.92 points of recall.

**Why are phones and websites not features, when they are such good evidence?** Because they are the labels. A model that read them would be graded on its own input.

**Why split by map tile and not at random?** Neighbouring hotels share words, chains and errors, so a random split lets the model see the test area and inflates the score.

**Why join TBO's list at 99 % precision and not 95 %?** Nobody reviews the joins, and a wrong merge sells the wrong hotel. The 95 % setting is used to compare methods, not to merge without a person.

**Why does nothing wait for a person?** With millions of hotels nobody could keep up with a review queue. Every case is settled by a fixed rule from the evidence.

**What happens to a room name Canon has never seen?** The rules read it at search time; it joins a known room if its facts match and is shown under its own name otherwise, and the next offline run learns it.

**Does any of this slow down a search?** The merge for TBO's whole Dubai answer takes 9.9 ms on one laptop core, with no model and no network call. The very first time it takes 257 ms, because the rules read each new room name once.

**Why not replace Vervotech?** TBO renewed with Vervotech in May 2026, and the vendor connects hundreds of suppliers, while Canon has matched one real supplier so far. So Canon checks the vendor's joins by fixed rules and adds the room layer.

**Is any TBO data public?** The repository, the slides, the website and the live demo show counts only. The video shows the app on TBO's answer for Dubai, hotel names and photos included. TBO's catalogue is not in the repository, training and builds on it ran on the team's laptop, and two files of 400 pairs went to outside AI models for the blind check.

**Which AI tools helped build it?** Canon itself calls no outside AI service. The code, reports and submission documents were written with help from Claude Code (Anthropic), and outside AI models served only as the blind judges of section 4.5.

## 16. Glossary

| Term | Meaning |
|---|---|
| API | a way for one program to call another over the network: TBO's API answers requests for hotels and searches |
| Average precision (AP) | area under the precision-recall curve; one number for all thresholds |
| Average-link clustering | merging groups bottom-up, by the average similarity between their members |
| Bar | the probability threshold above which a pair is joined |
| Bed bank | a company that holds contracts with many hotels and resells their rooms |
| Blocking | picking a few candidate pairs per record, so that not every pair is compared |
| Board, BB | the meals sold with a room; BB is bed and breakfast |
| Bootstrap range | a confidence range from resampling the test set many times |
| Canonical hotel | Canon's one hotel behind several supplier codes |
| Cross-encoder | a model that reads two texts together and outputs one score for the pair |
| Distillation | training a small model to imitate a larger one's outputs |
| Gradient-boosted trees | many small decision trees, each correcting the errors of those before |
| Held out | kept out of training, and used only for testing |
| Hotel code | a supplier's own identifier for a hotel |
| Kaggle kernel | a notebook or script that runs on Kaggle's cloud machines |
| Label smoothing | moving hard 0 and 1 labels slightly towards the middle, so that a model is less overconfident |
| LoRA | fine-tuning that trains small low-rank adapter matrices and leaves the large model's own weights frozen |
| Mapping vendor | a company that sells hotel and room matching across suppliers, such as Vervotech or GIATA |
| Map pin | a hotel's latitude and longitude |
| Parquet | a compressed file format that stores a table column by column |
| Rate plan | one way of selling a room: meals and cancellation terms |
| Reranker | a model that scores how well a text matches a query |
| Shadow check | running beside a live system and comparing, without taking over its decisions |
| Stable ID | a hotel ID that stays the same from one build to the next |
| Stacker | a second model that combines the scores and features of other models |
| Staging | a test copy of a live system |
| Static content | what a supplier says about its hotels: names, addresses, pins, photos, room lists |
| Supplier | a company that sells hotel rooms to TBO |
| Union-find | a data structure that tracks which items belong to one group as pairs are joined |
| Veto | a rule that forbids a join whatever the model's score |

## 17. Where to read more

| To learn about | Read |
|---|---|
| How to run the app | [README.md](../README.md#the-demo-app) |
| How to rebuild every result | [docs/rebuild.md](rebuild.md) |
| The architecture in short | [docs/architecture.md](architecture.md) |
| Every Round 2 result, with what it was measured against | [reports/round2_results.md](../reports/round2_results.md) |
| The second look, its protocol and its costs | [reports/models/pair_llm.md](../reports/models/pair_llm.md), [pair_llm_protocol.md](../reports/models/pair_llm_protocol.md) |
| Every model, Round 1 included | [reports/models/README.md](../reports/models/README.md) |
| Data sources and licences | [reports/data-sources.md](../reports/data-sources.md) |
| TBO's API, as Canon uses it | [docs/tbo_api.md](tbo_api.md) |
| The market, vendors and the business case | [docs/market.md](market.md) |
| Every claim, its source and its qualifier | [submission/round2/CLAIMS.md](../submission/round2/CLAIMS.md) |
| What others did, read before the second look was built | [docs/second_look_research.md](second_look_research.md) |
