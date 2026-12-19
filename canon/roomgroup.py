"""Group the room names of one hotel into its real rooms: room family -> version -> offer.

A hotel's list in a supplier catalogue can hold thousands of names for a few dozen rooms. Three kinds of difference hide in them:

  offer     "15% off on F&B", "breakfast included", "non refundable"      the same room, sold on other terms
  version   king or twin, city or sea view, smoking, accessible           the same room type, but the guest must be told which one
  family    Deluxe Room, Executive Suite, Two Bedroom Apartment           a different room

`split_perks` removes the offer text, canon/rooms.py reads the rest into slots, and a small pair model trained on photo and size
evidence (scripts/train/room_group.py) decides whether two names are the same family. What makes the model ours is the hotel context:
a word is weighed by how much it separates *this hotel's* rooms. "Palm" says nothing at Fairmont The Palm and a lot in Delhi; "gold" is
decoration in one hotel and a club floor in another.

Families are then built bottom-up, and never across a contradiction (another room type, number of bedrooms, or stated size).
Names that say too little to be placed ("Room", "Suite", "Run of House") are kept apart as `unspecified` instead of being guessed.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np
from numba import njit, prange

from canon.rooms import STOP, ParsedRoom, normalise, parse_room

# ------------------------------------------------------------------------------------------------- offer text
PERK = (r"\d+ ?%|\bdiscounts?\b|\bcomplimentary\b|\bfree\b|\bincludes?\b|\bincluding\b|\binclusive\b|\bvalid\b|\btill\b|\buntil\b|\bmandatory\b|\bapplicable\b"
        r"|\bearly check|\blate check|\bcheck[ -]?in\b|\bcheck[ -]?out\b|\bhappy hours?\b|\bstaycation\b|\btickets?\b|\bshuttle\b|\btransfers?\b|\baed ?\d|\binr ?\d"
        r"|\bcredits?\b|\boffers?\b|\bpackage\b|\bpromo|\bupgrade\b|\bsubject to\b|\bstay \d|\bpay \d|\bmin(imum)? stay|\bresidents? (only|offer|rate)|\bgcc\b|\bid (is )?required"
        r"|\bafternoon tea\b|\bevening (drinks|cocktails?)\b|\bcanapes\b|\bwater ?park access\b|\bsoft (drinks|beverages)\b|\bsupplements?\b|\bcharged\b|\bexcluding\b|\bmins? (walk|from|to)\b|\bsteps from\b|\bnear(by)?\b")
PERK_RE = re.compile(PERK, re.I)
SEG_RE = re.compile(r"\s*(?:[,;|]|\s[-–—]\s|\(|\)|\s{2,})\s*")
ROOM_WORD = re.compile(r"\b(room|suite|studio|apartment|villa|penthouse|bed|beds|king|queen|twin|double|single|triple|quadruple|bedroom|view|deluxe|superior|standard|"
                       r"executive|premium|classic|family|club|junior|royal|presidential|residence|smoking|nonsmoking|balcony|terrace|accessible)\b", re.I)


# bed, view and smoking facts that follow an offer inside the same segment belong to the room
TAIL_RE = re.compile(r"\b(\d+ (large |extra[- ]large )?(king|queen|double|twin|single|bunk|sofa)( sofa)? beds?\b.*)$", re.I)
COLON_RE = re.compile(r"^[^:]{0,40}:\s*(.+)$")
# a room for some hours of the day reads like offer text, but nobody can sleep in it: it stays with the room
DAY_RE = re.compile(r"\bday[ -]?(use|stay)\b|\b(room|use|stay) from \d{1,2} ?am (to|till|until) \d{1,2} ?pm\b", re.I)


def split_perks(raw: str) -> tuple[str, list[str]]:
    """("Deluxe Twin Room 50% off on Spa, 2 Twin Beds") -> ("Deluxe Twin Room, 2 Twin Beds", ["50% off on Spa"])."""
    core, perks = [], []
    for seg in SEG_RE.split(raw):
        if not seg:
            continue
        m = PERK_RE.search(seg)
        if not m:
            core.append(seg)
            continue
        head = seg[:m.start()].strip(" -+/&")
        rest = seg[m.start():]
        tail, colon = TAIL_RE.search(rest), COLON_RE.match(seg)
        if tail:
            rest = rest[:tail.start()]
        elif colon and not ROOM_WORD.search(head) and ROOM_WORD.search(colon.group(1)) and not PERK_RE.search(colon.group(1)):
            core.append(colon.group(1))  # "36h Staycation: Deluxe Room"
            perks.append(seg[:colon.start(1)].strip(" :"))
            continue
        if ROOM_WORD.search(head):
            core.append(re.sub(r"\s+(with|and|plus|w/?)$", "", head, flags=re.I))
            perks.append(rest.strip())
        else:
            perks.append((head + " " + rest).strip())
        if tail:
            core.append(tail.group(1))
    if not any(ROOM_WORD.search(c) for c in core):  # nothing but offer text: keep it whole rather than invent an empty room
        return raw, []
    if len(core) > 1:  # suppliers repeat themselves: "Premier Suite, 1 Bedroom (Premier Suite)"
        seen, kept = set(), []
        for c in core:
            w = set(re.findall(r"\w+", c.lower()))
            if not w <= seen:
                kept.append(c)
            seen |= w
        core = kept
    if DAY_RE.search(raw) and not any(re.search(r"\bday (use|stay)\b", c, re.I) for c in core):
        core.append("Day Use")
    return ", ".join(core), perks


# ------------------------------------------------------------------------------------------------- slots
CLASSES = ["economy", "standard", "classic", "comfort", "superior", "deluxe", "super deluxe", "semi deluxe", "premium", "executive", "club", "luxury", "prestige", "signature",
           "grand", "royal", "presidential", "privilege", "business", "family", "junior", "master", "honeymoon", "heritage", "small", "large", "regular", "cosy"]
BEDS = ["king", "queen", "double", "twin", "single", "triple", "quadruple", "quintuple", "sextuple", "bunk", "sofa"]
TYPES = ["room", "suite", "studio", "apartment", "penthouse", "villa", "bungalow", "cottage", "chalet", "cabin", "loft", "duplex", "maisonette", "townhouse", "dormitory", "tent",
         "houseboat", "hut", "run_of_house"]
FAMILY_FEATS = ["private_pool", "kitchen", "jacuzzi", "connecting", "larger", "corner", "terrace", "balcony", "waterfront", "shared_bathroom", "no_window", "ground_floor",
                "high_floor", "annex", "attic", "basement", "garden", "extra_bed", "fireplace", "sauna"]
GENERIC_BEDS = {"triple", "quadruple", "quintuple", "sextuple"}
GUESTS = {"triple": 3, "quadruple": 4, "quintuple": 5, "sextuple": 6}
MAX_W, MAX_T = 12, 40
PAIR_FEATURES = ["type_rel", "class_rel", "class_extra", "bedrooms_rel", "beds_rel", "view_rel", "capacity_rel", "feat_diff", "feat_diff_strong", "name_cos", "name_contain",
                 "name_unmatched_min", "name_unmatched_max", "name_unmatched_top_min", "name_unmatched_top_max", "all_cos", "tri_cos", "tri_contain", "n_words_min", "n_words_max",
                 "generic_min", "generic_max", "log_rooms", "type_share", "class_share"]


def _h(s: str, salt: int = 2166136261) -> int:
    h = salt
    for c in s.encode():
        h = ((h ^ c) * 16777619) & 0xFFFFFFFF
    return h or 1


@dataclass
class HotelRooms:
    """Distinct room names of one hotel, encoded for pair scoring. `hotel` is the hotel's own name: its words carry no room information."""
    hotel: str
    names: list
    cores: list = field(default_factory=list)
    perks: list = field(default_factory=list)
    parsed: list = field(default_factory=list)
    vec: list | None = None  # optional name vectors, one (names x dim) matrix per encoder; their mean cosine becomes one more pair feature

    def __post_init__(self):
        n = len(self.names)
        for x in self.names:
            c, k = split_perks(x)
            self.cores.append(c)
            self.perks.append(k)
            self.parsed.append(parse_room(c))
        P = self.parsed
        own = set(normalise(self.hotel or "").split())
        self.typ = np.array([TYPES.index(p.room_type) if p.room_type in TYPES else 0 for p in P], dtype=np.int32)
        self.cls = np.array([sum(1 << CLASSES.index(c) for c in p.room_class if c in CLASSES) for p in P], dtype=np.int64)
        self.bed = np.array([sum(1 << BEDS.index(b) for b in p.beds if b in BEDS) for p in P], dtype=np.int64)
        self.brm = np.array([p.bedrooms or 0 for p in P], dtype=np.int32)
        self.cap = np.array([capacity(p) for p in P], dtype=np.int32)
        self.fea = np.array([sum(1 << FAMILY_FEATS.index(f) for f in p.features if f in FAMILY_FEATS) for p in P], dtype=np.int64)
        self.view = np.array([0 if not p.view else 1 if p.view == "view" else _h(p.view.replace("ocean", "sea")) for p in P], dtype=np.int64)
        words = [sorted(set(p.name_tokens)) for p in P]                                              # all words the lexicon leaves: the model weighs them itself
        everything = [sorted(set(normalise(c).split()) - STOP) for c in self.cores]
        self.W, self.nW, self.wW = _weights(words, own, n)
        self.A, self.nA, self.wA = _weights(everything, own, n)
        tris = []
        for c in self.cores:
            s = f" {normalise(c)} "
            tris.append(sorted({s[i:i + 3] for i in range(len(s) - 2)}))
        self.T, self.nT, self.wT = _weights(tris, set(), n, MAX_T)
        # a name is generic when nothing in it singles out a room: no class, no bedrooms, no view, no proper name
        self.generic = np.array([int(not p.room_class) + int(not p.bedrooms) + int(not p.view) + int(not any(t not in own for t in p.name_tokens)) + int(p.room_type == "room")
                                 for i, p in enumerate(P)], dtype=np.int32)
        self.generic[self.typ == TYPES.index("run_of_house")] = 6

    @property
    def unspecified(self) -> np.ndarray:
        """Names that cannot be placed, see is_vague()."""
        own = set(normalise(self.hotel or "").split())
        return np.array([is_vague(family_key(p, int(c), own)) for p, c in zip(self.parsed, self.cap)], dtype=bool)

    def features(self, a, b) -> np.ndarray:
        F = self._slot_features(a, b)
        if self.vec is None:
            return F
        c = np.zeros(len(F), dtype=np.float32)
        for V in self.vec:
            for s in range(0, len(F), 200_000):
                c[s:s + 200_000] += np.einsum("ij,ij->i", V[a[s:s + 200_000]], V[b[s:s + 200_000]])
        return np.column_stack([F, c / len(self.vec)])

    def _slot_features(self, a, b) -> np.ndarray:
        return _pair_features(np.asarray(a, dtype=np.int32), np.asarray(b, dtype=np.int32), self.typ, self.cls, self.bed, self.brm, self.cap, self.fea, self.view,
                              self.W, self.nW, self.wW, self.A, self.nA, self.wA, self.T, self.nT, self.wT, self.generic)


