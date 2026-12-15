"""Behaviour the pitch relies on. Run: .venv\\Scripts\\python.exe -m pytest -q tests"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from canon.rooms import parse_room, same_room  # noqa: E402
from canon.roomgroup import PAIR_FEATURES, HotelRooms, family_key, group, split_perks  # noqa: E402
from canon.scale import FEATURES, HotelIndex, veto  # noqa: E402
from canon.serve import Catalogue, build_book, capacity, family_title  # noqa: E402
from canon.verify import check_hotel  # noqa: E402


# ---------------------------------------------------------------- rooms
@pytest.mark.parametrize("raw", ["STANDARD", "STNDRD", "STD", "Standrd Room", "stnadard"])
def test_the_mentors_standard_example(raw):
    assert same_room(parse_room(raw), parse_room("Standard Room"))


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


@pytest.mark.parametrize("a,b", [("Apartment with Triple Bed", "Three Bedroom Apartment with Triple Bed"), ("Opera Suite", "Deluxe Opera Suite"), ("Premier Garden Villa", "Classic Garden Villa")])
def test_merges_the_model_may_never_make(a, b):
    la, lb = group(HotelRooms("Any Hotel", [a, b]), lambda F: np.full(len(F), 0.999), 0.5)
    assert la != lb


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
    assert judge(("Deluxe Room", 300, []), ("DLX ROOM", 450, [])) == "conflict"              # one wording, two rooms
    assert judge(("Deluxe Room", 300, []), ("DLX ROOM", 305, [])) == "facts"


def test_hotel_wide_photos_prove_nothing():
    lobby = [(f"Room type {i}", 0, ["lobby1", "lobby2"]) for i in range(9)]
    assert judge(("Opera Suite", 0, ["lobby1", "lobby2"]), ("Grand Opera Suite", 0, ["lobby1", "lobby2"]), *lobby) == "names_only"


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
def test_search_merges_suppliers_and_keeps_versions_apart():
    book = build_book("Pearl Hotel", ["Deluxe Room with King Bed", "Deluxe Room with Twin Bed", "Executive Suite"], by_words, 0.5)
    cat = Catalogue({("a", "1"): "H", ("b", "77"): "H"}, {"H": book}, {"H": "Pearl Hotel"})
    cards = cat.merge([("a", [("1", [("Deluxe Room with King Bed", 120.0, "RO", True, "x"), ("Executive Suite", 300.0, "RO", True, "y")])]),
                       ("b", [("77", [("DLX KING ROOM", 110.0, "BB", False, "z"), ("Deluxe Room with Twin Bed", 90.0, "RO", True, "w")])])])
    assert len(cards) == 1 and cards[0][0] == 90.0                                        # one card, cheapest price first
    deluxe = next(r for r in cards[0][2] if r[1] == "Deluxe Room")
    king = next(o for v, o in deluxe[2] if v.startswith("king"))
    assert [x[0] for x in king] == [110.0, 120.0]                                         # both suppliers' king rooms side by side, the twin apart


def test_unknown_hotels_and_rooms_are_shown_not_guessed():
    cat = Catalogue({}, {}, {})
    cards = cat.merge([("a", [("9", [("Zanzibar Tent", 50.0, "RO", True, "x")])])])
    assert len(cards) == 1 and cards[0][2][0][1] == "Zanzibar Tent" and cat.new_names
