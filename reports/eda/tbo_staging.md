# TBO staging Hotel API: what the data looks like

Built by `scripts/eda/eda_tbo.py` from `data/raw/tbo/` (`scripts/download/tbo_static.py`). Staging serves static content for
two cities only, Dubai and Delhi. Aggregates only: TBO records stay in `data/` and are not published.

## Dubai

- Hotel list: **5,338** hotel codes (15 without a name). City names inside the list: Dubai 5210, The Palm Islands 45, Jumeirah Beach 30, DUBAI 15, (blank) 15, Umm Al Qaywayn 5, Jebel Ali 5, Sharjah 4.
- Naive duplicate rule inside TBO's own list (different codes, under 150 m apart, name token-set >= 90): **1,641 candidate pairs** touching 1,063 hotels; 281 pairs share exact coordinates, 22 share name and coordinates. Not all are duplicates: hotel vs its residences or serviced apartments is a different product. This is the pool the matcher has to judge.
- Hotel details for 5,338 hotels; 2,788 carry a room list, **213,115 room entries** in all.
- Room entries per hotel: median 1, p90 262, max **3017**; 475 hotels list over 100, 134 over 500. Distinct names per hotel: p90 251, max 1932. The exact-signature room parser still leaves p90 199 and max 1522 groups per hotel: far more room types than any hotel has, so grouping room names inside a hotel is the open problem.
- Fields present: PhoneNumber 3,899, Email 2,378, HotelWebsiteUrl 3,533, Map 5,323, Images 4,979, HotelFacilities 5,161, Description 5,338.

## Delhi

- Hotel list: **5,647** hotel codes (1 without a name). City names inside the list: New Delhi 3234, Delhi 2215, NEW DELHI 42, Gurugram 38, Gurgaon 22, Nueva Delhi 19, New Delhi and NCR 17, New Delhi / Delhi 9.
- Naive duplicate rule inside TBO's own list (different codes, under 150 m apart, name token-set >= 90): **583 candidate pairs** touching 870 hotels; 170 pairs share exact coordinates, 61 share name and coordinates. Not all are duplicates: hotel vs its residences or serviced apartments is a different product. This is the pool the matcher has to judge.
- Hotel details for 5,647 hotels; 3,952 carry a room list, **26,062 room entries** in all.
- Room entries per hotel: median 2, p90 12, max **417**; 35 hotels list over 100, 0 over 500. Distinct names per hotel: p90 11, max 398. The exact-signature room parser still leaves p90 11 and max 347 groups per hotel: far more room types than any hotel has, so grouping room names inside a hotel is the open problem.
- Fields present: PhoneNumber 4,699, Email 2,855, HotelWebsiteUrl 2,012, Map 5,615, Images 3,217, HotelFacilities 5,470, Description 5,647.

## Live search, one full city

- Dubai, 2027-01-20 to 2027-01-22, 2 adults: 5,323 hotel codes sent the documented way, 54 requests of up to 100 codes, 4 in parallel: **29 s wall**; per request median 1.3 s, max 7.7 s.
- 636 hotels returned rooms (3,029 rooms); rooms per hotel median 5, max 13. Staging availability is thin: few hotels answer.
- Room fields: BeddingGroup, BookingCode, CancelPolicies, DayRates, Inclusion, IsRefundable, MealType, Name, RoomPromotion, Supplements, TotalFare, TotalTax, WithTransfers. **Supplier field present: False**; booking-code tails: [('N!AFF!', 3029)]. Search results are TBO's merged view: they do not say which supplier a rate comes from.
