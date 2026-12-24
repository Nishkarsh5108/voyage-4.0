// 03 · How it works. A sticky stage with one beat per step; each beat draws real output of canon/ from data/story.json.
// Step progress (0..1 while a step scrolls past) drives what each beat shows, so the reader controls the pace.

import { $, $$, esc, clamp, ease, fmt, reduced, srcBadge, shapeOf, drawMark, projector } from "./util.js";
import { chips } from "./try.js";

export function initStory(S, N) {
  const stage = $("#storyStage"), steps = $$("#story .step");
  const beats = { blocking: blockingBeat(S), evidence: evidenceBeat(S), second: secondBeat(S, N), guards: guardsBeat(S), names: namesBeat(S), list: listBeat(S), plans: plansBeat(S), proof: proofBeat(N), search: searchBeat(N) };
  let active = null;
  function activate(name) {
    if (name === active) return;
    $$(".beat", stage).forEach(b => b.classList.toggle("on", b.dataset.beat === name));
    active = name; if (beats[name].enter) beats[name].enter();
  }
  function onScroll() {
    const mid = innerHeight * (innerWidth < 960 ? 0.8 : 0.55);
    let cur = steps[0], p = 0;
    for (const s of steps) { const r = s.getBoundingClientRect(); if (r.top <= mid) { cur = s; p = clamp((mid - r.top) / Math.max(1, r.height)); } }
    activate(cur.dataset.beat);
    if (beats[active].progress) beats[active].progress(p);
  }
  addEventListener("scroll", onScroll, { passive: true });
  addEventListener("resize", () => { for (const b of Object.values(beats)) b.resize && b.resize(); onScroll(); });
  onScroll();
}

function hidpi(cv) {
  const dpr = Math.min(devicePixelRatio || 1, 2), w = cv.clientWidth, h = cv.clientHeight;
  cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  const ctx = cv.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); return { ctx, w, h, dpr };
}
function rng(seed) { let s = seed >>> 0; return () => ((s = Math.imul(s ^ (s >>> 15), 2246822507) ^ Math.imul(s ^ (s >>> 13), 3266489909), (s ^= s >>> 16) >>> 0) / 4294967296); }

