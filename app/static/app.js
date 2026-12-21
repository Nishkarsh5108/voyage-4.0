"use strict";
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)], view = $("#view"), why = $("#why");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const n0 = x => Math.round(x).toLocaleString("en-US"), pct = (x, d = 1) => (100 * x).toFixed(d) + "%", ms = x => x < 10 ? x.toFixed(1) : n0(x);
const plural = (k, one, many) => `${n0(k)} ${k === 1 ? one : many || one + "s"}`;
const usd = x => "$" + Number(x).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const VERDICT = {
  photos: ["Proved by photos", "The suppliers word it differently, but the photos of these entries tie them to one room. The model never sees photos when it groups names."],
  facts: ["Same room facts", "Every name states the same room type, class, bedrooms and capacity, and no size speaks against it."],
  sizes: ["Sizes agree", "The wording differs and no photos are shared, but the stated sizes agree within 8%."],
  names_only: ["Names only", "The wording differs, and for at least one wording there are no photos or sizes to check with. There the model decided alone."],
  conflict: ["Split again", "The model had joined different wordings, but the stated sizes or the photos speak against it. The rule takes them apart: when in doubt, two categories."],
  two_sizes: ["Two sizes stated", "Every name says the same, but suppliers state clearly different sizes. No name could tell a guest which is meant, so it stays one category and shows the whole range."],
  single: ["One name", "Only one supplier name, so nothing was merged."],
  vague: ["Type not stated", "The supplier did not say which room this is. Canon shows it as it is and never guesses."],
  unseen: ["New in this search", "These names are not in the prepared dictionary and were placed by the rules. The next offline run checks them against photos and sizes."]
};

