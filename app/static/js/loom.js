// What the suppliers sent on the left, what it became on the right, and one thread per line between them.
// All lines are always in view: the ones of the room you are reading are at reading size, the rest are pressed flat, like a sheet of microfiche.
import { APP, clamp, fitCanvas, lerp, loop, smooth, calm, n0 } from "./base.js";

const INK = "#15140f", INK2 = "#4f4b43", FAINT = "#6e695f", SIGNAL = "#ff4f00", OFFER = "#b83700";
const FS = 11.5, CW = FS * .6, READ = 16, LEFT = 40;
const TONE = { room: [INK, .82], version: [INK, .4], offer: [SIGNAL, .85], check: [INK, .22], skip: [INK, .22] };

export class Loom {
  /** lines: [supplier, name, terms, price, room, plan]; `target(room, plan)` says where a line ends, in pixels from the top of `work`. */
  constructor(work, canvas, lines, words, target) {
    Object.assign(this, { work, canvas, words, target, ctx: canvas.getContext("2d"), focus: 0, held: -1, py: -1, k: 1, from: null, calm: calm() });
    this.L = lines.map(([s, name, , price, room, plan]) => ({ s, name, price: n0(price), room, plan, h: 0, y: 0, W: words[name] || [] }));
    this.anim = loop((t, dt) => this.step(dt));
    this.first = true;
  }
  destroy() { this.anim.stop(); this.dead = true; }
  wake() { if (!this.dead) this.anim.start(); }
  set(focus) { if (focus !== this.focus) { this.focus = focus; this.wake(); } }

  layout() {
    const { w, h } = fitCanvas(this.canvas, this.ctx), W = this.work.getBoundingClientRect(), C = this.canvas.getBoundingClientRect();
    this.w = w; this.h = h; this.off = C.top - W.top;                             // how far the sheet has slid down inside its part of the page
    this.lw = Math.round(w * .385); this.rx = Math.round(w * .47);
    this.room = clamp(innerHeight - C.top - 18, 200, h - 8);                      // the part of the sheet that is on the screen now
  }
  /** The height every line wants. */
  want() {
    const L = this.L, n = L.length, H = this.room - 6, near = this.held >= 0;
    if (n * READ <= H) return L.map(() => READ);
    const mine = L.reduce((a, l) => a + (l.room === this.focus), 0), rest = n - mine;
    if (near) {                                                                   // a lens under the pointer
      const R = 7, big = Math.min(n, 2 * R + 1), flat = (H - big * READ * .8) / Math.max(1, n - big);
      return L.map((_, i) => { const d = Math.abs(i - this.held); return d <= R ? lerp(READ, Math.max(4, flat), (d / R) ** 2) : flat; });
    }
    const flat = clamp((H - mine * READ) / Math.max(1, rest), 1.15, READ), big = clamp((H - rest * flat) / Math.max(1, mine), flat, READ);
    return L.map(l => l.room === this.focus ? big : flat);
  }
  step(dt) {
    if (this.dead || !this.canvas.offsetParent) return false;
    this.layout();
    const L = this.L, goal = this.want(), k = this.first || this.calm ? 1 : 1 - Math.exp(-dt / 70);
    let y = 4, more = false;
    L.forEach((l, i) => { const d = goal[i] - l.h; if (Math.abs(d) > .04) { l.h += d * k; more = true; } else l.h = goal[i]; l.y = y; y += l.h; });
    this.first = false;
    if (this.k < 1) { this.k = Math.min(1, this.k + dt / this.span); more = true; if (this.k === 1) { this.from = null; const d = this.done; this.done = null; d?.(); } }
    this.paint();
    return more;
  }
  /** Which line is under this height of the sheet. */
  at(y) { const L = this.L; for (let i = 0; i < L.length; i++) if (y < L[i].y + L[i].h) return i; return L.length - 1; }

  /** Lines travel between their place in the plain list and their place here. rects: one box per line, on the screen. */
  travel(rects, back, done) {
    const C = this.canvas.getBoundingClientRect();
    this.from = rects.map(r => [r.left - C.left, r.top - C.top + r.height / 2]);
    this.back = back; this.done = done; this.span = 1050; this.k = this.calm ? 1 : 0; this.first = true;
    if (this.calm) { this.from = null; done?.(); }
    this.wake();
  }