def _weights(lists, own, n, cap=MAX_W):
    """Sorted hashes and weights. Weight = rarity inside the hotel; words of the hotel's own name get next to none."""
    df: dict = {}
    for x in lists:
        for t in x:
            df[t] = df.get(t, 0) + 1
    H, C, W = np.zeros((len(lists), cap), dtype=np.int64), np.zeros(len(lists), dtype=np.int32), np.zeros((len(lists), cap), dtype=np.float32)
    for i, x in enumerate(lists):
        z = sorted((_h(t), 0.1 if t in own else math.log((n + 2) / (df[t] + 0.5))) for t in x)[:cap]
        C[i] = len(z)
        for k, (h, w) in enumerate(z):
            H[i, k], W[i, k] = h, max(w, 0.05)
    return H, C, W


@njit(cache=True)
def _overlap(ca, na, wa, cb, nb, wb):
    """cosine, containment, unmatched weight on each side, heaviest unmatched word on each side"""
    i = j = 0
    both = sa = sb = qa = qb = cross = ua = ub = ta = tb = 0.0
    while i < na or j < nb:
        if j >= nb or (i < na and ca[i] < cb[j]):
            w = wa[i]
            sa += w
            qa += w * w
            ua += w
            ta = max(ta, w)
            i += 1
        elif i >= na or ca[i] > cb[j]:
            w = wb[j]
            sb += w
            qb += w * w
            ub += w
            tb = max(tb, w)
            j += 1
        else:
            both += min(wa[i], wb[j])
            cross += wa[i] * wb[j]
            sa += wa[i]
            sb += wb[j]
            qa += wa[i] * wa[i]
            qb += wb[j] * wb[j]
            i += 1
            j += 1
    if na == 0 and nb == 0:
        return -1.0, -1.0, 0.0, 0.0, 0.0, 0.0
    return cross / (math.sqrt(qa * qb) + 1e-9), both / max(min(sa, sb), 1e-6) if na and nb else 0.0, ua, ub, ta, tb