// =====================================================================================================  3.1 candidates
function blockingBeat(S, N) {
  const B = S.blocking, cv = $("#cvBlocking"), cap = $("#blkCap"), cnt = $("#blkCount");
  const n = B.lat.length, total = n * (n - 1) / 2;
  const P = projector((B.box.s + B.box.n) / 2);
  let G = null, haze = null, hazeShown = 0, order = null, p = 0;
  // shuffled order of all pairs so the haze builds up evenly
  function buildOrder() {
    order = new Uint32Array(total); let k = 0;
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) order[k++] = i * n + j;
    const r = rng(7); for (let i = order.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); const t = order[i]; order[i] = order[j]; order[j] = t; }
  }
  const deg = new Array(n).fill(0); B.cand.forEach(([a, b]) => { deg[a]++; deg[b]++; });
  const focus = deg.indexOf(Math.max(...deg));
  function geom() {
    G = hidpi(cv);
    const pad = 46, top = 44, w = G.w - 2 * pad, h = G.h - top - 70;
    const x0 = P.x(B.box.w), x1 = P.x(B.box.e), y0 = P.y(B.box.s), y1 = P.y(B.box.n);
    const sc = Math.min(w / (x1 - x0), h / (y1 - y0));
    const ox = pad + (w - (x1 - x0) * sc) / 2, oy = top + (h - (y1 - y0) * sc) / 2 + (y1 - y0) * sc;
    G.sc = sc; G.xy = B.lat.map((la, i) => [ox + (P.x(B.lon[i]) - x0) * sc, oy - (P.y(la) - y0) * sc]);
    G.kmPx = sc * (1 / 111.32); // 1 km in pixels (degrees of latitude)
    haze = document.createElement("canvas"); haze.width = cv.width; haze.height = cv.height;
    const hc = haze.getContext("2d"); hc.setTransform(G.dpr, 0, 0, G.dpr, 0, 0); hc.strokeStyle = "rgba(21,20,15,.022)"; hc.lineWidth = .6; hazeShown = 0;
  }
  function growHaze(k) {
    if (!order) buildOrder();
    const hc = haze.getContext("2d");
    if (k < hazeShown) { hc.setTransform(1, 0, 0, 1, 0, 0); hc.clearRect(0, 0, haze.width, haze.height); hc.setTransform(G.dpr, 0, 0, G.dpr, 0, 0); hazeShown = 0; }
    for (let s = hazeShown; s < k; s += 4000) {
      hc.beginPath();
      for (let q = s; q < Math.min(k, s + 4000); q++) { const v = order[q], i = Math.floor(v / n), j = v % n; hc.moveTo(G.xy[i][0], G.xy[i][1]); hc.lineTo(G.xy[j][0], G.xy[j][1]); }
      hc.stroke();
    }
    hazeShown = k;
  }
  function draw() {
    if (!G) geom();
    const { ctx, w, h } = G; ctx.clearRect(0, 0, w, h);
    const f1 = clamp(p / 0.42), f2 = ease(clamp((p - 0.48) / 0.3));
    if (f2 < 1) { growHaze(Math.round(total * (reduced() ? (p < 0.48 ? 1 : 0) : f1))); ctx.globalAlpha = 1 - f2; ctx.drawImage(haze, 0, 0, w, h); ctx.globalAlpha = 1; }
    if (f2 > 0) {
      // the 1 km search radius around one listing
      const [fx, fy] = G.xy[focus];
      ctx.save(); ctx.globalAlpha = f2; ctx.setLineDash([3, 4]); ctx.strokeStyle = "#15140f"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.arc(fx, fy, G.kmPx, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = "#15140f"; ctx.font = "500 10px 'Plex Mono', monospace"; ctx.fillText("1 km", fx + G.kmPx * .72 + 4, fy - G.kmPx * .72);
      for (const [a, b, g] of B.cand) {
        const [x1, y1] = G.xy[a], [x2, y2] = G.xy[b], isFocus = a === focus || b === focus;
        if (g & 1) { ctx.strokeStyle = isFocus ? "rgba(21,20,15,.95)" : "rgba(21,20,15,.42)"; ctx.lineWidth = isFocus ? 1.3 : .7; ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); }
        if (g & 2) {
          const mx = (x1 + x2) / 2, my = (y1 + y2) / 2, dx = x2 - x1, dy = y2 - y1;
          ctx.strokeStyle = isFocus ? "rgba(255,79,0,1)" : "rgba(255,79,0,.62)"; ctx.lineWidth = isFocus ? 1.6 : .9; ctx.beginPath(); ctx.moveTo(x1, y1);
          ctx.quadraticCurveTo(mx - dy * .14, my + dx * .14, x2, y2); ctx.stroke();
        }
      }
      ctx.restore();
    }
    ctx.fillStyle = "#15140f";
    B.lat.forEach((_, i) => drawMark(ctx, shapeOf(S.sources[B.src[i]]), G.xy[i][0], G.xy[i][1], i === focus && f2 > 0 ? 4.5 : 2.4));
    if (f2 > 0.4) {
      const [fx, fy] = G.xy[focus]; ctx.font = "500 11px 'Plex Mono', monospace"; ctx.fillStyle = "rgba(239,235,225,.9)";
      const t = B.name[focus]; const tw = ctx.measureText(t).width; ctx.fillRect(fx + 8, fy - 18, tw + 8, 15); ctx.fillStyle = "#15140f"; ctx.fillText(t, fx + 12, fy - 7);
    }
    const geoN = B.cand.filter(c => c[2] & 1).length, nameN = B.cand.filter(c => c[2] & 2).length;
    if (f2 < 0.5) { cap.textContent = "Dubai Marina · every pair"; cnt.textContent = `${fmt.int(Math.round(total * f1))} of ${fmt.int(total)} comparisons · ${n} listings`; }
    else { cap.textContent = "Dubai Marina · candidate pairs only"; cnt.textContent = `${fmt.int(B.cand.length)} candidates · ${(B.cand.length / n).toFixed(1)} per listing here`; }
    $("#blkLegend").innerHTML = f2 > 0.3 ? `<div class="readout" style="padding:8px 10px"><div style="display:grid;grid-template-columns:44px 1fr;gap:6px 10px;align-items:center;font:400 11px/1.3 var(--mono)">
      <svg width="44" height="8"><line x1="0" y1="4" x2="44" y2="4" stroke="#15140f" stroke-width="1.2"/></svg><span>nearest on the map · ${fmt.int(geoN)} pairs</span>
      <svg width="44" height="10"><path d="M0 9Q22 -3 44 9" fill="none" stroke="#ff4f00" stroke-width="1.3"/></svg><span>most alike by name nearby · ${fmt.int(nameN)} pairs</span></div></div>` : "";
  }
  return { progress(v) { p = v; draw(); }, enter() { draw(); }, resize() { G = null; if ($("#storyStage .beat[data-beat=blocking]").classList.contains("on")) draw(); } };
}

