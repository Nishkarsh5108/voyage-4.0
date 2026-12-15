"""Real hotel records for the demo's "match them now" button: Overture and OpenStreetMap lodging, names normalised, no phone numbers or websites.

Input : a folder with overture_lodging.parquet and osm_lodging.parquet (scripts/download/global_lodging.py)
Output: data/processed/world_demo.parquet
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\build\\world_demo.py [--data data/interim/scale_smoke]
"""
import argparse
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.scale import NORMALISE_SQL  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", default=str(ROOT / "data/interim/scale_smoke"))
d = Path(ap.parse_args().data).as_posix()
out = (ROOT / "data/processed/world_demo.parquet").as_posix()
N = NORMALISE_SQL.format(c="name")
con = duckdb.connect()
con.execute(f"""COPY (SELECT * REPLACE (CASE WHEN length(post) < 3 THEN 0::UBIGINT ELSE hash(post) END AS post) FROM (
  SELECT 0::SMALLINT AS source, name, {N} AS nn, lat, lon, upper(regexp_replace(coalesce(postcode, ''), '\\W', '', 'g')) AS post, src_id FROM '{d}/overture_lodging.parquet'
  UNION ALL
  SELECT 1::SMALLINT, name, {N}, lat::DOUBLE, lon::DOUBLE, upper(regexp_replace(coalesce(post, ''), '\\W', '', 'g')), o FROM '{d}/osm_lodging.parquet')
  WHERE length(nn) > 0 AND lat BETWEEN -85 AND 85 AND lon BETWEEN -180 AND 180 ORDER BY source, src_id) TO '{out}' (FORMAT parquet)""")
print(con.execute(f"SELECT source, count(*) FROM '{out}' GROUP BY 1 ORDER BY 1").fetchall())
