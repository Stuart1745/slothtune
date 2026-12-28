// Small canvas plotter: lines and points against a shared x axis, theme-aware, no libraries.
// Annotations (shaded spans, bands, markers, brackets) carry a lesson key and a sentence about
// that moment; hovering one teaches it (see learn.js). A cursor shows a readout at any time.
// Decision 323 (from DogLog Studio): drag across a graph to measure a span (how long, how far);
// click or tap to pin a cursor; the arrow keys do both. True/false signals draw as strips under
// the graph, green while true. Computed signals (error, power, speed) are toggles a page offers.
"use strict";

const Plot = (() => {
  function css(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";
  }
  const html = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // "Nice" tick step for a range, so axes read 0, 0.2, 0.4 rather than 0, 0.173, 0.346.
  function niceStep(range, target) {
    const raw = range / Math.max(1, target);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    return (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * mag;
  }

  function extent(series, key, lo, hi) {
    let min = Infinity, max = -Infinity;
    for (const s of series) {
      const xs = s.x, vs = s[key];
      for (let i = 0; i < vs.length; i++) {
        const v = vs[i];
        if (v == null || !isFinite(v)) continue;
        if (key === "y" && (xs[i] < lo || xs[i] > hi)) continue;
        if (v < min) min = v;
        if (v > max) max = v;
      }
    }
    if (!isFinite(min)) return [0, 1];
    if (min === max) { min -= 1; max += 1; }
    return [min, max];
  }

  // ---------------------------------------------------------------- reading values (decision 323)
  // A value is the recorded sample nearest the time asked for, never a blend of two: a steering
  // angle that wraps from 179° to -179° would blend to 0°, and a student reads what was recorded.
  const sortedCache = new WeakMap();
  /** True when an x array only goes forward (a time axis), so a value can be read at an x. */
  function sorted(xs) {
    if (!xs || !xs.length) return false;
    if (sortedCache.has(xs)) return sortedCache.get(xs);
    let ok = true;
    for (let i = 1; i < xs.length && ok; i++) if (!(xs[i] >= xs[i - 1])) ok = false;
    sortedCache.set(xs, ok);
    return ok;
  }
  /** The index of the sample nearest x, or -1 when x is outside the samples. */
  function nearest(xs, x) {
    const n = xs.length;
    if (!n || !(x >= xs[0] - 1e-9) || !(x <= xs[n - 1] + 1e-9)) return -1;
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (xs[mid] <= x) lo = mid; else hi = mid; }
    return Math.abs(xs[hi] - x) < Math.abs(xs[lo] - x) ? hi : lo;
  }
  /** A series' value at x: the nearest recorded sample, NaN where there is none. */
  function valueAt(s, x) {
    const i = nearest(s.x, x);
    const v = i < 0 ? null : s.y[i];
    return v == null || !isFinite(v) ? NaN : v;
  }
  /** Speed by differencing: the change over at least minDt seconds, centered on each sample.
   *  wrap (360 for an angle) reads a jump across the wrap as the short way round. */
  function rate(x, y, minDt = 0.04, wrap = 0) {
    const n = Math.min(x.length, y.length), out = new Array(n).fill(null);
    for (let i = 0; i < n; i++) {
      let a = i, b = i;
      while (x[b] - x[a] < minDt && (a > 0 || b < n - 1)) { if (a > 0) a--; if (b < n - 1) b++; }
      const ya = y[a], yb = y[b], dt = x[b] - x[a];
      if (!(dt > 0) || ya == null || yb == null || !isFinite(ya) || !isFinite(yb)) continue;
      let d = yb - ya;
      if (wrap) d -= wrap * Math.round(d / wrap);
      out[i] = d / dt;
    }
    return out;
  }
  /** Sample by sample: f(a[i], b[i]), null where either is missing. */
  function combine(a, b, f) {
    const n = Math.min((a || []).length, (b || []).length), out = new Array(n);
    for (let i = 0; i < n; i++) {
      const p = a[i], q = b[i];
      out[i] = p == null || q == null || !isFinite(p) || !isFinite(q) ? null : f(p, q);
    }
    return out;
  }
  /** The stretches a strip is true, as [from, to] in x: each sample holds until the next one. */
  function runs(xs, on) {
    const out = [], n = Math.min(xs.length, on.length);
    let start = null;
    for (let i = 0; i < n; i++) {
      if (on[i] && start == null) start = xs[i];
      else if (!on[i] && start != null) { out.push([start, xs[i]]); start = null; }
    }
    if (start != null) out.push([start, xs[n - 1]]);
    return out;
  }
  /** How long a strip is true between a and b. */
  function trueFor(strip, a, b) {
    const lo = Math.min(a, b), hi = Math.max(a, b);
    return runs(strip.x, strip.on).reduce((sum, [p, q]) => sum + Math.max(0, Math.min(q, hi) - Math.max(p, lo)), 0);
  }
  /** The unit an axis label names: "ft/s" → ft/s, "error, ft/s" → ft/s, "x (in)" → in, "degrees" → °. */
  function unitOf(label) {
    if (!label) return "";
    let u = String(label).trim();
    const paren = /\(([^)]+)\)\s*$/.exec(u);
    if (paren) u = paren[1];
    else if (u.includes(", ")) u = u.slice(u.lastIndexOf(", ") + 2);
    const word = { degrees: "°", "degrees turned": "°", "degrees from its start": "°", deg: "°", volts: "V", amps: "A", watts: "W", seconds: "s" }[u];
    return word != null ? word : u.length <= 6 ? u : "";
  }
  /** A reading with as many decimals as its size deserves: 1234, 12.3, 1.23, 0.123. */
  function fmtv(v, signed) {
    if (v == null || !isFinite(v)) return "–";
    if (v === 0) return "0";
    const a = Math.abs(v), d = a >= 100 ? 0 : a >= 10 ? 1 : a >= 1 ? 2 : 3;
    let s = v.toFixed(d);
    if (/^-0(\.0+)?$/.test(s)) s = s.slice(1);
    return (signed && v > 0 && s !== (0).toFixed(d) ? "+" : "") + s;
  }
  const withUnit = (text, u) => !u ? text : u === "°" || u === "%" ? text + u : text + " " + u;
  /** A time, to the millisecond: 2.340 s. */
  const fmtx = (v, u) => withUnit(u === "s" ? (isFinite(v) ? v.toFixed(3) : "–") : fmtv(v), u);

  // What a readout lists: each named line drawn against time (a scatter or a path has no value at one x).
  function readable(series, opts) {
    const u1 = opts.yunit != null ? opts.yunit : unitOf(opts.ylabel);
    const u2 = opts.y2unit != null ? opts.y2unit : unitOf(opts.y2label);
    return series.filter(s => (s.label || s.name) && !s.points && s.readout !== false && sorted(s.x)).map(s => ({
      s, name: s.name || s.label, unit: s.unit != null ? s.unit : s.axis === 2 ? u2 : u1,
      color: s.color && s.color.startsWith("--") ? `var(${s.color})` : (s.color || "var(--ink)") }));
  }
  const swatch = c => `<span class="pr-sw" style="background:${c}" aria-hidden="true"></span>`;
  const xunitOf = opts => opts.xunit != null ? opts.xunit : unitOf(opts.xlabel);

  /** The readout at one x: the time, then each line's value and each strip's state. */
  function cursorHtml(view, x) {
    const { series, opts, strips } = view, xu = xunitOf(opts);
    const rows = readable(series, opts).filter(r => !opts.readout || r.s.computed)
      .map(r => `<tr><td>${swatch(r.color)}${html(r.name)}${r.s.computed ? ' <span class="muted">(computed)</span>' : ""}</td><td class="num">${html(withUnit(fmtv(valueAt(r.s, x)), r.unit))}</td></tr>`);
    for (const st of strips || []) {
      const i = nearest(st.x, x);
      rows.push(`<tr><td>${html(st.label)}</td><td class="num">${i < 0 ? "–" : st.on[i] ? "<b>yes</b>" : "no"}</td></tr>`);
    }
    const head = opts.readout ? opts.readout(x) : `<b>${html(fmtx(x, xu))}</b>`;
    return head + (rows.length ? `<table class="pr">${rows.join("")}</table>` : "");
  }
  /** The readout for a span: how long (or how far along x), and each line at both ends and its change. */
  function spanHtml(view, a, b) {
    const { series, opts, strips } = view, xu = xunitOf(opts);
    const lo = Math.min(a, b), hi = Math.max(a, b);
    const rows = readable(series, opts).map(r => {
      const va = valueAt(r.s, lo), vb = valueAt(r.s, hi);
      let d = vb - va;
      if (r.s.wrap && isFinite(d)) d -= r.s.wrap * Math.round(d / r.s.wrap);
      return `<tr><td>${swatch(r.color)}${html(r.name)}${r.s.computed ? ' <span class="muted">(computed)</span>' : ""}</td><td class="num">${html(fmtv(va))}</td><td class="num">${html(fmtv(vb))}</td><td class="num"><b>${html(withUnit(fmtv(d, true), r.unit))}</b></td></tr>`;
    });
    for (const st of strips || []) {
      rows.push(`<tr><td>${html(st.label)}</td><td colspan="3" class="num">${html(fmtx(trueFor(st, lo, hi), xu))} of it</td></tr>`);
    }
    const what = xu === "s" ? "Δt" : "Δx";
    return `<b>${what} ${html(fmtx(hi - lo, xu))}</b> <span class="muted">${html(fmtx(lo, xu))} to ${html(fmtx(hi, xu))}</span>` +
      (rows.length ? `<table class="pr"><tr><th></th><th class="num">start</th><th class="num">end</th><th class="num">change</th></tr>${rows.join("")}</table>` : "");
  }

  // ---------------------------------------------------------------- computed signals (decision 323)
  // A page offers them (opts.computed: {id, label, group, make}); each plot remembers which are on.
  // Two in one group share the right-hand axis, so turning one on turns the other off.
  const COMP_KEY = "slothtune.plot.computed";
  let compState = {};
  try { compState = JSON.parse((typeof localStorage !== "undefined" && localStorage.getItem(COMP_KEY)) || "{}") || {}; } catch (e) { compState = {}; }
  const compId = (canvas, id) => (canvas.id || "plot") + ":" + id;
  const compOn = (canvas, id) => compState[compId(canvas, id)] === true;
  function setComp(canvas, defs, id, on) {
    const me = defs.find(d => d.id === id);
    if (on && me && me.group) for (const d of defs) if (d.group === me.group && d.id !== id) delete compState[compId(canvas, d.id)];
    if (on) compState[compId(canvas, id)] = true; else delete compState[compId(canvas, id)];
    try { localStorage.setItem(COMP_KEY, JSON.stringify(compState)); } catch (e) { /* storage blocked */ }
  }
  function computedSeries(canvas, defs) {
    const out = [];
    for (const d of defs || []) {
      if (!d || !compOn(canvas, d.id)) continue;
      let made = [];
      try { made = d.make() || []; } catch (e) { made = []; }
      for (const s of made) if (s && s.x && s.x.length) out.push(Object.assign({ computed: true, dash: [2, 2] }, s));
    }
    return out;
  }
  // The toggles, under the legend: built when the offer changes, otherwise only ticked.
  function tools(canvas, defs) {
    const wrap = canvas.parentElement;
    if (!wrap || !wrap.querySelector) return;
    let box = wrap.querySelector(":scope > .plot-tools");
    if (!defs || !defs.length) { if (box) box.hidden = true; return; }
    if (!box) {
      box = document.createElement("div");
      box.className = "plot-tools small";
      wrap.appendChild(box);
      box.addEventListener("change", e => {
        const id = e.target && e.target.dataset && e.target.dataset.comp;
        if (!id) return;
        setComp(canvas, (canvas._plotOpts || {}).computed || [], id, e.target.checked);
        draw(canvas, canvas._plotOpts);
      });
    }
    const key = defs.map(d => d.id + "=" + d.label).join("|");
    if (box._key !== key) {
      box._key = key;
      box.innerHTML = `<span class="muted">Computed from the run:</span>` + defs.map(d =>
        `<label class="row small" data-tip="plot.c-${html(d.id)}"><input type="checkbox" data-comp="${html(d.id)}"> ${html(d.label)}</label>`).join("");
    }
    for (const cb of box.querySelectorAll("input[data-comp]")) cb.checked = compOn(canvas, cb.dataset.comp);
    box.hidden = false;
  }

  // Every canvas drawn, with what it was drawn from: the colors are read from the theme when drawn,
  // so a light/dark switch redraws each one still on the page.
  const drawn = new Set();
  if (typeof window !== "undefined" && window.matchMedia) {
    const dark = matchMedia("(prefers-color-scheme: dark)");
    const redraw = () => {
      for (const c of drawn) {
        if (!c.isConnected) { drawn.delete(c); continue; }
        if (c.clientWidth && c._plotOpts) draw(c, c._plotOpts);
      }
    };
    if (dark.addEventListener) dark.addEventListener("change", redraw); else if (dark.addListener) dark.addListener(redraw);
  }

  // Strips: a lane each, under the tick labels.
  const LANE = 12, LANE_GAP = 4;

  function draw(canvas, opts) {
    canvas._plotOpts = opts;
    drawn.add(canvas);
    const dpr = window.devicePixelRatio || 1;
    // Decision 323: strips add their own height under the graph (style.css reads --strips-h), so a
    // short graph keeps its plotting room. Set before the box is measured; only when it changes.
    const strips = (opts.strips || []).filter(s => s && s.x && s.on && s.x.length);
    const stripsH = strips.length && (opts.series || []).some(s => s && s.x && s.x.length) ? strips.length * (LANE + LANE_GAP) : 0;
    if (canvas._stripsH !== stripsH && canvas.style && canvas.style.setProperty) {
      canvas._stripsH = stripsH;
      if (stripsH) canvas.style.setProperty("--strips-h", stripsH + "px"); else canvas.style.removeProperty("--strips-h");
    }
    const w = canvas.clientWidth, h = canvas.clientHeight;
    // The bitmap is resized only when the box or the screen's scale changed: assigning width or height
    // reallocates and clears it even at the same size, and a live run redraws ten times a second
    // (36 of 87 page mutations in 2 s were these). A kept bitmap keeps the last draw's state too, so
    // reset() puts back what the resize used to (alpha, dashes, text alignment), and setTransform, not
    // scale, sets the screen's scale once.
    const bw = Math.round(w * dpr), bh = Math.round(h * dpr);
    if (canvas.width !== bw) canvas.width = bw;
    if (canvas.height !== bh) canvas.height = bh;
    const g = canvas.getContext("2d");
    if (typeof g.reset === "function") g.reset();
    else { g.globalAlpha = 1; g.setLineDash([]); g.lineWidth = 1; g.textAlign = "start"; g.textBaseline = "alphabetic"; }
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    const series = (opts.series || []).filter(s => s && s.x && s.x.length);
    if (series.length && opts.computed) series.push(...computedSeries(canvas, opts.computed));
    const ink = css("--ink"), muted = css("--muted"), grid = css("--grid");
    g.font = "11px " + css("--mono");
    if (!series.length) {
      // An empty graph says so in words, centered in its frame: prose, not a reading, so not monospace.
      const say = opts.empty === undefined ? "No data yet" : opts.empty;
      if (say) {
        g.font = "13px " + css("--sans");
        g.fillStyle = muted;
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.fillText(say, w / 2, h / 2, Math.max(40, w - 24));
      }
      canvas._plot = null;
      clearSel(canvas);
      tools(canvas, null);
      legend(canvas, [], []);   // decision 578: not the last graph's
      return;
    }
    const left = series.filter(s => s.axis !== 2), right = series.filter(s => s.axis === 2);
    let [x0, x1] = opts.xrange || extent(series, "x");
    let [y0, y1] = opts.yrange || extent(left.length ? left : series, "y", x0, x1);
    const pad = (y1 - y0) * 0.08;
    y0 -= pad; y1 += pad;
    let r0 = 0, r1 = 1;
    if (right.length) {
      [r0, r1] = extent(right, "y", x0, x1);
      const rp = (r1 - r0) * 0.08;
      r0 -= rp; r1 += rp;
    }
    // Strip labels sit left of their lanes, so a long one widens the left margin (opts.left keeps a
    // graph below lined up with this one).
    const sans = css("--sans");
    let stripW = 0;
    if (strips.length) {
      g.font = "12px " + sans;
      for (const s of strips) stripW = Math.max(stripW, g.measureText(s.label).width);
      g.font = "11px " + css("--mono");
    }
    const L = Math.max(54, opts.left || 0, strips.length ? Math.ceil(stripW) + 12 : 0);
    const R = right.length ? 54 : 12, T = opts.ylabel || opts.y2label ? 22 : 12;
    const B = 30 + stripsH;
    const pw = w - L - R, ph = h - T - B;
    const X = x => L + (x - x0) / (x1 - x0) * pw;
    const Y = y => T + (1 - (y - y0) / (y1 - y0)) * ph;
    const Y2 = y => T + (1 - (y - r0) / (r1 - r0)) * ph;

    // grid and axes
    g.strokeStyle = grid; g.lineWidth = 1; g.fillStyle = muted;
    const xs = niceStep(x1 - x0, Math.max(4, pw / 90));
    // The x unit sits on the tick labels' own line, at the axis's right end (UX 154: under the last
    // tick it read as a stray second line); a tick label that would run into it gives way.
    // Decision 204: a unit of a few letters ("s") rides on the last tick ("8 s"): at the axis's end on
    // its own it took that tick's place and read as one ("7, s").
    const unitTick = !!opts.xlabel && opts.xlabel.length <= 3;
    const xlAt = opts.xlabel && !unitTick ? L + pw - g.measureText(opts.xlabel).width : Infinity;
    const ticks = [];
    for (let v = Math.ceil(x0 / xs) * xs; v <= x1 + 1e-9; v += xs) {
      g.beginPath(); g.moveTo(X(v), T); g.lineTo(X(v), T + ph); g.stroke();
      ticks.push([String(+v.toFixed(6)), X(v) - 8]);
    }
    ticks.forEach(([label, lx], i) => {
      const text = unitTick && i === ticks.length - 1 ? `${label} ${opts.xlabel}` : label, tw = g.measureText(text).width;
      if (lx + tw < xlAt - 6) g.fillText(text, Math.min(lx, w - 2 - tw), T + ph + 16);
    });
    const ys = niceStep(y1 - y0, Math.max(3, ph / 50));
    for (let v = Math.ceil(y0 / ys) * ys; v <= y1 + 1e-9; v += ys) {
      g.beginPath(); g.moveTo(L, Y(v)); g.lineTo(L + pw, Y(v)); g.stroke();
      const label = +v.toFixed(6);
      g.fillText(String(label), L - 50, Y(v) + 4);
    }
    // The right-hand axis (a computed signal in its own unit): its numbers only, no second grid.
    if (right.length) {
      const rs = niceStep(r1 - r0, Math.max(3, ph / 50));
      for (let v = Math.ceil(r0 / rs) * rs; v <= r1 + 1e-9; v += rs) g.fillText(String(+v.toFixed(6)), L + pw + 4, Y2(v) + 4);
    }
    g.fillStyle = muted;
    if (opts.xlabel && !unitTick) g.fillText(opts.xlabel, xlAt, T + ph + 16);
    if (opts.ylabel) g.fillText(opts.ylabel, L, 13);
    const y2label = opts.y2label || (right.length ? right[0].unit || "" : "");
    if (right.length && y2label) g.fillText(y2label, L + pw + R - 2 - g.measureText(y2label).width, 13);

    const hits = [];
    const notes = opts.annotations || [];
    g.save();
    g.beginPath(); g.rect(L, T, pw, ph); g.clip();
    // Areas behind the data.
    for (const a of notes) {
      if (a.type !== "vspan" && a.type !== "band") continue;
      const col = css(TONE[a.learn] || "--info");
      const xa = X(a.x0), xb = Math.max(X(a.x1), xa + 2);
      g.globalAlpha = a.type === "band" ? 0.10 : 0.16;
      g.fillStyle = col;
      if (a.type === "vspan") {
        g.fillRect(xa, T, xb - xa, ph);
        // The tint alone is 1.25:1; a full-color rail along the top gives every span a 3:1 mark.
        g.globalAlpha = 1;
        g.fillRect(xa, T, xb - xa, 3);
        hits.push({ a, rank: 3, x: xa, y: T, w: xb - xa, h: ph });
      } else {
        const ya = Y(a.y1), yb = Y(a.y0);
        g.fillRect(xa, ya, xb - xa, yb - ya);
        hits.push({ a, rank: 4, x: xa, y: ya, w: xb - xa, h: Math.max(4, yb - ya) });
      }
      g.globalAlpha = 1;
      if (a.label && a.type === "vspan") {
        g.fillStyle = col;
        g.fillText(a.label, xa + 3, T + ph - 6);
      }
    }
    g.restore();

    // data
    g.save();
    g.beginPath(); g.rect(L, T, pw, ph); g.clip();
    for (const s of series) {
      const color = s.color && s.color.startsWith("--") ? css(s.color) : (s.color || ink);
      const SY = s.axis === 2 ? Y2 : Y;
      g.strokeStyle = color; g.fillStyle = color;
      g.globalAlpha = s.alpha == null ? 1 : s.alpha;
      if (s.points) {
        for (let i = 0; i < s.x.length; i++) {
          const v = s.y[i];
          if (v == null || !isFinite(v)) continue;
          g.fillRect(X(s.x[i]) - 1, SY(v) - 1, 2.2, 2.2);
        }
        continue;
      }
      g.lineWidth = s.width || 1.6;
      g.setLineDash(s.dash || []);
      g.beginPath();
      let pen = false;
      for (let i = 0; i < s.x.length; i++) {
        const v = s.y[i];
        if (v == null || !isFinite(v)) { pen = false; continue; }
        const px = X(s.x[i]), py = SY(v);
        if (pen) g.lineTo(px, py); else g.moveTo(px, py);
        pen = true;
      }
      g.stroke();
    }
    g.restore();
    g.setLineDash([]);
    g.globalAlpha = 1;

    // Strips: a gray lane, green where it is true, its name to the left (decision 323).
    let bottom = T + ph;
    if (strips.length) {
      const ok = css("--ok"), lanes = T + ph + 24;
      g.font = "12px " + sans;
      g.textAlign = "right";
      strips.forEach((s, k) => {
        const y = lanes + k * (LANE + LANE_GAP);
        g.fillStyle = grid;
        g.fillRect(L, y, pw, LANE);
        g.fillStyle = css(s.color || "--ok") || ok;
        for (const [p, q] of runs(s.x, s.on)) {
          if (q < x0 || p > x1) continue;
          const xa = Math.max(L, X(p)), xb = Math.min(L + pw, Math.max(X(q), xa + 1.5));
          g.fillRect(xa, y, xb - xa, LANE);
        }
        g.fillStyle = muted;
        g.fillText(s.label, L - 6, y + LANE - 2);
        if (s.learn) hits.push({ a: { learn: s.learn, text: s.text }, rank: 5, x: L, y, w: pw, h: LANE });
        bottom = y + LANE;
      });
      g.textAlign = "start";
      g.font = "11px " + css("--mono");
    }

    // Markers on top of the data. Labels step down until they clear the ones already drawn.
    const placed = [];
    const labelAt = (text, x, y) => {
      const w = g.measureText(text).width;
      let yy = y;
      for (let k = 0; k < 5 && placed.some(r => x < r.x + r.w && x + w > r.x && Math.abs(yy - r.y) < 12); k++) yy += 13;
      placed.push({ x, y: yy, w });
      g.fillText(text, x, yy);
    };
    for (const a of notes) {
      const col = css(TONE[a.learn] || "--ink");
      g.strokeStyle = col; g.fillStyle = col; g.lineWidth = 1.5;
      if (a.type === "point" && isFinite(a.t) && isFinite(a.y)) {
        const px = X(a.t), py = Y(a.y);
        if (px < L || px > L + pw) continue;
        g.beginPath(); g.arc(px, py, 5, 0, Math.PI * 2); g.stroke();
        g.beginPath(); g.arc(px, py, 2, 0, Math.PI * 2); g.fill();
        if (a.label) labelAt(a.label, px + 7, py - 6);
        hits.push({ a, rank: 0, x: px - 9, y: py - 9, w: 18, h: 18 });
      } else if (a.type === "rise" && isFinite(a.y0) && isFinite(a.y1)) {
        const xa = X(a.x0), xb = X(a.x1), ya = Y(a.y0), yb = Y(a.y1);
        g.beginPath(); g.arc(xa, ya, 3.5, 0, Math.PI * 2); g.stroke();
        g.beginPath(); g.arc(xb, yb, 3.5, 0, Math.PI * 2); g.stroke();
        const yr = T + ph - 14;
        g.setLineDash([3, 3]);
        g.beginPath(); g.moveTo(xa, ya); g.lineTo(xa, yr); g.moveTo(xb, yb); g.lineTo(xb, yr); g.stroke();
        g.setLineDash([]);
        g.beginPath(); g.moveTo(xa, yr); g.lineTo(xb, yr); g.stroke();
        g.fillText(a.label || "rise", xa + 2, yr - 3);
        hits.push({ a, rank: 1, x: xa - 4, y: Math.min(ya, yb) - 4, w: xb - xa + 8, h: yr - Math.min(ya, yb) + 8 });
      } else if (a.type === "bracket" && isFinite(a.y0) && isFinite(a.y1)) {
        const px = X(a.t) - 6, ya = Y(a.y0), yb = Y(a.y1);
        g.beginPath(); g.moveTo(px - 4, ya); g.lineTo(px, ya); g.lineTo(px, yb); g.lineTo(px - 4, yb); g.stroke();
        if (a.label) g.fillText(a.label, px - 4 - g.measureText(a.label).width, (ya + yb) / 2 + 4);
        hits.push({ a, rank: 0, x: px - 40, y: Math.min(ya, yb) - 6, w: 46, h: Math.abs(yb - ya) + 12 });
      }
    }
    g.lineWidth = 1;
    canvas._plot = { X, Y, x0, x1, y0, y1, L, T, pw, ph, bottom, hits: hits.sort((p, q) => p.rank - q.rank) };
    canvas._opts = opts;
    canvas._view = { series, opts, strips };
    wire(canvas);

    legend(canvas, series, notes);
    tools(canvas, opts.computed);
    paintSel(canvas);
  }

  // The legend is HTML under the graph, not paint on it: it wraps instead of dropping lines, shows
  // each line's dash, never covers the axis label, and each name opens its lesson.
  function legend(canvas, series, notes) {
    const wrap = canvas.parentElement;
    if (!wrap) return;
    let lg = wrap.querySelector(":scope > .legend");
    if (!lg) { lg = document.createElement("ul"); lg.className = "legend"; canvas.after(lg); }
    const name = (text, learn) => learn ? `<span class="term" tabindex="0" data-learn="${learn}">${esc(text)}</span>` : esc(text);
    const lines = series.filter(s => s.label).map(s => {
      const c = s.color && s.color.startsWith("--") ? `var(${s.color})` : (s.color || "var(--ink)");
      const mark = s.points
        ? `<svg viewBox="0 0 24 10" aria-hidden="true"><circle cx="6" cy="5" r="2" fill="${c}"/><circle cx="18" cy="5" r="2" fill="${c}"/></svg>`
        : `<svg viewBox="0 0 24 10" aria-hidden="true"><line x1="0" y1="5" x2="24" y2="5" style="stroke:${c};stroke-width:${Math.max(2, s.width || 1.6)};stroke-dasharray:${(s.dash || []).join(" ") || "none"}"/></svg>`;
      // Decision 323: a signal worked out here, not recorded, says so (and which axis it reads on).
      const tag = s.computed ? ` <span class="muted">(computed${s.axis === 2 ? ", right axis" : ""})</span>` : "";
      return `<li>${mark}${name(s.label, s.learn)}${tag}</li>`;
    });
    const kinds = [...new Set(notes.filter(a => a.type === "vspan" || a.type === "band").map(a => a.learn))];
    const shades = kinds.map(k => `<li><span class="shade" style="background:var(${TONE[k] || "--info"})" aria-hidden="true"></span>${name(((typeof Learn !== "undefined" && (Learn.L[k] || {}).title) || k).toLowerCase() + " (shaded)", k)}</li>`);
    lg.innerHTML = lines.concat(shades).join("");
    lg.hidden = !lines.length && !shades.length;
  }

  // Lesson colors: red for flat out, orange for limits and ringing, green for good, blue otherwise.
  const TONE = { saturation: "--bad", current_limit: "--warn", oscillation: "--warn", overshoot: "--warn",
                 steady_state_error: "--bad", dead_time: "--info", feedforward: "--ok", settling_time: "--ok",
                 rise_time: "--accent", kP: "--s0", kD: "--s2", kI: "--s3", ramp_rate: "--warn" };

  // ---------------------------------------------------------------- the pinned cursor and the span
  // canvas._sel is {a} for a cursor or {a, b} for a span, in x's own units, so it stays on the same
  // moment while a live graph grows or a step is zoomed. Escape or a tap elsewhere clears it.
  const selected = new Set();
  function clearSel(canvas) {
    if (!canvas._sel) return;
    canvas._sel = null;
    selected.delete(canvas);
    paintSel(canvas);
  }
  function setSel(canvas, sel) {
    canvas._sel = sel;
    if (sel) selected.add(canvas); else selected.delete(canvas);
    paintSel(canvas);
  }
  if (typeof document !== "undefined" && document.addEventListener) {
    // Escape clears every pin first and takes the key (app.js sends no ABORT for it then, but a
    // running test still stops: app.js never lets anything swallow that).
    document.addEventListener("keydown", e => {
      if (e.key !== "Escape" || !selected.size) return;
      for (const c of [...selected]) clearSel(c);
      e.preventDefault();
    });
    // A tap or click anywhere but the graph (and its legend and toggles) puts the pin away.
    document.addEventListener("pointerdown", e => {
      for (const c of [...selected]) {
        const wrap = c.parentElement;
        if (!c.isConnected) { selected.delete(c); continue; }
        if (!(wrap && e.target && wrap.contains(e.target))) clearSel(c);
      }
    }, true);
  }
  // Puts the pinned cursor, the span and their readout where the last draw put the axes.
  function paintSel(canvas) {
    const ui = canvas._ui, P = canvas._plot, sel = canvas._sel;
    if (!ui) return;
    if (!sel || !P) {
      ui.pin.hidden = true; ui.span.hidden = true;
      if (!ui.hovering) ui.box.hidden = true;
      return;
    }
    const clampX = v => Math.max(P.L, Math.min(P.L + P.pw, P.X(v)));
    const top = P.T, height = Math.max(P.ph, P.bottom - P.T);
    if (sel.b == null) {
      ui.span.hidden = true;
      const px = P.X(sel.a);
      ui.pin.hidden = px < P.L - 0.5 || px > P.L + P.pw + 0.5;
      ui.pin.style.left = px + "px"; ui.pin.style.top = top + "px"; ui.pin.style.height = height + "px";
      if (!ui.hovering) showBox(canvas, ui.pin.hidden ? "" : cursorHtml(canvas._view, sel.a), px);
    } else {
      ui.pin.hidden = true;
      const lo = Math.min(sel.a, sel.b), hi = Math.max(sel.a, sel.b), xa = clampX(lo), xb = clampX(hi);
      ui.span.hidden = P.X(hi) < P.L || P.X(lo) > P.L + P.pw;   // zoomed to a stretch that misses it
      ui.span.style.left = xa + "px"; ui.span.style.width = Math.max(1, xb - xa) + "px";
      ui.span.style.top = top + "px"; ui.span.style.height = height + "px";
      if (!ui.hovering) showBox(canvas, ui.span.hidden ? "" : spanHtml(canvas._view, sel.a, sel.b), P.X(hi), P.X(lo));
    }
  }
  // px: where the cursor is (a span's right end); from: a span's left end, so a box that can't sit
  // right of the span sits left of it rather than over it.
  function showBox(canvas, content, px, from = px) {
    const ui = canvas._ui, P = canvas._plot;
    ui.box.hidden = !content;
    if (!content) { ui.box._key = ""; return; }
    // A live graph redraws ten times a second with the pin where it was: the same words in the same
    // place are left alone (rewriting and measuring the box each time doubled a draw's cost).
    const key = `${content}|${px}|${from}|${canvas.clientWidth}`;
    if (ui.box._key === key) return;
    ui.box._key = key;
    ui.box.innerHTML = content;
    // Beside the cursor, on whichever side it fits inside the graph's box (it was cut off at the
    // right edge of a narrow column); past both, against the side with more room.
    const W = canvas.clientWidth, bw = ui.box.offsetWidth || 0, clamp = v => Math.max(P.L, Math.min(P.L + P.pw, v));
    const at = clamp(px), back = clamp(from);
    let left = at + 10;
    if (left + bw > W) left = back - 10 - bw >= 0 ? back - 10 - bw : Math.max(0, W - bw);
    ui.box.style.left = left + "px";
    ui.box.style.right = "";
    ui.box.style.top = (P.T + 4) + "px";
  }

  // Hover, or a tap or sideways drag on a touch screen: teach the annotation under the pointer;
  // otherwise move the cursor and its readout. Press and drag measures a span; a click pins a cursor.
  function wire(canvas) {
    if (canvas._wired) return;
    canvas._wired = true;
    const wrap = canvas.parentElement;
    let line = null, box = null;
    if (wrap && wrap.classList.contains("plotwrap")) {
      line = document.createElement("div"); line.className = "plot-cursor"; line.hidden = true; wrap.appendChild(line);
      box = document.createElement("div"); box.className = "plot-readout"; box.hidden = true; wrap.appendChild(box);
      const pin = document.createElement("div"); pin.className = "plot-cursor pinned"; pin.hidden = true; wrap.appendChild(pin);
      const span = document.createElement("div"); span.className = "plot-span"; span.hidden = true; wrap.appendChild(span);
      // What the arrow keys read, said to a screen reader (hover never speaks: it would chatter).
      const say = document.createElement("span"); say.className = "sr-only"; say.setAttribute("aria-live", "polite"); wrap.appendChild(say);
      canvas._ui = { line, box, pin, span, say, hovering: false };
      // Decision 323: the graph takes the keyboard. Arrows move a cursor; Shift+arrows stretch a span.
      if (canvas.setAttribute) {
        canvas.setAttribute("tabindex", "0");
        canvas.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight Shift+ArrowLeft Shift+ArrowRight Home End Escape");
      }
    }
    let teaching = false;
    // A vertical swipe still scrolls the page; a sideways one moves the cursor.
    canvas.style.touchAction = "pan-y";
    const xAt = mx => { const P = canvas._plot; return P.x0 + (Math.max(P.L, Math.min(P.L + P.pw, mx)) - P.L) / P.pw * (P.x1 - P.x0); };
    const point = e => {
      const P = canvas._plot;
      if (!P) return;
      const r = canvas.getBoundingClientRect();
      const mx = e.clientX - r.left, my = e.clientY - r.top;
      const hit = P.hits.find(h => mx >= h.x && mx <= h.x + h.w && my >= h.y && my <= h.y + h.h && h.rank !== 4)
        || P.hits.find(h => mx >= h.x && mx <= h.x + h.w && my >= h.y && my <= h.y + h.h);
      if (hit && (typeof Learn !== "undefined")) { Learn.showAt(hit.a.learn, e.clientX, e.clientY, hit.a.text); teaching = true; }
      else if (teaching && (typeof Learn !== "undefined")) { Learn.hide(); teaching = false; }
      if (!line || mx < P.L || mx > P.L + P.pw) { leave(); return; }
      const xv = xAt(mx);
      line.hidden = false;
      line.style.left = mx + "px"; line.style.top = P.T + "px"; line.style.height = Math.max(P.ph, P.bottom - P.T) + "px";
      canvas._ui.hovering = true;
      showBox(canvas, hit ? "" : cursorHtml(canvas._view, xv), mx);
    };
    // The pointer gone: the hover cursor goes, and a pinned cursor or span shows its own readout again.
    const leave = () => {
      if (!line) return;
      line.hidden = true;
      canvas._ui.hovering = false;
      box.hidden = true;
      paintSel(canvas);
    };
    // A press starts a drag; it measures once it has moved 4 px sideways, else it was a click.
    let drag = null;
    canvas.addEventListener("pointermove", e => {
      if (drag && drag.id === e.pointerId && line && canvas._plot) {
        const r = canvas.getBoundingClientRect(), mx = e.clientX - r.left;
        if (!drag.moved && Math.abs(mx - drag.mx) < 4) { point(e); return; }
        drag.moved = true;
        line.hidden = true;
        canvas._ui.hovering = false;
        setSel(canvas, { a: drag.v, b: xAt(mx) });
        return;
      }
      point(e);
    });
    // A finger keeps the cursor while it scrubs sideways, even past the plot's edge (pointer capture);
    // lifting it lets go. When the finger goes up or down instead, the browser takes it to scroll the
    // page (pointercancel): the cursor goes too, as it would for a mouse leaving.
    canvas.addEventListener("pointerdown", e => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* already up */ }
      point(e);
      const P = canvas._plot;
      if (!P || !line) return;
      const r = canvas.getBoundingClientRect(), mx = e.clientX - r.left;
      if (mx >= P.L && mx <= P.L + P.pw) drag = { id: e.pointerId, mx, v: xAt(mx), moved: false, was: canvas._sel };
    });
    const release = e => { if (canvas.hasPointerCapture(e.pointerId)) canvas.releasePointerCapture(e.pointerId); };
    canvas.addEventListener("pointerup", e => {
      release(e);
      const d = drag;
      drag = null;
      if (!d || d.id !== e.pointerId || d.moved || teaching) return;
      // A click pins a cursor there; a click on the pin itself takes it away.
      const P = canvas._plot, s = canvas._sel;
      if (s && s.b == null && P && Math.abs(P.X(s.a) - d.mx) < 4) { clearSel(canvas); return; }
      setSel(canvas, { a: d.v });
      if (e.pointerType === "touch") { line.hidden = true; canvas._ui.hovering = false; paintSel(canvas); }
    });
    canvas.addEventListener("pointercancel", e => {
      release(e);
      // The page scrolled instead: a span this drag started goes with it.
      if (drag && drag.moved) setSel(canvas, drag.was || null);
      drag = null;
      leave();
      if (teaching && (typeof Learn !== "undefined")) { Learn.hide(); teaching = false; }
    });
    // The page hides a card on any click outside it; a tap that just showed one keeps it.
    canvas.addEventListener("click", e => { if (teaching) e.stopPropagation(); });
    canvas.addEventListener("pointerleave", e => {
      if (e.pointerType === "touch") return;  // a lifted finger leaves the readout where it was
      if (drag) return;                         // a drag past the edge keeps measuring (pointer capture)
      leave();
      if (teaching && (typeof Learn !== "undefined")) { Learn.hide(); teaching = false; }
    });
    // The keyboard: a cursor at the middle on the first arrow; each press moves 1% of the axis
    // (10% with Ctrl); Shift stretches a span from where the cursor was; Home and End go to the ends.
    canvas.addEventListener("keydown", e => {
      const P = canvas._plot;
      if (!P || !line || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
      e.preventDefault();
      const s = canvas._sel, at = s ? (s.b == null ? s.a : s.b) : (P.x0 + P.x1) / 2;
      const step = (P.x1 - P.x0) / (e.ctrlKey || e.metaKey ? 10 : 100);
      let to = e.key === "Home" ? P.x0 : e.key === "End" ? P.x1 : !s ? at : at + (e.key === "ArrowLeft" ? -step : step);
      to = Math.max(P.x0, Math.min(P.x1, to));
      setSel(canvas, e.shiftKey && s ? { a: s.a, b: to } : { a: to });
      canvas._ui.say.textContent = canvas._ui.box.hidden ? "" : canvas._ui.box.textContent;
    });
  }

  return { draw, clear: clearSel, math: { sorted, nearest, valueAt, rate, combine, runs, trueFor, unitOf, fmtv, cursorHtml, spanHtml } };
})();
