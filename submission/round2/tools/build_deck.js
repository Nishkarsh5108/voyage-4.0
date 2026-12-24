/* Round 2 deck: ten slides, cover and close included (the Round 2 rules count every slide).
 *
 * Toolchain of the Round 1 v3 deck (scripts/deck/build_round1_deck_v3.js): pptxgenjs. Look, redrawn on 22 Dec 2026: white ground,
 * near-black ink, one signal orange for the number that matters; Franklin Gothic for claims and canonical values, Consolas for raw
 * supplier strings; sentence-case section heads on a hairline; every picture is data or a diagram of the system, nothing decorative.
 * Status by form, never by colour: solid = measured on real data, hatched (three drawn strokes) = simulated (suppliers beyond TBO, a
 * refresh, a vendor table), outline = designed, not built. Slides 8 and 9 carry the market work (docs/market.md): the business case,
 * and why TBO keeps its mapping vendor while Canon checks it.
 *
 * Every number comes from a result file, through one register (src / mdv / der, then show): the file, the key, what it was measured against.
 * The generator stops if a key is missing or has changed shape, and if any text it places holds a number that was not registered for that
 * slide. It writes the register to data/deck_numbers.json; tools/check_deck.py re-reads every source and checks the rendered PDF against it.
 * Claims follow submission/round2/CLAIMS.md.
 *
 * Layout is sized for the widest fonts a viewer might substitute (Arial for Franklin Gothic, Courier New for Consolas), as in Round 1,
 * with 8 % to spare so that Libre Franklin, the open revival used to render the PDF where the Office fonts are missing, fits too:
 * the generator stops if a text block needs more lines than its box holds at those widths. CANON_FONTS=substitute writes a copy set in
 * Arial and Courier New, to look at what a viewer without the Office fonts would see.
 *
 * Usage:  node submission/round2/tools/build_deck.js
 * Output: submission/round2/Canon_Round2.pptx, submission/round2/data/deck_numbers.json
 * Render: powershell -ExecutionPolicy Bypass -File scripts/deck/render.ps1 -Deck <abs path to pptx> -Out <abs path>/qa -Pdf
 *     or, without PowerPoint: soffice --headless --convert-to pdf, with Franklin Gothic mapped to Libre Franklin (README, "Rebuild")
 * Inputs written by other tools: data/example_rooms.json (tools/example_rooms.py), data/tbo_room_counts.json (tools/tbo_counts.py),
 *   figures/dubai_records.png and data/dubai_map.json (tools/dubai_map.py, from the website's open data).
 */
const path = require("path");
const fs = require("fs");
const { createRequire } = require("module");

const ROOT = path.resolve(__dirname, "..", "..", "..");
const req = createRequire(path.join(ROOT, "scripts", "deck", "package.json")); // the Round 1 toolchain's node_modules
const pptxgen = req("pptxgenjs");
const JSZip = req("jszip");

const R2 = path.join(ROOT, "submission", "round2");
const SUB = process.env.CANON_FONTS === "substitute";
const OUT = path.join(R2, process.env.CANON_OUT || (SUB ? path.join("qa_fonts", "Canon_Round2_substitute.pptx") : "Canon_Round2.pptx"));
const TEAM = process.env.CANON_TEAM || "Team Hent-AI  ·  Nishkarsh Singhal, Hirak Biswas";
const LINK = process.env.CANON_LINK || "github.com/Nishkarsh5108/voyage-4.0";
const SITE = process.env.CANON_SITE || "voyage-story-demo.vercel.app";

/* ------------------------------------------------------------------ checks and the number register */
const must = (cond, msg) => { if (!cond) throw new Error("check failed: " + msg); };
const rd = rel => fs.readFileSync(path.join(ROOT, rel), "utf8");
const JS = {};
const json = rel => (JS[rel] ||= JSON.parse(rd(rel)));
const TOKEN = /(?<![A-Za-z\d])\d+(?:[.,]\d+)*(?![A-Za-z\d])/g; // a number standing alone: "Qwen3", "4B", "T4" and "e5" are names, not numbers
const tokens = s => String(s).match(TOKEN) || [];

const REF = {};      // name -> { value, file, path | md | derived }
const NUMS = [];     // every number shown: slide, text, how it was formatted, where it comes from
const NOTE_NUMS = [];
let SLIDE = 0;
const allowed = {};  // slide -> Set of number tokens registered for it

