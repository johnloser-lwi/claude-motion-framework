// Motion Framework engine: style-NEUTRAL animation helpers (global `K`). Deterministic, no plugins, GSAP only.
// Everything that is a LOOK (colours, fonts, eases that copy a house tool, shadows, character geometry) lives in
// style/style.js + style/style.css, which load AFTER this file and may override any K.* value.
// Frames: every time is in timeline frames; K.f(n) converts to seconds. Frame rate: <html data-fps="29.97"> (default).
(function () {
  const FPS = parseFloat(document.documentElement.dataset.fps || "29.97") === 29.97 ? 30000 / 1001
    : parseFloat(document.documentElement.dataset.fps || "29.97");

  // CSS cubic-bezier(x1, y1, x2, y2) as a GSAP ease
  function bez(x1, y1, x2, y2) {
    const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
    const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
    const X = (t) => ((ax * t + bx) * t + cx) * t, Y = (t) => ((ay * t + by) * t + cy) * t;
    const dX = (t) => (3 * ax * t + 2 * bx) * t + cx;
    return function (x) {
      if (x <= 0) return 0; if (x >= 1) return 1;
      let t = x;
      for (let i = 0; i < 8; i++) { const e = X(t) - x, d = dX(t); if (Math.abs(e) < 1e-6 || Math.abs(d) < 1e-6) break; t -= e / d; }
      let lo = 0, hi = 1; t = Math.min(1, Math.max(0, t));
      if (Math.abs(X(t) - x) > 1e-5) { for (let i = 0; i < 40; i++) { t = (lo + hi) / 2; if (X(t) < x) lo = t; else hi = t; } }
      return Y(t);
    };
  }

  const K = {
    FPS, bez,
    f: (n) => n / FPS,

    // ---- eases: neutral defaults. A learned style REPLACES these in style/style.js (e.g. a house tool's curve).
    RISE: bez(0.16, 0.84, 0.3, 1),    // element entrance: fast start, long settle
    WORD: bez(0.2, 0.7, 0.3, 1),      // per-word / text-block entrance
    CAM: bez(0.75, 0, 0.25, 1),       // windowed camera S-curve (peak ~4x average speed; softer reads as linear)
    DRAW: bez(0.17, 0, 0.03, 1),      // strokes being drawn on

    // ---- defaults the style may change
    RISE_DY: 144, RISE_N: 60,         // entrance distance (px) and length (frames)
    WORD_DY: 58, WORD_N: 30, WORD_ST: 3,
    BLOCK_DY: 40, BLOCK_N: 30,

    $: (el) => (typeof el === "string" ? document.querySelector(el) : el),   // selector or element
    mask(el, src) { el.style.webkitMaskImage = `url("${src}")`; el.style.maskImage = `url("${src}")`; },

    // element rises + fades in
    rise(tl, el, at, o = {}) {
      tl.fromTo(el, { y: o.dy ?? K.RISE_DY, opacity: 0, scale: o.s0 ?? 1 },
        { y: 0, opacity: 1, scale: 1, duration: K.f(o.n ?? K.RISE_N), ease: o.ease ?? K.RISE }, K.f(at));
    },
    // whole text block fades up at once (which texts use it is style: see style/STYLE.md)
    block(tl, el, at, o = {}) {
      tl.fromTo(el, { y: o.dy ?? K.BLOCK_DY, opacity: 0 },
        { y: 0, opacity: 1, duration: K.f(o.n ?? K.BLOCK_N), ease: o.ease ?? K.WORD }, K.f(at));
    },
    // QUOTES only: each .w word rises in turn
    words(tl, sel, at, o = {}) {
      tl.fromTo(sel, { y: o.dy ?? K.WORD_DY, opacity: 0 },
        { y: 0, opacity: 1, duration: K.f(o.n ?? K.WORD_N), ease: o.ease ?? K.WORD, stagger: K.f(o.st ?? K.WORD_ST) }, K.f(at));
    },

    // ---- CAMERA. The default move: ONE move keyed on startF and endF (normally the comp's first and last frame),
    // shaped by an asymmetric S-curve whose fastest frame is peakF (= the first frame of an on-screen event).
    // Speed profile sin^4 up to the peak, cos^4 after, on top of a small floor (K.CAM_FLOOR of the peak speed) so the
    // first and last frames still move visibly (pure sin^4 left frames 1-2 under 0.01 px = still). Peak ~2.6x average.
    CAM_FLOOR: 0.03,
    peakEase(tp) {
      const N = 2000, c = new Float64Array(N + 1), fl = K.CAM_FLOOR;
      const v = (t) => fl + (1 - fl) * (t <= tp ? Math.sin(Math.PI / 2 * t / tp) ** 4 : Math.cos(Math.PI / 2 * (t - tp) / (1 - tp)) ** 4);
      for (let i = 1; i <= N; i++) c[i] = c[i - 1] + v((i - 0.5) / N) / N;
      for (let i = 0; i <= N; i++) c[i] /= c[N];
      return (x) => { if (x <= 0) return 0; if (x >= 1) return 1; const u = x * N, i = Math.floor(u); return c[i] + (c[i + 1] - c[i]) * (u - i); };
    },
    span(tl, el, from, to, startF, endF, peakF) {
      const ease = K.peakEase((peakF - startF) / (endF - startF));
      tl.fromTo(el, from, Object.assign({}, to, { duration: K.f(endF - startF), ease }), K.f(startF));
    },
    // windowed S-curve of n frames centred on `peak` (if it would start before 0 it starts at 0 already moving)
    cam(tl, el, from, to, peak, n) {
      const start = peak - n / 2;
      if (start >= 0) { tl.fromTo(el, from, Object.assign({}, to, { duration: K.f(n), ease: K.CAM }), K.f(start)); return; }
      const s = -start / n, E = K.CAM, e0 = E(s), f0 = {};
      for (const k in to) f0[k] = from[k] + (to[k] - from[k]) * e0;
      const ease = (p) => (E(s + (1 - s) * p) - e0) / (1 - e0);
      tl.fromTo(el, f0, Object.assign({}, to, { duration: K.f(n + start), ease }), 0);
    },
    // slow steady (constant-speed) drift so no frame is still
    steady(tl, el, from, to, startF, endF) {
      tl.fromTo(el, from, Object.assign({}, to, { duration: K.f(endF - startF), ease: "none" }), K.f(startF));
    },
    // transform-origin that puts box centre c on frame centre t at scale s (per axis): O = (t - s*c) / (1 - s)
    originFor(c, t, s) { return (t - s * c) / (1 - s); },

    // ---- tapered X stroke (strike-through), drawn bottom to top; colour/width come from the style
    taperCross(el, w, h, o = {}) {
      el = K.$(el);
      const W = o.width ?? 18, over = o.over ?? 0.1, NS = "http://www.w3.org/2000/svg";
      const color = o.color ?? (getComputedStyle(document.documentElement).getPropertyValue("--strike").trim() || "#ff0000");
      const hw = w * (1 + over) / 2, hh = h * (1 + over) / 2;
      el.innerHTML = "";
      const svg = document.createElementNS(NS, "svg");
      svg.setAttribute("width", 2 * hw + 2 * W); svg.setAttribute("height", 2 * hh + 2 * W);
      Object.assign(svg.style, { position: "absolute", left: -(hw + W) + "px", top: -(hh + W) + "px", overflow: "visible",
        filter: o.filter ?? "var(--strike-filter, none)" });
      const c = [hw + W, hh + W];
      const strokes = [[[c[0] - hw, c[1] + hh], [c[0] + hw, c[1] - hh]], [[c[0] + hw, c[1] + hh], [c[0] - hw, c[1] - hh]]];
      el._cross = strokes.map(([a, b]) => {
        const p = document.createElementNS(NS, "path"); p.setAttribute("fill", color); svg.appendChild(p);
        return { p, a, b };
      });
      el._crossW = W; el.appendChild(svg); K.crossAt(el, 0);
    },
    crossAt(el, t) {
      el = K.$(el);
      const W = el._crossW, N = 28;
      el._cross.forEach(({ p, a, b }) => {
        if (t <= 0.001) { p.setAttribute("d", ""); return; }
        const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy), nx = -dy / L, ny = dx / L;
        const top = [], bot = [];
        for (let i = 0; i <= N; i++) {
          const u = i / N, x = a[0] + dx * t * u, y = a[1] + dy * t * u;
          const half = W / 2 * Math.pow(Math.sin(Math.PI * u), 0.55);
          top.push([x + nx * half, y + ny * half]); bot.push([x - nx * half, y - ny * half]);
        }
        const pts = top.concat(bot.reverse());
        p.setAttribute("d", "M" + pts.map((q) => q[0].toFixed(1) + " " + q[1].toFixed(1)).join(" L") + " Z");
      });
    },
    drawCross(tl, el, at, n = 30) {
      el = K.$(el);
      const o = { t: 0 };
      tl.fromTo(o, { t: 0 }, { t: 1, duration: K.f(n), ease: K.DRAW, onUpdate: () => K.crossAt(el, o.t) }, K.f(at));
    },

    // ---- characters: geometry per PNG comes from the style (style/style.js sets K.CH)
    // K.CH[name] = { w, h, hx, top, H } in PNG px: image size, head-centre x, head-top y, figure height head->feet
    CH: {},
    placeChar(el, name, hx, top, H) {
      const c = K.CH[name]; if (!c) throw new Error("no character geometry for " + name + " (add it to style/style.js)");
      const s = H / c.H;
      Object.assign(el.style, { position: "absolute", width: c.w * s + "px", height: c.h * s + "px",
        left: hx - c.hx * s + "px", top: top - c.top * s + "px" });
      K.mask(el.querySelector(".sil") || el, "assets/style/" + name + ".png");
    },
    // wire up the page: [data-char] figures, .sil[data-src] masked icons, .tx[data-w] strike crosses
    setup() {
      document.querySelectorAll("[data-char]").forEach((e) => K.placeChar(e, e.dataset.char, +e.dataset.hx, +e.dataset.top, +e.dataset.h));
      document.querySelectorAll(".sil[data-src]").forEach((e) => K.mask(e, e.dataset.src));
      document.querySelectorAll(".tx[data-w]").forEach((e) => {
        Object.assign(e.style, { position: "absolute", left: "50%", top: "50%" });
        K.taperCross(e, +e.dataset.w, +e.dataset.h);
      });
    },
  };
  window.K = K;
})();
