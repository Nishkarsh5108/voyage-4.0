# The video, minute by minute

About 7 min 20 s, recorded on one laptop. The website tells the problem, the method and the proof. Then the demo app runs. The business case closes it.

Watch it: https://youtu.be/zYxz0RzNBjU. To try the app yourself, open the live demo: https://voyage-story-demo.vercel.app/demo/. It is the same app on open data.

| From | On screen | What it shows | Numbers on screen |
|---|---|---|---|
| 0:00 | [The website](https://voyage-story-demo.vercel.app), opening | Every dot is an open hotel listing in Dubai. Scrolling joins the duplicates | 5,187 listings, 3,893 hotels |
| 0:32 | Website, 02 | One search as an agent sees it: many cards, few hotels. Canon joins the hotels, then the rooms, then the rate plans | 31 cards, 6 hotels |
| 1:12 | Website, 3.1 | A hotel is compared with its neighbours only | 7.5 trillion comparisons for all pairs |
| 1:52 | Website, 3.2 | A small model scores each pair | 21 signals |
| 2:12 | Website, 3.3 | The unsure pairs are read again, first by simple checks, then by our own small language model: an Arabic and an English name turn out to be one hotel | |
| 2:48 | Website, 3.4 | Fixed rules keep two buildings apart, whatever the score says | |
| 3:04 | Website, 3.5 to 3.7 | A supplier's room name is split into the room, the bed and view, and the offer; names that mean one room are grouped | |
| 3:36 | Website, 3.8 | Photos and stated sizes, which the room model never sees, check every group | |
| 3:56 | Website, 05 | How many true hotel pairs Canon finds in places the model never saw | 94.1% at 95% precision |
| 4:12 | **The demo app**, Search | TBO's saved answer for Dubai, sorted into hotels. The slider then adds simulated suppliers | 3,029 offers, 634 hotels; with 70 suppliers 97,837 offers |
| 4:44 | App, one hotel | What the suppliers sent, then Canon's rooms with one line per rate plan, and why several names are one room | |
| 5:08 | App, Try your own names | A messy name is typed and read. STANDARD, STNDRD and STD become one room | |
| 5:20 | App, Scale and accuracy | A live run on this laptop over open data | 904,919 records, 21,850 matches |
| 5:40 | Website, 06 | What it means for TBO: a new supplier's hotels, and repeated codes in TBO's own list | 100,000 hotels in 4.6 s; 244 repeated codes |
| 6:24 | Slide 8 | The lines an agent reads, and the compute bill of a year | 27.6% fewer lines, $4.36 a year |
| 6:42 | Slide 9 | Canon beside TBO's mapping vendor, checking every join | 40 of 40 planted errors that break a rule |
| 7:02 | Website, opening | The city joins up once more | |

## What is real, and what is not

| In the video | What it is |
|---|---|
| Dubai's listings, the method's hotel pairs, the live run | Real open data (Overture Maps, OpenStreetMap, Wikidata, Wikivoyage) |
| The Dubai answer in the app | Real: one saved search on TBO's staging API |
| Every supplier beyond TBO | **Simulated.** TBO's search returns one merged stream and names no supplier, so the app adds sellers and prices of its own to real hotels and real room names. The page says so |
| Room names and prices on the website and under "Try your own names" | Invented, and marked so |
| The merge time on the app's Search page | Measured in that moment, on a laptop that was also recording. The deck's 9.9 ms is the median of 300 runs made on 20 Dec |
| The language model in the live run | It read the uncertain pairs beforehand, and the run looks its answers up. Everything else is computed on screen |
| The year's compute bill | An estimate: matching the whole world again at every refresh. People, storage and transfer are not included |
| The vendor's table on slide 9 | **Synthetic**, made by us, with planted errors: 40 that break a rule and 20 that break none. Canon splits the 40 and leaves the 20 |

## The terms, in plain words

| Term | It means |
|---|---|
| Entity resolution | Finding the records, in different lists, that describe the same real thing: here the same hotel, then the same room |
| Precision-first | A wrong join costs more than a missed one, so Canon joins only on strong evidence. "95% precision" means that of 100 joins, 95 are right |
| Small language model | mmBERT-small, 141 million parameters, trained by us to copy a far bigger model. It works offline, on our own machine |
| Rate plan | One way of selling a room: its meals and its cancellation terms |
| Scales horizontally | The tables a search reads can be copied to more machines, and those machines need not talk to each other |
| Shadow mode | Canon runs beside the system TBO has and only reports, until TBO switches it on |

[tools/check_deck.py](tools/check_deck.py) checks every number in the first table: it has to be a number of the deck, of the website or of the app ([data/app_counts.json](data/app_counts.json)).
