// The app without a server: what base.js asks goes to a worker of this page, where Canon's Python runs (worker.js).
let worker = null, n = 0, now = "", up = false;
const waiting = new Map(), listeners = new Set();

function start() {
  worker = new Worker(new URL("worker.js", import.meta.url), { type: "module" });
  worker.onmessage = ({ data }) => {
    if (data.ready) { up = true; listeners.clear(); }
    else if (data.text) { now = data.text; for (const f of listeners) f(now); }
    else if (data.id) { waiting.get(data.id)?.(data); waiting.delete(data.id); }
  };
  worker.onerror = e => { for (const [id, f] of waiting) f({ id, status: 500, json: JSON.stringify({ error: "This browser cannot run the demo: " + (e.message || "it does not start module workers") + "." }) }); waiting.clear(); worker = null; };
}

/** While Python loads, `f` hears what is going on. */
export function starting(f) { if (!worker) start(); if (up) return; listeners.add(f); if (now) f(now); }

export async function ask(path, body) {
  if (path === "/api/scale") { const r = await fetch("reports.json"); return r.json(); }       // measured figures: nothing to compute
  if (!worker) start();
  const [p, query = ""] = path.split("?"), id = ++n;
  const { status, json } = await new Promise(done => { waiting.set(id, done); worker.postMessage({ id, path: p, query, body: body ? JSON.stringify(body) : undefined }); });
  const j = JSON.parse(json);
  if (status !== 200) throw new Error(j.error || "Canon did not answer.");
  return j;
}
