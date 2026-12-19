"""The heavier judge: an open language model, run by us and offline only, that reads the two hotel records the small model is unsure about.

This file holds what training (kaggle/pair_llm) and use share: which pairs are uncertain, and the text a model reads for a pair. Phones and web
addresses are never part of that text, because they are the evidence the result is tested with.
"""
from __future__ import annotations

import re

import numpy as np

BAND = (0.05, 0.9872176051139832)  # at or above the upper end today's model joins by itself; below the lower end almost nothing is a match


def in_band(p):
    p = np.asarray(p)
    return (p >= BAND[0]) & (p < BAND[1])


def _s(x, n=120) -> str:
    return "" if x is None or x != x else re.sub(r"\s+", " ", str(x)).strip()[:n]


def kind_of(category) -> str:
    """"lodging/private_lodging/holiday_rental_home" -> "holiday rental home"; plain "lodging" says nothing."""
    k = _s(category).split("/")[-1].replace("_", " ")
    return "" if k in ("lodging", "accommodation") else k


def fields(name, alt="", kind="", street="", no="", city="", post="", country="", brand="", stars="") -> tuple:
    """(name, kind, address) as clean strings. The brand is only said when the name does not say it already."""
    nm, al, br = _s(name), _s(alt, 60), _s(brand, 40)
    if al and al.lower() != nm.lower():
        nm += f" (also: {al})"
    if br and br.lower() not in nm.lower():
        nm += f" [{br}]"
    k, st = kind_of(kind), _s(stars, 5)
    if st:
        k = f"{k} {st} stars".strip()
    road = f"{_s(street)} {_s(no, 12)}".strip()
    town = f"{_s(post, 12)} {_s(city, 60)}".strip()
    return nm, k, ", ".join(x for x in (road, town, _s(country, 3)) if x)


def say(f: tuple, kind=True, address=True) -> str:
    return " | ".join(x for x in (f[0], f[1] if kind else "", f[2] if address else "") if x)


def metres(d: float) -> str:
    return f"{int(round(d / 10) * 10)} m" if d < 1000 else f"{d / 1000:.1f} km"


ASK = ("Both texts describe a place to stay, from two suppliers. Answer yes only if they are the same property, so that a booking for one is a booking for the other. "
       "Their map pins are {d} apart.")
QWEN = ('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct provided. Note that the answer can only be "yes" or "no".<|im_end|>\n'
        "<|im_start|>user\n<Instruct>: {q}\n<Query>: {a}\n<Document>: {b}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")


def prompt(a: str, b: str, d: str, style: str) -> str:
    """For generative judges, read as the odds of "yes" against "no". official: the wording Qwen3-Reranker was trained with. short: for our fine-tuned ones."""
    if style == "official":
        return QWEN.format(q=ASK.format(d=d), a=a, b=b)
    return f"Same property? Pins {d} apart.\nA: {a}\nB: {b}\nAnswer (yes or no):"
