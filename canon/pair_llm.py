"""The heavier judge: an open language model, run by us and offline only, that reads the two hotel records the small model is unsure about.

This file holds what training (kaggle/pair_llm) and use share: which pairs are uncertain, and the text a model reads for a pair. Phones and web
addresses are never part of that text, because they are the evidence the result is tested with.

In use since 20 Dec 2026 for hotels, as a second look (SecondLook, ask, settle): only the uncertain pairs get a new score, and every pair it wants to join still has to pass
Canon's vetoes. Results: reports/models/pair_llm.md. Torch is not part of Canon's environment, so the judge runs in a Python of its own (requirements-judge.txt):
    <that python> -X utf8 -m canon.pair_llm MODEL_FOLDER PAIRS.parquet SCORES.parquet [both]
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data/processed/pair_llm"
JUDGE = "student_small"  # mmBERT-small (MIT), taught by our fine-tuned Qwen3-Reranker-4B on open data only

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


WEB = re.compile(r"(https?://\S+|www\.\S+)", re.I)
PHONE = re.compile(r"\+?\d[\d\s().-]{8,}\d")


def listing(name, address="", town="", post="", country="", stars="") -> str:
    """A supplier's record with one free address line, as the judge reads it. Phones and web addresses typed into that line are cut out."""
    plain = lambda x: re.sub(r"[^\w]+", " ", _s(x, 400).lower().replace("'", "")).strip()  # noqa: E731
    return say(fields(WEB.sub(" ", name), "", "", PHONE.sub(" ", WEB.sub(" ", address)), "", town if plain(town) not in plain(address) else "", post if post and post not in address else "",
                      country, "", stars if stars and stars in "12345" else ""))


SITE = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+\.(?:com|net|org|de|fr|it|es|co\.uk|ch|at|nl|eu|info|travel|hotel)\b\S*)", re.I)
TEL = re.compile(r"\+?\d[\d\s().-]{6,}\d")


def clean(x) -> str:
    """A field of open data without web addresses and phone numbers. The same as in kaggle/pair_llm/export.py, which made the texts the judge learnt from."""
    if not isinstance(x, str) or not x:
        return ""
    x = TEL.sub(lambda m: " " if sum(c.isdigit() for c in m.group(0)) >= 8 else m.group(0), SITE.sub(" ", x))
    return re.sub(r"\s+", " ", x).strip()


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


def ask(a: list, b: list, d: list, both: bool = False, folder=None, python: str = "") -> np.ndarray:
    """The judge's log odds of "same property". Runs on this machine only: the hub is switched off, nothing is sent anywhere.

    The test on open data read every pair once, Overture's record first. both=True reads it in both orders, at twice the time, and averages: so it was done for TBO's list, where neither code comes first.

    Without torch in this Python the judge is started in its own: `python`, the variable CANON_JUDGE_PYTHON, or .venv-llm in the project folder."""
    folder = Path(folder or FOLDER / f"{JUDGE}_model")
    try:
        import torch  # noqa: F401
    except ImportError:
        pass
    else:
        os.environ["HF_HUB_OFFLINE"] = os.environ["TRANSFORMERS_OFFLINE"] = "1"
        J = Judge(folder)
        z = (J.score(a, b, d) + J.score(b, a, d)) / 2 if both else J.score(a, b, d)
        assert np.isfinite(z).all(), "the judge returned something that is not a number"
        return z
    import pandas as pd
    exe = Path(python or os.environ.get("CANON_JUDGE_PYTHON") or ROOT / ".venv-llm/Scripts/python.exe")
    for need in (exe, folder):
        if not need.exists():
            raise FileNotFoundError(f"the judge cannot run, missing: {need}")
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "pairs.parquet", Path(tmp) / "scores.parquet"
        pd.DataFrame({"a": a, "b": b, "far": d}).to_parquet(src, index=False)
        subprocess.run([str(exe), "-X", "utf8", "-m", "canon.pair_llm", str(folder), str(src), str(out), "both" if both else "once"], cwd=ROOT, check=True)
        z = pd.read_parquet(out)["logit"].to_numpy(np.float32)
    assert len(z) == len(a)
    return z


# ------------------------------------------------------------------------------------------------- the second look, as Canon uses it
def log_odds(p) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


