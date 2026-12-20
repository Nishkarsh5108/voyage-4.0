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


# ------------------------------------------------------------------------------------------------- the same fields without a language model
CHEAP = ["street_sim", "street_part", "number_rel", "city_sim", "post_sim", "post_start", "brand_sim", "name_ratio", "name_sort", "name_set", "name_part", "name_jw", "alt_set",
         "left_a", "left_b", "left_told", "left_generic", "initials", "kind_a", "kind_b"]
GENERIC = frozenset("""hotel hotels hostel hostal inn motel lodge resort spa suites suite apartment apartments apartamentos appartement appartements ferienwohnung ferienwohnungen ferienhaus
    guest house guesthouse pension gasthof gasthaus residence residences villa villas casa chalet cottage cottages camping bnb b and the by de la le el di da do des du del der die das am im zum zur
    restaurant bar cafe rooms room homestay bed breakfast holiday holidays rental rentals vacation home homes albergo hôtel hôtels gite gîte chambre chambres hotes hôtes hof haus""".split())
WORDS = re.compile(r"[^\W_]+")


def _norm(x) -> str:
    import unicodedata
    return " ".join(WORDS.findall("".join(c for c in unicodedata.normalize("NFKD", _s(x, 200).lower()) if not unicodedata.combining(c))))


def cheap_features(Ra, Rb) -> np.ndarray:
    """String comparisons of every field the judge reads, for two aligned tables of records. This is the control: what the fields are worth without a language model."""
    from rapidfuzz import fuzz
    from rapidfuzz.distance import JaroWinkler
    from rapidfuzz.process import cpdist
    n = len(Ra)
    col = lambda R, c: [_norm(x) for x in R[c]] if c in R else [""] * n  # noqa: E731
    na, nb, aa, ab, ca, cb, ba, bb = col(Ra, "name"), col(Rb, "name"), col(Ra, "alt"), col(Rb, "alt"), col(Ra, "city"), col(Rb, "city"), col(Ra, "brand"), col(Rb, "brand")
    sa, sb = ([f"{x} {y}".strip() for x, y in zip(col(R, "street"), col(R, "no"))] for R in (Ra, Rb))
    pa, pb = ([x.replace(" ", "") for x in col(R, "postcode")] for R in (Ra, Rb))

    def sim(x, y, f):
        v = cpdist(x, y, scorer=f, dtype=np.float32, workers=4)
        v[[not u or not w for u, w in zip(x, y)]] = np.nan
        return v

    digits = lambda s: {w.lstrip("0") for w in re.findall(r"\d+", s)}  # noqa: E731
    F = np.full((n, len(CHEAP)), np.nan, dtype=np.float32)
    F[:, 0], F[:, 1] = sim(sa, sb, fuzz.token_set_ratio), sim(sa, sb, fuzz.partial_ratio)
    F[:, 3], F[:, 4], F[:, 6] = sim(ca, cb, fuzz.token_set_ratio), sim(pa, pb, fuzz.ratio), sim(ba, bb, fuzz.token_set_ratio)
    for k, f in ((7, fuzz.ratio), (8, fuzz.token_sort_ratio), (9, fuzz.token_set_ratio), (10, fuzz.partial_ratio), (11, JaroWinkler.normalized_similarity)):
        F[:, k] = sim(na, nb, f)
    F[:, 12] = np.fmax(np.fmax(sim(aa, nb, fuzz.token_set_ratio), sim(na, ab, fuzz.token_set_ratio)), sim(aa, ab, fuzz.token_set_ratio))
    for i in range(n):
        da, db = digits(sa[i]), digits(sb[i])
        if da and db:
            F[i, 2] = 1.0 if da & db else 0.0
        if pa[i] and pb[i]:
            F[i, 5] = sum(1 for _ in iter_same(pa[i], pb[i]))
        wa, wb = set(na[i].split()), set(nb[i].split())
        la, lb = wa - wb, wb - wa
        told = set(f"{sa[i]} {sb[i]} {ca[i]} {cb[i]} {ba[i]} {bb[i]}".split())  # words of one name that the other record says in its address, town or brand
        left = la | lb
        F[i, 13], F[i, 14] = len(la - GENERIC), len(lb - GENERIC)
        F[i, 15] = len([w for w in left if w in told and w not in GENERIC])
        F[i, 16] = len(left & GENERIC)
        ia, ib = "".join(w[0] for w in na[i].split()), "".join(w[0] for w in nb[i].split())
        F[i, 17] = float((len(ia) > 2 and ia in nb[i].split()) or (len(ib) > 2 and ib in na[i].split()))
    return F


def iter_same(x: str, y: str):
    for u, v in zip(x, y):
        if u != v:
            return
        yield u



