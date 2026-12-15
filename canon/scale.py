"""Hotel matching for millions of records on one CPU machine.

canon/match.py compares every name of a city with every other name of that city. That is fine for 12 cities and quadratic
beyond them. Here the work per record depends on how many hotels stand within a kilometre, not on how many exist in total:

  encode      names become sorted arrays of word hashes and letter-trigram hashes (compiled code over the raw UTF-8 bytes)
  weigh       every word and trigram is weighted by how rare it is *around the hotel* (half-degree tile), smoothed towards
              its worldwide rarity: "dubai" and "marina" tell nothing apart in Dubai, the same words are strong evidence elsewhere
  candidates  a distance grid gives each record its neighbours within `radius`; the best few by name and the nearest few are kept.
              Records with the same normalised name up to 30 km apart are added, for suppliers with a wrong map pin
  features    compiled pair features: agreement, and above all the weight of the words that do NOT agree on either side
  cluster     accepted pairs are merged strongest first; a merge that would stretch a hotel beyond `max_span` is refused

Phones, websites and Wikidata ids are never read here: they are the independent evidence the result is tested with.
Everything takes numpy arrays, so a new supplier feed can be matched against an existing index with `queries=`.
"""
from __future__ import annotations

import math
import re

import numpy as np
from numba import get_num_threads, get_thread_id, njit, prange

MAX_TOK, MAX_TRI = 16, 48
CELL = 0.01           # grid row height in degrees (1.11 km), must be at least the search radius
M_PER_DEG = 111_194.9
FEATURES = ["dist_m", "log_dist", "tok_cos", "tok_contain", "tri_cos", "tri_contain", "tok_unmatched_min", "tok_unmatched_max",
            "tok_unmatched_top_min", "tok_unmatched_top_max", "tok_matched_weight", "tok_matched_top", "n_tok_min", "n_tok_max",
            "number_conflict", "type_conflict", "postcode_eq", "same_source", "rank_name", "rank_geo", "density", "coord_decimals_min"]

TYPE_WORDS = {"hotel": 1, "hotels": 1, "hostel": 2, "hostels": 2, "backpackers": 2, "apartment": 4, "apartments": 4, "apartamentos": 4, "residence": 4,
              "residences": 4, "residency": 4, "flat": 4, "flats": 4, "studio": 4, "studios": 4, "suites": 4, "villa": 8, "villas": 8, "chalet": 8, "cottage": 8,
              "cottages": 8, "cabin": 8, "cabins": 8, "house": 16, "guesthouse": 16, "pension": 16, "homestay": 16, "bnb": 16, "motel": 32, "resort": 64,
              "camping": 128, "campground": 128, "camp": 128}


@njit(cache=True)
def _fnv(data, a, b):
    h = np.uint32(2166136261)
    for i in range(a, b):
        h = np.uint32((h ^ np.uint32(data[i])) * np.uint32(16777619))
    return h


def _hash_word(w: str) -> int:
    return int(_fnv(np.frombuffer(w.encode(), dtype=np.uint8), 0, len(w.encode())))


@njit(cache=True)
def _sort_unique(x, n):
    for i in range(1, n):
        v = x[i]
        j = i - 1
        while j >= 0 and x[j] > v:
            x[j + 1] = x[j]
            j -= 1
        x[j + 1] = v
    m = 0
    for i in range(n):
        if m == 0 or x[i] != x[m - 1]:
            x[m] = x[i]
            m += 1
    return m


