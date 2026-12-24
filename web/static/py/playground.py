"""Read and group hotel room names by rules alone: the half of Canon that runs at search time, without any model.

The website runs this same file inside the visitor's browser (web/static/js/try.js starts Python there), together with exact copies of
canon/rooms.py, canon/roomgroup.py, canon/plans.py and canon/serve.py. web/build_site_data.py uses it for the examples that are shown before Python is loaded.

    read_name("DLX KING SV - BB")   every word with its meaning: room, version or offer; and the rate plan, as far as the name states it
    group_names(hotel, names)       room -> version -> names
"""
import re
import unicodedata

from canon.roomgroup import GENERIC_BEDS, KEY_FEATS, NOT_A_NAME, capacity, family_key, proper, split_perks, version
from canon.plans import CANCEL, NO_CANCEL, NO_MEALS, terms
from canon.rooms import ABBREV, STOP, normalise, parse_room, repair
from canon.serve import RoomBook, version_title

BOARD = {"BB": "breakfast", "RO": "room only", "HB": "half board", "FB": "full board", "AI": "all inclusive"}
OFFER_GROUPS = {"BOARD", "REFUND", "INCLUSIONS", "PROMO"}


def _sub(pattern, repl, s, org):
    """re.sub that also carries along which characters of the raw name each new character came from."""
    out, oorg, last = [], [], 0
    for m in re.finditer(pattern, s):
        seg = org[m.start():m.end()]
        out += [s[last:m.start()], repl]
        oorg += org[last:m.start()] + [(min(o[0] for o in seg), max(o[1] for o in seg))] * len(repl)
        last = m.end()
    return "".join(out + [s[last:]]), oorg + org[last:]


def _align(text):
    """[(raw start, raw end, [(word, start, end in normalise(text)), ...]), ...], or None when a name cannot be followed word by word."""
    chars, org = [], []
    for i, ch in enumerate(text):
        piece = "".join(c for c in unicodedata.normalize("NFKD", ch.lower()) if not unicodedata.combining(c))
        chars.append(piece)
        org += [(i, i)] * len(piece)
    s = "".join(chars)
    for old, new in (("a/c", "ac"), ("w/o", "without "), ("w/", "with "), ("&", " and "), ("+", " and ")):
        s, org = _sub(re.escape(old), new, s, org)
    s, org = _sub(r"non[\s-]*a\s*c\b", "nonac", s, org)
    s, org = _sub(r"[^a-z0-9 ]+", " ", s, org)
    s, org = _sub(r"(?<=\b\d)\s?(ad|adt|adts|adults?|pax)\b", " adults", s, org)
    s, org = _sub(r"(?<=\b\d)(brs?|bdrs?|bdrms?|bhk)\b", " bedroom", s, org)
    groups, words, pos = [], [], 0
    for m in re.finditer(r"\S+", s):
        seg, w0 = org[m.start():m.end()], repair(m.group(0))
        toks = []
        for w in ABBREV.get(w0, w0).split():
            pos += 1 if words else 0
            toks.append((w, pos, pos + len(w)))
            words.append(w)
            pos += len(w)
        groups.append((min(o[0] for o in seg), max(o[1] for o in seg) + 1, toks))
    return groups if " ".join(words) == normalise(text) else None


def _lane(e):
    """Which of the three things a rule's hit belongs to, and how to say it."""
    a, v = e["attr"], e["value"]
    if e["group"] in OFFER_GROUPS:
        say = BOARD.get(v, v) if a == "board" else CANCEL[v].lower() if a == "refundable" else "offer wording" if a == "promo" else str(v)
        return "offer", str(say).replace("_", " ")
    if a == "beds":
        beds = v if isinstance(v, list) else [v]
        n = e.get("bed_count")
        return ("room" if set(beds) & GENERIC_BEDS else "version"), (f"{n} " if n else "") + "/".join(beds) + " bed" + ("s" if (n or 0) > 1 else "")
    if a == "view":
        return "version", "view" if v == "view" else f"{v.replace('+', ' and ')} view"
    if a == "features":
        return ("room" if v in KEY_FEATS else "version"), v.replace("_", " ")
    if a == "size_m2":
        return "check", f"{v:.0f} m², used as a check"
    if a == "occupancy":
        return "check", "guest count"
    return "room", f"{v} bedroom" if a == "bedrooms" else str(v).replace("_", " ")


def read_name(name, hotel=""):
    """Every word of one supplier room name with its lane: room, version, offer, check (says nothing about identity) or skip."""
    core, perks = split_perks(name)
    own = set(normalise(hotel).split())
    offer = []                       # raw spans that are offer text
    for k in perks:
        i = name.find(k) if k else -1
        if i >= 0:
            offer.append((i, i + len(k)))
    rest = "".join(" " if any(a <= i < b for a, b in offer) else c for i, c in enumerate(name))
    trace = []
    p = parse_room(rest, trace=trace)
    keep = set(proper(p, own))
    tokens = [{"raw": name[a:b], "at": a, "lane": "offer", "means": "offer text"} for a, b in offer]
    for a, b, toks in _align(rest) or []:
        hit = next((_lane(e) for w, s, t in toks for e in trace if e["start"] is not None and e["start"] <= s and t <= e["end"]), None)
        if hit is None:
            words = [w for w, _, _ in toks]
            hit = ("room", "room's own name") if set(words) & keep else ("skip", "hotel's own name" if set(words) & own else "")
        tokens.append({"raw": rest[a:b], "at": a, "lane": hit[0], "means": hit[1]})
    q = parse_room(core)
    return {"name": name, "tokens": sorted(tokens, key=lambda t: t["at"]), "version": version_title(version(q)), "offer": perks,
            "plan": [x or y for x, y in zip(terms(name), (NO_MEALS, NO_CANCEL))]}


def group_names(hotel, names):
    """What the search-time half does with names it has never seen: same stated facts, same room. A name that states no type is not guessed."""
    book, rooms = RoomBook(own=set(normalise(hotel).split())), {}
    for n in dict.fromkeys(x.strip() for x in names if x.strip()):
        slot, _ = book.place(n)
        fam, ver = book.slots[slot]
        rooms.setdefault(fam, {}).setdefault(ver, []).append(read_name(n, hotel))
    out = [{"room": book.family_titles[f], "stated": not book.family_titles[f].endswith("not stated"),
            "versions": [{"version": v, "names": x} for v, x in vs.items()]} for f, vs in rooms.items()]
    vague = [n for r in out if not r["stated"] for v in r["versions"] for n in v["names"]]
    return [r for r in out if r["stated"]] + ([{"room": "Room type not stated", "stated": False, "versions": [{"version": "shown as sent, never guessed", "names": vague}]}] if vague else [])
