// A city drawn like a nautical chart. Where a chart prints the depth, this one prints the cheapest price of the hotel that stands there.
// As on a real chart the lowest figure goes first when there is no room for all: the others stay as a dot until you zoom in.
import { bytes, clamp, ease, fitCanvas, lerp, loop, smooth, calm, n0 } from "./base.js";

const FLAT_VS = `#version 300 es
precision highp float; in vec2 a_f; uniform vec2 u_a, u_b, u_res; uniform float u_size;
void main(){ gl_Position = vec4((a_f * u_a + u_b) * 2.0 / u_res, 0.0, 1.0); gl_PointSize = u_size; }`;
const FLAT_FS = `#version 300 es
precision highp float; uniform vec4 u_col; out vec4 o; void main(){ o = vec4(u_col.rgb * u_col.a, u_col.a); }`;
// one point per offer: from its supplier's place on the rail to its hotel
const FLY_VS = `#version 300 es
precision highp float; in vec2 a_to; in vec3 a_go; uniform vec2 u_a, u_b, u_res; uniform float u_t, u_y0, u_len, u_dpr; out float v_a; out float v_hit;
void main(){
  float t = clamp((u_t - a_go.y * (1.0 - u_len)) / u_len, 0.0, 1.0), e = t * t * (3.0 - 2.0 * t);
  vec2 A = vec2(a_go.x - u_res.x * 0.5, u_y0), B = a_to * u_a + u_b, d = B - A;
  vec2 p = mix(A, B, e) + vec2(-d.y, d.x) * a_go.z * sin(3.14159 * e);
  gl_Position = vec4(p * 2.0 / u_res, 0.0, 1.0);
  v_hit = smoothstep(0.80, 0.97, t);
  v_a = (t <= 0.0 || t >= 1.0) ? 0.0 : min(1.0, t * 9.0);
  gl_PointSize = (1.5 + 1.3 * v_hit) * u_dpr;
}`;
const FLY_FS = `#version 300 es
precision highp float; in float v_a; in float v_hit; uniform vec4 u_ink, u_sig; out vec4 o;
void main(){ if (v_a <= 0.0) discard; vec4 c = mix(u_ink, u_sig, v_hit); float a = c.a * v_a; o = vec4(c.rgb * a, a); }`;

export const rgba = (hex, a = 1) => { const v = parseInt(hex.slice(1), 16); return [(v >> 16 & 255) / 255, (v >> 8 & 255) / 255, (v & 255) / 255, a]; };
export function program(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [t, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) { const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); gl.attachShader(p, s); }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = {}, a = {};
  for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const n = gl.getActiveUniform(p, i).name; u[n] = gl.getUniformLocation(p, n); }
  for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_ATTRIBUTES); i++) { const n = gl.getActiveAttrib(p, i).name; a[n] = gl.getAttribLocation(p, n); }
  return { p, u, a };
}

const maps = {};
/** The drawn city: a frame in degrees and its layers as fractions of that frame. */
export const cityMap = city => maps[city] ||= (async () => {
  const b = await bytes(`map/${city}.bin`), k = new DataView(b).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, k)));
  const L = {};
  for (const x of head.layers) L[x.name] = { kind: x.kind, n: x.n, xy: new Uint16Array(b, 4 + k + 2 * x.at, 2 * x.n), lens: x.lens ? new Uint16Array(b, 4 + k + 2 * x.at + 4 * x.n, x.lens) : null };
  return { frame: head.frame, layers: L };
})();

export const PAPER = "#efebe1", INK = "#15140f", INK2 = "#4f4b43", SIGNAL = "#ff4f00", SEA = "#c6d5d6";
const HOME = { dubai: [55.118, 25.03, 55.392, 25.292], delhi: [77.03, 28.42, 77.32, 28.735] };           // where nearly all hotels of the city stand