@njit(parallel=True, cache=True)
def _encode(data, off, type_h, type_v):
    n = len(off) - 1
    tok = np.zeros((n, MAX_TOK), dtype=np.uint32)
    tri = np.zeros((n, MAX_TRI), dtype=np.uint32)
    ntok = np.zeros(n, dtype=np.uint8)
    ntri = np.zeros(n, dtype=np.uint8)
    num = np.zeros(n, dtype=np.uint32)      # combined hash of the number words, 0 when there is none
    typ = np.zeros(n, dtype=np.uint8)
    name_h = np.zeros(n, dtype=np.uint64)
    for i in prange(n):
        a, b = off[i], off[i + 1]
        k = t = 0
        full = np.uint64(1469598103934665603)
        s = a
        while s < b:
            while s < b and data[s] == 32:
                s += 1
            e = s
            digits = e < b
            while e < b and data[e] != 32:
                if not (48 <= data[e] <= 57):
                    digits = False
                full = np.uint64((full ^ np.uint64(data[e])) * np.uint64(1099511628211))
                e += 1
            if e > s:
                full = np.uint64((full ^ np.uint64(32)) * np.uint64(1099511628211))
                h = _fnv(data, s, e)
                if k < MAX_TOK:
                    tok[i, k] = h
                    k += 1
                if digits:
                    num[i] ^= h
                for q in range(len(type_h)):
                    if type_h[q] == h:
                        typ[i] |= type_v[q]
                # letter trigrams of " word "
                c0, c1 = np.uint32(32), np.uint32(data[s])
                for p in range(s + 1, e + 1):
                    c2 = np.uint32(data[p]) if p < e else np.uint32(32)
                    if t < MAX_TRI:
                        tri[i, t] = np.uint32(((c0 << np.uint32(16)) | (c1 << np.uint32(8)) | c2) * np.uint32(2654435761))
                        t += 1
                    c0, c1 = c1, c2
            s = e
        ntok[i] = _sort_unique(tok[i], k)
        ntri[i] = _sort_unique(tri[i], t)
        name_h[i] = full
    return tok, ntok, tri, ntri, num, typ, name_h


@njit(parallel=True, cache=True)
def _weigh(codes, cnt, tile, smooth, bits):
    """Weight = -log(share of records around here that use the word), smoothed towards the worldwide share."""
    n, m = codes.shape
    size = 1 << bits
    mask = np.uint64(size - 1)
    g = np.zeros(size, dtype=np.int32)
    loc = np.zeros(size, dtype=np.int32)
    nt = np.zeros(1 << 20, dtype=np.int32)
    for i in range(n):
        nt[tile[i] & 0xFFFFF] += 1
        for k in range(cnt[i]):
            g[np.uint64(codes[i, k]) & mask] += 1
            loc[(np.uint64(codes[i, k]) ^ (np.uint64(tile[i]) * np.uint64(0x9E3779B97F4A7C15)) >> np.uint64(7)) & mask] += 1
    W = np.zeros((n, m), dtype=np.float32)
    for i in prange(n):
        here = nt[tile[i] & 0xFFFFF]
        for k in range(cnt[i]):
            world = g[np.uint64(codes[i, k]) & mask] / n
            near = loc[(np.uint64(codes[i, k]) ^ (np.uint64(tile[i]) * np.uint64(0x9E3779B97F4A7C15)) >> np.uint64(7)) & mask]
            W[i, k] = max(0.05, -math.log((near + smooth * world) / (here + smooth)))
    return W


def grid(lat, lon):
    """Row and column of each record; columns are as wide in metres as rows are high. Returns sort order and sorted keys."""
    row = np.floor((lat + 90.0) / CELL).astype(np.int64)
    width = CELL / np.maximum(np.cos(np.radians((row + 0.5) * CELL - 90.0)), 0.01)
    col = np.floor((lon + 180.0) / width).astype(np.int64)
    key = (row << 20) | col
    order = np.argsort(key, kind="stable")
    return order.astype(np.int32), key[order]


@njit(cache=True)
def _dist(la1, lo1, la2, lo2):
    x = (lo2 - lo1) * math.cos(math.radians(0.5 * (la1 + la2)))
    y = la2 - la1
    return M_PER_DEG * math.sqrt(x * x + y * y)


@njit(cache=True)
def _cos(ca, na, wa, ra, cb, nb, wb, rb):
    i = j = 0
    s = 0.0
    while i < na and j < nb:
        if ca[i] == cb[j]:
            s += wa[i] * wb[j]
            i += 1
            j += 1
        elif ca[i] < cb[j]:
            i += 1
        else:
            j += 1
    return s / (ra * rb + 1e-9)


@njit(parallel=True, cache=True)
def _norms(W, cnt):
    r = np.zeros(len(cnt), dtype=np.float32)
    for i in prange(len(cnt)):
        s = 0.0
        for k in range(cnt[i]):
            s += W[i, k] * W[i, k]
        r[i] = math.sqrt(s)
    return r


