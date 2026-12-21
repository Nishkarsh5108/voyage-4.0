"""Hotel IDs that survive a rebuild (canon/stable_ids.py). Run: python -m pytest -q tests"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from canon.stable_ids import Registry, carry_over, churn, first_run, mint  # noqa: E402


def ids_of(reg: Registry) -> dict:
    return dict(zip(reg.records["key"], reg.records["hotel_id"]))


def run1():
    # four hotels: A (3 codes), B (2), C (1), D (2)
    keys = ["s1:a1", "s2:a2", "s3:a3", "s1:b1", "s2:b2", "s1:c1", "s1:d1", "s2:d2"]
    return keys, first_run(keys, [0, 0, 0, 1, 1, 2, 3, 3], "r1")


def test_ids_look_like_ids_and_are_never_issued_twice():
    keys, r = run1()
    assert all(re.fullmatch(r"CH[0-9A-HJKMNP-TV-Z]{10}", h) for h in r.records["hotel_id"])
    assert r.ids["hotel_id"].is_unique and len(r.ids) == 4
    assert mint("x", set()) != mint("x", {mint("x", set())})        # a taken ID is salted away


def test_the_same_groups_keep_their_ids_whatever_the_order_and_labels():
    keys, r = run1()
    perm = np.random.default_rng(3).permutation(len(keys))
    labels = [7, 7, 7, 3, 3, 9, 1, 1]                                 # other labels for the same groups
    r2, ev, counts = carry_over(r, [keys[i] for i in perm], [labels[i] for i in perm], "r2")
    assert ids_of(r2) == ids_of(r)
    assert set(ev["event"]) == {"kept"} and counts["ids_kept"] == 4
    assert churn(r.records, r2.records)["records_changed_id"] == 0


def test_a_first_build_does_not_depend_on_record_order():
    keys, r = run1()
    perm = np.random.default_rng(5).permutation(len(keys))
    labels = [0, 0, 0, 1, 1, 2, 3, 3]
    assert ids_of(first_run([keys[i] for i in perm], [labels[i] for i in perm], "r1")) == ids_of(r)


def test_a_merge_keeps_the_bigger_hotel_and_redirects_the_other():
    keys, r = run1()
    before = ids_of(r)
    r2, ev, _ = carry_over(r, keys, [0, 0, 0, 0, 0, 2, 3, 3], "r2")    # B joins A
    after = ids_of(r2)
    assert after["s1:b1"] == after["s1:a1"] == before["s1:a1"]
    b = before["s1:b1"]
    assert r2.resolve(b) == before["s1:a1"]
    assert ev.set_index("hotel_id").loc[b, "event"] == "merged"
    assert after["s1:c1"] == before["s1:c1"] and after["s1:d1"] == before["s1:d1"]   # hotels around it are untouched


def test_a_split_keeps_the_bigger_part_and_names_where_the_rest_came_from():
    keys, r = run1()
    before = ids_of(r)
    r2, ev, counts = carry_over(r, keys, [0, 0, 5, 1, 1, 2, 3, 3], "r2")   # a3 leaves hotel A
    after = ids_of(r2)
    assert after["s1:a1"] == before["s1:a1"]
    assert after["s3:a3"] not in before.values()
    row = r2.ids.set_index("hotel_id").loc[after["s3:a3"]]
    assert row["why"] == f"split from {before['s1:a1']}" and counts["ids_split"] == 1


def test_new_codes_that_join_a_hotel_take_its_id():
    keys, r = run1()
    r2, ev, counts = carry_over(r, keys + ["s4:a4", "s4:e1"], [0, 0, 0, 1, 1, 2, 3, 3, 0, 9], "r2")
    after = ids_of(r2)
    assert after["s4:a4"] == ids_of(r)["s1:a1"]
    assert counts["ids_new"] == 1 and counts["records_new"] == 2


def test_a_hotel_whose_codes_all_leave_is_retired_and_its_id_never_comes_back():
    keys, r = run1()
    c = ids_of(r)["s1:c1"]
    r2, ev, _ = carry_over(r, [k for k in keys if k != "s1:c1"], [0, 0, 0, 1, 1, 3, 3], "r2")
    assert r2.resolve(c) == "" and ev.set_index("hotel_id").loc[c, "event"] == "gone"
    r3, _, _ = carry_over(r2, keys, [0, 0, 0, 1, 1, 2, 3, 3], "r3")       # the same code is listed again later
    assert ids_of(r3)["s1:c1"] != c
    assert r3.ids["hotel_id"].is_unique


def test_an_unchanged_hotel_keeps_its_id_whatever_happens_around_it():
    rng = np.random.default_rng(11)
    n = 3000
    keys = [f"s{i % 3}:{i}" for i in range(n)]
    lab = rng.integers(0, 1200, n)
    r = first_run(keys, lab, "r1")
    lab2 = lab.copy()
    touched = rng.choice(1200, 300, replace=False)                    # 300 hotels split or merge at random
    for t in touched:
        m = np.flatnonzero(lab2 == t)
        lab2[m[: len(m) // 2]] = rng.integers(0, 1200)
    r2, _, _ = carry_over(r, keys, lab2, "r2")
    c = churn(r.records, r2.records)
    assert c["unchanged_hotels"] > 0 and c["unchanged_hotels_kept"] == 1.0
    assert r2.ids["hotel_id"].is_unique
    # every record whose ID changed belongs to a hotel whose records really changed
    a, b = ids_of(r), ids_of(r2)
    old = pd.Series(keys).groupby(lab).apply(frozenset)
    new = set(pd.Series(keys).groupby(lab2).apply(frozenset))
    unchanged = {g for g, ks in old.items() if ks in new}
    changed = [i for i, k in enumerate(keys) if a[k] != b[k]]
    assert changed and all(lab[i] not in unchanged for i in changed)


def test_registry_round_trip(tmp_path):
    keys, r = run1()
    r.save(tmp_path / "reg")
    back = Registry.load(tmp_path / "reg")
    assert back.run == "r1" and ids_of(back) == ids_of(r)
    r2, _, _ = carry_over(back, keys, [0, 0, 0, 1, 1, 2, 3, 3], "r2")
    assert ids_of(r2) == ids_of(r)


def test_a_carried_id_never_names_a_hotel_without_any_of_its_codes():
    keys, r = run1()
    # union-find roots are row positions: drop the first code and every position shifts, so old numbers name other hotels
    roots1 = pd.DataFrame({"key": keys, "hotel_id": [0, 0, 0, 3, 3, 5, 6, 6]})
    roots2 = pd.DataFrame({"key": keys[1:], "hotel_id": [0, 0, 2, 2, 4, 5, 5]})
    assert churn(roots1, roots2)["old_ids_now_naming_another_hotel"] > 0
    r2, _, _ = carry_over(r, keys[1:], [0, 0, 1, 1, 2, 3, 3], "r2")
    c = churn(r.records, r2.records)
    assert c["old_ids_now_naming_another_hotel"] == 0 and c["records_changed_id"] == 0