export class Chart {
  /** `pad`: how much of each side is covered by other things (top, right, bottom, left), so that the city is centred in what is left. `foot`: the height at the bottom that is not chart at all. */
  constructor(root, { pad = [0, 0, 0, 0], live = true, border = true, foot = 0 } = {}) {
    this.root = root; this.pad = pad; this.border = border; this.foot = foot;
    root.insertAdjacentHTML("afterbegin", `<canvas class="gl"></canvas><canvas class="ink"></canvas>`);
    [this.c1, this.c2] = root.querySelectorAll("canvas");
    const gl = this.gl = this.c1.getContext("webgl2", { antialias: true, premultipliedAlpha: true, alpha: true });
    this.ctx = this.c2.getContext("2d");
    if (gl) { this.flat = program(gl, FLAT_VS, FLAT_FS); this.fly = program(gl, FLY_VS, FLY_FS); }
    this.hotels = []; this.hot = -1; this.sel = -1; this.show = 1; this.t = 2; this.shown = new Set(); this.vaos = {}; this.covers = [];
    this.cx = 0; this.cy = 0; this.s = 1; this.goal = null; this.onview = () => {}; this.onhover = () => {}; this.onpick = () => {};
    this.anim = loop((t, dt) => this.step(t, dt));
    this.ro = new ResizeObserver(() => { const w = this.w; this.fit(); if (this.map && !this.moved) this.home(false); else if (w && this.map) this.keep(); this.draw(); });
    this.ro.observe(root);
    this.fit();
    if (live) this.listen();
  }
  fit() { const { w, h, dpr } = fitCanvas(this.c2); this.w = w; this.h = h; this.dpr = dpr; fitCanvas(this.c1); }
  async load(city) {
    const m = await cityMap(city);
    this.city = city; this.map = m; this.kx = Math.cos((m.frame[1] + m.frame[3]) / 2 * Math.PI / 180); this.moved = false;
    const gl = this.gl;
    if (gl && !this.vaos[city]) {
      const V = this.vaos[city] = {};
      for (const [name, L] of Object.entries(m.layers)) {
        const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, L.xy, gl.STATIC_DRAW);
        gl.enableVertexAttribArray(this.flat.a.a_f); gl.vertexAttribPointer(this.flat.a.a_f, 2, gl.UNSIGNED_SHORT, true, 0, 0);
        V[name] = { vao, n: L.n, kind: L.kind };
        if (L.kind === "lines") {
          const ix = new Uint32Array(2 * (L.n - L.lens.length));
          let k = 0, at = 0;
          for (const len of L.lens) { for (let i = 0; i < len - 1; i++) { ix[k++] = at + i; ix[k++] = at + i + 1; } at += len; }
          gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, ix, gl.STATIC_DRAW);
          V[name].n = k;
        }
        gl.bindVertexArray(null);
      }
    }
    this.home(false);
  }
  destroy() { this.anim.stop(); this.ro.disconnect(); this.gl?.getExtension("WEBGL_lose_context")?.loseContext(); this.dead = true; }

  // ------------------------------------------------------------------------------------------- view
  box() { const [t, r, b, l] = this.pad; return { x: l, y: t, w: Math.max(50, this.w - l - r), h: Math.max(50, this.h - t - b) }; }
  /** The view that shows these degrees in the free part of the chart. */
  frame([w, s, e, n]) {
    const b = this.box(), k = Math.min(b.w / ((e - w) * this.kx), b.h / (n - s));
    return { cx: (w + e) / 2 * this.kx - (b.x + b.w / 2 - this.w / 2) / k, cy: (s + n) / 2 + (b.y + b.h / 2 - this.h / 2) / k, s: k };
  }
  home(soft = true) { this.moved = false; this.go(this.frame(HOME[this.city]), soft); }
  go(v, soft = true) {
    if (soft && !calm()) { this.goal = v; this.anim.start(); } else { this.goal = null; Object.assign(this, v); this.keep(); this.draw(); this.onview(); }
  }
  /** Never show paper beyond the frame of the data. */
  keep() {
    const [w, s, e, n] = this.map.frame, min = Math.max(this.w / ((e - w) * this.kx), this.h / (n - s));
    this.s = clamp(this.s, min, 80_000);
    const hx = this.w / 2 / this.s, hy = this.h / 2 / this.s;
    this.cx = clamp(this.cx, w * this.kx + hx, e * this.kx - hx); this.cy = clamp(this.cy, s + hy, n - hy);
  }
  xy(lon, lat) { return [this.w / 2 + (lon * this.kx - this.cx) * this.s, this.h / 2 - (lat - this.cy) * this.s]; }
  at(x, y) { return [(this.cx + (x - this.w / 2) / this.s) / this.kx, this.cy - (y - this.h / 2) / this.s]; }
  zoom(f, x = this.w / 2, y = this.h / 2, soft = false) {
    const base = this.goal || this, s = base.s * f, dx = x - this.w / 2, dy = y - this.h / 2, v = { s, cx: base.cx + dx / base.s - dx / s, cy: base.cy - dy / base.s + dy / s };
    this.moved = true;
    this.go(v, soft);
  }
  inside(h) { const [x, y] = this.xy(h.lon, h.lat); return x > 0 && x < this.w && y > 0 && y < this.h - this.foot; }

  listen() {
    const el = this.c2, P = new Map();
    let pinch = 0, from = null, far = 0;
    const local = e => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    el.addEventListener("wheel", e => { e.preventDefault(); const [x, y] = local(e); this.zoom(Math.exp(-clamp(e.deltaY, -120, 120) * .0024), x, y); }, { passive: false });
    el.addEventListener("dblclick", e => { const [x, y] = local(e); this.zoom(2.2, x, y, true); });
    el.addEventListener("pointerdown", e => { el.setPointerCapture(e.pointerId); P.set(e.pointerId, local(e)); from = local(e); far = 0; this.goal = null; });
    el.addEventListener("pointermove", e => {
      const p = local(e), q = P.get(e.pointerId);
      if (!q) { this.hover(this.near(...p)); return; }
      P.set(e.pointerId, p);
      if (P.size === 2) { const [a, b] = [...P.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch) this.zoom(d / pinch, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2); pinch = d; return; }
      far = Math.max(far, Math.hypot(p[0] - from[0], p[1] - from[1]));
      if (far > 4) { this.hover(-1); this.moved = true; el.classList.add("drag"); this.go({ s: this.s, cx: this.cx - (p[0] - q[0]) / this.s, cy: this.cy + (p[1] - q[1]) / this.s }, false); }
    });
    const up = e => {
      const had = P.delete(e.pointerId); pinch = 0; el.classList.remove("drag");
      if (had && far <= 4 && e.type === "pointerup") { const i = this.near(...local(e), e.pointerType === "touch" ? 26 : 16); if (i >= 0) { if (e.pointerType === "touch" && this.hot !== i) this.hover(i); else this.onpick(i); } }
    };
    el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up);
    el.addEventListener("pointerleave", () => { if (!P.size) this.hover(-1); });
  }
  near(x, y, r = 16) {
    let best = -1, d = r * r;
    for (let i = 0; i < this.hotels.length; i++) { const h = this.hotels[i], D = (h.x - x) ** 2 + (h.y - y) ** 2 - (this.shown.has(i) ? 60 : 0); if (!h.off && D < d) { d = D; best = i; } }
    return best;
  }
  hover(i, quiet) { if (i === this.hot) return; this.hot = i; this.c2.style.cursor = i >= 0 ? "pointer" : ""; if (!quiet) this.onhover(i); this.draw(); }

  // ------------------------------------------------------------------------------------------- what stands on it
  /** hotels: [{lon, lat, from}], the cheapest first. */
  setHotels(hs) {
    const old = new Map(this.hotels.map(h => [h.cid, h.a]));
    this.hotels = hs.map(h => ({ lon: h.lon, lat: h.lat, from: h.from, cid: h.cid, name: h.name, off: false, a: old.get(h.cid) ?? 0, x: 0, y: 0 }));
    this.hot = -1; this.draw();
  }
  setPrices(P) { for (const h of this.hotels) if (P[h.cid] !== undefined) h.from = P[h.cid]; this.place(); this.draw(); }

  /** Let every offer fly from its supplier to its hotel. flights: [{x, i, n}]: from x on the rail to hotel i, n offers. */
  pour(flights, seconds, done, tick) {
    const gl = this.gl, total = flights.reduce((a, f) => a + f.n, 0);
    if (!gl || !total || calm()) { this.t = 2; this.show = 1; tick?.(1); done?.(); this.draw(); return; }
    const to = new Float32Array(2 * total), go = new Float32Array(3 * total), [w, s, e, n] = this.map.frame;
    let k = 0, seed = 7;
    const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
    for (const f of flights) {
      const h = this.hotels[f.i], X = (h.lon - w) / (e - w), Y = (h.lat - s) / (n - s);
      for (let j = 0; j < f.n; j++, k++) { to[2 * k] = X; to[2 * k + 1] = Y; go[3 * k] = f.x; go[3 * k + 1] = clamp(.72 * (f.d ?? rnd()) + .28 * rnd()); go[3 * k + 2] = (rnd() - .5) * .34; }
    }
    this.flyN = total;
    if (!this.flyVAO) { this.flyVAO = gl.createVertexArray(); this.b1 = gl.createBuffer(); this.b2 = gl.createBuffer(); }
    gl.bindVertexArray(this.flyVAO);
    for (const [b, data, name, k] of [[this.b1, to, "a_to", 2], [this.b2, go, "a_go", 3]]) { gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW); gl.enableVertexAttribArray(this.fly.a[name]); gl.vertexAttribPointer(this.fly.a[name], k, gl.FLOAT, false, 0, 0); }
    gl.bindVertexArray(null);
    this.t = 0; this.secs = seconds; this.done = done; this.tick = tick;
    this.anim.start();
  }

  step(_, dt) {
    if (this.dead) return false;
    let more = false;
    if (this.goal) {
      const g = this.goal, k = 1 - Math.exp(-dt / 110);
      this.s = Math.exp(lerp(Math.log(this.s), Math.log(g.s), k)); this.cx = lerp(this.cx, g.cx, k); this.cy = lerp(this.cy, g.cy, k);
      if (Math.abs(Math.log(this.s / g.s)) < .002 && Math.hypot(this.cx - g.cx, this.cy - g.cy) * this.s < .5) { Object.assign(this, g); this.goal = null; }
      this.keep(); this.onview(); more = !!this.goal;
    }
    if (this.t < 1) {
      this.t = Math.min(1, this.t + dt / 1000 / this.secs); this.tick?.(this.t); more = true;
      if (this.t >= 1) { this.t = 2; const d = this.done; this.done = null; d?.(); }
    }
    const fading = this.paint(dt);
    return more || fading;
  }
  draw() { if (this.map && !this.dead) this.anim.start(); }

  /** Which prices fit, the cheapest first. */
  place() {
    const taken = new Map(), W = 46, H = 15, ok = new Set(), key = (a, b) => a * 4096 + b, order = this.hot >= 0 ? [this.hot, ...this.hotels.keys()] : this.hotels.keys();
    this.ctx.font = FONT;
    const pb = this.foot, R = this.root.getBoundingClientRect(), covered = this.covers.filter(e => e.checkVisibility({ visibilityProperty: true })).map(e => e.getBoundingClientRect()).filter(r => r.width).map(r => [r.left - R.left - 14, r.top - R.top - 6, r.right - R.left + 8, r.bottom - R.top + 6]);
    for (const i of order) {
      const h = this.hotels[i];
      if (!h || h.off || ok.has(i) || h.x < 22 || h.x > this.w - 22 || h.y < 22 || h.y > this.h - pb - 8) continue;
      if (i !== this.hot && covered.some(r => h.x > r[0] && h.x < r[2] && h.y > r[1] && h.y < r[3])) continue;
      h.text = n0(h.from); h.tw = h.text.length * 6.4 + 5;
      const x0 = h.x - h.tw / 2, x1 = h.x + h.tw / 2, y0 = h.y - H / 2, y1 = h.y + H / 2;
      let free = true;
      for (let gx = Math.floor(x0 / W) - 1; free && gx <= Math.floor(x1 / W) + 1; gx++) for (let gy = Math.floor(y0 / H) - 1; free && gy <= Math.floor(y1 / H) + 1; gy++)
        for (const b of taken.get(key(gx, gy)) || []) if (x0 < b[2] && x1 > b[0] && y0 < b[3] && y1 > b[1]) { free = false; break; }
      if (!free) continue;
      const g = key(Math.floor(h.x / W), Math.floor(h.y / H));
      if (!taken.has(g)) taken.set(g, []);
      taken.get(g).push([x0, y0, x1, y1]); ok.add(i);
    }
    this.shown = ok;
    for (const h of this.hotels) h.label = "";
    if (this.s < 9000) return;                                                    // close enough to read a street: the names too, where there is room for one
    this.ctx.font = NAME;
    const boxes = [...ok].map(i => { const h = this.hotels[i]; return [h.x - h.tw / 2, h.y - H / 2, h.x + h.tw / 2, h.y + H / 2]; });
    for (const i of ok) {
      const h = this.hotels[i], t = h.name.length > 30 ? h.name.slice(0, 28).trimEnd() + "…" : h.name, w = (h.nw ||= this.ctx.measureText(t).width) / 2 + 3, b = [h.x - w, h.y + 8, h.x + w, h.y + 22];
      if (b[0] < 14 || b[2] > this.w - 4 || boxes.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]) || covered.some(r => b[2] > r[0] && b[0] < r[2] && b[3] > r[1] && b[1] < r[3])) continue;
      h.label = t; boxes.push(b);
    }
  }

  paint(dt) {
    for (const h of this.hotels) [h.x, h.y] = this.xy(h.lon, h.lat);
    this.ground();
    this.place();
    const c = this.ctx, { w, h } = this;
    c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, this.c2.width, this.c2.height);
    if (this.gl) c.drawImage(this.c1, 0, 0);                                        // the ground is copied, not laid under: without a graphics card browsers cut holes into a WebGL layer that lies under opaque boxes
    c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    const pouring = this.t <= 1, lit = pouring ? smooth((this.t - .62) / .38) : 1, dots = pouring ? ease((this.t - .12) / .7) : 1, rate = 1 - Math.exp(-dt / 90);
    let fading = false;
    c.font = FONT; c.textAlign = "center"; c.textBaseline = "middle"; c.lineJoin = "round";
    c.fillStyle = INK;
    this.hotels.forEach((q, i) => {
      const goal = this.shown.has(i) ? lit : 0;
      q.a = Math.abs(goal - q.a) < .02 ? goal : lerp(q.a, goal, rate);
      if (q.a !== goal) fading = true;
      if (q.x < -20 || q.y < -20 || q.x > w + 20 || q.y > h + 20 || q.a > .6) return;
      c.globalAlpha = (q.off ? .16 : .78) * dots * (1 - q.a);
      c.beginPath(); c.arc(q.x, q.y, 1.9, 0, 7); c.fill();
    });
    c.strokeStyle = PAPER; c.lineWidth = 3.4;
    this.hotels.forEach((q, i) => {
      if (q.a < .02 || i === this.hot || !q.text) return;
      c.globalAlpha = q.a * .9; c.strokeText(q.text, q.x, q.y + .5);
      c.globalAlpha = q.a; c.fillText(q.text, q.x, q.y + .5);
    });
    c.font = NAME; c.lineWidth = 3;
    for (const q of this.hotels) if (q.label && q.a > .5) { c.globalAlpha = .9; c.strokeText(q.label, q.x, q.y + 15); c.globalAlpha = 1; c.fillStyle = INK2; c.fillText(q.label, q.x, q.y + 15); }
    c.globalAlpha = 1;
    if (this.hot >= 0 && this.hotels[this.hot]) {
      const q = this.hotels[this.hot], t = n0(q.from), W = t.length * 7.6 + 12;
      c.fillStyle = SIGNAL; c.fillRect(q.x - W / 2, q.y - 10, W, 20);
      c.fillStyle = INK; c.font = HOT; c.fillText(t, q.x, q.y + .5);
    }
    if (this.border) this.neatline(c);
    return fading;
  }

  ground() {
    const gl = this.gl, V = this.vaos[this.city];
    if (!gl || !V) return;
    const [w, s, e, n] = this.map.frame, k = this.s, dpr = this.dpr, a = [(e - w) * this.kx * k, (n - s) * k], b = [(w * this.kx - this.cx) * k, (s - this.cy) * k];
    gl.viewport(0, 0, this.c1.width, this.c1.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(this.flat.p);
    const U = this.flat.u, z = Math.log2(k / 2600);                              // 0: the whole city, 1: twice as close
    gl.uniform2f(U.u_res, this.w, this.h); gl.uniform2f(U.u_a, ...a);
    const put = (name, col, dx = 0, dy = 0, size = 1) => {
      const L = V[name]; if (!L || col[3] < .01) return;
      gl.bindVertexArray(L.vao); gl.uniform2f(U.u_b, b[0] + dx, b[1] + dy); gl.uniform4fv(U.u_col, col); gl.uniform1f(U.u_size, size * dpr);
      if (L.kind === "lines") gl.drawElements(gl.LINES, L.n, gl.UNSIGNED_INT, 0); else gl.drawArrays(L.kind === "points" ? gl.POINTS : gl.TRIANGLES, 0, L.n);
    };
    put("water", rgba(SEA));
    const alone = !V.major;                                                       // Delhi: its places are all there is, so they carry the drawing
    put("places", rgba(INK, alone ? clamp(.17 + z * .05, .12, .4) : clamp(.10 + z * .035, .08, .3)), 0, 0, alone ? clamp(1 + z * .25, 1, 2.2) : clamp(1 + z * .22, 1, 2));
    put("minor", rgba(INK, clamp(.05 + z * .05, .03, .22)));
    put("primary", rgba(INK, clamp(.16 + z * .06, .1, .4)));
    put("major", rgba(INK, clamp(.22 + z * .08, .16, .5))); if (z > .6) put("major", rgba(INK, .2), .7, .7);
    put("coast", rgba(INK, .55)); put("coast", rgba(INK, .3), .5, .5);
    if (this.t <= 1 && this.flyN) {
      const F = this.fly.u;
      gl.useProgram(this.fly.p); gl.bindVertexArray(this.flyVAO);
      gl.uniform2f(F.u_res, this.w, this.h); gl.uniform2f(F.u_a, ...a); gl.uniform2f(F.u_b, ...b);
      gl.uniform1f(F.u_t, this.t); gl.uniform1f(F.u_len, .46); gl.uniform1f(F.u_y0, -this.h / 2 + this.pad[2]); gl.uniform1f(F.u_dpr, dpr);
      gl.uniform4fv(F.u_ink, rgba(INK, this.flyN > 20000 ? .42 : .7)); gl.uniform4fv(F.u_sig, rgba(SIGNAL, .95));
      gl.drawArrays(gl.POINTS, 0, this.flyN);
    }
    gl.bindVertexArray(null);
  }

  /** The border of a chart: black and white minutes of arc, and their numbers. */
  neatline(c) {
    const { w, h } = this, B = 5, bottom = h - this.foot;
    const [w0, n0_] = this.at(0, 0), [e0, s0] = this.at(w, bottom), px = this.s / 60;
    const step = [1 / 6, 1 / 2, 1, 2, 5, 10].find(m => m * px > 26) || 10, big = [1 / 2, 1, 5, 10, 30].find(m => m * px > 110 && m >= step) || 30;
    const say = (d, a, b) => { const m = Math.round(Math.abs(d) * 60 * 6) / 6, deg = Math.floor(m / 60 + 1e-9), r = m - deg * 60; return `${deg}°${(Number.isInteger(r) ? String(r).padStart(2, "0") : r.toFixed(1).padStart(4, "0"))}′${d < 0 ? b : a}`; };
    c.fillStyle = PAPER; c.fillRect(0, 0, w, B + 1); c.fillRect(0, 0, B + 1, bottom);
    c.fillStyle = INK;
    const kx = this.kx, d = step / 60;
    for (let i = Math.floor(w0 / d); i * d < e0; i++) if (i & 1) { const x = w / 2 + (i * d * kx - this.cx) * this.s; c.fillRect(x, 0, d * kx * this.s, B); }
    for (let i = Math.floor(s0 / d); i * d < n0_; i++) if (i & 1) { const y = h / 2 - (i * d - this.cy) * this.s; c.fillRect(0, Math.max(0, y - d * this.s), B, Math.min(bottom, y) - Math.max(0, y - d * this.s)); }
    c.fillRect(0, B, w, 1); c.fillRect(B, 0, 1, bottom);
    c.font = COORD; c.textBaseline = "top"; c.textAlign = "left"; c.lineWidth = 3; c.strokeStyle = PAPER;
    const D = big / 60, put = (t, x, y) => { c.globalAlpha = .8; c.strokeText(t, x, y); c.globalAlpha = 1; c.fillStyle = INK2; c.fillText(t, x, y); };
    for (let i = Math.ceil(w0 / D); i * D < e0; i++) { const x = w / 2 + (i * D * kx - this.cx) * this.s; if (x > 60 && x < w - 60) { c.fillStyle = INK; c.fillRect(x - .5, B, 1, 7); put(say(i * D, "E", "W"), x + 4, B + 3); } }
    c.textAlign = "right";
    for (let i = Math.ceil(s0 / D); i * D < n0_; i++) { const y = h / 2 - (i * D - this.cy) * this.s; if (y > 40 && y < bottom - 20) { c.save(); c.translate(B + 4, y - 4); c.rotate(-Math.PI / 2); c.textAlign = "left"; put(say(i * D, "N", "S"), 0, 0); c.restore(); c.fillStyle = INK; c.fillRect(B, y - .5, 7, 1); } }
  }
  /** A round distance and its length on the chart. */
  ruler(max = 130) { const m = 111_320 / this.s; for (const d of [20000, 10000, 5000, 2000, 1000, 500, 200, 100, 50, 20]) if (d / m <= max) return { px: d / m, text: d >= 1000 ? `${d / 1000} km` : `${d} m` }; return { px: 20 / m, text: "20 m" }; }
}
const NAME = `500 condensed 11.5px Archivo, "Arial Narrow", sans-serif`;
const FONT = `640 condensed 12.5px Archivo, "Arial Narrow", sans-serif`, HOT = `700 condensed 14.5px Archivo, "Arial Narrow", sans-serif`, COORD = `400 10px "Plex Mono", Consolas, monospace`;
