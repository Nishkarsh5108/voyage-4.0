"""Worldwide lodging records from two independent open sources, for the scale test (millions of hotels).

Output: data/raw/global/overture_lodging.parquet  Overture Places, every place whose top taxonomy level is lodging (CDLA-Permissive-2.0)
        data/raw/global/osm_lodging.parquet       OpenStreetMap, every named tourism=hotel|hostel|guest_house|motel|apartment|resort|chalet
                                                  (ODbL), one query per tag value to the public QLever planet endpoint
Each Overture file part and each OSM tag value is saved on its own under data/raw/global/parts/, so a re-run resumes.
The QLever endpoint has a query-time budget per client; on HTTP 429 the script waits as long as the server asks.

Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\download\\global_lodging.py [--only overture|osm] [--release 2026-10-21.0] [--out data/raw/global]
"""
import argparse
import io
import re
import sys
import time
from pathlib import Path

import duckdb
import pandas as pd
import requests

OUT = Path(__file__).resolve().parents[2] / "data" / "raw" / "global"
PARTS = OUT / "parts"
RELEASE = "2026-10-21.0"  # the release the 12-city benchmark was built from
TAGS = ["hotel", "guest_house", "hostel", "motel", "apartment", "resort", "chalet"]
QLEVER = "https://qlever.dev/api/osm-planet"


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET s3_region='us-west-2'; SET memory_limit='6GB'; "
                "SET preserve_insertion_order=false; SET http_retries=8; SET http_timeout=120")
    return con


