"""Running beside a mapping vendor (canon/crosswalk.py). Run: python -m pytest -q tests"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from canon.crosswalk import compare, read_vendor  # noqa: E402


def tab(d, col):
    return pd.DataFrame({"key": list(d), col: list(d.values())})


CANON = {"a:1": "H1", "b:1": "H1", "c:1": "H1",      # one hotel, three suppliers
         "a:2": "H2", "b:2": "H3",                    # Canon keeps these apart
         "a:3": "H4", "b:3": "H5",
         "a:4": "H6", "b:4": "H6",                    # Canon joins what the vendor keeps apart
         "a:5": "H7", "d:5": "H7"}                    # d:5 is a new code the vendor has not mapped yet
VENDOR = {"a:1": "V1", "b:1": "V1", "c:1": "V1",
          "a:2": "V2", "b:2": "V2",                   # vendor joins; Canon has a rule against it
          "a:3": "V3", "b:3": "V3",                   # vendor joins; Canon apart, no rule
          "a:4": "V4", "b:4": "V5",
          "a:5": "V6", "e:9": "V9"}                   # e:9 Canon has no record of


def why(a, b):
    return "number" if {a, b} == {"a:2", "b:2"} else ""


def test_identical_mappings_agree_everywhere():
    out, served, dis = compare(tab(CANON, "hotel_id"), tab(CANON, "vendor_id"))
    assert out["pairs"]["only_vendor_joins"] == out["pairs"]["only_canon_joins"] == 0 and dis.empty
    assert out["properties"]["reproduced_exactly"] == out["properties"]["vendor_properties"]
    assert out["pairs"]["canon_precision_against_vendor"] == out["pairs"]["canon_recall_against_vendor"] == 1.0


def test_fixed_rules_settle_every_disagreement():
    out, served, dis = compare(tab(CANON, "hotel_id"), tab(VENDOR, "vendor_id"), why=why)
    card = dict(zip(served["key"], served["card"]))
    assert card["a:1"] == card["b:1"] == card["c:1"] == "vendor:V1"            # agreement stays as it is
    assert card["a:2"] != card["b:2"] and "canon:" in card["a:2"] + card["b:2"]   # a Canon rule splits the vendor's join
    assert card["a:3"] == card["b:3"] == "vendor:V3"                            # no rule: the vendor's join is kept
    assert card["a:4"] == "vendor:V4" and card["b:4"] == "vendor:V5"            # Canon's extra join is not applied
    assert card["d:5"] == card["a:5"] == "vendor:V6"                            # an unmapped code joins the property Canon matched it to
    assert card["e:9"] == "vendor:V9"                                           # a code Canon does not know keeps the vendor's property
    s = out["served"]
    assert s["vendor_properties_split_by_a_canon_rule"] == 1 and s["rules_that_split"] == {"number": 1}
    assert s["vendor_joins_kept_although_canon_apart"] == 1 and s["canon_joins_not_applied"] == 1
    assert s["unmapped_codes_joined_to_a_vendor_property"] == 1
    assert set(dis["kind"]) == {"vendor joins, Canon apart", "Canon joins, vendor apart"}
    assert dis.loc[dis["canon_rule"] != "", "canon_rule"].tolist() == ["number"]


def test_pair_counts():
    out, _, _ = compare(tab(CANON, "hotel_id"), tab(VENDOR, "vendor_id"))
    p = out["pairs"]
    # codes both map: vendor pairs V1 3, V2 1, V3 1 = 5; Canon pairs H1 3, H6 1, H7 0 (d:5 is Canon only) = 4; both: H1/V1 3
    assert (p["joined_by_vendor"], p["joined_by_canon"], p["joined_by_both"]) == (5, 4, 3)
    assert p["canon_precision_against_vendor"] == pytest.approx(0.75) and p["canon_recall_against_vendor"] == pytest.approx(0.6)


def test_rooms_under_matched_properties():
    rooms = pd.DataFrame({"hotel_id": ["H1", "H6"], "room_groups": [7, 3], "rate_plans": [12, 4]})
    out, _, _ = compare(tab(CANON, "hotel_id"), tab(VENDOR, "vendor_id"), rooms=rooms)
    assert out["rooms_under_matched_properties"] == {"hotels_with_a_room_dictionary": 2, "room_groups": 10, "rate_plans": 16}


def test_vendor_files_are_read_with_their_own_column_names(tmp_path):
    f = tmp_path / "export.csv"
    f.write_text("Supplier,SupplierCode,UnicaId\nTBO, 1234 ,987\nTBO,1235,987\nHB,77,\n", encoding="utf-8")
    v = read_vendor(f, "Supplier", "SupplierCode", "UnicaId")
    assert v.to_dict("list") == {"key": ["tbo:1234", "tbo:1235"], "vendor_id": ["987", "987"]}
    f.write_text("s,c,id\nTBO,1,5\nTBO,1,6\n", encoding="utf-8")
    with pytest.raises(ValueError):
        read_vendor(f, "s", "c", "id")


def test_an_unmapped_code_follows_its_hotel_after_a_rule_split():
    canon = tab({"a:1": "H1", "b:1": "H1", "a:2": "H2", "b:2": "H2", "c:2": "H2"}, "hotel_id")
    vendor = tab({"a:1": "V1", "b:1": "V1", "a:2": "V1", "b:2": "V1"}, "vendor_id")   # the vendor wrongly joins H2 into H1; c:2 is not mapped
    out, served, _ = compare(canon, vendor, why=lambda x, y: "number" if x[-1] != y[-1] else "")
    card = dict(zip(served["key"], served["card"]))
    assert card["a:2"] == card["b:2"] == card["c:2"] != card["a:1"]