// =====================================================================================================  3.2 evidence
const SAYS = {
  dist_m: "distance", log_dist: "distance, finer", tok_cos: "shared words", tok_contain: "one name inside the other", tri_cos: "shared letters", tri_contain: "letters of one in the other",
  tok_unmatched_min: "unmatched words, fewer side", tok_unmatched_max: "unmatched words, weight", tok_unmatched_top_min: "rarest unmatched, fewer side", tok_unmatched_top_max: "rarest unmatched word",
  tok_matched_weight: "matched words, weight", tok_matched_top: "rarest matched word", n_tok_min: "shorter name, words", n_tok_max: "longer name, words", number_conflict: "numbers differ",
  type_conflict: "hotel against flats", postcode_eq: "same postcode", rank_name: "rank among names", rank_geo: "rank among neighbours", density: "hotels around", coord_decimals_min: "pin precision",
};
const TAB = { joined: "Joined", held: "Held back", apart: "Kept apart" };
const END = {
  joined: "Sure enough: the two become one hotel.", held: "A high score, but only one name says apartments. Hotels often run both side by side, so a rule keeps them apart.",
  apart: "Next door and partly alike, but the words that do not match weigh too much.",
};

function evidenceBeat(S) {
  const root = $("#evidenceBeat"); let sel = 0, drawn = false;
  function render() {
    const p = S.pairs[sel], f = p.f;
    const top = Object.entries(p.contrib).sort((x, y) => Math.abs(y[1]) - Math.abs(x[1])).slice(0, 7), mx = Math.max(...top.map(x => Math.abs(x[1])));
    const read = (k, v, sub) => `<div class="readout"><div class="k"><span>${k}</span></div><div class="v num">${v}</div><div class="sub">${sub}</div></div>`;
    root.innerHTML = `<div class="ev2">
      <div class="seg">${S.pairs.map((q, i) => `<button type="button" class="${i === sel ? "on" : ""}" data-i="${i}">${TAB[q.verdict]}</button>`).join("")}</div>
      <div class="ev2-pair">${[p.a, p.b].map(r => `<div>${srcBadge(r.src)}<div class="raw">${esc(r.name)}</div></div>`).join("")}</div>
      <div class="ev2-read">${read("Distance", Math.round(f.dist_m) + "<small>m</small>", "between the two pins")}${read("Shared words", fmt.pct0(f.tok_cos), "weighed by rarity nearby")}${read("Left unmatched", f.tok_unmatched_max.toFixed(1), "weight of the words only one name has")}</div>
      <div class="label ink">What moved the score</div>
      <div class="shap">${top.map(([k, v]) => `<span class="fn">${esc(SAYS[k] || k)}</span><span class="bar"><i class="${v < 0 ? "neg" : ""}" style="${v >= 0 ? "left" : "right"}:50%;width:${Math.abs(v) / mx * 50}%"></i></span><span class="fv">${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}</span>`).join("")}</div>
      <div class="ev2-score"><div class="track"><span class="join" style="left:${S.t_join * 100}%"><em>joins from ${S.t_join.toFixed(2)}</em></span><i class="${p.verdict}" data-x="${p.p * 100}%" style="left:0"></i></div>
        <p><b class="num">${p.p.toFixed(2)}</b> ${END[p.verdict]}</p></div></div>`;
    $$("button", root).forEach(b => b.addEventListener("click", () => { sel = +b.dataset.i; render(); }));
    setTimeout(() => { const i = $(".track i", root); i.style.left = i.dataset.x; }, reduced() ? 0 : 60);
  }
  return { enter() { if (!drawn) { render(); drawn = true; } } };
}

