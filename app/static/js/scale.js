// The world run: every record of the demo file is a light, and every match the engine makes now turns it orange. Below it the measured figures.
import { $, $$, api, APP, bytes, calm, clamp, esc, fail, fitCanvas, lerp, loop, ms, n0, pct } from "./base.js";
import { program, rgba } from "./chart.js";

const FG = "#ece7da", SIGNAL = "#ff5a14", SECOND = "#ffc233", GROUND = "#12110d", EARTH = 40_075_017;
const VS = `#version 300 es
precision highp float; in vec2 a_p; uniform vec2 u_c, u_res; uniform float u_s, u_size, u_n, u_w; out float v_new;
void main(){ gl_Position = vec4((a_p - u_c) * u_s * 2.0 / u_res, 0.0, 1.0); float i = float(gl_VertexID); v_new = u_n < 0.0 ? 0.0 : i > u_n ? -1.0 : clamp(1.0 - (u_n - i) / u_w, 0.0, 1.0); gl_PointSize = u_size * (1.0 + 2.2 * max(0.0, v_new)); }`;
const FS = `#version 300 es
precision highp float; in float v_new; uniform vec4 u_col; uniform float u_shape; out vec4 o;
void main(){ if (v_new < 0.0) discard; vec2 q = gl_PointCoord * 2.0 - 1.0; if (u_shape > 0.5 && u_shape < 1.5 && length(q) > 1.0) discard; if (u_shape > 1.5 && max(abs(q.x), abs(q.y)) > 0.82) discard; o = vec4(u_col.rgb * u_col.a, u_col.a); }`;
const mx = lon => lon / 360, my = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360)) / (2 * Math.PI), lonOf = x => x * 360, latOf = y => Math.atan(Math.exp(y * 2 * Math.PI)) * 360 / Math.PI - 90;
const flat = b => { const f = new Float32Array(b); for (let i = 0; i < f.length; i += 2) { f[i] = mx(f[i]); f[i + 1] = my(f[i + 1]); } return f; };
/** "Name | type | address", as the language model read a record, in two parts. */
const apart = t => { const [name, ...more] = t.split(" | "); return [name, more.join(", ").replace(/\bunknown(, |$)/g, "").replace(/, $/, "")]; };
let world = null;                                                                 // the points and the two sources, read once