@njit(cache=True)
def _rel(x, y):
    """0 neither says, 1 only one says, 2 equal, 3 overlap, 4 contradict"""
    if x == 0 and y == 0:
        return 0.0
    if x == 0 or y == 0:
        return 1.0
    if x == y:
        return 2.0
    return 3.0 if x & y else 4.0


@njit(cache=True)
def _bits(x):
    c = 0
    while x:
        x &= x - 1
        c += 1
    return c


@njit(parallel=True, cache=True)
def _pair_features(a, b, typ, cls, bed, brm, cap, fea, view, W, nW, wW, A, nA, wA, T, nT, wT, gen):
    n, m = len(a), len(typ)
    F = np.empty((n, 25), dtype=np.float32)
    strong = np.int64(0b111111111)  # the first nine features in FAMILY_FEATS change the room itself
    ct, cc = np.zeros(64, dtype=np.int64), np.zeros(64, dtype=np.int64)
    for i in range(m):
        ct[typ[i]] += 1
        for k in range(40):
            if (cls[i] >> k) & 1:
                cc[k] += 1
    for x in prange(n):
        i, j = a[x], b[x]
        f = F[x]
        f[0] = 2.0 if typ[i] == typ[j] else (3.0 if typ[i] == 0 or typ[j] == 0 else 4.0)
        f[1] = _rel(cls[i], cls[j])
        f[2] = _bits(cls[i] ^ cls[j])
        f[3] = 0.0 if brm[i] == 0 and brm[j] == 0 else (1.0 if brm[i] == 0 or brm[j] == 0 else (2.0 if brm[i] == brm[j] else 4.0))
        f[4] = _rel(bed[i], bed[j])
        f[5] = 0.0 if view[i] == 0 and view[j] == 0 else (1.0 if view[i] == 0 or view[j] == 0 else (2.0 if view[i] == view[j] else (3.0 if view[i] == 1 or view[j] == 1 else 4.0)))
        f[6] = 0.0 if cap[i] == 0 and cap[j] == 0 else (1.0 if cap[i] == 0 or cap[j] == 0 else (2.0 if cap[i] == cap[j] else 4.0))
        d = fea[i] ^ fea[j]
        f[7], f[8] = _bits(d), _bits(d & strong)
        co, ct_, ua, ub, ta, tb = _overlap(W[i], nW[i], wW[i], W[j], nW[j], wW[j])
        f[9], f[10], f[11], f[12], f[13], f[14] = co, ct_, min(ua, ub), max(ua, ub), min(ta, tb), max(ta, tb)
        f[15] = _overlap(A[i], nA[i], wA[i], A[j], nA[j], wA[j])[0]
        r = _overlap(T[i], nT[i], wT[i], T[j], nT[j], wT[j])
        f[16], f[17] = r[0], r[1]
        f[18], f[19] = min(nA[i], nA[j]), max(nA[i], nA[j])
        f[20], f[21] = min(gen[i], gen[j]), max(gen[i], gen[j])
        f[22] = math.log(m)
        f[23] = min(ct[typ[i]], ct[typ[j]]) / m
        s = 1.0
        for k in range(40):
            if ((cls[i] | cls[j]) >> k) & 1:
                s = min(s, cc[k] / m)
        f[24] = s
    return F


