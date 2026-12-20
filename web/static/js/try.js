// 04 · Try it. The room rules of canon/ as they run at search time. The presets were worked out beforehand by the same code; as soon as the
// visitor changes a name, Python itself starts in the browser (Pyodide) and runs exact copies of the repository's files from /py.
import { $, $$, el, esc } from "./util.js";

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.29.5/full/";
const FILES = ["canon/__init__.py", "canon/_trace.py", "canon/rooms.py", "canon/roomgroup.py", "canon/plans.py", "canon/serve.py", "playground.py"];
// the offline half of canon/roomgroup.py needs numpy and numba; the rules used here do not, so two empty stand-ins keep the download small
const STAND_INS = { "numpy.py": "", "numba.py": "def njit(*a, **k):\n    return a[0] if a and callable(a[0]) else (lambda f: f)\nprange = range\n" };

let ready = null;
function python(say) {
  return ready ||= (async () => {
    say("Starting Python in your browser. The first time takes a few seconds.");
    const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
    const py = await loadPyodide({ indexURL: PYODIDE });
    const src = await Promise.all(FILES.map(async f => { const r = await fetch("py/" + f); if (!r.ok) throw new Error(`${f}: ${r.status}`); return [f, await r.text()]; }));
    py.FS.mkdirTree("/site/canon");
    for (const [f, text] of [...src, ...Object.entries(STAND_INS)]) py.FS.writeFile("/site/" + f, text);
    return py.runPython("import sys, json\nsys.path.insert(0, '/site')\nfrom playground import group_names\nlambda hotel, text: json.dumps(group_names(hotel, text.split('\\n')))");
  })().catch(e => { ready = null; throw e; });
}

// neighbouring words with one meaning read as one
export function chips(tokens) {
  const out = [];
  for (const t of tokens) {
    const last = out.at(-1);
    if (last && last.lane === t.lane && last.means === t.means && t.means) last.raw += " " + t.raw; else out.push({ ...t });
  }
  return out.map(t => `<span class="tk-${t.lane}" title="${esc({ room: "room", version: "version of the room", offer: "offer", check: "not identity", skip: "ignored" }[t.lane] + (t.means ? ": " + t.means : ""))}">${esc(t.raw)}</span>`).join(" ");
}

// room category, then rate plan; bed and view stay with each name
export const planText = plan => plan.filter(x => !/not stated/.test(x)).join(", ");
export function roomsHTML(rooms) {
  return rooms.map(r => {
    const P = new Map();
    for (const v of r.versions) for (const n of v.names) { const t = planText(n.plan); P.set(t, [...(P.get(t) || []), n]); }
    const bed = n => /not stated/.test(n.version) ? "" : ` <small>${esc(n.version)}</small>`;
    return `<article class="tr-room ${r.stated ? "" : "vague"}"><h4>${esc(r.room)}</h4>${[...P].sort((a, b) => !a[0] - !b[0]).map(([t, ns]) => `<div class="tr-ver"><span class="tr-v ${t ? "on" : ""}">${esc(t || "terms not in the name")}</span><ul>${
      ns.map(n => `<li class="raw">${chips(n.tokens)}${bed(n)}</li>`).join("")}</ul></div>`).join("")}</article>`;
  }).join("");
}

export function initTry(S) {
  const names = $("#tryNames"), hotel = $("#tryHotel"), out = $("#tryOut"), status = $("#tryStatus"), presets = $("#tryPresets");
  const show = (rooms, n, text) => { out.innerHTML = roomsHTML(rooms); const k = rooms.filter(r => r.stated).length; $("#tryCount").textContent = `${n} name${n === 1 ? "" : "s"} → ${k} room${k === 1 ? "" : "s"}`; status.textContent = text; };
  function preset(k) {
    const p = S.presets[k];
    $$("button", presets).forEach((b, i) => b.classList.toggle("on", i === k));
    names.value = p.names.join("\n"); hotel.value = p.hotel;
    show(p.rooms, p.names.length, "Example, worked out beforehand by the same code. Change any name to run it here.");
  }
  S.presets.forEach((p, k) => { const b = el("button", "", esc(p.label)); b.type = "button"; b.addEventListener("click", () => preset(k)); presets.append(b); });
  let timer = null, turn = 0;
  async function run() {
    const me = ++turn;
    $$("button", presets).forEach(b => b.classList.remove("on"));
    try {
      const group = await python(t => { status.textContent = t; });
      if (me !== turn) return;
      const text = names.value.split("\n").slice(0, 200).join("\n"), t0 = performance.now(), rooms = JSON.parse(group(hotel.value, text)), ms = performance.now() - t0;
      show(rooms, new Set(text.split("\n").map(x => x.trim()).filter(Boolean)).size, `Ran in your browser in ${ms < 10 ? ms.toFixed(1) : Math.round(ms)} ms. Nothing left this page.`);
    } catch (e) { console.error(e); status.textContent = "Python could not start here (it is loaded from cdn.jsdelivr.net). The examples above still work."; }
  }
  for (const f of [names, hotel]) f.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 350); });
  preset(0);
}