@njit(parallel=True)  # not cached: numba cannot cache code that reads the thread id
def _neighbours(q, lat, lon, order, skey, tok, ntok, wt, rt, tri, ntri, wr, rr, radius, k_name, k_geo, near_m, min_s):
    nq = len(q)
    K = k_name + k_geo
    cand = np.full((nq, K), -1, dtype=np.int32)
    rank_n = np.zeros((nq, K), dtype=np.uint8)
    rank_g = np.zeros((nq, K), dtype=np.uint8)
    dens = np.zeros(nq, dtype=np.int32)
    look = np.zeros(get_num_threads(), dtype=np.int64)
    for qi in prange(nq):
        i = q[qi]
        bs = np.full(k_name, -1.0)
        bj = np.full(k_name, -1, dtype=np.int32)
        gd = np.full(k_geo, 1e18)
        gj = np.full(k_geo, -1, dtype=np.int32)
        row = int(math.floor((lat[i] + 90.0) / CELL))
        seen = 0
        for r in range(row - 1, row + 2):
            width = CELL / max(math.cos(math.radians((r + 0.5) * CELL - 90.0)), 0.01)
            dl = radius / M_PER_DEG / max(math.cos(math.radians(lat[i])), 0.01)
            c0 = int(math.floor((lon[i] - dl + 180.0) / width))
            c1 = int(math.floor((lon[i] + dl + 180.0) / width))
            lo = np.searchsorted(skey, (r << 20) | max(c0, 0))
            hi = np.searchsorted(skey, ((r << 20) | c1) + 1)
            for z in range(lo, hi):
                j = order[z]
                if j == i:
                    continue
                d = _dist(lat[i], lon[i], lat[j], lon[j])
                if d > radius:
                    continue
                seen += 1
                if d < near_m and d < gd[k_geo - 1]:
                    p = k_geo - 1
                    while p > 0 and gd[p - 1] > d:
                        gd[p], gj[p] = gd[p - 1], gj[p - 1]
                        p -= 1
                    gd[p], gj[p] = d, j
                s = 0.5 * _cos(tok[i], ntok[i], wt[i], rt[i], tok[j], ntok[j], wt[j], rt[j]) + 0.5 * _cos(tri[i], ntri[i], wr[i], rr[i], tri[j], ntri[j], wr[j], rr[j])
                if s < min_s:
                    continue
                s -= 0.05 * d / radius
                if s > bs[k_name - 1]:
                    p = k_name - 1
                    while p > 0 and bs[p - 1] < s:
                        bs[p], bj[p] = bs[p - 1], bj[p - 1]
                        p -= 1
                    bs[p], bj[p] = s, j
        m = 0
        for p in range(k_name):
            if bj[p] >= 0:
                cand[qi, m], rank_n[qi, m] = bj[p], p + 1
                m += 1
        for p in range(k_geo):
            if gj[p] < 0:
                continue
            for z in range(m):
                if cand[qi, z] == gj[p]:
                    rank_g[qi, z] = p + 1
                    break
            else:
                cand[qi, m], rank_g[qi, m] = gj[p], p + 1
                m += 1
        dens[qi] = seen
        look[get_thread_id()] += seen
    return cand, rank_n, rank_g, dens, look.sum()


@njit(cache=True)
def _flatten(q, pos, cand, rn, rg):
    """Each unordered pair once, with the best rank from either side. pos[i] = row of record i in cand, -1 when it was not a query."""
    nq, K = cand.shape
    n = 0
    for qi in range(nq):
        for k in range(K):
            n += cand[qi, k] >= 0
    A, B = np.empty(n, dtype=np.int32), np.empty(n, dtype=np.int32)
    RN, RG = np.empty(n, dtype=np.uint8), np.empty(n, dtype=np.uint8)
    m = 0
    for qi in range(nq):
        i = q[qi]
        for k in range(K):
            j = cand[qi, k]
            if j < 0:
                continue
            a, b = rn[qi, k], rg[qi, k]
            dup = False
            if pos[j] >= 0:
                for z in range(K):
                    if cand[pos[j], z] == i:
                        dup = i > j
                        a2, b2 = rn[pos[j], z], rg[pos[j], z]
                        a = min(a, a2) if a and a2 else max(a, a2)
                        b = min(b, b2) if b and b2 else max(b, b2)
                        break
            if dup:
                continue
            A[m], B[m], RN[m], RG[m] = min(i, j), max(i, j), a, b
            m += 1
    return A[:m], B[:m], RN[:m], RG[:m]


