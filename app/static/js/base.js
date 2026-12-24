// Helpers and wording shared by every page of the demo.

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, t) => a + (b - a) * t;
export const ease = t => 1 - (1 - clamp(t)) ** 3;
export const smooth = t => { t = clamp(t); return t * t * (3 - 2 * t); };
export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

export const n0 = x => Math.round(x).toLocaleString("en-US");
export const pct = (x, d = 1) => (100 * x).toFixed(d) + "%";
export const ms = x => x < 10 ? x.toFixed(1) : n0(x);
export const plural = (k, one, many) => `${n0(k)} ${k === 1 ? one : many || one + "s"}`;
export const usd = x => "$" + Number(x).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const day = d => new Date(d + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const dayShort = d => new Date(d + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });
export const size = z => !z.length ? "" : z[0] === z[1] ? `${n0(z[0])} sq ft (${n0(z[0] * .0929)} m²)` : `${n0(z[0])} to ${n0(z[1])} sq ft`;
export const stars = k => k ? `<span class="stars" role="img" aria-label="${k} star${k > 1 ? "s" : ""}">${"★".repeat(k)}</span>` : "";

/** The website has no server: there the same Python runs inside the page (browser.js). app/server.py serves these pages at "/", the website at "/demo/". */
export const HOSTED = /\/demo(\/|$)/.test(location.pathname);
/** open: real hotels from open data, invented suppliers, rooms and prices (app/open_engine.py). Otherwise TBO's catalogue. */
export const APP = { open: HOSTED };

const ask = (path, o) => fetch(path, o).catch(() => { throw new Error("The app's server does not answer. Start it again with app\\server.py, then reload this page."); });
export async function api(path, body) {
  if (HOSTED) return (await import("./browser.js")).ask(path, body);
  const r = await ask(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined), j = await r.json();
  if (!r.ok) throw new Error(j.error || "The server did not answer.");
  return j;
}
export const bytes = async path => { const r = await ask(path); if (!r.ok) throw new Error(`${path} is missing.`); return r.arrayBuffer(); };
export const fail = e => `<p class="err" role="alert">${esc(e.message)}</p>`;

/** One animation loop per owner; it stops by itself when `step` returns false. */
export function loop(step) {
  let id = 0, last = 0;
  const run = t => { id = 0; const dt = last ? Math.min(64, t - last) : 16; last = t; if (step(t, dt) === false) last = 0; else id = requestAnimationFrame(run); };
  return { start() { if (!id) id = requestAnimationFrame(run); }, stop() { cancelAnimationFrame(id); id = 0; last = 0; }, get on() { return !!id; } };
}

/** A canvas as sharp as the screen, sized by its box. Returns its size in CSS pixels. */
export function fitCanvas(c, ctx) {
  const dpr = Math.min(devicePixelRatio || 1, 2), w = c.clientWidth, h = c.clientHeight, W = Math.round(w * dpr), H = Math.round(h * dpr);
  if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
  if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { w, h, dpr };
}

// ------------------------------------------------------------------------------- what the check found, in words
export const VERDICT = {
  photos: ["Proved by photos", "The suppliers word it differently, but the photos of these entries tie them to one room. The model never sees photos when it groups names."],
  facts: ["Same room facts", "Every name states the same room type, class, bedrooms and capacity, and no size speaks against it."],
  sizes: ["Sizes agree", "The wording differs and no photos are shared, but the stated sizes agree within 8%."],
  names_only: ["Names only", "The wording differs, and for at least one wording there are no photos or sizes to check with. There the model decided alone."],
  conflict: ["Split again", "The model had joined different wordings, but the stated sizes or the photos speak against it. The rule takes them apart: when in doubt, two categories."],
  two_sizes: ["Two sizes stated", "Every name says the same, but suppliers state clearly different sizes. No name could tell a guest which is meant, so it stays one category and shows the whole range."],
  single: ["One name", "Only one supplier name, so nothing was merged."],
  vague: ["Type not stated", "The supplier did not say which room this is. Canon shows it as it is and never guesses."],
  unseen: ["New in this search", "These names are not in the prepared dictionary and were placed by the rules. The next offline run checks them against photos and sizes."],
};
export const RULE = { facts: "One category", photos: "One category", sizes: "One category", names_only: "One category. The model was sure enough; the setting decides how sure it must be", two_sizes: "One category, with the range of sizes shown", conflict: "Split into two categories" };

// one drawn sign per verdict: what the check looked at, not good or bad
const MARK = {
  photos: `<path d="M1 1h10v10H1z" fill="currentColor"/><circle cx="6" cy="6" r="2.4" fill="var(--bg)"/>`,
  facts: `<path d="M1 1h10v10H1z" fill="currentColor"/>`,
  sizes: `<path d="M1.6 1.6h8.8v8.8H1.6z" fill="none" stroke="currentColor" stroke-width="1.2"/><path d="M1 6h10v5H1z" fill="currentColor"/>`,
  names_only: `<path d="M1.6 1.6h8.8v8.8H1.6z" fill="none" stroke="currentColor" stroke-width="1.2"/>`,
  conflict: `<path d="M0 1h5v10H0zM7 1h5v10H7z" fill="currentColor"/>`,
  two_sizes: `<path d="M.6 .6h10.8v10.8H.6z" fill="none" stroke="currentColor" stroke-width="1.2"/><path d="M1 6h5v5H1z" fill="currentColor"/>`,
  single: `<circle cx="6" cy="6" r="2" fill="currentColor"/>`,
  vague: `<path d="M1.6 1.6h8.8v8.8H1.6z" fill="none" stroke="currentColor" stroke-width="1.2" stroke-dasharray="2 1.6"/>`,
  unseen: `<path d="M6 1v10M1 6h10" stroke="currentColor" stroke-width="1.6"/>`,
};
export const mark = v => `<svg class="mk" viewBox="0 0 12 12" aria-hidden="true">${MARK[v]}</svg>`;
export const verdict = v => `<span class="vd">${mark(v)}${VERDICT[v][0]}</span>`;

/** A supplier's name with each word coloured by what it says. `W` is [[start, length, lane, meaning], ...] from the server. */
export function coloured(name, W) {
  let out = "", at = 0;
  for (const [i, k, lane, means] of W || []) {
    if (i < at) continue;
    out += esc(name.slice(at, i)) + `<span class="w-${lane}"${means ? ` title="${esc(means)}"` : ""}>${esc(name.slice(i, i + k))}</span>`;
    at = i + k;
  }
  return out + esc(name.slice(at));
}
export const LANES = `<p class="lanes"><span class="w-room">the room</span> <span class="w-version">its bed and view</span> <span class="w-offer">the offer</span> <span class="w-check">a check</span> <span class="w-skip">no information</span></p>`;

/** Swap a page and let the browser carry elements with the same view-transition-name across. */
export function morph(change) {
  if (!document.startViewTransition || calm() || document.hidden) return change();
  return document.startViewTransition(change).ready.catch(() => {});
}
