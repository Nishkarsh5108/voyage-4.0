# Canon

**One hotel, one room, every supplier.**

Travel companies buy the same hotel rooms from many suppliers. Every supplier has its own code for the hotel and its own words for the room, so a single search fills up with copies. `DLX KING SV - BB`, `Deluxe Room, 1 King Bed, Sea View` and `DELUXE ROOM KING SEA VIEW` are the same room, offered three times.

Canon works out which hotels, rooms and rate plans are the same. A search then shows each of them once, with every supplier's offer underneath, and any join can be opened to see the evidence for it.

- **[Live demo](https://voyage-story-demo.vercel.app/demo/)**: runs in your browser, nothing to install
- **[Video](https://youtu.be/zYxz0RzNBjU)**: 7 minutes, with the app running on TBO.com's own catalogue
- **[Website](https://voyage-story-demo.vercel.app)**: the problem, the method and the results, step by step
- **[Slides](submission/round2/Canon_Round2.pdf)**: the whole project in 10 pages

[![The live demo: a map of Dubai where every hotel stands as its cheapest price, and beside it the list of 647 hotels, each shown once](docs/images/demo_search.png)](https://voyage-story-demo.vercel.app/demo/)

Canon was built by team Hent-AI (Nishkarsh Singhal and Hirak Biswas) for TBO.com's VoyageHack 4.0, problem statement "Multi-Supplier Optimization".

## How it works

Matching millions of hotels takes time, and a search has none to spare. So Canon does the matching beforehand, whenever a supplier's catalogue arrives, and a search only looks up the result.

**When a catalogue arrives**

1. **Find likely pairs.** A hotel is compared only with its nearest neighbours and the most similar names around it.
2. **Score each pair.** A small model weighs 21 signals, such as the distance, the words two names share and how rare those words are in that area.
3. **Read the doubtful pairs again.** Simple checks compare address, brand and kind of place. Then a small language model, trained for this project, reads both records.
4. **Group the rooms of each hotel.** Every room name is taken apart into the room (Deluxe Room), the version (king bed, sea view) and the offer (breakfast, non-refundable). Names that mean one room end up together.
5. **Check the groups.** Photos and stated room sizes, which the room model never sees, confirm a group or split it. Fixed rules settle every case, so nothing waits for a person.

**At every search**

Canon looks up the hotel code and the room name of each offer, and sorts the offers by hotel, room, meals and cancellation terms. A name it has never met is read by rules on the spot. The merge runs no model and makes no network call.

[docs/architecture.md](docs/architecture.md) describes every step and the trade-offs behind it.

## Results

| | Canon | For comparison | Tested on |
|---|---|---|---|
| **Is it the same hotel?** | Finds 94.1% of the true matches at 95% precision | 79.7% with fuzzy name matching | 108,462 pairs in regions the model was not trained on |
| **Is it the same room?** | Average precision 0.870 | 0.682 with Jaro-Winkler | 13,068 pairs from hotels the model has never seen |
| **Does it scale?** | 3,876,097 hotel records from 246 countries matched in 134 seconds, on 4 CPU threads without a GPU | 6.1 million comparisons, instead of 7.5 trillion for every pair | All places to stay in Overture Maps and OpenStreetMap. Step 3 runs separately and is not included |
| **Is a search fast?** | 9.9 ms to merge 3,029 offers on one CPU core | 257 ms the first time, while the room names are still new | TBO's answer for all of Dubai |

The labels come from facts that the models never see: shared phone numbers and websites for hotels, shared photos and stated sizes for rooms.

In TBO's own catalogue for Dubai and Delhi, Canon found 244 hotel codes that list a hotel a second time. TBO's 3,029 offers for Dubai become 634 hotels, 1,220 rooms and 2,192 rate plans, 28% fewer lines to read.

Every result, with how it was measured: [reports/round2_results.md](reports/round2_results.md).

## The demo app

**In your browser:** open [voyage-story-demo.vercel.app/demo](https://voyage-story-demo.vercel.app/demo/). The first visit loads Python into the page (about 5 MB). After that everything runs on your own device, and what you type stays there.

**On your computer:** you need Python 3.11 or newer, and no packages. Clone the repository, or download it with *Code → Download ZIP*, and start the server:

```bash
git clone https://github.com/Nishkarsh5108/voyage-4.0.git
cd voyage-4.0
python app/server.py
```

Then open http://127.0.0.1:8770. On macOS and Linux the command may be `python3`.

Things to try:

- **Search.** Drag the slider up to 70 suppliers. 92,089 offers still come out as 647 hotels.
- **Open a hotel.** On the left is what the suppliers sent, on the right is each room once, with one line per meal and cancellation plan. *Why are 5 listings one hotel?* shows the evidence.
- **How cases are settled.** Every square is one room. Click it to see which names were joined, and why.
- **Try your own names.** Paste a list of room names, one per line, and see how each word is read.

![A hotel page: on the left the 22 lines that suppliers sent, on the right Canon's rooms, with a thread from each line to its room and rate plan](docs/images/demo_hotel.png)

TBO's catalogue is private, so this demo runs on open data. Its 647 hotels in Dubai are real; the suppliers, the rooms and the prices are invented. The code that reads the room names and merges the offers is the same in both versions. The [video](https://youtu.be/zYxz0RzNBjU) shows the app on TBO's catalogue, with a live matching run over 905,000 hotel records. Setting that version up takes access to TBO's staging API: [docs/rebuild.md](docs/rebuild.md).

![The live matching run in the full app: hotel records from OpenStreetMap and Overture Maps between Florida and Peru, with every match lit up. Map data © OpenStreetMap contributors and Overture Maps](docs/images/live_run.png)

## Limits

- **More than one supplier is always simulated.** TBO's test API returns one merged stream and does not say which supplier an offer came from.
- **The labels are not perfect.** They come from phone numbers, websites, photos and sizes, not from people, and those contain mistakes too.
- **Two cities of TBO data.** TBO's staging catalogue covers Dubai and Delhi. The worldwide test uses open data. Canon has not run in production.

## In this repository

| Folder | Contents |
|---|---|
| [canon/](canon/) | The library: matching hotels, reading and grouping room names, rate plans, evidence, merging a search |
| [app/](app/) | The demo app |
| [web/](web/) | The website and the browser version of the demo |
| [docs/](docs/) | Architecture, a complete guide to the project, the market, and how to rebuild everything |
| [reports/](reports/) | Results and model notes, generated from the runs, and all data sources and licences |
| [scripts/](scripts/), [kaggle/](kaggle/) | Downloads, training, benchmarks and builds |
| [tests/](tests/) | Automated tests |
| [submission/](submission/) | What was handed in for each round |
| [ps/](ps/) | The problem statement |

To run the tests, which need no data:

```bash
pip install -r requirements.txt duckdb pytest
python -m pytest tests
```

**Read more**

- [docs/guide.md](docs/guide.md): the whole project in one document, from the problem to every model and how it was tested
- [docs/market.md](docs/market.md): how Canon fits beside hotel-mapping vendors, and what it costs to run
- [docs/rebuild.md](docs/rebuild.md): rebuilding the models, the results and the website from the original data
- [submission/round2/](submission/round2/README.md): the slides, the supporting documents, and the source of every claim in them

## Data and licences

The hotel model was trained on [Overture Maps Places](https://docs.overturemaps.org/guides/places/) (CDLA-Permissive-2.0) and [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL, © OpenStreetMap contributors). The hotels in the live demo also come from Wikidata (CC0) and Wikivoyage (CC BY-SA). TBO's catalogue was given to the hackathon teams and is not part of this repository.

Every source, library, model and font with its licence: [reports/data-sources.md](reports/data-sources.md).

The code, reports and submission documents were written with help from Claude Code (Anthropic).
