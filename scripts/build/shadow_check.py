"""Shadow check on the team's own machine: Canon's TBO hotels beside the mapping vendor's export, settled by fixed rules.

Nothing here goes to another service. The JSON it writes holds counts only (no names, codes or IDs), so it may be committed;
the IDs, the served mapping and the disagreements stay in data/processed/, which git ignores.

Steps
  1. Canon's TBO hotels from data/processed/tbo_canonical.parquet (scripts/build/tbo_hotels.py); keys are "tbo:<HotelCode>".
  2. Hotel IDs carried over from the last run's registry in data/processed/tbo_ids/ (canon/stable_ids.py), or minted on the first run.
  3. With --vendor: the vendor's export, read by its own column names, compared code by code (canon/crosswalk.py).
     Canon's hard rule against a join is canon.scale.veto on the two TBO names (address rules are not used here).
Input : data/processed/tbo_canonical.parquet; data/raw/tbo/hotels_*.json.gz (names, for the rule); a vendor export (CSV)
Output: data/processed/tbo_ids/ (registry); data/processed/shadow/{events,served,disagreements}.parquet (local only);
        reports/models/shadow_check.json (counts only)
Usage : python scripts/build/shadow_check.py
        python scripts/build/shadow_check.py --vendor export.csv --code-col SupplierHotelCode --id-col UnicaId \
            [--supplier-col ProviderName --tbo-is TBOHolidays]
        Without --supplier-col every row of the export is taken to be a TBO code.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import gzip
import json
import sys
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from canon.crosswalk import compare, read_vendor  # noqa: E402
from canon.scale import NORMALISE_SQL, veto  # noqa: E402
from canon.stable_ids import Registry, carry_over, churn  # noqa: E402


def tbo_names(root: Path) -> dict:
    """key -> normalised TBO hotel name, from the static lists on this machine."""
    rows = []
    for p in sorted(glob.glob(str(root / "data/raw/tbo/hotels_*.json.gz"))):
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            L = json.load(fh)
        for h in L if isinstance(L, list) else L["Hotels"]:
            rows.append(("tbo:" + str(h["HotelCode"]).strip(), h.get("HotelName") or ""))
    if not rows:
        return {}
    d = pd.DataFrame(rows, columns=["key", "name"]).drop_duplicates("key")
    con = duckdb.connect()
    con.register("d", d)
    d["nn"] = con.execute(f"SELECT {NORMALISE_SQL.format(c='name')} FROM d").df().iloc[:, 0].to_numpy()
    return dict(zip(d["key"], d["nn"]))


def main(argv=None, root: Path = ROOT) -> dict:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--canon", default=str(root / "data/processed/tbo_canonical.parquet"))
    ap.add_argument("--ids", default=str(root / "data/processed/tbo_ids"), help="registry folder, read and then written")
    ap.add_argument("--run", default=dt.date.today().isoformat(), help="label of this run")
    ap.add_argument("--vendor", help="the vendor's export, CSV")
    ap.add_argument("--sep", default=",")
    ap.add_argument("--code-col", help="the export's column with the supplier's hotel code")
    ap.add_argument("--id-col", help="the export's column with the vendor's property ID (UnicaId, giataId, ...)")
    ap.add_argument("--supplier-col", help="the export's column naming the supplier, when it lists several")
    ap.add_argument("--tbo-is", default="tbo", help="how the export names TBO in --supplier-col")
    ap.add_argument("--local", default=str(root / "data/processed/shadow"))
    ap.add_argument("--out", default=str(root / "reports/models/shadow_check.json"))
    a = ap.parse_args(argv)

    cn = pd.read_parquet(a.canon)
    keys = ("tbo:" + cn["code"].astype(str).str.strip()).to_numpy()
    groups = cn["canonical"].astype(str).to_numpy()
    ids = Path(a.ids)
    prev = Registry.load(ids) if (ids / "records.parquet").exists() else None
    reg, events, counts = carry_over(prev, keys, groups, a.run)
    local = Path(a.local)
    local.mkdir(parents=True, exist_ok=True)
    events.to_parquet(local / "events.parquet", index=False)
    res = {"what": "Canon's TBO hotels: IDs carried over from the last run, and a comparison with the mapping vendor's export when one is given. Counts only.",
           "run": a.run, "previous_run": prev.run if prev is not None else None,
           "tbo_codes": int(len(keys)), "canon_hotels": int(reg.records["hotel_id"].nunique()),
           "ids": {k: int(v) for k, v in counts.items()} if isinstance(counts, dict) else counts}
    if prev is not None:
        res["churn"] = {k: (float(v) if isinstance(v, float) else int(v)) for k, v in churn(prev.records, reg.records).items()}

    if a.vendor:
        if not (a.code_col and a.id_col):
            ap.error("--vendor needs --code-col and --id-col")
        d = pd.read_csv(a.vendor, sep=a.sep, dtype=str, keep_default_na=False)
        ignored = 0
        if a.supplier_col:
            keep = d[a.supplier_col].str.strip().str.lower() == a.tbo_is.strip().lower()
            ignored = int((~keep).sum())
            d = d[keep]
        d = pd.DataFrame({"supplier": "tbo", "code": d[a.code_col], "vendor_id": d[a.id_col]})
        vendor = read_vendor(d, "supplier", "code", "vendor_id")
        nn = tbo_names(root)

        def why(x, y):
            return veto(nn[x], nn[y]) if x in nn and y in nn else ""

        out, served, dis = compare(reg.records, vendor, why=why if nn else None)
        served.to_parquet(local / "served.parquet", index=False)
        dis.to_parquet(local / "disagreements.parquet", index=False)
        res["vendor"] = {"rows_for_other_suppliers_ignored": ignored, "canon_rule_used": "canon.scale.veto on TBO names" if nn else "none: TBO names not found", **out}
    reg.save(ids)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    main()