// =====================================================================================================  3.3 the second look
const AGAIN = [["Joined.", "Two alphabets. The second look also reads the other names a source gives."], ["Joined.", "One name is shorter, but brand and street agree."],
               ["Taken apart.", "A lounge inside the hotel is not the hotel."], ["Taken apart.", "Neither is its gym."],
               ["Still two hotels.", "The second look would join them. The rules of the next step have the last word."]];
function secondBeat(S, N) {
  const root = $("#secondBeat"), X = N.second;
  const side = r => `<div>${srcBadge(r.src)}<span class="raw">${esc(r.name)}</span><small>${esc([r.also && "also: " + r.also, r.street].filter(Boolean).join(" · ") || "no address given")}</small></div>`;
  root.innerHTML = `<div class="guards again"><div class="ag-h"><b class="num">${fmt.int(X.read)}</b> uncertain pairs between Overture and OpenStreetMap read again in Dubai: <b class="num">${X.won}</b> joined, <b class="num">${X.lost}</b> taken apart</div>
    ${S.second.map((r, i) => `<div class="gd ${r.verdict}">${side(r.a)}<div class="ag-s"><span class="num">${r.p.toFixed(2)}</span><i></i><span class="num">${r.z.toFixed(2)}</span><small>${r.m} m apart</small></div>${side(r.b)}<p><b>${AGAIN[i][0]}</b> ${AGAIN[i][1]}</p></div>`).join("")}
    <p class="tiny">Left the first model's score, right the score after the second look. Real pairs, picked as examples.</p></div>`;
  const rows = $$(".gd", root);
  const show = v => rows.forEach((r, i) => r.classList.toggle("in", v * 1.6 * rows.length >= i || reduced()));
  return { progress: show, enter() { show(0); } };
}

// =====================================================================================================  3.4 guards
const WHY = {
  number: ["Different numbers", "Two buildings of one complex."], serviced: ["Hotel against residences", "Same brand, same street, two front desks."],
  unit: ["Single flats", "Operators list dozens of near-identical flats in one tower."], no_name: ["No real name", "One of them only says what kind of place it is."],
  tower: ["Two towers in the address", "The names agree to the letter. The addresses do not."],
};
function guardsBeat(S) {
  const root = $("#guardsBeat"), c = S.chain;
  const side = (n, a) => `<div><span class="raw">${esc(n)}</span>${a ? `<small>${esc(a)}</small>` : ""}</div>`;
  root.innerHTML = `<div class="guards">${S.guards.map(g => `<div class="gd">${side(g.a, g.aa)}<span class="cut"></span>${side(g.b, g.ab)}<p><b>${WHY[g.why][0]}.</b> ${WHY[g.why][1]}</p></div>`).join("")}
    <div class="gd yes">${side(c.a, c.aa)}<span class="tie"></span>${side(c.b, c.ab)}<p><b>Joined.</b> A chain's label in front of the hotel's own name, at one street number.</p></div></div>`;
  const rows = $$(".gd", root);
  const show = v => rows.forEach((r, i) => r.classList.toggle("in", v * 1.5 * rows.length >= i || reduced()));
  return { progress: show, enter() { show(0); } };
}