// a number read from a JSON result file; path items are keys, array indexes, or {key: value} filters that pick one array element
function src(name, file, p, against) {
  let o = json(file);
  for (const k of p) {
    if (k && typeof k === "object") {
      must(Array.isArray(o), `${file} → ${JSON.stringify(p)}: an array before ${JSON.stringify(k)}`);
      const hit = o.filter(e => Object.entries(k).every(([a, b]) => e[a] === b));
      must(hit.length === 1, `${file} → ${JSON.stringify(p)}: exactly one element matches ${JSON.stringify(k)}`);
      o = hit[0];
    } else {
      must(o != null && Object.prototype.hasOwnProperty.call(o, k), `${file} → ${JSON.stringify(p)}: key "${k}" present`);
      o = o[k];
    }
  }
  must(typeof o === "number" && Number.isFinite(o), `${file} → ${JSON.stringify(p)} is a number (got ${JSON.stringify(o)})`);
  return (REF[name] = { name, value: o, file, path: p, against });
}
// a number read from a generated Markdown report, by a regular expression (the checker runs the same one)
function mdv(name, file, re, against, group = 1) {
  const m = re.exec(rd(file));
  must(m, `${file}: /${re.source}/ found`);
  const value = parseFloat(m[group].replace(/,/g, ""));
  must(Number.isFinite(value), `${file}: /${re.source}/ gives a number`);
  return (REF[name] = { name, value, file, md: re.source, flags: re.flags, group, against });
}
// a number computed from other registered numbers; the expression is plain arithmetic, sqrt() allowed, and the checker evaluates it again
function der(name, expr, against) {
  const names = Object.keys(REF).filter(k => new RegExp(`\\b${k}\\b`).test(expr));
  const f = new Function("sqrt", ...names, `return (${expr});`);
  const value = f(Math.sqrt, ...names.map(k => REF[k].value));
  must(Number.isFinite(value), `derived ${name} = ${expr} is a number`);
  return (REF[name] = { name, value, derived: expr, against });
}
const FMT = {
  int: { scale: 1, dec: 0, f: v => Math.round(v).toLocaleString("en-US") },
  d1: { scale: 1, dec: 1, f: v => v.toFixed(1) }, d2: { scale: 1, dec: 2, f: v => v.toFixed(2) }, d3: { scale: 1, dec: 3, f: v => v.toFixed(3) },
  pct0: { scale: 100, dec: 0, f: v => (100 * v).toFixed(0) + "%" }, pct1: { scale: 100, dec: 1, f: v => (100 * v).toFixed(1) + "%" },
  pct0n: { scale: 100, dec: 0, f: v => (100 * v).toFixed(0) }, pct1n: { scale: 100, dec: 1, f: v => (100 * v).toFixed(1) },
  pts1: { scale: 100, dec: 1, f: v => (v >= 0 ? "+" : "−") + Math.abs(100 * v).toFixed(1) }, pts2: { scale: 100, dec: 2, f: v => (v >= 0 ? "+" : "−") + Math.abs(100 * v).toFixed(2) },
  pt1: { scale: 100, dec: 1, f: v => Math.abs(100 * v).toFixed(1) },
  chg1: { scale: 1, dec: 1, f: v => (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(1) }, abs1: { scale: 1, dec: 1, f: v => Math.abs(v).toFixed(1) }, pt2: { scale: 100, dec: 2, f: v => Math.abs(100 * v).toFixed(2) },
  m1: { scale: 1e-6, dec: 1, f: v => (v / 1e6).toFixed(1) }, m2: { scale: 1e-6, dec: 2, f: v => (v / 1e6).toFixed(2) },
  usd2: { scale: 1, dec: 2, f: v => "$" + v.toFixed(2) }, usd3: { scale: 1, dec: 3, f: v => "$" + v.toFixed(3) },
  usd4: { scale: 1, dec: 4, f: v => "$" + v.toFixed(4) }, usd0: { scale: 1, dec: 0, f: v => "$" + Math.round(v).toLocaleString("en-US") },
  pct2: { scale: 100, dec: 2, f: v => (100 * v).toFixed(2) + "%" }, pct2n: { scale: 100, dec: 2, f: v => (100 * v).toFixed(2) },
  d5: { scale: 1, dec: 5, f: v => v.toFixed(5) },
};
// put a registered number on the current slide: returns its text and records where it comes from
function show(name, kind) {
  const r = REF[name], k = FMT[kind];
  must(r, `number "${name}" registered`);
  must(k, `format "${kind}"`);
  const text = k.f(r.value);
  NUMS.push({ slide: SLIDE, name, text, kind, scale: k.scale, decimals: k.dec, value: r.value, against: r.against || "",
    source: r.file ? `${r.file} → ${r.path ? r.path.map(x => typeof x === "object" ? JSON.stringify(x) : x).join(" → ") : "/" + r.md + "/"}` : `= ${r.derived}`,
    file: r.file || null, path: r.path || null, md: r.md || null, flags: r.flags || null, group: r.group || null, derived: r.derived || null });
  for (const t of tokens(text)) (allowed[SLIDE] ||= new Set()).add(t);
  return text;
}
// the same number in the speaker notes (recorded, never counted as on the slide)
function note(name, kind) {
  const r = REF[name], k = FMT[kind];
  must(r && k, `note number "${name}" (${kind})`);
  const text = k.f(r.value);
  NOTE_NUMS.push({ slide: SLIDE, name, text, kind, scale: k.scale, decimals: k.dec, value: r.value,
    file: r.file || null, path: r.path || null, md: r.md || null, flags: r.flags || null, group: r.group || null, derived: r.derived || null });
  return text;
}
// a number that is not a claim (a step number, an axis tick, a date, a name): allowed on this slide, recorded as layout
function lab(text) {
  for (const t of tokens(text)) (allowed[SLIDE] ||= new Set()).add(t);
  NUMS.push({ slide: SLIDE, name: "layout", text: String(text), kind: "label" });
  return text;
}
function guard(text, where) {
  for (const t of tokens(text)) must(allowed[SLIDE] && allowed[SLIDE].has(t), `slide ${SLIDE}, ${where}: the number "${t}" in "${String(text).slice(0, 70)}" is registered`);
}

/* ------------------------------------------------------------------ data: every value, with its source */
const SC = "reports/models/scale.json", PL = "reports/models/pair_llm.json", PLMD = "reports/models/pair_llm.md", SP = "reports/models/pair_llm_speed.json";
const TH = "reports/models/tbo_hotels.json", RG = "reports/models/room_group.json", RE = "reports/models/room_evidence.json", RCH = "reports/models/room_choice.json";
const SV = "reports/models/serve.json", AI2 = "reports/models/ai_labels_second.json", AT = "reports/models/ablation_tbo.json", AH = "reports/models/ablation_hotels.json";
const AR = "reports/models/ablation_rooms.json", EDA = "reports/eda/tbo_staging.json", EDAMD = "reports/eda/tbo_staging.md", CNT = "submission/round2/data/tbo_room_counts.json";
const RES = "reports/round2_results.md", PRG = "docs/tbo_api.md";
const OPEN = "open data, phones and websites as truth, test map tiles";

// hotels of the world
src("rec", SC, ["records", "total"], "real open data (Overture + OpenStreetMap)");
src("rec_ov", SC, ["records", "overture"], "real open data");
src("rec_osm", SC, ["records", "osm"], "real open data");
src("countries", SC, ["records", "countries"], "real open data");
const R1 = "submission/round1/numbers.json";
src("r1_cities", R1, ["data", "cities"], "Round 1 scope: open data in 12 city boxes (scope, never accuracy)");
src("r1_listings", R1, ["data", "listings_total"], "Round 1 scope (scope, never accuracy)");
src("world_s", SC, ["speed", { records: 3876097, threads: 4 }, "total_s"], "Kaggle CPU machine, 4 threads, no GPU, first model alone");
src("world_gb", SC, ["speed", { records: 3876097, threads: 4 }, "rss_gb"], "same run");
src("world_pairs", SC, ["speed", { records: 3876097, threads: 4 }, "pairs"], "same run");
src("threads", SC, ["machine", "cpu_threads"], "Kaggle CPU machine");
src("hotels_out", SC, ["end_to_end", "canonical_hotels"], "output of the world run");
src("block_recall", SC, ["end_to_end", "blocking_recall"], "phones and websites as truth");
src("pairs_per_rec", SC, ["end_to_end", "pairs_per_record"], "world run");
for (const [n, r] of [["r100k", 100000], ["r300k", 300000], ["r1m", 1000000], ["r2m", 2000000]]) {
  src(n + "_n", SC, ["speed", { records: r, threads: 4 }, "records"], "real open data");
  src(n + "_s", SC, ["speed", { records: r, threads: 4 }, "total_s"], "Kaggle CPU machine, 4 threads");
}
src("sim1_n", SC, ["speed", { data: "3,876,097 real + 1 simulated suppliers" }, "records"], "real records + 1 simulated copy");
src("sim1_s", SC, ["speed", { data: "3,876,097 real + 1 simulated suppliers" }, "total_s"], "simulated supplier");
src("sim2_n", SC, ["speed", { data: "3,876,097 real + 2 simulated suppliers" }, "records"], "real records + 2 simulated copies");
src("sim2_s", SC, ["speed", { data: "3,876,097 real + 2 simulated suppliers" }, "total_s"], "simulated suppliers");
src("sim2_gb", SC, ["speed", { data: "3,876,097 real + 2 simulated suppliers" }, "rss_gb"], "simulated suppliers");
der("sim1_nx", "sim1_n / rec", "records, simulated against real"); der("sim1_x", "sim1_s / world_s", "time, simulated against real");
der("sim2_nx", "sim2_n / rec", "records, simulated against real"); der("sim2_x", "sim2_s / world_s", "time, simulated against real");
src("inc_n", SC, ["incremental", { new_records: 100000 }, "new_records"], "new records against the 3.88 M index");
src("inc_s", SC, ["incremental", { new_records: 100000 }, "seconds"], "against the 3.88 M index");
src("test_pairs", PL, ["pairs"], OPEN);
src("test_tiles", PL, ["tiles"], OPEN);
src("rc_today", PL, ["results", "today", "recall_at_threshold"], OPEN);
src("rc_cheap", PL, ["results", "cheap: fields and rivals", "recall_at_threshold"], OPEN);
src("rc_best", PL, ["results", "student_small, with cheap", "recall_at_threshold"], OPEN);
src("pr_best", PL, ["results", "student_small, with cheap", "precision_at_threshold"], OPEN);
src("rc_today_lo", PL, ["ranges", "today", "recall_at_threshold", 0], "95% bootstrap over whole map tiles");
src("rc_today_hi", PL, ["ranges", "today", "recall_at_threshold", 1], "95% bootstrap over whole map tiles");
src("rc_cheap_lo", PL, ["ranges", "cheap: fields and rivals", "recall_at_threshold", 0], "95% bootstrap over whole map tiles");
src("rc_cheap_hi", PL, ["ranges", "cheap: fields and rivals", "recall_at_threshold", 1], "95% bootstrap over whole map tiles");
src("rc_best_lo", PL, ["ranges", "student_small, with cheap", "recall_at_threshold", 0], "95% bootstrap over whole map tiles");
src("rc_best_hi", PL, ["ranges", "student_small, with cheap", "recall_at_threshold", 1], "95% bootstrap over whole map tiles");
src("gain_cheap", PL, ["against_today", "cheap: fields and rivals", "recall_at_threshold", "difference"], OPEN);
src("gain_cheap_lo", PL, ["against_today", "cheap: fields and rivals", "recall_at_threshold", "range_95", 0], OPEN);
src("gain_cheap_hi", PL, ["against_today", "cheap: fields and rivals", "recall_at_threshold", "range_95", 1], OPEN);
src("gain_lm", PL, ["against_cheap_control", "student_small, with cheap", "recall_at_threshold", "difference"], OPEN);
src("gain_lm_lo", PL, ["against_cheap_control", "student_small, with cheap", "recall_at_threshold", "range_95", 0], OPEN);
src("gain_lm_hi", PL, ["against_cheap_control", "student_small, with cheap", "recall_at_threshold", "range_95", 1], OPEN);
src("gain_all", PL, ["against_today", "student_small, with cheap", "recall_at_threshold", "difference"], OPEN);
src("gain_all_lo", PL, ["against_today", "student_small, with cheap", "recall_at_threshold", "range_95", 0], OPEN);
src("gain_all_hi", PL, ["against_today", "student_small, with cheap", "recall_at_threshold", "range_95", 1], OPEN);
src("rc_tokenset", SC, ["quality", "fuzzy token set, distance-damped", "at_95", "recall"], OPEN + ", same pairs");
src("rc_jw", SC, ["quality", "Jaro-Winkler, distance-damped", "at_95", "recall"], OPEN + ", same pairs");
src("rc_ratio", SC, ["quality", "fuzzy ratio, distance-damped", "at_95", "recall"], OPEN + ", same pairs");
src("rc_first", SC, ["quality", "ours", "at_95", "recall"], OPEN);
src("rc99_first", SC, ["quality", "ours", "at_99", "recall"], OPEN + ", 99% setting");
src("rc99_ratio", SC, ["quality", "fuzzy ratio, distance-damped", "at_99", "recall"], OPEN + ", same pairs, 99% setting");
src("rc99_jw", SC, ["quality", "Jaro-Winkler, distance-damped", "at_99", "recall"], OPEN + ", same pairs, 99% setting");
src("rc99_best", PL, ["results", "student_small, with cheap", "recall_where_curve_has_99"], OPEN + ", where precision reaches 99%");
must(Math.abs(REF.rc_first.value - REF.rc_today.value) < 1e-4, "the first model's recall is the same in scale.json and pair_llm.json (same test pairs)");
must(json(SC).labels.test === REF.test_pairs.value, "scale.json and pair_llm.json use the same test pairs");
mdv("band_share", PLMD, /reach the judge in the world run: ([\d.]+)%/, "world run's candidate pairs");
mdv("band_pairs", PLMD, /\(([\d,]+) of [\d,]+\)\./, "world run's candidate pairs");
der("band_share_f", "band_share / 100", "world run's candidate pairs");
src("lm_gpu", SP, ["small judge (mmBERT-small), laptop GPU", "pairs_per_second"], "laptop GPU (RTX 4050), measured three times");
src("lm_cpu", SP, ["small judge (mmBERT-small), laptop CPU", "pairs_per_second"], "laptop CPU");
mdv("usd_small", PLMD, /\| student_small \(jhu-clsp\/mmBERT-small\) \| [\d,]+ \| ([\d.]+) \|/, "one Kaggle T4, priced as a rented AWS g4dn.xlarge on demand");
mdv("usd_small_world", PLMD, /\| student_small \(jhu-clsp\/mmBERT-small\) \| [\d,]+ \| [\d.]+ \| ([\d.]+) \|/, "uncertain pairs of the world run, same price");
mdv("usd_bge", PLMD, /\| judge_bge \(BAAI\/bge-reranker-v2-m3\) \| [\d,]+ \| ([\d.]+) \|/, "same machine and price");
mdv("usd_4b", PLMD, /\| judge_4b \(Qwen\/Qwen3-Reranker-4B\) \| [\d,]+ \| ([\d.]+) \|/, "same machine and price");
mdv("usd_hour", PLMD, /\(\$([\d.]+) an hour for the whole machine/, "AWS g4dn.xlarge on demand, read 20 Dec 2026");
mdv("room_labels_ok", PLMD, /only ([\d,]+) of the [\d,]+ room labels in use/, "room labels in use");
mdv("room_labels", PLMD, /only [\d,]+ of the ([\d,]+) room labels in use/, "room labels in use");

// TBO's catalogue: counts only
src("dxb_codes", EDA, ["cities", "dubai", "hotel_list"], "TBO staging catalogue, Dubai");
src("dxb_listed", EDA, ["cities", "dubai", "details", "hotels_with_room_list"], "TBO staging catalogue, Dubai");
src("dxb_entries", EDA, ["cities", "dubai", "details", "room_entries_total"], "TBO staging catalogue, Dubai");
src("dxb_max", EDA, ["cities", "dubai", "details", "room_entries_per_hotel", "max"], "TBO staging catalogue, Dubai");
src("dxb_over500", EDA, ["cities", "dubai", "details", "hotels_over_500_room_entries"], "TBO staging catalogue, Dubai");
src("dxb_pairs", EDA, ["cities", "dubai", "pairs", "candidate_pairs"], "naive rule: under 150 m apart, name token-set ≥ 90");
const CNTJ = json(CNT).cities.dubai;
must(CNTJ.room_entries_total === REF.dxb_entries.value && CNTJ.hotels_with_room_list === REF.dxb_listed.value, "room counts agree with tbo_staging.json");
must(CNTJ.over_500_each.length === REF.dxb_over500.value && CNTJ.over_500_each[0] === REF.dxb_max.value, "hotels over 500 agree with tbo_staging.json");
const cls = n => CNTJ.classes.findIndex(c => c.entries_per_hotel === n);
for (const [k, n] of [["c500", "over 500"], ["c101", "101 to 500"], ["c11", "11 to 100"], ["c2", "2 to 10"], ["c1", "1"]]) {
  must(cls(n) >= 0, `class ${n} in ${CNT}`);
  src(k + "_h", CNT, ["cities", "dubai", "classes", cls(n), "hotels"], "TBO staging catalogue, Dubai");
  src(k + "_e", CNT, ["cities", "dubai", "classes", cls(n), "entries"], "TBO staging catalogue, Dubai");
}
der("small_h", "c11_h + c2_h + c1_h", "TBO staging catalogue, Dubai");
der("small_e", "c11_e + c2_e + c1_e", "TBO staging catalogue, Dubai");
der("share500", "c500_e / dxb_entries", "TBO staging catalogue, Dubai");
der("share101", "c101_e / dxb_entries", "TBO staging catalogue, Dubai");
der("share_small", "small_e / dxb_entries", "TBO staging catalogue, Dubai");
const QUOTE = /TBO's own guide: \*"([^"]+)"\*/.exec(rd(PRG));
must(QUOTE && /de-dupe/.test(QUOTE[1]), "TBO's de-dupe line quoted in docs/tbo_api.md");
mdv("refresh_days", PRG, /refreshed every (\d+) days/, "TBO's static-data guide, as noted in docs/tbo_api.md");

// TBO hotels
src("tbo_codes", TH, ["by_threshold", "at_99", "tbo_codes"], "TBO staging, Dubai and Delhi, codes with a map pin");
src("tbo_hotels", TH, ["by_threshold", "at_99", "canonical_hotels"], "output at the 99% setting");
src("tbo_extra", TH, ["by_threshold", "at_99", "codes_that_are_extra"], "output at the 99% setting");
src("extra_delhi", TH, ["by_threshold", "at_99", "by_city_extra", "delhi"], "output at the 99% setting");
src("extra_dubai", TH, ["by_threshold", "at_99", "by_city_extra", "dubai"], "output at the 99% setting");
src("listed_pairs", TH, ["second_look", "possible_pairs"], "second look on TBO's list: listed, not joined");
src("join_prec", SC, ["quality", "ours", "at_99", "precision"], OPEN);
src("st_model", AT, ["steps", "at_99", "model alone", "extra_codes"], "output, 99% setting");
src("st_addr", AT, ["steps", "at_99", "with the name and address rules", "extra_codes"], "output, 99% setting");
src("st_chain", AT, ["steps", "at_99", "with the chain rule too (in use)", "extra_codes"], "output, 99% setting");
src("st_equal", AT, ["exact name within 200 m, no model", "extra_codes"], "output, no model");
must(REF.st_chain.value === REF.tbo_extra.value, "ablation and tbo_hotels agree on the extra codes");
src("ai_h_right", AI2, ["one_per_maker", "decisions", "hotels joined", "right"], "3 AI judges, one per maker, blind to Canon; not people");
src("ai_c_right", AI2, ["one_per_maker", "decisions", "hotels joined by the chain rule", "right"], "3 AI judges, not people");
src("ai_h_wrong", AI2, ["one_per_maker", "decisions", "hotels joined", "wrong"], "3 AI judges, not people");
src("ai_c_wrong", AI2, ["one_per_maker", "decisions", "hotels joined by the chain rule", "wrong"], "3 AI judges, not people");
der("ai_hotels_right", "ai_h_right + ai_c_right", "3 AI judges, not people");
der("ai_hotels_seen", "ai_h_right + ai_c_right + ai_h_wrong + ai_c_wrong", "3 AI judges, not people");
src("ai_hotels_lo", AI2, ["one_per_maker", "all_hotels_joined", "interval_95", 0], "3 AI judges, not people");
src("ai_rooms", AI2, ["one_per_maker", "all_rooms_joined", "share_right"], "3 AI judges, not people; weighted to how often each kind of join occurs");
src("ai_rooms_lo", AI2, ["one_per_maker", "all_rooms_joined", "interval_95", 0], "3 AI judges, not people");
src("ai_rooms_hi", AI2, ["one_per_maker", "all_rooms_joined", "interval_95", 1], "3 AI judges, not people");
const DEC = ["one_per_maker", "decisions"];
src("ai_apart_right", AI2, [...DEC, "hotels kept apart, close", "right"], "3 AI judges, not people: close pairs Canon kept apart");
src("ai_apart_wrong", AI2, [...DEC, "hotels kept apart, close", "wrong"], "3 AI judges, not people: close pairs Canon kept apart");
der("ai_apart_seen", "ai_apart_right + ai_apart_wrong", "3 AI judges, not people");
src("ai_apart_pop", AI2, [...DEC, "hotels kept apart, close", "population"], "close pairs kept apart in TBO's list");
src("ai_rw_right", AI2, [...DEC, "joined, different wording", "right"], "3 AI judges, not people: rooms joined under different wording");
src("ai_rw_wrong", AI2, [...DEC, "joined, different wording", "wrong"], "3 AI judges, not people");
der("ai_rw_seen", "ai_rw_right + ai_rw_wrong", "3 AI judges, not people");
src("ai_rw_share", AI2, [...DEC, "joined, different wording", "share_right"], "3 AI judges, not people");
src("ai_rapart_right", AI2, [...DEC, "kept apart, close", "right"], "3 AI judges, not people: close room pairs kept apart");
src("ai_rapart_wrong", AI2, [...DEC, "kept apart, close", "wrong"], "3 AI judges, not people");
der("ai_rapart_seen", "ai_rapart_right + ai_rapart_wrong", "3 AI judges, not people");
src("ai_rapart_pop", AI2, [...DEC, "kept apart, close", "population"], "close room pairs kept apart");
must(Math.abs(REF.ai_rw_right.value / REF.ai_rw_seen.value - REF.ai_rw_share.value) < 1e-3, "different-wording share is right / (right + wrong)");

// rooms
src("ap_ours", RG, ["pairwise", "ours, rules and hotel context only", "average_precision"], "shared rare photos and stated sizes, held-out hotels");
src("ap_jw", RG, ["pairwise", "Jaro-Winkler", "average_precision"], "same pairs");
src("ap_ts", RG, ["pairwise", "fuzzy token set", "average_precision"], "same pairs");
src("ap_e5", RG, ["pairwise", "encoder e5-base, as downloaded", "average_precision"], "same pairs");
src("room_test_pairs", RG, ["pairs", "test"], "pairs in held-out hotels");
src("names_all", RE, ["distinct_names"], "TBO staging catalogue, Dubai and Delhi");
src("room_hotels", RE, ["hotels"], "TBO staging catalogue, Dubai and Delhi");
for (const k of ["facts", "photos", "sizes", "names_only", "two_sizes", "single"]) {
  src("n_" + k, RE, ["all", "names", k], "evidence rules of canon/verify.py");
  src("g_" + k, RE, ["all", "groups", k], "evidence rules of canon/verify.py");
}
src("n_notype", RE, ["names_without_a_stated_type"], "evidence rules of canon/verify.py");
src("split", RE, ["split_by_rule"], "evidence rules of canon/verify.py");
der("n_proved", "n_photos + n_sizes", "evidence rules");
der("g_proved", "g_photos + g_sizes", "evidence rules");
must(REF.n_facts.value + REF.n_proved.value + REF.n_names_only.value + REF.n_two_sizes.value + REF.n_single.value + REF.n_notype.value === REF.names_all.value,
  "the verdicts add up to all names");
src("ch_k", RCH, ["test_hotels", "rules", "contradicted"], "shared photos and stated sizes, test hotels");
src("ch_n", RCH, ["test_hotels", "rules", "checkable"], "shared photos and stated sizes, test hotels");
src("ch_share", RCH, ["test_hotels", "rules", "contradicted_share"], "test hotels");
src("ch_noise", RCH, ["test_hotels", "rules", "noise_share"], "names that say the same words but state two sizes");
// Wilson 95% interval, as reports/round2_results.md prints it ("4 to 14%")
der("ch_lo", "(ch_k / ch_n + 1.96 * 1.96 / (2 * ch_n) - 1.96 * sqrt(ch_k / ch_n * (1 - ch_k / ch_n) / ch_n + 1.96 * 1.96 / (4 * ch_n * ch_n))) / (1 + 1.96 * 1.96 / ch_n)", "Wilson 95% interval");
der("ch_hi", "(ch_k / ch_n + 1.96 * 1.96 / (2 * ch_n) + 1.96 * sqrt(ch_k / ch_n * (1 - ch_k / ch_n) / ch_n + 1.96 * 1.96 / (4 * ch_n * ch_n))) / (1 + 1.96 * 1.96 / ch_n)", "Wilson 95% interval");
{
  const m = /\| rules and hotel context \(in use\) \| [\d,]+ \| [\d,]+ \| [\d,]+ \| \d+ \| [\d.]+% \| (\d+) to (\d+)% \|/.exec(rd(RES));
  must(m && +m[1] === Math.round(100 * REF.ch_lo.value) && +m[2] === Math.round(100 * REF.ch_hi.value), "the Wilson interval matches round2_results.md");
}
src("abl_rooms_all", AR, ["hotels", "all rules (in use)", "contradicted_share_of_joins"], "3,068 cross-fitted hotels");
src("abl_rooms_none", AR, ["hotels", "no rule at all, model only", "contradicted_share_of_joins"], "3,068 cross-fitted hotels");
src("abl_rooms_facts", AR, ["pairs", "without features", "facts read from the name (type, class, bedrooms, beds, view, guests, features)", "average_precision"], "same as the pair test");
src("abl_rank", AH, ["without", "neighbourhood (rank_name, rank_geo, density)", "recall_at_95_change_points", 0], OPEN);
src("abl_names", AH, ["only", "names (letters and words)", "recall_at_95_change_points", 0], OPEN);
src("abl_logreg", AH, ["other models", "logistic regression, same features", "recall_at_95_change_points", 0], OPEN);
src("abl_random", AH, ["split at random instead of by map tile", "recall_at_95"], "random split, never quoted as a result");

// search time
src("srch_offers", SV, ["real_search", "offers"], "TBO staging, whole Dubai, one saved search");
src("srch_cards", SV, ["real_search", "cards"], "same search");
src("srch_blocks", SV, ["real_search", "room_blocks"], "same search");
src("srch_plans", SV, ["real_search", "rate_plans"], "same search");
src("srch_ms", SV, ["real_search", "p50_ms"], "one laptop core (i5-13420H), median of 300 runs");
src("srch_p99", SV, ["real_search", "p99_ms"], "same");
src("srch_first", SV, ["real_search_first_sight_ms"], "one laptop core, the first time: the rules read every new room name; median of 5 runs");
src("srch_sps", SV, ["real_search", "searches_per_second_per_core"], "one laptop core");
src("cpu_busy", SV, ["cpu_load_before"], "laptop load before the run");
for (const n of [5, 20, 70]) {
  src(`s${n}_offers`, SV, ["simulated", { suppliers: n }, "offers"], "suppliers beyond TBO simulated");
  src(`s${n}_ms`, SV, ["simulated", { suppliers: n }, "p50_ms"], "one laptop core; suppliers simulated");
  src(`s${n}_sup`, SV, ["simulated", { suppliers: n }, "suppliers"], "simulated suppliers");
}
src("typ_offers", SV, ["typical_2000_hotel_answers", "offers"], "simulated suppliers");
src("typ_hotels", SV, ["typical_2000_hotel_answers", "hotel_answers"], "simulated suppliers");
src("typ_sup", SV, ["typical_2000_hotel_answers", "suppliers"], "simulated suppliers");
src("typ_ms", SV, ["typical_2000_hotel_answers", "p50_ms"], "one laptop core; suppliers simulated");
src("land_nw", SV, ["where_live_offers_land", "dubai", "known room, new wording"], "TBO staging, one live Dubai search: offers whose room name the dictionary had not seen, landing in a known room");

// the invented room example (the demo app's own, grouped by the model in use)
const EX = json("submission/round2/data/example_rooms.json");
must(EX.invented === true && EX.rooms.length > 3, "the room example is the app's invented one");
src("ex_names", "submission/round2/data/example_rooms.json", ["names"], "the app's invented example");
der("ex_rooms", String(EX.rooms.length), "the app's invented example: rooms in example_rooms.json");

// the cover's map: the website's open Dubai records and Canon's hotel for each (tools/dubai_map.py); nothing from TBO
const DM = "submission/round2/data/dubai_map.json", IDS = "reports/models/stable_ids.json";
src("map_records", DM, ["records"], "Dubai's open lodging records on the website: Overture, OpenStreetMap, Wikidata, Wikivoyage");
src("map_multi", DM, ["hotels_with_several_records"], "Canon's hotels with more than one of those records, as published on the website");
src("map_multi_rec", DM, ["records_in_those_hotels"], "records in those hotels: orange on the map");
must(json(DM).records === json(IDS).records.total && json(DM).hotels === json(IDS).records.canon_hotels, "the map and the ID test use the same Dubai records and hotels");
must(fs.existsSync(path.join(R2, "figures", "dubai_records.png")), "the map exists (tools/dubai_map.py)");

// market work (docs/market.md): IDs that survive a rebuild, the shadow check, the business-impact file, the vendors' public claims
const XW = "reports/models/crosswalk.json", MI = "reports/models/market_impact.json", MK = "docs/market.md";
const R5 = ["scenarios", "refresh 5 %"], ORD = ["scenarios", "same records, another order"];
const SIMR = "real Dubai open records, a simulated 5 % refresh, 5 runs (scripts/train/stable_ids_churn.py)";
src("id_carried", IDS, [...R5, "carried over", "records_changed_share", "mean"], SIMR);
src("id_carried_lo", IDS, [...R5, "carried over", "records_changed_share", "min"], SIMR);
src("id_carried_hi", IDS, [...R5, "carried over", "records_changed_share", "max"], SIMR);
src("id_root", IDS, [...R5, "union-find root (today)", "records_changed_share", "mean"], SIMR + ": the label Canon wrote before");
src("id_small", IDS, [...R5, "smallest code", "records_changed_share", "mean"], SIMR + ": the smallest supplier code as the label");
src("id_carried_reuse", IDS, [...R5, "carried over", "old_ids_now_naming_another_hotel", "mean"], SIMR);
src("id_root_reuse", IDS, [...R5, "union-find root (today)", "old_ids_now_naming_another_hotel", "mean"], SIMR);
src("id_order_root", IDS, [...ORD, "union-find root (today)", "records_changed_share", "mean"], "real Dubai open records, read in another order");
src("id_order_carried", IDS, [...ORD, "carried over", "records_changed_share", "mean"], "real Dubai open records, read in another order");
src("id_world_s", IDS, ["world_size_timing", "carry_over_after_5pct_refresh_s"], "synthetic labels at world size, one Python process");
const VA = ["vendor_a_planted_errors"], SYN = "a synthetic vendor table with planted errors, on Canon's Dubai open-data hotels; no real vendor file read";
src("cw_rule_planted", XW, [...VA, "planted", "wrong_joins_a_canon_rule_forbids"], SYN);
src("cw_rule_split", XW, [...VA, "recovered", "wrong_joins_a_canon_rule_forbids_split_on_the_page"], SYN);
src("cw_free_planted", XW, [...VA, "planted", "wrong_joins_without_a_rule"], SYN);
src("cw_free_left", XW, [...VA, "recovered", "wrong_joins_without_a_rule_left_as_the_vendor_has_them"], SYN);
src("cw_miss_planted", XW, [...VA, "planted", "missed_joins"], SYN);
src("cw_miss_listed", XW, [...VA, "recovered", "missed_joins_listed_as_canon_joins_not_applied"], SYN);
src("cw_unmapped", XW, [...VA, "recovered", "unmapped_codes"], SYN);
src("cw_unmapped_placed", XW, [...VA, "recovered", "of_those_placed_with_those_codes"], SYN);
src("cw_b_not_applied", XW, ["vendor_b_same_name_within_200m", "served", "canon_joins_not_applied"], "a synthetic vendor that joins equal names within 200 m");
const FIG = k => ["figures", k, "value"];
src("lines_cut", MI, FIG("search_offers_to_rate_plan_lines"), "TBO staging, whole Dubai, one saved search");
must(Math.abs(REF.lines_cut.value - (1 - REF.srch_plans.value / REF.srch_offers.value)) < 1e-9, "market_impact.json agrees with serve.json on the fold");
for (const n of [5, 20, 70]) src(`cards_cut_${n}`, MI, FIG(`simulated_${n}_suppliers_cards_removed`), "suppliers beyond TBO simulated on TBO's own hotels and room names");
src("dup_cards", MI, FIG("search_duplicate_cards_removed"), "TBO's one merged stream");
src("usd_rebuild", MI, FIG("world_rebuild_first_model_usd"), "133.8 s on 4 CPU threads, priced as an AWS r6i.xlarge on demand, read 21 Dec 2026");
src("usd_second", MI, FIG("world_second_look_usd"), "one T4, priced as an AWS g4dn.xlarge on demand, read 20 Dec 2026");
src("cpu_hours", MI, FIG("world_second_look_hours_laptop_cpu"), "measured pairs per second on a laptop CPU × the world run's uncertain pairs");
src("cpu_share", MI, FIG("world_second_look_laptop_cpu_share_of_a_cycle"), "of one 15-day refresh");
src("cycles", MI, FIG("refresh_cycles_per_year"), "365 days ÷ TBO's 15-day refresh");
src("usd_year", MI, FIG("full_rebuild_compute_usd_per_year"), "estimate: people, storage and transfer not included");
src("usd_msearch", MI, FIG("search_merge_usd_per_million_searches"), "estimate from the measured searches per second per core");
src("usd_list", MI, FIG("vendor_list_price_hotel_and_room_mapping_usd_per_year"), "a vendor's list price, not TBO's; not a saving");
must(Math.abs(REF.cycles.value * (REF.usd_rebuild.value + REF.usd_second.value) - REF.usd_year.value) < 1e-9, "the yearly compute is cycles × (rebuild + second look)");
must(Math.abs(REF.cycles.value - 365 / REF.refresh_days.value) < 1e-9, "cycles a year follow TBO's refresh");
mdv("v_acc", MK, /"runs at ([\d.]+)% mapping accuracy"/, "Vervotech's product hub [V1], opened 24 Dec 2026; the test set is not described");
mdv("g_acc", MK, /\| Accuracy \| GIATA "claims to have ([\d.]+) percent mapping accuracy"/, "GIATA's claim as an industry overview of March 2023 gives it [G2]; the test set is not described");
mdv("v_sup", MK, /; (\d+)\+ suppliers; models/, "Vervotech's product hub [V1]");
mdv("g_codes", MK, /properties and (\d+) million booking codes/, "GIATA's size as an industry overview of March 2023 gives it [G2]");
mdv("v_hotel_usd", MK, /lists hotel mapping at \$(\d+) a month/, "Vervotech's pricing hub [V15]: list price");
mdv("v_room_usd", MK, /and room mapping at \$(\d+) a month \[V15\]/, "Vervotech's pricing hub [V15]: list price");
must(12 * (REF.v_hotel_usd.value + REF.v_room_usd.value) === REF.usd_list.value, "the list price a year is 12 × (hotel plan + room plan)");

/* ------------------------------------------------------------------ look */
// white ground, near-black ink in three steps, one signal orange (FF4F00 for marks, C03A00 for text: 5.6 : 1 on white)
const C = { paper: "FFFFFF", ink: "141414", ink2: "4F4F4F", ink3: "8C8C8C", hair: "E3E3E3", hair2: "BDBDBD", wash: "F0F0F0", signal: "FF4F00", signalText: "C03A00" };
const F = SUB ? { head: "Arial", body: "Arial", mono: "Courier New" } : { head: "Franklin Gothic Medium", body: "Franklin Gothic Book", mono: "Consolas" };
const MIN_PT = 10.5;
const ARIAL_W = (() => {
  const w = {}, set = (chars, v) => { for (const ch of chars) w[ch] = v; };
  set("ijl", 222); set("|", 260); set(" !,./:;I[\\]ft", 278); set("'", 191); set("-()`r", 333); set("{}", 334); set("\"", 355); set("*", 389);
  set("^", 469); set("Jcksvxyz", 500); set("#$0123456789?_Labdeghnopqu", 556); set("+<=>~×−", 584); set("FTZ", 611);
  set("&ABEKPSVXY", 667); set("CDHNRUw", 722); set("GOQ", 778); set("Mm", 833); set("%", 889); set("W", 944); set("@", 1015);
  set("·", 278); set("‘’", 222); set("“”", 333); set("–", 556); set("≥≤", 549); set("—→↔…", 1000); set("é", 556);
  return w;
})();
const MONO_W = pt => pt * 0.6 / 72;
// Arial widths, 8 % to spare: Libre Franklin SemiBold, the PDF's stand-in for Franklin Gothic Medium, runs 6.4 % wider than Arial
const tw = (text, pt) => [...String(text)].reduce((a, ch) => a + (ARIAL_W[ch] || 600), 0) / 1000 * pt / 72 * 1.08;
const mw = (text, pt) => String(text).length * MONO_W(pt);
function nlines(text, w, pt, mono = false) {
  let total = 0;
  for (const para of String(text).split("\n")) {
    const W = mono ? (t => mw(t, pt)) : (t => tw(t, pt)), sp = W(" ");
    let lines = 1, cur = 0;
    for (const word of para.split(/\s+/).filter(Boolean)) {
      const ww = W(word);
      if (cur > 0 && cur + sp + ww > w) { lines++; cur = ww; } else cur += (cur ? sp : 0) + ww;
    }
    total += lines;
  }
  return total;
}
const LH = pt => pt * 1.14 / 72;
const plain = runs => Array.isArray(runs) ? runs.map(r => r.text + (r.options && r.options.breakLine ? "\n" : "")).join("") : String(runs);

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5 in
pres.theme = { headFontFace: F.head, bodyFontFace: F.body };
pres.title = "Canon: one card per hotel, one block per room, one line per rate plan";
pres.author = "Team Hent-AI";
pres.subject = "VoyageHack 4.0, Multi-Supplier Optimization, Round 2 prototype";
const S = pres.shapes;
const L = 0.5, R = 12.83, TOP = 1.62, BOT = 6.84, HEAD_PT = 26;

pres.defineSlideMaster({
  title: "CANON2_COVER", background: { color: C.paper },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.6, y: 1.05, w: 6.4, h: 1.3, fontFace: F.head, fontSize: 80, color: C.ink, align: "left", valign: "top", margin: 0 }, text: "" } }],
});
pres.defineSlideMaster({
  title: "CANON2_CONTENT", background: { color: C.paper },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: L, y: 0.26, w: R - L, h: 0.86, fontFace: F.head, fontSize: HEAD_PT, color: C.ink, align: "left", valign: "bottom", margin: 0 }, text: "" } }],
});