class World {
  constructor(root) {
    [this.c1, this.c2] = $$("canvas", root); this.root = root; this.ctx = this.c2.getContext("2d");
    const gl = this.gl = this.c1.getContext("webgl2", { antialias: false, premultipliedAlpha: true, alpha: true });
    if (gl) { this.P = program(gl, VS, FS); this.v = {}; }
    this.x = 0; this.y = 0; this.s = 1000; this.goal = null; this.n1 = 0; this.n2 = 0; this.t = 1; this.first = 0; this.pairs = null; this.at = null; this.frame = null; this.stay = "all"; this.moved = () => {};   // stay: the view to keep when the window changes
    this.anim = loop((_, dt) => this.step(dt));
    this.ro = new ResizeObserver(() => { this.fit(); if (this.stay) this[this.stay](false); this.anim.start(); }); this.ro.observe(root);
    let p = null;
    const c = this.c2;
    c.addEventListener("pointerdown", e => { p = [e.clientX, e.clientY]; c.setPointerCapture(e.pointerId); });
    c.addEventListener("pointermove", e => { if (!p) return; this.goal = null; this.x -= (e.clientX - p[0]) / this.s; this.y += (e.clientY - p[1]) / this.s; p = [e.clientX, e.clientY]; this.stay = ""; this.moved(); this.anim.start(); });
    for (const k of ["pointerup", "pointercancel"]) c.addEventListener(k, () => { p = null; });
    c.addEventListener("dblclick", e => { const r = c.getBoundingClientRect(); this.zoom(2.6, e.clientX - r.left, e.clientY - r.top); });
    this.fit();
  }
  destroy() { this.dead = true; this.anim.stop(); this.ro.disconnect(); this.gl?.getExtension("WEBGL_lose_context")?.loseContext(); }
  fit() { const { w, h, dpr } = fitCanvas(this.c2, this.ctx); fitCanvas(this.c1); this.w = w; this.h = h; this.dpr = dpr; }
  buffer(name, data) { const gl = this.gl; if (!gl) return; const v = this.v[name] ||= { b: gl.createBuffer(), vao: gl.createVertexArray() }; gl.bindVertexArray(v.vao); gl.bindBuffer(gl.ARRAY_BUFFER, v.b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); gl.enableVertexAttribArray(this.P.a.a_p); gl.vertexAttribPointer(this.P.a.a_p, 2, gl.FLOAT, false, 0, 0); gl.bindVertexArray(null); }
  points(p) { this.p = p; this.buffer("all", p); this.anim.start(); }
  /** p: [ax, ay, bx, by] per match; the first `first` are the first model's. Each part is drawn from west to east. */
  matches(p, first, play) {
    const n = p.length / 4, ix = [...Array(n).keys()].sort((i, j) => (i >= first) - (j >= first) || p[4 * i] - p[4 * j]), q = new Float32Array(p.length), a = new Float32Array(2 * n);
    ix.forEach((i, k) => { q.set(p.subarray(4 * i, 4 * i + 4), 4 * k); a[2 * k] = p[4 * i]; a[2 * k + 1] = p[4 * i + 1]; });
    this.pairs = q; this.first = first; this.n = n; this.buffer("lines", q); this.buffer("one", a.subarray(0, 2 * first)); this.buffer("two", a.subarray(2 * first));
    this.t = play && !calm() ? 0 : 1; this.anim.start();
  }
  /** The whole world, with room for the text below Australia. In a narrow window the title stands above the map. */
  all(soft = true) { this.stay = "all"; this.at = null; const s = clamp((this.h - 215) / (my(74) - my(-39)), 340, this.w); this.fly({ s, x: .012, y: my(74) - (this.h / 2 - (this.w > 980 ? 30 : 185)) / s }, soft); }
  /** The part of the world where both sources have records, between the text on the left and the figure on the right. */
  part(soft = true) {
    if (!this.frame) return;
    this.stay = "part"; this.at = null;
    const [w, s, e, n] = this.frame, wide = this.w > 980, L = wide ? 72 + 4.85 * clamp(.056 * this.w, 44, 104) : 20, R = wide ? 90 + .278 * this.w : 20, T = wide ? 45 : 185, B = wide ? 45 : 14, k = Math.min((this.w - L - R) / (mx(e) - mx(w)), (this.h - T - B) / (my(n) - my(s)));
    this.fly({ s: k, x: (mx(w) + mx(e)) / 2 + (this.w / 2 - (L + this.w - R) / 2) / k, y: (my(n) + my(s)) / 2 + (T - B) / 2 / k }, soft);
  }
  zoom(f, x = this.w / 2, y = this.h / 2) { const g = this.goal || this, s = clamp(g.s * f, this.w * .7, 6e7), dx = x - this.w / 2, dy = y - this.h / 2; this.stay = ""; this.fly({ s, x: g.x + dx / g.s - dx / s, y: g.y - dy / g.s + dy / s }); this.moved(); }
  /** Go and look at one match: the pair of the run that fits what the list says about it. */
  see(e) {
    if (!this.pairs) return;
    const X = mx(e.lon), Y = my(e.lat), M = EARTH * Math.cos(e.lat * Math.PI / 180), q = this.pairs; let best = 0, d = 1e18;
    for (let i = 0; i < q.length; i += 4) { const far = Math.hypot(q[i] - X, q[i + 1] - Y) * M; if (far < 400) { const off = far + 3 * Math.abs(Math.hypot(q[i] - q[i + 2], q[i + 1] - q[i + 3]) * M - e.metres); if (off < d) { d = off; best = i; } } }
    if (d > 1e17) return;
    this.at = { a: e.a, b: e.b, p: q.subarray(best, best + 4), second: best / 4 >= this.first }; this.stay = "";
    this.fly({ s: clamp(170 / Math.max(e.metres, 30) * M, 1e5, 6e7), x: (q[best] + q[best + 2]) / 2, y: (q[best + 1] + q[best + 3]) / 2 }); this.moved();
  }
  fly(v, soft = true) { if (soft && !calm()) { this.goal = v; this.from = { s: this.s, x: this.x, y: this.y }; this.k = 0; const far = Math.hypot(v.x - this.x, v.y - this.y); this.low = Math.min(this.s, v.s, .55 * this.w / Math.max(far, 1e-9)); } else { Object.assign(this, v); this.goal = null; } this.anim.start(); }
  step(dt) {
    if (this.dead) return false;
    let more = false;
    if (this.goal) {                                                              // up, across and down again
      const g = this.goal, f = this.from; this.k = Math.min(1, this.k + dt / 1500); const e = this.k < .5 ? 4 * this.k ** 3 : 1 - (-2 * this.k + 2) ** 3 / 2, dip = Math.sin(Math.PI * e), base = lerp(Math.log(f.s), Math.log(g.s), e), low = Math.min(base, Math.log(this.low));
      this.s = Math.exp(lerp(base, low, dip)); const z = f.s === g.s ? e : clamp((1 / f.s - 1 / Math.exp(base)) / (1 / f.s - 1 / g.s)), m = lerp(e, Number.isFinite(z) ? z : e, Math.abs(Math.log(f.s / g.s)) > 1 ? .5 : 0);
      this.x = lerp(f.x, g.x, m); this.y = lerp(f.y, g.y, m);
      if (this.k >= 1) { Object.assign(this, g); this.goal = null; } else more = true;
    }
    if (this.t < 1) { this.t = Math.min(1, this.t + dt / 3400); this.tick?.(this.t); more = true; }
    this.paint();
    return more;
  }
  xy(x, y) { return [this.w / 2 + (x - this.x) * this.s, this.h / 2 - (y - this.y) * this.s]; }
  paint() {
    const gl = this.gl, near = clamp(Math.log(this.s / this.w) / Math.log(8000)), dpr = this.dpr;
    if (gl && this.p) {
      const U = this.P.u; gl.viewport(0, 0, this.c1.width, this.c1.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.useProgram(this.P.p);
      gl.uniform2f(U.u_c, this.x, this.y); gl.uniform2f(U.u_res, this.w, this.h); gl.uniform1f(U.u_s, this.s);
      const put = (name, mode, n, col, size, shape = 0, upto = -1, from = 0) => { if (n <= 0) return; gl.bindVertexArray(this.v[name].vao); gl.uniform4fv(U.u_col, col); gl.uniform1f(U.u_size, size * dpr); gl.uniform1f(U.u_shape, shape); gl.uniform1f(U.u_n, upto); gl.uniform1f(U.u_w, Math.max(60, .12 * n)); gl.drawArrays(mode, from, n); };
      const N = this.p.length / 2, size = lerp(1, 7, near), dim = this.pairs ? .7 : 1;
      put("all", gl.POINTS, N, rgba(FG, lerp(.3, .8, near) * dim), size, near > .3 ? 1 : 0);
      if (this.pairs) {
        const a = clamp(this.t / .72), b = clamp((this.t - .74) / .26);
        if (near > .3) { put("lines", gl.LINES, 2 * this.first, rgba(SIGNAL, .9), 1); put("lines", gl.LINES, 2 * (this.n - this.first), rgba(SECOND, .9), 1, 0, -1, 2 * this.first); }
        put("one", gl.POINTS, this.first, rgba(SIGNAL, .85), lerp(1.35, 8, near), near > .3 ? 1 : 0, this.t >= 1 ? -1 : a * this.first);
        if (b > 0) put("two", gl.POINTS, this.n - this.first, rgba(SECOND, .85), lerp(1.35, 8, near), near > .3 ? 1 : 0, this.t >= 1 ? -1 : b * (this.n - this.first));
      }
      gl.bindVertexArray(null);
    }
    this.grid(near);
  }
  /** Meridians, parallels and their figures; close up also the two records of the match you are looking at. */
  grid(near) {
    const c = this.ctx, { w, h } = this, step = [30, 10, 5, 1, .5, .1, 1 / 60, 1 / 120, 1 / 600].find(d => d / 360 * this.s < 330) || 1 / 600, say = (d, a, b) => { d = Math.round(d * 6000) / 6000; const D = Math.abs(d), g = Math.floor(D + 1e-9), m = (D - g) * 60; return `${g}°${step < 1 ? (step < 1 / 60 ? m.toFixed(1).padStart(4, "0") : String(Math.round(m)).padStart(2, "0")) + "′" : ""}${d < 0 ? b : d > 0 ? a : ""}`; };
    c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); c.clearRect(0, 0, w, h); c.font = `400 10px "Plex Mono", Consolas, monospace`; c.textBaseline = "top";
    const l0 = lonOf(this.x - w / 2 / this.s), l1 = lonOf(this.x + w / 2 / this.s), b0 = latOf(this.y - h / 2 / this.s), b1 = latOf(this.y + h / 2 / this.s);
    c.strokeStyle = c.fillStyle = FG; c.lineWidth = 1; const label = (t, x, y) => { c.save(); c.globalAlpha = 1; c.strokeStyle = GROUND; c.lineWidth = 4; c.strokeText(t, x, y); c.restore(); c.fillText(t, x, y); };
    for (let i = Math.ceil(l0 / step); i * step <= l1; i++) { if (Math.abs(i * step) > 180) continue; const x = Math.round(this.xy(mx(i * step), 0)[0]) + .5; c.globalAlpha = .09; c.beginPath(); c.moveTo(x, 0); c.lineTo(x, h); c.stroke(); if (x > 20 && x < w - 50) { c.globalAlpha = .6; label(say(i * step, "E", "W"), x + 4, 5); } }
    for (let i = Math.ceil(b0 / step); i * step <= b1; i++) { if (Math.abs(i * step) > 84) continue; const y = Math.round(this.xy(0, my(i * step))[1]) + .5; c.globalAlpha = .09; c.beginPath(); c.moveTo(0, y); c.lineTo(w, y); c.stroke(); if (y > 24 && y < h - 16) { c.globalAlpha = .6; c.textAlign = "right"; label(say(i * step, "N", "S"), w - 6, y + 3); c.textAlign = "left"; } }
    c.globalAlpha = 1;
    if (this.frame && near < .45) {                                               // the limit of the part, as a chart marks one
      const [W, S, E, N] = this.frame, A = this.xy(mx(W), my(N)), B = this.xy(mx(E), my(S)), x = Math.round(A[0]) - 6.5, y = Math.round(A[1]) - 6.5, X = Math.round(B[0]) + 6.5, Y = Math.round(B[1]) + 6.5;
      c.globalAlpha = .75; c.strokeRect(x, y, X - x, Y - y);
      if (x > 150) { c.globalAlpha = 1; c.font = `500 13px Archivo, sans-serif`; c.textAlign = "right"; c.textBaseline = "alphabetic"; c.lineWidth = 4; c.strokeStyle = GROUND; ["Here both", "sources have", "records"].forEach((t, i) => { const ty = (y + Y) / 2 - 12 + 16 * i; c.strokeText(t, x - 9, ty); c.fillText(t, x - 9, ty); }); c.textAlign = "left"; c.lineWidth = 1; }
      c.globalAlpha = 1;
    }
    if (this.at && !this.goal) {
      const [ax, ay, bx, by] = this.at.p, A = this.xy(ax, ay), B = this.xy(bx, by), up = A[1] <= B[1], hue = this.at.second ? SECOND : SIGNAL;
      c.strokeStyle = hue; c.lineWidth = 2; c.beginPath(); c.moveTo(...A); c.lineTo(...B); c.stroke();
      c.textBaseline = "middle"; c.lineWidth = 5; c.strokeStyle = GROUND; c.lineJoin = "round";
      for (const [P, t, src, top] of [[A, this.at.a, "Overture", up], [B, this.at.b, "OpenStreetMap", !up]]) {
        c.fillStyle = hue; c.beginPath(); if (src === "Overture") c.arc(...P, 7, 0, 7); else c.rect(P[0] - 6, P[1] - 6, 12, 12); c.fill();
        const y = P[1] + (top ? -30 : 30), x = P[0] + 4, [name, more] = apart(t), dy = top ? -21 : 21; c.fillStyle = FG;
        c.font = `680 21px Archivo, "Plex Arabic", sans-serif`; c.strokeText(name, x, y); c.fillText(name, x, y);
        c.font = `400 13px Archivo, sans-serif`; const line = src + (more ? ": " + more : ""); c.strokeText(line, x, y + dy); c.globalAlpha = .8; c.fillText(line, x, y + dy); c.globalAlpha = 1;
      }
    }
  }
}