class SecondLook:
    """A second score for the pairs today's model is unsure about; every other pair keeps the score it has.

    checks=True   between two suppliers: the judge and the cheap checks of address, brand, kind and rival candidates (94.1 % of the true pairs at 95 % precision, before 88.7 %)
    checks=False  inside one supplier's own list: the judge alone. In TBO's list the strength of rival candidates misled the checks: AI judges rejected 4 of the 13 extra joins they had seen
    `bars` are the scores that gave 95, 98 and 99 % precision on map tiles kept for that purpose."""

    def __init__(self, checks: bool = True, folder=FOLDER):
        import lightgbm as lgb
        s = json.loads((Path(folder) / "stack.json").read_text(encoding="utf-8"))[JUDGE + (", with cheap" if checks else "")]
        self.columns, self.bars = s["columns"], {float(k): v for k, v in s["bars"].items()}
        self.models = [lgb.Booster(model_str=m) for m in s["models"]]
        self.cheap = lgb.Booster(model_file=str(Path(folder) / "cheap_fields_rivals.lgb")) if checks else None
        self.kinds = json.loads((Path(folder) / "kinds.json").read_text(encoding="utf-8")) if checks else {}

    @staticmethod
    def _named(F) -> dict:
        from canon.scale import FEATURES
        return {"f_" + f: F[:, i] for i, f in enumerate(FEATURES)}

    def check(self, p, F, Ra, Rb, riv: dict) -> np.ndarray:
        """Log odds from the cheap checks. Ra, Rb: aligned tables with name, alt, street, no, city, postcode, brand, category; riv: rivals() of the whole run, cut to these pairs."""
        import pandas as pd
        C = pd.DataFrame(cheap_features(Ra, Rb), columns=CHEAP)
        for c, R in (("kind_a", Ra), ("kind_b", Rb)):
            C[c] = [self.kinds.get(kind_of(x), self.kinds[""]) for x in R["category"]] if "category" in R else self.kinds[""]
        X = pd.concat([pd.DataFrame({"p": np.asarray(p), **self._named(F), **riv}), C], axis=1)
        return log_odds(self.cheap.predict(X[self.cheap.feature_name()]))

    def score(self, p, F, judge, checks=None) -> np.ndarray:
        """p: today's scores; F: canon.scale features; judge: log odds from ask(), read only inside the band; checks: log odds from check()."""
        import pandas as pd
        assert (checks is not None) == (self.cheap is not None), "this version was fitted " + ("with" if self.cheap else "without") + " the cheap checks"
        z, k = np.asarray(p, dtype=float).copy(), in_band(p)
        if k.any():
            X = pd.DataFrame({"lp": log_odds(p), **self._named(F), JUDGE: judge, "cheap_fields_rivals": checks if checks is not None else np.nan}).loc[k, self.columns]
            assert np.isfinite(X[[JUDGE]].to_numpy(float)).all(), "an uncertain pair was not read by the judge"
            z[k] = np.mean([m.predict(X) for m in self.models], axis=0)
        return z


def answers(a, b, p, saved, n: int) -> np.ndarray:
    """Where each pair of a run stands in a table of answers prepared earlier (columns a, b, p; a < b < n), -1 where there is none.

    An answer only counts when the first model gives the pair the same score now as then: after any change to the records or the model it is out of date and not used."""
    key = saved["a"].to_numpy(np.int64) * n + saved["b"].to_numpy(np.int64)
    o = np.argsort(key)
    mine = np.asarray(a, dtype=np.int64) * n + np.asarray(b, dtype=np.int64)
    at = o[np.minimum(np.searchsorted(key[o], mine), len(o) - 1)] if len(o) else np.zeros(len(mine), dtype=np.int64)
    if not len(o):
        return np.full(len(mine), -1)
    return np.where((key[at] == mine) & (np.abs(saved["p"].to_numpy()[at] - np.asarray(p)) < 1e-4), at, -1)


def settle(z, sure: float, likely: float, guard) -> np.ndarray:
    """What happens to each pair after the second look: "join" from `sure` on, "possible" from `likely` on, "" below. A pair that a rule forbids gets the rule's name instead.

    guard(k) returns that name or "". It is asked about every pair that would join or be proposed, also where the first model had scored the pair so low that nobody had asked before."""
    out = np.full(len(z), "", dtype=object)
    for k in np.flatnonzero(np.asarray(z) >= min(sure, likely)):
        out[k] = guard(k) or ("join" if z[k] >= sure else "possible")
    return out


if __name__ == "__main__":
    import sys

    import pandas as pd
    P = pd.read_parquet(sys.argv[2])
    P.assign(logit=ask(P["a"].tolist(), P["b"].tolist(), P["far"].tolist(), both=sys.argv[4:] == ["both"], folder=sys.argv[1]))[["logit"]].to_parquet(sys.argv[3], index=False)