def _same_name_far(name_h, lat, lon, radius, far_m=30_000.0, max_group=12):
    """Pairs with an identical normalised name between `radius` and `far_m` apart; names used by many records are skipped."""
    order = np.argsort(name_h, kind="stable").astype(np.int32)
    return _far(order, name_h[order], lat, lon, radius, far_m, max_group)


@njit(cache=True)
def _far(order, h, lat, lon, radius, far_m, max_group):
    out_a, out_b = [np.int32(0) for _ in range(0)], [np.int32(0) for _ in range(0)]
    i, n = 0, len(h)
    while i < n:
        j = i + 1
        while j < n and h[j] == h[i]:
            j += 1
        if 2 <= j - i <= max_group:
            for x in range(i, j):
                for y in range(x + 1, j):
                    a, b = order[x], order[y]
                    if radius < _dist(lat[a], lon[a], lat[b], lon[b]) <= far_m:
                        out_a.append(min(a, b))
                        out_b.append(max(a, b))
        i = j
    return np.array(out_a, dtype=np.int32), np.array(out_b, dtype=np.int32)


@njit(parallel=True, cache=True)
def _features(A, B, RN, RG, lat, lon, tok, ntok, wt, rt, tri, ntri, wr, rr, num, typ, post, src, dens, dec):
    n = len(A)
    F = np.empty((n, 22), dtype=np.float32)
    for x in prange(n):
        a, b = A[x], B[x]
        d = _dist(lat[a], lon[a], lat[b], lon[b])
        i = j = 0
        both = sa = sb = ua = ub = ta = tb = top = 0.0
        na, nb = ntok[a], ntok[b]
        while i < na or j < nb:
            if j >= nb or (i < na and tok[a, i] < tok[b, j]):
                w = wt[a, i]
                sa += w
                ua += w
                ta = max(ta, w)
                i += 1
            elif i >= na or tok[a, i] > tok[b, j]:
                w = wt[b, j]
                sb += w
                ub += w
                tb = max(tb, w)
                j += 1
            else:
                w = min(wt[a, i], wt[b, j])
                both += w
                top = max(top, w)
                sa += wt[a, i]
                sb += wt[b, j]
                i += 1
                j += 1
        i = j = 0
        rb_ = ra_ = rboth = 0.0
        for k in range(ntri[a]):
            ra_ += wr[a, k]
        for k in range(ntri[b]):
            rb_ += wr[b, k]
        while i < ntri[a] and j < ntri[b]:
            if tri[a, i] == tri[b, j]:
                rboth += min(wr[a, i], wr[b, j])
                i += 1
                j += 1
            elif tri[a, i] < tri[b, j]:
                i += 1
            else:
                j += 1
        f = F[x]
        f[0], f[1] = d, math.log1p(d)
        f[2] = _cos(tok[a], na, wt[a], rt[a], tok[b], nb, wt[b], rt[b])
        f[3] = both / max(min(sa, sb), 1e-6)
        f[4] = _cos(tri[a], ntri[a], wr[a], rr[a], tri[b], ntri[b], wr[b], rr[b])
        f[5] = rboth / max(min(ra_, rb_), 1e-6)
        f[6], f[7] = min(ua, ub), max(ua, ub)
        f[8], f[9] = min(ta, tb), max(ta, tb)
        f[10], f[11] = both, top
        f[12], f[13] = min(na, nb), max(na, nb)
        f[14] = 0.0 if num[a] == num[b] else (2.0 if num[a] and num[b] else 1.0)
        f[15] = 0.0 if (typ[a] & typ[b]) or (typ[a] == 0 and typ[b] == 0) else (2.0 if typ[a] and typ[b] else 1.0)
        f[16] = np.nan if post[a] == 0 or post[b] == 0 else (1.0 if post[a] == post[b] else 0.0)
        f[17] = 1.0 if src[a] == src[b] else 0.0
        f[18], f[19] = RN[x], RG[x]
        f[20] = max(dens[a], dens[b])
        f[21] = min(dec[a], dec[b])
    return F


