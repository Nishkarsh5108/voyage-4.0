# How Canon works

A traveller searches once. TBO asks every supplier at once, and each answers with its own hotel codes and its own room names. Canon turns those
answers into one card per hotel, one block per room category and one line per rate plan, with every supplier's offer behind it, and can show why each
merge is right. No step waits for a person: with millions of hotels nobody could review them.

All measurements are in [reports/round2_results.md](../reports/round2_results.md), which is generated from the runs.

## The main idea: think offline, look up online

```
        OFFLINE, when a supplier's static content arrives or changes
        ┌──────────────────────────┐   ┌──────────────────────────┐   ┌─────────────────────────┐
static  │ 1. Hotels                │   │ 2. Rooms, hotel by hotel │   │ 3. Evidence             │
content │ which supplier codes are ├──►│ which names are one room ├──►│ photos and sizes check  │──► a rule splits what
        │ one hotel                │   │ → a room dictionary      │   │ every merge             │    they contradict
        └────────────┬─────────────┘   └────────────┬─────────────┘   └─────────────────────────┘
                     │ code → hotel                 │ name → room, version
        ┌────────────▼──────────────────────────────▼─────────────┐
search  │ 4. Merge: look up, group by rate plan, sort             │──► one card per hotel, one block per room,
answers │ a name never seen before is read by rules               │    one line per rate plan
        └─────────────────────────────────────────────────────────┘
        ONLINE, at every search: no model, no network call
```

Every search still goes to every supplier, so the load is high and the online half has to be fast. All slow work happens before anyone searches. Search
results themselves are never stored or reused: what is prepared is the mapping of static content.

## 1. Hotels (`canon/scale.py`)

1. **Candidates.** The world is cut into small map squares. Each hotel looks only at its neighbours within 1 km and keeps the few most alike by name and
   the few nearest. The work grows with the number of hotels, not with its square. A separate step finds equal, rare names that lie further apart,
   because some suppliers place a pin kilometres off.
2. **Evidence per pair.** 21 numbers: distance, shared letters, shared words, numbers that differ, postcode, and others. Each word is weighed by how rare it
   is *around there*: "Marina" says little in Dubai Marina and a lot in Delhi.
3. **Decision.** A small tree model gives a probability. It learnt from open data in which a phone number or website ties two records together. It is
   never shown phones or websites, so they can also be used to check it.
4. **A second look** (`canon/pair_llm.py`). The model is sure about most pairs. The uncertain ones are read again: simple checks compare address, brand, kind of place and rival candidates, and a small open language
   model that we trained ourselves reads both records. Between two suppliers this finds 94 % of the true pairs at 95 % precision, before 89 %; most of that gain comes from the simple checks. Inside TBO's own list
   the language model works alone. It runs offline on our own machine, and a pair it likes still has to pass every rule below. The run over the whole world (3.9 million records) was made without it.
5. **Groups.** Pairs are joined from most to least certain. A group may not stretch across the map.
6. **Never joined, whatever the score:** two flats in one tower, "Block 5" and "Block 6", a hotel and its "Residences", a record that is only called "Hotel", two addresses with another flat,
   tower or house number (`canon/address.py`). They stay separate hotels. One hotel listed again under a chain's prefix is joined by a rule when name, place and address agree.

A new supplier is matched against the existing index. Nothing that is already mapped has to run again.

## 2. Rooms (`canon/rooms.py`, `canon/roomgroup.py`)

A supplier's room string mixes three things. Canon takes them apart:

| Level | Example from `DLX KING RM SEA VIEW - BB - 20% off spa` | Rule |
|---|---|---|
| **Room** | Deluxe Room | What a guest books. Different rooms are never merged by force |
| **Version** | king bed, sea view | Always shown, so two versions are never confused |
| **Offer** | breakfast, 20 % off spa, price, refund | Belongs to the offer, not to the room. Meals and cancellation make the rate plan |

What makes a room and what only makes a version was measured, not assumed: names that differ in bed or view do not state different sizes more often than
any two names of one room. Corner rooms, rooms with a terrace and "larger area" do.

