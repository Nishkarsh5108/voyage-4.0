// The evidence sheet: why these names are one room, why these codes are one hotel.
import { $, $$, api, APP, coloured, esc, fail, LANES, mark, n0, pct, plural, VERDICT } from "./base.js";

const box = $("#why");
export function closeWhy() { if (box.open) box.close(); }
box.addEventListener("click", e => { if (e.target === box) box.close(); });

function show(html, hotel) {
  box.innerHTML = `<header><p>${esc(hotel)}</p><button class="shut" autofocus>Close</button></header><div class="page">${html}</div>`;
  $(".shut", box).onclick = () => box.close();
  if (!box.open) box.showModal();
  box.scrollTop = 0;
}
function photos() {                                                               // a photo that does not load leaves no hole
  for (const row of $$(".pics", box)) for (const f of $$("figure", row)) {
    const im = $("img", f);
    im.onload = () => f.classList.add("in");
    im.onerror = () => { f.remove(); if (!$("figure", row)) row.outerHTML = `<p class="quiet">${plural(+row.dataset.n, "photo")} compared. ${+row.dataset.n === 1 ? "It does" : "They do"} not load here.</p>`; };
  }
}

/** Every stated size on one line, and the 8 % within which two sizes count as the same. */
function ruler(e) {
  const P = [];
  e.parts.forEach((p, i) => { if (p.size) P.push([p.size, e.parts.length > 1 ? String(i + 1) : ""]); });
  for (const [, a, b] of e.inside) for (const x of [a, b]) if (!P.some(q => q[0] === x[0])) P.push([x[0], ""]);
  if (new Set(P.map(p => p[0])).size < 2) return "";
  const lo = Math.min(...P.map(p => p[0])), hi = Math.max(...P.map(p => p[0])), pad = Math.max(12, (hi - lo) * .16), a = lo - pad, b = hi + pad, X = v => 100 * (v - a) / (b - a), m = P[0][0];
  const by = new Map(); for (const [v, t] of P) by.set(v, [...(by.get(v) || []), t].filter(Boolean));
  let last = -99, row = 0;
  const marks = [...by].sort((p, q) => p[0] - q[0]).map(([v, t]) => { row = X(v) - last < 9 ? 1 - row : 0; last = X(v); return `<i style="left:${X(v)}%" class="r${row}"><b>${n0(v)}</b>${t.length ? `<span>${t.length > 4 ? t.slice(0, 3).join(", ") + ", …" : t.join(", ")}</span>` : ""}</i>`; }).join("");
  const L = Math.max(0, X(m * .92)), R = Math.min(100, X(m / .92));
  return `<figure class="sizes"><figcaption>Stated sizes in square feet${e.parts.length > 1 ? ", and the wordings that state them" : ""}. The band is what counts as the same as ${n0(m)}: within 8%.</figcaption><div class="line"><u style="left:${L}%;width:${R - L}%"></u>${marks}</div></figure>`;
}