@njit(cache=True)
def _cluster(n, A, B, order, lat, lon, max_span):
    parent = np.arange(n).astype(np.int32)
    lo_la, hi_la, lo_lo, hi_lo = lat.copy(), lat.copy(), lon.copy(), lon.copy()
    refused = 0
    for x in order:
        a, b = A[x], B[x]
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        while parent[b] != b:
            parent[b] = parent[parent[b]]
            b = parent[b]
        if a == b:
            continue
        s, n_, w, e = min(lo_la[a], lo_la[b]), max(hi_la[a], hi_la[b]), min(lo_lo[a], lo_lo[b]), max(hi_lo[a], hi_lo[b])
        if _dist(s, w, n_, e) > max_span and not (hi_la[a] == lo_la[a] and hi_lo[a] == lo_lo[a] and hi_la[b] == lo_la[b] and hi_lo[b] == lo_lo[b]):
            refused += 1
            continue
        parent[b] = a
        lo_la[a], hi_la[a], lo_lo[a], hi_lo[a] = s, n_, w, e
    for i in range(n):
        r = i
        while parent[r] != r:
            r = parent[r]
        parent[i] = r
    return parent, refused


def decimals(x) -> np.ndarray:
    """How many decimals a coordinate carries (up to 6): a pin given to two decimals is only good to about a kilometre."""
    out = np.full(len(x), 6, dtype=np.uint8)
    for k in range(5, -1, -1):
        out[np.abs(np.round(x, k) - x) < 1e-9] = k
    return out


class HotelIndex:
    """Encoded records of every supplier plus the distance grid. `names` must already be normalised (lower case, no punctuation)."""

    def __init__(self, names, lat, lon, source, postcode=None, smooth: float = 200.0, radius: float = 1000.0):
        import pyarrow as pa
        arr = pa.array(names, type=pa.large_string())
        arr = arr.combine_chunks() if isinstance(arr, pa.ChunkedArray) else arr
        _, off, data = arr.buffers()
        off = np.frombuffer(off, dtype=np.int64)[arr.offset:arr.offset + len(arr) + 1]
        data = np.frombuffer(data, dtype=np.uint8) if data is not None and data.size else np.zeros(1, dtype=np.uint8)
        assert radius <= CELL * M_PER_DEG
        self.n, self.radius = len(arr), radius
        self.lat, self.lon = np.ascontiguousarray(lat, dtype=np.float64), np.ascontiguousarray(lon, dtype=np.float64)
        self.source = np.ascontiguousarray(source, dtype=np.int16)
        self.post = np.zeros(self.n, dtype=np.uint64) if postcode is None else np.ascontiguousarray(postcode, dtype=np.uint64)
        th = np.array([_hash_word(w) for w in TYPE_WORDS], dtype=np.uint32)
        tv = np.array(list(TYPE_WORDS.values()), dtype=np.uint8)
        self.tok, self.ntok, self.tri, self.ntri, self.num, self.typ, self.name_h = _encode(data, off, th, tv)
        tile = (np.floor((self.lat + 90) * 2).astype(np.int64) * 720 + np.floor((self.lon + 180) * 2).astype(np.int64)).astype(np.int64)
        bits = int(min(26, max(20, math.ceil(math.log2(max(self.n, 1) * 8)))))
        self.wt, self.wr = _weigh(self.tok, self.ntok, tile, smooth, bits), _weigh(self.tri, self.ntri, tile, smooth, bits)
        self.rt, self.rr = _norms(self.wt, self.ntok), _norms(self.wr, self.ntri)
        self.order, self.skey = grid(self.lat, self.lon)
        self.dec = np.minimum(decimals(self.lat), decimals(self.lon))
        self.dens = np.zeros(self.n, dtype=np.int32)

    def candidates(self, queries=None, k_name: int = 5, k_geo: int = 2, near_m: float = 150.0, min_s: float = 0.15, far: bool = True) -> dict:
        q = np.arange(self.n, dtype=np.int32) if queries is None else np.asarray(queries, dtype=np.int32)
        cand, rn, rg, dens, looked = _neighbours(q, self.lat, self.lon, self.order, self.skey, self.tok, self.ntok, self.wt, self.rt, self.tri,
                                                 self.ntri, self.wr, self.rr, self.radius, k_name, k_geo, near_m, min_s)
        self.dens[q] = dens
        pos = np.full(self.n, -1, dtype=np.int32)
        pos[q] = np.arange(len(q), dtype=np.int32)
        A, B, RN, RG = _flatten(q, pos, cand, rn, rg)
        if far:
            fa, fb = _same_name_far(self.name_h, self.lat, self.lon, self.radius)
            if queries is not None and len(fa):
                keep = (pos[fa] >= 0) | (pos[fb] >= 0)
                fa, fb = fa[keep], fb[keep]
            z = np.zeros(len(fa), dtype=np.uint8)
            A, B, RN, RG = np.concatenate([A, fa]), np.concatenate([B, fb]), np.concatenate([RN, z]), np.concatenate([RG, z])
        return {"a": A, "b": B, "rank_name": RN, "rank_geo": RG, "looked_at": int(looked)}

    def features(self, C: dict) -> np.ndarray:
        return _features(C["a"], C["b"], C["rank_name"], C["rank_geo"], self.lat, self.lon, self.tok, self.ntok, self.wt, self.rt, self.tri, self.ntri,
                         self.wr, self.rr, self.num, self.typ, self.post, self.source, self.dens, self.dec)

    def cluster(self, C: dict, p: np.ndarray, t: float, max_span: float = 1500.0):
        """Canonical hotel id per record, and how many merges were refused because the hotel would have spread too far."""
        keep = np.flatnonzero(p >= t)
        order = keep[np.argsort(-p[keep], kind="stable")]
        return _cluster(self.n, C["a"], C["b"], order, self.lat.copy(), self.lon.copy(), max_span)


