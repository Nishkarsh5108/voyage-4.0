# Round 2 video: script and shot list

About 4 min 25 s, around 650 spoken words. The video follows the deck (`Canon_Round2.pptx`) and puts the demo app in its middle, as the finale will: problem → method → demo → proof → business case → beside the vendor.
Every number spoken below is a number of the deck: `tools/check_deck.py` checks each one against the register the deck is built from (`data/deck_numbers.json`). The speaker notes of each slide carry the same numbers with their qualifiers.

**This video shows TBO's hotel names and photos** (the search and hotel pages). Upload it to Unstop only. It is not committed to the public repository: `submission/round2/*.mp4` is in `.gitignore`.

## Before recording

- Start the app from the repository root: `.venv\Scripts\python.exe -X utf8 app\server.py`, then open `http://127.0.0.1:8770/` in Edge or Chrome at 1920 × 1080, zoom 100 %. Wait until the header shows the catalogue counts: loading takes about 20 s. The header counts every TBO code; the deck counts the codes with a map pin, so the header's figures are a little higher.
- Open the deck in PowerPoint's slide show (or the PDF full screen) in a second window, and switch with Alt + Tab.
- On the Search tab, keep **Prices: Saved TBO answer**. It needs no network and always gives the same answer. "Live from TBO" works too, but staging is slow and thin.
- Do one silent run first. Move the cursor slowly; the viewer needs a second to read each line.
- The app marks every simulated supplier as simulated. Keep those notes in frame.
- Nothing else on screen: no editor, no terminal with paths, no credentials.

## Shot list and narration

| Time | Screen and action | Say |
|---|---|---|
| 0:00 – 0:12 | **Slide 1**, the cover. | "This is Canon, our Round 2 prototype for TBO's multi-supplier problem: one card per hotel, one block per room, and one line per rate plan, across every supplier." |
| 0:12 – 0:40 | **Slide 2.** Point at the dek (the quote), then along the strip, then at "What a mistake costs". | "TBO's own API guide makes de-duplication mandatory for certification, and the duplicates are already in TBO's catalogue. In Dubai, 213,115 room entries sit over 2,788 hotels, and one hotel lists 3,017. No hotel has that many kinds of room. And the two mistakes do not cost the same: a missed join shows a room twice; a wrong join books a guest into the wrong room, and that is a refund." |
| 0:40 – 1:00 | **Slide 3.** Left to right along the offline row, then down across the dashed line. | "So Canon does the heavy work offline, on static content, which TBO's guide refreshes every 15 days. It matches hotels, reads room names, checks every group against photos and sizes, and writes two tables. At search time there is no model and no network call: TBO's whole Dubai answer, 3,029 offers, is grouped in 9.9 milliseconds on one laptop core." |
| 1:00 – 1:30 | **App, Search.** City Dubai, Prices "Saved TBO answer", suppliers slider at one, **Search**. Move down the list on the right: each hotel points at its place on the chart. Drag the slider to 70 and let go: the search runs by itself and all the offers pour onto the chart. Point at the note beside the slider that says 69 suppliers are simulated. | "Here is the working app, on a saved answer from TBO's staging API for the whole of Dubai: one card per hotel. TBO's search returns one merged stream and never names a supplier, so for more suppliers we simulate them, on the same hotels and their real room names. With 70 suppliers each hotel still appears once, and the merge time is on screen. This run shows speed and the page; the matching itself is tested on TBO's own catalogue and on open data." |
| 1:30 – 2:00 | **Open a hotel** with a click in the list or on the chart, best one with many rooms. Click "As suppliers sent it", then "Canon": the lines fly to their rooms. Point at one room block and its rate-plan lines, and at the threads that lead to them. | "Open a hotel. This is what suppliers sent: one line per offer, in each supplier's own words. Canon turns it into room categories, with bed and view, and inside each category one line per meals and cancellation." |
| 2:00 – 2:15 | Click **"Why are … names one room?"** on a block with several names. | "Every block can say why it is one room. Here the names state the same facts, and no photo or size speaks against them. A fixed rule acts on that evidence; nobody has to review it." |
| 2:15 – 2:35 | **Tab "Try your own names".** Leave the example as it loads. Point at `STANDARD`, `STNDRD`, `STD`, then at `EXEC STE - BB - NRF`. | "You can paste your own names. The mentor's example: STANDARD, STNDRD and STD are one room. EXEC STE, BB, NRF is the executive suite, with breakfast, non-refundable: the rate terms come off the room name first." |
| 2:35 – 2:55 | **Tab "Scale and accuracy".** Press **Start** and wait: the map flies to the part where both sources have records, and the matches light up from west to east, amber where only the second look found them. | "And the hotel matching itself runs live on this laptop: Start matches open lodging records from Overture and OpenStreetMap, at the setting of slide 4, and shows how many joins the second look added and how many it removed." |
| 2:55 – 3:15 | **Slide 4.** The dot plot, bottom three rows. | "How good is it? On map tiles no model ever saw, with phones and websites as the truth, Canon finds 94.1% of the true pairs at 95% precision. The best text method finds 79.7%. Most of the gain comes from simple checks; our small language model adds the last half point, offline. TBO's list is joined at a stricter setting, 99% precision, where the first model finds 45.1%, level with fuzzy ratio: a wrong join costs a refund, so Canon pays for safety in missed pairs." |
| 3:15 – 3:30 | **Slide 6.** The bar of verdicts, then the three checks. | "Every room group gets a verdict from fixed rules. On test hotels, 7.4% of room merges are contradicted, no more than the 8.6% noise floor. Three AI judges, blind to Canon, and not people, judged 80 of 80 sampled hotel joins in TBO's list right. Of the close pairs Canon kept apart, they call 10 of 40 one hotel: Canon would rather show a hotel twice than join two." |
| 3:30 – 3:55 | **Slide 7**, then **slide 8**: the bars on the left, then the bill on the right. | "It scales: 3,876,097 real lodging records in 134 seconds on 4 CPU threads, no GPU. For TBO, on its Dubai answer an agent reads 28% fewer lines, and in TBO's two cities 10,938 codes become 10,694 hotels. A full rebuild at every refresh costs about $4.36 of compute a year, and the only language model costs $0.12 per million uncertain pairs." |
| 3:55 – 4:15 | **Slide 9.** The table, then down the shadow check. | "Why not just a mapping vendor? TBO keeps one: it renewed Vervotech in May 2026, and at the strict setting Canon finds about half the true pairs. So Canon runs beside it: at every refresh it checks each vendor join by fixed rules, and TBO turns it on city by city where the numbers hold." |
| 4:15 – 4:25 | **Slide 10.** | "What is measured, what is simulated and what comes next are on this slide. The code, every report and the app are in the repository. Thank you." |