def overture() -> None:
    out = OUT / "overture_lodging.parquet"
    if out.exists():
        print("overture: exists")
        return
    con = connect()
    files = [r[0] for r in con.execute(f"SELECT file FROM glob('s3://overturemaps-us-west-2/release/{RELEASE}/theme=places/type=place/*') ORDER BY 1").fetchall()]
    if not files:
        raise SystemExit("overture: no files listed for this release")
    failed = []
    for i, f in enumerate(files):
        part = PARTS / f"overture_{i:03d}.parquet"
        if part.exists():
            continue
        for attempt in range(4):
            t = time.time()
            try:
                con.execute(f"""COPY (
                  SELECT id AS src_id, names.primary AS name, coalesce(map_values(names.common), []::VARCHAR[]) AS alt_names,
                         ST_Y(geometry) AS lat, ST_X(geometry) AS lon, array_to_string(taxonomy.hierarchy, '/') AS category,
                         addresses[1].freeform AS street, addresses[1].postcode AS postcode, addresses[1].locality AS addr_city,
                         addresses[1].country AS country, phones[1] AS phone_raw, websites[1] AS website, brand.names.primary AS brand, confidence,
                         list_filter(list_transform(sources, lambda s: s.dataset), lambda d: d <> 'Overture')[1] AS provider
                  FROM read_parquet('{f}', hive_partitioning=false)
                  WHERE taxonomy.hierarchy[1] = 'lodging' AND names.primary IS NOT NULL
                ) TO '{part.as_posix()}.tmp' (FORMAT parquet, COMPRESSION zstd)""")
                Path(str(part) + ".tmp").replace(part)
                n = con.execute(f"SELECT count(*) FROM '{part.as_posix()}'").fetchone()[0]
                print(f"overture {i + 1}/{len(files)}: {n:,} rows, {time.time() - t:.0f}s", flush=True)
                break
            except duckdb.Error as e:
                print(f"overture {i + 1}/{len(files)}: attempt {attempt + 1} failed: {str(e)[:160]}", flush=True)
                con.close()
                time.sleep(5 * (attempt + 1))
                con = connect()
        else:
            failed.append(i)
    if failed:
        raise SystemExit(f"overture: parts {failed} failed; run again to retry them, nothing combined")
    con.execute(f"COPY (SELECT * FROM read_parquet('{PARTS.as_posix()}/overture_*.parquet')) TO '{out.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    n = con.execute(f"SELECT count(*), count(DISTINCT country), count(DISTINCT src_id) FROM '{out.as_posix()}'").fetchone()
    print(f"overture: {n[0]:,} lodging places ({n[2]:,} distinct ids) in {n[1]} countries")


def osm() -> None:
    out = OUT / "osm_lodging.parquet"
    if out.exists():
        print("osm: exists")
        return
    for tag in TAGS:
        part = PARTS / f"osm_{tag}.parquet"
        if part.exists():
            continue
        q = f"""PREFIX osmkey: <https://www.openstreetmap.org/wiki/Key:>
PREFIX geo: <http://www.opengis.net/ont/geosparql#>
PREFIX geof: <http://www.opengis.net/def/function/geosparql/>
SELECT ?o ?name ?en ?lat ?lon ?street ?no ?post ?city ?phone ?cphone ?web ?cweb ?wd ?stars ?brand WHERE {{
  ?o osmkey:tourism "{tag}" . ?o osmkey:name ?name . ?o geo:hasGeometry/geo:asWKT ?g .
  BIND(geof:centroid(?g) AS ?c) BIND(geof:latitude(?c) AS ?lat) BIND(geof:longitude(?c) AS ?lon)
  OPTIONAL {{ ?o osmkey:name:en ?en }} OPTIONAL {{ ?o osmkey:addr:street ?street }} OPTIONAL {{ ?o osmkey:addr:housenumber ?no }}
  OPTIONAL {{ ?o osmkey:addr:postcode ?post }} OPTIONAL {{ ?o osmkey:addr:city ?city }} OPTIONAL {{ ?o osmkey:phone ?phone }}
  OPTIONAL {{ ?o osmkey:contact:phone ?cphone }} OPTIONAL {{ ?o osmkey:website ?web }} OPTIONAL {{ ?o osmkey:contact:website ?cweb }}
  OPTIONAL {{ ?o osmkey:wikidata ?wd }} OPTIONAL {{ ?o osmkey:stars ?stars }} OPTIONAL {{ ?o osmkey:brand ?brand }} }}"""
        for _ in range(40):
            t = time.time()
            r = requests.post(QLEVER, data={"query": q}, headers={"Accept": "text/csv"}, timeout=900)
            if r.status_code != 429:
                break
            m = re.search(r"retry in (\d+)\s*s", r.text)
            wait = (int(m.group(1)) if m else 300) + 30
            print(f"osm {tag}: query budget used up, waiting {wait}s as asked", flush=True)
            time.sleep(wait)
        if r.status_code != 200:
            raise SystemExit(f"osm {tag}: HTTP {r.status_code} {r.text[:300]}")
        d = pd.read_csv(io.StringIO(r.content.decode("utf-8")), dtype=str)
        if d.empty:
            raise SystemExit(f"osm {tag}: the query returned no rows; nothing written")
        d["tourism"] = tag
        d.to_parquet(part, index=False)
        print(f"osm {tag}: {len(d):,} rows, {time.time() - t:.0f}s", flush=True)
        time.sleep(30)
    D = pd.concat([pd.read_parquet(PARTS / f"osm_{t}.parquet") for t in TAGS], ignore_index=True).drop_duplicates("o")
    D.to_parquet(out, index=False)
    print(f"osm: {len(D):,} named lodging objects")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["overture", "osm"])
    ap.add_argument("--release", default=RELEASE, help="Overture release, e.g. 2026-10-21.0")
    ap.add_argument("--out", default=str(OUT), help="folder for the two parquet files (parts go in its parts/)")
    a = ap.parse_args()
    RELEASE, OUT = a.release, Path(a.out)
    PARTS = OUT / "parts"
    PARTS.mkdir(parents=True, exist_ok=True)
    if a.only != "overture":
        osm()
    if a.only != "osm":
        overture()
    sys.stdout.flush()
