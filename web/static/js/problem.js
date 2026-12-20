// 02 · The problem in one picture. One search as four suppliers answer it; then one card per hotel; then one block per room; then one line per rate plan.
// Hotel names and their matches are real (open data, web/build_site_data.py). Room names and prices are invented, but canon/ grouped them.

import { $, el, esc, fmt, reduced, SUPPLIER, markSVG, SHAPES } from "./util.js";

export function initProblem(S) {
  const box = $("#cards"), seg = $("#problemSeg"), meter = $("#problemMeter");
  const hotels = S.search.map(h => {
    const blocks = [...new Set(h.offers.map(o => o.block))].map(b => {
      const mine = h.offers.filter(o => o.block === b), from = L => Math.min(...L.map(o => o.price));
      const plans = [...new Set(mine.map(o => o.plan.join(" · ")))].map(t => { const L = mine.filter(o => o.plan.join(" · ") === t); return { title: t, from: from(L), n: L.length, bed: L.reduce((a, o) => o.price < a.price ? o : a).version }; });
      return { title: b, from: from(mine), plans: plans.sort((x, y) => x.from - y.from) };
    });
    return { ...h, blocks: blocks.sort((a, b) => a.from - b.from), from: Math.min(...h.offers.map(o => o.price)) };
  }).sort((a, b) => a.from - b.from);
  const offers = hotels.flatMap((h, hi) => h.offers.map(o => ({ ...o, hi })));
  const byPrice = offers.map((_, i) => i).sort((a, b) => offers[a].price - offers[b].price);
  const rooms = hotels.reduce((a, h) => a + h.blocks.length, 0), plans = hotels.reduce((a, h) => a + h.blocks.reduce((b, r) => b + r.plans.length, 0), 0);
  let mode = "raw";

  const cardEls = offers.map(o => {
    const c = el("div", "card", `<div class="nm raw">${esc(o.hotel)}</div><div class="rm raw">${esc(o.room)}</div>
      <div class="row"><span class="src"><span class="mk">${markSVG(SHAPES[o.src])}</span>Supplier ${SUPPLIER[o.src]}</span><span class="ver">${esc(o.version)}</span><span class="pr hatched-soft"><small>AED</small>${fmt.int(o.price)}</span></div>`);
    c.dataset.h = o.hi;
    c.addEventListener("pointerenter", () => { if (mode !== "raw") return; box.classList.add("hovering"); cardEls.forEach(x => x.classList.toggle("twin", x.dataset.h === c.dataset.h)); });
    c.addEventListener("pointerleave", () => { box.classList.remove("hovering"); cardEls.forEach(x => x.classList.remove("twin")); });
    box.append(c); return c;
  });
  const hidden = c => { c.style.opacity = 0; c.style.pointerEvents = "none"; box.append(c); return c; };
  const headEls = hotels.map(h => hidden(el("div", "ccard", `<div class="cn canon-name">${esc(h.hotel)}</div>
      <div class="cm"><span class="tiny">${new Set(h.offers.map(o => o.src)).size} suppliers · ${h.offers.length} offers</span><span class="from"><small class="tiny">from AED </small>${fmt.int(h.from)}</span></div>`)));
  const blockEls = hotels.map(h => h.blocks.map(b => hidden(el("div", "rblock", `<span>${esc(b.title)}</span><small>from ${fmt.int(b.from)}</small>`))));
  const planEls = hotels.map(h => h.blocks.map(b => b.plans.map(p => hidden(el("div", "pblock", `<span><b>${esc(p.title)}</b><small>${esc(p.bed)} · ${p.n} offer${p.n > 1 ? "s" : ""}</small></span><strong class="num">${fmt.int(p.from)}</strong>`)))));

  function place(node, x, y, w, h, delay = 0) {
    node.style.transitionDelay = reduced() ? "0ms" : delay + "ms";
    node.style.transform = `translate(${x}px, ${y}px)`; node.style.width = w + "px"; node.style.height = h + "px";
  }
  function layout(animate = true) {
    const W = box.clientWidth, gap = 10;
    box.querySelectorAll(".card, .ccard, .rblock, .pblock").forEach(n => n.style.transition = animate && !reduced()
      ? "transform .8s var(--ease), width .8s var(--ease), height .8s var(--ease), opacity .4s var(--ease), border-color .15s, box-shadow .15s" : "none");
    cardEls.forEach(c => { c.classList.toggle("fanned", mode !== "raw"); c.style.opacity = mode === "plans" ? 0 : ""; c.style.pointerEvents = mode === "plans" ? "none" : ""; });
    if (mode !== "plans") planEls.flat(2).forEach(p => { p.style.opacity = 0; });
    if (mode === "raw") {
      const cols = Math.max(2, Math.floor((W + gap) / 238)), cw = (W - gap * (cols - 1)) / cols, ch = W < 560 ? 146 : 126;
      byPrice.forEach((oi, k) => place(cardEls[oi], (k % cols) * (cw + gap), Math.floor(k / cols) * (ch + gap), cw, ch));
      [...headEls, ...blockEls.flat()].forEach(h => { h.style.opacity = 0; });
      box.style.height = Math.ceil(offers.length / cols) * (ch + gap) + "px";
    } else {
      const cols = Math.max(1, Math.floor((W + 18) / 350)), cw = (W - 18 * (cols - 1)) / cols, hh = 80, oh = 50, og = 4, bh = 34;
      const colY = new Array(cols).fill(0);
      hotels.forEach((h, hi) => {
        const c = colY.indexOf(Math.min(...colY)), x = c * (cw + 18), y = colY[c];
        place(headEls[hi], x, y, cw, hh); headEls[hi].style.opacity = 1;
        let yy = y + hh + og;
        const mine = byPrice.filter(i => offers[i].hi === hi);
        const put = list => list.forEach(i => { place(cardEls[i], x + 14, yy, cw - 14, oh, 40 + hi * 40); yy += oh + og; });
        if (mode === "hotels") { put(mine); blockEls[hi].forEach(b => { b.style.opacity = 0; }); }
        else h.blocks.forEach((b, bi) => {
          place(blockEls[hi][bi], x + 14, yy, cw - 14, bh, 40 + hi * 40); blockEls[hi][bi].style.opacity = 1; yy += bh + og;
          const here = mine.filter(i => offers[i].block === b.title);
          if (mode === "rooms") put(here);
          else b.plans.forEach((p, pi) => {                                   // the offers slide into the line of their plan
            here.filter(i => offers[i].plan.join(" · ") === p.title).forEach(i => place(cardEls[i], x + 14, yy, cw - 14, oh, 40 + hi * 40));
            place(planEls[hi][bi][pi], x + 14, yy, cw - 14, oh, 40 + hi * 40); planEls[hi][bi][pi].style.opacity = 1; yy += oh + og;
          });
          yy += 6;
        });
        colY[c] = yy + 22;
      });
      box.style.height = Math.max(...colY) + "px";
    }
    const m = (v, t) => `<span class="m"><b>${v}</b><span class="tiny">${t}</span></span>`;
    meter.innerHTML = mode === "raw" ? m(offers.length, "cards to read") + m(hotels.length, "hotels behind them")
      : mode === "hotels" ? m(hotels.length, "hotels") + m(offers.length, "offers under them, rooms still mixed")
      : mode === "rooms" ? m(hotels.length, "hotels") + m(rooms, "rooms") + m(offers.length, "offers, none dropped")
      : m(hotels.length, "hotels") + m(rooms, "rooms") + m(plans, `rate plans, best of ${offers.length} offers in front`);
  }
  seg.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return; mode = b.dataset.v;
    seg.querySelectorAll("button").forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-selected", x === b); });
    box.classList.remove("hovering"); cardEls.forEach(x => x.classList.remove("twin"));
    layout(true);
  });
  let rt; addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => layout(false), 120); });
  layout(false);
}