# ------------------------------------------------------------------------------------------------- grouping
@njit(cache=True)
def _agglomerate(S, block, size, stop):
    """Average-link merging on similarity S (n x n, log odds), most similar first. block[i, j] != 0 forbids i and j in one family.
    size: how many names each node stands for."""
    n = len(S)
    S, block = S.copy(), block.copy()
    size, lab, alive = size.copy(), np.arange(n), np.ones(n, dtype=np.bool_)
    best, arg = np.full(n, -1e18), np.zeros(n, dtype=np.int64)

    def scan(i):
        b, k = -1e18, i
        for j in range(n):
            if j != i and alive[j] and not block[i, j] and S[i, j] > b:
                b, k = S[i, j], j
        return b, k

    for i in range(n):
        best[i], arg[i] = scan(i)
    while True:
        i = int(np.argmax(best))
        if best[i] < stop:
            break
        j = arg[i]
        if not alive[j] or block[i, j]:
            best[i], arg[i] = scan(i)
            continue
        w = size[i] + size[j]
        for k in range(n):
            if alive[k] and k != i and k != j:
                S[i, k] = S[k, i] = (S[i, k] * size[i] + S[j, k] * size[j]) / w
                if block[j, k]:
                    block[i, k] = block[k, i] = 1
        size[i], alive[j], best[j] = w, False, -1e18
        for k in range(n):
            if lab[k] == j:
                lab[k] = i
        best[i], arg[i] = scan(i)
        for k in range(n):
            if alive[k] and k != i and (arg[k] == i or arg[k] == j or S[k, i] > best[k]):
                best[k], arg[k] = scan(k)
    return lab


