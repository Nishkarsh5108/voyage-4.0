"""Behaviour the pitch relies on. Run: .venv\\Scripts\\python.exe -m pytest -q tests"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from canon.rooms import parse_room, same_room  # noqa: E402
from canon.address import held_back, out_of_place, plain, same_behind_a_chain  # noqa: E402
from canon.roomgroup import PAIR_FEATURES, HotelRooms, family_key, group, split_perks  # noqa: E402
from canon.scale import FEATURES, HotelIndex, veto  # noqa: E402
from canon.pair_llm import BAND, answers, cheap_features, clean, in_band, listing, settle  # noqa: E402
from canon.plans import meals, terms  # noqa: E402
from canon.serve import Catalogue, build_book, capacity, family_title, split_off  # noqa: E402
from canon.verify import check_hotel, split  # noqa: E402


# ---------------------------------------------------------------- rooms
@pytest.mark.parametrize("raw", ["STANDARD", "STNDRD", "STD", "Standrd Room", "stnadard"])
def test_the_mentors_standard_example(raw):
    assert same_room(parse_room(raw), parse_room("Standard Room"))


@pytest.mark.parametrize("a,b", [("STD KNG", "Standard King Room"), ("CLB RM KNG", "Club King Room")])
def test_king_and_club_abbreviations(a, b):
    assert same_room(parse_room(a), parse_room(b))


@pytest.mark.parametrize("a,b", [("DLX DBL SV - BB - NRF", "Deluxe Double Room, Sea View"), ("Superior Twin - Room Only", "SUP TWN RM BB")])
def test_rate_words_do_not_change_the_room(a, b):
    assert same_room(parse_room(a), parse_room(b))


@pytest.mark.parametrize("a,b", [("One Bedroom Suite", "Two Bedroom Suite"), ("Deluxe Room", "Deluxe Suite"), ("Non Smoking Room", "Smoking Room"),
                                 ("Partial Sea View Room", "Sea View Room")])
def test_different_rooms_stay_different(a, b):
    assert not same_room(parse_room(a), parse_room(b))


@pytest.mark.parametrize("raw,core", [
    ("Deluxe Twin Room 50% Discount on Water Park and 20% Discount on Food", "Deluxe Twin Room"),
    ("36h Staycation: Deluxe Room, 36% off laundry,2 Twin Beds", "Deluxe Room, 2 Twin Beds"),
    ("executive room with complimentary airport pickup 1 double bed city view non-smoking", "executive room, 1 double bed city view non-smoking"),
    ("Royal Suite, 2 King Beds", "Royal Suite, 2 King Beds"),
    ("Premier Suite, 1 Bedroom (Premier Suite)", "Premier Suite, 1 Bedroom")])
def test_offer_text_is_split_off_and_room_facts_are_kept(raw, core):
    assert split_perks(raw)[0] == core


def by_words(F):
    """A stand-in for the trained model: similar letters mean one family."""
    return np.clip(F[:, PAIR_FEATURES.index("tri_cos")], 0.01, 0.99)


def test_grouping_never_crosses_a_contradiction():
    names = ["Deluxe Room with King Bed", "Deluxe Room with Twin Bed", "One Bedroom Suite", "Two Bedroom Suite", "Deluxe Suite", "Room", "Run of House"]
    lab = dict(zip(names, group(HotelRooms("Any Hotel", names), by_words, 0.2)))
    assert lab["Deluxe Room with King Bed"] == lab["Deluxe Room with Twin Bed"]          # one room type, two versions
    assert len({lab["One Bedroom Suite"], lab["Two Bedroom Suite"], lab["Deluxe Room with King Bed"]}) == 3
    assert lab["Room"] < 0 and lab["Run of House"] < 0                                    # says too little: never guessed


@pytest.mark.parametrize("a,b", [("Apartment with Triple Bed", "Three Bedroom Apartment with Triple Bed"), ("Opera Suite", "Deluxe Opera Suite"), ("Premier Garden Villa", "Classic Garden Villa"),
                                 ("Platinum Studio Suite", "Platinum One Bedroom Suite"), ("Deluxe Room", "Deluxe Room with Shared Bathroom"), ("Superior Room with Twin Bed", "Superior Room with Triple Bed"),
                                 ("Deluxe Room", "Deluxe Room, Connecting Rooms"), ("Junior Suite", "Junior Suite with Private Pool"), ("Superior One Bedroom Apartment", "Superior One Bedroom Duplex Apartment"),
                                 ("Two Bedroom Suite", "Diplomatic Two Bedroom Suite"), ("Deluxe Twin Room", "Deluxe Twin Room (room from 11am till 5pm only)")])
def test_merges_the_model_may_never_make(a, b):
    la, lb = group(HotelRooms("Any Hotel", [a, b]), lambda F: np.full(len(F), 0.999), 0.5)
    assert la != lb


@pytest.mark.parametrize("a,b", [("Deluxe Room with Lagoon Access", "Deluxe Room"), ("Deluxe Room with King Bed", "Deluxe Room with Twin Bed, Balcony"), ("Club One Bedroom Suite", "Club One Bedroom Suite, Sea View")])
def test_merges_the_rules_leave_to_the_model(a, b):
    la, lb = group(HotelRooms("Any Hotel", [a, b]), lambda F: np.full(len(F), 0.999), 0.5)
    assert la == lb


@pytest.mark.parametrize("raw,title", [("Superior Room with Private Beach Access", "Superior Room"), ("Golf Course Room", "Golf Course Room"), ("Deluxe Room, Daily Lunch", "Deluxe Room"),
                                       ("Infinity Pool Suite", "Infinity Pool Suite"), ("Standard Twin Room,2 Large Twin Beds", "Standard Room"), ("Large Double Room", "Large Room"), ("Club Horizon Club Suite", "Club Horizon Suite")])
def test_titles_read_like_the_supplier_wrote_them(raw, title):
    b = build_book("Any Hotel", [raw], lambda F: np.zeros(len(F)), 0.8)
    assert b.family_titles == [title]


@pytest.mark.parametrize("raw,vague", [("Room with Double Bed", True), ("Room City View, Twin Bed, Balcony", True), ("Suite Sea View", True), ("Run of House - 2ad | 2pax", True),
                                       ("Fairmont Room", True), ("Fairmont Serenity Room, King Bed", False), ("Deluxe Room", False), ("Triple Room", False)])
def test_a_name_is_vague_only_when_nothing_singles_the_room_out(raw, vague):
    assert bool(HotelRooms("Fairmont The Palm", [raw]).unspecified[0]) == vague


@pytest.mark.parametrize("raw,title", [("King Deluxe Corner Room-Panoramic View", "Corner Deluxe Room"), ("Skyline Suite", "Skyline Suite"), ("Deluxe Room Skyline View", "Deluxe Room"),
                                       ("Deluxe Room with Terrace", "Deluxe Room with Terrace"), ("Superior Room with Bathtub", "Superior Room")])
def test_words_that_name_a_room_and_words_that_do_not(raw, title):
    p = parse_room(split_perks(raw)[0])
    assert family_title(p, set(), capacity(p)) == title


# ---------------------------------------------------------------- evidence
def judge(*entries):
    """Evidence for one room group holding all entries; wordings are told apart by their room key."""
    key = lambda n: family_key(parse_room(n), 0, set())  # noqa: E731
    return check_hotel(list(entries), lambda n: 0, key)[0]["verdict"]


def test_evidence_verdicts():
    A, B, C = ["a1", "a2", "a3"], ["a1", "a2", "a9"], ["c1", "c2", "c3"]
    assert judge(("Opera Suite", 0, A), ("Grand Opera Suite", 0, B)) == "photos"
    assert judge(("Opera Suite", 800, []), ("Grand Opera Suite", 820, [])) == "sizes"
    assert judge(("Opera Suite", 0, A), ("Grand Opera Suite", 0, [])) == "names_only"
    assert judge(("Opera Suite", 800, []), ("Grand Opera Suite", 500, [])) == "conflict"
    assert judge(("Opera Suite", 800, A), ("Grand Opera Suite", 700, C)) == "conflict"
    assert judge(("Deluxe Room", 300, []), ("DLX ROOM", 450, [])) == "two_sizes"             # one wording, nothing a guest could be told apart by
    assert judge(("Deluxe Room", 300, []), ("DLX ROOM", 305, [])) == "facts"


def test_hotel_wide_photos_prove_nothing():
    lobby = [(f"Room type {i}", 0, ["lobby1", "lobby2"]) for i in range(9)]
    assert judge(("Opera Suite", 0, ["lobby1", "lobby2"]), ("Grand Opera Suite", 0, ["lobby1", "lobby2"]), *lobby) == "names_only"


def test_a_contradicted_merge_is_undone_without_a_person():
    names = {"Opera Suite": 800, "Grand Opera Suite": 500, "Royal Opera Suite": 790}
    key = lambda n: family_key(parse_room(n), 0, set())  # noqa: E731
    v = check_hotel([(n, ft, []) for n, ft in names.items()] + [("Opera Suite", 800, [])], lambda n: 0, key)[0]
    parts = [sorted(n for i in g for n in v["parts"][i]["names"]) for g in split(v)]
    assert parts == [["Opera Suite", "Royal Opera Suite"], ["Grand Opera Suite"]]
    B = build_book("Pearl Hotel", list(names), lambda F: np.full(len(F), .99), 0.5)
    B.by_name = dict.fromkeys(B.by_name, B.slot(0, ((), "", ())))                         # as if the model had joined all three
    new = split_off(B, parts[1])
    assert B.slots[B.place("grand opera suite")[0]][0] == new != B.slots[B.place("Opera Suite")[0]][0]


# ---------------------------------------------------------------- hotels
def test_grid_finds_every_neighbour():
    g = np.random.default_rng(0)
    lat, lon = 25.2 + g.random(400) * .05, 55.2 + g.random(400) * .05
    I = HotelIndex(np.array([f"hotel {i}" for i in range(400)]), lat, lon, np.zeros(400))
    I.candidates()
    for i in range(0, 400, 20):
        d = 111_194.9 * np.hypot((lon - lon[i]) * np.cos(np.radians((lat + lat[i]) / 2)), lat - lat[i])
        assert I.dens[i] == (d <= 1000).sum() - 1


def test_word_weights_are_local():
    names = np.array(["dubai pearl"] + ["dubai house"] * 50 + ["delhi pearl"] + ["delhi house"] * 5000)
    lat = np.r_[25.2, np.full(50, 25.2), 28.6, np.full(5000, 28.6)]
    lon = np.r_[55.3, np.full(50, 55.3), 77.2, np.full(5000, 77.2)]
    I = HotelIndex(names, lat, lon, np.zeros(len(names)), smooth=5)
    w = lambda i: dict(zip(I.tok[i, :I.ntok[i]].tolist(), I.wt[i, :I.ntok[i]].tolist()))  # noqa: E731
    dubai = max(set(w(0)) - set(w(51)))
    assert w(0)[dubai] < 0.3 * max(w(0).values())                                        # "dubai" says little in Dubai, "pearl" says a lot


def test_features_match_their_names():
    I = HotelIndex(np.array(["hotel one", "hotel one"]), np.array([25.0, 25.0]), np.array([55.0, 55.0]), np.array([0, 1]))
    assert I.features(I.candidates()).shape == (1, len(FEATURES))


@pytest.mark.parametrize("a,b,why", [("white house 5bhk saket", "white house 3bhk saket", "unit"), ("hyatt place al rigga", "hyatt place al rigga residences", "serviced"),
                                     ("holiday inn block 5", "holiday inn block 6", "number"), ("fabhotel golden key", "hotel golden key", ""),
                                     ("hotel cerro mocho", "hotel", "no_name"), ("the hotel", "the hotel", "no_name")])
def test_risky_merges_are_held_back(a, b, why):
    assert veto(a, b) == why


# ---------------------------------------------------------------- search time
@pytest.mark.parametrize("sent,guests,plan", [
    ("Room_Only", 2, "Room only"), ("RO", 2, "Room only"), ("without breakfast", 2, "Room only"), ("BreakFast", 2, "Breakfast"), ("BB", 2, "Breakfast"),
    ("Bed & Breakfast", 2, "Breakfast"), ("Breakfast_For_2", 2, "Breakfast"), ("Breakfast_For_2", 3, "Breakfast for 2"), ("Half_Board", 2, "Half board"),
    ("BreakFast_Dinner", 2, "Half board"), ("All_Inclusive_All_Meal", 2, "All inclusive"), ("Lunch", 2, "Lunch"), ("", 2, None)])
def test_meal_fields_become_one_word(sent, guests, plan):
    assert meals(sent, guests) == plan


@pytest.mark.parametrize("name,meal,cancel", [
    ("Executive Suite with Breakfast", "Breakfast", None), ("Executive Suite without breakfast", "Room only", None), ("Exec Ste w/o breakfast - NRF", "Room only", "Non-refundable"),
    ("Executive Suite - Breakfast not included", "Room only", None), ("EXEC STE - BB - Free Cancellation", "Breakfast", "Free cancellation"),
    ("Executive Suite partially refundable", None, "Partly refundable"), ("Executive Suite, 20% off on breakfast", None, None), ("Executive Suite", None, None)])
def test_terms_written_into_a_room_name(name, meal, cancel):
    assert terms(name) == (meal, cancel)


def test_search_groups_rate_plans_inside_a_category():
    book = build_book("Pearl Hotel", ["Deluxe Room with King Bed", "Deluxe Room with Twin Bed", "Executive Suite"], by_words, 0.5)
    cat = Catalogue({("a", "1"): "H", ("b", "77"): "H"}, {"H": book}, {"H": "Pearl Hotel"})
    cards = cat.merge([("a", [("1", [("Deluxe Room with King Bed", 120.0, "RO", True, "x"), ("Executive Suite", 300.0, "RO", True, "y")])]),
                       ("b", [("77", [("DLX KING ROOM", 110.0, "BB", False, "z"), ("Deluxe Room with Twin Bed", 90.0, "RO", True, "w")])])])
    assert len(cards) == 1 and cards[0][0] == 90.0                                        # one card, cheapest price first
    deluxe = next(r for r in cards[0][2] if r[1] == "Deluxe Room")
    plans = {title: [(o[0], o[1], cat.bed_and_view("H", o[2][0])) for o in offers] for title, offers in deluxe[2]}
    assert plans == {("Room only", "Free cancellation"): [(90.0, "b", "twin bed"), (120.0, "a", "king bed")],  # one plan, best price first, and which bed it buys
                     ("Breakfast", "Non-refundable"): [(110.0, "b", "king bed")]}


def test_terms_come_from_the_name_when_the_field_is_empty():
    cat = Catalogue({}, {}, {})
    cards = cat.merge([("a", [("9", [("Executive Suite - BB - NRF", 80.0, None, None, ""), ("Executive Suite", 70.0, "", None, ""), ("EXEC STE - BB", 60.0, "Room_Only", False, "")])])])
    cat.merge([("a", [("9", [(" EXEC STE ", 50.0, "RO", True, "")])])])
    assert cat.bed_and_view(("a", "9"), " EXEC STE ") == "bed and view not stated"         # stray spaces around a known name
    assert [p[0] for p in cards[0][2][0][2]] == [("Room only", "Non-refundable"), ("Meals not stated", "Cancellation not stated"), ("Breakfast", "Non-refundable")]


def test_unknown_hotels_and_rooms_are_shown_not_guessed():
    cat = Catalogue({}, {}, {})
    cards = cat.merge([("a", [("9", [("Zanzibar Tent", 50.0, "RO", True, "x")])])])
    assert len(cards) == 1 and cards[0][2][0][1] == "Zanzibar Tent" and cat.new_names


@pytest.mark.parametrize("name,a,b,wa,wb,why", [
    ("sunstay 2br in harbour city", "Harbour City C 4001", "Harbour City 2602 Marina Road", "", "", "flat"),
    ("bright royal apartment", "Garden Residences Tower 3", "Garden Residence, Tower 5, Downtown", "", "", "tower"),
    ("harbour homes coral 6", "Harbour Beach Residence", "Harbour Beach Road", "booking.com/hotel/ae/example-a.html", "booking.com/hotel/ae/example-b.html", "page"),
    ("hotel example palace", "4500 Main Bazar, Old Town", "15 A/17 North Avenue, Lake Marg, New Garden", "", "", "address"),
    ("hotel x y inn", "897 Silver Lane Oldtown", "Silver Lane, Flower Market, 898", "", "", ""),
    ("sunstay 1br luxe garden apt", "Palm House 3", "Palm House 3, Central Boulevard", "", "", "")])
def test_addresses_hold_a_merge_back(name, a, b, wa, wb, why):
    assert held_back(name, name, plain(a), plain(b), wa, wb) == why


@pytest.mark.parametrize("a,aa,b,ab,metres,phone,same", [
    ("Marigold Hotel", "1234 56 Main Bazaar Old Town", "Oyo 12345 Hotel Marigold", "1234 56 Main Bazar Road, Oldtown Bazaar", 0, False, True),
    ("Hotel XY International", "Plot 4321 Lotus Lane", "Fabhotel XY International", "Property No: 4321, Lotus Lane", 57, False, True),
    ("OYO 1111 Hotel Moon", "210 Garden Colony", "OYO 2222 Hotel Moon", "210 Garden Colony", 10, False, False),
    ("Hotel Example View", "210 Garden Colony", "FabHotel Example View", "Hillside", 10, False, False),
    ("Hotel Example Palace", "", "OYO 123 Hotel Example Palace", "", 0, True, True),
    ("Bright 1BR at Harbour Creek", "100 Harbour Street", "Modern 1BR at Harbour Creek", "100 Harbour Street", 0, False, False)])
def test_one_hotel_under_two_chain_labels(a, aa, b, ab, metres, phone, same):
    assert same_behind_a_chain(plain(a), plain(b), plain(aa), plain(ab), metres, phone) == same


def test_a_postcode_from_elsewhere_marks_a_wrong_pin():
    n = 60
    post = ["1100%02d" % (i % 50) for i in range(n)] + ["133001", "", "110055"]
    lat = np.r_[np.linspace(28.6, 28.61, n), 28.605, 28.605, 28.605]
    assert out_of_place(post, lat, np.full(n + 3, 77.2)).nonzero()[0].tolist() == [n]
    anywhere = [f"{(i * 7919) % 900000 + 100000}" for i in range(n + 3)]                  # a city without postcodes: random numbers prove nothing
    assert not out_of_place(anywhere, lat, np.full(n + 3, 55.2)).any()


# ---------------------------------------------------------------- website
def test_the_second_look_never_passes_a_rule():
    """Every pair that would join or be proposed is put to the rules, also where the first model had scored it too low for anyone to ask."""
    asked = []

    def guard(k):
        asked.append(int(k))
        return "unit" if k in (1, 3) else ""
    assert settle(np.array([0.99, 0.995, 0.8, 0.8, 0.5]), 0.98, 0.74, guard).tolist() == ["join", "unit", "possible", "unit", ""]
    assert asked == [0, 1, 2, 3]


def test_only_uncertain_pairs_are_read_again():
    assert in_band([0.0, 0.049, 0.05, 0.5, 0.98, BAND[1], 1.0]).tolist() == [False, False, True, True, True, False, False]


def test_the_judge_never_sees_a_phone_or_a_web_address():
    t = listing("Hotel Example www.example.com", "12 Garden Road, +91 98765 43210, https://example.com/x", "Oldtown", "110001", "IN", "4")
    assert "98765" not in t and "43210" not in t and "example.com" not in t
    assert t.startswith("Hotel Example | 4 stars | 12 Garden Road") and t.endswith("110001 Oldtown, IN")


def test_open_data_is_cleaned_before_the_judge_reads_it():
    assert clean("Hotel Example, example.com, tel 98765 43210") == "Hotel Example, tel"
    assert clean("12 Garden Road 110001") == "12 Garden Road 110001" and clean(None) == ""


def test_prepared_answers_are_used_only_while_they_fit():
    import pandas as pd
    saved = pd.DataFrame({"a": [5, 0], "b": [7, 3], "p": [0.4, 0.6]})
    assert answers([0, 5, 1], [3, 7, 2], [0.6, 0.4, 0.5], saved, 10).tolist() == [1, 0, -1]
    assert answers([0], [3], [0.61], saved, 10).tolist() == [-1]                          # the first model says something else now: the answer is out of date
    assert answers([0], [3], [0.6], saved.iloc[:0], 10).tolist() == [-1]


def test_cheap_checks_compare_addresses():
    import pandas as pd
    from canon.pair_llm import CHEAP
    R = lambda street, no: pd.DataFrame({"name": ["Hotel Example"], "street": [street], "no": [no], "city": ["Oldtown"], "postcode": ["110001"]})  # noqa: E731
    same, other = (dict(zip(CHEAP, cheap_features(R("Garden Road", "12"), x)[0])) for x in (R("Garden Rd", "12"), R("Harbour Street", "98")))
    assert same["number_rel"] == 1 and other["number_rel"] == 0 and same["street_sim"] > other["street_sim"] and np.isnan(same["brand_sim"])


def test_the_website_runs_the_same_rules():
    root = Path(__file__).resolve().parents[1]
    copies = [p for p in (root / "web/static/py").rglob("*.py")]
    assert len(copies) == 7
    for p in copies:
        original = root / "web/playground.py" if p.name == "playground.py" else root / "canon" / p.name
        assert p.read_text(encoding="utf-8") == original.read_text(encoding="utf-8"), f"{p.name} changed: run web/build_site_data.py"


def test_the_simulation_does_not_feed_on_itself():
    from app.engine import Engine
    names = ["Deluxe Room, 1 King Bed", "Deluxe Room Non Refundable", "Executive Suite with Breakfast", "Executive Suite", "Superior Twin Room"]
    E = Engine.__new__(Engine)                                                              # no data needed: one hotel, the simulation and the merge
    E.cat = Catalogue({("tbo", "1"): "h"}, {"h": build_book("Pearl Hotel", names, lambda F: np.zeros(len(F)), .7)}, {"h": "Pearl Hotel"})
    E.remember()
    step = [{"FromDate": "19-01-2027 00:00:00", "CancellationCharge": 100}]
    res = {"results": [{"HotelCode": "1", "Rooms": [{"Name": [names[0]], "TotalFare": 100.0, "MealType": "Room_Only", "IsRefundable": True, "CancelPolicies": step}]}]}
    first = E.simulate(res, 40)
    cards = E.cat.merge(first)
    assert E.simulate(res, 40) == first                                                     # the names the first search brought are not sold again
    assert E.simulate(res, 12) == first[:12]                                                # so the demo's slider can add suppliers to the ones already on the page
    offers = [(cancel, r) for _, _, rooms in cards for _, _, plans, _ in rooms for (_, cancel), os in plans for _, _, r in os]
    assert len(offers) > 60 and all(bool(r[5]) == (cancel == "Free cancellation") for cancel, r in offers)


def test_the_demo_colours_the_words_a_supplier_sent():
    from app.engine import words
    name = "Standard Room with Double or Twin Bed - 2AD | 2Pax"                              # the parser writes "2AD" out, the page shows it as it came
    lanes = {name[a:a + n]: lane for a, n, lane, _ in words(name, "Pearl Hotel")}
    assert lanes["Standard"] == "room" and lanes["Double"] == lanes["Twin"] == "version" and lanes["AD"] == "check"
    for x in (name, "Deluxe Room, 1 Large Twin Bed, City View", "STD DBL RM CITY VIEW - BB - NRF", "Pearl Hotel Suite", "Room", "???", ""):
        end = 0
        for a, n, _, _ in words(x, "Pearl Hotel"):
            assert end <= a and n > 0 and a + n <= len(x)                                   # inside the name, one after the other
            end = a + n


def test_a_hotel_without_rooms_is_left_out():
    cat = Catalogue({("a", "1"): "h", ("b", "1"): "h", ("a", "2"): "e"}, {}, {"h": "Pearl Hotel", "e": "Empty Hotel"})
    cards = cat.merge([("a", [("1", []), ("2", [])]), ("b", [("1", [("Deluxe Room", 90.0, "RO", True, "x")])])])
    assert [c[1] for c in cards] == ["h"] and len(cards[0][2]) == 1
