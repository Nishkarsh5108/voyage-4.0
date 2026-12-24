# Canon, Round 2: supporting documents

Team Hent-AI · VoyageHack 4.0, Multi-Supplier Optimization. The deck (`Canon_Round2.pdf`) is the summary; these documents are the evidence behind it.

- Live demo, in your browser: [voyage-story-demo.vercel.app/demo](https://voyage-story-demo.vercel.app/demo/)
- Video, 7 minutes: [youtu.be/zYxz0RzNBjU](https://youtu.be/zYxz0RzNBjU)
- Code, and each of these documents: [github.com/Nishkarsh5108/voyage-4.0](https://github.com/Nishkarsh5108/voyage-4.0)

| Document | What it answers | Judging point |
|---|---|---|
| 01 Overview and how to run | What Canon is, how it works, its results and limits, and where to open the live demo or run it yourself. | Working prototype; feasibility |
| 02 Architecture | How each part works, the trade-offs we made, and what we do not claim. | Algorithms and technology; feasibility |
| 03 Results | Every Round 2 result with what it was measured against: scale, accuracy, rooms, evidence, search time, independent judges. | Scalability; validation |
| 04 Second look, test protocol | The rules for testing the language model, written before the test was opened. | Validation |
| 05 Second look, results and cost | What the small language model adds, what it costs per million pairs, its typical mistakes, and why it is not used for rooms. | Performance and cost; innovation |
| 06 Ablations | What each part is worth, one part taken away at a time. | Algorithms and technology |
| 07 Model index | Every model, its truth and its result; Round 1 models kept apart. | Algorithms and technology |
| 08 Data sources and licences | Every data source, library, model and font with its licence and use, and where TBO's data was read. | Feasibility; adoption risk |
| 09 Guide to the video | What the video shows minute by minute, what is real in it and what is simulated, and its terms in plain words. | Presentation; working prototype |
| 10 Deck check | The script check of every number on the slides against its source file. | Validation |
| 11 Claims register (xlsx) | Every number on the slides and in the notes, with its source file and key and what it was measured against. | Validation |
| 12 Test report | The test suite, run on the day these documents were built. | Working prototype |
| 13 Market and business case | Why TBO keeps its mapping vendor and runs Canon beside it: what Vervotech and GIATA publish, where Canon differs, its limits today, the shadow check, and the business case with the formulas TBO can price. | Business impact; feasibility |

## Since Round 1

| Round 1 (20 Nov) | Round 2 |
|---|---|
| Open data in 12 city boxes, 327,856 listings | The world's open lodging data: 3.9 million records from 246 countries, matched on CPUs |
| No TBO data | TBO's staging API: Dubai and Delhi, 10,938 codes with a map pin, about 226,000 room names |
| Rooms tested on one simulated second supplier | TBO's real room lists, every group with a verdict from fixed rules |
| Weak labels and a review queue | Truth that no model reads (phones, websites, photos, sizes), held-out map tiles and hotels, three blind AI judges; no manual review |
| A static validation page | A working app: live TBO search, rate plans, the evidence behind every block |
| Hotels, rooms and tours | One feature done well: hotels and rooms. Tours, offer choice and ranking were set aside |

Round 1's accuracy figures are not compared with Round 2's: the truth and the data changed.

Round 1's deck is in the repository, `submission/round1/`.

## What is real and what is simulated

Hotel matching is measured on real open data (Overture, OpenStreetMap) and on TBO's staging catalogue for Dubai and Delhi. TBO's search returns one merged stream and never names a supplier, so every figure with more than one supplier uses simulated suppliers, and says so. TBO's data appears in these documents as counts only.