KEY_FEATS = ("private_pool", "connecting", "shared_bathroom", "no_window", "kitchen", "jacuzzi", "corner", "larger", "terrace", "day_use")
# What one name says and the other leaves out, when leaving it out is no accident. On the photo-and-size labels of the training hotels, two names with the same
# type, class and bedrooms are one room in 76 % of the cases; when only one of them says "triple", "connecting", "private pool" or one of these suite names, in 0 to 9 %,
# with "terrace" 18 %, with "studio" 26 %. Their stated sizes differ more often too (scripts/train/room_rules.py, reports/models/room_rules.json). Lagoon, pool or beach access (74 %) and "exclusive" (71 %) say nothing of the kind and are not here.
# Shared bathroom, no window, day use, duplex and penthouse are rare there (duplex: 4 of 10): a guest given the other room would have a plain reason to complain.
TELLING_FEATS = ("private_pool", "connecting", "terrace", "shared_bathroom", "no_window", "day_use")
TELLING_WORDS = frozenset("studio loft xl diplomatic amiri ambassador imperial duplex penthouse".split())
REPS = 4  # names that speak for a key when two keys are compared


# Words the lexicon leaves over that do not name a room. Found by counting leftovers over TBO's catalogue (training hotels only).
NOT_A_NAME = frozenset("""two three four five six seven eight no not specified bathtub shower roll bathroom bathrooms minibar refrigerator laundry concierge butler lounge spa airport
    arrival assigned out off day am pm 2pm 12pm hour hours check staycation extra per service included stay child children kids advance drop road size area facing side living dining
    bedroom bedrooms sofa smoking m c a s metro mall fandb medium super quarto class level window up
    breakfast lunch dinner brunch tea beverage beverages drink drinks canapes cocktail cocktails daily save saving pct percent 6pm request allowed booking needed resident residents
    uae gcc friendly pet pets once min mins microwave futon floor balcony balconies""".split())
# These name a room in "Skyline Suite", but only describe the window in "Deluxe Room, Skyline View"
ONLY_A_VIEW = frozenset("""city sea burj khalifa panoramic panorama partial skyline lagoon marina canal ocean gulf downtown palm ain park horizon sheikh zayed full court lateral port beach
    land water pool sky tower waterfront landmark garden street creek lake island arabian""".split())


def proper(p: ParsedRoom, own: set) -> tuple:
    """Words that name the room: "Serenity", "Opera", "Imperial". Not the hotel's own name, amenities, offer words, or the view in a "... view"."""
    if not p.name_tokens:
        return ()
    low = p.raw.lower()
    seen = "view" in low or "facing" in low
    poolside = "access" in low
    return tuple(t for t in p.name_tokens if t not in own and t not in NOT_A_NAME and t != p.room_type and not (seen and t in ONLY_A_VIEW) and not (poolside and t in ("pool", "beach", "private")))


def capacity(p: ParsedRoom) -> int:
    """Guests a name promises, from three on; 0 when it does not say."""
    return max([GUESTS.get(b, 0) for b in p.beds] or [0])


def key_of(name: str, hotel: str) -> tuple:
    """The family key of one raw room name of a hotel."""
    p = parse_room(split_perks(name)[0])
    return family_key(p, capacity(p), set(normalise(hotel or "").split()))


def family_key(p: ParsedRoom, capacity: int, own: set) -> tuple:
    """What makes a room a different room: type, class, bedrooms, proper words (not the hotel's own), capacity from three guests, strong features.

    Bed type, view, balcony, smoking and access are left out on purpose: names that differ only in these state clearly different sizes no more often
    than any two names of one room type (about 10 %). They are kept as the `version`, which the guest is always shown. A corner room (48 %), a
    terrace (27 %) and a larger area (23 %) are different rooms, measured the same way on the training hotels.
    """
    return (p.room_type, p.room_class, p.bedrooms or 0, proper(p, own), capacity, tuple(f for f in p.features if f in KEY_FEATS))


def telling(key: tuple) -> frozenset:
    """The facts of a family key that may not stand on one side only, see TELLING_FEATS."""
    _, _, _, words, capacity, feats = key
    return frozenset([f for f in feats if f in TELLING_FEATS] + [w for w in words if w in TELLING_WORDS] + (["triple"] if capacity == 3 else []))