export async function openWhy(cid, family, hotel) {
  show(`<p class="quiet">Collecting the evidence.</p>`, hotel);
  let e;
  try { e = await api("/api/evidence?" + new URLSearchParams({ cid, family })); } catch (x) { show(fail(x), hotel); return; }
  const V = VERDICT[e.verdict], L = [], many = e.parts.length > 1;
  for (const [i, j, a, b] of e.against) L.push(`Wording ${i + 1} states ${n0(a)} sq ft, wording ${j + 1} states ${n0(b)} sq ft.`);
  for (const [, a, b] of e.inside) L.push(`“${a[1]}” states ${n0(a[0])} sq ft, “${b[1]}” states ${n0(b[0])} sq ft.`);
  for (const [i, j, kind, d] of e.links) L.push(kind === "photos" ? `Wording ${i + 1} and ${j + 1} share ${plural(d, "photo")}.` : `Wording ${i + 1} and ${j + 1} both state about ${n0(d)} sq ft.`);
  const part = (p, i) => `<li class="part">${many ? `<h3>Wording ${i + 1}</h3>` : ""}<div>
    <ul class="names${p.names.length > 14 ? " cols" : ""}">${p.names.map((x, k) => `<li>${coloured(x, p.words?.[k])}</li>`).join("")}</ul>${p.more ? `<p class="quiet">and ${n0(p.more)} more</p>` : ""}
    ${p.facts?.length ? `<p class="read">${p.facts.map(f => `<span><code>${esc(f.words)}</code> ${esc(f.fact)}: ${esc(f.value)}</span>`).join(" ")}</p>` : ""}
    ${p.size ? `<p class="quiet">States ${n0(p.size)} sq ft.</p>` : ""}
    ${p.photos.length ? `<div class="pics" data-n="${p.n_photos}">${p.photos.map(u => `<figure class="${u.shared ? "shared" : ""}"><img alt="room photo" src="${esc(u.url)}">${u.shared ? "<figcaption>also on another wording</figcaption>" : ""}</figure>`).join("")}</div>` : ""}</div></li>`;
  show(`<h2>${esc(e.title)}</h2>
    <div class="found">${mark(e.verdict)}<p><b>${V[0]}.</b> ${V[1]}</p></div>
    ${e.split_from ? `<p>The model had joined this with “${esc(e.split_from)}”. Sizes or photos spoke against it, so the rule split them.</p>` : ""}
    ${ruler(e)}
    ${L.length ? `<ul class="say">${L.slice(0, 8).map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    <div class="heard"><h3>${many ? `${n0(e.names)} names in ${e.parts.length} wordings` : plural(e.names, "supplier name")}</h3>${LANES}</div>
    <ol>${e.parts.slice(0, 12).map(part).join("")}</ol>${e.parts.length > 12 ? `<p class="quiet">and ${e.parts.length - 12} more wordings</p>` : ""}`, hotel);
  photos();
}

export function hotelWhy(h) {
  const T = { agrees: "Their phone or website agrees.", differs: "Their phone and website differ.", none: "There is no phone or website to compare." }, C = h.match.codes;
  const col = (k, f = esc) => C.map(x => `<td>${f(x[k]) || "<span class='quiet'>none</span>"}</td>`).join("");
  const one = APP.open ? "Listing" : "Code", last = APP.open ? `<tr><th scope="row">Position</th>${C.map(x => `<td>${x.lat.toFixed(5)}, ${x.lon.toFixed(5)}</td>`).join("")}</tr>` : `<tr><th scope="row">Phone</th>${col("phone")}</tr>`;
  show(`<h2>${C.length} ${APP.open ? "listings" : "TBO codes"}, one hotel</h2>
    <div class="found">${mark("facts")}<p>${APP.open ? "These listings are real: each comes from an open list that names and places its hotels on its own. " : ""}The model saw the names, the map pins and the postcodes. Phone and website were kept from it and are used here to check it.</p></div>
    <ul class="pairs">${h.match.pairs.map(p => `<li><b>${one} ${p.a} and ${one.toLowerCase()} ${p.b}</b><span class="gap"><i style="width:${Math.min(100, 3 + p.metres / 5)}%"></i></span><span>${n0(p.metres)} m apart. The model is ${pct(p.p)} sure${p.second ? ", too little to join them by itself: the second look or a third listing did" : ""}. ${T[p.check]}</span></li>`).join("")}</ul>
    <div class="wide"><table class="codes"><tr><th></th>${C.map((x, i) => `<th scope="col">${one} ${i + 1}${APP.open ? `, ${esc(x.code)}` : ""}</th>`).join("")}</tr><tr><th scope="row">Name</th>${col("name")}</tr><tr><th scope="row">Address</th>${col("address")}</tr>${last}<tr><th scope="row">Website</th>${col("web")}</tr></table></div>`, h.name);
}