async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || "The server did not answer.");
  return j;
}
const fail = e => `<p class="err">${esc(e.message)}</p>`;
const chip = v => `<span class="tag ${v}">${VERDICT[v][0]}</span>`;
const stars = k => k ? `<span class="stars" aria-label="${k} star${k > 1 ? "s" : ""}">${"★".repeat(k)}</span>` : "";
const pic = u => u ? `<img class="pic" loading="lazy" alt="" src="${esc(u)}">` : `<span class="pic"></span>`;
const facts = L => L && L.length ? `<p class="fx">${L.map(x => `<span><code>${esc(x.words)}</code> ${esc(x.fact)}: ${esc(x.value)}</span>`).join(" ")}</p>` : "";
const day = d => new Date(d + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const size = z => !z.length ? "" : z[0] === z[1] ? `${n0(z[0])} sq ft (${n0(z[0] * .0929)} m²)` : `${n0(z[0])} to ${n0(z[1])} sq ft`;
const S = { form: { city: "dubai", checkin: "2027-01-20", nights: 2, adults: 2, mode: "saved", hotels: 400, suppliers: 1 }, res: null, shown: 25 };

// ---------------------------------------------------------------------------------------------- search
function searchPage() {
  const f = S.form;
  view.innerHTML = `<h1>Every supplier, each hotel and room once</h1>
  <form class="bar" id="f">
    <label>City<select name="city"><option value="dubai">Dubai</option><option value="delhi">Delhi</option></select></label>
    <label>Prices<select name="mode"><option value="saved">Saved TBO answer</option><option value="live">Live from TBO</option></select></label>
    <label>Check-in<input type="date" name="checkin" value="${f.checkin}"></label>
    <label>Nights<input type="number" name="nights" min="1" max="14" value="${f.nights}"></label>
    <label>Adults<input type="number" name="adults" min="1" max="4" value="${f.adults}"></label>
    <label><span id="sl"></span><input type="range" name="suppliers" min="1" max="70" value="${f.suppliers}"></label>
    <button class="btn">Search</button>
  </form><div id="out"></div>`;
  const form = $("#f");
  form.city.value = f.city;
  form.mode.value = f.mode;
  const sync = () => {
    const k = +form.suppliers.value;
    $("#sl").textContent = k === 1 ? "1 supplier: TBO as it is" : `${k} suppliers (${k - 1} simulated)`;
    for (const x of ["checkin", "nights", "adults"]) form[x].disabled = form.mode.value === "saved";
  };
  sync();
  form.oninput = sync;
  form.suppliers.onchange = () => form.mode.value === "saved" && run();
  form.onsubmit = e => { e.preventDefault(); run(); };
  async function run() {
    for (const k of Object.keys(S.form)) if (form[k]) S.form[k] = form[k].value;
    $("#out").innerHTML = `<p class="wait">${S.form.mode === "live" ? "Asking TBO for live prices. This takes a few seconds." : "Merging."}</p>`;
    try { S.res = await api("/api/search?" + new URLSearchParams(S.form)); S.shown = 25; results(); } catch (e) { $("#out").innerHTML = fail(e); }
  }
  S.res ? results() : run();
}

function results() {
  const r = S.res;
  const card = (c, i) => `<button class="hotel" data-i="${i}">${pic(c.image)}<span><h3>${esc(c.name)} ${stars(c.stars)}</h3><span class="addr quiet small">${esc(c.address)}</span>
    <span class="tags"><span class="tag">${plural(c.rooms, "room category", "room categories")}</span><span class="tag">${plural(c.plans, "rate plan")}</span><span class="tag">${plural(c.offers, "offer")}</span>${c.suppliers > 1 ? `<span class="tag">${c.suppliers} suppliers</span>` : ""}${c.codes > 1 ? `<span class="tag good">${c.codes} TBO codes joined</span>` : ""}</span>
    <span class="quiet small">${c.first.map(esc).join(", ")}${c.rooms > 3 ? " and more" : ""}</span></span><span class="price"><span class="quiet small">from</span><b>${usd(c.from)}</b></span></button>`;
  $("#out").innerHTML = `<div class="sum"><div><b>${n0(r.before.offers)}</b><span>offers in ${plural(r.before.hotel_answers, "hotel answer")}</span></div>
    <div><b>${n0(r.after.hotels)}</b><span>hotels, each shown once</span></div><div><b>${n0(r.after.rooms)}</b><span>room categories with ${n0(r.after.plans)} rate plans</span></div>
    <div><b>${ms(r.merge_ms)} ms</b><span>to merge everything, one core</span></div></div>
    <p class="quiet small">${esc(r.city[0].toUpperCase() + r.city.slice(1))}, ${esc(r.checkin)} to ${esc(r.checkout)}, ${plural(r.adults, "adult")}. ${r.mode === "live" ? `TBO answered for ${n0(r.hotels_asked)} hotel codes in ${r.wait_s.toFixed(1)} s.` : "Prices saved from a search on TBO's staging API."}
    ${r.suppliers > 1 ? `<span class="tag sim">${r.suppliers - 1} simulated</span> The extra suppliers sell real hotels under real room names. Who sells what, at which price and on which terms is invented.` : ""}</p>
    ${r.cards.slice(0, S.shown).map(card).join("")}${r.cards.length > S.shown ? `<button class="btn plain" id="more">Show more hotels</button>` : ""}`;
  for (const b of $$(".hotel")) b.onclick = () => { location.hash = "#/hotel/" + encodeURIComponent(r.cards[+b.dataset.i].cid); };
  if ($("#more")) $("#more").onclick = () => { S.shown += 25; results(); };
}

// ---------------------------------------------------------------------------------------------- one hotel
async function hotelPage(cid) {
  if (!S.res) { location.hash = "#/search"; return; }
  view.innerHTML = `<p class="wait">Opening the hotel.</p>`;
  let h;
  try { h = await api("/api/hotel?" + new URLSearchParams({ search: S.res.id, cid })); } catch (e) { S.res = null; view.innerHTML = fail(e) + `<a href="#/search">Back to the search</a>`; return; }
  const total = h.rooms.reduce((a, r) => a + r.plans.reduce((b, p) => b + p.offers.length, 0), 0), lines = h.rooms.reduce((a, r) => a + r.plans.length, 0);
  view.innerHTML = `<a href="#/search">Back to all hotels</a><div class="head">${pic(h.image)}<div><h1>${esc(h.name)}</h1>${stars(h.stars)}<p class="quiet">${esc(h.address)}</p>
    ${h.codes > 1 ? `<button class="btn plain" id="same">Why are ${h.codes} TBO codes one hotel?</button>` : ""}
    <p class="small quiet" style="margin-top:10px">TBO's catalogue lists ${plural(h.static.names, "room name")} for this hotel. Canon reads them as ${plural(h.static.rooms, "room category", "room categories")}.</p></div></div>
    <div class="seg" role="group" aria-label="View"><button data-m="canon">Canon: ${plural(h.rooms.length, "category", "categories")}, ${plural(lines, "rate plan")}</button><button data-m="raw">As suppliers sent it: ${plural(total, "line")}</button></div><div id="rooms" style="margin-top:14px"></div>`;
  const NO_BED = "bed and view not stated", pick = h.rooms.map(() => ""), open = new Set();   // the bed and view a guest asks for, per category
  const plan = (p, i, j) => {
    const os = p.offers.filter(o => !pick[i] || o.version === pick[i]);
    if (!os.length) return "";
    const b = os[0], k = `${i}-${j}`, n = new Set(os.map(o => o.supplier)).size, free = p.cancel === "Free cancellation";
    const more = !open.has(k) ? "" : `<div class="offers"><table><tr><th>Supplier</th><th>Room name as sent</th><th>Terms as sent</th><th>Bed and view</th><th>Free until</th><th class="n">Price</th></tr>${os.slice(0, 25).map(o => `<tr><td>${esc(o.supplier)}</td><td class="mono">${esc(o.name)}</td><td>${o.sent ? esc(o.sent) : "in the room name"}</td><td>${esc(o.version)}</td><td>${o.until ? day(o.until) : ""}</td><td class="n">${usd(o.price)}</td></tr>`).join("")}</table>${os.length > 25 ? `<p class="small quiet">and ${n0(os.length - 25)} more</p>` : ""}</div>`;
    return `<div class="plan"><div><h4>${esc(p.meals)}</h4><p class="${free ? "free" : "quiet"}">${esc(p.cancel)}${b.until ? ` until ${day(b.until)}` : ""}</p></div>
      <div class="small quiet">${b.version === NO_BED ? "Bed and view not stated" : `This price: ${esc(b.version)}`}<br><button class="link" data-o="${k}" aria-expanded="${open.has(k)}">${plural(os.length, "offer")}${n > 1 ? ` from ${n} suppliers` : ""}</button></div>
      <b>${usd(b.price)}</b></div>${more}`;
  };
  const room = (r, i) => {
    const beds = [...new Set(r.plans.flatMap(p => p.offers.map(o => o.version)))].sort((a, b) => (a === NO_BED) - (b === NO_BED) || a.localeCompare(b));
    return `<section class="room"><header>${r.photo ? `<img class="rpic" loading="lazy" alt="" src="${esc(r.photo)}">` : ""}<div><h3>${esc(r.room)}</h3><p class="small quiet">${[size(r.sizes), `from ${usd(r.from)}`].filter(Boolean).join(" · ")}</p></div>${chip(r.verdict)}<button class="link" data-why="${i}">${r.merged > 1 ? `Why are ${n0(r.merged)} names one room?` : "How was this read?"}</button></header>
    ${beds.length > 1 ? `<div class="beds" role="group" aria-label="Bed and view">${["", ...beds].map(b => `<button class="${pick[i] === b ? "on" : ""}" data-bed="${i}" data-v="${esc(b)}">${esc(b || "Any bed or view")}</button>`).join("")}</div>` : ""}
    ${r.plans.map((p, j) => plan(p, i, j)).join("")}</section>`;
  };
  const draw = m => {
    for (const b of $$(".seg button")) b.classList.toggle("on", b.dataset.m === m);
    $("#rooms").innerHTML = m === "raw" ? `<div class="raw mono">${h.raw_names.map(x => `<div>${esc(x)}</div>`).join("")}</div>` : h.rooms.map(room).join("");
    for (const b of $$("[data-why]")) b.onclick = () => openWhy(h.cid, h.rooms[+b.dataset.why].family, h.name);
    for (const b of $$("[data-o]")) b.onclick = () => { const k = b.dataset.o; open.has(k) ? open.delete(k) : open.add(k); draw("canon"); $(`[data-o="${k}"]`).focus(); };
    for (const b of $$("[data-bed]")) b.onclick = () => { pick[+b.dataset.bed] = b.dataset.v; draw("canon"); };
  };
  for (const b of $$(".seg button")) b.onclick = () => draw(b.dataset.m);
  if ($("#same")) $("#same").onclick = () => hotelWhy(h);
  draw("canon");
}

// ---------------------------------------------------------------------------------------------- evidence
function show(html) {
  why.innerHTML = `<button class="btn plain close">Close</button>` + html;
  why.hidden = false;
  why.scrollTop = 0;
  $(".close", why).onclick = () => { why.hidden = true; };
  $(".close", why).focus();
}

function hotelWhy(h) {
  const T = { agrees: ["good", "phone or website agrees"], differs: ["names_only", "phone and website differ"], none: ["", "no phone or website to compare"] };
  show(`<h2 style="margin-top:0">Why these codes are one hotel</h2><p>The model saw the names, the map pins and the postcodes. Phone and website were kept from it and are used here to check it.</p>
    ${h.match.pairs.map(p => `<div class="part"><b>Code ${p.a} and code ${p.b}</b><div class="tags"><span class="tag">${n0(p.metres)} m apart</span><span class="tag">model: ${pct(p.p)} sure</span><span class="tag ${T[p.check][0]}">${T[p.check][1]}</span></div></div>`).join("")}
    <table><tr><th></th><th>Name</th><th>Address</th><th>Phone</th></tr>${h.match.codes.map((x, i) => `<tr><td>${i + 1}</td><td>${esc(x.name)}</td><td>${esc(x.address)}</td><td class="mono">${esc(x.phone)}</td></tr>`).join("")}</table>`);
}

async function openWhy(cid, family, hotel) {
  show(`<p class="wait">Collecting the evidence.</p>`);
  let e;
  try { e = await api("/api/evidence?" + new URLSearchParams({ cid, family })); } catch (x) { show(fail(x)); return; }
  const V = VERDICT[e.verdict], L = [];
  for (const [i, j, a, b] of e.against) L.push(`Wording ${i + 1} states ${n0(a)} sq ft, wording ${j + 1} states ${n0(b)} sq ft.`);
  for (const [, a, b] of e.inside) L.push(`“${a[1]}” states ${n0(a[0])} sq ft, “${b[1]}” states ${n0(b[0])} sq ft.`);
  for (const [i, j, kind, d] of e.links) L.push(kind === "photos" ? `Wording ${i + 1} and ${j + 1} share ${plural(d, "photo")}.` : `Wording ${i + 1} and ${j + 1} both state about ${n0(d)} sq ft.`);
  const part = (p, i) => `<div class="part"><b>${e.parts.length > 1 ? `Wording ${i + 1}` : plural(e.names, "supplier name")}</b>${p.size ? ` <span class="tag">${n0(p.size)} sq ft stated</span>` : ""}
    <ul>${p.names.map(x => `<li>${esc(x)}</li>`).join("")}</ul>${p.more ? `<p class="small quiet">and ${n0(p.more)} more</p>` : ""}${facts(p.facts)}
    ${p.photos.length ? `<div class="pics">${p.photos.map(u => `<figure class="${u.shared ? "shared" : ""}"><img loading="lazy" alt="room photo" src="${esc(u.url)}">${u.shared ? "<figcaption>shared</figcaption>" : ""}</figure>`).join("")}</div>` : ""}</div>`;
  show(`<p class="small quiet" style="margin:0">${esc(hotel)}</p><h2 style="margin:2px 0 0">${esc(e.title)}</h2><div class="verdict ${e.verdict}"><b>${V[0]}</b>${V[1]}</div>
    ${e.split_from ? `<p>The model had joined this with “${esc(e.split_from)}”. Sizes or photos spoke against it, so the rule split them.</p>` : ""}
    ${L.length ? `<ul>${L.slice(0, 8).map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}${e.parts.slice(0, 12).map(part).join("")}
    ${e.parts.length > 12 ? `<p class="small quiet">and ${e.parts.length - 12} more wordings</p>` : ""}`);
}

const RULE = { facts: "One category", photos: "One category", sizes: "One category", names_only: "One category. The model was sure enough; the setting decides how sure it must be", two_sizes: "One category, with the range of sizes shown", conflict: "Split into two categories" };
async function checkPage() {
  view.innerHTML = `<h1>Every case settles itself</h1><p class="wait">Loading.</p>`;
  let x, s;
  try { [x, s] = await Promise.all([api("/api/examples"), api("/api/scale")]); } catch (e) { view.innerHTML = fail(e); return; }
  const E = s.room_evidence, g = { ...E.all.groups, conflict: E.split_by_rule }, held = Object.values(s.tbo_hotels.by_threshold.at_99.held_back_by_the_guard).reduce((a, b) => a + b, 0), K = ["facts", "photos", "sizes", "names_only", "two_sizes", "conflict"];
  view.innerHTML = `<h1>Every case settles itself</h1><p>With millions of hotels nobody can review rooms by hand. Canon groups them by their names, photos and stated sizes check each group, and a fixed rule acts on the result.</p>
    <table><tr><th>What the check finds</th><th class="n">Rooms</th><th>What it means</th><th>What happens</th></tr>${K.map(k => `<tr><td>${chip(k)}</td><td class="n">${n0(g[k] || 0)}</td><td class="quiet">${VERDICT[k][1]}</td><td>${RULE[k]}</td></tr>`).join("")}
    <tr><td>${chip("vague")}</td><td class="n">${n0(E.names_without_a_stated_type)}<br><span class="quiet">names</span></td><td class="quiet">${VERDICT.vague[1]}</td><td>Own category, under the supplier's words</td></tr></table>
    <p class="small quiet" style="margin-top:12px">Hotels work the same way. ${plural(held, "pair")} of TBO codes scored high enough to join, but the addresses name another flat, tower or house number. They stay separate hotels.</p>
    ${K.filter(k => x[k]).reverse().map(k => `<h2>${VERDICT[k][0]}: examples</h2>${x[k].slice(0, k === "conflict" ? 12 : 5).map((q, i) => `<div class="q"><span><b>${esc(q.room)}</b> <span class="quiet">${esc(q.hotel)}</span><br><span class="small quiet">${plural(q.names, "name")} in ${plural(q.entries, "catalogue entry", "catalogue entries")}</span></span><button class="btn plain" data-k="${k}" data-q="${i}">Look at the evidence</button></div>`).join("")}`).join("")}`;
  for (const b of $$("[data-q]")) b.onclick = () => { const q = x[b.dataset.k][+b.dataset.q]; openWhy(q.cid, q.family, q.hotel); };
}

// ---------------------------------------------------------------------------------------------- try your own
const SAMPLE = ["Executive Suite with Breakfast", "EXEC STE - BB - NRF", "Executive Suite without breakfast", "Executive Suite (Refundable)", "STANDARD", "STNDRD", "STD", "Standard Room, 1 King Bed", "STD DBL RM CITY VIEW - BB - NRF", "Superior Twin Room", "SUP TWN RM W/ BREAKFAST", "SUPERIER ROOM, 2 TWIN BEDS, NON SMOKING", "Deluxe Room Sea View", "DLX KING SV",
  "Deluxe Suite", "One Bedroom Suite", "1 BR STE KING", "Two Bedroom Suite", "2BR Suite, Sea View", "Run of House", "Room"].join("\n");
function tryPage() {
  view.innerHTML = `<h1>Try your own names</h1><p>Paste room names from any suppliers, one per line. Canon reads them, groups them by category and then by meals and cancellation, and shows which word gave which fact.</p>
    <div class="two"><form id="t"><label class="small quiet">Hotel name (its own words are ignored in room names)<br><input class="text" name="hotel" style="width:100%;margin:4px 0 12px" value="Pearl Beach Hotel"></label>
    <textarea name="names" aria-label="Room names">${esc(SAMPLE)}</textarea><button class="btn" style="margin-top:10px">Group these names</button></form><div id="to"></div></div>`;
  const plans = r => {
    const P = new Map();
    for (const v of r.versions) for (const k of v.names) { const t = k.plan.filter(x => !/not stated/.test(x)).join(", "); P.set(t, [...(P.get(t) || []), { ...k, version: v.version }]); }
    return [...P].sort((a, b) => !a[0] - !b[0]).map(([t, ks]) => `<div class="read"><b>${esc(t || "Terms not in the name")}</b>${ks.map(k => `<div class="mono">${esc(k.name)} <span class="quiet">${esc(k.version)}</span></div>${facts(k.facts)}`).join("")}</div>`).join("");
  };
  const run = async e => {
    if (e) e.preventDefault();
    const f = $("#t");
    try {
      const r = await api("/api/try", { hotel: f.hotel.value, names: f.names.value.split("\n") });
      $("#to").innerHTML = `<p class="quiet">${plural(r.names, "name")}, ${plural(r.rooms.length, "room")}, ${ms(r.ms)} ms</p>` + r.rooms.map(x => `<section class="room"><header><h3>${esc(x.room)}</h3></header>${plans(x)}</section>`).join("");
    } catch (x) { $("#to").innerHTML = fail(x); }
  };
  $("#t").onsubmit = run;
  run();
}

// ---------------------------------------------------------------------------------------------- numbers
const row = L => `<tr>${L.map((x, i) => `<td class="${i ? "n" : ""}">${x}</td>`).join("")}</tr>`;
const grid = (H, rows) => `<table style="max-width:860px"><tr>${H.map((x, i) => `<th class="${i ? "n" : ""}">${x}</th>`).join("")}</tr>${rows.map(row).join("")}</table>`;
const meter = L => `<table style="max-width:820px"><tr><th>Method</th><th></th><th class="n">Average precision</th></tr>${L.map(([k, v, ours]) => `<tr><td>${esc(k)}</td><td><div class="meter ${ours ? "ours" : ""}"><i style="width:${100 * v}%"></i></div></td><td class="n">${v.toFixed(3)}</td></tr>`).join("")}</table>`;
const bars = o => Object.entries(o).filter(([, v]) => v.average_precision).map(([k, v]) => [k, v.average_precision, /^our/.test(k)]).sort((a, b) => b[1] - a[1]);

async function scalePage() {
  view.innerHTML = `<p class="wait">Loading.</p>`;
  let s;
  try { s = await api("/api/scale"); } catch (e) { view.innerHTML = fail(e); return; }
  const L = s.serve, R = s.room_group, K = s.scale, J = s.pair_llm;
  const look = J && (() => {
    const r = v => pct(J.results[v].recall_at_threshold), d = J.against_today["student_small, with cheap"].recall_at_threshold.range_95;
    return `<h2>The second look</h2><p>The first model is unsure about some pairs. Simple checks then compare address, brand and rival candidates, and a small language model that we trained ourselves reads both records. It runs on our own machine, offline. On ${n0(J.pairs)} test pairs:</p>
      ${grid(["At 95 % precision", "True matches found"], [["First model alone", r("today")], ["With the simple checks", r("cheap: fields and rivals")], ["With the checks and our language model", `<b>${r("student_small, with cheap")}</b>`]])}
      <p class="small quiet">The gain is ${(100 * d[0]).toFixed(1)} to ${(100 * d[1]).toFixed(1)} points (95 % range). Most of it comes from the simple checks.</p>`;
  })();
  const world = K && `<h2>Matching the world's hotels</h2><p>${n0(K.records.total)} real hotel records from ${K.records.countries} countries, matched on ${K.machine.cpu_threads} CPU threads without a GPU.</p>
    ${grid(["Records", "Pairs compared", "Time", "Records a second"], K.speed.filter(x => x.total_s).map(x => [`${n0(x.records)}${x.data === "real" ? "" : " <span class='tag sim'>partly simulated</span>"}${x.threads === 1 ? " on one thread" : ""}`, n0(x.pairs), x.total_s < 90 ? x.total_s.toFixed(1) + " s" : (x.total_s / 60).toFixed(1) + " min", n0(x.records_per_s)]))}
    <h2>Are two records one hotel?</h2><p>${n0(K.labels.test)} pairs from parts of the world the model never saw. The answers come from phone numbers and websites, which the model is not shown.</p>${meter(bars(Object.fromEntries(Object.entries(K.quality).filter(([k]) => k !== "ours, real training pairs only"))))}
    ${K.embedding_baseline?.sample_pairs ? `<p>On ${n0(K.embedding_baseline.sample_pairs)} of these pairs a downloaded language model (multilingual-e5-small) reaches ${K.embedding_baseline["multilingual-e5-small, distance-damped"].average_precision.toFixed(3)}, ours ${K.embedding_baseline["ours on the same pairs"].average_precision.toFixed(3)}.</p>` : ""}`;
  view.innerHTML = `<h1>Scale and accuracy</h1>
    <h2>Match real hotels now</h2><p>Real hotel records from OpenStreetMap and Overture Maps, matched from nothing on this computer while you watch. It uses the setting at which 95 % of the matches were right on test pairs. The language model read the uncertain pairs beforehand; the run looks its answers up.</p><button class="btn" id="go">Start</button><div id="race"></div>${look || ""}${world || ""}
    ${L ? `<h2>Merging at search time</h2><p>Measured on ${esc(L.cpu)}. All mappings are prepared offline, so a search only looks them up.</p>${grid(["Search", "Offers", "Typical", "Slowest 1%", "Searches a second"],
      [["TBO, all of Dubai", L.real_search], ["5 suppliers, 2,000 hotel answers", L.typical_2000_hotel_answers], ...L.simulated.map(x => [`${x.suppliers} suppliers, whole city`, x])].map(([k, v]) => [k, n0(v.offers), ms(v.p50_ms) + " ms", ms(v.p99_ms) + " ms", v.searches_per_second_per_core < 10 ? v.searches_per_second_per_core.toFixed(1) : n0(v.searches_per_second_per_core)]))}<p class="small quiet">Suppliers beyond TBO are simulated.</p>` : ""}
    ${R ? `<h2>Are two room names one room?</h2><p>${n0(R.pairs.test)} pairs from hotels the model never saw. The answers come from shared photos and equal sizes, not from names, and contain some errors.</p>${meter(bars(R.pairwise))}` : ""}`;
  $("#go").onclick = () => race(true);
  race(false);
}

let racing = false;
async function race(start) {
  if (racing) return;
  racing = true;
  try {
    let w = start ? await api("/api/world", {}) : await api("/api/world");
    while ($("#race")) {
      drawRace(w);
      if (!w.running) break;
      await new Promise(r => setTimeout(r, 250));
      w = await api("/api/world");
    }
  } catch (e) { if ($("#race")) $("#race").innerHTML = fail(e); }
  racing = false;
}
function drawRace(w) {
  if (!w.stages) return;
  $("#go").disabled = w.running;
  $("#go").textContent = w.running ? "Running" : "Run again";
  const line = x => `<tr><td>${esc(x.text)}</td><td class="n">${x.seconds.toFixed(1)} s</td></tr>`;
  $("#race").innerHTML = (w.error ? fail({ message: w.error }) : "") + (w.seconds ? `<div class="sum"><div><b>${n0(w.records)}</b><span>hotel records</span></div><div><b>${n0(w.pairs)}</b><span>pairs compared</span></div>
    <div><b>${n0(w.joined)}</b><span>matches between the two sources${w.found ? `, ${n0(w.found)} of them found by the second look` : ""}</span></div><div><b>${w.seconds.toFixed(1)} s</b><span>from names to answers</span></div></div>` : "")
    + `<table style="max-width:760px">${w.stages.map(line).join("")}${w.running ? `<tr><td class="quiet">${esc(w.stage)}</td><td></td></tr>` : ""}</table>`
    + (w.found ? `<p>Without the second look there are ${n0(w.without)} matches. It adds ${n0(w.found)} and drops ${n0(w.dropped)}.</p>` : "")
    + (w.second?.length ? `<h3 style="margin:18px 0 4px">Some matches that only the second look found</h3><table><tr><th>Overture</th><th>OpenStreetMap</th><th class="n">Apart</th><th class="n">First model</th><th class="n">Second look</th><th></th></tr>${w.second.map(x => `<tr><td>${esc(x.a)}</td><td>${esc(x.b)}</td><td class="n">${n0(x.metres)} m</td><td class="n">${pct(x.p)}</td><td class="n">${pct(x.z)}</td>
      <td><a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${x.lat}&mlon=${x.lon}#map=17/${x.lat}/${x.lon}">map</a></td></tr>`).join("")}</table>` : "")
    + (w.examples ? `<h3 style="margin:18px 0 4px">Some of the matches that are spelled differently</h3><table><tr><th>Overture</th><th>OpenStreetMap</th><th class="n">Apart</th><th class="n">Model</th><th></th></tr>${w.examples.map(x => `<tr><td>${esc(x.a)}</td><td>${esc(x.b)}</td><td class="n">${n0(x.metres)} m</td><td class="n">${pct(x.p)}</td>
      <td><a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${x.lat}&mlon=${x.lon}#map=17/${x.lat}/${x.lon}">map</a></td></tr>`).join("")}</table>` : "");
}

const PAGES = { search: searchPage, check: checkPage, try: tryPage, scale: scalePage, hotel: hotelPage };
function go() {
  const [, p = "search", a] = location.hash.split("/");
  why.hidden = true;
  for (const t of $$("[data-tab]")) t.classList.toggle("on", t.dataset.tab === (p === "hotel" ? "search" : p));
  (PAGES[p] || searchPage)(a && decodeURIComponent(a));
  scrollTo(0, 0);
}
addEventListener("hashchange", go);
addEventListener("keydown", e => { if (e.key === "Escape") why.hidden = true; });
api("/api/status").then(s => { $("#status").textContent = `${n0(s.hotels)} TBO codes (${n0(s.pinned)} with a map pin), ${n0(s.canonical)} hotels, ${n0(s.names)} room names`; }).catch(() => {});
go();