def is_vague(key: tuple) -> bool:
    """Run of house, or a plain room or suite with nothing that singles it out. A bed or a view does not: those are versions of a room."""
    return key[0] == "run_of_house" or (key[0] in ("room", "suite", "") and not any(key[1:]))


def group(H: HotelRooms, model, t: float, size_ft=None) -> np.ndarray:
    """Family label per name of H. `model(F)` returns the probability of one family, `t` is the stopping probability.

    Names with the same family key start as one node. Nodes are then merged by the model, most certain first, and never across a contradiction
    (room type, bedrooms, capacity, stated sizes more than 20 % apart; also two or more bedrooms against none stated, and class words that differ or
    are stated on one side only: on the photo-and-size labels of the training hotels such pairs are one room in 3 to 11 % of the cases; also what
    TELLING_FEATS lists). Unspecified names get negative labels: they are offered as
    "room type not stated", never merged into a guess.
    """
    n = len(H.names)
    un = H.unspecified
    out = np.empty(n, dtype=np.int64)
    own = set(normalise(H.hotel or "").split())
    nodes: dict = {}
    for i in np.flatnonzero(~un):
        nodes.setdefault(family_key(H.parsed[i], int(H.cap[i]), own), []).append(int(i))
    G = list(nodes.values())
    seen: dict = {}
    tell = np.array([seen.setdefault(telling(k), len(seen)) for k in nodes], dtype=np.int64)
    m = len(G)
    if m:
        # speakers: the shortest names of a node carry the family without extra detail
        rep = [sorted(g, key=lambda i: (H.nA[i], len(H.cores[i]), i))[:REPS] for g in G]
        S = np.full((m, m), -1e6)
        if m > 1:
            u, v = np.triu_indices(m, 1)
            k = np.array([len(r) for r in rep])
            R_ = np.array([r + [-1] * (REPS - len(r)) for r in rep], dtype=np.int32)
            a = np.repeat(R_[u], REPS, axis=1).ravel()
            b = np.tile(R_[v], (1, REPS)).ravel()
            ok = (a >= 0) & (b >= 0)
            L = np.zeros(len(a))
            q = np.clip(model(H.features(a[ok], b[ok])), 1e-5, 1 - 1e-5)
            L[ok] = np.log(q / (1 - q))
            S[u, v] = S[v, u] = L.reshape(len(u), -1).sum(1) / (k[u] * k[v])
        f = np.array([g[0] for g in G])
        ty, br, cp, cl = H.typ[f], H.brm[f], H.cap[f], H.cls[f]
        X = ty[:, None] != ty[None, :]
        for z in (br, cp):
            X |= (z[:, None] != z[None, :]) & (z[:, None] > 0) & (z[None, :] > 0)
        X |= (np.maximum(br[:, None], br[None, :]) >= 2) & (np.minimum(br[:, None], br[None, :]) == 0)
        both = cl[:, None] & cl[None, :]
        X |= ((both != cl[:, None]) & (both != cl[None, :])) | ((cl[:, None] == 0) != (cl[None, :] == 0))
        X |= tell[:, None] != tell[None, :]
        if size_ft is not None:
            s = np.asarray(size_ft, dtype=float)
            z = np.array([np.median(s[g][s[g] > 0]) if (s[g] > 0).any() else 0.0 for g in G])
            lo, hi = np.minimum(z[:, None], z[None, :]), np.maximum(z[:, None], z[None, :])
            X |= (lo > 0) & (lo < 0.8 * hi)
        np.fill_diagonal(X, False)
        lab = _agglomerate(S, X.astype(np.uint8), np.array([len(g) for g in G], dtype=np.float64), math.log(t / (1 - t)))
        for g, l in zip(G, lab):
            out[g] = G[l][0]
    key: dict = {}
    for k in np.flatnonzero(un):
        out[k] = -1 - key.setdefault(int(H.typ[k]), len(key))
    return out


def version(p: ParsedRoom) -> tuple:
    """What the guest must still be told inside one family: beds, view, smoking, accessibility, balcony."""
    beds = tuple(b for b in p.beds) + ((f"x{p.bed_count}",) if (p.bed_count or 0) > 1 else ())
    return beds, (p.view or "").replace("ocean", "sea"), tuple(f for f in p.features if f in ("non_smoking", "smoking", "accessible", "balcony", "terrace", "high_floor"))