/* ------------------------------------------------------------------ drawing helpers */
function T(s, text, o) {
  guard(plain(text), o.objectName || "text");
  const pt = Math.min(o.fontSize || 11, ...(Array.isArray(text) ? text.map(r => (r.options && r.options.fontSize) || o.fontSize || 11) : []));
  must(pt >= MIN_PT, `slide ${SLIDE}: text at ${pt} pt is not below ${MIN_PT} pt ("${plain(text).slice(0, 40)}")`);
  return s.addText(text, { isTextBox: true, margin: 0, fontFace: F.body, fontSize: 11, color: C.ink, valign: "top", ...o });
}
// one line that never wraps; its width is checked at the substitute widths
function T1(s, text, o) {
  const t = plain(text), pt = o.fontSize || 11, mono = o.fontFace === F.mono;
  must((mono ? mw(t, pt) : tw(t, pt)) <= o.w + 0.005, `slide ${SLIDE}: one-line "${t.slice(0, 60)}" fits in ${o.w.toFixed(2)} in (needs ${(mono ? mw(t, pt) : tw(t, pt)).toFixed(2)})`);
  return T(s, text, { wrap: false, ...o });
}
// a wrapped paragraph: measured, boxed to its lines, stopped if it needs more than max lines; returns its bottom
function P(s, text, x, y, w, pt, o = {}) {
  const { max = 12, mono = false, ...rest } = o;
  const n = nlines(plain(text), w, pt, mono);
  must(n <= max, `slide ${SLIDE}: "${plain(text).slice(0, 60)}" fits in ${max} line(s) at ${w.toFixed(2)} in (needs ${n})`);
  const h = n * LH(pt) + 0.04;
  T(s, text, { x, y, w, h, fontSize: pt, ...rest });
  return y + h;
}
const run = (text, o = {}) => ({ text, options: o });
// a section head: sentence case, the heading face at 12 pt, on a hairline drawn by the caller (no capitals, no letter-spacing)
const capLabel = (s, text, x, y, w, o = {}) => T1(s, text, { x, y: y - 0.02, w, h: 0.22, fontFace: F.head, fontSize: 12, color: C.ink, valign: "middle", ...o });
const hline = (s, x1, x2, y, o = {}, name) => s.addShape(S.LINE, { x: x1, y, w: x2 - x1, h: 0, line: { color: C.hair2, width: 0.75, ...o }, objectName: name });
function seg(s, x1, y1, x2, y2, ln, name) {
  s.addShape(S.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipH: x2 < x1, flipV: y2 < y1, line: ln, objectName: name });
}
const arrow = (s, x1, y1, x2, y2, name = "Arrow") => seg(s, x1, y1, x2, y2, { color: C.ink, width: 1, endArrowType: "triangle" }, name);
const rect = (s, x, y, w, h, fill, line = null, name) => s.addShape(S.RECTANGLE, { x, y, w, h, fill: fill ? { color: fill } : { type: "none" },
  line: line ? { color: line, width: 0.75 } : { color: fill || C.paper, width: 0 }, objectName: name });
