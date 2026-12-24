# Data sources and licences

What Canon is built on, tested on and shown with, and under which terms. Round 2 comes first; the sources used only in Round 1 follow as a record.
Everything downloaded sits under `data/raw/` on the machine that runs it, and none of it is in this repository.

## Round 2

| Source | What we have | Licence | Used for |
|---|---|---|---|
| **Overture Maps Places**, release 2026-10-21.0 | 3,063,219 lodging records of the whole world | CDLA-Permissive-2.0 | Training and testing the hotel model; the world-scale run; the demo app's live run and charts; the website |
| **OpenStreetMap** | 812,878 named lodging records of the whole world | ODbL, © OpenStreetMap contributors | The same: it is the second supplier in every open-data test |
| **TBO staging API**, static content | Every hotel code of the two cities that staging serves, Dubai 5,338 and Delhi 5,647, with 239,177 room entries | Given to the hackathon teams by TBO | Canon's results on TBO's own list and rooms; the demo app |
| **TBO staging API**, saved city searches | One each: Dubai 3,029 offers, Delhi 2,117 | The same | The search-time merge; the demo app |
| **Wikidata**, **Wikivoyage** | Dubai's listings only | CC0; CC BY-SA | The website's map of Dubai, beside the two open sources above |

Together Overture and OpenStreetMap are 3,876,097 records from 246 countries.

The scripts that fetch them are in `scripts/download/`: `global_lodging.py` for the two open sources of the world, `tbo_static.py` and `tbo_search_probe.py` for TBO's API through the read-only client `canon/tbo.py`, `wikidata_bbox.py` and `wikivoyage_listings.py` for the rest.

**What the open data gives as truth.** 67 % of the records carry a phone number and 50 % a website. One that ties an Overture record to exactly one OpenStreetMap record marks the two as one hotel. No model ever reads these fields, so they can act as truth.

**TBO's data.**

- It is not in this repository. The deck, the reports and the website show it as counts only.
- It is given to no one else, with one exception: for the blind check in [round2_results.md, section 6](round2_results.md#6-independent-judges), two sets of 400 pairs were read by outside AI models: names, descriptions, stated sizes, addresses, phone numbers and websites of hotels, no guest or booking data.
- TBO's search results name no supplier. Every supplier beyond TBO in the demo app is simulated, and marked so. More in [docs/tbo_api.md](../docs/tbo_api.md).

**What the hotel model learned from:** Overture and OpenStreetMap only. It was never trained on TBO's data. The room model was trained on TBO's room lists, with photos and stated sizes as truth.

**Invented, and marked so:** the room names and prices on the website and in the tab "Try your own names".

## Round 1, as a record

Four open sources in 12 city boxes stood in for supplier feeds: Dubai, Bangkok, Singapore, Delhi, Mumbai, Goa, London, Paris, Amsterdam, Barcelona, Vienna and Milan. Downloaded on 14 Nov 2026.

| Source | What we have | Licence | Used for |
|---|---|---|---|
| **Overture Maps Places**, the same release | 2,898,597 places in the 12 boxes, 231,775 of them lodging or attractions | CDLA-Permissive-2.0 | Matching benchmark in 12 cities |
| **OpenStreetMap** (Geofabrik extracts) | 55,836 named lodging or attraction listings | ODbL | The same |
| **Wikidata** | 36,298 hotels or attractions | CC0 | The same; its item number is the cleanest truth key |
| **Wikivoyage listings** | 3,947 see, do and sleep listings | CC BY-SA | The same |
| **Foursquare Location Matching** (Kaggle 2022) | 1,138,812 records of 739,972 places with the true place | Competition terms, research only | Benchmark of the Round 1 place matcher |
| **515K Booking.com hotel reviews** | 2,383 room names, weighted by bookings | CC0 | What room names look like |
| **MakeMyTrip** and **Goibibo** hotels (PromptCloud, 2016) | 15,168 and 4,000 properties in India | CC BY-SA 4.0 | Two real supplier feeds that overlap |
| **Klook activity crawl** (2019), **Viator sample** | 192 products each | None stated, research only | Sightseeing experiment, not part of Round 2 |

What they showed, and what Round 2 took from it:

- **Keys are noisy.** One reservation number is attached to 761 listings in Goa, and a hotel and the spa inside it share a phone. So a phone counts as truth only when few places share it.
- **Pins disagree.** For the 587 Goibibo hotels with a likely twin in the MakeMyTrip sample, the two pins are a median of 74 m apart, and more than 300 m apart in 30 % of cases.
- **Few room names cover most bookings.** 285 strings cover 90 % of the bookings in the Booking.com set, and 9 % of the names carry a rate or package term.

Details: [city_sources.md](eda/city_sources.md), [ota_hotels.md](eda/ota_hotels.md), [rooms.md](eda/rooms.md), [sightseeing.md](eda/sightseeing.md).

## Licence position

- **What Canon runs on and ships** allows commercial use: the hotel model learned from Overture (CDLA-Permissive-2.0) and OpenStreetMap (ODbL). OpenStreetMap asks for its credit and for share-alike on derived databases; the website and the app carry the credit.
- **Benchmark only:** Foursquare Location Matching, the Klook crawl and the Viator sample. No model trained on them is part of Canon.
- Libraries, models and fonts: [README.md, "Licences"](../README.md#licences).
