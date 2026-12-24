"""scripts/build/shadow_check.py on an invented TBO list and an invented vendor export: IDs carry over, rules settle, the report holds counts only."""
import gzip
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("duckdb")                                     # the script reads its files with it; requirements.txt does without
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("shadow_check", ROOT / "scripts/build/shadow_check.py")
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)

# invented hotels; codes 10 and 11 are one hotel, 20 and 21 are two towers, 30 stands alone
NAMES = {"10": "Harbour Light Hotel", "11": "Harbour Light Hotel Dubai", "20": "Sea Breeze Tower 1", "21": "Sea Breeze Tower 2", "30": "Desert Rose Inn"}


def lay_out(root: Path, canonical: dict, names=NAMES):
    (root / "data/raw/tbo").mkdir(parents=True, exist_ok=True)
    (root / "data/processed").mkdir(parents=True, exist_ok=True)
    with gzip.open(root / "data/raw/tbo/hotels_dubai_115936.json.gz", "wt", encoding="utf-8") as fh:
        json.dump({"Hotels": [{"HotelCode": c, "HotelName": n} for c, n in names.items()]}, fh)
    pd.DataFrame({"city": "dubai", "code": list(canonical), "canonical": list(canonical.values())}).to_parquet(root / "data/processed/tbo_canonical.parquet", index=False)


def test_ids_carry_over_and_the_report_has_counts_only(tmp_path):
    lay_out(tmp_path, {"10": "10", "11": "10", "20": "20", "21": "21", "30": "30"})
    r1 = sc.main(["--run", "r1"], root=tmp_path)
    assert r1["tbo_codes"] == 5 and r1["canon_hotels"] == 4 and r1["previous_run"] is None
    ids1 = pd.read_parquet(tmp_path / "data/processed/tbo_ids/records.parquet").set_index("key")["hotel_id"]

    # next refresh: a new code joins hotel 10, and code 30 leaves the list
    names = {**NAMES, "12": "Harbour Light"}
    del names["30"]
    lay_out(tmp_path, {"10": "10", "11": "10", "12": "10", "20": "20", "21": "21"}, names)
    r2 = sc.main(["--run", "r2"], root=tmp_path)
    ids2 = pd.read_parquet(tmp_path / "data/processed/tbo_ids/records.parquet").set_index("key")["hotel_id"]
    assert ids2["tbo:12"] == ids1["tbo:10"] == ids2["tbo:10"]
    assert ids2["tbo:20"] == ids1["tbo:20"] and ids2["tbo:21"] == ids1["tbo:21"]
    assert r2["previous_run"] == "r1" and r2["churn"]["records_changed_id"] == 0 and r2["churn"]["old_ids_now_naming_another_hotel"] == 0
    assert r2["ids"]["ids_gone"] == 1

    text = (tmp_path / "reports/models/shadow_check.json").read_text(encoding="utf-8")
    for code, name in names.items():
        assert name not in text and f"tbo:{code}" not in text
    for hid in ids2:
        assert hid not in text


def test_vendor_export_is_settled_by_fixed_rules(tmp_path):
    lay_out(tmp_path, {"10": "10", "11": "10", "20": "20", "21": "21", "30": "30"})
    # the vendor joins the two towers (a number rule forbids it), misses the 10/11 join, and lists another supplier's code
    pd.DataFrame({"Provider": ["TBOHolidays"] * 5 + ["OtherBed"], "HotelId": ["10", "11", "20", "21", "30", "999"],
                  "UnicaId": ["U1", "U2", "U3", "U3", "U4", "U9"]}).to_csv(tmp_path / "export.csv", index=False)
    r = sc.main(["--run", "r1", "--vendor", str(tmp_path / "export.csv"), "--code-col", "HotelId", "--id-col", "UnicaId",
                 "--supplier-col", "Provider", "--tbo-is", "tboholidays"], root=tmp_path)
    v = r["vendor"]
    assert v["rows_for_other_suppliers_ignored"] == 1
    assert v["codes"] == {"canon": 5, "vendor": 5, "both": 5, "only_canon": 0, "only_vendor": 0}
    assert v["served"]["vendor_properties_split_by_a_canon_rule"] == 1 and v["served"]["rules_that_split"] == {"number": 1}
    assert v["served"]["canon_joins_not_applied"] == 1
    served = pd.read_parquet(tmp_path / "data/processed/shadow/served.parquet").set_index("key")
    assert served.loc["tbo:20", "card"] != served.loc["tbo:21", "card"]
    assert served.loc["tbo:10", "card"] != served.loc["tbo:11", "card"]  # Canon's join is listed, not applied
    assert "U3" not in (tmp_path / "reports/models/shadow_check.json").read_text(encoding="utf-8")
