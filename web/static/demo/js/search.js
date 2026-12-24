import { $, $$, api, APP, clamp, dayShort, day, esc, fail, fitCanvas, HOSTED, lerp, ms, n0, plural, smooth, stars, usd } from "./base.js";
import { Chart, INK, SIGNAL } from "./chart.js";

/** The last search, kept while you look at a hotel or another page. */
export const S = { form: { city: "dubai", checkin: "2027-01-20", nights: 2, adults: 2, mode: "saved", hotels: 400, suppliers: 1 }, res: null, view: null, sort: "price", find: "", scroll: 0 };
const MOST = 70, THUMB = 14, LANDS = .46, WIDE = [36, 24, 150, 292], NARROW = [30, 16, 96, 24];      // the sides of the chart that the question, the count and the suppliers cover

/** The lines a hotel got, in the order they came in, drawn down to its rooms: the cheapest room on the left. */
export function loom(lines, H = 24, cap = 320, step = 13) {
  const n = lines.length, R = [...lines].map(c => c.charCodeAt(0) - 48), k = Math.max(...R) + 1, gap = 3, W = Math.min(cap, n * step), d = W / n, room = Array(k).fill(0), at = [];
  for (const r of R) room[r]++;
  const w = (W - gap * (k - 1)) / n;
  room.reduce((x, c, i) => { at[i] = x; return x + c * w + gap; }, 0);
  const next = [...at];
  let t = "", b = "";
  R.forEach((r, i) => { const x = (i + .5) * d, y = next[r] + w / 2; next[r] += w; t += `M${x.toFixed(1)} 0V4L${y.toFixed(1)} ${H - 5}`; });
  room.forEach((c, i) => { b += `M${at[i].toFixed(1)} ${H - 2.5}h${Math.max(1, c * w).toFixed(1)}`; });
  return `<svg class="loom" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path class="th" d="${t}" style="stroke-opacity:${clamp(9 / Math.sqrt(n) * .28, .26, .8).toFixed(2)}"/><path class="rm" d="${b}"/></svg>`;
}

