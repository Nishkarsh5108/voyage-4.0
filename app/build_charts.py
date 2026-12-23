"""The two city charts the demo app draws its prices on: app/static/map/dubai.bin and delhi.bin.

Usage : .venv\\Scripts\\python.exe -X utf8 app\\build_charts.py
Reads : submission/round1/demo/basemap.js      Dubai's coast, water and roads (OpenStreetMap contributors, ODbL)
        data/raw/overture/{dubai,delhi}.parquet  every public place Overture Maps lists; only its position is used
Nothing of TBO's is in these files. Dubai has a coast and roads. Delhi has no road file here, so its chart is drawn by its places alone.

Format: uint32 length of a JSON header, the header, then the layers one after the other as little-endian uint16.
A coordinate is a fraction of the frame [west, south, east, north] times 65535, about one metre.
"""
import json
import struct
from pathlib import Path

import numpy as np
import pandas as pd
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Polygon, box
from shapely.ops import polygonize, unary_union

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app/static/map"
FRAMES = {"dubai": (54.8906, 24.7906, 55.5694, 25.3594), "delhi": (76.84, 28.40, 77.35, 28.88)}
PLACES = {"dubai": 60_000, "delhi": 170_000}


def quantise(xy, frame) -> np.ndarray:
    w, s, e, n = frame
    f = (np.asarray(xy, dtype="float64").reshape(-1, 2) - (w, s)) / (e - w, n - s)
    return np.round(np.clip(f, 0, 1) * 65535).astype("<u2")


def sea(coast, frame):
    """The water side of the coastline. OpenStreetMap draws a coast with the water on its right, so each face of the map asks the lines around it."""
    border = box(*frame)
    faces = list(polygonize(unary_union([unary_union(coast).intersection(border), border.exterior])))
    s = np.vstack([np.hstack([c[:-1], c[1:]]) for c in (np.array(l.coords) for l in coast)])
    d = s[:, 2:] - s[:, :2]
    length = np.hypot(*d.T)
    s, d, length = s[length > 1e-9], d[length > 1e-9], length[length > 1e-9]
    mid, right = (s[:, :2] + s[:, 2:]) / 2, np.c_[d[:, 1], -d[:, 0]] / length[:, None] * 2e-6
    tree, votes = STRtree(faces), np.zeros((len(faces), 2))
    for side, pts in enumerate((mid + right, mid - right)):
        i, f = tree.query(shapely.points(pts), predicate="within")
        np.add.at(votes, (f, side), length[i])
    return unary_union([f for f, v in zip(faces, votes) if v[0] > v[1]])


def triangles(shape, frame) -> np.ndarray:
    """Three corners per triangle, ready for the graphics card."""
    parts = [g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon" and g.area > 1e-9]
    tri = [t for g in parts for t in shapely.constrained_delaunay_triangles(g).geoms]
    return quantise(np.vstack([np.array(t.exterior.coords)[:3] for t in tri]), frame)


def lines(ls, frame, tol) -> tuple[np.ndarray, np.ndarray]:
    border = box(*frame)
    out = []
    for l in ls:
        g = l.simplify(tol).intersection(border)
        out += [np.array(x.coords) for x in getattr(g, "geoms", [g]) if x.geom_type == "LineString" and len(x.coords) > 1]
    return quantise(np.vstack(out), frame), np.array([len(x) for x in out], dtype="<u2")


def places(city, frame) -> np.ndarray:
    b = pd.read_parquet(ROOT / f"data/raw/overture/{city}.parquet", columns=["bbox"])["bbox"]
    xy = np.array([(q["xmin"], q["ymin"]) for q in b])
    w, s, e, n = frame
    xy = xy[(xy[:, 0] > w) & (xy[:, 0] < e) & (xy[:, 1] > s) & (xy[:, 1] < n)]
    q = np.unique(quantise(xy, frame), axis=0)
    return q[np.random.default_rng(4).permutation(len(q))[:PLACES[city]]]          # shuffled, so any first part of it is an even sample


def write(city, layers):
    head, blob = [], b""
    for name, kind, a, lens in layers:
        head.append({"name": name, "kind": kind, "at": len(blob) // 2, "n": len(a), **({"lens": len(lens)} if lens is not None else {})})
        blob += a.tobytes() + (lens.tobytes() if lens is not None else b"")
    h = json.dumps({"city": city, "frame": FRAMES[city], "layers": head}, separators=(",", ":")).encode()
    h += b" " * (-len(h) % 4)
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{city}.bin"
    f.write_bytes(struct.pack("<I", len(h)) + h + blob)
    print(f"{f.relative_to(ROOT)}: {f.stat().st_size / 1024:,.0f} KB", {x["name"]: x["n"] for x in head})


def main():
    raw = (ROOT / "submission/round1/demo/basemap.js").read_text(encoding="utf-8")
    B = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
    L = {k: [LineString([(lon, lat) for lat, lon in l]) for l in v if len(l) > 1] for k, v in B.items()}
    F = FRAMES["dubai"]
    S = sea(L["coast"], F)
    lakes = unary_union([p for p in (Polygon(l.coords) for l in L["water"] if l.is_ring) if p.is_valid and p.area > 2e-7])
    wet = unary_union([S, lakes.intersection(box(*F))]).simplify(3e-5)
    write("dubai", [("water", "triangles", triangles(wet, F), None), *((k, "lines", *lines(L[k], F, t)) for k, t in (("coast", 2e-5), ("major", 3e-5), ("primary", 4e-5), ("minor", 5e-5))),
                    ("places", "points", places("dubai", F), None)])
    write("delhi", [("places", "points", places("delhi", FRAMES["delhi"]), None)])


if __name__ == "__main__":
    main()
