"""What address, postcode, listing page and phone say about two hotel records, after the name-and-pin model has scored them.

canon/scale.py never reads these fields, because open data states them too rarely. A supplier's own catalogue states them for most hotels, and there they
settle two kinds of mistakes the model cannot see:

  held_back              the names agree, but the addresses speak of two flats, two towers or two places: they stay two hotels, whatever the score
  same_behind_a_chain    "OYO 12345 Hotel Marigold" and "Marigold Hotel" at one street number: one hotel under two labels
  out_of_place           the postcode belongs to another region than the postcodes around the pin: the pin is wrong, so nearness proves nothing
"""
from __future__ import annotations

import re

import numpy as np
from rapidfuzz import fuzz
from scipy.spatial import cKDTree

from canon.scale import UNIT, veto

PAGE = re.compile(r"booking\.com/hotel/[a-z]{2}/([^.?/#]+)")
TOWER = re.compile(r"\b(?:tower|building|bldg) ?(\d+|[a-z])\b")
WORD = re.compile(r"[a-z]{4,}")
COMMON = frozenset("road street near delhi dubai india nagar block marg hotel hotels united arab emirates opposite behind city area market sector floor building tower".split())
# Labels that a chain puts in front of a hotel's own name, with or without its own number. Found by counting first words in TBO's Delhi list.
CHAIN = re.compile(r"^((super|oyo|flagship) )*(oyo( rooms?| flagship| homes?)?|capital o|collection o|spot on|silverkey|hotel o|townhouse( oak)?|fab ?(hotel|express)( prime)?"
                   r"|treebo( trend| tryst| trip| premium)?|roomshala|via|bluo)( \d+)?\b")
NOT_THE_NAME = frozenset("hotel hotels the a by new delhi dubai india uae ncr".split())


def plain(s) -> str:
    return re.sub(r"[^\w]+", " ", str(s or "").lower().replace("'", "")).strip()


def house_numbers(addr: str) -> set:
    """Numbers of two to five digits: house, plot and flat numbers. One digit is a street or a floor, six digits are a postcode."""
    return {x.lstrip("0") for x in re.findall(r"\d+", addr) if 2 <= len(x.lstrip("0")) <= 5}


def streets(addr: str) -> set:
    return set(WORD.findall(addr)) - COMMON


def held_back(name_a: str, name_b: str, addr_a: str, addr_b: str, web_a: str = "", web_b: str = "") -> str:
    """Why two records with matching names must not be merged, or an empty string. Names and addresses as plain() returns them.

    page      both have a page on booking.com and it is not the same page: one operator, two listings
    tower     the addresses name two towers or buildings ("Tower 3", "Tower 5")
    flat      the name is a single flat ("2BR in Harbour City") and the addresses do not state the same number
    address   no house number and no street word in common
    """
    pa, pb = PAGE.search(web_a or ""), PAGE.search(web_b or "")
    if pa and pb and pa.group(1) != pb.group(1):
        return "page"
    ta, tb = set(TOWER.findall(addr_a)), set(TOWER.findall(addr_b))
    if ta and tb and not ta & tb:
        return "tower"
    na, nb = house_numbers(addr_a), house_numbers(addr_b)
    if (UNIT.search(name_a) or UNIT.search(name_b)) and (na or nb) and not na & nb:
        return "flat"
    if na and nb and not na & nb and not streets(addr_a) & streets(addr_b):
        return "address"
    return ""


def own_name(name: str) -> tuple[str, str]:
    """("oyo 12345 hotel marigold") -> ("marigold", "12345"): the hotel's own name without the chain's label and filler words, and the chain's number."""
    m = CHAIN.match(name)
    rest = name[m.end():] if m else name
    num = re.search(r"\d+", m.group(0)) if m else None
    return " ".join(sorted(t for t in rest.split() if t not in NOT_THE_NAME)), num.group(0) if num else ""


def same_behind_a_chain(name_a: str, name_b: str, addr_a: str, addr_b: str, metres: float, own_phone: bool = False) -> bool:
    """One hotel under two labels: the same own name within 200 m, and the same house number in the same street, or a phone that only they share.

    own_phone: both state the same phone number and hardly any other hotel does (a chain's call centre proves nothing).
    """
    (a, ca), (b, cb) = own_name(name_a), own_name(name_b)
    if not a or not b or metres > 200 or (ca and cb and ca != cb) or fuzz.ratio(a, b) < 92 or veto(a, b):
        return False
    return own_phone or bool(house_numbers(addr_a) & house_numbers(addr_b) and streets(addr_a) & streets(addr_b))


def out_of_place(post, lat, lon, near: int = 30, least: float = 0.1, sure: float = 0.6) -> np.ndarray:
    """True where a six-digit postcode starts with two digits that fewer than one in ten of the nearest records with a postcode share.

    Only where most of those neighbours agree on one region: Dubai has no postcodes, and what suppliers type there is random."""
    region = np.array([p[:2] if re.fullmatch(r"[1-9]\d{5}", p) else "" for p in (str(x or "").replace(" ", "") for x in post)])
    out = np.zeros(len(region), dtype=bool)
    has = np.flatnonzero(region != "")
    if len(has) <= near:
        return out
    xy = np.column_stack([np.asarray(lat, dtype=float)[has], np.asarray(lon, dtype=float)[has] * np.cos(np.radians(np.asarray(lat, dtype=float)[has]))])
    _, k = cKDTree(xy).query(xy, k=near + 1)
    around = np.sort(region[has].astype(int)[k[:, 1:]], axis=1)
    agree = np.array([np.unique(r, return_counts=True)[1].max() for r in around]) / near
    out[has] = ((around == region[has].astype(int)[:, None]).mean(1) < least) & (agree >= sure)
    return out
