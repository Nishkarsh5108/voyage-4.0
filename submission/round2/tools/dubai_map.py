"""The cover's map: Dubai's open lodging records, coloured by whether Canon joins them with another record.

Reads the website's own data (web/static/data/landing.json: open records, Canon's hotel for each, OpenStreetMap coast, water and roads;
nothing from TBO) and writes
  submission/round2/figures/dubai_records.png   the picture on slide 1
  submission/round2/data/dubai_map.json         the counts the slide prints, read by tools/build_deck.js

Usage: python submission/round2/tools/dubai_map.py   (needs matplotlib, in tools/requirements.txt)
"""
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
R2 = ROOT / "submission/round2"
LAND = ROOT / "web/static/data/landing.json"
PNG = R2 / "figures/dubai_records.png"
OUT = R2 / "data/dubai_map.json"

# the window drawn, and the size of the picture on the slide (inches); x is stretched by 1/cos(latitude) so the map is not squashed
WEST, EAST, SOUTH, NORTH = 55.035, 55.445, 24.975, 25.335
W_IN, H_IN = 6.45, 7.5
INK, ORANGE, COAST, WATER, ROAD = "#141414", "#FF4F00", "#9A9A9A", "#C9C9C9", "#E4E4E4"


def lines(flat_lists):
    """basemap entries are flat [lon, lat, lon, lat, ...] lists"""
    return [list(zip(f[0::2], f[1::2])) for f in flat_lists if len(f) >= 4]


def main() -> None:
    d = json.loads(LAND.read_text(encoding="utf-8"))
    lat, lon, cl = d["lat"], d["lon"], d["cl"]
    assert len(lat) == len(lon) == len(cl)
    size = Counter(cl)
    several = [i for i in range(len(cl)) if size[cl[i]] > 1]
    alone = [i for i in range(len(cl)) if size[cl[i]] == 1]
    inside = [i for i in range(len(cl)) if WEST <= lon[i] <= EAST and SOUTH <= lat[i] <= NORTH]

    fig = plt.figure(figsize=(W_IN, H_IN), dpi=300)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(WEST, EAST)
    ax.set_ylim(SOUTH, NORTH)
    ax.set_aspect(1 / 0.906)  # cos(25°): one degree of longitude is shorter than one of latitude here
    ax.axis("off")
    bm = d["basemap"]
    ax.add_collection(LineCollection(lines(bm["major"]), colors=ROAD, linewidths=0.35, zorder=1))
    ax.add_collection(LineCollection(lines(bm["water"]), colors=WATER, linewidths=0.5, zorder=2))
    ax.add_collection(LineCollection(lines(bm["coast"]), colors=COAST, linewidths=0.7, zorder=3))
    ax.scatter([lon[i] for i in alone], [lat[i] for i in alone], s=1.6, c=INK, linewidths=0, alpha=0.55, zorder=4)
    ax.scatter([lon[i] for i in several], [lat[i] for i in several], s=3.2, c=ORANGE, linewidths=0, zorder=5)
    PNG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(PNG, dpi=300, facecolor="white")
    plt.close(fig)

    counts = {
        "what": "Dubai's open lodging records on the website (web/static/data/landing.json) and Canon's hotel for each; drawn on slide 1",
        "records": len(cl),
        "hotels": len(size),
        "hotels_with_several_records": sum(1 for n in size.values() if n > 1),
        "records_in_those_hotels": len(several),
        "records_inside_the_window": len(inside),
        "window": {"west": WEST, "east": EAST, "south": SOUTH, "north": NORTH},
        "sources": "Overture Maps, OpenStreetMap contributors (ODbL), Wikidata (CC0), Wikivoyage (CC BY-SA)",
    }
    OUT.write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {PNG.relative_to(ROOT)} and {OUT.relative_to(ROOT)}: {counts['records']} records, {counts['hotels']} hotels, "
          f"{counts['hotels_with_several_records']} with several records ({counts['records_in_those_hotels']} records); "
          f"{counts['records_inside_the_window']} inside the window")


if __name__ == "__main__":
    main()
