# Round 2 video: script and shot list

About 5 min 40 s at a calm pace, around 750 words. The website leads, because it carries the whole method and it moves. Then the app runs on the laptop. Then the business case. Slides come in only where a number needs a chart: 2, 8 and 9.

| Part | On screen | Time |
|---|---|---|
| 1. The problem, the method, the proof | [The website](https://voyage-story-demo.vercel.app), slide 2 once | 0:00 – 2:35 |
| 2. The demo | The app on this laptop | 2:35 – 4:07 |
| 3. The business impact | The website's section 06, slides 8 and 9 | 4:07 – 5:42 |

<!-- team only -->

Need it shorter? Without the three rows marked *can go* it takes about 5 min 10 s.

**Upload it to Unstop only.** Part 2 shows TBO's hotel names and photos. The video is not committed to the public repository: `submission/round2/*.mp4` is in `.gitignore`.

## Before you record

1. **Start the app** from the repository root: `.venv\Scripts\python.exe -X utf8 app\server.py`. Wait until the header of the page shows the catalogue counts, 20 to 30 seconds. (The header counts every TBO code; the deck counts the codes with a map pin, so the header's figures are a little higher.)
2. **Open five tabs in one Edge or Chrome window, in this order:** the website, the app (`http://127.0.0.1:8770/`), and `Slide2.PNG`, `Slide8.PNG` and `Slide9.PNG` from the folder [qa](qa/), dragged into the window. Zoom 100 %, then F11 for full screen. `Ctrl + 1` to `Ctrl + 5` switch between them without a menu in the picture.
3. **Practise once without sound. Then restart the app,** give it a minute and reload its tab. It remembers the last run on "Scale and accuracy", so the button says "Run again"; after a restart it says "Start". In the first minute the app is still preparing and that run takes longer.
4. **In the app** keep Prices on "Saved TBO answer". It needs no network and always gives the same counts, the ones spoken below.
5. **The pointer:** in the website's opening keep it on the text at the left. On the map it opens a lens, and the lens covers the counter. In full screen, don't push it against the top edge: the browser's bar drops down.
6. **Nothing else on screen:** no editor, no terminal, no credentials.
7. **Record part by part.** Every part begins on another page, so nobody sees the cut.

In the tables, **Show** is what your hand does and **Say** is what you read out. Say the bold words slowly: they are the key terms, and the table after part 3 explains each one in plain words.

<!-- /team only -->

## Part 1. The website: the problem, the method, the proof

| Time | Show | Say |
|---|---|---|
| 0:00 – 0:11 | **Website, top of the page.** Don't scroll yet. Rest the pointer on the paragraph at the left. | Every dot here is a real hotel listing in Dubai. 5,187 of them. But many are the same hotel, listed again. |
| 0:11 – 0:24 | **Scroll slowly,** about 4 seconds. An orange line sweeps across the city. Stop when the counter says 3,893. | This is Canon. I scroll, and the duplicates join. Now it's 3,893. The buzzword is **entity resolution**: finding the records that are really the same thing. |
| 0:24 – 0:39 | **Scroll on to 02.** One click per step: Hotels joined, Rooms joined, Rate plans. Keep the tag "Rooms and prices invented" in view. | One search, 31 cards, but only 6 hotels. Canon joins the hotels, then the rooms, then the rate plans, so breakfast and free cancellation line up. The prices here are made up. The mess is real. |
| 0:39 – 0:55 | **Slide 2.** Point at "3,017 room entries for one hotel", then at "Wrong join". | In TBO's own catalogue, one Dubai hotel has 3,017 room entries. No hotel has that many kinds of room. And a wrong match can mean a refund, so Canon is **precision-first**: not sure, no merge. |
| 0:55 – 1:08 | **Website, click 03 Method.** Let the headline stand. Then scroll to 3.1: the black web of all pairs thins out to the orange one. | So how does it work? The heavy AI runs offline, before anyone searches. First, **geospatial** matching: a hotel is only compared with its neighbours. That skips 7.5 trillion comparisons. |
| 1:08 – 1:18 | **Scroll to 3.2.** Point at "Marina" in the text, then at the bars under "What moved the score". | Then a **machine learning** model scores each pair. It knows that the word Marina says almost nothing in Dubai Marina, and a lot in Delhi. |
| 1:18 – 1:30 | **Scroll to 3.3.** Point at the first pair: an Arabic name and an English one, score 0.07 before, 0.91 after. | Not sure? It looks again. Simple checks do most of that work, and our own **small language model** does the rest, even in Arabic. No paid API, no token bill. |
| 1:30 – 1:38 *can go* | **Scroll to 3.4.** Point at the first pair. | **Guardrails** handle the traps. Block 5 and Block 6 look alike, but they're two buildings, so they stay two. |
| 1:38 – 1:52 | **Scroll through 3.5, 3.6 and 3.7,** about 4 seconds each: a name in three colours, twelve names folding into five rooms, the rate plans. | Rooms are messier. Suppliers squeeze everything into one name, so Canon takes it apart: the room, the bed and view, the offer. Then it groups the rooms, with one line per rate plan. |
| 1:52 – 2:04 | **Scroll to 3.8.** The wall of squares. | Then it checks itself. Photos and room sizes the model never saw act as witnesses. Every match has a reason, and nobody approves it by hand. That's **explainable AI**. |
| 2:04 – 2:14 *can go* | **Scroll to 3.9.** Point at the first bar, 9.9 ms. | At search time there's no AI left to run, only a lookup. TBO's whole Dubai answer takes 9.9 milliseconds. That's **real time**. |
| 2:14 – 2:35 | **Click 05 Proof.** Point at 134 s. On "Is it right?" scroll down to the boxes and point at 94.1%. | Does it scale? The whole world, 3.9 million real records, in 134 seconds, with no GPU. Is it right? In places it never trained on, it finds 94.1% of the true matches at 95% precision. The best text matching finds 80%. |

## Part 2. The demo: the app on this laptop

| Time | Show | Say |
|---|---|---|
| 2:35 – 2:48 | **The app, Search page. Press Search.** The offers fly to their hotels and the big number counts down. | That's the method. Now the product, on my laptop, with a real saved answer from TBO's test API. 3,029 offers for Dubai, sorted into 634 hotels. |
| 2:48 – 3:04 | **Drag the supplier slider to 70 and let go.** The dots pour in. Then point at the note under "70 suppliers": it says they are simulated. | Time for a **stress test**. TBO sends one merged stream, so I simulate more suppliers, up to 70. Almost 98,000 offers pour in. Still 634 hotels, each shown once, in under a second. |
| 3:04 – 3:14 | **Sort: Most offers.** Open the first hotel, click "As suppliers sent it", scroll down a little. | I open the busiest hotel. 53 suppliers sent 306 lines for it, each in its own words. |
| 3:14 – 3:21 | **Click "Canon"** beside it. The lines fly to their rooms. Run the pointer down the rate plans of the first room. | And this is Canon. 8 rooms, one line per rate plan, best price first. |
| 3:21 – 3:31 | **Click "Why are 24 names one room?"** Run the pointer down the names. | Don't trust it? Ask why. 24 names, one room, and every word is coloured: the room, its bed and view, or just the offer. |
| 3:31 – 3:44 *can go* | **Close. Tab "Try your own names".** Click in front of the first name, type or paste `DLX KNG SEA VW BB NRF`, press Enter. Then point at STANDARD, STNDRD and STD. | Try to break it. I type a messy one: Deluxe Room, king bed, sea view, breakfast, non-refundable. STANDARD, STNDRD and STD? One room. |
| 3:44 – 4:07 | **Tab "Scale and accuracy". Press Start** as you say it. After about 8 seconds the map flies to Central America and the number counts up. Say "there it is" when it stops, after about 12. | Last one, and this is live. I press Start, and my laptop matches real hotels from scratch. Over 900,000 records, all open data, so anyone can check it. It scores nearly a million pairs while you watch. And there it is: 21,850 matches. Only the second look found the yellow ones. |

## Part 3. The business impact

| Time | Show | Say |
|---|---|---|
| 4:07 – 4:21 | **Website, click 06 For TBO.** Point at "In daily work". | So what's in it for TBO? Every duplicate is friction. Every wrong match can become a refund. Canon goes after both. The agent reads less, and the guest gets the room they booked. |
| 4:21 – 4:33 | **Same page.** Point at "No bill per pair", then at "A new supplier is a small job". | It **scales horizontally**: add machines, not people, and pay no fee per match. A new supplier with 100,000 hotels is matched in 4.6 seconds. |
| 4:33 – 4:50 | **Same page.** Point at "Clients need not clean up". | There's a **platform play** too. TBO's guide makes every API client remove duplicates themselves. We found 244 repeated hotel codes in just two cities. Canon could clean that up once, for everyone. That's a reason to pick TBO. |
| 4:50 – 5:08 | **Slide 8.** Point at "27.6% fewer", then at $4.36. | Now the numbers. On TBO's own Dubai answer, an agent reads 28% fewer lines. And matching the whole world again at every refresh costs about $4.36 of compute. Not a month. A year. By our estimate, that's one coffee. |
| 5:08 – 5:25 | **Slide 9.** Point at the boxes on the right, then at "40 of 40", then at "Then city by city". | And no **rip and replace**. TBO keeps its mapping vendor, and Canon runs beside it in **shadow mode**, checking every match. We planted 40 bad ones that break a rule. It caught all 40. Then TBO switches it on, city by city. |
| 5:25 – 5:42 | **Website, click the Canon logo.** Scroll slowly once more, so that the last thing on screen is the city joining up. | Today it's Dubai and Delhi, and the same engine has already matched the world. One hotel, one room, every rate side by side. That's Canon, by Team Hent-AI. The site is live, the code is on GitHub. Go try it. Thank you. |

## The key terms in plain words

| You say | It means |
|---|---|
| Entity resolution | Finding the records, in different lists, that describe the same real thing: here the same hotel, then the same room |
| Precision-first | A wrong join costs more than a missed one, so Canon joins only on strong evidence. "95% precision" means that of 100 joins, 95 are right |
| Geospatial matching | A hotel is compared with the few hotels around it on the map, and never with the whole world |
| Machine learning model | A tree model (LightGBM) that we trained on open data. It reads 21 signals per pair, such as distance, shared words and postcode |
| Small language model | mmBERT-small, 141 million parameters. We trained it to copy a far bigger judge, which is called distillation. It works offline, on our own machine |
| Guardrails | Fixed rules that keep two hotels apart whatever the score says: another block number, a hotel and its residences |
| Explainable AI | Every join keeps its reason: the words, the photos, the stated sizes |
| Real time | A search only looks things up in two tables: no model and no network call |
| Scales horizontally | The tables can be copied to more machines, and those machines need not talk to each other |
| Platform play | TBO would do the work once, and every client of its API would gain from it |
| Shadow mode | Canon runs beside the system TBO has and only reports, until TBO switches it on |

<!-- team only -->

## What you can and cannot say

The full list, with the file behind every rule, is section B of [CLAIMS.md](CLAIMS.md). In short:

**Say freely** (measured, with its truth named):

- 3.9 million real lodging records from open data matched in about two minutes on 4 CPU threads. Add "first model alone" if asked about the second look.
- 94% of true pairs at 95% precision on map tiles the model never saw, against 80% for the best text method. The truth is phones and websites, which no model reads.
- Most of the gain of the second look is the simple checks. Say so before anyone asks.
- 10,938 TBO codes become 10,694 hotels in Dubai and Delhi.
- Every room group gets a verdict, and a fixed rule settles it: nothing waits for a person.
- 9.9 ms for TBO's whole Dubai answer on one laptop core, with no model and no network call.

**Say only with the qualifier:**

- Anything with more than one supplier: "simulated, because TBO's search returns one merged stream".
- The live run in the app: "our language model read the uncertain pairs beforehand, and the run looks its answers up". The page says so too.
- AI-judge figures: "AI judges, blind to Canon, not people".
- $0.12 per million pairs: "on a rented T4 at on-demand price, offline only".
- $4.36 a year: "an estimate, compute only; people, storage and transfer not included". Never call it a saving.
- 40 of 40: "a vendor table we made ourselves, with planted errors". Canon also left 20 planted errors that break no rule, as the slide says. Hotel IDs: "on a simulated refresh".
- The vendors' figures (99.998 %, 99.99962 %): "their own claim; the test set is not described".
- Fewer refunds, fewer disputes, a reason to pick TBO: these are what Canon is for, and nobody has measured them. If someone asks "how much?", the formula is on slide 8, and only TBO has the four numbers that go into it.

**Do not say:**

- Any Round 1 number (Foursquare 0.917, 96% of renamed rooms, 88% against 58%, tours).
- "Caching", or "fewer supplier calls". Say "precomputed mappings of static content".
- "Human-validated", or any hotel accuracy against people.
- That payment terms, supplier reliability, ranking, images or sightseeing are built.
- That TBO's data never left the laptop. If asked: training and builds ran on the laptop; two files of 400 pairs went to outside AI models for the blind check.
- Any rupee or dollar figure for TBO's whole business.
- Any saving against TBO's vendor fee, or that Canon is more accurate than Vervotech or GIATA.

<!-- /team only -->

Every number in the "Say" column is checked by [tools/check_deck.py](tools/check_deck.py): it has to be a number of the deck, of the website or of the app ([data/app_counts.json](data/app_counts.json)).
