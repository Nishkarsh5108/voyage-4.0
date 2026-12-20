"""Rate plans: one room category is sold with or without breakfast, refundable or not. Meals and cancellation tell the offers inside a category apart.

    Executive Suite                          the category (canon/roomgroup.py)
      Room only, non-refundable              a rate plan: every supplier that sells it is behind one line, the best price in front
      Breakfast, non-refundable
      Breakfast, free cancellation

Suppliers send the terms in fields ("BreakFast", "BB", "Bed & Breakfast", refundable yes or no) or only inside the room name ("DLX KING - BB - NRF").
A field counts before the name, because the field is what gets booked. Terms that nobody states are shown as not stated, never filled in.
"""
from __future__ import annotations

import re

from canon.roomgroup import split_perks
from canon.rooms import normalise, parse_room

MEALS = {"RO": "Room only", "BB": "Breakfast", "HB": "Half board", "FB": "Full board", "AI": "All inclusive"}
CANCEL = {True: "Free cancellation", False: "Non-refundable", "partial": "Partly refundable"}
NO_MEALS, NO_CANCEL = "Meals not stated", "Cancellation not stated"
ONLY_A_DISCOUNT = re.compile(r"%|\boff\b|discount|credit|upgrade", re.I)  # "20% off breakfast" is no breakfast
SHIFT = 16                                                                 # a plan number fits below the family number, see serve.Catalogue.merge


def meals(sent, guests: int = 2) -> str | None:
    """The meal field of any supplier as one of our words; None when it is empty. Breakfast for fewer people than travel is not "Breakfast"."""
    s = normalise(str(sent or "").replace("_", " "))
    if not s or s in ("not stated", "unknown", "none", "null"):
        return None
    m = re.search(r"breakfast for (\d)", s)
    if m and int(m.group(1)) < guests:
        return f"Breakfast for {m.group(1)}"
    if "breakfast" in s and "lunch" in s and "dinner" not in s:
        return "Breakfast and lunch"
    if "breakfast" in s and "dinner" in s and "lunch" not in s:
        return MEALS["HB"]
    b = parse_room(s).board
    return MEALS[b] if b else s.capitalize()                               # "lunch": a plan of its own, under the supplier's word


def terms(name: str) -> tuple:
    """(meals or None, cancellation or None) as the room name states them."""
    core, perks = split_perks(name)
    p = parse_room(" , ".join([core, *(x for x in perks if not ONLY_A_DISCOUNT.search(x))]))
    return MEALS.get(p.board), CANCEL.get(p.refundable)


class _Meals(dict):
    """Meal field -> plan number for one value of the refundable field; a value is read the first time it is seen."""

    def __init__(self, plans, refundable):
        super().__init__()
        self.plans, self.refundable = plans, refundable

    def __missing__(self, meal):
        m, c = meals(meal, self.plans.guests), CANCEL.get(self.refundable)
        self[meal] = v = -1 if m is None or c is None else self.plans.number(m, c)
        return v


class Plans(dict):
    """plans[refundable field][meal field] -> plan number; -1 means that a field is empty and the name has to say it. Two plain lookups, because this
    runs for every offer of every supplier."""

    def __init__(self, guests: int = 2):
        super().__init__()
        self.guests, self.titles, self._number, self._names = guests, [], {}, {}

    def number(self, meal: str, cancel: str) -> int:
        k = (meal, cancel)
        if k not in self._number:
            self._number[k] = len(self.titles)
            self.titles.append(k)
        return self._number[k]

    def __missing__(self, refundable):
        self[refundable] = v = _Meals(self, refundable)
        return v

    def from_name(self, name: str, meal, refundable) -> int:
        k = (name, meal, refundable)
        v = self._names.get(k)
        if v is None:
            m, c = terms(name)
            v = self._names[k] = self.number(meals(meal, self.guests) or m or NO_MEALS, CANCEL.get(refundable) or c or NO_CANCEL)
        return v
