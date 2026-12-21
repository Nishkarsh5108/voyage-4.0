"""Business impact of Canon, computed only from result files already in reports/ (no new measurement).

Every figure carries its inputs (file, key, value), the arithmetic, and what kind of number it is:
  measured   read from a measured run
  simulated  from a run with simulated suppliers or simulated changes
  estimate   a measured number multiplied by a stated price or rate that is not ours (cited in docs/market.md)
  list price a vendor's own published price, not what TBO pays (TBO's terms are not public)
No revenue, conversion or booking figure is computed: none is measured.

Usage : python scripts/train/market_impact.py [--out reports/models/market_impact.json]
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
M = ROOT / "reports/models"
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=str(M / "market_impact.json"))
a = ap.parse_args()

# prices and rates that are not ours; docs/market.md cites each one with the date it was read
R6I_XLARGE_USD_H = 0.252     # AWS r6i.xlarge (4 vCPU, 32 GiB), on demand, us-east-1, Linux; instances.vantage.sh, read 21 Dec 2026
REFRESH_DAYS = 15            # TBO's guide: static data is downloaded and refreshed every 15 days (docs/tbo_api.md)
VERVOTECH_LIST = {"hotel_mapping_usd_month": 499, "room_mapping_usd_month": 599, "traffic_fee_usd_month": 199, "usd_per_10_calls": 1}  # vervotech.com/hub/hotel-mapping-api-pricing, read 21 Dec 2026


def load(name):
    return json.loads((M / name).read_text(encoding="utf-8"))


def get(obj, path):
    for p in path:
        obj = obj[p]
    return obj


OUT = {"what": "business impact computed from Canon's result files; see docs/market.md for the sources of every outside price", "figures": {}}


def fig(name, value, unit, kind, arithmetic, **inputs):
    OUT["figures"][name] = {"value": value, "unit": unit, "kind": kind, "arithmetic": arithmetic,
                            "inputs": {k: {"file": f, "key": k2, "value": v} for k, (f, k2, v) in inputs.items()}}
    return value


S, T, E, SC = load("serve.json"), load("tbo_hotels.json"), load("room_evidence.json"), load("scale.json")
rs = S["real_search"]

# ------------------------------------------------------------------ one real search, TBO staging, whole of Dubai
fig("search_offers_to_rate_plan_lines", 1 - rs["rate_plans"] / rs["offers"], "share fewer lines", "measured",
    f"1 - {rs['rate_plans']} rate-plan lines / {rs['offers']} offers",
    offers=("serve.json", "real_search.offers", rs["offers"]), rate_plans=("serve.json", "real_search.rate_plans", rs["rate_plans"]))
fig("search_offers_per_room_block", rs["offers"] / rs["room_blocks"], "offers", "measured", f"{rs['offers']} / {rs['room_blocks']}",
    offers=("serve.json", "real_search.offers", rs["offers"]), room_blocks=("serve.json", "real_search.room_blocks", rs["room_blocks"]))
fig("search_room_blocks_per_card", rs["room_blocks"] / rs["cards"], "room blocks", "measured", f"{rs['room_blocks']} / {rs['cards']}",
    room_blocks=("serve.json", "real_search.room_blocks", rs["room_blocks"]), cards=("serve.json", "real_search.cards", rs["cards"]))
fig("search_duplicate_cards_removed", rs["hotel_answers"] - rs["cards"], "cards", "measured",
    f"{rs['hotel_answers']} hotel answers - {rs['cards']} cards (TBO's own stream is already one list, so few repeat)",
    hotel_answers=("serve.json", "real_search.hotel_answers", rs["hotel_answers"]), cards=("serve.json", "real_search.cards", rs["cards"]))
fig("search_merge_ms_median", rs["p50_ms"], "ms on one laptop core", "measured", "median of 300 runs",
    p50=("serve.json", "real_search.p50_ms", rs["p50_ms"]))

# ------------------------------------------------------------------ several suppliers: simulated beyond TBO
for r in S["simulated"]:
    k = r["suppliers"]
    fig(f"simulated_{k}_suppliers_cards_removed", 1 - r["cards"] / r["hotel_answers"], "share fewer cards", "simulated",
        f"1 - {r['cards']} cards / {r['hotel_answers']} hotel answers",
        hotel_answers=("serve.json", f"simulated[suppliers={k}].hotel_answers", r["hotel_answers"]), cards=("serve.json", f"simulated[suppliers={k}].cards", r["cards"]))
    fig(f"simulated_{k}_suppliers_lines", 1 - r["rate_plans"] / r["offers"], "share fewer lines than offers", "simulated",
        f"1 - {r['rate_plans']} rate-plan lines / {r['offers']} offers",
        offers=("serve.json", f"simulated[suppliers={k}].offers", r["offers"]), rate_plans=("serve.json", f"simulated[suppliers={k}].rate_plans", r["rate_plans"]))
t2 = S["typical_2000_hotel_answers"]
fig("simulated_typical_search_cards_removed", 1 - t2["cards"] / t2["hotel_answers"], "share fewer cards", "simulated",
    f"1 - {t2['cards']} / {t2['hotel_answers']} (5 simulated suppliers, 2,000 hotel answers)",
    hotel_answers=("serve.json", "typical_2000_hotel_answers.hotel_answers", t2["hotel_answers"]), cards=("serve.json", "typical_2000_hotel_answers.cards", t2["cards"]))

# ------------------------------------------------------------------ TBO's catalogue
at99, at95 = T["by_threshold"]["at_99"], T["by_threshold"]["at_95"]
fig("catalogue_extra_codes_share_at_99", at99["codes_that_are_extra"] / at99["tbo_codes"], "share of TBO codes", "measured",
    f"{at99['codes_that_are_extra']} / {at99['tbo_codes']}",
    extra=("tbo_hotels.json", "by_threshold.at_99.codes_that_are_extra", at99["codes_that_are_extra"]), codes=("tbo_hotels.json", "by_threshold.at_99.tbo_codes", at99["tbo_codes"]))
fig("catalogue_extra_codes_share_at_95", at95["codes_that_are_extra"] / at95["tbo_codes"], "share of TBO codes", "measured",
    f"{at95['codes_that_are_extra']} / {at95['tbo_codes']} (looser setting; not the one Canon joins TBO's list at)",
    extra=("tbo_hotels.json", "by_threshold.at_95.codes_that_are_extra", at95["codes_that_are_extra"]), codes=("tbo_hotels.json", "by_threshold.at_95.tbo_codes", at95["tbo_codes"]))
groups = sum(E["all"]["groups"].values())
fig("room_names_per_room_group", E["distinct_names"] / groups, "names", "measured", f"{E['distinct_names']} distinct names / {groups} room groups (sum of all.groups)",
    names=("room_evidence.json", "distinct_names", E["distinct_names"]), groups=("room_evidence.json", "sum(all.groups)", groups))
fig("room_groups_per_hotel", groups / E["hotels"], "room groups", "measured", f"{groups} / {E['hotels']} hotels",
    groups=("room_evidence.json", "sum(all.groups)", groups), hotels=("room_evidence.json", "hotels", E["hotels"]))
fig("room_names_per_hotel", E["distinct_names"] / E["hotels"], "names", "measured", f"{E['distinct_names']} / {E['hotels']}",
    names=("room_evidence.json", "distinct_names", E["distinct_names"]), hotels=("room_evidence.json", "hotels", E["hotels"]))

# ------------------------------------------------------------------ one refresh cycle at world scale
world = next(r for r in SC["speed"] if r["records"] == SC["records"]["total"] and r["threads"] == 4)
build_usd = fig("world_rebuild_first_model_usd", world["total_s"] / 3600 * R6I_XLARGE_USD_H, "USD", "estimate",
                f"{world['total_s']:.1f} s / 3600 x ${R6I_XLARGE_USD_H} an hour (r6i.xlarge on demand; the run was on a Kaggle 4-thread Xeon, not this machine)",
                seconds=("scale.json", "speed[records=3876097,threads=4].total_s", world["total_s"]), rss_gb=("scale.json", "speed[...].rss_gb", world["rss_gb"]))
md = (M / "pair_llm.md").read_text(encoding="utf-8")
m = re.search(r"\| student_small \(jhu-clsp/mmBERT-small\) \| ([\d,]+) \| ([\d.]+) \| ([\d.]+) \|", md)
t4_pps, t4_usd_m, t4_usd_world = int(m.group(1).replace(",", "")), float(m.group(2)), float(m.group(3))
share = re.search(r"\(([\d,]+) of ([\d,]+)\)", md[md.index("## Cost"):])
unsure, cand = int(share.group(1).replace(",", "")), int(share.group(2).replace(",", ""))
second_usd = fig("world_second_look_usd", t4_usd_world, "USD", "estimate",
                 f"{unsure:,} uncertain pairs at {t4_pps:,} pairs/s on one T4, priced at AWS g4dn.xlarge on demand $0.526/h (as stated in pair_llm.md)",
                 usd=("pair_llm.md", "Cost table, student_small, US dollars for the uncertain pairs of the world run", t4_usd_world),
                 unsure_pairs=("pair_llm.md", "Cost, share of candidate pairs that reach the judge", unsure))
fig("world_second_look_hours_one_t4", unsure / t4_pps / 3600, "hours", "estimate", f"{unsure:,} / {t4_pps:,} pairs/s / 3600",
    unsure_pairs=("pair_llm.md", "Cost", unsure), pairs_per_s=("pair_llm.md", "Cost table, student_small, pairs per second on one T4", t4_pps))
cpu = load("pair_llm_speed.json")["small judge (mmBERT-small), laptop CPU"]
cpu_h = fig("world_second_look_hours_laptop_cpu", unsure / cpu["pairs_per_second"] / 3600, "hours", "estimate",
            f"{unsure:,} / {cpu['pairs_per_second']} pairs/s on the laptop's CPU, no GPU / 3600",
            unsure_pairs=("pair_llm.md", "Cost", unsure), pairs_per_s=("pair_llm_speed.json", "small judge (mmBERT-small), laptop CPU.pairs_per_second", cpu["pairs_per_second"]))
fig("world_second_look_laptop_cpu_share_of_a_cycle", cpu_h / (REFRESH_DAYS * 24), "share of 15 days", "estimate",
    f"{cpu_h:.1f} h / ({REFRESH_DAYS} x 24 h)")
cycles = 365 / REFRESH_DAYS
fig("refresh_cycles_per_year", cycles, "cycles", "estimate", f"365 / {REFRESH_DAYS} days (TBO's refresh period, docs/tbo_api.md)")
fig("full_rebuild_compute_usd_per_year", cycles * (build_usd + second_usd), "USD a year", "estimate",
    f"{cycles:.2f} cycles x (${build_usd:.4f} hotel rebuild + ${second_usd:.2f} second look); a full rebuild every cycle, the dearest way. "
    "Room dictionaries, storage, transfer and people are not in it")
inc = {r["new_records"]: r["seconds"] for r in SC["incremental"]}
fig("incremental_100k_new_codes_seconds", inc[100000], "s", "measured", "100,000 new records against the 3.88 M index, 4 threads",
    seconds=("scale.json", "incremental[new_records=100000].seconds", inc[100000]))
fig("search_merge_usd_per_million_searches", 1e6 / rs["searches_per_second_per_core"] / 3600 * R6I_XLARGE_USD_H / 4, "USD", "estimate",
    f"1,000,000 / {rs['searches_per_second_per_core']:.1f} searches a second per core / 3600 x ${R6I_XLARGE_USD_H} / 4 vCPU "
    "(measured on one laptop core, priced as one cloud vCPU; supplier waiting time not included)",
    searches_per_s=("serve.json", "real_search.searches_per_second_per_core", rs["searches_per_second_per_core"]))

# ------------------------------------------------------------------ the two builds of this branch
if (M / "stable_ids.json").exists():
    st = load("stable_ids.json")
    for scen in ("refresh 5 %", "same records, another order"):
        s = st["scenarios"][scen]
        for scheme in ("carried over", "union-find root (today)"):
            v = s[scheme]["records_changed_share"]["mean"]
            fig(f"id_churn {scen} {scheme}", v, "share of codes listed in both builds whose hotel ID changed", "simulated" if scen.startswith("refresh") else "measured",
                "mean over seeds", share=("stable_ids.json", f"scenarios['{scen}']['{scheme}'].records_changed_share.mean", v))
if (M / "crosswalk.json").exists():
    cw = load("crosswalk.json")["vendor_a_planted_errors"]
    fig("crosswalk_planted_rule_breaking_joins_split", cw["recovered"]["wrong_joins_a_canon_rule_forbids_split_on_the_page"] / cw["planted"]["wrong_joins_a_canon_rule_forbids"],
        "share", "simulated", "split on the page / planted (synthetic vendor file)",
        split=("crosswalk.json", "vendor_a_planted_errors.recovered.wrong_joins_a_canon_rule_forbids_split_on_the_page", cw["recovered"]["wrong_joins_a_canon_rule_forbids_split_on_the_page"]),
        planted=("crosswalk.json", "vendor_a_planted_errors.planted.wrong_joins_a_canon_rule_forbids", cw["planted"]["wrong_joins_a_canon_rule_forbids"]))

# ------------------------------------------------------------------ a vendor's published list price, for scale only
v = VERVOTECH_LIST
fig("vendor_list_price_hotel_and_room_mapping_usd_per_year", 12 * (v["hotel_mapping_usd_month"] + v["room_mapping_usd_month"]), "USD a year", "list price",
    f"12 x (${v['hotel_mapping_usd_month']} + ${v['room_mapping_usd_month']}) a month, the entry plans on Vervotech's pricing page, before its traffic fee "
    f"(${v['traffic_fee_usd_month']} a month plus ${v['usd_per_10_calls']} per 10 API calls). Not TBO's price: TBO's terms are not public")
OUT["not_computed"] = ["revenue", "conversion", "bookings", "TBO's vendor fee", "agent time saved", "people needed to run Canon"]
Path(a.out).write_text(json.dumps(OUT, indent=1), encoding="utf-8")
for k, f in OUT["figures"].items():
    print(f"{k:58s} {f['value']:.4g} {f['unit']} [{f['kind']}]")
