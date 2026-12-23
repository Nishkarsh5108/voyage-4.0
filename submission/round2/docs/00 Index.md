# Canon, Round 2: supporting documents

Team Hent-AI · VoyageHack 4.0, Multi-Supplier Optimization. The deck (`Canon_Round2.pdf`) is the summary; these documents are the evidence behind it. Every one is also in the public repository: https://github.com/Nishkarsh5108/voyage-4.0

| Document | What it answers | Judging point |
|---|---|---|
| 01 Overview and how to run | What Canon is, how to run the demo app and rebuild every result, and the licence of every library, model, font and dataset. | Working prototype; feasibility |
| 02 Architecture | How each part works, the trade-offs we made, and what we do not claim. | Algorithms and technology; feasibility |
| 03 Results | Every Round 2 result with what it was measured against: scale, accuracy, rooms, evidence, search time, independent judges. | Scalability; validation |
| 04 Second look, test protocol | The rules for testing the language model, written before the test was opened. | Validation |
| 05 Second look, results and cost | What the small language model adds, what it costs per million pairs, its typical mistakes, and why it is not used for rooms. | Performance and cost; innovation |
| 06 Ablations | What each part is worth, one part taken away at a time. | Algorithms and technology |
| 07 Model index | Every model, its truth and its result; Round 1 models kept apart. | Algorithms and technology |
| 08 Data sources and licences | Every data source, its licence and how it is used. | Feasibility; adoption risk |
| 09 Video script | The video's shot list and narration, and its key terms in plain words. | Presentation |
| 10 Deck check | The script check of every number on the slides against its source file. | Validation |
| 11 Claims register (xlsx) | Every number on the slides and in the notes, with its source file and key and what it was measured against. | Validation |
| 12 Test report | The test suite, run on the day these documents were built. | Working prototype |
| 13 Market and business case | Why TBO keeps its mapping vendor and runs Canon beside it: what Vervotech and GIATA publish, where Canon differs and where it is weaker, the shadow check, and the business case with the formulas TBO can price. | Business impact; feasibility |
| appendix / A2 Round 1 deck | What we submitted in Round 1, so the change to Round 2 can be seen. | Context |

**What is real and what is simulated.** Hotel matching is measured on real open data (Overture, OpenStreetMap) and on TBO's staging catalogue for Dubai and Delhi. TBO's search returns one merged stream and never names a supplier, so every figure with more than one supplier uses simulated suppliers, and says so. TBO's data appears in these documents as counts only.