// =====================================================================================================  3.5 one name
function namesBeat(S) {
  const root = $("#namesBeat");
  const lane = (cls, t, sub, x) => `<div class="nl ${cls}"><div class="label ink">${t}</div><div class="nl-v">${esc(x)}</div><small>${sub}</small></div>`;
  const offer = n => [...new Set([...n.tokens.filter(t => t.lane === "offer" && t.means !== "offer text").map(t => t.means), ...n.offer.map(o => o.toLowerCase())])].join(", ");
  root.innerHTML = `<div class="nms">${S.names.map(n => `<div class="nm1"><div class="nm1-raw raw">${chips(n.tokens)}</div>
    <div class="nm1-l">${lane("room", "Room", "what the guest books", n.room)}${lane("version", "Version", "always shown", n.version)}${lane("offer", "Offer", "stays with the price", offer(n))}</div></div>`).join("")}</div>`;
  const rows = $$(".nm1", root);
  const show = v => rows.forEach((r, i) => r.classList.toggle("in", v * 4.2 >= i + .35 || reduced()));
  return { progress: show, enter() { show(0); } };
}

// =====================================================================================================  3.6 a hotel's list
function listBeat(S) {
  const root = $("#listBeat"), L = S.list, flat = L.rooms.flatMap((r, ri) => r.versions.flatMap(v => v.names.map(n => ({ n, ri }))));
  const order = L.names.map(x => flat.find(q => q.n.name === x));
  $("#listCap").textContent = `${L.hotel} · ${L.names.length} names, ${L.rooms.filter(r => r.stated).length} rooms`;
  const versions = r => r.versions.map(v => esc(v.version)).filter(v => !v.includes("not stated")).join(" · ") || "one version";
  return linkBeat(root, order.map(q => `<div class="raw" data-r="${q.ri}">${chips(q.n.tokens)}</div>`),
    L.rooms.map((r, i) => `<div class="${r.stated ? "" : "vague"}" data-r="${i}"><b>${esc(r.room)}</b><small>${r.stated ? versions(r) : "shown as sent, never guessed"}</small></div>`));
}

// left rows run into the right row with the same number, one after the other as the reader scrolls
function linkBeat(root, left, right, head = "") {
  root.innerHTML = `<div class="lst"><div class="lst-a">${left.join("")}</div><svg aria-hidden="true"></svg><div class="lst-b">${head}${right.join("")}</div></div>`;
  const A = $$(".lst-a > div", root), B = $$(".lst-b > div[data-r]", root), svg = $("svg", root);
  let p = 0;
  function draw() {
    const box = svg.getBoundingClientRect(), w = box.width; if (!w) return;
    svg.setAttribute("viewBox", `0 0 ${w} ${box.height}`);
    const shown = reduced() ? A.length : Math.floor(p * 1.35 * A.length);
    const y = e => { const r = e.getBoundingClientRect(); return r.top + r.height / 2 - box.top; };
    svg.innerHTML = A.slice(0, shown).map(a => { const r = +a.dataset.r, y1 = y(a), y2 = y(B[r]);
      return `<path d="M0 ${y1}C${w * .5} ${y1} ${w * .5} ${y2} ${w} ${y2}" class="${B[r].classList.contains("vague") ? "vague" : ""}"/>`; }).join("");
    A.forEach((a, i) => a.classList.toggle("in", i < shown));
    B.forEach((b, r) => b.classList.toggle("in", A.some((a, i) => i < shown && +a.dataset.r === r)));
  }
  return { progress(v) { p = v; draw(); }, enter: draw, resize: draw };
}

