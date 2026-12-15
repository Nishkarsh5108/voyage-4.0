"""Behaviour the pitch relies on. Run: .venv\\Scripts\\python.exe -m pytest -q tests"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from canon.rooms import parse_room, same_room  # noqa: E402
from canon.roomgroup import PAIR_FEATURES, HotelRooms, group, split_perks  # noqa: E402
from canon.scale import FEATURES, HotelIndex, veto  # noqa: E402
from canon.serve import Catalogue, build_book  # noqa: E402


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
    ("Royal Suite, 2 King Beds", "Royal Suite, 2 King Beds")])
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
                                     ("holiday inn block 5", "holiday inn block 6", "number"), ("fabhotel golden key", "hotel golden key", "")])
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
