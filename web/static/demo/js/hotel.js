import { $, $$, api, APP, clamp, coloured, dayShort, esc, fail, n0, plural, size, stars, usd, verdict } from "./base.js";
import { Chart } from "./chart.js";
import { Loom } from "./loom.js";
import { S } from "./search.js";
import { hotelWhy, openWhy } from "./why.js";

const NO_BED = "bed and view not stated";

/** The page was loaded anew: run the last search again, then show the hotel. TBO is not asked again by itself. */
function again(view, cid) {
  const f = { ...S.form, ...JSON.parse(sessionStorage.getItem("search") || "{}") };
  let alive = true, leave = null;
  if (f.mode === "live") { location.hash = "#/search"; return null; }
  view.innerHTML = `<p class="stay wait">Running the last search again.</p>`;
  api("/api/search?" + new URLSearchParams(f)).then(r => { if (alive) { Object.assign(S.form, f); S.res = r; leave = hotelPage(view, cid); } }).catch(() => { if (alive) location.hash = "#/search"; });
  return () => { alive = false; leave?.(); };
}

export function hotelPage(view, cid) {
  if (!S.res) return again(view, cid);
  const card = S.res.cards.find(c => c.cid === cid);
  view.innerHTML = `<article class="stay"><header class="bill"><div><a class="link back" href="#/search">Back to the chart</a><h1>${esc(card?.name || "")}</h1><p class="ad">${card ? stars(card.stars) + " " + esc(card.address) : ""}</p><p class="cat"></p></div><div class="place"></div></header><div class="turn" role="group" aria-label="View"></div><div class="work" data-mode="canon"></div></article>`;
  let loom = null, chart = null, alive = true, off = [];
  const work = $(".work", view), fit = [];
  if (card) {
    const place = $(".place", view);
    place.innerHTML = `<div class="chart"></div>${card.image ? `<img alt="" src="${esc(card.image)}">` : ""}`;
    const im = $("img", place), aim = () => { if (alive && chart.map) { const x = place.classList.contains("photo") ? .31 * place.clientWidth : 0; chart.moved = true; chart.go({ s: 9000, cx: card.lon * chart.kx - x / 9000, cy: card.lat }, false); } };
    if (im) { im.onload = () => { place.classList.add("photo"); aim(); }; im.onerror = () => im.remove(); }
    chart = new Chart($(".chart", place), { live: false });
    chart.load(S.res.city).then(() => { if (!alive) return; chart.setHotels([card]); chart.hot = 0; aim(); });
  }
  api("/api/hotel?" + new URLSearchParams({ search: S.res.id, cid })).then(h => { if (alive) draw(h); })
    .catch(e => { if (!alive) return; S.res = null; work.innerHTML = `<div class="lost">${fail(e)}<a class="link" href="#/search">Search again</a></div>`; });

  function draw(h) {
    const total = h.lines.length, plans = h.rooms.reduce((a, r) => a + r.plans.length, 0);
    $("h1", view).textContent = h.name; $(".ad", view).innerHTML = `${stars(h.stars)} ${esc(h.address)}`;
    const long = h.name.length; $("h1", view).style.setProperty("--k", long > 44 ? .56 : long > 28 ? .74 : 1);
    $(".cat", view).innerHTML = `${!h.static.names ? "TBO's catalogue lists no room names for this hotel. The rules read them as they come in." : `${APP.open ? "The suppliers' lists hold" : "TBO's catalogue lists"} ${plural(h.static.names, "room name")} for this hotel. Canon reads them as ${plural(h.static.rooms, "room category", "room categories")}.`}${APP.open ? " The hotel is real; its rooms and prices here are invented." : ""}${h.codes > 1 ? ` <button class="link" id="same">Why are ${h.codes} ${APP.open ? "listings" : "TBO codes"} one hotel?</button>` : ""}`;
    if (h.codes > 1) $("#same", view).onclick = () => hotelWhy(h);
    $(".turn", view).innerHTML = `<button data-m="raw">As suppliers sent it<span>${plural(total, "line")}</span></button><button data-m="canon">Canon<span>${plural(h.rooms.length, "category", "categories")}, ${plural(plans, "rate plan")}</span></button>`;

    // ---------------------------------------------------------------------------------- Canon's side: rooms, and one fare line per meals and cancellation
    const all = h.lines.map(l => l[3]), lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1;
    const pick = h.rooms.map(() => ""), open = new Set();                         // the bed and view a guest asks for, per category; the fares whose offers are shown
    const strip = os => `<svg class="strip" viewBox="0 0 120 14" preserveAspectRatio="none" aria-hidden="true"><path d="M0 13.5H120"/><path class="t" style="stroke-opacity:${clamp(5 / Math.sqrt(os.length * 2), .3, .8)}" d="${os.slice(1).map(o => `M${(1 + 118 * (o.price - lo) / span).toFixed(1)} 5V13`).join("")}"/><path class="b" d="M${(1 + 118 * (os[0].price - lo) / span).toFixed(1)} 0V13"/></svg>`;
    const fare = (p, i, j) => {
      const os = p.offers.filter(o => !pick[i] || o.version === pick[i]); if (!os.length) return "";
      const b = os[0], k = `${i}-${j}`, n = new Set(os.map(o => o.supplier)).size, on = open.has(k);
      return `<button class="fare" data-o="${k}" aria-expanded="${on}"><span class="ml">${esc(p.meals)}</span><span class="cn">${esc(p.cancel)}${b.until ? ` <small>until ${dayShort(b.until)}</small>` : ""}</span><span class="bd">${b.version === NO_BED ? "<small>bed and view not stated</small>" : esc(b.version)}</span><span class="of"><small>${plural(os.length, "offer")}${n > 1 ? `, ${n} suppliers` : ""}</small>${strip(os)}</span><b>${usd(b.price)}</b></button>
        ${on ? `<div class="offers"><table><tr><th>Supplier</th><th>Room name as sent</th><th>Terms as sent</th><th>Bed and view</th><th>Free until</th><th class="n">Price</th></tr>${os.slice(0, 25).map(o => `<tr><td>${o.supplier === "tbo" ? "TBO" : esc(o.supplier)}</td><td class="mono">${coloured(o.name, h.words[o.name])}</td><td>${o.sent ? esc(o.sent) : "in the room name"}</td><td>${esc(o.version)}</td><td>${o.until ? dayShort(o.until) : ""}</td><td class="n">${usd(o.price)}</td></tr>`).join("")}</table>${os.length > 25 ? `<p class="quiet">and ${n0(os.length - 25)} more</p>` : ""}</div>` : ""}`;
    };
    const room = (r, i) => {
      const beds = [...new Set(r.plans.flatMap(p => p.offers.map(o => o.version)))].sort((a, b) => (a === NO_BED) - (b === NO_BED) || a.localeCompare(b));
      return `<header>${r.photo ? `<img alt="" src="${esc(r.photo)}">` : ""}<div><h2>${esc(r.room)}</h2><p>${verdict(r.verdict)}${r.sizes.length ? `<span>${size(r.sizes)}</span>` : ""}<button class="link" data-why="${i}">${r.merged > 1 ? `Why are ${n0(r.merged)} names one room?` : "How was this read?"}</button></p></div></header>
        ${beds.length > 1 ? `<div class="beds" role="group" aria-label="Bed and view">${["", ...beds].map(b => `<button data-bed="${i}" data-v="${esc(b)}" aria-pressed="${pick[i] === b}">${esc(b || "Any bed or view")}</button>`).join("")}</div>` : ""}
        ${r.plans.map((p, j) => fare(p, i, j)).join("")}`;
    };
    work.innerHTML = `<p class="cap">${total > 1 ? `All ${n0(total)} lines, in the order they came in.${total > 40 ? " <span>Point at one to read it.</span>" : ""}` : "The one line that came in."}</p><canvas aria-hidden="true"></canvas><div class="rooms">${h.rooms.map((r, i) => `<section class="room" data-i="${i}" style="--i:${Math.min(i, 8)}">${room(r, i)}</section>`).join("")}</div>
      <ol class="sheet${total > 34 ? " two" : ""}">${h.lines.map(([s, name, terms, price]) => `<li><i>${s || APP.open ? "supplier " + String(s + 1).padStart(2, "0") : "TBO"}</i><span title="${esc(name)}">${esc(name)}</span><em>${esc(terms)}</em><b>${n0(price)}</b></li>`).join("")}</ol>`;

    // ---------------------------------------------------------------------------------- the threads need to know where every fare stands
    let where = [];
    const measure = () => {
      const top = work.getBoundingClientRect().top;
      where = $$(".room", work).map(el => { const H = $("h2", el).getBoundingClientRect(), t = { y: H.top + H.height / 2 - top, box: el.getBoundingClientRect(), p: {} }; t.top = t.box.top - top; t.end = t.box.bottom - top; for (const f of $$(".fare", el)) { const r = f.getBoundingClientRect(); t.p[+f.dataset.o.split("-")[1]] = r.top + r.height / 2 - top; } return t; });
      loom.wake();
    };
    loom = new Loom(work, $("canvas", work), h.lines, h.words, (i, j) => where[i]?.p[j] ?? where[i]?.y ?? 0);
    let over = -1;
    const follow = () => {                                                        // the room under the pointer, or else the one you have scrolled to
      if (over < 0) { const y = innerHeight * .36 - work.getBoundingClientRect().top; let i = where.findIndex(t => y < t.end); if (i < 0) i = where.length - 1; focus(i); }
      loom.wake();
    };
    const focus = i => { for (const el of $$(".room", work)) el.classList.toggle("on", +el.dataset.i === i); loom.set(i); };
    const redraw = i => { const el = $(`.room[data-i="${i}"]`, work); el.innerHTML = room(h.rooms[i], i); wire(el); measure(); };
    const wire = el => {
      for (const im of $$("header > img", el)) { im.onload = () => { im.classList.add("in"); measure(); }; im.onerror = () => im.remove(); }
      for (const b of $$("[data-why]", el)) b.onclick = () => openWhy(h.cid, h.rooms[+b.dataset.why].family, h.name);
      for (const b of $$("[data-o]", el)) b.onclick = () => { const k = b.dataset.o; open.has(k) ? open.delete(k) : open.add(k); redraw(+el.dataset.i); $(`[data-o="${k}"]`, el)?.focus({ preventScroll: true }); };
      for (const b of $$("[data-bed]", el)) b.onclick = () => { const v = b.dataset.v; pick[+el.dataset.i] = v; redraw(+el.dataset.i); $$("[data-bed]", el).find(x => x.dataset.v === v)?.focus({ preventScroll: true }); };
      el.onpointerenter = () => { over = +el.dataset.i; focus(over); };
      el.onpointerleave = () => { over = -1; };
    };
    $$(".room", work).forEach(wire);

    // point at a flat line and it opens; click it and its room comes to you
    const canvas = $("canvas", work), hand = e => { const r = canvas.getBoundingClientRect(); return work.dataset.mode === "canon" && e.clientX - r.left < r.width * .385 ? e.clientY - r.top : -1; };
    work.onpointermove = e => { const y = hand(e), i = y >= 0 && y < loom.room ? loom.at(y) : -1; if (i !== loom.held) { loom.held = i; canvas.style.cursor = i >= 0 ? "pointer" : ""; if (i >= 0) for (const el of $$(".room", work)) el.classList.toggle("on", +el.dataset.i === loom.L[i].room); else follow(); loom.wake(); } };
    work.onpointerleave = () => { if (loom.held >= 0) { loom.held = -1; follow(); } };
    canvas.onclick = () => { if (loom.held >= 0) { const l = loom.L[loom.held], y = where[l.room].top + work.getBoundingClientRect().top + scrollY - 110; loom.held = -1; loom.set(l.room); scrollTo({ top: y, behavior: "smooth" }); } };

    // ---------------------------------------------------------------------------------- the two views
    let busy = false;
    const say = m => { for (const b of $$(".turn button", view)) { b.classList.toggle("on", b.dataset.m === m); b.setAttribute("aria-pressed", b.dataset.m === m); } };
    const turn = m => {
      if (busy || m === work.dataset.mode) return;
      say(m);
      const y = work.getBoundingClientRect().top; if (y < 100) scrollTo({ top: scrollY + y - 104, behavior: "instant" });
      const wide = $("canvas", work).offsetParent !== null || innerWidth > 1080, rects = () => $$(".sheet li span", work).map(x => x.getBoundingClientRect());
      if (m === "canon") {
        const R = rects(); work.dataset.mode = "canon"; work.classList.add("weave"); measure(); follow();
        if (wide) { busy = true; loom.travel(R, false, () => { busy = false; work.classList.remove("weave"); }); } else work.classList.remove("weave");
      } else {
        work.dataset.mode = "both"; const R = rects();
        if (wide) { busy = true; work.classList.add("unweave"); loom.travel(R, true, () => { busy = false; work.classList.remove("unweave"); work.dataset.mode = "raw"; }); } else work.dataset.mode = "raw";
      }
    };
    for (const b of $$(".turn button", view)) b.onclick = () => turn(b.dataset.m);
    say("canon"); measure(); follow();
    const ro = new ResizeObserver(measure); ro.observe(work);
    addEventListener("scroll", follow, { passive: true });
    off.push(() => { ro.disconnect(); removeEventListener("scroll", follow); });
    document.fonts?.ready.then(() => alive && measure());
  }
  return () => { alive = false; loom?.destroy(); chart?.destroy(); off.forEach(f => f()); };
}