// =====================================================================================================  3.7 one category, its rate plans
function plansBeat(S) {
  const L = S.plans, at = i => L.plans.findIndex(p => p.offers.includes(i));
  return linkBeat($("#plansBeat"), L.offers.map((o, i) => `<div class="raw" data-r="${at(i)}"><small>${o.supplier}</small> ${chips(o.tokens)}<small class="sent">${o.sent ? "sent as " + esc(o.sent) : "terms only in the name"} · ${fmt.int(o.price)}</small></div>`),
    L.plans.map((p, i) => `<div class="pl" data-r="${i}"><span><b>${esc(p.meals)}</b><small>${esc(p.cancel)} · ${p.offers.length} offer${p.offers.length > 1 ? "s" : ""}</small></span><strong class="num">${fmt.int(p.from)}</strong></div>`),
    `<h4>${esc(L.room)}</h4>`);
}

// =====================================================================================================  3.8 what backs each room
function proofBeat(N) {
  const V = { ...N.rooms.verdicts, conflict: N.rooms.split }, EACH = 50;
  const kinds = [["facts", "Every name states the same facts"], ["photos", "Worded differently, shared photos prove it"], ["sizes", "Worded differently, the stated sizes agree"],
                 ["names_only", "Worded differently, nothing to check with"], ["two_sizes", "Same words, two sizes stated: one room, the range is shown"],
                 ["conflict", "Worded differently, evidence against: split again"]];
  const cells = kinds.flatMap(([k]) => Array(Math.max(1, Math.round(V[k] / EACH))).fill(k));
  $("#proofBeat").innerHTML = `<div class="prf"><div class="waffle">${cells.map(k => `<i class="${k}"></i>`).join("")}</div>
    <div class="prf-k">${kinds.map(([k, t]) => `<div><i class="${k}"></i><b class="num">${fmt.int(V[k])}</b><span>${t}</span></div>`).join("")}</div>
    <p class="tiny">One square is about ${EACH} rooms. Another ${fmt.int(V.single)} rooms have a single name, so nothing was joined.</p></div>`;
  const I = $$(".waffle i"); let last = -1;
  function show(v) { const k = reduced() ? I.length : Math.round(clamp(.12 + v * 1.4) * I.length); if (k === last) return; last = k; I.forEach((c, i) => c.classList.toggle("in", i < k)); }
  return { progress: show, enter() { show(0); } };
}

// =====================================================================================================  3.9 search time
function searchBeat(N) {
  const R = N.search.rows, root = $("#searchBeat"), mx = Math.max(...R.map(r => r.ms));
  const box = (t, xs) => `<div class="label ink">${t}</div><ol>${xs.map(x => `<li>${x}</li>`).join("")}</ol>`;
  root.innerHTML = `<div class="sch"><div class="sch-f"><div>${box("Offline, when a catalogue arrives", ["Which codes are one hotel", "Which names are one room", "Photos and sizes check it"])}</div>
      <div class="arrow"><span>two plain tables</span></div><div class="on">${box("Online, at every search", ["Look up the hotel", "Look up the room", "Add the offer to its rate plan, sort by price"])}</div></div>
    <div class="sch-b">${R.map(r => `<div class="sb"><span><b>${r.suppliers} supplier${r.suppliers > 1 ? "s" : ""}</b><small>${fmt.int(r.offers)} offers${r.real ? ", a real search" : ""}</small></span><span class="t ${r.real ? "" : "sim"}"><i data-w="${r.ms / mx * 100}"></i></span><b class="num">${fmt.ms(r.ms)}</b></div>`).join("")}</div>
    <p class="tiny">Median, from all suppliers' answers to a finished first page. Waiting for the suppliers is not included. The rules read a new room name once: the first time, the real search takes ${fmt.ms(N.search.first_ms)}. Hatched: suppliers beyond TBO are simulated with real hotels and room names.</p></div>`;
  const show = v => $$(".sb i", root).forEach((b, i) => { b.style.width = (reduced() ? 1 : ease(clamp(v * 2.6 - i * .22))) * b.dataset.w + "%"; });
  return { progress: show, enter() { show(0); } };
}