// diagonal strokes inside a box: the "simulated" form, drawn, so every viewer shows it
function hatch(s, x, y, w, h, step = 0.07, width = 0.75) {
  for (let t = step; t < w + h - 1e-6; t += step) {
    const xa = x + Math.max(0, t - h), ya = y + Math.min(t, h), xb = x + Math.min(t, w), yb = y + Math.max(0, t - w);
    seg(s, xa, ya, xb, yb, { color: C.ink, width }, "Hatch");
  }
}
function glyph(s, x, y, status, sz = 0.15, name) {
  must(["measured", "simulated", "designed"].includes(status), `status ${status}`);
  s.addShape(S.RECTANGLE, { x, y, w: sz, h: sz, fill: { color: status === "measured" ? C.ink : C.paper }, line: { color: C.ink, width: 0.75 }, objectName: name || `Status: ${status}` });
  if (status === "simulated") { const k = sz / 2;
    seg(s, x, y + k, x + k, y, { color: C.ink, width: 0.75 }, "Hatch"); seg(s, x, y + sz, x + sz, y, { color: C.ink, width: 0.75 }, "Hatch"); seg(s, x + k, y + sz, x + sz, y + k, { color: C.ink, width: 0.75 }, "Hatch"); }
}
const dot = (s, cx, cy, r = 0.055, color = C.ink, name) => s.addShape(S.OVAL, { x: cx - r, y: cy - r, w: 2 * r, h: 2 * r, fill: { color }, line: { color, width: 0.5 }, objectName: name });
const STATUS = [{ status: "measured", text: "measured on real data" }, { status: "simulated", text: "simulated" }, { status: "designed", text: "designed, not built" }];
const legendW = parts => parts.reduce((a, p) => a + 0.22 + tw(p.text, 10.5) + 0.04 + 0.18, -0.18);
function legend(s, x, y, parts = STATUS) {
  let cx = x;
  for (const p of parts) {
    glyph(s, cx, y - 0.075, p.status, 0.15, `Legend: ${p.status}`); cx += 0.22;
    const w = tw(p.text, 10.5) + 0.04;
    T1(s, p.text, { x: cx, y: y - 0.1, w, h: 0.2, fontSize: 10.5, color: C.ink2, valign: "middle" }); cx += w + 0.18;
  }
  return cx - 0.18;
}
// title, one-line dek, footer with the sources and the one legend
function content(title, dek, foot, n) {
  SLIDE = n;
  const s = pres.addSlide({ masterName: "CANON2_CONTENT" });
  // a headline of two lines is broken by hand where the sense breaks ("\n"), so no line ends on one orphaned word
  const lines = title.split("\n");
  must(lines.length <= 2 && lines.every(t => nlines(t, R - L, HEAD_PT) === 1), `slide ${n}: the headline is one line, or two broken by hand, each fitting on its own`);
  guard(title, "headline");
  s.addText(lines.length === 1 ? title : lines.map((t, i) => run(t, { breakLine: i < lines.length - 1 })), { placeholder: "title" });
  if (dek) T1(s, dek, { x: L, y: 1.18, w: R - L, h: 0.26, fontSize: 12.5, color: C.ink2, objectName: "Dek" });
  hline(s, L, R, 6.94, { color: C.hair }, "Footer rule");
  T1(s, lab(`${n} / 10`), { x: L, y: 7.02, w: 0.55, h: 0.22, fontFace: F.head, fontSize: 10.5, color: C.ink2, valign: "middle" });
  const lw = legendW(STATUS), lx = R - lw;
  T1(s, foot, { x: L + 0.6, y: 7.02, w: lx - L - 0.6 - 0.25, h: 0.22, fontSize: 10.5, color: C.ink2, valign: "middle", objectName: "Sources" });
  legend(s, lx, 7.13);
  return s;
}
const href = u => (/^https?:\/\//.test(u) ? u : `https://${u}`);

/* ================================================================== 1. cover */
SLIDE = 1;
{
  const s = pres.addSlide({ masterName: "CANON2_COVER" });
  // right: Dubai's open lodging records, the website's own data (tools/dubai_map.py); the picture runs off the top, right and bottom edges
  const MX = 6.88, MW = 13.333 - MX;
  s.addImage({ path: path.join(R2, "figures", "dubai_records.png"), x: MX, y: 0, w: MW, h: 7.5,
    altText: "Map of Dubai's coast, The World islands and the Palm, with every open lodging record as a dot; the records that Canon joins with another record into one hotel are orange." });
  // its caption sits in the open sea at the map's top left
  const CX = MX + 0.3, CWD = 3.0;
  let cy = P(s, "Dubai's open lodging records", CX, 0.5, CWD, 12, { max: 1, fontFace: F.head });
  cy = P(s, [run("Orange: ", { fontFace: F.head, color: C.signalText }), run(`the ${show("map_multi_rec", "int")} of ${show("map_records", "int")} records that Canon joins into ${show("map_multi", "int")} hotels.`)],
    CX, cy + 0.03, CWD, 10.5, { max: 2 });
  cy = P(s, "Overture Maps, © OpenStreetMap contributors (ODbL), Wikidata, Wikivoyage (CC BY-SA).", CX, cy + 0.05, CWD, 10.5, { max: 3, color: C.ink2 });
  must(cy < 1.85, `the map's caption stays in the open sea, above The World islands (${cy.toFixed(2)})`);

  // left: the name, the promise, the proof, who and where
  const X = 0.6, W = MX - X - 0.45;
  T1(s, lab("VoyageHack 4.0  ·  Multi-Supplier Optimization  ·  Round 2 prototype"), { x: X, y: 0.5, w: W, h: 0.25, fontSize: 11.5, color: C.ink2 });
  s.addText("Canon", { placeholder: "title" });
  const claim = ["One card per hotel.", "One block per room.", "One line per rate plan,", "across every supplier."];
  claim.forEach((t, i) => T1(s, t, { x: X, y: 2.5 + i * 0.47, w: W, h: 0.42, fontFace: F.head, fontSize: 24, color: C.ink }));
  let y = P(s, `${show("rec", "m1")} million real lodging records from ${show("countries", "int")} countries, matched in ${show("world_s", "int")} s on ${show("threads", "int")} CPU threads, no GPU.`,
    X, 4.55, W, 15, { max: 2, fontFace: F.head });
  y = P(s, "Overture and OpenStreetMap records standing in for supplier lists. First model alone, at its strictest setting.", X, y + 0.06, W, 11, { max: 2, color: C.ink2 });
  T1(s, TEAM, { x: X, y: 5.78, w: W, h: 0.3, fontSize: 13, fontFace: F.head, color: C.ink, objectName: "Team line" });
  must(y < 5.72, `the proof ends above the team line (${y.toFixed(2)})`);
  const rows = [["Code", LINK, href(LINK), true], ["Website", SITE, href(SITE), true], ["Live demo", `${SITE}/demo`, href(`${SITE}/demo/`), true]];
  rows.forEach(([h, t, u, isLink], i) => {
    const ry = 6.2 + i * 0.28;
    T1(s, h, { x: X, y: ry, w: 0.85, h: 0.24, fontFace: F.head, fontSize: 11.5, color: C.ink2 });
    T1(s, [run(t, isLink ? { hyperlink: { url: u, tooltip: `Open: ${h}` }, color: C.signalText } : { color: C.ink })], { x: X + 0.9, y: ry, w: W - 0.9, h: 0.24, fontSize: 11.5 });
  });
  s.addNotes(
    `Canon is our Round 2 prototype for the hotel part of the Multi-Supplier Optimization statement. It turns every supplier's hotel codes and room names into one card per hotel, ` +
    `one block per room and one line per rate plan, and keeps the evidence for every merge. ` +
    `The proof line is the open-data run: ${note("rec", "int")} real records (${note("rec_ov", "int")} Overture and ${note("rec_osm", "int")} OpenStreetMap) from ${note("countries", "int")} countries, ` +
    `matched in ${note("world_s", "d1")} s on ${note("threads", "int")} CPU threads with ${note("world_gb", "d1")} GB of memory, into ${note("hotels_out", "int")} hotels. ` +
    `Qualifier: this run is the first model alone at its strictest setting; the second look was not run on the world. ` +
    `The map is open data only, the same records the website shows: ${note("map_records", "int")} lodging records of Dubai from Overture, OpenStreetMap, Wikidata and Wikivoyage. ` +
    `Canon joins ${note("map_multi_rec", "int")} of them into ${note("map_multi", "int")} hotels that have more than one record, drawn in orange; the rest stand alone. Nothing on it comes from TBO. ` +
    `TBO's own data appears in this deck as counts only. The live demo is the app on open data: it runs in any browser, with real hotels and invented suppliers, rooms and prices. The video shows the app on TBO's catalogue. The website tells the same story with open data.`
  );
}

/* ================================================================== 2. the problem */
{
  SLIDE = 2; // set before the arguments are read, so their numbers register on this slide
  const s = content("Duplicates already sit inside TBO's own catalogue,\nwhere a wrong match costs a refund",
    `TBO's Hotel API guide: “${QUOTE[1]}”`,
    "Counts: reports/eda/tbo_staging.json. Quote: apidoc.tektravels.com. Statement: ps/", 2);
  const LX = 0.5, LR = 8.2, RX = 8.75;
  lab("500 101 100");
  capLabel(s, "Rooms in TBO's Dubai catalogue", LX, TOP, 5);
  hline(s, LX, LR, TOP + 0.24);
  P(s, [run(`${show("dxb_entries", "int")} room entries over ${show("dxb_listed", "int")} hotels. `, { fontFace: F.head }),
    run(`The ${show("dxb_over500", "int")} longest lists are drawn one hotel each, as wide as the list; the other hotels are grouped.`, { color: C.ink2 })],
  LX, TOP + 0.32, LR - LX, 11, { max: 2 });

  const SY = TOP + 1.42, SH = 0.52, scale = (LR - LX) / REF.dxb_entries.value;
  let x = LX;
  for (const n of CNTJ.over_500_each) { const w = n * scale; rect(s, x, SY, w, SH, C.ink, null, "Hotel over 500 entries"); x += w; }
  const x500 = x;
  for (let k = 1; k < CNTJ.over_500_each.length; k++) { /* hairline gaps between the hotels drawn one by one */ }
  let xx = LX;
  for (const n of CNTJ.over_500_each.slice(0, -1)) { xx += n * scale; seg(s, xx, SY, xx, SY + SH, { color: C.paper, width: 0.5 }, "Gap"); }
  const w101 = REF.c101_e.value * scale; rect(s, x, SY, w101, SH, C.ink2, null, "Hotels with 101 to 500 entries"); x += w101;
  const x101 = x, wsm = REF.small_e.value * scale; rect(s, x, SY, wsm, SH, C.hair2, null, "Hotels with 100 or fewer"); x += wsm;
  must(Math.abs(x - LR) < 1e-6, "the strip spans the column");
  // brackets and labels above the strip
  const bracket = (x1, x2, y) => { seg(s, x1, y, x2, y, { color: C.ink, width: 0.75 }); seg(s, x1, y, x1, y + 0.07, { color: C.ink, width: 0.75 }); seg(s, x2, y, x2, y + 0.07, { color: C.ink, width: 0.75 }); };
  bracket(LX, x500 - 0.02, SY - 0.12);
  bracket(x500 + 0.02, x101 - 0.02, SY - 0.12);
  T1(s, [run(`${show("c500_h", "int")} hotels list over 500 each: `, { fontFace: F.head }), run(show("share500", "pct1") + " of all entries")],
    { x: LX, y: SY - 0.42, w: x500 - LX, h: 0.24, fontSize: 11, valign: "bottom" });
  T1(s, [run(`${show("c101_h", "int")} hotels, 101 to 500: `, { fontFace: F.head }), run(show("share101", "pct1"))],
    { x: x500 + 0.02, y: SY - 0.42, w: x101 - x500 - 0.04, h: 0.24, fontSize: 11, valign: "bottom" });
  // below: the longest list, and the small hotels
  const first = CNTJ.over_500_each[0] * scale;
  seg(s, LX + first / 2, SY + SH, LX + first / 2, SY + SH + 0.2, { color: C.ink, width: 0.75 }, "Leader: longest list");
  T1(s, [run("The longest list: ", { color: C.ink2 }), run(`${show("dxb_max", "int")} room entries for one hotel`, { fontFace: F.head })], { x: LX, y: SY + SH + 0.22, w: 4.2, h: 0.24, fontSize: 11 });
  T1(s, [run(`${show("small_h", "int")} hotels with 100 or fewer: `, { color: C.ink2 }), run(show("share_small", "pct1"), { fontFace: F.head })],
    { x: LR - 3.6, y: SY + SH + 0.22, w: 3.6, h: 0.24, fontSize: 11, align: "right" });
  seg(s, x101 + wsm / 2, SY + SH, x101 + wsm / 2, SY + SH + 0.2, { color: C.ink, width: 0.75 }, "Leader: small hotels");
  let y = P(s, "No hotel has that many kinds of room: grouping these names is where the work is.", LX, SY + SH + 0.62, LR - LX, 12.5, { fontFace: F.head, max: 1 });

  // hotels
  y += 0.25;
  capLabel(s, "Hotel codes in the same catalogue", LX, y, 5);
  hline(s, LX, LR, y + 0.24);
  y = P(s, [run(`${show("dxb_codes", "int")} Dubai codes; `, { fontFace: F.head }), run(`${show("dxb_pairs", "int")} pairs of them lie under ${lab("150")} m apart with nearly the same name: `, { fontFace: F.head }),
    run("the pool a matcher has to judge. Not every pair is one hotel: a hotel and its serviced apartments are two products.", { color: C.ink2 })], LX, y + 0.33, LR - LX, 11, { max: 2 });
  // cost of a mistake
  y += 0.25;
  capLabel(s, "What a mistake costs", LX, y, 5);
  hline(s, LX, LR, y + 0.24);
  const rows = [["Missed join", "the same room is shown twice: one line too many on the page."], ["Wrong join", "a guest is booked into another hotel or room: a dispute or a refund."]];
  rows.forEach(([a, b], i) => {
    T1(s, a, { x: LX, y: y + 0.34 + i * 0.27, w: 1.3, h: 0.24, fontFace: F.head, fontSize: 11, color: i ? C.signalText : C.ink });
    T1(s, b, { x: LX + 1.35, y: y + 0.34 + i * 0.27, w: LR - LX - 1.35, h: 0.24, fontSize: 11, color: C.ink });
  });
  must(y + 0.34 + 2 * 0.27 < BOT, "slide 2 left column inside the content area");

  // the statement, mapped to Round 2
  capLabel(s, "The statement's hotel part, in Round 2", RX, TOP, R - RX);
  hline(s, RX, R, TOP + 0.24);
  const ST = [
    ["measured", "“Identify and consolidate duplicate hotel listings across suppliers”", "Built: slides 4 and 8."],
    ["measured", "“Map equivalent room types”", "Built: slides 5 and 6."],
    ["simulated", "“Accurate comparison of bookable options based on price, availability, cancellation policies …”",
      "Built: one line per meals and cancellation. Suppliers beyond TBO's one merged stream are simulated."],
    ["designed", "“… payment terms, and supplier reliability”", "Designed, not built: offers are sorted by price."],
    ["designed", "Content, images, ranking, sightseeing", "Left out of Round 2, to do one feature well."],
  ];
  lab("4 8 5 6 2");
  let sy = TOP + 0.42;
  const TX = RX + 0.27, TW = R - TX;
  for (const [st, q, a] of ST) {
    glyph(s, RX, sy + 0.035, st, 0.15);
    sy = P(s, q, TX, sy, TW, 11, { max: 3, color: C.ink, fontFace: F.head });
    sy = P(s, a, TX, sy + 0.02, TW, 10.5, { max: 3, color: C.ink2 }) + 0.2;
  }
  must(sy < BOT, `slide 2 statement column inside the content area (${sy.toFixed(2)})`);
  s.addNotes(
    `Every search goes to every supplier, TBO's guide makes de-duplication mandatory for certification, and a wrong join turns into a refund. ` +
    `Left, TBO's own staging catalogue for Dubai, as counts only: ${note("dxb_entries", "int")} room entries over ${note("dxb_listed", "int")} hotels. The ${note("c500_h", "int")} hotels with more than 500 entries hold ${note("share500", "pct1")} of them, ` +
    `and one hotel lists ${note("dxb_max", "int")}. No hotel has that many kinds of room (reports/eda/tbo_staging.md: "far more room types than any hotel has"). ` +
    `Hotel codes: ${note("dxb_codes", "int")} Dubai codes; a naive rule (under 150 m apart, name token-set at least 90) finds ${note("dxb_pairs", "int")} candidate pairs. Not all are duplicates: a hotel and its residences or serviced apartments are different products, which is why a matcher has to judge them. ` +
    `Right, the statement's hotel sentences mapped to what Round 2 built. Round 2 does one feature, matching hotels and rooms: sightseeing, ranking and content enrichment are left out, and payment terms and supplier reliability are designed, not built. ` +
    `TBO's staging search returns one merged stream and never names a supplier, so every multi-supplier figure uses simulated suppliers, marked hatched.`
  );
}

/* ================================================================== 3. architecture */
{
  SLIDE = 3; // set before the arguments are read, so their numbers register on this slide
  const s = content("All the heavy work happens offline, so a search only looks things up",
    `TBO's guide refreshes static content every ${show("refresh_days", "int")} days. Every model runs on it ahead of time; a search only reads two tables.`,
    "Sources: docs/architecture.md; reports/models: scale, pair_llm_speed, serve.json", 3);
  capLabel(s, "Offline: whenever static content changes", L, TOP, 6);
  hline(s, L, R, TOP + 0.24);
  lab("1 21 Apache-2.0");
  const G = 0.24, n = 6, CW = (R - L - (n - 1) * G) / n;
  const steps = [
    ["Candidates", "Neighbours within 1 km on a map grid, the nearest and most alike by name; equal rare names further off.",
      `${show("block_recall", "pct1")} of true pairs kept, ${show("pairs_per_rec", "d1")} pairs per record`, "Grid blocking, nearest neighbours"],
    ["Score", "21 numbers per pair; each word weighed by how rare it is nearby. Never shown phones or websites.",
      `${show("rec", "m2")} M records in ${show("world_s", "int")} s on ${show("threads", "int")} CPU threads`, "LightGBM (MIT)"],
    ["Second look", `The uncertain ${show("band_share", "d1")}% of pairs only: address, brand, kind of place, rivals, then a small language model.`,
      `${show("lm_gpu", "int")} pairs a second on a laptop GPU`, "mmBERT-small (MIT), taught by Qwen3-Reranker-4B (Apache-2.0)"],
    ["Group hotels", "Strongest join first; no group may stretch across the map. Vetoes and address rules on top.",
      `${show("rec", "m2")} M records → ${show("hotels_out", "m2")} M hotels`, "Union-find with constraints"],
    ["Rooms", "Offer text split off; rules read type, class, bedrooms, beds and view; a tree model joins wordings.",
      `${show("names_all", "int")} names in ${show("room_hotels", "int")} TBO hotels`, "Rules + LightGBM (MIT)"],
    ["Evidence", "Shared photos and stated sizes give every room group a verdict; a fixed rule splits what they contradict.",
      "Every group carries its verdict", "Fixed rules; nobody reviews"],
  ];
  const y0 = TOP + 0.4;
  // three rows on one grid: what it does, what was measured, what it rests on
  const rowH = k => Math.max(...steps.map(st => nlines(st[k], CW, 10.5))) * LH(10.5) + 0.04;
  const yD = y0 + 0.32, yM = yD + rowH(1) + 0.06, yT = yM + rowH(2) + 0.04;
  let bottom = 0;
  steps.forEach(([h, d, m, t], i) => {
    const x = L + i * (CW + G);
    glyph(s, x, y0 + 0.04, "measured", 0.15);
    T1(s, [run(`${lab(String(i + 1))}  `, { color: C.ink2 }), run(h)], { x: x + 0.22, y: y0, w: CW - 0.22, h: 0.24, fontFace: F.head, fontSize: 13 });
    if (i < n - 1) arrow(s, x + CW + 0.02, y0 + 0.12, x + CW + G - 0.06, y0 + 0.12);
    P(s, d, x, yD, CW, 10.5, { max: 5 });
    P(s, m, x, yM, CW, 10.5, { max: 2, fontFace: F.head });
    bottom = Math.max(bottom, P(s, t, x, yT, CW, 10.5, { max: 4, color: C.ink2 }));
  });
  // the two tables
  const TY = bottom + 0.1, TH2 = 0.52;
  s.addShape(S.RECTANGLE, { x: L, y: TY, w: R - L, h: TH2, fill: { type: "none" }, line: { color: C.ink, width: 1.25 }, objectName: "The two tables" });
  T1(s, "The two tables", { x: L + 0.15, y: TY + 0.14, w: 2.2, h: 0.24, fontFace: F.head, fontSize: 13 });
  T1(s, "supplier hotel code  →  Canon hotel", { x: L + 2.6, y: TY + 0.03, w: 4.2, h: 0.23, fontSize: 11.5 });
  T1(s, "(hotel, supplier room name)  →  room and version, with its evidence", { x: L + 2.6, y: TY + 0.27, w: 6, h: 0.23, fontSize: 11.5 });
  T1(s, "written once per refresh", { x: R - 2.4, y: TY + 0.15, w: 2.25, h: 0.23, fontSize: 10.5, color: C.ink2, align: "right" });
  // the boundary
  const BY = TY + TH2 + 0.2;
  hline(s, L, R, BY, { color: C.ink, width: 1, dashType: "dash" }, "Boundary");
  const btxt = "No model and no network call below this line";
  T1(s, btxt, { x: R - tw(btxt, 10.5) - 0.2, y: BY - 0.12, w: tw(btxt, 10.5) + 0.2, h: 0.24, fontFace: F.head, fontSize: 10.5, color: C.ink, fill: { color: C.paper }, align: "center", valign: "middle" });
  capLabel(s, "Online: every search", L, BY + 0.1, 3);
  // online
  const on = [
    ["simulated", "Suppliers answer", "TBO's search returns one merged stream; other suppliers are simulated in the demo."],
    ["measured", "Look up", "Each code and room name in the two tables; rules read a new name at once."],
    ["measured", "Group", "One card per hotel, one block per room, one line per meals and cancellation."],
    ["measured", "Sort", "By price, cheapest line first, inside each room block."],
  ];
  const n2 = 4, CW2 = (R - L - (n2 - 1) * G) / n2, oy = BY + 0.38;
  let ob = 0;
  on.forEach(([st, h, d], i) => {
    const x = L + i * (CW2 + G);
    glyph(s, x, oy + 0.04, st, 0.15);
    T1(s, h, { x: x + 0.22, y: oy, w: CW2 - 0.22, h: 0.24, fontFace: F.head, fontSize: 13 });
    if (i < n2 - 1) arrow(s, x + CW2 + 0.02, oy + 0.12, x + CW2 + G - 0.06, oy + 0.12);
    ob = Math.max(ob, P(s, d, x, oy + 0.3, CW2, 10.5, { max: 3 }));
  });
  arrow(s, L + CW2 + G + 0.6, TY + TH2, L + CW2 + G + 0.6, oy - 0.03, "Tables feed the look-up");
  const m = [run("TBO's Dubai answer: ", { fontFace: F.head }),
    run(`${show("srch_offers", "int")} offers → ${show("srch_cards", "int")} hotel cards, ${show("srch_blocks", "int")} room blocks, ${show("srch_plans", "int")} rate plans in `),
    run(`${show("srch_ms", "d1")} ms on one laptop core`, { fontFace: F.head, color: C.signalText }), run(", names known, supplier wait excluded.", { color: C.ink2 })];
  const mb = P(s, m, L, ob + 0.08, R - L, 11.5, { max: 1 });
  must(mb < BOT, `slide 3 inside the content area (${mb.toFixed(2)})`);
  s.addNotes(
    `Think offline, look up online. Hotel lists and room names are static content: TBO's guide says to download and refresh them every ${note("refresh_days", "int")} days. So every model runs on them ahead of time and writes two tables; a search only looks codes and room names up. ` +
    `Offline, hotels: candidates from a map grid keep ${note("block_recall", "pct1")} of the true pairs at ${note("pairs_per_rec", "d1")} pairs per record; 21 features with locally weighted rare words go into LightGBM; ` +
    `the uncertain ${note("band_share", "d1")}% of pairs get a second look (simple checks plus mmBERT-small, which reads ${note("lm_gpu", "int")} pairs a second on a laptop GPU and ${note("lm_cpu", "int")} on its CPU); ` +
    `then union-find joins strongest pairs first, with a limit on how far a group may spread and the vetoes on top. The world run, ${note("rec", "int")} records, took ${note("world_s", "d1")} s on ${note("threads", "int")} CPU threads, first model alone. ` +
    `Rooms: the parser splits offer text from the room, reads type, class, bedrooms, beds and view, repairs misspellings; a small tree model joins different wordings; evidence from shared photos and stated sizes checks every group. ` +
    `Online: TBO's whole Dubai answer, ${note("srch_offers", "int")} offers, becomes ${note("srch_cards", "int")} cards, ${note("srch_blocks", "int")} room blocks and ${note("srch_plans", "int")} rate-plan lines in ${note("srch_ms", "d1")} ms median, ${note("srch_p99", "d1")} ms for the slowest 1%, on one laptop core. Waiting for suppliers is not included. ` +
    `Credit: grid blocking, gradient-boosted trees, union-find, cross-encoders and distillation are established techniques; ours is the system, its evaluation and the engineering. ` +
    `What is prepared ahead is a mapping of static content; search results are never stored.`
  );
}

/* ================================================================== 4. hotel accuracy */
{
  SLIDE = 4; // set before the arguments are read, so their numbers register on this slide
  const s = content(`Canon finds ${show("rc_best", "pct0")} of true hotel matches at ${show("pr_best", "pct0")} precision,\non map tiles it never saw`,
    `Open data stands in for two suppliers: ${show("test_pairs", "int")} labelled pairs of Overture and OpenStreetMap records, in ${show("test_tiles", "int")} map tiles no model saw.`,
    "Sources: reports/models/scale.json, pair_llm.json; rules fixed first: pair_llm_protocol.md", 4);
  const LX = 0.5, LR = 8.35;
  capLabel(s, "Share of true pairs found, at 95% precision", LX, TOP, 6);
  lab("95");
  hline(s, LX, LR, TOP + 0.24);
  const X0 = 3.45, X1 = 6.8, lo = 50, hi = 100, X = v => X0 + (v - lo) / (hi - lo) * (X1 - X0);
  const rows = [
    { lab: "Fuzzy ratio", v: "rc_ratio", c: C.ink3 },
    { lab: "Jaro-Winkler", v: "rc_jw", c: C.ink3 },
    { lab: "Fuzzy token set", v: "rc_tokenset", c: C.ink3 },
    { gap: true },
    { lab: "Canon's first model", v: "rc_today", c: C.ink, r: ["rc_today_lo", "rc_today_hi"] },
    { lab: "+ simple checks", v: "rc_cheap", c: C.ink, r: ["rc_cheap_lo", "rc_cheap_hi"] },
    { lab: "+ our small language model", v: "rc_best", c: C.signal, r: ["rc_best_lo", "rc_best_hi"] },
  ];
  const y0 = TOP + 0.78, pitch = 0.5;
  const ys = []; let yy = y0;
  rows.forEach(r => { if (r.gap) { yy += 0.22; return; } ys.push(yy); r.y = yy; yy += pitch; });
  const yEnd = yy - pitch;
  for (const g of [50, 60, 70, 80, 90, 100]) {
    seg(s, X(g), y0 - 0.2, X(g), yEnd + 0.2, { color: C.hair, width: 0.5 }, `Grid ${g}`);
    T1(s, lab(g === 100 ? "100%" : String(g)), { x: X(g) - 0.3, y: yEnd + 0.24, w: 0.6, h: 0.2, fontSize: 10.5, color: C.ink2, align: "center" });
  }
  T1(s, "Text methods, damped by distance", { x: LX, y: y0 - 0.36, w: 3, h: 0.2, fontSize: 10.5, color: C.ink2 });
  T1(s, "Canon, step by step", { x: LX, y: rows[4].y - 0.36, w: 3, h: 0.2, fontSize: 10.5, color: C.ink2 });
  for (const r of rows) {
    if (r.gap) continue;
    const v = 100 * REF[r.v].value, strong = r.c !== C.ink3;
    T1(s, r.lab, { x: LX, y: r.y - 0.12, w: X0 - LX - 0.55, h: 0.24, fontSize: 11.5, fontFace: strong ? F.head : F.body, color: strong ? C.ink : C.ink2, valign: "middle" });
    seg(s, X(lo), r.y, X(v), r.y, { color: strong ? C.ink3 : C.hair2, width: 0.75 }, "Track");
    if (r.r) seg(s, X(100 * REF[r.r[0]].value), r.y, X(100 * REF[r.r[1]].value), r.y, { color: r.c === C.signal ? C.signal : C.ink, width: 3 }, "Range");
    dot(s, X(v), r.y, 0.075, r.c, `${r.lab}: dot`);
    T1(s, show(r.v, "pct1"), { x: X(v) + 0.13, y: r.y - 0.12, w: 0.62, h: 0.24, fontSize: 11.5, fontFace: F.head, color: r.c === C.signal ? C.signalText : strong ? C.ink : C.ink2, valign: "middle" });
  }
  // what each step adds, beside the plot
  const GX = X1 + 0.55;
  const gains = [[rows[4].y, rows[5].y, "gain_cheap", "gain_cheap_lo", "gain_cheap_hi", "pts1", "pt1"], [rows[5].y, rows[6].y, "gain_lm", "gain_lm_lo", "gain_lm_hi", "pts2", "pt2"]];
  for (const [a, b, g, glo, ghi, k, kk] of gains) {
    seg(s, GX - 0.12, a + 0.04, GX - 0.12, b - 0.04, { color: C.ink, width: 0.75, endArrowType: "triangle" }, "Step");
    T1(s, `${show(g, k)} points`, { x: GX - 0.02, y: (a + b) / 2 - 0.2, w: LR - GX + 0.02, h: 0.2, fontSize: 10.5, fontFace: F.head });
    T1(s, `${show(glo, kk)} to ${show(ghi, kk)}`, { x: GX - 0.02, y: (a + b) / 2 + 0.0, w: LR - GX + 0.02, h: 0.2, fontSize: 10.5, color: C.ink2 });
  }
  let y = yEnd + 0.62;
  y = P(s, [run("Truth: ", { fontFace: F.head }), run("a phone number or website that ties one Overture record to exactly one OpenStreetMap record. No model reads them. The truth has errors, so precision is a lower estimate. "),
    run("Thick lines: 95% range, bootstrapped over whole map tiles.", { color: C.ink2 })], LX, y, LR - LX, 10.5, { max: 4 });
  y = P(s, [run(`At the stricter ${lab("99")}% setting, `, { fontFace: F.head }),
    run(`used to join TBO's list: first model ${show("rc99_first", "pct1")}, fuzzy ratio ${show("rc99_ratio", "pct1")}, second look ${show("rc99_best", "pct1")}.`)],
    LX, y + 0.04, LR - LX, 10.5, { max: 2 });
  must(y < BOT, `slide 4 plot inside the content area (${y.toFixed(2)})`);

  // how a pair is decided
  const RX = 8.85;
  capLabel(s, "How one pair is decided", RX, TOP, R - RX);
  hline(s, RX, R, TOP + 0.24);
  const STEPS = [
    ["Find candidates. ", `Neighbours within 1 km on a map grid, plus equal rare names further away: ${show("block_recall", "pct1")} of true pairs kept.`],
    ["Score. ", "21 numbers: distance, shared letters and words, numbers that differ, postcode; each word counts by how rare it is nearby."],
    [`Second look, for the uncertain ${show("band_share", "d1")}%. `, "Simple checks on address, brand, kind of place and rival candidates; then mmBERT-small, taught by our fine-tuned Qwen3-Reranker-4B."],
  ];
  lab("1 2 3 21");
  let ry = TOP + 0.4;
  STEPS.forEach(([h, d], i) => {
    T1(s, String(i + 1), { x: RX, y: ry, w: 0.2, h: 0.22, fontFace: F.head, fontSize: 12, color: C.signalText });
    ry = P(s, [run(h, { fontFace: F.head }), run(d)], RX + 0.27, ry, R - RX - 0.27, 11, { max: 5 }) + 0.14;
  });
  ry += 0.08;
  capLabel(s, "Never joined, whatever the score", RX, ry, R - RX);
  hline(s, RX, R, ry + 0.24);
  lab("5 6");
  ry = P(s, "Two flats in one tower · “Block 5” and “Block 6” · a hotel and its Residences · a record called only “Hotel” · another flat, tower or house number.",
    RX, ry + 0.34, R - RX, 11, { max: 5 });
  ry += 0.14;
  capLabel(s, "What each part is worth", RX, ry, R - RX);
  hline(s, RX, R, ry + 0.24);
  ry = P(s, "Recall at 95% precision, in points, one part taken away:", RX, ry + 0.32, R - RX, 10.5, { max: 1, color: C.ink2 }) + 0.04;
  const ABL = [["Without the neighbourhood (rank, density)", "abl_rank"], ["Logistic regression, not LightGBM", "abl_logreg"], ["Names only, no distance", "abl_names"]];
  for (const [t, k] of ABL) {
    T1(s, t, { x: RX, y: ry, w: R - RX - 0.75, h: 0.22, fontSize: 11 });
    T1(s, show(k, "chg1"), { x: R - 0.7, y: ry, w: 0.7, h: 0.22, fontSize: 11, fontFace: F.head, align: "right" });
    ry += 0.26;
  }
  must(ry < BOT, `slide 4 right column inside the content area (${ry.toFixed(2)})`);
  s.addNotes(
    `The truth is phones and websites that tie one Overture record to exactly one OpenStreetMap record; no model ever reads them. The ${note("test_pairs", "int")} test pairs lie in ${note("test_tiles", "int")} map tiles never used for training or tuning, and the test's rules were written before it was opened (pair_llm_protocol.md). ` +
    `At 95% precision: fuzzy ratio ${note("rc_ratio", "pct1")}, Jaro-Winkler ${note("rc_jw", "pct1")}, fuzzy token set ${note("rc_tokenset", "pct1")}, all damped by distance on the same pairs. Canon's first model ${note("rc_first", "pct1")}. ` +
    `The second look lifts it to ${note("rc_best", "pct1")}: ${note("gain_all", "pts1")} points (${note("gain_all_lo", "pt1")} to ${note("gain_all_hi", "pt1")}). Most of that gain is the simple checks (${note("gain_cheap", "pts1")}); the language model adds ${note("gain_lm", "pts2")} points on top (${note("gain_lm_lo", "pt2")} to ${note("gain_lm_hi", "pt2")}): small, but above zero. ` +
    `What each part is worth (ablations, run after the decisions, nothing chosen from them): without the neighbourhood features, recall at 95% falls ${note("abl_rank", "abs1")} points; names alone lose ${note("abl_names", "abs1")}; logistic regression on the same features loses ${note("abl_logreg", "abs1")}. ` +
    `Why map tiles: a random split would have shown ${note("abl_random", "pct1")}, because neighbouring hotels leak between training and test; every result here uses the harder split. ` +
    `At 99% precision no method is ahead: almost all remaining "errors" share the same words in both names, which is label noise; so we quote 95%, and show the 99% bar beside it: there the first model finds ${note("rc99_first", "pct1")}, fuzzy ratio ${note("rc99_ratio", "pct1")}, Jaro-Winkler ${note("rc99_jw", "pct1")}, the second look ${note("rc99_best", "pct1")}. TBO's list and the world run are joined at that bar: a wrong join costs a refund, a missed one shows a hotel twice. ` +
    `The truth covers records that publish a phone or a website, which leans towards better-documented hotels; sparse records may match less well. The vetoes are rules on top of the model; they never join a flat, different numbers, or a hotel and its Residences.`
  );
}

/* ================================================================== 5. rooms */
{
  SLIDE = 5; // set before the arguments are read, so their numbers register on this slide
  const s = content("Thousands of supplier names become a hotel's real rooms,\nwith bed and view always shown",
    "One invented hotel, the demo app's own example: names as suppliers write them on the left, Canon's grouping on the right.",
    "Sources: data/example_rooms.json (the app's grouping); reports/models/room_group.json", 5);
  const pick = ["Executive Suite", "Standard Room", "Superior Room"];
  const fams = pick.map(t => { const f = EX.rooms.find(r => r.room === t); must(f, `example room "${t}"`); return f; });
  const RATE = /(\s*-\s*BB\s*-\s*NRF|\s*W\/ BREAKFAST|\s+with(out)? breakfast|\s*\(Refundable\))/i;
  const planText = p => { const [m, c] = p; const ms = /not stated/i.test(m) ? null : m, cs = /not stated/i.test(c) ? null : c.toLowerCase();
    return ms || cs ? [ms || "meals not stated", cs || "cancellation not stated"].join(" · ") : "terms not in the name"; };
  const RAWX = L, NODEX = 4.62, FAMX = 4.82, VERX = 7.05, PLANX = 9.45, RP = 11;
  capLabel(s, "As suppliers send it (invented hotel)", RAWX, TOP, 3.9);
  capLabel(s, "Room", FAMX, TOP, 2);
  capLabel(s, "Bed and view", VERX, TOP, 2.2);
  capLabel(s, "Rate plan: meals · cancellation", PLANX, TOP, R - PLANX);
  hline(s, L, R, TOP + 0.24);
  let y = TOP + 0.42;
  const pitch = 0.245;
  fams.forEach((f, fi) => {
    if (fi) { hline(s, L, R, y - 0.08, { color: C.hair }); y += 0.08; }
    const famY = y;
    T1(s, f.room, { x: FAMX, y: famY - 0.13, w: VERX - FAMX - 0.1, h: 0.26, fontFace: F.head, fontSize: 13.5, valign: "middle" });
    for (const v of f.versions) {
      const rows = v.names.map((k, i) => y + i * pitch);
      const vy = (rows[0] + rows[rows.length - 1]) / 2;
      const seen = new Set();
      v.names.forEach((k, i) => {
        lab(k.name); // an example string from the app, not a claim
        const cy = rows[i], m = RATE.exec(k.name), stated = planText(k.plan) !== "terms not in the name";
        must(!!m === stated, `rate words of "${k.name}" agree with the plan Canon read`);
        const parts = m ? [run(k.name.slice(0, m.index), { color: C.ink2 }), run(m[0], { color: C.signalText })] : [run(k.name, { color: C.ink2 })];
        const w = mw(k.name, RP);
        must(RAWX + w < NODEX - 0.3, `"${k.name}" clears its link`);
        T1(s, parts, { x: RAWX, y: cy - 0.12, w: w + 0.05, h: 0.24, fontFace: F.mono, fontSize: RP, valign: "middle" });
        seg(s, RAWX + w + 0.08, cy, NODEX - 0.05, vy, { color: C.ink, width: 1 }, `Same room: ${k.name}`);
        const pl = planText(k.plan);
        if (!seen.has(pl)) {
          seen.add(pl);
          T1(s, pl.charAt(0).toUpperCase() + pl.slice(1), { x: PLANX, y: cy - 0.12, w: R - PLANX, h: 0.24, fontSize: 11, color: pl === "terms not in the name" ? C.ink2 : C.signalText, fontFace: pl === "terms not in the name" ? F.body : F.head, valign: "middle" });
        }
      });
      dot(s, NODEX, vy, 0.055, C.ink, `Version: ${v.version}`);
      T1(s, v.version.charAt(0).toUpperCase() + v.version.slice(1), { x: VERX, y: vy - 0.12, w: PLANX - VERX - 0.1, h: 0.24, fontSize: 11.5, valign: "middle" });
      y = rows[rows.length - 1] + pitch;
    }
    y += 0.03;
  });
  const shown = fams.reduce((a, f) => a + f.versions.reduce((b, v) => b + v.names.length, 0), 0);
  der("ex_shown", String(shown), "names shown on the slide");
  y = P(s, [run(`Shown: ${show("ex_shown", "int")} of the example's ${show("ex_names", "int")} names, which become ${show("ex_rooms", "int")} rooms. `, { fontFace: F.head }),
    run("A name that says no room type (“Room”, “Run of House”) stays its own block, under the supplier's words: never guessed.", { color: C.ink2 })], L, y + 0.02, R - L, 10.5, { max: 2 });
  // pair accuracy strip
  const AY = y + 0.12;
  capLabel(s, `Pair accuracy, average precision: ${show("room_test_pairs", "int")} pairs in held-out hotels`, L, AY, 7);
  hline(s, L, R, AY + 0.24);
  const AX0 = 4.3, AX1 = 12.55, alo = 0.4, ahi = 0.9, AXv = v => AX0 + (v - alo) / (ahi - alo) * (AX1 - AX0), ay = AY + 0.62;
  seg(s, AX0, ay, AX1, ay, { color: C.hair2, width: 0.75 }, "Axis");
  for (const g of [0.4, 0.5, 0.6, 0.7, 0.8, 0.9]) { seg(s, AXv(g), ay - 0.05, AXv(g), ay + 0.05, { color: C.hair2, width: 0.75 }); }
  for (const g of [0.4, 0.9]) T1(s, lab(g.toFixed(1)), { x: AXv(g) - 0.25, y: ay + 0.1, w: 0.5, h: 0.2, fontSize: 10.5, color: C.ink2, align: "center" });
  P(s, [run("Truth: ", { fontFace: F.head }), run("shared rare photos and stated sizes, never shown to the model.")], L, AY + 0.38, AX0 - L - 0.3, 10.5, { max: 3, color: C.ink2 });
  const AP = [["ap_e5", "e5-base, as downloaded", C.ink3, -1], ["ap_ts", "fuzzy token set", C.ink3, 1], ["ap_jw", "Jaro-Winkler", C.ink3, -1], ["ap_ours", "Canon, in use", C.signal, -1]];
  for (const [k, t, c, side] of AP) {
    const x = AXv(REF[k].value);
    dot(s, x, ay, 0.07, c, t);
    const label = [run(t + " ", { color: c === C.signal ? C.signalText : C.ink2 }), run(show(k, "d3"), { fontFace: F.head, color: c === C.signal ? C.signalText : C.ink })];
    const lw = tw(plain(label), 10.5) + 0.05;
    T1(s, label, { x: x - lw / 2, y: side < 0 ? ay - 0.33 : ay + 0.1, w: lw, h: 0.22, fontSize: 10.5, align: "center", valign: "middle" });
  }
  must(ay + 0.34 < BOT, `slide 5 inside the content area (${(ay + 0.34).toFixed(2)})`);
  s.addNotes(
    `This hotel and its names are invented; they are the demo app's own example on the "Try your own names" tab, grouped by the room model in use. TBO's real room names are never shown on a slide. ` +
    `Canon first splits the offer text off a name (breakfast, non-refundable), then rules read the room type, class, bedrooms, beds and view, with abbreviations and misspellings repaired: STNDRD and STD are standard, SUPERIER is superior. ` +
    `The result is a hierarchy: the room (one block on the page), its version (bed and view, always shown, or "not stated"), and one line per meals and cancellation. ` +
    `A small tree model joins names that word the same room differently, but never different types, different numbers of bedrooms, or names where only one says triple, terrace or private pool. A name that does not say which room it is stays alone. ` +
    `Pair accuracy on ${note("room_test_pairs", "int")} pairs in held-out hotels, average precision: Canon ${note("ap_ours", "d3")}, Jaro-Winkler ${note("ap_jw", "d3")}, fuzzy token set ${note("ap_ts", "d3")}, a multilingual encoder as downloaded ${note("ap_e5", "d3")}. ` +
    `Without the facts read from the name, the model falls to ${note("abl_rooms_facts", "d3")}: the reading is what carries it. Weighing words by rarity and repairing misspellings show no measurable effect in the ablations, so no accuracy is claimed for misspellings. ` +
    `A known miss: "2BR Suite, Sea View" is not read as two bedrooms, so it stays apart from "Two Bedroom Suite": a missed join shows a room twice, which is the cheap mistake.`
  );
}

/* ================================================================== 6. evidence */
{
  SLIDE = 6; // set before the arguments are read, so their numbers register on this slide
  const s = content("Every room group gets a verdict from fixed rules,\nso no merge waits for a reviewer",
    "Photos and stated sizes are never shown to the room model, so they can check it. A fixed rule acts on every verdict.",
    "Sources: reports/models/room_evidence.json, room_choice.json, ai_labels_second.json", 6);
  const TX0 = 3.6, TX1 = 6.6, TWD = TX1 - TX0, RUX = 7.45;
  capLabel(s, `TBO's room names, Dubai and Delhi: ${show("names_all", "int")} names in ${show("room_hotels", "int")} hotels`, L, TOP, 7.5);
  capLabel(s, "What the fixed rule does", RUX, TOP, 4);
  hline(s, L, R, TOP + 0.24);
  T1(s, "Verdict, names and groups", { x: L, y: TOP + 0.32, w: 2.8, h: 0.2, fontSize: 10.5, color: C.ink2 });
  T1(s, "Share of all names", { x: TX0, y: TOP + 0.32, w: 2.8, h: 0.2, fontSize: 10.5, color: C.ink2 });
  const V = [
    ["facts", "Same facts in every name", "g_facts", "One block: every name states the same type, class, beds and view."],
    ["proved", "Proved by shared photos or sizes", "g_proved", "One block, proved."],
    ["names_only", "Different wording, nothing to check", "g_names_only", "One block only if the model is sure enough; how sure is a setting."],
    ["two_sizes", "Same words, two clearly different sizes", "g_two_sizes", "One block that shows the range of sizes: no name tells which is meant."],
    ["single", "One name only", null, "Its own block."],
    ["notype", "No room type in the name", null, "Its own block, under the supplier's words. Never guessed."],
  ];
  const total = REF.names_all.value;
  let cum = 0, y = TOP + 0.58;
  const pitch = 0.47;
  for (const [k, t, g, rule] of V) {
    const n = REF["n_" + k].value;
    T1(s, t, { x: L, y, w: TX0 - L - 0.15, h: 0.22, fontFace: F.head, fontSize: 11 });
    T1(s, g ? `${show("n_" + k, "int")} names · ${show(g, "int")} groups` : `${show("n_" + k, "int")} names`, { x: L, y: y + 0.22, w: TX0 - L - 0.15, h: 0.2, fontSize: 10.5, color: C.ink2 });
    rect(s, TX0, y + 0.08, TWD, 0.26, C.wash, null, "Track: all names");
    const x = TX0 + cum / total * TWD, w = Math.max(0.03, n / total * TWD);
    rect(s, x, y + 0.08, w, 0.26, C.ink, null, `Share: ${t}`);
    const pctText = `${(100 * n / total).toFixed(1)}%`;
    der("p_" + k, `n_${k} / names_all`, "share of all names");
    const pt = show("p_" + k, "pct1");
    must(pt === pctText, "share text");
    T1(s, pt, { x: TX1 + 0.1, y: y + 0.1, w: RUX - TX1 - 0.2, h: 0.22, fontSize: 10.5, fontFace: F.head, color: C.ink, valign: "middle" });
    P(s, rule, RUX, y, R - RUX, 11, { max: 2 });
    cum += n;
    y += pitch;
  }
  must(cum === total, "the bars add up to all names");
  // split by the rule
  T1(s, [run("Contradicted by photos or sizes: ", { fontFace: F.head }), run(`${show("split", "int")} groups in the catalogue, split in two by the rule.`)], { x: L, y: y + 0.02, w: 8, h: 0.24, fontSize: 11 });
  y += 0.42;
  // independent checks
  capLabel(s, "Checked from outside, on decisions the model never saw", L, y, 8);
  hline(s, L, R, y + 0.24);
  const CW = (R - L - 2 * 0.35) / 3, cy = y + 0.36;
  const checks = [
    [`${show("ch_share", "pct1")} of room merges contradicted`, `${show("ch_k", "int")} of ${show("ch_n", "int")} checkable merges in test hotels (${show("ch_lo", "pct0n")} to ${show("ch_hi", "pct0")}), against a noise floor of ${show("ch_noise", "pct1")}: names that say the same words but state two sizes.`],
    [`${show("ai_hotels_right", "int")} of ${show("ai_hotels_seen", "int")} hotel joins judged right`, `in TBO's list (${show("ai_hotels_lo", "pct1n")} to 100%), by three AI judges, one per maker, blind to Canon's decisions. Kept apart: ${show("ai_apart_wrong", "int")} of ${show("ai_apart_seen", "int")} sampled close pairs judged one hotel. AI judges, not people.`],
    [`${show("ai_rooms", "pct1")} of room joins judged right`, `by the same AI judges (${show("ai_rooms_lo", "pct0n")} to ${show("ai_rooms_hi", "pct0")}), weighted to how often each kind of join occurs; ${show("ai_rw_share", "pct0")} where the names are worded differently (${show("ai_rw_right", "int")} of ${show("ai_rw_seen", "int")}).`],
  ];
  lab("100");
  let cb = 0;
  checks.forEach(([h, d], i) => {
    const x = L + i * (CW + 0.35);
    glyph(s, x, cy + 0.04, "measured", 0.15);
    const yb = P(s, h, x + 0.24, cy, CW - 0.24, 12, { max: 2, fontFace: F.head });
    cb = Math.max(cb, P(s, d, x + 0.24, yb + 0.02, CW - 0.24, 10.5, { max: 5, color: C.ink2 }));
  });
  must(cb < BOT, `slide 6 inside the content area (${cb.toFixed(2)})`);
  s.addNotes(
    `Nobody can review millions of mappings by hand, so every one is validated automatically. The room model reads names only; it is never shown photos or stated sizes, so those can check it. ` +
    `Every group gets a verdict, and a fixed rule acts on it (canon/verify.py): same facts in every name, ${note("g_facts", "int")} groups; proved by shared rare photos or equal sizes, ${note("g_proved", "int")}; different wording with nothing to check, ${note("g_names_only", "int")}, joined only if the model is sure enough; ` +
    `same words but two clearly different sizes, ${note("g_two_sizes", "int")}, shown as one block with the range of sizes; and ${note("split", "int")} groups that the evidence contradicted were split in two. Nothing waits for a person. ` +
    `Checks from outside: on test hotels, ${note("ch_k", "int")} of ${note("ch_n", "int")} checkable merges are contradicted by photos or sizes, ${note("ch_share", "pct1")}, which is no more than the ${note("ch_noise", "pct1")} noise floor of names that say exactly the same words. ` +
    `Without the rules, the contradicted share of joins would rise from ${note("abl_rooms_all", "pct1")} to ${note("abl_rooms_none", "pct1")} (3,068 hotels grouped by models that never saw them). ` +
    `In TBO's list, three AI judges, one per maker, blind to Canon's decisions, judged ${note("ai_hotels_right", "int")} of ${note("ai_hotels_seen", "int")} sampled hotel joins right, and ${note("ai_rooms", "pct1")} of room joins as they occur. These are AI judges, never people. ` +
    `Rooms did not change by more than chance between the two judged sets. Where TBO's data went: training and builds ran on the laptop; two files of 400 pairs went to outside AI models for this blind check. ` +
    `The other side, from the same judges: of ${note("ai_apart_seen", "int")} sampled close hotel pairs Canon kept apart, ${note("ai_apart_wrong", "int")} are judged one hotel (${note("ai_apart_pop", "int")} such pairs in the list); of ${note("ai_rapart_seen", "int")} close room pairs kept apart, ${note("ai_rapart_wrong", "int")} are judged one room (${note("ai_rapart_pop", "int")} such pairs). ` +
    `Joins of differently worded room names are judged right ${note("ai_rw_share", "pct1")} of the time (${note("ai_rw_right", "int")} of ${note("ai_rw_seen", "int")}). Canon leans towards showing a hotel or a room twice, the cheaper mistake. ` +
    `"Evidence" in the strict sense: only ${note("p_proved", "pct1")} of names are proved by shared photos or sizes; most groups are settled because every name states the same facts, and the rest carry the model's confidence.`
  );
}

/* ================================================================== 7. scale */
{
  SLIDE = 7; // set before the arguments are read, so their numbers register on this slide
  const s = content(`It runs at TBO's scale on ordinary CPUs:\nmillions of hotels offline, ${show("srch_ms", "d1")} ms for TBO's Dubai answer`,
    `Offline: one process, ${show("threads", "int")} CPU threads, no GPU. Online: one laptop core, ${show("cpu_busy", "int")}% busy before the run. Waiting for suppliers is not included.`,
    "Sources: reports/models/scale.json, serve.json. Simulated suppliers copy real hotels.", 7);
  // a scatter of shapes: axes, grid, points (solid = real, hatched = simulated), direct labels
  function chart(x0, y0, w, h, xmax, ymax, xticks, yticks, xfmt, yfmt, xlab, ylab) {
    const X = v => x0 + v / xmax * w, Y = v => y0 + h - v / ymax * h;
    for (const t of yticks) { seg(s, x0, Y(t), x0 + w, Y(t), { color: C.hair, width: 0.5 }, "Grid"); T1(s, lab(yfmt(t)), { x: x0 - 0.75, y: Y(t) - 0.1, w: 0.68, h: 0.2, fontSize: 10.5, color: C.ink2, align: "right", valign: "middle" }); }
    for (const t of xticks) { seg(s, X(t), y0 + h, X(t), y0 + h + 0.05, { color: C.ink, width: 0.75 }); T1(s, lab(xfmt(t)), { x: X(t) - 0.4, y: y0 + h + 0.08, w: 0.8, h: 0.2, fontSize: 10.5, color: C.ink2, align: "center" }); }
    seg(s, x0, y0 + h, x0 + w, y0 + h, { color: C.ink, width: 0.75 }, "Axis");
    T1(s, xlab, { x: x0 + w - tw(xlab, 10.5) - 0.04, y: y0 + h + 0.3, w: tw(xlab, 10.5) + 0.04, h: 0.2, fontSize: 10.5, color: C.ink2, align: "right" });
    T1(s, ylab, { x: x0 - 0.75, y: y0 - 0.32, w: tw(ylab, 10.5) + 0.04, h: 0.2, fontSize: 10.5, color: C.ink2 });
    return { X, Y };
  }
  const pt = (x, y, sim, name) => { if (sim) glyph(s, x - 0.08, y - 0.08, "simulated", 0.16, name); else dot(s, x, y, 0.065, C.ink, name); };
  // left: offline
  const LX = 0.5, LW = 5.9;
  capLabel(s, "Offline: lodging records matched", LX, TOP, LW);
  hline(s, LX, LX + LW, TOP + 0.24);
  const ax = chart(LX + 0.85, TOP + 0.75, LW - 1.0, 3.25, 12e6, 1000, [0, 4e6, 8e6, 12e6], [0, 250, 500, 750, 1000], v => v ? `${v / 1e6} M` : "0", v => v.toLocaleString("en-US"), "records", "seconds");
  const real = ["r100k", "r300k", "r1m", "r2m"].map(k => [REF[k + "_n"].value, REF[k + "_s"].value]).concat([[REF.rec.value, REF.world_s.value]]);
  for (let i = 1; i < real.length; i++) seg(s, ax.X(real[i - 1][0]), ax.Y(real[i - 1][1]), ax.X(real[i][0]), ax.Y(real[i][1]), { color: C.ink, width: 1.25 }, "Real runs");
  seg(s, ax.X(REF.rec.value), ax.Y(REF.world_s.value), ax.X(REF.sim1_n.value), ax.Y(REF.sim1_s.value), { color: C.ink, width: 1, dashType: "dash" }, "With simulated suppliers");
  seg(s, ax.X(REF.sim1_n.value), ax.Y(REF.sim1_s.value), ax.X(REF.sim2_n.value), ax.Y(REF.sim2_s.value), { color: C.ink, width: 1, dashType: "dash" }, "With simulated suppliers");
  real.forEach(([n, t], i) => pt(ax.X(n), ax.Y(t), false, `Real run ${i + 1}`));
  pt(ax.X(REF.sim1_n.value), ax.Y(REF.sim1_s.value), true, "One simulated supplier");
  pt(ax.X(REF.sim2_n.value), ax.Y(REF.sim2_s.value), true, "Two simulated suppliers");
  T1(s, [run(`${show("rec", "m2")} M real records: `, { fontFace: F.head }), run(`${show("world_s", "int")} s`, { fontFace: F.head, color: C.signalText })],
    { x: ax.X(REF.rec.value) + 0.14, y: ax.Y(REF.world_s.value) + 0.0, w: 2.6, h: 0.22, fontSize: 11 });
  T1(s, `+${lab("1")} simulated supplier: ${show("sim1_n", "m2")} M, ${show("sim1_s", "int")} s`, { x: ax.X(REF.sim1_n.value) - 2.85, y: ax.Y(REF.sim1_s.value) - 0.12, w: 2.7, h: 0.22, fontSize: 10.5, align: "right", valign: "middle" });
  T1(s, `+${lab("2")} simulated: ${show("sim2_n", "m2")} M, ${show("sim2_s", "int")} s`, { x: ax.X(REF.sim2_n.value) - 2.75, y: ax.Y(REF.sim2_s.value) - 0.12, w: 2.6, h: 0.22, fontSize: 10.5, align: "right", valign: "middle" });
  let ly = TOP + 0.75 + 3.25 + 0.62;
  P(s, [run("A new supplier ", { fontFace: F.head }), run(`of ${show("inc_n", "int")} records, matched against the ${show("rec", "m2")} M index: ${show("inc_s", "d1")} s. Nothing already mapped runs again.`)], LX, ly, LW, 11, { max: 2 });
  // right: online
  const RX = 6.95, RW = R - RX;
  capLabel(s, "Online: offers merged in one search, one core", RX, TOP, RW);
  hline(s, RX, R, TOP + 0.24);
  const bx = chart(RX + 0.85, TOP + 0.75, RW - 1.0, 3.25, 1e6, 1400, [0, 250e3, 500e3, 750e3, 1e6], [0, 350, 700, 1050, 1400],
    v => v === 0 ? "0" : v === 1e6 ? "1 M" : `${v / 1e3}k`, v => v.toLocaleString("en-US"), "offers in the answer", "milliseconds");
  const sims = [5, 20, 70].map(n => [REF[`s${n}_offers`].value, REF[`s${n}_ms`].value, n]);
  seg(s, bx.X(REF.srch_offers.value), bx.Y(REF.srch_ms.value), bx.X(sims[0][0]), bx.Y(sims[0][1]), { color: C.ink, width: 1, dashType: "dash" });
  for (let i = 1; i < sims.length; i++) seg(s, bx.X(sims[i - 1][0]), bx.Y(sims[i - 1][1]), bx.X(sims[i][0]), bx.Y(sims[i][1]), { color: C.ink, width: 1, dashType: "dash" }, "Simulated suppliers");
  sims.forEach(([o, m, n]) => pt(bx.X(o), bx.Y(m), true, `${n} suppliers`));
  pt(bx.X(REF.srch_offers.value), bx.Y(REF.srch_ms.value), false, "TBO's Dubai answer");
  // labels sit in the free space under the line, tied to their points by thin leaders
  const lead = (x1, y1, x2, y2) => seg(s, x1, y1, x2, y2, { color: C.ink3, width: 0.75 }, "Leader");
  const LXo = bx.X(300e3);
  const tboL = [run(`TBO's whole Dubai answer, ${show("srch_offers", "int")} offers: `, { fontFace: F.head }), run(`${show("srch_ms", "d1")} ms`, { fontFace: F.head, color: C.signalText })];
  T1(s, tboL, { x: LXo, y: bx.Y(60) - 0.11, w: R - LXo, h: 0.22, fontSize: 11, valign: "middle" });
  lead(bx.X(REF.srch_offers.value) + 0.08, bx.Y(REF.srch_ms.value), LXo - 0.05, bx.Y(60));
  T1(s, `${show("s5_sup", "int")} suppliers: ${show("s5_offers", "int")} offers, ${show("s5_ms", "int")} ms`, { x: LXo, y: bx.Y(195) - 0.11, w: R - LXo, h: 0.22, fontSize: 10.5, valign: "middle" });
  lead(bx.X(REF.s5_offers.value) + 0.1, bx.Y(REF.s5_ms.value), LXo - 0.05, bx.Y(195));
  const t20 = `${show("s20_sup", "int")} suppliers: ${show("s20_offers", "int")}, ${show("s20_ms", "int")} ms`;
  T1(s, t20, { x: bx.X(REF.s20_offers.value) + 0.16, y: bx.Y(REF.s20_ms.value) + 0.02, w: tw(t20, 10.5) + 0.05, h: 0.22, fontSize: 10.5 });
  const t70 = `${show("s70_sup", "int")} suppliers: ${show("s70_offers", "int")}, ${show("s70_ms", "int")} ms`, w70 = tw(t70, 10.5) + 0.05;
  T1(s, t70, { x: bx.X(REF.s70_offers.value) - w70 + 0.05, y: bx.Y(REF.s70_ms.value) - 0.34, w: w70, h: 0.22, fontSize: 10.5, align: "right" });
  P(s, [run(`${show("srch_sps", "d1")} searches a second `, { fontFace: F.head }), run(`per core for TBO's answer, once its room names are known. The first time, the rules read each new name: ${show("srch_first", "int")} ms.`)],
    RX, ly, RW, 11, { max: 2 });
  must(ly + 0.5 < BOT, "slide 7 inside the content area");
  s.addNotes(
    `The target is millions of hotels. Left, the offline run on the world's open hotel data: ${note("rec", "int")} real records in ${note("world_s", "d1")} s on ${note("threads", "int")} CPU threads, no GPU, ${note("world_gb", "d1")} GB of memory, ${note("world_pairs", "int")} candidate pairs. ` +
    `It grows with the records, not their square: 1 million took ${note("r1m_s", "d1")} s, 2 million ${note("r2m_s", "d1")} s. The work per record depends on how many hotels stand within a kilometre, not on how many exist. ` +
    `With simulated suppliers copying the real records under other names and pins: ${note("sim1_n", "int")} records in ${note("sim1_s", "d1")} s, and ${note("sim2_n", "int")} in ${note("sim2_s", "d1")} s with ${note("sim2_gb", "d1")} GB; the copies sit close to each other, so pairs per record rise. That part is simulated and hatched. ` +
    `A new supplier is matched against the existing index: ${note("inc_n", "int")} new records in ${note("inc_s", "d2")} s. Qualifier for the world run: the first model alone, at its strictest setting; the second look was not run on the world. ` +
    `Right, search time on one laptop core: TBO's whole Dubai answer, ${note("srch_offers", "int")} offers, in ${note("srch_ms", "d1")} ms median and ${note("srch_p99", "d1")} ms for the slowest 1%, ${note("srch_sps", "d1")} searches a second per core. That is once the room names have been seen: the rules read a new name once, and the first time this answer takes ${note("srch_first", "int")} ms. ` +
    `A typical answer, ${note("typ_hotels", "int")} hotel answers from ${note("typ_sup", "int")} simulated suppliers with ${note("typ_offers", "int")} offers, takes ${note("typ_ms", "d1")} ms. ` +
    `Simulated suppliers on real hotels and room names: 5 suppliers, ${note("s5_offers", "int")} offers, ${note("s5_ms", "d1")} ms; 70 suppliers, ${note("s70_offers", "int")} offers, ${note("s70_ms", "d1")} ms. ` +
    `The search path is a plain table lookup, so it copies to as many machines as the request rate needs. Search results are not stored. ` +
    `Why the simulated points bend upward: each simulated copy sits next to its original, so every place gets denser and pairs per record rise. ${note("sim1_nx", "d1")} times the records took ${note("sim1_x", "d1")} times as long, ${note("sim2_nx", "d1")} times took ${note("sim2_x", "d1")}; on real records the time grows in a straight line. ` +
    `The seventy suppliers are simulated from TBO's own hotels and room names, so that run measures speed and the page, not matching. The real test of new wording: in one live TBO search of Dubai, ${note("land_nw", "pct1")} of offers carried a room name the dictionary had not seen and still landed in a known room. ` +
    `"Records" are lodging: Overture's lodging category and OpenStreetMap's hotels, hostels, guest houses, motels, apartments, resorts and chalets.`
  );
}

/* ================================================================== 8. business case */
// a bar whose status is "simulated": an outline filled with the drawn hatch, as the status glyph is
function hatchBar(s, x, y, w, h, name) {
  if (w < 0.02) { rect(s, x, y, 0.02, h, C.ink, null, name); return; }
  s.addShape(S.RECTANGLE, { x, y, w, h, fill: { color: C.paper }, line: { color: C.ink, width: 0.75 }, objectName: name });
  hatch(s, x, y, w, h, 0.075, 0.6);
}
{
  SLIDE = 8; // set before the arguments are read, so their numbers register on this slide
  const s = content(`On TBO's Dubai answer an agent reads ${show("lines_cut", "pct0")} fewer lines,\nand a full rebuild costs ${show("usd_year", "usd2")} of compute a year`,
    "Lines: one saved TBO search, measured. Cost: measured run times at AWS on-demand prices, an estimate. People are not costed.",
    "Sources: reports/models/serve.json, market_impact.json, pair_llm.md (Cost), tbo_hotels.json", 8);
  const LX = 0.5, LR = 6.45, RX = 7.0;

  // left: what changes on the page (measured), then with more suppliers (simulated), then TBO's static list (measured)
  capLabel(s, "What an agent reads: TBO's whole Dubai answer", LX, TOP, LR - LX);
  hline(s, LX, LR, TOP + 0.24);
  glyph(s, LR - 0.15, TOP + 0.03, "measured", 0.15, "Status: measured");
  const FX0 = LX + 2.25, FW = LR - FX0 - 1.35, fmax = REF.srch_offers.value;
  const fold = [["Offers in TBO's answer", "srch_offers", C.hair2], ["Rate-plan lines shown", "srch_plans", C.signal], ["Room blocks", "srch_blocks", C.ink], ["Hotel cards", "srch_cards", C.ink]];
  let fy = TOP + 0.42;
  fold.forEach(([t, k, c], i) => {
    T1(s, t, { x: LX, y: fy, w: FX0 - LX - 0.1, h: 0.26, fontSize: 11.5, fontFace: i === 1 ? F.head : F.body, color: i === 0 ? C.ink2 : C.ink, valign: "middle" });
    const w = REF[k].value / fmax * FW;
    rect(s, FX0, fy + 0.04, w, 0.19, c, null, t);
    const val = i === 1 ? [run(show(k, "int"), { fontFace: F.head }), run(`   ${show("lines_cut", "pct1")} fewer`, { fontFace: F.head, color: C.signalText })] : [run(show(k, "int"), { fontFace: F.head })];
    T1(s, val, { x: FX0 + w + 0.08, y: fy, w: tw(plain(val), 11.5) + 0.05, h: 0.26, fontSize: 11.5, valign: "middle" });
    fy += 0.33;
  });
  fy = P(s, [run("One line per hotel, room, meals and cancellation, cheapest first. "), run(`TBO's stream already comes as one list, so only ${show("dup_cards", "int")} cards repeat there.`, { color: C.ink2 })],
    LX, fy + 0.02, LR - LX, 10.5, { max: 2 });
  fy += 0.22;
  T1(s, "Hotel cards removed when more suppliers answer, simulated", { x: LX, y: fy, w: LR - LX - 0.3, h: 0.22, fontSize: 11, fontFace: F.head });
  glyph(s, LR - 0.15, fy + 0.035, "simulated", 0.15, "Status: simulated");
  fy += 0.32;
  for (const n of [5, 20, 70]) {
    T1(s, `${lab(String(n))} suppliers`, { x: LX, y: fy, w: FX0 - LX - 0.1, h: 0.24, fontSize: 11, valign: "middle" });
    const w = REF[`cards_cut_${n}`].value * FW;
    hatchBar(s, FX0, fy + 0.04, w, 0.17, `${n} suppliers`);
    T1(s, show(`cards_cut_${n}`, "pct1"), { x: FX0 + w + 0.08, y: fy, w: 0.7, h: 0.24, fontSize: 11, fontFace: F.head, valign: "middle" });
    fy += 0.28;
  }
  fy = P(s, "Simulated suppliers copy TBO's own hotels and room names, at other prices.", LX, fy, LR - LX, 10.5, { max: 1, color: C.ink2 });
  fy += 0.24;
  capLabel(s, "What it joins in TBO's static list, Dubai and Delhi", LX, fy, LR - LX);
  hline(s, LX, LR, fy + 0.24);
  glyph(s, LR - 0.15, fy + 0.03, "measured", 0.15, "Status: measured");
  T1(s, [run(`${show("tbo_codes", "int")} codes `), run("→ ", { color: C.ink2 }), run(`${show("tbo_hotels", "int")} hotels`, { color: C.signalText })],
    { x: LX, y: fy + 0.36, w: LR - LX, h: 0.38, fontFace: F.head, fontSize: 19 });
  fy = P(s, `${show("tbo_extra", "int")} extra codes joined at the ${show("join_prec", "pct0")} setting: Delhi ${show("extra_delhi", "int")}, Dubai ${show("extra_dubai", "int")}. Codes with a map pin; the model was trained on open data only.`,
    LX, fy + 0.8, LR - LX, 10.5, { max: 2, color: C.ink2 });
  must(fy < BOT, `slide 8 left column inside the content area (${fy.toFixed(2)})`);

  // right: what it costs, as a bill for one year (estimates), then the language models' prices
  capLabel(s, "What it costs a year: compute only, an estimate", RX, TOP, R - RX);
  hline(s, RX, R, TOP + 0.24);
  const VW = 0.95, VX = R - VW;
  // read top to bottom like a till: (rebuild + second look) per refresh, times the refreshes in a year
  const bill = [
    [[run("World rebuild, first model: "), run(`${show("rec", "m2")} M records, ${show("world_s", "int")} s, ${show("threads", "int")} threads`, { color: C.ink2 })], show("usd_rebuild", "usd4"), ""],
    [[run("Second look: "), run(`${show("band_pairs", "m2")} M uncertain pairs, one rented T4`, { color: C.ink2 })], show("usd_second", "usd2"), "+"],
    [[run("Refreshes a year: "), run(`static content every ${show("refresh_days", "int")} days`, { color: C.ink2 })], show("cycles", "d2"), "×"],
  ];
  let by = TOP + 0.38;
  bill.forEach(([label, v, op]) => {
    const yb = P(s, label, RX, by, VX - RX - 0.4, 11, { max: 1 });
    T1(s, v, { x: VX, y: by, w: VW, h: 0.24, fontSize: 11.5, fontFace: F.head, align: "right" });
    if (op) T1(s, op, { x: VX - 0.3, y: by, w: 0.2, h: 0.24, fontSize: 11.5, color: C.ink2, align: "center" });
    by = Math.max(yb, by + 0.24) + 0.08;
  });
  hline(s, RX, R, by + 0.02, { color: C.ink });
  T1(s, "Compute a year", { x: RX, y: by + 0.1, w: 3, h: 0.34, fontFace: F.head, fontSize: 15, valign: "middle" });
  T1(s, show("usd_year", "usd2"), { x: VX - 0.6, y: by + 0.08, w: VW + 0.6, h: 0.38, fontFace: F.head, fontSize: 20, color: C.signalText, align: "right", valign: "middle" });
  by += 0.54;
  by = P(s, [run("No GPU needed: ", { fontFace: F.head }), run(`on a laptop CPU the second look takes ${show("cpu_hours", "d1")} h, ${show("cpu_share", "pct1")} of a refresh. `),
    run(`Each search's merge: ${show("usd_msearch", "usd3")} per million searches. Not in the bill: people, storage, transfer.`, { color: C.ink2 })], RX, by, R - RX, 10.5, { max: 3 });

  // the money side is TBO's to price: a formula over its own numbers (docs/market.md, 6.4), no value guessed
  by += 0.26;
  capLabel(s, "What TBO can price with its own numbers", RX, by, R - RX);
  hline(s, RX, R, by + 0.24);
  T1(s, [run("Cost of wrong bookings avoided a year ≈ "), run(`${show("cycles", "d2")} × R × w × b × c`, { color: C.signalText })],
    { x: RX, y: by + 0.34, w: R - RX, h: 0.28, fontFace: F.head, fontSize: 13 });
  by = P(s, [run("R ", { fontFace: F.head, color: C.ink }), run("codes a Canon rule splits off each refresh (the shadow check counts them);  "),
    run("w ", { fontFace: F.head, color: C.ink }), run("share truly different hotels;  "),
    run("b ", { fontFace: F.head, color: C.ink }), run("bookings per code;  "),
    run("c ", { fontFace: F.head, color: C.ink }), run("cost of one wrong booking.")], RX, by + 0.68, R - RX, 10.5, { max: 2, color: C.ink2 });

  // the language model, against its teacher
  by += 0.26;
  capLabel(s, "Its language model: US dollars per million pairs, one T4", RX, by, R - RX);
  hline(s, RX, R, by + 0.24);
  const MB0 = RX + 2.75, MBW = R - MB0 - 0.65, mmax = REF.usd_4b.value;
  const lms = [["mmBERT-small: ours, in use", "usd_small", C.signal], ["Qwen3-Reranker-4B: its teacher", "usd_4b", C.ink]];
  by += 0.36;
  for (const [t, k, c] of lms) {
    T1(s, t, { x: RX, y: by, w: MB0 - RX - 0.1, h: 0.24, fontSize: 11, fontFace: c === C.signal ? F.head : F.body, valign: "middle" });
    const w = Math.max(0.03, REF[k].value / mmax * MBW);
    rect(s, MB0, by + 0.04, w, 0.17, c, null, t);
    T1(s, show(k, "usd2"), { x: MB0 + w + 0.07, y: by, w: 0.6, h: 0.24, fontSize: 11, fontFace: F.head, color: c === C.signal ? C.signalText : C.ink, valign: "middle" });
    by += 0.28;
  }
  by = P(s, "Canon never runs the teacher. No paid API, no token price.", RX, by + 0.02, R - RX, 10.5, { max: 1, color: C.ink2 });
  must(by < BOT, `slide 8 right column inside the content area (${by.toFixed(2)})`);
  guard(lms.map(l => l[0]).join(" "), "model names");
  s.addNotes(
    `The business case in two halves: what changes for the agent, measured, and what it costs to run, estimated. No revenue, conversion or booking figure is measured, and none is claimed. ` +
    `On the page: TBO's whole Dubai answer, ${note("srch_offers", "int")} offers in one saved search, becomes ${note("srch_plans", "int")} rate-plan lines, ${note("lines_cut", "pct1")} fewer, in ${note("srch_blocks", "int")} room blocks on ${note("srch_cards", "int")} hotel cards. One line stands for one hotel, room, meals and cancellation, the cheapest offer first. ` +
    `TBO's stream already comes as one list, so only ${note("dup_cards", "int")} cards repeat there; the hotel-level saving shows with more suppliers, which are simulated on TBO's own hotels and room names: ${note("cards_cut_5", "pct1")} of cards removed with 5 suppliers, ${note("cards_cut_20", "pct1")} with 20, ${note("cards_cut_70", "pct1")} with 70. ` +
    `In TBO's static list, Dubai and Delhi, ${note("tbo_codes", "int")} codes become ${note("tbo_hotels", "int")} hotels at the 99% setting: ${note("tbo_extra", "int")} extra codes. Step by step: equal names within 200 m alone find ${note("st_equal", "int")}, the model alone ${note("st_model", "int")}, the name and address rules hold back flats, towers and pages (${note("st_addr", "int")} left), and the chain rule brings the rest. The model's advantage over text methods is measured on open data (slide 4). The second look lists ${note("listed_pairs", "int")} more likely pairs, which stay two hotels. ` +
    `Cost, an estimate: ${note("cycles", "d2")} refreshes a year; a world rebuild with the first model costs ${note("usd_rebuild", "usd4")} on 4 CPU threads; the second look on the world's uncertain ${note("band_share", "d1")}% of pairs costs ${note("usd_second", "usd2")} on one T4; together ${note("usd_year", "usd2")} a year. ` +
    `Its language model, mmBERT-small, costs ${note("usd_small", "usd2")} per million pairs at $${note("usd_hour", "d3")} an hour for the T4; the teacher, Qwen3-Reranker-4B, would cost ${note("usd_4b", "usd2")} and Canon never runs it. Without any GPU, the second look takes ${note("cpu_hours", "d1")} h on a laptop CPU, ${note("cpu_share", "pct1")} of a refresh. ` +
    `The point is not that compute is cheap but that compute is not the cost that decides: the engineers who run Canon decide it, and they are not costed here. ` +
    `What TBO can work out with its own numbers (docs/market.md, section 6.4): the cost of the wrong-hotel bookings the shadow check prevents a year, about ${note("cycles", "d2")} × R × w × b × c, with R the codes split off a vendor property by a Canon rule each cycle, w the share of those that are different hotels, b bookings per code per cycle and c the cost of one wrong booking. We fill in no value: those are TBO's numbers.`
  );
}

/* ================================================================== 9. market: beside the vendor */
{
  SLIDE = 9; // set before the arguments are read, so their numbers register on this slide
  const s = content("TBO keeps its mapping vendor; Canon runs beside it each refresh,\nchecking every vendor join by fixed rules",
    `TBO renewed with Vervotech in ${lab("May 2026")} [T1]. Vendor figures are the vendors' own public claims; Canon's are measured.`,
    `Sources: docs/market.md (pages opened ${lab("24 Dec 2026")}); reports/models: crosswalk, stable_ids`, 9);
  const LX = 0.5, LR = 6.55, RX = 7.05;

  // left: the comparison, claims against measurements
  capLabel(s, "What the vendors claim, and what Canon measured", LX, TOP, LR - LX);
  hline(s, LX, LR, TOP + 0.24);
  const K0 = LX, KW = 0.95, V0 = K0 + KW + 0.1, VW = 2.6, C0 = V0 + VW + 0.15, CWD = LR - C0;
  T1(s, "Vendors, as published", { x: V0, y: TOP + 0.33, w: VW, h: 0.2, fontSize: 10.5, color: C.ink2 });
  T1(s, "Canon, measured", { x: C0, y: TOP + 0.33, w: CWD, h: 0.2, fontSize: 10.5, color: C.ink2 });
  lab("99 5 10 11 2023");
  const rows = [
    ["Accuracy", `Vervotech “${show("v_acc", "d3")}% at scale” [V1]; GIATA ${show("g_acc", "d3")}%, in a 2023 overview [G2]. Test sets not described.`,
      [run(`${show("rc_best", "pct1")}`, { fontFace: F.head }), run(` of true pairs at ${show("pr_best", "pct0")} precision, `), run(`${show("rc99_best", "pct1")}`, { fontFace: F.head, color: C.signalText }), run(" at 99%, on unseen map tiles.")]],
    ["Reach", `${show("v_sup", "int")}+ suppliers at Vervotech [V1]; ${show("g_codes", "int")} million booking codes at GIATA [G2].`,
      [run("One real supplier, TBO; ", { fontFace: F.head }), run("the others simulated.")]],
    ["Rooms", "Room mapping; a MatchScore for each mapped rate [V8].",
      [run("A verdict per room group; ", { fontFace: F.head }), run(`a line per rate plan in ${show("srch_ms", "d1")} ms.`)]],
    ["Hotel IDs", "Feeds of updated and deleted mappings [V10, V11]; a moved hotel's new ID [G5].",
      [run(`${show("id_carried", "pct2")}`, { fontFace: F.head }), run(" of codes change ID after a simulated 5% refresh.")]],
  ];
  let ty = TOP + 0.6;
  rows.forEach(([k, v, c], i) => {
    hline(s, LX, LR, ty - 0.07, { color: C.hair });
    const a = P(s, k, K0, ty, KW, 11, { max: 1, fontFace: F.head });
    const b = P(s, v, V0, ty, VW, 10.5, { max: 3, color: C.ink2 });
    const d = P(s, c, C0, ty, CWD, 10.5, { max: 3 });
    ty = Math.max(a, b, d) + 0.14;
  });
  hline(s, LX, LR, ty - 0.07, { color: C.hair });
  ty = P(s, "With one real supplier so far, Canon checks the vendor rather than replacing it.", LX, ty + 0.04, LR - LX, 11.5, { max: 1, fontFace: F.head });

  // left, below: hotel IDs that survive a rebuild (a simulated refresh of real records)
  ty += 0.22;
  capLabel(s, "Codes whose hotel ID changes after a simulated 5% refresh", LX, ty, LR - LX - 0.3);
  glyph(s, LR - 0.15, ty + 0.03, "simulated", 0.15, "Status: simulated");
  hline(s, LX, LR, ty + 0.24);
  const IB0 = LX + 2.3, IBW = LR - IB0 - 0.75;
  const ids = [["Label Canon wrote before", "id_root", "pct1", C.ink], ["Smallest supplier code", "id_small", "pct1", C.ink], ["Carried over, built now", "id_carried", "pct2", C.signal]];
  ty += 0.36;
  for (const [t, k, f, c] of ids) {
    T1(s, t, { x: LX, y: ty, w: IB0 - LX - 0.1, h: 0.24, fontSize: 11, fontFace: c === C.signal ? F.head : F.body, valign: "middle" });
    const w = Math.max(0.025, REF[k].value * IBW);
    rect(s, IB0, ty + 0.04, w, 0.17, c, null, t);
    T1(s, show(k, f), { x: IB0 + w + 0.07, y: ty, w: 0.7, h: 0.24, fontSize: 11, fontFace: F.head, color: c === C.signal ? C.signalText : C.ink, valign: "middle" });
    ty += 0.29;
  }
  ty = P(s, [run("No old ID comes back naming another hotel: ", { fontFace: F.head }), run(`${show("id_carried_reuse", "int")}, against ${show("id_root_reuse", "int")} with the old label.`)],
    LX, ty + 0.06, LR - LX, 11, { max: 1 });
  must(ty < BOT, `slide 9 left column inside the content area (${ty.toFixed(2)})`);

  // right: the shadow check, drawn as it runs
  capLabel(s, "The shadow check: every refresh, on TBO's own machine", RX, TOP, R - RX);
  hline(s, RX, R, TOP + 0.24);
  const IW = 2.75, IH = 0.56, iy = TOP + 0.42;
  const inputs = [["Vendor's export", "supplier code → vendor property", RX], ["Canon's build", "supplier code → Canon hotel", R - IW]];
  for (const [h, d, x] of inputs) {
    s.addShape(S.RECTANGLE, { x, y: iy, w: IW, h: IH, fill: { color: C.paper }, line: { color: C.ink, width: 0.75 }, objectName: `Input: ${h}` });
    T1(s, h, { x: x + 0.12, y: iy + 0.06, w: IW - 0.24, h: 0.22, fontFace: F.head, fontSize: 11.5 });
    T1(s, d, { x: x + 0.12, y: iy + 0.29, w: IW - 0.24, h: 0.2, fontSize: 10.5, color: C.ink2 });
  }
  const by0 = iy + IH + 0.24, BH = 0.34;
  arrow(s, RX + IW / 2, iy + IH, RX + IW / 2, by0 - 0.02, "Vendor's export to the comparison");
  arrow(s, R - IW / 2, iy + IH, R - IW / 2, by0 - 0.02, "Canon's build to the comparison");
  s.addShape(S.RECTANGLE, { x: RX, y: by0, w: R - RX, h: BH, fill: { color: C.ink }, line: { color: C.ink, width: 0.75 }, objectName: "Comparison" });
  T1(s, "Compared code by code; a fixed rule settles every disagreement", { x: RX + 0.12, y: by0 + 0.06, w: R - RX - 0.24, h: 0.22, fontFace: F.head, fontSize: 11.5, color: C.paper, valign: "middle" });
  const OX = RX, OW = 2.95, AX = RX + OW + 0.1;
  let oy = by0 + BH + 0.14;
  T1(s, "When the two disagree", { x: OX, y: oy, w: OW, h: 0.2, fontSize: 10.5, color: C.ink2 });
  T1(s, "TBO's page shows", { x: AX, y: oy, w: R - AX, h: 0.2, fontSize: 10.5, color: C.ink2 });
  oy += 0.27;
  const outcomes = [
    ["They agree", "the vendor's card", false],
    ["Vendor joins, a Canon rule says apart", "the codes split onto their own cards", true],
    ["Vendor joins, Canon apart, no rule", "the vendor's join", false],
    ["Canon joins two vendor properties", "no change; the pair goes to the vendor", false],
    ["A code the vendor has not mapped yet", "the card of its Canon hotel", false],
    ["A code Canon has no record of", "the vendor's card", false],
  ];
  for (const [w0, a0, hot] of outcomes) {
    hline(s, RX, R, oy - 0.04, { color: C.hair });
    T1(s, w0, { x: OX, y: oy, w: OW, h: 0.24, fontSize: 10.5, valign: "middle" });
    T1(s, a0, { x: AX, y: oy, w: R - AX, h: 0.24, fontSize: 10.5, fontFace: hot ? F.head : F.body, color: hot ? C.signalText : C.ink, valign: "middle" });
    oy += 0.26;
  }
  hline(s, RX, R, oy - 0.04, { color: C.hair });
  // what it found on a synthetic vendor table with planted errors
  oy += 0.12;
  glyph(s, RX, oy + 0.035, "simulated", 0.15, "Status: simulated");
  T1(s, "Tested on a synthetic vendor table with planted errors", { x: RX + 0.24, y: oy, w: R - RX - 0.24, h: 0.22, fontFace: F.head, fontSize: 11 });
  oy += 0.32;
  const SW = (R - RX - 2 * 0.2) / 3;
  const stats = [["cw_rule_split", "cw_rule_planted", "rule-breaking joins: split"], ["cw_free_left", "cw_free_planted", "wrong joins, no rule: kept"], ["cw_miss_listed", "cw_miss_planted", "missed joins: listed"]];
  let sb = 0;
  stats.forEach(([a, b, t], i) => {
    const x = RX + i * (SW + 0.2);
    T1(s, [run(show(a, "int"), { fontFace: F.head }), run(` of ${show(b, "int")}`, { fontFace: F.head, color: C.ink2 })], { x, y: oy, w: SW, h: 0.36, fontSize: 19 });
    sb = Math.max(sb, P(s, t, x, oy + 0.38, SW, 10.5, { max: 1, color: C.ink2 }));
  });
  // then the switch: designed, not built
  sb += 0.2;
  hline(s, RX, R, sb - 0.08, { color: C.hair });
  glyph(s, RX, sb + 0.035, "designed", 0.15, "Status: designed");
  sb = P(s, [run("Then city by city: ", { fontFace: F.head }), run("TBO turns Canon's page on where the check's numbers hold, and off again by configuration.")],
    RX + 0.24, sb, R - RX - 0.24, 11, { max: 2 });
  must(sb < BOT, `slide 9 right column inside the content area (${sb.toFixed(2)})`);
  s.addNotes(
    `Why not replace the vendor? TBO renewed with Vervotech in May 2026, and the vendors connect hundreds of suppliers, while Canon has matched one real supplier so far, TBO's staging stream. At its strict setting Canon joins only what it is sure of: ${note("rc99_best", "pct1")} of the true pairs at 99% precision on held-out open data, ${note("rc_best", "pct1")} at 95%. So TBO keeps its vendor. ` +
    `Canon runs beside the vendor, on TBO's own machines. Each refresh it reads the vendor's export and compares it with its own hotels, code by code, and a fixed rule settles every disagreement: nobody works through a queue. A join a Canon rule forbids (a flat, another number, serviced apartments, a record with no name) is split, because a wrong merge sells the wrong hotel. A join Canon cannot judge stays as the vendor has it, because the vendor has seen far more suppliers. Canon's own extra joins are not served; they go back to the vendor as a file. A code the vendor has not mapped yet goes where its Canon hotel's other codes went. ` +
    `Tested on a synthetic vendor table with planted errors, built on Canon's Dubai open-data hotels: ${note("cw_rule_split", "int")} of ${note("cw_rule_planted", "int")} rule-breaking joins split, ${note("cw_free_left", "int")} of ${note("cw_free_planted", "int")} rule-free wrong joins left as the vendor has them (that is the price of trusting the vendor where no rule speaks), ${note("cw_miss_listed", "int")} of ${note("cw_miss_planted", "int")} missed joins listed, and ${note("cw_unmapped_placed", "int")} of ${note("cw_unmapped", "int")} unmapped codes placed with their hotel's other codes. ` +
    `Against a second synthetic vendor that joins only equal names within 200 m, Canon finds many joins that vendor lacks, and none is served: ${note("cw_b_not_applied", "int")} Canon joins are listed for the vendor instead, because Canon never merges two vendor properties on its own. ` +
    `Hotel IDs now survive a rebuild: after a simulated 5% refresh of Dubai's open records, ${note("id_carried", "pct2")} of codes change hotel ID (${note("id_carried_lo", "pct2")} to ${note("id_carried_hi", "pct2")} over five runs), against ${note("id_root", "pct1")} with the label Canon wrote before, and no old ID names another hotel (${note("id_carried_reuse", "int")}, against ${note("id_root_reuse", "int")}). Reading the same records in another order changes ${note("id_order_carried", "pct1")} of IDs, against ${note("id_order_root", "pct1")} before. At world size the carry-over takes ${note("id_world_s", "d1")} s. ` +
    `Vendor figures are the vendors' own claims: Vervotech's hub says ${note("v_acc", "d3")}% at scale, and an industry overview of March 2023 gives GIATA's claim as ${note("g_acc", "d3")}%. The pages do not say what they were measured on, so they cannot be compared with Canon's numbers. Vervotech's pricing page lists $${note("v_hotel_usd", "int")} and $${note("v_room_usd", "int")} a month for hotel and room mapping, ${note("usd_list", "usd0")} a year: a list price, not TBO's, and not a saving, because TBO keeps its vendor. ` +
    `Switching on is designed, not built: after the shadow check has run beside today's page for a while, TBO turns Canon's page on city by city where the numbers hold, and off again by configuration. Search changes by two lookups and nothing else; suppliers, booking and the vendor stay as they are. The working app, in the video, shows that page on TBO's own Dubai answer. ` +
    `Not claimed: neither the shadow check nor the IDs has run on TBO's real vendor file or on two real refreshes. Every outside fact is in docs/market.md with its link.`
  );
}

/* ================================================================== 10. close */
{
  SLIDE = 10;
  const s = pres.addSlide({ masterName: "CANON2_CONTENT" });
  lab("4.0"); // in the repository's name
  const title = "What is proven, what is simulated, what comes next";
  must(nlines(title, R - L, HEAD_PT) === 1, "slide 10: the headline fits on one line");
  s.addText(title, { placeholder: "title" });
  const cols = [
    ["measured", "Measured on real data", [
      `${show("rec", "m1")} million open lodging records matched in ${show("world_s", "int")} s on ${show("threads", "int")} CPU threads`,
      `${show("rc_best", "pct1")} of true pairs found at ${show("pr_best", "pct0")} precision, on unseen map tiles`,
      `TBO's two cities: ${show("tbo_codes", "int")} codes → ${show("tbo_hotels", "int")} hotels`,
      `${show("names_all", "int")} TBO room names grouped, each group with a verdict`,
      `${show("srch_ms", "d1")} ms to merge TBO's whole Dubai answer`]],
    ["simulated", "Simulated", [
      "Every supplier beyond TBO's one merged stream, with its prices and terms",
      `${show("s70_sup", "int")} suppliers' Dubai offers merged in ${show("s70_ms", "int")} ms on one core`,
      `${show("sim2_n", "m1")} million records: the world plus ${lab("2")} simulated suppliers, ${show("sim2_s", "int")} s`,
      `Hotel IDs across rebuilds: ${show("id_carried", "pct2")} change after a ${lab("5")}% refresh, against ${show("id_root", "pct1")}`,
      `Shadow check, synthetic vendor table: ${show("cw_rule_split", "int")} of ${show("cw_rule_planted", "int")} rule-breaking joins split`]],
    ["designed", "Designed, next", [
      "TBO's own vendor file through the shadow check, every refresh",
      "A real second supplier's feed",
      `Room labels on the pairs the rules allow: ${show("room_labels_ok", "int")} of today's ${show("room_labels", "int")}`,
      "The second look over the whole world run",
      "Payment terms, supplier reliability, ranking, content, sightseeing"]],
  ];
  const G = 0.4, CW = (R - L - 2 * G) / 3, y0 = 1.42;
  let bottom = 0;
  cols.forEach(([st, h, items], i) => {
    const x = L + i * (CW + G);
    glyph(s, x, y0 + 0.06, st, 0.18);
    T1(s, h, { x: x + 0.3, y: y0, w: CW - 0.3, h: 0.3, fontFace: F.head, fontSize: 15 });
    hline(s, x, x + CW, y0 + 0.4, { color: C.ink });
    let y = y0 + 0.5;
    items.forEach((t, k) => {
      y = P(s, t, x, y, CW, 11.5, { max: 2 }) + 0.08;
      if (k < items.length - 1) hline(s, x, x + CW, y - 0.03, { color: C.hair });
      y += 0.06;
    });
    bottom = Math.max(bottom, y);
  });
  must(bottom < 4.74, `slide 10 columns end above the Round 1 line (${bottom.toFixed(2)})`);
  // since Round 1: scope, never Round 1's accuracy figures (CLAIMS.md)
  const SY = 4.8;
  capLabel(s, lab("Since Round 1"), L, SY, 4);
  hline(s, L, R, SY + 0.24, { color: C.hair });
  const since = [
    [`${show("r1_cities", "int")} cities, ${show("r1_listings", "int")} open listings`, `${show("countries", "int")} countries, ${show("rec", "m1")} M records`],
    ["no TBO data", `TBO's API: ${show("tbo_codes", "int")} codes, ${show("names_all", "int")} room names`],
    ["rooms on a simulated supplier", "TBO's real room lists"],
    ["a review queue", "no manual review"],
    ["a static page", "a working app with live TBO search"],
  ];
  const sr = [];
  since.forEach(([a, b], i) => { sr.push(run(a + " → ", { color: C.ink2 }), run(b, { fontFace: F.head })); if (i < since.length - 1) sr.push(run("  ·  ", { color: C.ink3 })); });
  const sb = P(s, sr, L, SY + 0.32, R - L, 11, { max: 2 });
  must(sb < 5.64, `slide 10 Round 1 line above the close (${sb.toFixed(2)})`);
  hline(s, L, R, 5.72, { color: C.ink });
  T1(s, "Thank you", { x: L, y: 5.92, w: 3.5, h: 0.55, fontFace: F.head, fontSize: 30 });
  const links = [["Code and reports", LINK], ["Live demo", `${SITE}/demo`]];
  links.forEach(([h, u], i) => {
    const r = [run(h + "   ", { fontFace: F.head }), run(u, { color: C.signalText, hyperlink: { url: href(u), tooltip: `Open ${u}` } })];
    T1(s, r, { x: 4.6, y: 5.93 + i * 0.36, w: 8.2, h: 0.3, fontSize: 13 });
  });
  T1(s, TEAM, { x: 4.6, y: 6.68, w: 8.2, h: 0.28, fontSize: 12, color: C.ink2, objectName: "Team line" });
  T1(s, [run("Coding assistant: ", { fontFace: F.head }), run("Claude Code (Anthropic), for code and documents.")], { x: 4.6, y: 6.98, w: 8.2, h: 0.26, fontSize: 11, color: C.ink2, objectName: "Help line" });
  s.addNotes(
    `Status by form, on every slide: solid is measured on real data, hatched is simulated (suppliers beyond TBO, a refresh, a vendor table), outline is designed and not built. ` +
    `Measured: the world's open hotel data matched on CPUs; ${note("rc_best", "pct1")} of true pairs at 95% precision on held-out tiles; TBO's two cities, ${note("tbo_codes", "int")} codes to ${note("tbo_hotels", "int")} hotels; ${note("names_all", "int")} room names each with its evidence; ${note("srch_ms", "d1")} ms per search. ` +
    `Simulated: any supplier beyond TBO's single merged stream, because TBO's search does not name suppliers; hotel IDs across a simulated refresh, ${note("id_carried", "pct2")} changed against ${note("id_root", "pct1")} before; and the shadow check on a synthetic vendor table, ${note("cw_rule_split", "int")} of ${note("cw_rule_planted", "int")} rule-breaking joins split. ` +
    `Next: TBO's own vendor file through the shadow check at every refresh; a real second supplier; room labels on the pairs the rules actually allow (only ${note("room_labels_ok", "int")} of the ${note("room_labels", "int")} labels in use are such pairs, and labels there help more than any language model did); the second look over the whole world run; then payment terms, supplier reliability, ranking, content and sightseeing, which were left out of Round 2 to do one feature well. ` +
    `Since Round 1 (scope only, never Round 1's accuracy): Round 1 had ${note("r1_cities", "int")} city boxes and ${note("r1_listings", "int")} open listings, no TBO data, rooms tested on a simulated second supplier, a review queue and a static page. Round 2 has the world's open lodging data, TBO's staging API with its own catalogue and room lists, automatic decisions with no review queue, and a working app. ` +
    `Where to find each point: the problem, slide 2; architecture and algorithms, slides 3 to 5; validation, slides 4 and 6; scale, slide 7; cost and business impact, slide 8; why TBO keeps its vendor and how Canon is switched on beside it, slide 9; the working demo, the video and the app; one feature, hotels only. ` +
    `Everything in this deck is in the repository: code, result files, the reports behind every number, and the demo app.`
  );
}

/* ------------------------------------------------------------------ write, then post-process */
const THEME_XML = `<a:clrScheme name="Canon"><a:dk1><a:srgbClr val="${C.ink}"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>` +
  `<a:dk2><a:srgbClr val="${C.ink2}"/></a:dk2><a:lt2><a:srgbClr val="${C.paper}"/></a:lt2><a:accent1><a:srgbClr val="${C.signal}"/></a:accent1>` +
  `<a:accent2><a:srgbClr val="${C.ink}"/></a:accent2><a:accent3><a:srgbClr val="${C.ink3}"/></a:accent3><a:accent4><a:srgbClr val="${C.signalText}"/></a:accent4>` +
  `<a:accent5><a:srgbClr val="${C.ink2}"/></a:accent5><a:accent6><a:srgbClr val="${C.hair}"/></a:accent6><a:hlink><a:srgbClr val="${C.signalText}"/></a:hlink>` +
  `<a:folHlink><a:srgbClr val="${C.ink3}"/></a:folHlink></a:clrScheme>`;
fs.mkdirSync(path.dirname(OUT), { recursive: true });
pres.writeFile({ fileName: OUT }).then(async () => {
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT)), clean = new JSZip();
  for (const [name, f] of Object.entries(zip.files)) {
    if (f.dir) continue;
    let buf = await f.async("nodebuffer");
    if (name === "ppt/theme/theme1.xml") {
      const xml = buf.toString("utf8");
      must(/<a:clrScheme name="[^"]*">[\s\S]*?<\/a:clrScheme>/.test(xml), "theme colour scheme found");
      buf = Buffer.from(xml.replace(/<a:clrScheme name="[^"]*">[\s\S]*?<\/a:clrScheme>/, THEME_XML).replace(/name="Office Theme"/, 'name="Canon"'), "utf8");
    }
    clean.file(name, buf, { createFolders: false });
  }
  fs.writeFileSync(OUT, await clean.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  if (!SUB) {
    const reg = path.join(R2, "data", "deck_numbers.json");
    fs.writeFileSync(reg, JSON.stringify({ deck: path.relative(ROOT, OUT).replace(/\\/g, "/"), refs: REF, slides: NUMS, notes: NOTE_NUMS }, null, 1));
    console.log(`wrote ${reg}: ${NUMS.filter(x => x.kind !== "label").length} numbers on slides, ${NOTE_NUMS.length} in notes`);
  }
  console.log(`wrote ${OUT}`);
});