  paint() {
    const c = this.ctx, L = this.L, n = L.length, { w, h, lw, rx } = this, moving = this.from && this.k < 1, rooms = 1 + Math.max(...L.map(l => l.room));
    c.clearRect(0, 0, w, h);
    const prog = i => { if (!moving) return 1; const t = this.back ? 1 - this.k : this.k, d = .42 * L[i].room / rooms; return smooth((t - d) / .58); };
    const mine = l => l.room === (this.held >= 0 ? L[this.held].room : this.focus);

    // the threads
    const p0 = [], mid = (rx - lw) * .5;
    for (const pass of [0, 1]) {
      c.lineWidth = pass ? 1.15 : .8; c.strokeStyle = pass ? SIGNAL : INK;
      for (let i = 0; i < n; i++) {
        const l = L[i]; if (mine(l) !== !!pass) continue;
        const e = prog(i), a = (pass ? clamp(26 / Math.sqrt(n * 4), .5, .95) : clamp(20 / n, .07, .42)) * smooth((e - .72) / .28);
        if (a < .01) continue;
        const y0 = l.y + l.h / 2, y1 = this.target(l.room, l.plan) - this.off, hot = this.held === i;
        if (y1 > h + 1400) continue;
        c.globalAlpha = hot ? 1 : a; c.lineWidth = hot ? 2.2 : pass ? 1.15 : .8;
        c.beginPath(); c.moveTo(lw, y0); c.bezierCurveTo(lw + mid, y0, rx - mid, y1, rx, y1); c.stroke();
      }
    }
    // the lines
    c.textBaseline = "middle";
    let s = -1;
    for (let i = 0; i < n; i++) {
      const l = L[i], e = prog(i), on = mine(l) || this.held === i;
      let x = LEFT, y = l.y + l.h / 2, size = l.h, flat = l.h <= 8.4;
      if (moving) { const f = this.from[i]; x = lerp(f[0], LEFT, e); y = lerp(f[1], y, e); size = lerp(15.3, l.h, e); flat &&= e > .74; if (y < -20 || y > h + 20) { s = l.s; continue; } }
      if (l.s !== s) {                                                            // the first line of each supplier says whose it is
        s = l.s;
        let gh = 0; for (let j = i; j < n && L[j].s === s; j++) gh += L[j].h;
        c.globalAlpha = (moving ? e : 1) * .5; c.fillStyle = INK; c.fillRect(0, l.y + .25, LEFT - 8, .6);
        if (gh > 9.5) { c.globalAlpha = moving ? e : 1; c.font = `500 10px Archivo, sans-serif`; c.fillStyle = INK2; c.textAlign = "left"; c.fillText(s || APP.open ? String(s + 1) : "TBO", 0, l.y + Math.min(gh / 2, 8)); }
      }
      if (!flat) {
        const fs = Math.min(moving ? lerp(12.5, FS, e) : FS, size * .82), cw = fs * .6, cut = Math.floor((lw - LEFT - 46) / cw);
        c.font = `${on ? 500 : 400} ${fs}px "Plex Mono", Consolas, monospace`; c.textAlign = "left";
        c.globalAlpha = on ? 1 : .8;
        const text = l.name.length > cut ? l.name.slice(0, cut - 1) + "…" : l.name;
        c.fillStyle = INK2; let at = 0;
        const put = (a, b, col) => { b = Math.min(b, text.length); if (b > a) { c.fillStyle = col; c.fillText(text.slice(a, b), x + a * cw, y); } };
        if (e < .5 || !l.W.length) put(0, text.length, INK2);
        else {
          for (const [a, k, lane] of l.W) {
            put(at, a, FAINT); put(a, a + k, lane === "offer" ? OFFER : lane === "room" ? INK : lane === "version" ? INK2 : FAINT);
            if (lane === "version" && a < text.length) { c.fillStyle = INK2; c.fillRect(x + a * cw, y + fs * .56, Math.min(k, text.length - a) * cw, .8); }
            at = a + k;
          }
          put(at, text.length, FAINT);
        }
        c.textAlign = "right"; c.font = `500 ${fs}px Archivo, sans-serif`; c.fillStyle = on ? INK : INK2; c.fillText(l.price, lerp(Math.min(w, x + 480), lw - 5, e), y);
      } else {
        const bh = Math.max(.7, size - Math.min(1, size * .34)), end = lw - 6;
        for (const [a, k, lane] of l.W) {
          const [col, al] = TONE[lane], X = x + a * CW, X1 = Math.min(end, X + k * CW - 1.5);
          if (X1 > X) { c.globalAlpha = al * (on ? 1 : .62); c.fillStyle = col; c.fillRect(X, y - bh / 2, X1 - X, bh); }
        }
      }
    }
    c.globalAlpha = 1;
  }
}
