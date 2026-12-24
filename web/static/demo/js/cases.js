// Every merged room of the catalogue, one square each, sorted by what the check found.
import { $, $$, api, APP, clamp, esc, fail, fitCanvas, mark, n0, plural, RULE, VERDICT } from "./base.js";
import { openWhy } from "./why.js";

const ORDER = ["facts", "photos", "sizes", "names_only", "two_sizes", "conflict"], M = 7;   // M: margin around a field, so that a square under the pointer can grow
let data = null;

export function casesPage(view) {
  let alive = true, ro = null;
  view.innerHTML = `<article class="rules"><header class="head"><h1>Every case settles itself</h1><div><p>With millions of hotels nobody can review rooms by hand. Canon groups them by their names, photos and stated sizes check each group, and a fixed rule acts on the result.</p><p class="quiet">Each square is one room that joins several supplier names. The darker, the more names. Point at one to see which room it is, click it for the evidence.${APP.open ? " These rooms and their sizes are invented, so there are no photos of them. The second figure is the count from TBO's catalogue." : ""}</p></div></header><div class="cases"><p class="quiet">Laying out the rooms.</p></div><div class="tip" hidden></div></article>`;
  const box = $(".cases", view), tip = $(".tip", view);
  Promise.all([data || api("/api/cases"), api("/api/scale")]).then(([x, s]) => { data = x; if (alive) draw(x, s); }).catch(e => { if (alive) box.innerHTML = fail(e); });

  function draw(x, s) {
    const E = s.room_evidence, T = { ...E.all.groups, conflict: E.split_by_rule }, held = Object.values(s.tbo_hotels.by_threshold.at_99.held_back_by_the_guard).reduce((a, b) => a + b, 0);
    const real = n => APP.open ? `<p class="tbo">TBO's catalogue: ${n0(n)}</p>` : "", vague = APP.open ? x.vague : E.names_without_a_stated_type;
    const by = Object.fromEntries(ORDER.map(k => [k, x.rows.filter(r => x.kinds[r[0]] === k).sort((a, b) => b[4] - a[4])])), hotel = r => x.hotels[r[1]];
    const seen = new Set(), some = k => by[k].filter(r => !seen.has(r[1] + k) && seen.add(r[1] + k)).slice(0, k === "conflict" ? 4 : 3);
    box.innerHTML = `<div class="case cols"><p>What the check found</p><p>The rooms it is true for</p><p>What Canon does</p></div>` + ORDER.map(k => `<section class="case" data-k="${k}"><div class="lab"><h2>${mark(k)}${VERDICT[k][0]}</h2><b>${n0(APP.open ? by[k].length : T[k] || 0)}</b>${real(T[k] || 0)}<p>${VERDICT[k][1]}</p></div>
      <div class="fld"><canvas aria-hidden="true"></canvas><ul>${some(k).map(r => `<li><button class="link" data-r="${by[k].indexOf(r)}">${esc(r[3])}</button> ${esc(hotel(r)[1])}, ${plural(r[4], "name")}</li>`).join("")}</ul></div>
      <p class="act">${RULE[k]}</p></section>`).join("")
      + `<section class="case words"><div class="lab"><h2>${mark("vague")}${VERDICT.vague[0]}</h2><b>${n0(vague)}</b>${real(E.names_without_a_stated_type)}<p>${VERDICT.vague[1]}</p></div><div class="fld"><p class="quiet">These are names, not rooms: “Room”, “Run of House” and the like.</p></div><p class="act">Own category, under the supplier's words</p></section>
      <section class="too"><h2>Hotels settle the same way</h2><p>${plural(held, "pair")} of TBO codes scored high enough to join, but the addresses name another flat, tower or house number. They stay separate hotels.${APP.open ? " The same holds for the real hotels here: where the model was not sure that two listings are one hotel, both stay, so a few appear twice, the Sofitel on The Palm for one. Seeing a hotel twice costs a second look; a wrong join sells a room in the wrong hotel." : ""}</p></section>`;

    const fields = $$(".case[data-k]", box).map(el => { const k = el.dataset.k, c = $("canvas", el), F = { k, el, c, ctx: c.getContext("2d"), rows: by[k], hot: -1 }; wire(F); return F; });
    ro = new ResizeObserver(() => fields.forEach(paint)); ro.observe(box);
    fields.forEach(paint);
  }
  function paint(F) {
    const w = F.c.parentElement.clientWidth, p = F.p = w > 1000 ? 5 : 4; F.per = Math.max(10, Math.floor(w / p)); F.c.style.height = Math.ceil(F.rows.length / F.per) * p + 2 * M + "px";
    const { h } = fitCanvas(F.c, F.ctx), c = F.ctx; c.clearRect(0, 0, w + 2 * M, h); c.fillStyle = "#15140f";
    F.rows.forEach((r, i) => { c.globalAlpha = clamp(.3 + .7 * Math.log2(r[4] / 2) / 5, .3, 1); c.fillRect(M + i % F.per * p, M + Math.floor(i / F.per) * p, p - 1, p - 1); });
    c.globalAlpha = 1;
    if (F.hot >= 0) { const X = M + F.hot % F.per * p, Y = M + Math.floor(F.hot / F.per) * p; c.fillStyle = "#efebe1"; c.fillRect(X - 5, Y - 5, p + 9, p + 9); c.fillStyle = "#ff4f00"; c.fillRect(X - 3.5, Y - 3.5, p + 6, p + 6); }
  }
  function wire(F) {
    const find = e => {                                                           // the nearest square, a few pixels off is fine
      const r = F.c.getBoundingClientRect(), n = F.rows.length, i = clamp(Math.floor((e.clientY - r.top - M) / F.p), 0, Math.ceil(n / F.per) - 1) * F.per + clamp(Math.floor((e.clientX - r.left - M) / F.p), 0, F.per - 1);
      return i < n ? i : (i - n) * F.p < 14 ? n - 1 : -1;
    };
    F.c.onpointermove = e => {
      const i = find(e); if (i !== F.hot) { F.hot = i; paint(F); }
      if (i < 0) { tip.hidden = true; return; }
      const r = F.rows[i];
      tip.innerHTML = `<b>${esc(r[3])}</b><span>${esc(data.hotels[r[1]][1])}</span><span>${plural(r[4], "name")} in ${plural(r[5], "catalogue entry", "catalogue entries")}</span>`; tip.hidden = false;
      const W = tip.offsetWidth, H = tip.offsetHeight; tip.style.transform = `translate(${e.clientX + 18 + W > innerWidth ? e.clientX - 18 - W : e.clientX + 18}px, ${clamp(e.clientY + 16, 50, innerHeight - H - 8)}px)`;
    };
    F.c.onpointerleave = () => { F.hot = -1; tip.hidden = true; paint(F); };
    F.c.onclick = e => { const i = find(e); if (i >= 0) look(F.rows[i]); };
    for (const b of $$("[data-r]", F.el)) b.onclick = () => look(F.rows[+b.dataset.r]);
  }
  const look = r => { tip.hidden = true; const [cid, name] = data.hotels[r[1]]; openWhy(cid, r[2], name); };
  return () => { alive = false; ro?.disconnect(); };
}