NORMALISE_SQL = r"trim(regexp_replace(regexp_replace(replace(lower(strip_accents({c})), '&', ' and '), '[''`’]', '', 'g'), '[^\p{{L}}\p{{M}}\p{{N}}]+', ' ', 'g'))"


# ------------------------------------------------------------------------------------------------- merge policy
# A wrong merge shows one place and books another, so three patterns seen in TBO's own list never merge automatically, whatever the score.
UNIT = re.compile(r"\b(\d+ ?(br|bhk|bdr|bd|bed|bedrooms?)|(one|two|three|four|five) ?(br|bhk|bdr|bedrooms?)|studio|apt|flat|unit|penthouse|loft|entire|duplex)\b")
NUM = re.compile(r"\b[a-z]{0,2}\d+[a-z]{0,3}\b")
SERVICED = re.compile(r"\b(residences?|residency|apartments?|suites|villas?)\b")


def veto(a: str, b: str) -> str:
    """Reason why two normalised hotel names must not be merged without a person looking, or an empty string.

    no_name   one of them is only a kind of place ("Hotel", "The Guest House"): nothing says which one
    unit      one of them is a single flat ("2BR near Dubai Mall"): operators list many near-identical flats in one tower
    number    both names carry numbers and they differ ("Block 5", "Tower 2", "OYO 5342" against "OYO 8989")
    serviced  same name, but only one says residences, apartments, suites or villas: hotels often run both side by side
    """
    if any(all(w in TYPE_WORDS or w in ("the", "and", "guest", "house") for w in x.split()) for x in (a, b)):
        return "no_name"
    if a == b:
        return ""
    if UNIT.search(a) or UNIT.search(b):
        return "unit"
    na, nb = set(NUM.findall(a)), set(NUM.findall(b))
    if na and nb and na != nb:
        return "number"
    sa, sb = SERVICED.search(a), SERVICED.search(b)
    if bool(sa) != bool(sb):
        x, y = set(a.split()), set(b.split())
        if all(SERVICED.fullmatch(w) or w in ("hotel", "by", "and", "the") for w in x ^ y):
            return "serviced"
    return ""
