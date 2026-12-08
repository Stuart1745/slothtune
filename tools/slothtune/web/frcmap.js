// The robot drawn as FIRST draws it: WPILib's "FRC Control System - REV" layout (img/, CC BY 4.0,
// credited under every view), modified as it is shown. A view crops to one area, dims the parts
// these robots don't use (pneumatics, Talon SRX, Koors, Krakens, the servo), dims everything but the
// parts a check is about, outlines and labels those, and can brighten the CAN wiring.
//
// The art is drawn as one image under each view, never inlined: inlined, each view on a page held
// its own copy of the 2 MB drawing (about 6,500 elements each). Only the 14 CAN wires are read out
// of it, once, so they can be lifted above the dimming. A refresh redraws only the labels on top.
"use strict";

const FrcMap = (() => {
  const SRC = "img/frc-control-system-layout-rev.svg";
  const NS = "http://www.w3.org/2000/svg";
  let wires = null, wireNodes = null, n = 0, artUrl = null;

  // Where each part sits, in the drawing's own units (its viewBox is 2592 x 1728).
  const P = {
    rio: [225, 474, 511, 504], rio_can: [235, 509, 54, 54], rio_power: [308, 484, 43, 70], rio_spi: [615, 484, 38, 78],
    rio_ethernet: [526, 486, 62, 66], rio_leds: [671, 523, 68, 122], rio_rsl: [329, 941, 31, 26],
    radio: [524, 117, 448, 209], radio_power: [962, 148, 26, 40], rsl: [122, 121, 115, 193],
    pdh: [1612, 102, 458, 926], pdh_can: [1720, 952, 64, 76], pdh_term: [1785, 954, 33, 71],
    pdh_battery: [1888, 899, 119, 148], pdh_display: [1804, 813, 105, 66],
    sparkmax: [1194, 113, 272, 136], sparkflex: [2199, 89, 316, 209],
    breaker: [2216, 1013, 264, 173], battery: [2189, 1262, 270, 50],
  };
  const LEFT = [[162, 222], [223, 282], [284, 343], [346, 405], [407, 466], [481, 542], [545, 604], [606, 665], [667, 726], [728, 788]];
  const RIGHT = [[726, 786], [665, 725], [604, 664], [543, 603], [481, 541], [404, 464], [343, 403], [282, 342], [221, 281], [160, 220]];
  for (let i = 0; i < 10; i++) {
    P["pdh_" + i] = [1859, RIGHT[i][0], 216, RIGHT[i][1] - RIGHT[i][0]];
    P["pdh_" + (10 + i)] = [1604, LEFT[i][0], 219, LEFT[i][1] - LEFT[i][0]];
  }
  [[809, 838], [838, 867], [867, 895], [895, 924]].forEach(([a, b], i) => { P["pdh_" + (20 + i)] = [1604, a, 183, b - a]; });

  // Parts these robots don't use. Pneumatics: last used in 2022, and off the final robot.
  const NOT_OURS = [
    { r: [851, 981, 566, 458], label: "Pneumatics: not on our robots" }, { r: [1417, 1111, 715, 328] },
    { r: [1186, 326, 296, 178], label: "Talon SRX: not ours" }, { r: [1186, 542, 330, 212], label: "Koors 40: not ours" },
    { r: [2195, 366, 304, 194], label: "Kraken: not ours" }, { r: [2195, 606, 304, 240], label: "Kraken: not ours" },
    { r: [782, 632, 309, 271], label: "Servo: not ours" },
  ];

  const VIEWS = {
    all: [0, 0, 2592, 1728], pdh: [1580, 80, 530, 980], controllers: [1170, 70, 1360, 990],
    can: [60, 60, 2490, 1000], power: [1560, 60, 990, 1300], rio: [200, 440, 580, 560], radio: [80, 80, 940, 300],
  };
  // The drawing is white paper in both themes, so its marks are the paper's tokens (style.css), not
  // copies of them: the paper's white text passes 4.5:1 on each.
  const COLOR = { bad: "var(--paper-bad)", warn: "var(--paper-warn)", ok: "var(--paper-ok)", info: "var(--paper-here)", here: "var(--paper-here)" };

  // The 2 MB file comes down once, as one blob every use shares: each view's picture (artUrl), the
  // CAN wires and the PDH thumbnail. A view never points its picture at the file itself (Wiring
  // fetched it twice: once for the wires, once for a picture drawn before they arrived). One request
  // however many ask at once; a failed one is forgotten so the next can retry.
  let art = null;
  function loadArt() {
    if (!art) {
      art = fetch(SRC).then(r => { if (!r.ok) throw new Error("drawing: " + r.status); return r.blob(); }).then(b => {
        if (!artUrl) artUrl = URL.createObjectURL(b);
        return b;
      });
      art.catch(() => { art = null; });
    }
    return art;
  }

  // The CAN pair's wires, copied out of the drawing into this page; the parsed drawing is then let go.
  function loadWires() {
    if (!wires) {
      wires = loadArt().then(b => b.text()).then(t => {
        const doc = new DOMParser().parseFromString(t, "image/svg+xml");
        wireNodes = [...doc.querySelectorAll("[style*='stroke: #d6dc27'], [style*='stroke: #37b04a']")]
          .map(w => document.importNode(w, true));
        return wireNodes;
      });
      wires.catch(() => { wires = null; });
    }
    return wires;
  }

  /** The device kind, from a controller's model or YAGSL type: "sparkmax" or "sparkflex". */
  function kind(model) {
    const m = String(model || "").toLowerCase();
    return m.includes("flex") ? "sparkflex" : m.includes("max") || m.includes("neo") ? "sparkmax" : null;
  }

  /**
   * Shows a view in ``el``: ``{view, focus: [{part, state, label}], wires: "can", caption, alt}``.
   * Calling it again with the same view only redraws the labels.
   */
  // Decision 280: a 2027 robot beside the roboRIO's drawing, never instead of it. The roboRIO view
  // gets SystemCore as WPILib shows it; the radio view and the whole robot get Team 3161's primer of a
  // basic 2027 robot (img/y2027/, CC BY 4.0, credited in img/ATTRIBUTION.md; Learn.Y27 has their alt
  // text). The robot's year picks (Learn.year): 2027 shows only the 2027 picture, an older robot only
  // the roboRIO's drawing, an unknown year both, each labeled with its year.
  const TWIN = { rio: "systemcore", radio: "primer", all: "primer" };
  const robotYear = () => (typeof Learn !== "undefined" && Learn.year ? Learn.year() : null);
  function twinHtml(view) {
    const f = TWIN[view] && typeof Learn !== "undefined" && Learn.Y27 && Learn.Y27[TWIN[view]];
    if (!f) return "";
    const ratio = view === "rio" ? 969 / 523 : 2000 / 1414;
    return `<figure class="frcmap frc-twin"><img src="${esc(f.src)}" alt="${esc(f.alt)}" loading="lazy"
        style="width:min(100%, calc(var(--frc-h, 72vh) * ${ratio.toFixed(3)}))">
      <figcaption class="small muted"><b>On a 2027 SystemCore robot.</b> ${f.credit}</figcaption></figure>`;
  }

  async function render(el, opts) {
    const view = VIEWS[opts.view] ? opts.view : "all";
    if (opts.wires === "can") await loadWires().catch(() => null);
    const yr = robotYear(), twin = twinHtml(view);
    const only27 = !!twin && yr != null && yr >= 2027, both = !!twin && yr == null;
    if (!el._frc || el._frc.view !== view || el._frc.yr !== yr) {
      const k = ++n;
      const vb = VIEWS[view];
      // Sized to the view's own shape: a tall view in a wide box left the drawing a third of the width.
      const rio = only27 ? "" : `<figure class="frcmap"><svg viewBox="${vb.join(" ")}" role="img" aria-label="${esc(opts.alt || "The robot's control system, as FIRST draws it")}"
        style="aspect-ratio:${vb[2]}/${vb[3]};width:min(100%, calc(var(--frc-h, 72vh) * ${(vb[2] / vb[3]).toFixed(3)}))">
        <g class="frc-art"><image ${artUrl ? `href="${artUrl}" ` : ""}x="0" y="0" width="2592" height="1728" preserveAspectRatio="none"/></g><g class="frc-over"></g></svg>
        <figcaption class="small muted">${both ? "<b>On a roboRIO robot (2026 and before).</b> " : ""}From <a href="https://docs.wpilib.org/en/stable/docs/controls-overviews/control-system-hardware.html" target="_blank" rel="noopener">FRC Control System - REV</a>
          by Team 3161 for WPILib, <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>: cropped, dimmed and labeled by this tool.${opts.caption ? " " + esc(opts.caption) : ""}</figcaption></figure>`;
      el.innerHTML = only27 || both ? `<div class="frc-twins">${rio}${twin}</div>` : rio;
      el._frc = { view, k, yr };
      // Drawn before the one copy is here: the picture waits for it (the file itself only if that failed).
      const img = el.querySelector(".frc-art image");
      if (!artUrl && img) loadArt().catch(() => null).then(() => img.setAttribute("href", artUrl || SRC));
      // Labels are sized for the screen: draw them again when the drawing's size changes (a tab
      // shown, a window resized).
      if (window.ResizeObserver && !el._ro) {
        let w = 0;
        el._ro = new ResizeObserver(() => {
          const now = el.querySelector("svg") ? el.querySelector("svg").clientWidth : 0;
          if (now && Math.abs(now - w) > 4 && el._frc.opts) { w = now; overlay(el, el._frc.opts); }
        }).observe(el);
      }
    }
    el._frc.opts = opts;
    overlay(el, opts);
  }

  function overlay(el, opts) {
    const svg = el.querySelector("svg"), g = el.querySelector(".frc-over");
    if (!svg || !g) return;
    const vb = VIEWS[el._frc.view], unit = vb[2] / 100, k = el._frc.k;
    // Drawing units per screen pixel: labels at least 13 px on screen, whatever the view's size.
    const px = svg.clientWidth || 600, per = vb[2] / px;
    // Several devices of one kind share one drawing: one outline, the worst state, and their names
    // as "SPARK Flex: a, b, c +2 more" (a part with a group says which kind it is).
    const rank = { bad: 3, warn: 2, here: 1, info: 1, ok: 0 }, merged = {};
    for (const f of (opts.focus || []).filter(x => P[x.part] || x.rect)) {
      const key = f.part || f.rect.join(",");
      const m = merged[key] || (merged[key] = Object.assign({}, f, { all: [] }));
      if ((rank[f.state] || 0) > (rank[m.state] || 0)) m.state = f.state;
      if (f.label && !m.all.includes(f.name || f.label)) m.all.push(f.name || f.label);
    }
    const focus = Object.values(merged).map(m => m.all.length > 1
      ? Object.assign(m, { label: `${m.group ? m.group + ": " : ""}${m.all.slice(0, 3).join(", ")}${m.all.length > 3 ? ` +${m.all.length - 3} more` : ""}` })
      : m);
    // The faded parts say so only when nothing else is being pointed at.
    let h = NOT_OURS.map(d => `<rect x="${d.r[0]}" y="${d.r[1]}" width="${d.r[2]}" height="${d.r[3]}" class="frc-notours"/>`
      + (d.label && !focus.length ? `<text x="${d.r[0] + d.r[2] / 2}" y="${d.r[1] + d.r[3] / 2}" class="frc-notours-t" style="font-size:${Math.max(12 * per, unit * 1.6)}px">${esc(d.label)}</text>` : "")).join("");
    if (focus.length) {
      // Everything but the parts in question fades back.
      h += `<mask id="frcm-${k}"><rect x="0" y="0" width="2592" height="1728" fill="#fff"/>${focus.map(f => {
        const r = f.rect || P[f.part]; return `<rect x="${r[0] - 6}" y="${r[1] - 6}" width="${r[2] + 12}" height="${r[3] + 12}" rx="10" fill="#000"/>`; }).join("")}</mask>
        <rect x="0" y="0" width="2592" height="1728" class="frc-dim" mask="url(#frcm-${k})"/>`;
    }
    g.innerHTML = h;
    // The CAN pair, lifted above the dimming and brightened.
    if (opts.wires === "can" && wireNodes) {
      wireNodes.forEach(w => {
        const c = w.cloneNode(true);
        c.classList.add("frc-can");
        g.appendChild(c);
      });
    }
    const sw = Math.max(2.5 * per, unit * 0.45), fs = Math.max(13 * per, unit * 2.1);
    // Two passes: every outline first, then every label, so no outline is drawn over a label. A
    // label keeps clear of the other labels and of every outline but its own.
    const rings = focus.map(f => { const r = f.rect || P[f.part]; return { x: r[0] - 4, y: r[1] - 4, w: r[2] + 8, h: r[3] + 8 }; });
    focus.forEach((f, i) => {
      const r = rings[i], box = document.createElementNS(NS, "rect");
      [["x", r.x], ["y", r.y], ["width", r.w], ["height", r.h], ["rx", 8]].forEach(([a, v]) => box.setAttribute(a, v));
      box.setAttribute("class", "frc-ring");
      box.setAttribute("style", `stroke:${COLOR[f.state] || COLOR.here};stroke-width:${sw}px`);
      g.appendChild(box);
    });
    const hit = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
    const labels = [];
    if (opts.title) focus.unshift({ title: true, label: opts.title, state: "here" });
    for (const f of focus) {
      const r = f.title ? [vb[0] + vb[2] / 2, vb[1] + fs * 1.6, 0, 0] : f.rect || P[f.part], col = COLOR[f.state] || COLOR.here;
      const mine = f.title ? null : rings[focus.filter(x => !x.title).indexOf(f)];
      if (f.label) {
        const t = document.createElementNS(NS, "text");
        t.setAttribute("class", "frc-tag");
        t.setAttribute("style", `font-size:${fs}px;fill:var(--paper)`);
        t.textContent = f.label;
        g.appendChild(t);
        // Its width: measured, or (a view drawn while its tab is hidden measures nothing) guessed.
        t.setAttribute("x", 0); t.setAttribute("y", 0);
        const tw = t.getBBox().width || f.label.length * fs * 0.56, pad = fs * 0.3, lh = fs * 1.5;
        // Centered on the part, kept inside the view.
        const cx = Math.min(Math.max(r[0] + r[2] / 2, vb[0] + tw / 2 + pad * 2), vb[0] + vb[2] - tw / 2 - pad * 2);
        // Above the part (below it near the top), stepped away from labels and other outlines.
        const boxAt = y => ({ x: cx - tw / 2 - pad, y: y - fs * 0.95, w: tw + 2 * pad, h: fs * 1.3 });
        const ok = y => y - fs > vb[1] && y + fs * 0.4 < vb[1] + vb[3]
          && !labels.some(q => hit(q, boxAt(y))) && !rings.some(q => q !== mine && hit(q, boxAt(y)));
        const tries = f.title ? [r[1]] : [];
        for (let i = 0; i < 8; i++) tries.push(r[1] - fs * 0.55 - i * lh, r[1] + r[3] + fs * 1.15 + i * lh);
        const y = tries.find(ok) ?? tries[0];
        labels.push(boxAt(y));
        t.setAttribute("x", cx); t.setAttribute("y", y);
        const bg = document.createElementNS(NS, "rect");
        [["x", cx - tw / 2 - pad], ["y", y - fs * 0.95], ["width", tw + 2 * pad], ["height", fs * 1.3], ["rx", fs * 0.3]].forEach(([a, v]) => bg.setAttribute(a, v));
        bg.setAttribute("style", `fill:${col}`);
        g.insertBefore(bg, t);
      }
    }
  }

  // One part on its own (img/parts/, credited in img/ATTRIBUTION.md): FRC Control System Diagrams'
  // Individual Components (Team 3161, CC BY 4.0), and the Luma P1 and P2 drawn in their style from
  // Luma's public drawings. [file, width, height]: the size is the file's viewBox (a few say width="100%").
  const PICS = {
    "SPARK MAX": ["spark-max.svg", 264.82, 135.78], "SPARK Flex": ["spark-flex-on-neo-vortex.svg", 282.99, 180.32],
    "NEO V1.1": ["neo-1.1.svg", 650, 1008], "NEO 2.0": ["neo-2.0.svg", 711, 983], "NEO 550": ["neo-550.svg", 415, 663],
    "roboRIO": ["roborio-2.svg", 504, 496.51], "SystemCore": ["systemcore.svg", 1601, 845],
    "REV PDH": ["pdh.svg", 463.36, 920.75], "Luma P1": ["luma-p1.svg", 274.36, 167.96],
    "Luma P2": ["luma-p2.svg", 274.36, 167.96],
  };
  const PIC_ALT = { "SPARK Flex": "A SPARK Flex docked on a NEO Vortex", "roboRIO": "A roboRIO 2.0" };
  const PIC_CREDIT = `Drawings: <a href="https://github.com/stefacep/FRC-Control-System-Diagrams" target="_blank" rel="noopener">FRC Control System Diagrams</a>
    (Team 3161), <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC BY 4.0</a>.`;
  /** A part's own drawing, by its name ("SPARK MAX", "NEO 550", "Luma P2"...): {src, alt, w, h}, or null. */
  function pic(label) {
    const p = PICS[label];
    return p ? { src: "img/parts/" + p[0], alt: PIC_ALT[label] || "A " + label, w: p[1], h: p[2] } : null;
  }
  /** The controller a model name is, as PICS names it. */
  function kindLabel(model) {
    return { sparkmax: "SPARK MAX", sparkflex: "SPARK Flex" }[kind(model)] || null;
  }

  // The top of the PDH from the big drawing (its own drawing is tall, too thin in a schematic box):
  // drawn once onto a canvas, then reused as a bitmap.
  const THUMB = { pdh_top: [1612, 102, 458, 300] };
  const thumbs = {}, pending = {};
  let sheet = null;

  function thumbCached(part) { return thumbs[part] || null; }

  // The whole drawing on one canvas, once: Chrome won't cut a source rectangle out of an SVG
  // image reliably (only the top-left part came out), but it will out of a bitmap.
  async function drawSheet() {
    if (!sheet) {
      sheet = (async () => {
        await loadArt().catch(() => null);  // the one copy of the file, once it is here
        const img = new Image();
        img.src = artUrl || SRC;
        await img.decode();
        const c = document.createElement("canvas");
        c.width = 2592; c.height = 1728;
        c.getContext("2d").drawImage(img, 0, 0, 2592, 1728);
        return c;
      })();
      sheet.catch(() => { sheet = null; });
    }
    return sheet;
  }

  function thumb(part, px = 120) {
    if (thumbs[part] || pending[part] || !THUMB[part]) return pending[part] || Promise.resolve(thumbs[part] || null);
    pending[part] = (async () => {
      const big = await drawSheet(), [x, y, w, h] = THUMB[part];
      const c = document.createElement("canvas");
      c.width = px * 2; c.height = Math.round(px * 2 * h / w);
      c.getContext("2d").drawImage(big, x, y, w, h, 0, 0, c.width, c.height);
      thumbs[part] = c.toDataURL("image/png");
      return thumbs[part];
    })().catch(() => { delete pending[part]; return null; });
    return pending[part];
  }

  /** A device's parts: its controller drawing and, when known, its PDH port. */
  function deviceFocus(name, model, port, state, extra) {
    const out = [];
    const kd = kind(model);
    const kn = kd === "sparkflex" ? "SPARK Flex" : "SPARK MAX";
    if (kd) out.push({ part: kd, state, name, group: kn, label: `${name}: a ${kn}${extra ? " · " + extra : ""}` });
    if (Number.isInteger(port)) out.push({ part: "pdh_" + port, state, name, label: `PDH ${port}: ${name}` });
    return out;
  }

  return { render, kind, kindLabel, deviceFocus, thumb, thumbCached, pic, PIC_CREDIT, PARTS: P, VIEWS };
})();