## What you can and cannot say

The full list, with the file behind every rule, is section B of [CLAIMS.md](CLAIMS.md). In short:

**Say freely** (measured, with its truth named):

- 3.9 million real lodging records from open data matched in about two minutes on 4 CPU threads. Add "first model alone" if asked about the second look.
- 94% of true pairs at 95% precision on map tiles the model never saw, against 80% for the best text method. The truth is phones and websites, which no model reads.
- Most of the gain is the simple checks. Say so before anyone asks.
- 10,938 TBO codes become 10,694 hotels in Dubai and Delhi.
- Every room group gets a verdict, and a fixed rule settles it: nothing waits for a person.
- 9.9 ms for TBO's whole Dubai answer on one laptop core, with no model and no network call.

**Say only with the qualifier:**

- Anything with more than one supplier: "simulated, because TBO's search returns one merged stream".
- AI-judge figures: "AI judges, blind to Canon, not people".
- 7.4% contradicted: "on test hotels", and the noise floor beside it.
- $0.12 per million pairs: "on a rented T4 at on-demand price, offline only".
- $4.36 a year: "an estimate, compute only; people, storage and transfer not included". Never call it a saving.
- The shadow check: "tested on a synthetic vendor table with planted errors". Hotel IDs: "on a simulated refresh".
- The vendors' figures (99.998 %, 99.99962 %): "their own claim; the test set is not described".

**Do not say:**

- Any Round 1 number (Foursquare 0.917, 96% of renamed rooms, 88% against 58%, tours).
- "Caching", or "fewer supplier calls". Say "precomputed mappings of static content".
- "Human-validated", or any hotel accuracy against people.
- That payment terms, supplier reliability, ranking, images or sightseeing are built.
- That TBO's data never left the laptop. If asked: training and builds ran on the laptop; two files of 400 pairs went to outside AI models for the blind check.
- Any rupee or dollar figure for TBO's whole business.
- Any saving against TBO's vendor fee, or that Canon is more accurate than Vervotech or GIATA.