// ------------------------------------------------------------------------------------------ figures, drawn to scale
const pick = (o, f) => Object.entries(o).filter(([, v]) => v.average_precision).map(([k, v]) => [k, v.average_precision, /^our/.test(k)]).filter(([k]) => !f || f(k)).sort((a, b) => b[1] - a[1]);
/** One dot per method on one line; ours in the signal colour. */
const dots = (rows, lo, hi, ticks, say, head) => { const X = v => 100 * (v - lo) / (hi - lo); return `<table class="dots"><thead><tr><th scope="col">${head[0]}</th><td class="ax">${ticks.map(t => `<i style="left:${X(t)}%">${say(t, 1)}</i>`).join("")}</td><th scope="col" class="n">${head[1]}</th></tr></thead><tbody>${rows.map(([k, v, us]) => `<tr class="${us ? "us" : ""}"><th scope="row">${esc(k)}</th><td><span class="tr">${ticks.map(t => `<i style="left:${X(t)}%"></i>`).join("")}<b style="left:${X(v)}%"></b></span></td><td class="n">${say(v)}</td></tr>`).join("")}</tbody></table>`; };

/** The measured figures, from reports/models. */
function sheets(view, on) {
  api("/api/scale").then(s => {
    if (!on()) return;
    const L = s.serve, R = s.room_group, K = s.scale, J = s.pair_llm, box = $(".sheets", view), three = (v, ax) => ax ? v.toFixed(1) : v.toFixed(3), out = [];
    const part = (h, p, body, foot = "") => out.push(`<section><div><h2>${h}</h2><p>${p}</p>${foot ? `<p class="quiet">${foot}</p>` : ""}</div><div>${body}</div></section>`);
    if (J) {
      const r = v => J.results[v].recall_at_threshold, d = J.against_today["student_small, with cheap"].recall_at_threshold.range_95;
      part("The second look", `The first model is unsure about some pairs. Simple checks then compare address, brand and rival candidates, and a small language model that we trained ourselves reads both records. It runs on our own machine, offline. On ${n0(J.pairs)} test pairs:`,
        dots([["First model alone", r("today")], ["With the simple checks", r("cheap: fields and rivals")], ["With the checks and our language model", r("student_small, with cheap"), true]], .86, .96, [.86, .88, .90, .92, .94, .96], (v, ax) => pct(v, ax ? 0 : 1), ["At 95% precision", "True matches found"]),
        `The gain is ${(100 * d[0]).toFixed(1)} to ${(100 * d[1]).toFixed(1)} points (95% range). Most of it comes from the simple checks.`);
    }
    if (K) {
      const V = K.speed.filter(x => x.total_s), top = Math.max(...V.map(x => x.total_s));
      part("Matching the world's hotels", `${n0(K.records.total)} real hotel records from ${K.records.countries} countries, matched on ${K.machine.cpu_threads} CPU threads without a GPU.`,
        `<table class="bars"><thead><tr><th scope="col">Records</th><th scope="col" class="n">Pairs compared</th><td></td><th scope="col" class="n">Time</th><th scope="col" class="n">Records a second</th></tr></thead><tbody>${V.map(x => `<tr class="${x.data === "real" ? "" : "sim"}"><th scope="row">${n0(x.records)}${x.data === "real" ? "" : " <small>partly simulated</small>"}${x.threads === 1 ? " <small>on one thread</small>" : ""}</th><td class="n">${n0(x.pairs)}</td><td class="tk"><i style="width:${(100 * x.total_s / top).toFixed(2)}%"></i></td><td class="n">${x.total_s < 90 ? x.total_s.toFixed(1) + " s" : (x.total_s / 60).toFixed(1) + " min"}</td><td class="n">${n0(x.records_per_s)}</td></tr>`).join("")}</tbody></table>`);
      const B = K.embedding_baseline;
      part("Are two records one hotel?", `${n0(K.labels.test)} pairs from parts of the world the model never saw. The answers come from phone numbers and websites, which the model is not shown.`,
        dots(pick(K.quality, k => k !== "ours, real training pairs only"), .85, 1, [.85, .9, .95, 1], (v, ax) => ax ? v.toFixed(2) : v.toFixed(3), ["Method", "Average precision"]),
        B?.sample_pairs ? `On ${n0(B.sample_pairs)} of these pairs a downloaded language model (multilingual-e5-small) reaches ${B["multilingual-e5-small, distance-damped"].average_precision.toFixed(3)}, ours ${B["ours on the same pairs"].average_precision.toFixed(3)}.` : "");
    }
    if (L) {
      const V = [["TBO, all of Dubai", L.real_search], ["5 suppliers, 2,000 hotel answers", L.typical_2000_hotel_answers, 1], ...L.simulated.map(x => [`${x.suppliers} suppliers, whole city`, x, 1])], a = Math.log10(5), b = Math.log10(3000), X = v => 100 * (Math.log10(v) - a) / (b - a), T = [[10, "10 ms"], [100, "100 ms"], [1000, "1 s"]];
      part("Merging at search time", `Measured on ${esc(L.cpu)}. All mappings are prepared offline, so a search only looks them up.`,
        `<table class="dots span"><thead><tr><th scope="col">Search</th><th scope="col" class="n">Offers</th><td class="ax">${T.map(([v, t]) => `<i style="left:${X(v)}%">${t}</i>`).join("")}</td><th scope="col" class="n">Typical</th><th scope="col" class="n">Slowest 1%</th><th scope="col" class="n">Searches a second</th></tr></thead><tbody>${V.map(([k, v, sim]) => `<tr class="${sim ? "sim" : "us"}"><th scope="row">${k}</th><td class="n">${n0(v.offers)}</td><td><span class="tr">${T.map(([t]) => `<i style="left:${X(t)}%"></i>`).join("")}<u style="left:${X(v.p50_ms)}%;width:${X(v.p99_ms) - X(v.p50_ms)}%"></u><b style="left:${X(v.p50_ms)}%"></b></span></td><td class="n">${ms(v.p50_ms)} ms</td><td class="n">${ms(v.p99_ms)} ms</td><td class="n">${v.searches_per_second_per_core < 10 ? v.searches_per_second_per_core.toFixed(1) : n0(v.searches_per_second_per_core)}</td></tr>`).join("")}</tbody></table>`,
        "Suppliers beyond TBO are simulated: hollow marks. The time axis is logarithmic; the line runs from the typical search to the slowest 1%.");
    }
    if (R) part("Are two room names one room?", `${n0(R.pairs.test)} pairs from hotels the model never saw. The answers come from shared photos and equal sizes, not from names, and contain some errors.`, dots(pick(R.pairwise), .4, 1, [.4, .6, .8, 1], three, ["Method", "Average precision"]));
    box.innerHTML = out.join("");
  }).catch(e => { if (on()) $(".sheets", view).innerHTML = fail(e); });
}