def rivals(a, b, q, source) -> dict:
    """How strong the competing candidates of both records are, in another source (x) and in the record's own (s). Reads scores only. Same as in kaggle/pair_llm/export.py."""
    a, b, q, source = np.asarray(a), np.asarray(b), np.asarray(q), np.asarray(source)
    n, e, cross = len(source), np.arange(len(a)), source[a] != source[b]
    node, peer, pair, res = np.concatenate([a, b]), np.concatenate([b, a]), np.concatenate([e, e]), {}
    for nme, use, own in (("x", source[node] != source[peer], cross), ("s", source[node] == source[peer], ~cross)):
        nd, pr = node[use], pair[use]
        o = np.lexsort((-q[pr], nd))
        nd, pr = nd[o], pr[o]
        start = np.flatnonzero(np.r_[True, nd[1:] != nd[:-1]])
        rank = np.arange(len(nd)) - np.repeat(start, np.diff(np.r_[start, len(nd)]))
        b1, b2, cnt = np.zeros(n, np.float32), np.zeros(n, np.float32), np.zeros(n, np.int16)
        b1[nd[rank == 0]], b2[nd[rank == 1]] = q[pr[rank == 0]], q[pr[rank == 1]]
        np.add.at(cnt, nd[q[pr] >= 0.5], 1)
        ra, rb = np.where(own & (b1[a] <= q), b2[a], b1[a]), np.where(own & (b1[b] <= q), b2[b], b1[b])
        res[f"rival_{nme}_max"], res[f"rival_{nme}_min"], res[f"likely_{nme}_max"] = np.maximum(ra, rb), np.minimum(ra, rb), np.maximum(cnt[a], cnt[b]) - (own & (q >= 0.5))
    return res


# ------------------------------------------------------------------------------------------------- running a judge
class Judge:
    """One fine-tuned judge on one GPU or on the CPU. `score` returns log odds of "same property". Needs torch and transformers, which the rest of Canon does not."""

    def __init__(self, folder, base: str = "", device: str = "", four_bit: bool = False, max_len: int = 160):
        import os
        os.environ.setdefault("USE_HUB_KERNELS", "0")
        import torch
        from transformers import AutoModelForCausalLM, AutoModelForSequenceClassification, AutoTokenizer
        self.torch, self.max_len, self.gen = torch, max_len, bool(base)
        self.dev = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(folder)
        half = torch.float32 if self.dev == "cpu" else torch.float16
        if self.gen:  # a LoRA adapter on its base model, read as yes against no
            from peft import PeftModel
            kw = {}
            if four_bit:
                from transformers import BitsAndBytesConfig
                kw = {"quantization_config": BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=half), "device_map": {"": 0}}
            m = AutoModelForCausalLM.from_pretrained(base, dtype=half, **kw)
            m = m if four_bit else m.to(self.dev)
            W = m.get_output_embeddings().weight
            self.diff = W[self.tok.convert_tokens_to_ids("yes")].detach().float() - W[self.tok.convert_tokens_to_ids("no")].detach().float()
            self.m = PeftModel.from_pretrained(m, folder).eval()
            self.body = self.m.base_model.model.model
        else:
            self.m = AutoModelForSequenceClassification.from_pretrained(folder, dtype=half).to(self.dev).eval()

    def score(self, a: list, b: list, d: list, batch: int = 64) -> np.ndarray:
        """a, b: record texts from say(); d: distances from metres()."""
        torch = self.torch
        if self.gen:
            ids = self.tok([prompt(x, y, z, "short") for x, y, z in zip(a, b, d)], truncation=True, max_length=self.max_len, add_special_tokens=False)["input_ids"]
        else:
            ids = self.tok([f"{z} ; {x}" for x, z in zip(a, d)], b, truncation="longest_first", max_length=self.max_len)["input_ids"]
        out, order = np.zeros(len(ids), np.float32), np.argsort([-len(x) for x in ids], kind="stable")
        with torch.inference_mode():
            for s in range(0, len(order), batch):
                k = order[s:s + batch]
                n = max(len(ids[i]) for i in k)
                t, m = torch.full((len(k), n), self.tok.pad_token_id), torch.zeros((len(k), n), dtype=torch.long)
                for r, i in enumerate(k):
                    t[r, :len(ids[i])], m[r, :len(ids[i])] = torch.tensor(ids[i]), 1
                t, m = t.to(self.dev), m.to(self.dev)
                if self.gen:
                    h = self.body(input_ids=t, attention_mask=m).last_hidden_state
                    z = h[torch.arange(len(k), device=t.device), m.sum(1) - 1].float() @ self.diff
                else:
                    z = self.m(input_ids=t, attention_mask=m).logits.squeeze(-1)
                out[k] = z.float().cpu().numpy()
        return out
