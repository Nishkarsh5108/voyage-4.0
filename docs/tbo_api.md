# TBO's Hotel API: what Canon relies on

Read from TBO's API documentation, https://apidoc.tektravels.com/hotelnew/ , on 14 Dec 2026, with the staging access TBO gave the hackathon teams.

- Static data flows CountryList → CityList → TBOHotelCodeList → HotelDetails, and is meant to be downloaded and refreshed every 15 days. This is what lets Canon do all of its matching offline and only look things up at search time.
- Staging serves static data for Dubai (city 115936) and Delhi (130443) only.
- Search takes at most 100 hotel codes per request, so a city search is sent as parallel chunks of 100.
- TBO's own guide: *"Now it is mandatory to implement the de-dupe functionality at your end for the certification process."*
- HotelDetails with `IsRoomDetailRequired` returns each hotel's room list (RoomId, RoomName, RoomSize, description, images). Search rooms carry a RoomID that maps to it.
- Search results name no supplier: TBO's API is already one merged stream. Matching across suppliers therefore cannot be tested on live search, and every supplier beyond TBO is simulated in the demo and marked so.

The client is [`canon/tbo.py`](../canon/tbo.py). It is read-only on purpose and wraps no booking call (no PreBook, Book, voucher or cancel). Counts from TBO's catalogue, and only counts, are in [`reports/eda/tbo_staging.md`](../reports/eda/tbo_staging.md).
