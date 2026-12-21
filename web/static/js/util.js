// Shared helpers: DOM, formatting, numbers.json binding, source marks, truth tags.

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html !== undefined) e.innerHTML = html; return e; };
export const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const ease = t => 1 - Math.pow(1 - clamp(t), 3);              // damped, no overshoot
export const easeIO = t => { t = clamp(t); return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
const mq = matchMedia("(prefers-reduced-motion: reduce)");
export const reduced = () => mq.matches;
export const sleep = ms => new Promise(r => setTimeout(r, ms));

export async function getJSON(url, opts, tries = 3) {
  let r;
  for (let i = 1; ; i++) {
    const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 10000);
    try { r = await fetch(url, { ...opts, signal: stop.signal }); clearTimeout(timer); if (r.ok || r.status < 500 || i >= tries) break; }
    catch (e) { clearTimeout(timer); if (i >= tries) throw e; }
    await new Promise(res => setTimeout(res, 600 * i));
  }
  let body = null;
  try { body = await r.json(); } catch { /* not json */ }
  if (!r.ok) { const e = new Error((body && body.error) || `${r.status} ${r.statusText}`); e.body = body; e.status = r.status; throw e; }
  return body;
}

// ---------------------------------------------------------------- numbers.json: the only source of quoted figures
export function get(obj, path) { return path.split(".").reduce((o, k) => (o == null ? undefined : o[k]), obj); }
const nf = new Intl.NumberFormat("en-US");
export const fmt = {
  int: v => nf.format(Math.round(v)),
  pct0: v => Math.round(v * 100) + "%",
  pct1: v => (v * 100).toFixed(1) + "%",
  dec1: v => Number(v).toFixed(1),
  dec2: v => Number(v).toFixed(2),
  dec3: v => Number(v).toFixed(3),
  millions: v => (v / 1e6).toFixed(2).replace(/\.?0+$/, "") + " million",
  trillions: v => (v / 1e12).toFixed(1) + " trillion",
  sec0: v => Math.round(v) + " s",
  sec1: v => v.toFixed(1) + " s",
  msec: v => (v / 1000).toFixed(1) + " s",
  ms: v => (v < 10 ? v.toFixed(1) : fmt.int(v)) + " ms",
};
export function auto(v) { return Number.isInteger(v) ? fmt.int(v) : fmt.dec2(v); }
export function bindNumbers(N, root = document) {
  for (const node of $$("[data-n]", root)) {
    const v = get(N, node.dataset.n);
    if (v === undefined || v === null) { node.textContent = "?"; node.title = "missing in numbers.json: " + node.dataset.n; node.classList.add("signal"); console.warn("numbers.json has no", node.dataset.n); continue; }
    const f = node.dataset.f;
    node.textContent = typeof v === "number" ? (f ? fmt[f](v) : auto(v)) : String(v);
    node.title = node.title || `numbers.json · ${node.dataset.n}`;
  }
}
// ---------------------------------------------------------------- source marks: four sources, four shapes
export const SOURCES = {
  overture: { label: "Overture", shape: "circle" },
  osm: { label: "OpenStreetMap", shape: "square" },
  wikidata: { label: "Wikidata", shape: "triangle" },
  wikivoyage: { label: "Wikivoyage", shape: "diamond" },
};
export const SHAPES = ["circle", "square", "triangle", "diamond", "ring", "box", "plus", "cross"];
export const SHAPE_ID = Object.fromEntries(SHAPES.map((s, i) => [s, i]));
export function shapeOf(src, i = 0) { return (SOURCES[src] || {}).shape || SHAPES[i % SHAPES.length]; }
export const SUPPLIER = ["A", "B", "C", "D"]; // section 02: the four open sources stand in for four suppliers
export function labelOf(src) { return (SOURCES[src] || {}).label || src; }
export function markSVG(shape, color = "currentColor") {
  const f = `fill="${color}"`, s = `fill="none" stroke="${color}" stroke-width="1.6"`;
  const body = {
    circle: `<circle cx="5" cy="5" r="4.4" ${f}/>`,
    square: `<rect x="1" y="1" width="8" height="8" ${f}/>`,
    triangle: `<path d="M5 .4 9.6 9.2H.4z" ${f}/>`,
    diamond: `<path d="M5 0 10 5 5 10 0 5z" ${f}/>`,
    ring: `<circle cx="5" cy="5" r="3.7" ${s}/>`,
    box: `<rect x="1.6" y="1.6" width="6.8" height="6.8" ${s}/>`,
    plus: `<path d="M5 .5v9M.5 5h9" ${s}/>`,
    cross: `<path d="M1.5 1.5l7 7M8.5 1.5l-7 7" ${s}/>`,
  }[shape] || "";
  return `<svg viewBox="0 0 10 10" aria-hidden="true">${body}</svg>`;
}
export const mark = (src, i) => `<span class="mk" title="${esc(labelOf(src))}">${markSVG(shapeOf(src, i))}</span>`;
export const srcBadge = (src, i, extra = "") => `<span class="src">${mark(src, i)}${esc(labelOf(src))}${extra}</span>`;
export function drawMark(ctx, shape, x, y, r) {
  ctx.beginPath();
  if (shape === "circle" || shape === "ring") ctx.arc(x, y, r, 0, Math.PI * 2);
  else if (shape === "square" || shape === "box") ctx.rect(x - r * .88, y - r * .88, r * 1.76, r * 1.76);
  else if (shape === "triangle") { ctx.moveTo(x, y - r * 1.05); ctx.lineTo(x + r * 1.02, y + r * .82); ctx.lineTo(x - r * 1.02, y + r * .82); ctx.closePath(); }
  else if (shape === "diamond") { ctx.moveTo(x, y - r * 1.15); ctx.lineTo(x + r * 1.15, y); ctx.lineTo(x, y + r * 1.15); ctx.lineTo(x - r * 1.15, y); ctx.closePath(); }
  else if (shape === "plus") { ctx.moveTo(x - r, y); ctx.lineTo(x + r, y); ctx.moveTo(x, y - r); ctx.lineTo(x, y + r); }
  else if (shape === "cross") { ctx.moveTo(x - r * .8, y - r * .8); ctx.lineTo(x + r * .8, y + r * .8); ctx.moveTo(x + r * .8, y - r * .8); ctx.lineTo(x - r * .8, y + r * .8); }
  if (shape === "ring" || shape === "box" || shape === "plus" || shape === "cross") ctx.stroke(); else ctx.fill();
}

// ---------------------------------------------------------------- truth tags
export const TAGS = { keys: "Independent truth", sim: "Simulated", judge: "AI judges", count: "Counted", real: "Real data" };
export const tag = (k, text) => `<span class="tag ${k}"><i></i>${esc(text || TAGS[k])}</span>`;

// ---------------------------------------------------------------- local projection for city-scale maps
export function projector(lat0) {
  const k = Math.cos(lat0 * Math.PI / 180);
  return { x: lon => lon * k, y: lat => lat, lon: x => x / k, lat: y => y, k };
}

// in-view callbacks
export function onVisible(node, cb, opts = { threshold: 0.01 }) {
  const io = new IntersectionObserver(es => es.forEach(e => cb(e.isIntersecting, e)), opts);
  io.observe(node); return io;
}