1. Rules read the name, including abbreviations and misspellings (`STD`, `STNDRD`, `SUPERIER`).
2. Names that state the same room facts start together.
3. A small model joins groups that word the same room differently. It weighs each word by how well it tells *this hotel's* rooms apart. It may never join
   different room types, different numbers of bedrooms, different class words, or rooms whose stated sizes are far apart. A studio, a shared bathroom, a private
   pool or a day-use offer is never joined with a name that does not mention it.
4. A name that does not say which room it is ("Room", "Run of House") is shown as it is. Canon never guesses.

## 3. Evidence (`canon/verify.py`)

The model decides from names. It is shown neither photos nor stated sizes, so they can check its work. The one exception is a rule, not the model: two
names whose stated sizes are far apart are never joined. The accuracy figures are therefore measured on groups built without any sizes. Every room group gets a verdict:
proved by shared photos, same facts in every name, sizes agree, names only, two sizes, or evidence against. Photos that hang on many rooms of a hotel, such as
the lobby, do not count. A fixed rule settles every case:

| The check finds | What happens |
|---|---|
| Shared photos, equal sizes or the same facts in every name | One category |
| Different wording, nothing to check with | One category if the model is sure enough; how sure it must be is a setting |
| Every name says the same, but two clearly different sizes are stated | One category that shows the range of sizes: no name could tell a guest which one is meant |
| Different wording, and sizes or photos speak against it | Split into two categories (`split` in `canon/verify.py`) |
| The name does not say which room it is | Its own category, under the supplier's words |

When in doubt, two categories: a room shown twice costs a line on the page, a wrong merge costs a refund.

## 4. Search time (`canon/serve.py`)

For every offer: look up the hotel code, look up the room name, look up the terms, add the offer to its rate plan. A name that is not in the dictionary yet is read by the rules
once, placed if its facts match a known room, shown under its own name if they do not, and handed to the next offline run. An unknown hotel gets its own
card. The mapping is a plain table, so it can be copied to as many machines as the load needs; they do not have to talk to each other.

### Rate plans (`canon/plans.py`)

Inside a room category two things tell the offers apart, as on any booking site: the meals and the cancellation policy.

```
Executive Suite
  Room only, non-refundable          980   bed not stated   2 offers
  Room only, free cancellation     1,035   king bed         1 offer
  Breakfast, non-refundable        1,045   bed not stated   2 offers
  Breakfast, free cancellation     1,120   king bed         2 offers
```

- Each plan is shown once with its best price; the other suppliers stay behind it. The line says which bed and view that price buys, because two suppliers
  of one plan may sell different beds.
- Suppliers write terms in their own way: `BreakFast`, `BB`, `Bed & Breakfast`, or only inside the room name (`EXEC STE - BB - NRF`). Canon reads them as one
  word. A field counts before the name, because the field is what gets booked.
- Nothing is promised that was not sent: terms nobody states are shown as not stated, "without breakfast" is never read as breakfast, "partially
  refundable" is not free cancellation, and breakfast for two is not "breakfast" for three guests.
- The date until which cancelling is free comes from the supplier's own policy steps and is shown with the offer.

## Trade-offs we made

| We chose | Instead of | Because | The price |
|---|---|---|---|
| A small tree model and our own features | A large language model for each pair | It runs on CPUs, costs next to nothing per million pairs, gives the same answer every time | Rooms with rare wordings that need world knowledge stay apart |
| Leaving out our own fine-tuned language model for rooms | Using it in production | It ranks single pairs better, but on whole hotels its merges were contradicted about as often | We keep it as a benchmark |
| A cautious stopping point | Merging more | A wrong merge sells one room and delivers another. A missed merge only shows a room twice | Some rooms appear twice until more evidence arrives |
| Showing "type not stated" | Guessing the likeliest room | A guess can end in a dispute | One extra block on some hotel pages |
| Preparing mappings offline | Matching during the search | Search time stays in milliseconds | A brand-new hotel waits for the next offline run; its offers are shown meanwhile |

## What we do not claim

- TBO's staging API returns one merged stream and does not name suppliers. The view with many suppliers uses simulated ones: their hotels and room names
  are real, who sells what at which price is invented.
- The automatic labels contain errors: suppliers mistype sizes, reuse photos and share phone numbers. Where a number was judged by people or by AI models, the report says so and keeps the two apart.
- TBO's catalogue was available for Dubai and Delhi. The worldwide test uses open data.