export function searchPage(view) {
  const f = S.form;
  view.innerHTML = `<h1 class="sr">Every supplier, each hotel and room once</h1>
  <div class="hunt">
    <section class="chart" aria-label="Chart of the city">
      <form class="ask">
        <fieldset class="city"><legend class="sr">City</legend><label><input type="radio" name="city" value="dubai"><span>Dubai</span></label>${APP.open ? "" : `<label><input type="radio" name="city" value="delhi"><span>Delhi</span></label>`}</fieldset>
        <fieldset class="mode"${APP.open ? " hidden" : ""}><legend>Prices:</legend><label><input type="radio" name="mode" value="saved"><span>Saved TBO answer</span></label><label><input type="radio" name="mode" value="live"><span>Live from TBO</span></label></fieldset>
        <p class="when"></p>${APP.open ? `<p class="made">Real hotels from open data. The suppliers, their rooms and their prices are invented.</p>` : ""}
        <div class="live" hidden><label>Check-in <input type="date" name="checkin" value="${f.checkin}"></label><label>Nights <input type="number" name="nights" min="1" max="14" value="${f.nights}"></label><label>Adults <input type="number" name="adults" min="1" max="4" value="${f.adults}"></label></div>
        <button class="btn">Search</button>
      </form>
      <div class="tally" aria-live="polite"></div>
      <div class="key"><div class="ruler"><i></i><span></span></div><p>Each figure is a hotel's cheapest offer in US dollars, for the whole stay.</p><p class="cr"></p></div>
      <div class="zoom"><button type="button" data-z="1.7" aria-label="Zoom in">+</button><button type="button" data-z=".59" aria-label="Zoom out">−</button><button type="button" data-z="0">Whole city</button></div>
      <div class="rail"><p><b></b><span></span></p><div class="gauge"><canvas></canvas><input type="range" min="1" max="${MOST}" value="${f.suppliers}" aria-label="Suppliers that answer"></div></div>
      <div class="call" hidden></div>
    </section>
    <section class="list" aria-label="Hotels">
      <header><h2></h2><div class="tools"><input type="search" placeholder="Find a hotel" aria-label="Find a hotel by name" value="${esc(S.find)}"><label>Sort <select><option value="price">Cheapest first</option><option value="rooms">Most rooms</option><option value="offers">Most offers</option><option value="name">By name</option></select></label></div></header>
      <ol class="rows"></ol>
    </section>
    <svg class="lead" aria-hidden="true"><path/><circle r="3.5"/></svg>
  </div>`;
  const root = $(".hunt", view), box = $(".chart", view), form = $(".ask", view), rail = $(".rail", view), range = $("input", rail), gauge = $("canvas", rail), tally = $(".tally", view), list = $(".list", view), rows = $(".rows", view), call = $(".call", view), lead = $(".lead", view), zoom = $(".zoom", view);
  const sides = () => innerWidth > 980 ? WIDE : NARROW, chart = new Chart(box, { pad: sides(), foot: 84 });
  chart.covers = [form, tally, zoom, $(".key", view)];
  let feeds = null, alive = true, busy = false, order = [], drawn = 0, wait = 0, stamp = 0, made = "";      // made: the part of the chart that the list was made for
  form.city.value = f.city; form.mode.value = f.mode; $("select", list).value = S.sort;

  // ------------------------------------------------------------------------------------------ the question
  const live = () => form.mode.value === "live";
  const terms = () => {
    const r = S.res, own = r && r.city === form.city.value && (r.mode === "live") === live();
    $(".live", form).hidden = !live();
    $(".when", form).hidden = live();
    $(".when", form).textContent = own ? `${dayShort(r.checkin)} to ${day(r.checkout)}, ${plural(r.adults, "adult")}. ${n0(r.hotels_asked)} ${APP.open ? "hotels" : "hotel codes"} asked.` : "20 Jan to 22 Jan 2027, 2 adults.";
  };
  form.onchange = e => {
    terms();
    if (e.target.name === "city" || (e.target.name === "mode" && !live())) run();
  };
  form.onsubmit = e => { e.preventDefault(); run(); };

  // ------------------------------------------------------------------------------------------ the suppliers
  const railX = s => { const w = gauge.clientWidth; return THUMB / 2 + (s - 1) / (MOST - 1) * (w - THUMB); };           // where the slider's own handle stands
  const tickAt = s => gauge.getBoundingClientRect().left - box.getBoundingClientRect().left + railX(s);
  function drawRail() {
    const c = gauge.getContext("2d"), { w, h } = fitCanvas(gauge, c), n = +range.value, top = feeds ? Math.max(...feeds.map(x => x[1])) : 1, bw = Math.max(3, (w - THUMB) / (MOST - 1) - 3);
    c.clearRect(0, 0, w, h);
    for (let s = 1; s <= MOST; s++) {
      const on = s <= n, x = Math.round(railX(s) - bw / 2), H = feeds?.[s - 1] ? Math.max(3, (h - 8) * feeds[s - 1][1] / top) : 6, y = h - H;
      c.fillStyle = INK; c.strokeStyle = INK;
      if (s === 1 && !APP.open) { c.globalAlpha = 1; c.fillRect(x, y, bw, H); continue; }
      c.globalAlpha = on ? 1 : .3;
      c.save(); c.beginPath(); c.rect(x, y, bw, H); c.clip();
      if (on) { c.lineWidth = 1.1; c.beginPath(); for (let k = -bw; k < H + bw; k += 3.4) { c.moveTo(x - 1, y + k + bw); c.lineTo(x + bw + 1, y + k); } c.stroke(); }
      c.restore();
      c.lineWidth = 1; c.strokeRect(x + .5, y + .5, bw - 1, H);
    }
    c.globalAlpha = 1;
    $("p b", rail).textContent = n === 1 ? "1 supplier" : `${n} suppliers`;
    $("p span", rail).textContent = APP.open ? (n === 1 ? "Invented. Drag to add more." : "All invented, each with its own spelling. Drag to add more.") : n === 1 ? "TBO as it is. Drag to add simulated ones." : `TBO and ${n - 1} simulated: real hotels and room names, invented offers.`;
    range.setAttribute("aria-valuetext", APP.open ? plural(n, "invented supplier") : n === 1 ? "1 supplier, TBO" : `${n} suppliers, ${n - 1} simulated`);
  }
  const loadFeeds = city => api("/api/suppliers?city=" + city).then(x => { if (alive && form.city.value === city) { feeds = x.feeds; drawRail(); } }).catch(() => {});
  let asking = null, again = false;
  range.oninput = async () => {                                                  // while you drag: the counts and prices of the real merge, as fast as they come
    drawRail();
    if (live() || !S.res || busy) return;
    list.classList.toggle("stale", +range.value !== S.res.suppliers);            // the list still shows the last search
    if (asking) { again = true; return; }
    asking = (async () => { try {
      do {
        again = false;
        const r = await api("/api/search?" + new URLSearchParams({ city: form.city.value, suppliers: range.value, light: 1 }));
        if (!alive || busy) break;
        chart.setPrices(r.prices); count(r, 1);
      } while (again);
    } catch { /* the full search reports it */ } })();
    await asking;
    asking = null;
  };
  range.onchange = () => { if (!live()) run(true); };

  // ------------------------------------------------------------------------------------------ the count
  function count(r, t = 1) {
    const L = smooth((t - LANDS) / (1 - LANDS)), done = t >= 1, now = Math.round(lerp(r.before.offers, r.after.hotels, L)), W = v => `width:${(100 * v / r.before.offers).toFixed(2)}%`;
    const key = [r.city, r.suppliers, r.before.offers, r.after.plans].join();
    if (tally.dataset.k !== key || !$(".what", tally) || done) {
      tally.dataset.k = key;
      tally.innerHTML = `<b></b><p class="what"></p><table class="shrink">${[["offers", r.before.offers], ["rate plans", r.after.plans], ["rooms", r.after.rooms], ["hotels", r.after.hotels]].map(([k, v]) => `<tr><th scope="row">${k}</th><td>${n0(v)}</td><td><i style="${W(v)}"></i></td></tr>`).join("")}<tr><td colspan="3" class="how"></td></tr></table>`;
    }
    const big = tally.firstChild; big.textContent = n0(now); big.style.fontStretch = [96, 96, 96, 96, 96, 80, 66][big.textContent.length] + "%";
    $(".what", tally).textContent = done ? `hotels, each shown once` : L > 0 ? "lines left" : "offers coming in";
    $(".how", tally).textContent = done ? `${plural(r.before.hotel_answers, "hotel answer")} merged in ${ms(r.merge_ms)} ms ${HOSTED ? "by Canon's Python in your browser" : "on one core"}${r.first_ms ? `, ${ms(r.first_ms)} ms the first time, when the rules read its new room names` : ""}.` : `Replayed slowly. The merge took ${ms(r.merge_ms)} ms.`;
    tally.classList.toggle("run", !done);
  }

  // ------------------------------------------------------------------------------------------ one search
  async function run(more = false) {
    const old = more ? S.res : null, id = ++stamp;
    for (const k of ["city", "mode", "checkin", "nights", "adults"]) f[k] = form[k].value;
    f.suppliers = +range.value;
    busy = true; form.classList.add("busy"); $(".btn", form).disabled = true;
    list.classList.add("stale"); hideCall();
    if (live()) tally.innerHTML = `<p class="wait">Asking TBO for live prices. This takes a few seconds.</p>`;
    if (HOSTED) (await import("./browser.js")).starting(t => { if (alive && busy && id === stamp) tally.innerHTML = `<p class="wait">${esc(t)}</p>`; });
    if (chart.city !== f.city) { feeds = null; drawRail(); chart.setHotels([]); await chart.load(f.city); if (!alive || id !== stamp) return; }
    try {
      again = false; await asking;                                               // one thing at a time: two merges at once would each look slower than they are
      const r = await api("/api/search?" + new URLSearchParams(f));
      if (!alive || id !== stamp) return;
      S.res = r; S.view = null; S.scroll = 0; sessionStorage.setItem("search", JSON.stringify(f));
      if (live()) { feeds = r.feeds; drawRail(); } else if (!feeds) await loadFeeds(f.city);
      if (!alive || id !== stamp) return;
      if (!more && chart.moved) chart.home(false);                               // the merge is shown over the whole city
      const from = old && old.city === r.city && old.mode === r.mode && old.suppliers < r.suppliers ? old.suppliers : 0, plain = old && !from;
      show(!plain, from);
    } catch (e) { if (alive && id === stamp) { tally.innerHTML = fail(e); $(".rows", list).innerHTML = ""; $("h2", list).textContent = "No hotels to show"; } }
    if (id !== stamp) return;
    root.classList.toggle("near", chart.moved);
    busy = false; form.classList.remove("busy"); $(".btn", form).disabled = false; list.classList.remove("stale"); terms();
  }
  /** Put a result on the page; `fly` replays the merge, for the suppliers after number `from` only. */
  function show(fly, from = 0) {
    const r = S.res;
    chart.setHotels(r.cards); terms(); fill();
    $(".cr", view).textContent = APP.open ? "Hotels and map: © OpenStreetMap contributors, Overture Maps, Wikidata, Wikivoyage." : r.city === "dubai" ? "Chart: OpenStreetMap contributors. Dots: places of Overture Maps." : "Chart: every place of Overture Maps is one dot.";
    if (!fly) { chart.t = 2; count(r); return; }
    const F = [];
    r.cards.forEach((c, i) => { for (let s = from; s < c.sent.length; s++) { const k = c.sent.charCodeAt(s) - 48; if (k) F.push({ x: tickAt(s + 1), i, n: k, d: r.suppliers - from > 1 ? (s - from) / (r.suppliers - from) * .6 : undefined }); } });
    const n = F.reduce((a, x) => a + x.n, 0);
    chart.pour(F, from ? clamp(1 + n / 40000, 1.1, 2.4) : clamp(1.7 + n / 40000, 1.9, 3.6), () => count(r), t => count(r, t));
  }

  // ------------------------------------------------------------------------------------------ the list
  function pick() {
    const C = S.res.cards, q = S.find.trim().toLowerCase(), on = chart.moved;
    chart.hotels.forEach((h, i) => { h.off = q && !(C[i].name + " " + C[i].address).toLowerCase().includes(q); });
    order = C.map((_, i) => i).filter(i => !chart.hotels[i].off && (!on || chart.inside(C[i])));
    const by = { rooms: (a, b) => b.rooms - a.rooms, offers: (a, b) => b.offers - a.offers, name: (a, b) => a.name.localeCompare(b.name) }[S.sort];
    if (by) order.sort((a, b) => by(C[a], C[b]) || a - b);
    $("h2", list).textContent = q ? `${plural(order.length, "hotel")} called “${S.find.trim()}”${on ? " in view" : ""}` : on ? `${n0(order.length)} of ${plural(C.length, "hotel")} in view` : plural(C.length, "hotel");
  }
  const seen = () => chart.moved ? [chart.s, chart.cx, chart.cy].join() : "whole city";
  function fill() { made = seen(); pick(); rows.replaceChildren(); drawn = 0; list.scrollTop = 0; grow(); }
  function grow(to = 0) {
    const C = S.res.cards;
    do {
      const part = order.slice(drawn, drawn + 30);
      if (!part.length) break;
      rows.insertAdjacentHTML("beforeend", part.map(i => { const c = C[i];
        return `<li><a href="#/hotel/${encodeURIComponent(c.cid)}" data-i="${i}"><span class="pr">${usd(c.from)}</span><span class="nm">${esc(c.name)}</span><span class="ad">${stars(c.stars)} ${esc(c.address)}</span>${loom(c.lines)}<span class="ct">${plural(c.offers, "offer")}${c.suppliers > 1 ? ` from ${c.suppliers} suppliers` : ""}: ${plural(c.rooms, "room")}, ${plural(c.plans, "rate plan")}${c.codes > 1 ? `. ${c.codes} ${APP.open ? "listings" : "TBO codes"} joined` : ""}</span></a></li>`; }).join(""));
      drawn += part.length;
    } while (list.scrollHeight < to);
    if (!order.length) rows.innerHTML = `<li class="none">${S.find ? "No hotel of this search has that in its name or address." : "No hotel here. Zoom out or move the chart."}</li>`;
  }
  list.onscroll = () => { S.scroll = list.scrollTop; hideLead(); if (list.scrollTop + list.clientHeight > list.scrollHeight - 900) grow(); };
  $("input", list).oninput = e => { S.find = e.target.value; if (S.res) { fill(); chart.draw(); } };
  $("select", list).onchange = e => { S.sort = e.target.value; if (S.res) fill(); };

  // ------------------------------------------------------------------------------------------ list and chart point at each other
  const hideLead = () => { lead.classList.remove("on"); };
  const hideCall = () => { call.hidden = true; };
  function point(i, a) {
    const R = root.getBoundingClientRect(), A = a.getBoundingClientRect(), C = box.getBoundingClientRect(), h = chart.hotels[i];
    chart.hover(i, true);
    const x = C.left - R.left + h.x, y = C.top - R.top + h.y, x1 = A.left - R.left, y1 = A.top - R.top + 27;
    if (h.x < 0 || h.y < 0 || h.x > chart.w || h.y > chart.h - chart.foot || innerWidth < 981) return hideLead();
    $("path", lead).setAttribute("d", `M${x1} ${y1}H${x1 - 14}L${x + (x1 > x ? 18 : -18)} ${y}`); $("circle", lead).setAttribute("cx", x1); $("circle", lead).setAttribute("cy", y1);
    lead.classList.add("on");
  }
  const leave = () => { chart.hover(-1, true); hideLead(); };
  rows.addEventListener("pointerover", e => { const a = e.target.closest("a"); if (a) point(+a.dataset.i, a); });
  rows.addEventListener("pointerleave", leave);
  rows.addEventListener("focusin", e => { const a = e.target.closest("a"); if (a) point(+a.dataset.i, a); });
  rows.addEventListener("focusout", leave);
  rows.addEventListener("click", e => { const a = e.target.closest("a"); if (a) $(".nm", a).style.viewTransitionName = "hotel"; });
  chart.onhover = i => {
    for (const a of $$("a.hot", rows)) a.classList.remove("hot");
    if (i < 0 || busy) return hideCall();
    const c = S.res.cards[i], h = chart.hotels[i], old = call.dataset.i;
    $(`a[data-i="${i}"]`, rows)?.classList.add("hot");
    if (old !== String(i) + S.res.id) {
      call.dataset.i = String(i) + S.res.id;
      call.innerHTML = `${c.image ? `<img alt="" src="${esc(c.image)}">` : ""}<b>${esc(c.name)}</b><span>${stars(c.stars)} ${esc(c.address)}</span>${loom(c.lines, 24, 240)}<span>${plural(c.offers, "offer")} in ${plural(c.rooms, "room")}, from ${usd(c.from)}</span>`;
      const im = $("img", call); if (im) { im.onload = () => im.classList.add("in"); im.onerror = () => im.remove(); }
    }
    call.hidden = false;
    const W = call.offsetWidth, H = call.offsetHeight, right = h.x + 28 + W < chart.w;
    call.style.transform = `translate(${right ? h.x + 28 : Math.max(8, h.x - 28 - W)}px, ${clamp(h.y - H / 2, 26, Math.max(26, chart.h - 96 - H))}px)`;
  };
  chart.onpick = i => { location.hash = "#/hotel/" + encodeURIComponent(S.res.cards[i].cid); };
  chart.onview = () => {
    const r = chart.ruler(); $(".ruler i", view).style.width = r.px + "px"; $(".ruler span", view).textContent = r.text;
    root.classList.toggle("near", chart.moved);
    hideCall(); hideLead();
    if (!S.res || !chart.hotels.length) return;
    if (chart.moved) S.view = { s: chart.s, cx: chart.cx, cy: chart.cy };
    clearTimeout(wait); wait = setTimeout(() => { if (alive && S.res && made !== seen()) fill(); }, 140);
  };
  for (const b of $$("button", zoom)) b.onclick = () => { const z = +b.dataset.z; if (z) chart.zoom(z, undefined, undefined, true); else { S.view = null; chart.home(); } };

  // ------------------------------------------------------------------------------------------ start
  const ro = new ResizeObserver(() => { if (chart.pad !== sides()) { chart.pad = sides(); if (chart.map && !chart.moved) chart.home(false); } drawRail(); });
  ro.observe(gauge);
  terms();
  (async () => {
    if (!S.res && !live()) return run();
    if (!S.res) { chart.load(f.city); tally.innerHTML = `<p class="wait">Press Search to ask TBO for live prices.</p>`; return; }      // TBO is only asked when somebody asks for it
    const keep = S.view, y = S.scroll;
    await chart.load(f.city);
    if (!alive) return;
    if (live()) { feeds = S.res.feeds; drawRail(); } else loadFeeds(f.city);
    show(false);
    if (keep) { chart.moved = true; chart.go(keep, false); clearTimeout(wait); fill(); }
    if (y) { grow(y + list.clientHeight + 400); list.scrollTop = y; }
  })();
  return () => { alive = false; clearTimeout(wait); ro.disconnect(); chart.destroy(); };
}