export function scalePage(view) {
  if (APP.open) {                                                                 // the run over the world's hotels needs 905,000 records and a native engine
    let on = true;
    view.innerHTML = `<article class="scale"><header class="head"><h1>Measured on the full data</h1><div><p>Millions of hotel records and TBO's whole catalogue do not fit into a web page. These figures come from the runs on them. Every one is in the repository's reports, with what it was measured against.</p><p class="quiet">The live run over 905,000 hotel records is in the video of our submission.</p></div></header><div class="sheets"><p class="quiet">Loading the figures.</p></div></article>`;
    sheets(view, () => on);
    return () => { on = false; };
  }
  let alive = true, W = null, clock = 0, w = null, racing = false, started = 0;
  view.innerHTML = `<article class="scale"><section class="night sky" data-view="all"><canvas class="gl" aria-hidden="true"></canvas><canvas class="ink" aria-hidden="true"></canvas>
    <div class="side"><header><h1>Match real hotels now</h1><button class="btn" id="go">Start</button></header><p class="note">Real hotel records from OpenStreetMap and Overture Maps, matched from nothing on this computer while you watch. It uses the setting at which 95% of the matches were right on test pairs. The language model read the uncertain pairs beforehand; the run looks its answers up.</p><div class="stages" aria-live="polite"></div></div>
    <div class="big"><b></b><p></p></div><div class="nav"><button data-z="2.6" aria-label="Zoom in">+</button><button data-z=".38" aria-label="Zoom out">−</button><button data-to="part">Florida to Peru</button><button data-to="all">Whole world</button></div></section>
    <section class="night finds" hidden></section><div class="sheets"><p class="quiet">Loading the figures.</p></div></article>`;
  const sky = $(".sky", view), go = $("#go", view), big = $(".big", view), stages = $(".stages", view), finds = $(".finds", view), nav = $(".nav", view);
  W = new World(sky);
  W.moved = () => sky.classList.add("near");
  const show = v => { W[v](); sky.classList.remove("near"); sky.dataset.view = v; };
  for (const b of $$("button", nav)) b.onclick = () => b.dataset.to ? show(b.dataset.to) : W.zoom(+b.dataset.z);
  const tell = (n, t) => { $("b", big).textContent = n; $("p", big).innerHTML = t; };
  (world ? Promise.resolve(world) : Promise.all([bytes("/api/world/points"), api("/api/world/parts")]).then(([b, parts]) => (world = { p: flat(b), ...parts }))).then(x => {
    if (!alive) return;
    W.frame = x.frame; W.points(x.p); if (w?.seconds) { W.part(false); sky.dataset.view = "part"; }
    if (!w?.seconds && !w?.running) tell(n0(x.p.length / 2), `hotel records, each one a light. ${n0(x.osm)} come from OpenStreetMap, from all over the world. ${n0(x.overture)} are one part of Overture Maps, mainly Florida to Peru. Only there can the two sources match.`);
  }).catch(e => { if (alive) tell("", esc(e.message)); });

  // ---------------------------------------------------------------------------------------- the run
  const sum = () => (w?.stages || []).reduce((a, x) => a + x.seconds, 0);
  function lay() {
    if (!w?.stages) { stages.innerHTML = ""; return; }
    const done = sum(), now = w.running ? Math.max(done, (performance.now() - started) / 1000) : done, all = Math.max(now, .1); let at = 0;
    const row = (t, s, on) => { const r = `<li class="${on ? "on" : ""}"><span>${esc(t)}</span><small>${s.toFixed(1)} s</small><i style="margin-left:${100 * at / all}%;width:${Math.max(.4, 100 * s / all)}%"></i></li>`; at += s; return r; };
    stages.innerHTML = `<ol>${w.stages.map(x => row(x.text, x.seconds)).join("")}${w.running ? row(w.stage, now - done, true) : ""}</ol>`;
    if (w.running) tell(now.toFixed(1) + " s", esc(w.stage) + ".");
  }
  const spin = () => { clock = 0; if (!alive || !w?.running) return; lay(); clock = setTimeout(spin, 80); };
  async function race(start) {
    if (racing) return;
    racing = true;
    try {
      if (start) { W.pairs = null; show("part"); finds.hidden = true; started = performance.now(); }
      const fresh = start; w = start ? await api("/api/world", {}) : await api("/api/world");
      if (w.running && !fresh) started = performance.now() - 1000 * sum();
      go.disabled = !!w.running; go.textContent = w.running ? "Running" : w.seconds ? "Run again" : "Start";
      if (w.running) spin();
      while (alive && w.running) { await new Promise(r => setTimeout(r, 200)); w = await api("/api/world"); }
      if (!alive) return;
      go.disabled = false; go.textContent = w.seconds ? "Run again" : "Start"; lay();
      if (w.error) tell("", `<span class="err">${esc(w.error)}</span>`);
      else if (w.seconds) await finish(fresh);
    } catch (e) { if (alive) { go.disabled = false; tell("", `<span class="err">${esc(e.message)}</span>`); } }
    finally { racing = false; }
  }
  async function finish(play) {
    const p = flat(await bytes("/api/world/pairs")); if (!alive) return;
    const first = w.found === undefined ? w.joined : w.joined - w.found, text = `matches between the two sources, out of ${n0(w.pairs)} pairs compared in ${w.seconds.toFixed(1)} s.${w.found ? `<br><span class="k1">${n0(first)} from the first model</span> <span class="k2">${n0(w.found)} found by the second look</span><br>Without the second look there are ${n0(w.without)} matches. It adds ${n0(w.found)} and drops ${n0(w.dropped)}.` : ""}`;
    if (W.stay !== "part") show("part");
    W.tick = t => { const a = clamp(t / .72), b = clamp((t - .74) / .26); $("b", big).textContent = n0(a * first + b * (w.joined - first)); if (t >= 1) $("b", big).textContent = n0(w.joined); };
    tell(play && !calm() ? "0" : n0(w.joined), text); W.matches(p, first, play);
    const list = (h, L, second) => L?.length ? `<div><h2>${h}</h2><ol>${L.map((x, i) => `<li><button data-l="${second ? 2 : 1}" data-i="${i}">${[x.a, x.b].map(t => { const [name, more] = apart(t); return `<b>${esc(name)}${more ? ` <small>${esc(more)}</small>` : ""}</b>`; }).join("")}<span>${n0(x.metres)} m apart. ${second ? `The first model is ${pct(x.p)} sure, the second look ${pct(x.z)}.` : `The model is ${pct(x.p)} sure.`}</span></button><a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${x.lat}&mlon=${x.lon}#map=17/${x.lat}/${x.lon}">map</a></li>`).join("")}</ol></div>` : "";
    finds.innerHTML = list("Matches that only the second look found", w.second, true) + list("Matches that are spelled differently", w.examples, false) + `<p class="quiet">The first name is Overture's, the second OpenStreetMap's. Click a pair to fly there.</p>`;
    finds.hidden = false;
    for (const b of $$("button", finds)) b.onclick = () => { scrollTo({ top: 0, behavior: "smooth" }); W.see((b.dataset.l === "2" ? w.second : w.examples)[+b.dataset.i]); };
  }
  go.onclick = () => race(true);
  race(false);

  sheets(view, () => alive);
  return () => { alive = false; clearTimeout(clock); W.destroy(); };
}
