// Canon's Python inside the visitor's browser. The website has no server: this worker loads Python (Pyodide), the repository's own files from /py and the open data, and then
// answers what app/server.py answers elsewhere, with the same functions (app/api.py).
const PYODIDE = ["https://cdn.jsdelivr.net/pyodide/v0.29.5/full/", "https://unpkg.com/pyodide@0.29.5/"];       // the second only if the first does not answer
const FILES = ["app/core.py", "app/open_engine.py", "app/api.py", "canon/__init__.py", "canon/_trace.py", "canon/rooms.py", "canon/roomgroup.py", "canon/plans.py", "canon/serve.py", "canon/verify.py", "playground.py"];

async function python() {
  let last;
  for (const url of PYODIDE) try { const { loadPyodide } = await import(url + "pyodide.mjs"); return await loadPyodide({ indexURL: url }); } catch (e) { last = e; }
  throw last;
}
const text = async f => { const r = await fetch(new URL(f, import.meta.url)); if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.text(); };
const tell = text => postMessage({ text });

const ready = (async () => {
  tell("Loading Python into your browser: 5 MB, only the first time.");
  const [py, pack, ...src] = await Promise.all([python(), text("../open/dubai.json"), ...FILES.map(f => text("../../py/" + f))]);
  tell("Python is here. Canon is reading its hotels.");
  const put = (f, t) => { const p = "/site/" + f; py.FS.mkdirTree(p.slice(0, p.lastIndexOf("/"))); py.FS.writeFile(p, t); };
  FILES.forEach((f, i) => put(f === "playground.py" ? "web/playground.py" : f, src[i]));
  put("app/static/open/dubai.json", pack);
  return py.runPython("import sys\nsys.path.insert(0, '/site')\nfrom app import api\nfrom app.open_engine import OpenEngine\napi.use(OpenEngine())\napi.answer");
})();
ready.then(() => postMessage({ ready: true }), e => postMessage({ broken: String(e?.message || e) }));

onmessage = async ({ data: { id, path, query, body } }) => {
  try {
    const answer = await ready, r = answer(path, query, body), [status, json] = r.toJs();
    r.destroy();
    postMessage({ id, status, json });
  } catch (e) { console.error(e); postMessage({ id, status: 500, json: JSON.stringify({ error: "Canon could not start in this browser. It needs a current browser and a connection to cdn.jsdelivr.net or unpkg.com, where Python comes from." }) }); }
};
