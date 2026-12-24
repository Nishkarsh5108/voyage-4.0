// Type or paste names; every line finds its room while you type.
import { $, $$, api, APP, calm, coloured, esc, fail, fitCanvas, LANES, lerp, loop, ms, plural } from "./base.js";

const SAMPLE = ["Executive Suite with Breakfast", "EXEC STE - BB - NRF", "Executive Suite without breakfast", "Executive Suite (Refundable)", "STANDARD", "STNDRD", "STD", "Standard Room, 1 King Bed", "STD DBL RM CITY VIEW - BB - NRF", "Superior Twin Room", "SUP TWN RM W/ BREAKFAST", "SUPERIER ROOM, 2 TWIN BEDS, NON SMOKING", "Deluxe Room Sea View", "DLX KING SV",
  "Deluxe Suite", "One Bedroom Suite", "1 BR STE KING", "Two Bedroom Suite", "2BR Suite, Sea View", "Run of House", "Room"].join("\n");
const HOTEL = "Pearl Beach Hotel", NO_BED = "bed and view not stated", LH = 29, kept = { hotel: HOTEL, names: SAMPLE };   // submission/round2/tools/example_rooms.py reads SAMPLE and HOTEL

export function tryPage(view) {
  view.innerHTML = `<article class="bench"><header class="head"><h1>Try your own names</h1><div><p>Paste room names from any suppliers, one per line. Canon reads them, groups them by category and then by meals and cancellation, and shows which word gave which fact.</p>${APP.open ? `<p>Here the rules work alone, as they do for a name that is new in a search. What you type stays on this computer.</p>` : ""}</div></header>
  <div class="desk"><canvas aria-hidden="true"></canvas>
    <div class="in"><label class="own">Hotel name <small>(its own words are ignored in room names)</small><input name="hotel" value="${esc(kept.hotel)}"></label>
      <div class="pad"><div class="ghost" aria-hidden="true"></div><textarea spellcheck="false" wrap="off" aria-label="Room names, one per line">${esc(kept.names)}</textarea></div>
      ${LANES}<p class="reads" aria-live="polite"></p></div>
    <div class="out"><p class="sum" aria-live="polite"></p><div class="rms"></div></div></div></article>`;
  const desk = $(".desk", view), area = $("textarea", view), ghost = $(".ghost", view), out = $(".rms", view), sum = $(".sum", view), own = $("input", view), canvas = $("canvas", view), ctx = canvas.getContext("2d"), reads = $(".reads", view);
  const W = new Map(), at = new Map(), y = new Map(), wide = new Map();           // name -> its words; name -> "room-plan"; name -> where its thread ends now; name -> its width
  let alive = true, timer = 0, turn = 0, hot = -1, goal = {}, first = true;
  const names = () => area.value.split("\n").map(x => x.trim());

  function write() {
    const L = area.value.split("\n");
    ghost.innerHTML = L.map((l, i) => `<div class="${i === hot ? "hot" : ""}">${W.has(l.trim()) ? esc(l.slice(0, l.indexOf(l.trim()))) + coloured(l.trim(), W.get(l.trim())) : esc(l)}&nbsp;</div>`).join("");
    area.style.height = ghost.style.height = Math.max(12, L.length + 1) * LH + "px";
  }
  async function read() {
    const id = ++turn;
    try {
      const r = await api("/api/try", { hotel: own.value, names: area.value.split("\n") });
      if (!alive || id !== turn) return;
      W.clear(); at.clear();
      out.innerHTML = r.rooms.map((x, i) => {
        const P = new Map();
        for (const v of x.versions) for (const k of v.names) { const t = k.plan.filter(z => !/not stated/.test(z)).join(", "); W.set(k.name, k.words); P.set(t, [...(P.get(t) || []), { ...k, version: v.version }]); }
        const L = [...P].sort((a, b) => !a[0] - !b[0]);
        const vague = /not stated$/.test(x.room), own = x.versions[0].names[0].name;
        return `<section><h2>${vague ? `“${esc(own)}”` : esc(x.room)}</h2>${vague ? "<p><span>The supplier does not say which room this is, so it stays on its own under the supplier's words.</span></p>" : ""}${L.map(([t, ks], j) => { for (const k of ks) at.set(k.name, `${i}-${j}`); const beds = [...new Set(ks.map(k => k.version).filter(v => v !== NO_BED))]; return `<p data-p="${i}-${j}"><b>${esc(t || "Terms not in the name")}</b><span>${esc(beds.join("; "))}</span><small>${plural(ks.length, "name")}</small></p>`; }).join("")}</section>`;
      }).join("");
      sum.textContent = r.names ? `${plural(r.names, "name")}, ${plural(r.rooms.length, "room")}, ${ms(r.ms)} ms` : "No names yet. Type one on the left.";
      write(); aim(); say();
    } catch (e) { if (alive && id === turn) { out.innerHTML = fail(e); sum.textContent = ""; at.clear(); anim.start(); } }
  }
  function aim() { const top = desk.getBoundingClientRect().top; goal = {}; for (const p of $$("[data-p]", out)) { const r = p.getBoundingClientRect(); goal[p.dataset.p] = r.top + r.height / 2 - top; } anim.start(); }
  function say() {
    const n = names()[hot], w = W.get(n);
    reads.innerHTML = w ? w.filter(x => x[3]).map(([a, k, lane, means]) => `<span><code class="w-${lane}">${esc(n.slice(a, a + k))}</code> ${esc(means)}</span>`).join("") : "Point at a line to see what each word says.";
    for (const p of $$("[data-p]", out)) p.classList.toggle("hot", p.dataset.p === at.get(n));
  }
  const anim = loop((_, dt) => {
    if (!alive) return false;
    const { w, h } = fitCanvas(canvas, ctx), D = desk.getBoundingClientRect(), A = area.getBoundingClientRect(), O = out.getBoundingClientRect(), x0 = A.right - D.left, x1 = O.left - D.left - 10, top = A.top - D.top + 12, k = first || calm() ? 1 : 1 - Math.exp(-dt / 90);
    let more = false; first = false;
    ctx.clearRect(0, 0, w, h);
    if (x1 - x0 < 24) return false;
    ctx.font = `400 15px "Plex Mono", Consolas, monospace`;
    names().forEach((n, i) => {
      const to = goal[at.get(n)]; if (to === undefined) return;
      const y0 = top + (i + .5) * LH, now = y.has(n) ? lerp(y.get(n), to, k) : lerp(y0, to, k); y.set(n, now); if (Math.abs(now - to) > .4) more = true;
      const on = i === hot, m = (x1 - x0) * .5;
      ctx.strokeStyle = on ? "#ff5a14" : "#ece7da"; ctx.globalAlpha = on ? 1 : .42; ctx.lineWidth = on ? 2.4 : 1;
      if (!wide.has(n)) wide.set(n, ctx.measureText(n).width);
      ctx.beginPath(); ctx.moveTo(Math.min(x0, A.left - D.left + wide.get(n) + 14 - area.scrollLeft), y0); ctx.lineTo(x0, y0); ctx.bezierCurveTo(x0 + m, y0, x1 - m, now, x1, now); ctx.stroke();
    });
    ctx.globalAlpha = 1;
    return more;
  });
  const point = i => { if (i === hot) return; hot = i; write(); say(); anim.start(); };
  area.oninput = () => { kept.names = area.value; write(); anim.start(); clearTimeout(timer); timer = setTimeout(read, 110); };
  own.oninput = () => { kept.hotel = own.value; clearTimeout(timer); timer = setTimeout(read, 110); };
  area.onscroll = () => { ghost.scrollLeft = area.scrollLeft; area.scrollTop = 0; };
  area.onpointermove = e => { const i = Math.floor((e.clientY - area.getBoundingClientRect().top - 12) / LH); point(names()[i] ? i : -1); };
  area.onkeyup = area.onclick = () => point(area.value.slice(0, area.selectionStart).split("\n").length - 1);
  out.onpointerover = e => { const p = e.target.closest("[data-p]"); if (p) point(names().findIndex(n => at.get(n) === p.dataset.p)); };
  const ro = new ResizeObserver(aim); ro.observe(desk);
  write(); read(); say();
  document.fonts?.ready.then(() => { wide.clear(); if (alive) aim(); });
  return () => { alive = false; clearTimeout(timer); anim.stop(); ro.disconnect(); };
}
