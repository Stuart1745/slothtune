// Systems tab, "Shape and limits" (decisions 409, 410, 413): a pivot or elevator drawn from the
// robot's side, the volts that hold it still across its travel, and what the keep-out zones allow.
// The server does the math (mechshape.py) on the numbers typed here, saved or not; this draws its
// answer. Lengths are typed in inches, weights in pounds and angles in degrees, and kept in meters,
// kilograms and the mechanism's own readings. Nothing here moves the robot.
"use strict";

const MechShape = (() => {
  const IN = U.IN_PER_M, LB = U.LB_PER_KG, DEG = U.DEG_PER_RAD;
  const fin = v => v != null && v !== "" && Number.isFinite(+v);
  const n3 = v => !fin(v) ? "–" : String(+(+v).toPrecision(3));
  const box = (v, k = 1) => !fin(v) ? "" : String(+(+v * k).toFixed(2));        // a number as its input shows it
  const clone = o => o == null ? o : JSON.parse(JSON.stringify(o));
  // A tip's key on its way to a helper that writes the attribute: the tips test finds the keys by this name.
  const tip = key => key;
  const TYPE = { arm: "A simple arm", fourbar: "A four-bar", lift: "A lift" };
  const LINKS = [["crank", "the crank"], ["coupler", "the coupler"], ["rocker", "the rocker"]];
  // ``drafts``: every mechanism's shape typed and not saved yet, by name, so an arm can be planned on a
  // lift before either is saved and nothing typed is lost by looking at another mechanism. ``zones``:
  // the robot's frame and keep-outs as typed. ``st``: the mechanism on screen.
  let drafts = {}, zones = null, st = null, timer = null, seq = 0, host = null, ctx = null, watch = null;
  const dirty = () => Object.keys(drafts).length > 0 || !!(zones && zones.dirty);
  const savedShape = name => ((((ctx.data && ctx.data.systems) || []).find(o => o.name === name) || {}).settings || {}).shape || null;
  const shapeOf = name => drafts[name] || savedShape(name);

  // ---------------------------------------------------------------- the numbers
  function walk(o, path, make) {
    let at = o;
    for (let i = 0; i < path.length - 1 && at != null; i++) {
      if (at[path[i]] == null && make) at[path[i]] = /^\d+$/.test(path[i + 1]) ? [] : {};
      at = at[path[i]];
    }
    return at;
  }
  const rootOf = path => path[0] === "frame" ? zones.frame : path[0] === "keepouts" ? zones.keepouts : st.shape;
  const inner = path => path[0] === "frame" || path[0] === "keepouts" ? path.slice(1) : path;
  function get(key) {
    const path = key.split("."), p = inner(path), at = walk(rootOf(path), p, false);
    return at == null ? undefined : at[p[p.length - 1]];
  }
  function set(key, value) {
    const path = key.split("."), p = inner(path), at = walk(rootOf(path), p, true);
    if (at == null) return;
    if (value === undefined) delete at[p[p.length - 1]]; else at[p[p.length - 1]] = value;
  }
  const units = name => ((st.rep && st.rep.view.units) || {})[name] || (name === st.name ? ctx.s.units : "") || "";
  const shownIn = name => U.sys(units(name));
  const riders = () => ((ctx.data && ctx.data.systems) || []).map(o => o.name).filter(n => {
    const sh = shapeOf(n);
    return n !== st.name && sh && sh.type && sh.type !== "fourbar" && sh.on !== st.name;
  });
  const carrier = () => shapeOf((st.shape || {}).on);
  // Any change to the shape on screen makes it a draft.
  const touched = zone => { if (zone) zones.dirty = true; else if (st.shape) drafts[st.name] = st.shape; };

  function starter(type) {
    if (ctx.s.planned) {
      // One that isn't in the code yet is whatever its shape says: a lift reads in meters, an arm in degrees.
      Object.assign(ctx.s, type === "lift" ? { kind: "ELEVATOR", units: "m", scale: 1 } : { kind: "PIVOT", units: "deg", scale: DEG });
      ctx.hooks.setup();
    }
    const ph = ctx.s.physics || {}, was = st.shape || {};
    const at = was.pivot_m || was.base_m;
    if (type === "arm") return { type, pivot_m: at || [0, 0.5], length_m: ph.arm_length_m || 0.5, level_at: 0, sign: 1, units: ctx.s.units };
    if (type === "fourbar") return { type, pivot_m: at || [0, 0.4], crank_m: 0.3, coupler_m: 0.15, rocker_m: 0.3, ground_m: [0, 0.15],
      branch: -1, level_at: 0, sign: 1, units: ctx.s.units };
    return { type, base_m: at || [0, 0.15], rigging: ph.cascade ? "cascade" : "continuous", bottom_at: fin(ctx.s.min) ? ctx.s.min : 0, units: ctx.s.units,
      stages: [{ name: "carriage", travel_m: ph.travel_m || 1.0, mass_kg: 0 }] };
  }

  // ---------------------------------------------------------------- the form
  const num = (key, label, tip, k = 1, cls = "in-6", blank = "") =>
    `<label data-tip="${tip}">${label} <input class="${cls}" type="number" step="any" data-sh="${key}" data-k="${k}" data-blank="${blank}" value="${box(get(key), k)}"></label>`;
  const pick = (key, label, tip, options, kind = "str") =>
    `<label data-tip="${tip}">${label} <select data-sh="${key}" data-kind="${kind}">${options.map(([v, l]) =>
      `<option value="${esc(v)}" ${String(get(key) ?? "") === String(v) ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>`;
  const rows = (key, cols, add) => `<div class="shp-rows">${(get(key) || []).map((_, i) => `<div class="row">${cols(`${key}.${i}`)}
      <button class="btn small" data-del="${key}.${i}" data-tip="sys.shape-del">Remove</button></div>`).join("")}
    <button class="btn small" data-add="${key}" data-tip="sys.shape-add">${add}</button></div>`;

  function formHtml() {
    const sh = st.shape, own = shownIn(st.name), on = sh.on || "", rides = riders();
    const where = on ? "" : sh.type === "lift"
      ? num("base_m.0", "Its bottom: forward in", tip("sys.shape-at"), IN) + num("base_m.1", "up in", tip("sys.shape-up"), IN)
      : num("pivot_m.0", "Its pivot: forward in", tip("sys.shape-at"), IN) + num("pivot_m.1", "up in", tip("sys.shape-up"), IN);
    const head = `<div class="row">${pick("type", "It is", tip("sys.shape-type"), Object.entries(TYPE))}
      ${sh.type === "fourbar" ? "" : pick("on", "It rides on", tip("sys.shape-on"), [["", "the frame"]].concat(rides.map(n => [n, n])))}</div>
      <div class="row">${where}</div>`;
    const reads = `${num(sh.type === "lift" ? "bottom_at" : "level_at", sh.type === "lift" ? `Its reading at the bottom, ${esc(own.label)}` : `Its reading when level, ${esc(own.label)}`,
      sh.type === "lift" ? tip("sys.shape-bottom") : tip("sys.shape-level"), own.k)}
      ${sh.type === "lift" ? "" : pick("sign", "A larger reading", tip("sys.shape-sign"), [[1, "lifts it"], [-1, "lowers it"]], "int")}`;
    const weights = withLink => rows("masses", p => `${withLink ? pick(`${p}.link`, "On", tip("sys.shape-link"), LINKS) : ""}
      ${num(`${p}.kg`, "Weight lb", tip("sys.shape-kg"), LB)}${num(`${p}.along_m`, "this far along it, in", tip("sys.shape-along"), IN)}`, "Add a weight");
    if (sh.type === "arm") {
      return `${head}<div class="row">${num("length_m", "Length in", tip("sys.shape-length"), IN)}${reads}</div>
        ${on && (carrier() || {}).type === "arm" ? `<label class="row" data-tip="sys.shape-absolute"><input type="checkbox" data-sh="absolute" data-kind="bool" ${sh.absolute ? "checked" : ""}> Its reading is its angle to the floor, not to ${esc(on)}</label>` : ""}
        <p class="muted shp-sub">What it carries (without any, its physics' load at its arm length):</p>${weights(false)}`;
    }
    if (sh.type === "fourbar") {
      return `${head}<div class="row">${num("crank_m", "Crank in", tip("sys.shape-crank"), IN)}${num("coupler_m", "Coupler in", tip("sys.shape-coupler"), IN)}${num("rocker_m", "Rocker in", tip("sys.shape-rocker"), IN)}</div>
        <div class="row">${num("ground_m.0", "The rocker's pivot: forward of the crank's in", tip("sys.shape-ground"), IN)}${num("ground_m.1", "above it in", tip("sys.shape-ground-up"), IN)}</div>
        <div class="row">${pick("branch", "It closes", tip("sys.shape-branch"), [[-1, "one way"], [1, "the other way"]], "int")}${reads}</div>
        <p class="muted shp-sub">What it carries (without any, its physics' load in the middle of the coupler):</p>${weights(true)}`;
    }
    return `${head}<div class="row">${pick("rigging", "Rigging", tip("sys.shape-rigging"), [["cascade", "cascade: every section rises at once"], ["continuous", "continuous: one after another"]])}
        ${num("angle_rad", on ? `Its angle from ${esc(on)}, degrees` : "Its angle from level, degrees (90 is straight up)", tip("sys.shape-angle"), DEG)}</div>
      <div class="row">${reads}${num("load_kg", "Load on the carriage lb", tip("sys.shape-load"), LB)}</div>
      <p class="muted shp-sub">Its sliding sections, the lowest first; the last is the carriage:</p>
      ${rows("stages", p => `<label data-tip="sys.shape-stage">Name <input class="in-8" data-sh="${p}.name" data-kind="str" value="${esc(get(`${p}.name`) || "")}"></label>
        ${num(`${p}.travel_m`, "travel in", tip("sys.shape-travel"), IN)}${num(`${p}.mass_kg`, "weight lb", tip("sys.shape-kg"), LB)}`, "Add a section")}`;
  }

  const FRAME = [["front_m", "Front of the frame: this far ahead of the middle, in", tip("sys.frame-front")], ["back_m", "back, in", tip("sys.frame-back")],
    ["top_m", "Solid up to, in", tip("sys.frame-top")], ["bumper_m", "Bumper thickness in", tip("sys.frame-bumper")],
    ["reach_m", "May reach past the frame, in", tip("sys.frame-reach")], ["height_m", "Tallest it may be, in", tip("sys.frame-height")]];
  const zonesHtml = () => `<div class="row">${FRAME.map(([k, l, tip]) => num(`frame.${k}`, l, tip, IN)).join("")}</div>
    <p class="muted shp-sub">Your own zones to stay out of (a box each; leave a side empty for no limit that way):</p>
    ${rows("keepouts", p => `<label data-tip="sys.zone-name">Name <input class="in-8" data-sh="${p}.name" data-kind="str" value="${esc(get(`${p}.name`) || "")}"></label>
      ${num(`${p}.x.0`, "from in", tip("sys.zone-x"), IN, "in-6", "null")}${num(`${p}.x.1`, "to in, forward", tip("sys.zone-x"), IN, "in-6", "null")}
      ${num(`${p}.z.0`, "from in", tip("sys.zone-z"), IN, "in-6", "null")}${num(`${p}.z.1`, "to in, up", tip("sys.zone-z"), IN, "in-6", "null")}`, "Add a zone")}`;

  function wireForm(el) {
    el.onchange = e => {
      const i = e.target.closest("[data-sh]");
      if (!i) return;
      const key = i.dataset.sh, kind = i.dataset.kind;
      const zone = /^(frame|keepouts)\./.test(key);
      if (key === "type") { st.shape = starter(i.value); st.readings = {}; touched(); redo(); return; }
      if (kind === "bool") set(key, i.checked || undefined);
      else if (kind === "str") set(key, i.value === "" && key === "on" ? undefined : i.value);
      else if (kind === "int") set(key, +i.value);
      else set(key, i.value === "" ? (i.dataset.blank === "null" ? null : undefined) : +(+i.value / (+i.dataset.k || 1)).toPrecision(6));
      touched(zone);
      // Who it rides on changes which numbers it has: the form is drawn again.
      if (key === "on") { st.readings = {}; redo(); } else { mark(); ask(); }
    };
    el.onclick = e => {
      const add = e.target.closest("[data-add]"), del = e.target.closest("[data-del]");
      if (!add && !del) return;
      if (add) {
        const key = add.dataset.add, list = get(key) || [];
        // A lift's last section is its carriage, so a new one goes in under it.
        if (key === "stages") list.splice(Math.max(0, list.length - 1), 0, { name: `section ${list.length}`, travel_m: 0.5, mass_kg: 0 });
        else list.push(key === "keepouts" ? { name: `zone ${list.length + 1}`, kind: "box", x: [null, null], z: [null, null] }
          : st.shape.type === "fourbar" ? { link: "coupler", kg: 1, along_m: 0 } : { kg: 1, along_m: st.shape.length_m || 0 });
        if (key === "keepouts") zones.keepouts = list; else set(key, list);
      } else {
        const path = del.dataset.del.split("."), i = +path.pop();
        (get(path.join(".")) || []).splice(i, 1);
      }
      touched((add || del).closest("#shp-zones"));
      redo();
    };
  }

  // ---------------------------------------------------------------- the drawing
  function drawing(v, W) {
    const b = v.bounds, m = 14, x0 = b.x[0], x1 = b.x[1], z0 = Math.min(b.z[0], -0.06), z1 = b.z[1];
    const H = Math.round(Math.max(170, Math.min(300, W * (z1 - z0) / Math.max(0.2, x1 - x0))));
    const k = Math.min((W - 2 * m) / (x1 - x0), (H - 2 * m) / (z1 - z0));
    const ox = (W - k * (x1 - x0)) / 2, oz = (H - k * (z1 - z0)) / 2;
    const X = x => +(ox + (x - x0) * k).toFixed(1), Y = z => +(H - oz - (z - z0) * k).toFixed(1);
    const hitZone = new Set((v.hits || []).map(h => h.zone)), hitPart = new Set((v.hits || []).map(h => h.part));
    const zone = z => {
      const cls = `shp-zone${hitZone.has(z.name) ? " hit" : ""}`;
      if (z.kind !== "box") {
        const p = z.points || [];
        return p.length ? `<polygon class="${cls}" points="${p.map(q => `${X(q[0])},${Y(q[1])}`).join(" ")}"></polygon>
          <text class="shp-zl" x="${X(p[0][0]) + 4}" y="${Y(p[0][1]) - 4}">${esc(z.name)}</text>` : "";
      }
      const px = Math.max(0, z.x[0] == null ? 0 : X(z.x[0])), qx = Math.min(W, z.x[1] == null ? W : X(z.x[1]));
      const py = Math.max(0, z.z[1] == null ? 0 : Y(z.z[1])), qy = Math.min(H, z.z[0] == null ? H : Y(z.z[0]));
      if (qx - px <= 0 || qy - py <= 0) return "";
      return `<rect class="${cls}" x="${px}" y="${py}" width="${+(qx - px).toFixed(1)}" height="${+(qy - py).toFixed(1)}"></rect>
        ${qy - py >= 16 && qx - px >= 40 ? `<text class="shp-zl" x="${px + 4}" y="${py + 13}">${esc(z.name)}</text>` : ""}`;
    };
    const parts = v.parts || [];
    return `<svg class="shp-svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(ctx.s.name)} from the robot's side, its front to the right">
      ${(v.zones || []).map(zone).join("")}
      <line class="shp-floor" x1="0" y1="${Y(0)}" x2="${W}" y2="${Y(0)}"></line>
      ${parts.map(p => `<line class="shp-part${hitPart.has(p.name) ? " hit" : ""}${p.name === ctx.s.name ? " mine" : ""}" x1="${X(p.a[0])}" y1="${Y(p.a[1])}" x2="${X(p.b[0])}" y2="${Y(p.b[1])}" stroke-width="${Math.max(4, +(2 * (p.r || 0) * k).toFixed(1))}"></line>`).join("")}
      ${parts.map(p => `<circle class="shp-joint" cx="${X(p.a[0])}" cy="${Y(p.a[1])}" r="4"></circle>`).join("")}
      ${(v.masses || []).map(q => `<circle class="shp-mass" cx="${X(q[0])}" cy="${Y(q[1])}" r="${Math.max(3, Math.min(10, +(2 + 2.2 * Math.sqrt(q[2] || 0)).toFixed(1)))}"></circle>`).join("")}
      ${v.parts ? "" : `<text class="shp-zl" x="${W / 2}" y="${H / 2}" text-anchor="middle">It can't take this pose.</text>`}
      <text class="shp-zl" x="${W - 6}" y="${H - 6}" text-anchor="end">front →</text></svg>`;
  }

  function poseHtml(rep) {
    const v = rep.view;
    return rep.names.map(n => {
      const sp = v.spans[n], u = U.sys(v.units[n]);
      return `<label data-tip="sys.shape-pose"><span>${esc(n)}</span>
        <input type="range" data-pose="${esc(n)}" min="${sp.from}" max="${sp.to}" step="${(sp.to - sp.from) / 200}" value="${v.readings[n]}">
        <span class="mono" data-pose-v="${esc(n)}">${n3(v.readings[n] * u.k)} ${esc(u.label)}</span></label>`;
    }).join("") + (Object.keys(rep.live || {}).length === rep.names.length
      ? `<button class="btn small" id="shp-live" data-tip="sys.shape-live">Where it is now</button>` : "");
  }

  function clearWords(v) {
    if (!v.parts) return `<span class="warn-ink">The links can't close at this reading: it is outside what the linkage can do.</span>`;
    const h = (v.hits || [])[0];
    if (h) return `<span class="bad-ink"><b>${esc(h.part || "It")} is in “${esc(h.zone)}”</b> by ${U.length(h.depth)} at this pose.</span>`;
    const c = v.clearance;
    return c ? `Clear: the nearest zone is “${esc(c.zone)}”, ${U.length(c.m)} from ${esc(c.part)}.` : `<span class="muted">No keep-out zones yet.</span>`;
  }

  // ---------------------------------------------------------------- holding volts
  function holdPlot(cv, rep) {
    const c = rep.curve, u = shownIn(st.name), now = rep.view.readings[st.name];
    // Decision 411: what a measuring run found, beside the shape's line (volts only: a shape without
    // its motor and gearing is drawn in newtons, which the run's volts can't sit beside).
    const m = rep.measured && rep.measured.ok && c.unit === "V" ? rep.measured : null;
    const ys = c.points.map(p => p[1]).concat(((c.plain || {}).points || []).map(p => p[1]), m ? m.points.map(p => p[1]) : []);
    const lo = Math.min(0, ...ys), hi = Math.max(0, ...ys);
    Plot.draw(cv, { xlabel: `${st.name}, ${u.label}`, ylabel: c.unit === "V" ? "V" : c.unit === "N" ? "N" : "N·m",
      empty: "The volts that hold it still across its travel show here", series: !c.points.length ? [] : [
        { x: [now * u.k, now * u.k], y: [lo, hi], color: "--muted", width: 1, dash: [2, 3], label: "now" },
        { x: ((c.plain || {}).points || []).map(p => p[0] * u.k), y: ((c.plain || {}).points || []).map(p => p[1]), color: "--sp", dash: [6, 4], width: 1.6,
          label: (c.plain || {}).gain === "kG" ? "one kG" : "one kCos", learn: "kG" },
        { x: c.points.map(p => p[0] * u.k), y: c.points.map(p => p[1]), color: "--s0", width: 2, label: "holds it", learn: "hold_band" }]
        .concat(m ? [{ x: m.points.map(p => p[0] * u.k), y: m.points.map(p => p[1]), color: "--s1", points: true, label: "measured", learn: "system_id" }] : []) });
  }

  // ---------------------------------------------------------------- measured on the robot (decision 411)
  // Whether the drawing has the other mechanisms where the measuring run had them: the shape's line
  // and the measured points are only the same question when it does.
  function elsewhere(rep) {
    const o = (rep.measured || {}).others || {};
    return rep.names.filter(n => n !== st.name && fin(o[n])).filter(n => {
      const sp = rep.view.spans[n];
      return Math.abs(o[n] - rep.view.readings[n]) > 0.02 * Math.abs(sp.to - sp.from);
    });
  }

  function measuredHtml(rep) {
    const m = rep.measured, s = ctx.s, u = shownIn(st.name), out = [];
    const place = r => `${n3(r * u.k)} ${esc(u.label)}`;
    // Volts to the hundredth: finer than that is not something a measuring run knows.
    const vv = x => String(+(+x).toFixed(2)), within = x => vv(Math.max(Math.abs(+x), 0.01));
    if (!m || !m.ok) {
      return s.planned ? "" : `<p class="muted" data-tip="sys.shape-measured">Optional: after a measuring run of ${esc(s.name)} on the robot (Test it, Measure it), what it really takes to hold shows here beside the shape${m && m.why ? `. The newest run has none: ${esc(m.why)}` : "."}</p>`;
    }
    const f = m.fit, when = m.when ? ` ${esc(m.when)}` : "";
    const stood = Object.entries(m.others || {}).filter(([n]) => rep.names.includes(n) && n !== st.name)
      .map(([n, r]) => `${esc(n)} at ${n3(r * U.sys(units(n)).k)} ${esc(U.sys(units(n)).label)}`).join(", ");
    let say;
    if ((m.unplaced || []).length) {
      say = `<span class="warn-ink">that run didn't record where ${esc(m.unplaced.join(" and "))} stood, which changes what ${esc(s.name)} holds up. Measure it again to compare it with the shape and to save it.</span>`;
    } else if (!f) {
      say = rep.curve.unit === "V" ? "there is too little of it to compare with the shape."
        : "the shape has no motor and gearing yet, so it has no volts to compare. The measured volts can still be saved as its table.";
    } else if (f.verdict === "match") {
      say = `it holds within <b>${within(f.miss)} V</b> of what the shape says everywhere it swept. The shape is right.`;
    } else if (f.verdict === "scale") {
      say = `it takes <b>${n3(f.scale)} times</b> the volts the shape says, the same all the way (within ${within(f.scaled_miss)} V once scaled): ${f.scale > 1
        ? "more weight or a longer reach than typed, or less gearing" : "less weight or a shorter reach than typed, more gearing, or a spring helping"}.`;
    } else if (f.verdict === "offset") {
      say = `it takes <b>${vv(Math.abs(f.offset))} V ${f.offset > 0 ? "more" : "less"}</b> than the shape says, the same all the way (within ${within(f.offset_miss)} V of it then): ${f.offset > 0
        ? (rep.lift ? "more weight riding the whole way than typed (the carriage, what it carries)" : "a steady pull the shape doesn't have (a spring, a cable)")
        : (rep.lift ? "less weight riding the whole way than typed, or a constant-force spring helping" : "a steady help the shape doesn't have (a gas spring, a constant-force spring)")}.`;
    } else if (f.verdict === "far") {
      say = `<span class="warn-ink">it takes <b>${n3(f.scale)} times</b> the volts the shape says. That is not a small correction: check its motor and gearing (1. Its physics) and its weights before trusting either.</span>`;
    } else {
      say = `the shape misses by up to <b>${vv(f.miss)} V</b> (at ${place(f.miss_at)}), and no one factor fixes it: something holds or pulls it that the shape doesn't have (a spring, a cable, a weight left out)${rep.lift ? "" : ", or its level reading is off"}.`;
    }
    out.push(`<p data-tip="sys.shape-measured"><b>Measured on the robot${when}</b>${stood ? ` (with ${stood})` : ""}: ${say}</p>`);
    const off = elsewhere(rep);
    if (off.length) out.push(`<p class="muted">The drawing has ${esc(off.join(" and "))} somewhere else, so its line is for another pose than the dots. <button class="btn small" id="shp-there" data-tip="sys.shape-measured-there">Put ${off.length > 1 ? "them" : "it"} where the run had ${off.length > 1 ? "them" : "it"}</button></p>`);
    (m.spots || []).forEach(d => out.push(`<p class="warn-ink">Moving costs <b>${vv(d.extra)} V more</b> between ${n3(d.from * u.k)} and ${place(d.to)} than elsewhere: something rubs or binds there (a bearing block, a cable, a bent tube).</p>`));
    const st2 = m.steps;
    if (st2) {
      st2.pairs.forEach(p => out.push(p.found == null
        ? `<p class="warn-ink">No step in the volts where the rigging hands the load over, at ${place(p.predicted)}: check the sections' travel and weights.</p>`
        : `<p>The load is handed over at ${place(p.found)}, where the rigging says (${place(p.predicted)}).</p>`));
      st2.extra.forEach(x => out.push(`<p class="warn-ink">A step of ${vv(Math.abs(x.to - x.from))} V at ${place(x.at)} that the sections typed don't explain: a section's travel or weight is off, or a spring lets go there.</p>`));
    }
    if (m.noise_v != null) {
      out.push(m.noise_v > 0.1 ? `<p class="warn-ink">Its slow sweeps and its fast ones disagree by ${vv(m.noise_v)} V: it didn't answer the same way twice (slack, a slipping belt), so read the dots with care.</p>`
        : `<p class="muted">Its slow sweeps and its fast ones agree within ${within(m.noise_v)} V. Moving at the slow speed cost ${vv(m.moving_v)} V (friction and back-EMF).</p>`);
    }
    const kept = rep.saved_table === "measured";
    const newer = kept && m.when && rep.saved_measured && m.when !== rep.saved_measured;
    out.push(`<p class="row">${kept ? `<span>The robot's table is the one measured${rep.saved_measured ? ` ${esc(rep.saved_measured)}` : ""}.</span>` : ""}
      ${m.table && (!kept || newer) ? `<button class="btn small" id="shp-msave" data-tip="sys.shape-measured-save">${newer ? "Save this newer measurement" : "Save the measured table"}…</button>` : ""}
      ${kept ? `<button class="btn small" id="shp-mback" data-tip="sys.shape-measured-back">Go back to the shape's table…</button>` : ""}</p>`);
    return out.join("");
  }

  // The measured table is saved on its own: it is evidence, not something worked out from the numbers typed.
  async function saveMeasured() {
    const m = st.rep && st.rep.measured;
    if (!m || !m.table) return;
    if (await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["systems", st.name, "gravity"], value: m.table }, `${st.name}: its holding volts as measured`)) {
      App.toast("Saved. The robot loads it the next time its code is deployed.", 7000);
      ctx.hooks.reload();
    }
  }

  // Decision 456: whether the robot's code is using a saved table. It reads slothtune.json once, when it
  // starts, so a table saved since then is in the file and not yet on the robot.
  function loadedWords(rep, of, kind) {
    const t = ((rep.robot_tables || {})[of] || {})[kind];
    if (!t) return "";
    const what = kind === "hold" ? "holding table" : "limits table";
    const why = "The robot reads the file once, when its code starts";
    if (t.state === "loaded") return `<p><span class="ok-t">The robot has loaded the saved ${what}</span>${kind === "hold" && t.points ? ` (${t.points} points)` : ""}.</p>`;
    if (t.state === "old") return `<p class="warn-ink">The robot is still using an earlier ${what}, not the one saved now. ${why}: deploy the robot code to load this one.</p>`;
    if (t.state === "none") return `<p class="warn-ink">The robot has not loaded the saved ${what}. ${why}: deploy the robot code.</p>`;
    return `<p class="warn-ink">The robot is using a ${what} that is no longer saved. ${why}: deploy the robot code to drop it.</p>`;
  }

  function holdWords(rep) {
    const c = rep.curve, p = c.plain, u = shownIn(st.name), t = rep.table, out = [];
    if (!p) return `<p class="warn-ink">No pose it can take in this travel.</p>`;
    if (c.points.every(q => Math.abs(q[1]) < 1e-9)) return `<p class="muted">Nothing weighs on it yet: give it its physics (on the left) or add a weight above, and what holds it up shows here.</p>`;
    const what = c.unit === "V" ? "V" : c.unit === "N" ? "N along its travel" : "N·m at its pivot";
    const un = c.unit === "V" ? "V" : c.unit === "N" ? "N" : "N·m";
    if (c.unit !== "V") out.push(`<p class="muted">No motor and gearing yet (1. Its physics, on the left): shown in ${what}, not volts.</p>`);
    const others = Object.keys(c.others || {});
    if (p.ok === false) {
      out.push(`<p>One ${p.gain} (${n3(p.value)} ${un}) misses by up to <b>${n3(p.miss)} ${un}</b>${p.gain === "kG" ? ": the rigging hands the load over part way up"
        : others.length ? `: where ${esc(others.join(" and "))} ${others.length > 1 ? "are" : "is"} changes what it holds up` : ": the linkage changes its leverage as it moves"}. The table below follows it.</p>`);
    } else {
      out.push(`<p>One <b>${p.gain} of ${n3(p.value)} ${c.unit === "V" ? "V" : what}</b> follows this ${p.miss < 0.005 ? "" : `within ${n3(p.miss)} ${un} `}everywhere${p.ok ? ": that one number is enough" : ""}.</p>`);
    }
    if ((c.steps || []).length > 1) {
      out.push(`<ul class="shp-steps">${c.steps.map(s => `<li>${n3(s.from * u.k)} to ${n3(s.to * u.k)} ${esc(u.label)}: ${esc(s.moving.join(" and "))} moving, <b>${n3(s.value)} ${un}</b></li>`).join("")}</ul>`);
    }
    if (t) {
      out.push(`<p class="muted">Saved with the shape as a table${rep.saved_table === "measured" ? " (the one measured on the robot is kept: this prediction doesn't replace it)" : ""}. The robot code asks it:
        <span class="mono">${t.with ? `gravityVolts(reading, ${esc(t.with)} reading)` : "gravityVolts(reading)"}</span>.${t.also ? ` It was worked out with ${Object.entries(t.also).map(([n, r]) => `${esc(n)} at ${n3(r * U.sys(units(n)).k)} ${esc(U.sys(units(n)).label)}`).join(", ")}, which changes it too.` : ""}</p>`);
    }
    out.push(loadedWords(rep, rep.name, "hold"));
    return out.join("");
  }

  // ---------------------------------------------------------------- limits
  const ends = (lo, hi) => {
    const say = b => b === "unreachable" ? "where the linkage stops" : `“${esc(b)}”`;
    return lo && hi ? `stopped by ${say(lo)} below and ${say(hi)} above` : lo ? `stopped by ${say(lo)} below` : hi ? `stopped by ${say(hi)} above` : "nothing stops it either way";
  };
  function limitsHtml(rep) {
    const L = rep.limits, s = ctx.s, u = shownIn(st.name);
    if (L.none) return `<p class="muted">No keep-out zones yet. Type the frame's size above and the usual ones are made: the floor, the frame itself, and how far out and how high anything may go.</p>`;
    const blocked = (L.home_blocked || [])[0];
    const stuck = blocked ? `<p class="warn-ink">Where the drawing has it now is ${blocked.zone === "unreachable" ? "a pose it can't take" : `inside “${esc(blocked.zone)}”`}: move it to a pose that is clear, and the limits around that pose show here.</p>` : "";
    const use = s.planned ? `<span class="muted">Set these once its code registers it.</span>`
      : `<button class="btn small" id="shp-use" data-tip="sys.shape-use">Use these as ${L.map ? "their" : "its"} limits…</button>`;
    if (!L.map) {
      const o = L.offer;
      return stuck + (o ? `<p>Clear from <b>${n3(o.min * u.k)}</b> to <b>${n3(o.max * u.k)} ${esc(u.label)}</b>: ${ends(o.low_block, o.high_block)}. ${use}</p>` : "")
        + ((L.clear || []).length > 1 ? `<p class="muted">Every clear stretch: ${L.clear.map(c => `${n3(c.from * u.k)} to ${n3(c.to * u.k)}`).join("; ")} ${esc(u.label)}.</p>` : "");
    }
    const a = L.map.a, b = L.map.b, ua = U.sys(units(a)), ub = U.sys(units(b)), sh = L.shares || {};
    const by = Object.entries(sh.blocked_by || {}).filter(([, v]) => v > 0.005).sort((p, q) => q[1] - p[1])
      .map(([z, v]) => `${z === "unreachable" ? "can't be reached" : `“${esc(z)}”`} ${Math.round(v * 100)}%`).join(", ");
    const rowsBy = ((L.by_other || {}).rows || []), pickRows = rowsBy.length ? [rowsBy[0], rowsBy[Math.floor(rowsBy.length / 2)], rowsBy[rowsBy.length - 1]] : [];
    return `${stuck}<div class="shp-map"><canvas id="shp-map" role="img" aria-label="Which pairs of ${esc(a)} and ${esc(b)} readings are clear"></canvas>
      <div><p>${Math.round((sh.clear_share || 0) * 100)}% of the pairs are clear${by ? `; the rest: ${by}` : ""}.${L.held ? ` <span class="muted">With ${Object.entries(L.held).map(([n, r]) => `${esc(n)} held at ${n3(r * U.sys(units(n)).k)} ${esc(U.sys(units(n)).label)}`).join(", ")}: move it and look again.</span>` : ""}</p>
      ${L.box ? `<p>Safe in any combination: <b>${esc(a)} ${n3(L.box[a].min * ua.k)} to ${n3(L.box[a].max * ua.k)} ${esc(ua.label)}</b>, <b>${esc(b)} ${n3(L.box[b].min * ub.k)} to ${n3(L.box[b].max * ub.k)} ${esc(ub.label)}</b>. ${use}</p>` : ""}
      ${pickRows.length ? `<p class="muted">${esc(b)} may go further where ${esc(a)} lets it: ${pickRows.map(r => `at ${n3(r.at * ua.k)} ${esc(ua.label)}, ${n3(r.min * ub.k)} to ${n3(r.max * ub.k)}`).join("; ")} ${esc(ub.label)}.
        Saved with the shape as a table: the robot warns when ${esc(b)} is outside it, and the code can ask <span class="mono">allowed(reading, ${esc(a)} reading)</span>.</p>` : ""}
      ${loadedWords(rep, (rep.keepout || {}).of || rep.name, "limits")}</div></div>`;
  }

  function drawMap(cv, L) {
    const mp = L.map, n1 = mp.r1.length, n2 = mp.r2.length, css = getComputedStyle(document.documentElement);
    const col = v => css.getPropertyValue(v).trim(), W = Math.max(220, cv.clientWidth || 280), H = Math.round(W * 0.7), dpr = window.devicePixelRatio || 1;
    cv.width = W * dpr; cv.height = H * dpr; cv.style.height = `${H}px`;
    const g = cv.getContext("2d"), l = 16, r = 6, t = 6, bt = 18, w = (W - l - r) / n1, h = (H - t - bt) / n2;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    const ok = col("--ok-bg"), zone = col("--warn-bg"), no = col("--seg");
    for (let i = 0; i < n1; i++) for (let j = 0; j < n2; j++) {
      const s = mp.block[i][j];
      g.fillStyle = s === -1 ? ok : s === -2 ? no : zone;
      g.fillRect(l + i * w, t + (n2 - 1 - j) * h, Math.ceil(w), Math.ceil(h));
    }
    const X = v => l + (v - mp.r1[0]) / (mp.r1[n1 - 1] - mp.r1[0]) * (W - l - r), Y = v => t + (1 - (v - mp.r2[0]) / (mp.r2[n2 - 1] - mp.r2[0])) * (H - t - bt);
    if (L.box) {
      const a = L.box[mp.a], b = L.box[mp.b];
      g.strokeStyle = col("--ok"); g.lineWidth = 2;
      g.strokeRect(X(a.min), Y(b.max), X(a.max) - X(a.min), Y(b.min) - Y(b.max));
    }
    g.fillStyle = col("--ink");
    g.beginPath(); g.arc(X(L.home[mp.a]), Y(L.home[mp.b]), 4, 0, 2 * Math.PI); g.fill();
    g.font = `12px ${col("--sans") || "sans-serif"}`;
    g.textAlign = "center"; g.fillText(`${mp.a} →`, l + (W - l - r) / 2, H - 4);
    g.save(); g.translate(11, t + (H - t - bt) / 2); g.rotate(-Math.PI / 2); g.fillText(`${mp.b} →`, 0, 0); g.restore();
  }

  // ---------------------------------------------------------------- asking, showing, saving
  function ask(now) {
    clearTimeout(timer);
    if (!st || !st.shape) return;
    timer = setTimeout(async () => {
      const mine = ++seq, s = ctx.s;
      const r = await App.api("/api/systems/shape", body());
      if (mine !== seq || !host || !host.isConnected || !st) return;
      st.rep = r && r.ok ? r : null;
      st.err = r && r.ok ? "" : ((r || {}).error || "The app didn't answer.");
      show();
    }, now ? 0 : 150);
  }

  // What the server works from: the file, with every shape, the frame and the zones typed here over it.
  const body = () => ({ name: st.name, kind: ctx.s.kind, units: ctx.s.units, shapes: Object.assign({}, drafts, { [st.name]: st.shape }),
    frame: zones.frame, keepouts: zones.keepouts, readings: st.readings, settings: ctx.hooks.settings() });

  // Mechanisms whose saved tables were made from numbers that have changed since (the server says).
  const behind = () => ((ctx.data && ctx.data.systems) || []).filter(o => o.stale).map(o => o.name);
  function mark() {
    const b = $("#shp-save", host), n = $("#shp-state", host), others = Object.keys(drafts).filter(k => k !== st.name), old = behind();
    if (b) b.classList.toggle("primary", dirty() || old.length > 0);
    if (n) n.textContent = dirty() ? (others.length ? `Not saved yet (${others.join(", ")} too)` : "Not saved yet")
      : old.length ? `${old.join(", ")}: the saved tables are behind the numbers. Save again` : "";
  }

  function show() {
    const rep = st.rep, err = $("#shp-err", host);
    if (err) { err.hidden = !st.err; err.textContent = st.err ? `${st.err}.`.replace(/\.\.$/, ".") : ""; }
    if (!rep) return;
    const wrap = $("#shp-svg", host);
    wrap.innerHTML = drawing(rep.view, Math.max(240, Math.round(wrap.clientWidth || 320)));
    const pose = $("#shp-pose", host), key = rep.names.join("|") + "|" + rep.names.map(n => `${rep.view.spans[n].from},${rep.view.spans[n].to}`).join("|");
    // The sliders are only built again when the mechanisms or their travel change: one being dragged stays.
    if (pose._key !== key) {
      pose._key = key;
      pose.innerHTML = poseHtml(rep);
      $$("[data-pose]", pose).forEach(i => i.oninput = () => { st.readings[i.dataset.pose] = +i.value; ask(); });
      const live = $("#shp-live", pose);
      if (live) live.onclick = () => { st.readings = Object.assign({}, st.rep.live); pose._key = ""; ask(true); };
    }
    rep.names.forEach(n => {
      const u = U.sys(rep.view.units[n]), o = $(`[data-pose-v="${CSS.escape(n)}"]`, pose);
      if (o) o.textContent = `${n3(rep.view.readings[n] * u.k)} ${u.label}`;
    });
    $("#shp-clear", host).innerHTML = clearWords(rep.view);
    $("#shp-notes", host).innerHTML = (rep.notes || []).map(n => `<p class="muted">${esc(n)}</p>`).join("");
    holdPlot($("#shp-plot", host), rep);
    $("#shp-hold", host).innerHTML = holdWords(rep);
    $("#shp-measured", host).innerHTML = measuredHtml(rep);
    const there = $("#shp-there", host), msave = $("#shp-msave", host), mback = $("#shp-mback", host);
    if (there) there.onclick = () => { elsewhere(st.rep).forEach(n => { st.readings[n] = st.rep.measured.others[n]; }); pose._key = ""; ask(true); };
    if (msave) msave.onclick = saveMeasured;
    if (mback) mback.onclick = () => save("shape");
    $("#shp-limits", host).innerHTML = limitsHtml(rep);
    const map = $("#shp-map", host);
    if (map) drawMap(map, rep.limits);
    const use = $("#shp-use", host);
    if (use) use.onclick = useLimits;
  }

  // The limits the zones allow, saved as the mechanisms' own: the robot loads them at its next start.
  async function useLimits() {
    const L = st.rep.limits, e = [];
    const put = (n, lo, hi) => { e.push({ file: "slothtune.json", path: ["systems", n, "min"], value: +lo.toPrecision(6) }, { file: "slothtune.json", path: ["systems", n, "max"], value: +hi.toPrecision(6) }); };
    const planned = n => (((ctx.data.systems || []).find(o => o.name === n)) || { planned: true }).planned;
    if (L.map) Object.entries(L.box).forEach(([n, b]) => { if (!planned(n)) put(n, b.min, b.max); });
    else put(st.name, L.offer.min, L.offer.max);
    if (!e.length) return;
    // New limits change the travel the saved tables cover: those are written with them.
    if (await App.previewAndSave({ kind: "edits", edits: e.concat(await follow(e)) }, `${L.map ? Object.keys(L.box).join(" and ") : st.name}: limits the keep-out zones allow`)) {
      App.toast("Saved. The robot loads them the next time its code is deployed.", 7000);
      ctx.hooks.reload();
    }
  }

  // The server lists what a save writes: each shape that changed, the frame and zones, and every table
  // that follows from them (one mechanism's weight changes the holding volts of what carries it).
  // ``table`` "shape": a holding table measured on the robot gives way to the shape's (the way back).
  async function save(table) {
    const btn = $("#shp-save", host);
    const r = await App.api("/api/systems/shape", Object.assign(body(), { save: true }, table === "shape" ? { table } : {}));
    if (!r || !r.ok) { App.refuse(btn, (r || {}).error || "The app didn't answer."); return; }
    if (!(r.edits || []).length) { App.toast("Nothing to save: slothtune.json already has it this way."); return; }
    const names = [...new Set(r.edits.filter(e => e.path[0] === "systems").map(e => e.path[1]))];
    if (await App.previewAndSave({ kind: "edits", edits: r.edits }, `${names.join(", ") || "The robot"}: shape and limits`)) {
      drafts = {}; zones = null; st = null;
      ctx.hooks.reload();
    }
  }

  // A save of a mechanism's settings (its physics, its limits) changes what the saved holding and limits
  // tables should say: the server lists the tables that follow, so the one save writes both.
  async function follow(edits) {
    const writing = {};
    edits.forEach(e => {
      if (e.file === "slothtune.json" && e.path.length === 3 && e.path[0] === "systems") (writing[e.path[1]] = writing[e.path[1]] || {})[e.path[2]] = e.value;
    });
    if (!Object.keys(writing).length) return [];
    try {
      const r = await App.api("/api/systems/tables", { writing });
      return r && r.ok ? r.edits || [] : [];
    } catch (err) {
      return [];
    }
  }

  function redo() {
    if (!host || !ctx) return;
    const s = ctx.s, sh = st.shape;
    const offer = s.kind === "ELEVATOR" && !s.planned ? ["lift"] : s.planned ? ["arm", "fourbar", "lift"] : ["arm", "fourbar"];
    host.innerHTML = `${ctx.hooks.head()}
      <div class="row spread"><h3 data-tip="sys.shape">Its shape, from the side</h3>
        <div class="row"><span class="small muted" id="shp-state"></span>${sh ? `<button class="btn" id="shp-save" data-tip="sys.shape-save">Save shape…</button>` : ""}</div></div>
      ${s.planned ? `<p class="small muted">${ctx.data.connected ? `The robot's code doesn't register ${esc(s.name)} (yet): it can be drawn, weighed and given limits here, and tested once the code has it.`
        : `The robot isn't connected: ${esc(s.name)} shows as slothtune.json has it.`}</p>` : ""}
      ${sh ? `<div class="shp">
          <div class="shp-draw"><div id="shp-svg"></div><div id="shp-pose" class="small shp-pose"></div><p class="small" id="shp-clear"></p></div>
          <div class="shp-form small" id="shp-form">${formHtml()}</div></div>
        <p class="small warn-ink" id="shp-err" hidden></p>
        <div id="shp-notes" class="small"></div>
        <h3 data-tip="sys.shape-hold">The volts that hold it still</h3>
        <div class="plotwrap"><canvas class="plot short" id="shp-plot" role="img" aria-label="The volts that hold ${esc(s.name)} still across its travel"></canvas></div>
        <div id="shp-hold" class="small"></div>
        <div id="shp-measured" class="small"></div>
        <h3 data-tip="sys.shape-zones">Keep-outs and limits</h3>
        <div class="shp-form small" id="shp-zones">${zonesHtml()}</div>
        <div id="shp-limits" class="small"></div>`
      : `<p class="small">Say what ${esc(s.name)} is and how big, and this draws it from the side, works out the volts that hold it still everywhere in its travel before the first run, and turns the robot's keep-out zones into limits.</p>
        <div class="row">${offer.map(t => `<button class="btn" data-start="${t}" data-tip="sys.shape-start">${TYPE[t]}</button>`).join("")}</div>`}`;
    ctx.hooks.wire(host);
    $$("[data-start]", host).forEach(b => b.onclick = () => { st.shape = starter(b.dataset.start); touched(); redo(); });
    if (!sh) return;
    wireForm($("#shp-form", host));
    wireForm($("#shp-zones", host));
    $("#shp-save", host).onclick = () => save();
    mark();
    if (watch) watch.disconnect();
    // The drawing is made at the size it shows, so its words stay readable: drawn again when that changes.
    if (window.ResizeObserver) {
      let w0 = 0;
      watch = new ResizeObserver(() => { const w = $("#shp-svg", host); if (w && st && st.rep && Math.abs(w.clientWidth - w0) > 4) { w0 = w.clientWidth; show(); } });
      watch.observe($("#shp-svg", host));
    }
    if (st.rep) show();
    ask(true);
  }

  // ``hooks``: head() the view switch's HTML, wire(box) its clicks, settings() the mechanism's unsaved
  // settings, reload() after a save.
  function paint(el, s, data, hooks) {
    host = el;
    ctx = { s, data, hooks };
    if (!zones) zones = { frame: clone(data.frame || {}), keepouts: clone(data.keepouts || []), dirty: false };
    if (!st || st.name !== s.name) st = { name: s.name, shape: drafts[s.name] || clone(savedShape(s.name)), readings: {}, rep: null, err: "" };
    redo();
  }

  return { paint, follow, forget: () => { st = null; } };
})();
