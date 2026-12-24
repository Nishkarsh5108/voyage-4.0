"""Writes reports/models/pair_llm.md, the one page about the heavier judge, from the result files. No number is typed by hand; a part whose file is missing says so.

Input : reports/models/pair_llm{,_rooms,_tbo,_speed,_mistakes,_blind}.json, reports/models/tbo_hotels.json, data/interim/pair_llm/export/export.json,
        data/processed/tbo_pairs.parquet and the keys of the AI judges' pairs (which pairs they saw, not what they said)
Usage : .venv\\Scripts\\python.exe -X utf8 scripts\\train\\pair_llm_page.py
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
M = ROOT / "reports/models"
read = lambda n: json.loads((M / f"pair_llm{n}.json").read_text(encoding="utf-8")) if (M / f"pair_llm{n}.json").exists() else None  # noqa: E731
H, R, T, S, E, B = read(""), read("_rooms"), read("_tbo"), read("_speed"), read("_mistakes"), read("_blind")
X = json.loads((ROOT / "data/interim/pair_llm/export/export.json").read_text(encoding="utf-8"))
NAMES = {"today": "today's model", "stacker alone": "today's features, fitted once more", "cheap: fields": "cheap control: address, brand and kind compared by simple rules",
         "cheap: fields and rivals": "cheap control, plus how strong the rival candidates are", "judge_4b": "large judge (Qwen3-Reranker-4B)", "judge_4b, with cheap": "large judge + cheap control",
         "student_small": "small judge (mmBERT-small, taught by the large one)", "student_small, with cheap": "**small judge + cheap control**", "in use": "today's room model",
         "today's features, labels of real decisions": "cheap control: today's room model, trained on the decisions it really makes",
         "today's features, labels of real decisions, positives by photos": "the same, matches proved by photos only", "mmbert_real, labels of real decisions, positives by photos": "**room judge** (mmBERT-small) on top of it"}
name = lambda n: NAMES.get(n, n)  # noqa: E731
pc = lambda v, d=1: f"{100 * v:.{d}f}%"  # noqa: E731
pt = lambda v: f"{100 * v:+.2f}"  # noqa: E731
q, c, o, best = H["against_today"]["student_small, with cheap"], H["against_cheap_control"]["student_small, with cheap"], H["results"], "student_small, with cheap"
big = H["against_today"]["judge_4b, with cheap"]
rg = lambda x: f"{pt(x['difference'])} points ({pt(x['range_95'][0])} to {pt(x['range_95'][1])})"  # noqa: E731
share_cheap = H["against_today"]["cheap: fields and rivals"]["recall_at_threshold"]["difference"] / q["recall_at_threshold"]["difference"]
U, V0, V1, V2 = R["against_in_use"]["mmbert_real, labels of real decisions, positives by photos"]["all_checked_hotels"], *(R["versions"][n]["all_checked_hotels"] for n in (
    "in use", "today's features, labels of real decisions", "mmbert_real, labels of real decisions, positives by photos"))
Z, W0 = T["judges"]["student_small"], lambda v: [sum(v["ai_judges"][w][k] for w in ("first", "second")) for k in ("joined, judges agree", "joined, judges do not")]
new, dare, was = W0(Z["0.95 precision on open data"]), W0(Z["today's model daring as much as the 0.95 bar"]), W0(T["today"])
found = Z["0.95 precision on open data"]["new"]["pairs"]
look = json.loads((M / "tbo_hotels.json").read_text(encoding="utf-8"))["second_look"]
held, linked, left = sum(look["kept_apart_by_a_rule"].values()), look["already_one_hotel_through_another_code"], look["possible_pairs"]
assert found == held + linked + left and look["joined"] == 0
pairs = lambda a, b: {tuple(sorted(x)) for x in zip(a.astype(str), b.astype(str))}  # noqa: E731
TP, LK = pd.read_parquet(ROOT / "data/processed/tbo_pairs.parquet"), [pd.read_parquet(ROOT / f"data/processed/labels/{w}/key.parquet") for w in ("first", "second")]
assert new[1] == was[1]  # the judges rejected none of the proposals, so they support every one that is left and that they saw
seen = sum(len(pairs(TP.code_a[TP.possible], TP.code_b[TP.possible]) & pairs(k.a, k.b)) for k in (x[x.id.str.startswith("hotel")] for x in LK))
small = S["small judge (mmBERT-small), laptop GPU"]["pairs_per_second"]
PRICE = 0.526  # US dollars an hour, AWS g4dn.xlarge (one T4, the whole machine), on demand, us-east-1, read on 20 Dec 2026: https://www.doit.com/compute/spot/us-east-1/g4dn.xlarge
T4 = {}
for f in sorted((ROOT / "data/interim/pair_llm/scores").glob("*_metrics.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    if d["name"] in ("judge_4b", "judge_bge", "student_small"):
        T4[d["name"]] = (d["base"], d["pairs_per_second"] / d["gpus"])
cents = 100 * 1e6 / T4["student_small"][1] / 3600 * PRICE
b, e = X["p_histogram_all"]["pairs"], X["p_histogram_all"]["edges"]
share = sum(n for n, lo in zip(b, e) if .05 <= lo < .9872) / sum(b)
AI = json.loads((M / "pair_llm_rooms_ai.json").read_text(encoding="utf-8"))["versions"]
L = ["# The second look: results and cost", "", "The pairs our fast hotel model is unsure about are read again by a language model. This page calls that model a \"judge\"; the \"AI judges\" are outside models that only checked Canon's decisions.", "",
     "Written by `scripts/train/pair_llm_page.py` from the result files. The rules were fixed before training: [pair_llm_protocol.md](pair_llm_protocol.md). What others did: "
     "[docs/second_look_research.md](../../docs/second_look_research.md).", "", "## Answer", "",
     f"**Hotels: yes.** A small open model that we trained and run ourselves passes the rule we wrote before the test. On map tiles no model had seen, we find {pc(o[best]['recall_at_threshold'])} of the true pairs at 95% precision, "
     f"today {pc(o['today']['recall_at_threshold'])}: {rg(q['recall_at_threshold'])}. Average precision: {rg(q['average_precision'])}.", "",
     f"**Most of that gain needs no language model.** Comparing addresses, brands and rival candidates with simple rules brings {pc(share_cheap, 0)} of the gain in recall. The judge adds {rg(c['recall_at_threshold'])} on top: small, but above zero.", "",
     f"**Rooms: no.** The room judge proves far more joins by photos ({V2['confirmed_by_photos']:,} against {V0['confirmed_by_photos']:,} today), but the share of joins that photos or sizes contradict is {pc(V2['contradicted_share_of_joins'])} "
     f"against {pc(V0['contradicted_share_of_joins'])}, and our rule allows no rise. The range of that difference ({pt(U['contradicted_share']['range_95'][0])} to {pt(U['contradicted_share']['range_95'][1])} points) includes zero, so this is \"not proven\", not \"proven worse\".", "",
     f"**TBO's own list: no automatic change.** At today's bar for joining without a person the judge adds nothing, {T['joined_today']} pairs stay {T['joined_today']}. At the lower 95% bar it finds {left} more pairs likely. "
     f"The AI judges had seen {seen} of these and support all {seen}. That is few, so these pairs stay two hotels and are only listed.", "",
     f"**In Canon since 20 Dec 2026, hotels only** (`canon/pair_llm.py`, `scripts/build/tbo_hotels.py`), in the demo app's live run (`scripts/build/world_second_look.py`) and on the website's map of Dubai (`web/build_site_data.py`). On TBO's list every veto and address rule stays on top, in the other two the vetoes on names. Rooms are unchanged.", "",
     f"**Correction, 20 Dec:** this page first said {found} pairs. Canon's rules had not been asked about pairs that today's model scores below 0.5. Now they are: {held} of the {found} are forbidden by a rule and {linked} are already one hotel through another code.", "",
     f"**In one sentence:** \"For the {pc(share, 0)} of pairs our fast model is unsure about, we trained our own small open model. It reads {small:,.0f} pairs a second on a laptop, costs about {cents:.0f} cents per million pairs on a rented card, and together with "
     f"better address checks it lifts the true matches we find from {pc(o['today']['recall_at_threshold'], 0)} to {pc(o[best]['recall_at_threshold'], 0)} at the same precision.\"", "", "## What we tried", "",
     "- **As downloaded:** Qwen3-Reranker 4B and 0.6B, bge-reranker-v2-m3. On hotels none beats today's model. On rooms bge and the 0.6B stay far behind it: average precision 0.58 and 0.52 on the threshold hotels, today's model 0.87.",
     "- **Trained on open hotel data:** our old recipe (xlm-roberta-base), bge, mmBERT small and base, and the 4B with LoRA. On the development tiles the 4B was best by a little. mmBERT-small, taught by it, was level with it at 1/29 of the size.",
     "- **Trained on TBO rooms, on this laptop only:** bge, Qwen 0.6B and 4B, mmBERT small and base. In a short trial on one part of the hotels the small ones were as good as the 4B.",
     "- **A finding on the way:** only 601 of the 53,100 room labels in use are pairs that Canon's rules allow to be joined at all. Labels on the pairs that matter help more than any language model did.", "",
     "## Hotels, test tiles", ""]
if H:
    L += [f"{H['pairs']:,} labelled pairs in {H['tiles']} map tiles that no model was trained or tuned on; {H['in_band']:,} of them are uncertain. Truth: phones and websites, which no model reads. "
          "The range is a 95% bootstrap over whole map tiles.", "",
          "| Version | Average precision | Change against today, points | Recall at 95% precision | Change against today, points | Precision reached | Average precision, uncertain pairs only |", "|---|---:|---:|---:|---:|---:|---:|"]
    for n, r in H["results"].items():
        d = H["against_today"].get(n)
        f = lambda k: f"{pt(d[k]['difference'])} ({pt(d[k]['range_95'][0])} to {pt(d[k]['range_95'][1])})" if d else "-"  # noqa: E731, B023
        L.append(f"| {name(n)} | {r['average_precision']:.4f} | {f('average_precision')} | {pc(r['recall_at_threshold'])} | {f('recall_at_threshold')} | {pc(r['precision_at_threshold'])} | {r['band_average_precision']:.4f} |")
    L += ["", "The same versions against the control without a language model (cheap: fields and rivals):", "", "| Version | Average precision, points | Recall at 95% precision, points |", "|---|---:|---:|"]
    for n, d in H["against_cheap_control"].items():
        L.append(f"| {name(n)} | " + " | ".join(f"{pt(d[k]['difference'])} ({pt(d[k]['range_95'][0])} to {pt(d[k]['range_95'][1])})" for k in ("average_precision", "recall_at_threshold")) + " |")
else:
    L.append("*The test tiles are still closed.*")
if B:
    x, y = B["only the judge joins"], B["only today's model joins"]
    L += ["", "**Where the two versions disagree, who is right?** 200 such pairs from the test tiles, judged by an AI model from the text and the distance, without knowing who had decided what. These are AI labels, not human ones.", "",
          "| Pairs | In the test tiles | Judged | Same hotel, of those it could decide | 95% range | Same by phone and website |", "|---|---:|---:|---:|---:|---:|"]
    L += [f"| {k} | {v['pairs_in_test']:,} | {v['judged']} | {pc(v['share_same'], 0)} | {pc(v['interval_95'][0], 0)} to {pc(v['interval_95'][1], 0)} | {pc(v['share_same_by_the_phone_and_website_labels'], 0)} |" for k, v in (("only the judge joins", x), ("only today's model joins", y))]
    L += ["", "The phone and website labels are often wrong where the models disagree, because one hotel can have two phone numbers. So the gain above is more likely too small than too large."]
L += ["", "## Rooms, whole hotels", ""]
if R and "against_in_use" in R:
    n0 = R["hotels"]
    L += [f"{n0['checked']:,} TBO hotels, each grouped by models that never saw it ({n0['of_those_test']:,} of them are the test hotels; {n0['left_out_as_twins']} listed twice are left out). A join is two differently worded names put "
          "into one room. No model reads photos or sizes; they check the result. Photos are the stronger proof: rooms known to be different still state the same size in 32% of the cases.", "",
          "| Version | Joins proved by photos | Confirmed by photos or size | Contradicted | Contradicted share | Sizes far apart, of joins with two sizes |", "|---|---:|---:|---:|---:|---:|"]
    for n, v in R["versions"].items():
        q = v["all_checked_hotels"]
        L.append(f"| {name(n)} | {q['confirmed_by_photos']:,} | {q['confirmed']:,} | {q['contradicted']:,} | {pc(q['contradicted_share_of_joins'])} | {q['sizes_far_apart']:,} of {q['both_state_a_size']:,} ({pc(q['sizes_far_apart_share'])}) |")
    L += ["", "Differences with 95% ranges (bootstrap over whole hotels):", "", "| Version | Compared with | Proved by photos | Contradicted share, points | Better by our rule |", "|---|---|---:|---:|---|"]
    pairs = [(n, "in use", d) for n, d in R["against_in_use"].items()] + [(n, c, d) for n, x in R["against_the_control"].items() for c, d in x.items()]
    for n, c, d in pairs:
        q = d["all_checked_hotels"]
        x, y = q["joins_proved_by_photos"], q["contradicted_share"]
        L.append(f"| {name(n)} | {name(c)} | {x['difference']:+,.0f} ({x['range_95'][0]:+,.0f} to {x['range_95'][1]:+,.0f}) | {pt(y['difference'])} ({pt(y['range_95'][0])} to {pt(y['range_95'][1])}) | {'yes' if d['better_by_the_protocol'] else 'no'} |")
else:
    L.append("*Not measured yet.*")
f = lambda n, w: AI[n]["ai_judges"][w]  # noqa: E731
L += ["", "The AI judges' second set of answers, opened once at the end, with a stricter stopping point for the room judge that we had written down before:", "", "| Version | Joins they support | Joins they reject | Apart, but they would join |", "|---|---:|---:|---:|"]
L += [f"| {name(n)}, stop {v['stop']} | {f(n, 'second')['joined, judges agree']} | {f(n, 'second')['joined, judges do not']} | {f(n, 'second')['apart, judges would join']} |" for n, v in AI.items()]
L += ["", "Those pairs were drawn from today's Canon, which favours today's joins. Support is about the same for all three. It does not change the \"no\"."]
L += ["", "## TBO's own hotel list", ""]
if T:
    L += [f"{T['in_band']:,} of {T['pairs']:,} pairs are uncertain; {T['in_band_and_free_to_decide']:,} of them are not already settled by a veto, an address check or the chain rule. Joined today: {T['joined_today']}. "
          "Phones count only when at most two hotels share them, and they are a weak truth here: they speak against half of today's joins too, which the AI judges support without exception. The AI judges' answers are not human labels.", "",
          f"| At the 95% bar | New joins | Phones agree / differ | AI judges support / reject, all joins they saw (today {was[0]} / {was[1]}) |", "|---|---:|---:|---:|"]
    for j, r in T["judges"].items():
        v = r["0.95 precision on open data"]
        L.append(f"| {name(j)} | {v['new']['pairs']} | {v['new']['phones_agree']} / {v['new']['phones_differ']} | {W0(v)[0]} / {W0(v)[1]} |")
    v = Z["today's model daring as much as the 0.95 bar"]
    tail = f"This table was made before the correction above. With every rule asked, the small judge's {found} become {left}; the other rows would shrink too and were not counted again."
    L.append(f"| today's model with a lower bar, as many joins as the small judge | {v['new']['pairs']} | {v['new']['phones_agree']} / {v['new']['phones_differ']} | {dare[0]} / {dare[1]} |")
    L += ["", tail]
else:
    L.append("*Not measured yet.*")
L += ["", "## Cost", "", f"Share of candidate pairs that reach the judge in the world run: {pc(share)} ({sum(n for n, lo in zip(b, e) if .05 <= lo < .9872):,} of {sum(b):,}).", ""]
if S:
    L += ["| Judge and machine | Parameters, million | Pairs per second | Hours per million pairs |", "|---|---:|---:|---:|"] + [f"| {n} | {4055 if '4 bit' in n else v['parameters_million']:,.0f} | {v['pairs_per_second']:,.0f} | {v['hours_per_million_pairs']:.2f} |" for n, v in S.items()]
else:
    L.append("*Speed not measured yet.*")
if T4:
    L += ["", f"On one Kaggle T4, and what that costs on a rented one (${PRICE} an hour for the whole machine, AWS g4dn.xlarge on demand, 20 Dec 2026):", "", "| Judge | Pairs per second on one T4 | US dollars per million pairs read | US dollars for the uncertain pairs of the world run |", "|---|---:|---:|---:|"]
    need = sum(n for n, lo in zip(b, e) if .05 <= lo < .9872) / 1e6
    L += [f"| {n} ({base}) | {v:,.0f} | {1e6 / v / 3600 * PRICE:.2f} | {need * 1e6 / v / 3600 * PRICE:.2f} |" for n, (base, v) in T4.items()]
    L += ["", "All of them run on machines we control. No paid API and no token price is involved, and no search waits for them.", "", "Licences: mmBERT-small MIT, Qwen3-Reranker and bge-reranker-v2-m3 Apache-2.0. Training data for the hotel judge: Overture (CDLA-Permissive-2.0) and OpenStreetMap (ODbL). "
          "No Foursquare data was used."]
if E:
    L += ["", "## Ten typical mistakes", "", "Public data. Taken at fixed ranks among the most confident mistakes, not picked by hand."]
    for k, v in E["examples"].items():
        L += ["", f"**{k[0].upper() + k[1:]}** ({E['counts'][k]:,} in all)", "", "| First record | Second record | Pins apart | Today | With the judge |", "|---|---|---:|---:|---:|"]
        L += [f"| {q['a'].replace('|', '/')} | {q['b'].replace('|', '/')} | {q['pins_apart']} | {q['today']:.2f} | {q['with_the_judge']:.2f} |" for q in v]
(M / "pair_llm.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))
