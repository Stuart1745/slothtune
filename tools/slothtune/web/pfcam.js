// Decision 387 (Stuart 12-24: "for field calibration I want it to help me calibrate the ceiling camera and
// practice field field element locations and tape"): this section is Field calibration's Practice field,
// always there. It starts with a page that says where each of the three jobs is and what comes next; the
// elements and the tape lines go by the ceiling camera or by a tape measure (no camera, no OpenCV needed).
//
// Decision 329: the practice field's ceiling camera. A USB camera on the practice field's ceiling, set up
// with no robot connected: 1 the camera (any UVC camera, its mode and image controls), 2 its lens (a
// printed ChArUco board), 3 where it hangs over the field (printed floor targets on floor marks), 4 the
// field elements (a printed marker sheet on each: "move 3 in toward the red wall, turn 2 deg"), 5 the tape lines, 6 save
// the elements' tags into the robot's field layout, and the robots' top tags. A 30 s session check says
// whether the camera moved. The live view streams from the server only while this section is open.
// Help > Settings has the switch (off by default: our practice field only) and the tolerances.
"use strict";

const PFCam = (() => {
  const IN = 0.0254;
  const STEPS = [["start", "Start"], ["camera", "1 Camera"], ["lens", "2 Lens"], ["floor", "3 Over the field"], ["elements", "4 Elements"],
    ["tape", "5 Tape lines"], ["save", "6 Save"], ["robots", "Robot tags"]];
  // The robot tags need no picture: their table takes the whole section, and the camera rests.
  const VIEW = { start: "", camera: "raw", lens: "lens", floor: "floor", elements: "field", tape: "field", save: "field", robots: "" };
  // The elements and the tape lines: by the ceiling camera, or by a tape measure (the plan in place of the picture).
  let how = "";
  try { how = localStorage.getItem("slothtune.pfcam.how") || ""; } catch (e) { /* storage blocked */ }
  const byTape = () => !!st.missing || !st.profile.field || how === "tape";
  const viewOf = s => (["elements", "tape", "save"].includes(s) && byTape()) || st.missing ? "" : VIEW[s];
  let hi = null;      // the place on the plan being measured
  let root = null, st = null, step = "start", streaming = "", busy = false, modes = null, found = null, fitR = null, solved = null;
  let keepTimer = null;
  // Stuart 12-19: show the Camera step's picture with the lens's bend taken out, once it's calibrated.
  let fixed = false;
  try { fixed = localStorage.getItem("slothtune.pfcam.fixed") === "1"; } catch (e) { /* storage blocked */ }
  try { step = localStorage.getItem("slothtune.pfcam.step") || "start"; } catch (e) { /* storage blocked */ }
  if (!STEPS.some(s => s[0] === step)) step = "start";

  const inch = (m, nd = 1) => m == null ? "–" : `${(m / IN).toFixed(nd)} in`;
  const ftin = m => { const t = m / IN, f = Math.floor(t / 12); return `${f} ft ${(t - 12 * f).toFixed(1)} in`; };
  const api = (p, b) => App.api(p, b);

  /** Is the section on screen? Only then does the camera run. */
  function isOpen() {
    const tab = $("#tab-calibrate");
    return !!(root && st && st.enabled && !st.missing && tab && tab.classList.contains("on") && !root.hidden &&
      !root.classList.contains("job-off") && !document.hidden);
  }
  function syncLive() {
    const img = $("#pf-live", root);
    const want = isOpen() ? (step === "camera" && fixed && st.profile.lens ? "fixed" : viewOf(step)) : "";
    if (!img || want === streaming) return;
    streaming = want;
    if (want) {
      img.src = `/api/pfcam/stream?view=${want}&t=${encodeURIComponent(App.token)}&n=${Date.now()}`;
    } else {
      img.removeAttribute("src");
      api("/api/pfcam/close", {});
    }
    if (!want) stopKeep();
  }

  async function load() {
    st = await api("/api/pfcam");
    if (!root) return st;
    root.hidden = !(st && st.ok !== false);
    if (st && st.enabled) paint(); else if (st && st.ok !== false) paintOff();
    syncLive();
    return st;
  }

  function mount() {
    root = $("#cal-pfcam");
    if (!root || root._pf) return;
    root._pf = true;
    load().then(() => HowTo.paint("calibrate"));
    new MutationObserver(syncLive).observe(root, { attributes: true, attributeFilter: ["class", "hidden"] });
    App.on("tab", syncLive);
    document.addEventListener("visibilitychange", syncLive);
  }

  // ---------------------------------------------------------------- the section
  const JOBS = [
    ["The ceiling camera", "A USB camera looking straight down. Three steps: pick it, calibrate its lens with a printed board, and find where it hangs over the field from printed floor targets."],
    ["The field elements", "Where each element really is, and how far to move and turn it. With the ceiling camera, or with a tape measure."],
    ["The tape", "The lines on the carpet, checked at both ends, with the ceiling camera or a tape measure."]];
  /** Not set up on this laptop yet: what it does, and one button (decision 387: never hidden). */
  function paintOff() {
    root.innerHTML = `<h2 data-tip="pf.section">Practice field</h2>
      <p>Set up the team's own practice field to match the official one. No robot needed.</p>
      <div class="pf-jobs">${JOBS.map(([t, d], i) => `<section class="pf-job"><h3><span class="pf-n">${i + 1}</span>${esc(t)}</h3><p class="small">${esc(d)}</p></section>`).join("")}</div>
      <div class="row"><button class="btn primary" id="pf-on" data-tip="pf.on">Set up our practice field</button>
        <span class="small muted">No camera yet? Jobs 2 and 3 work with a tape measure.</span></div>
      <div id="pf-on-out" role="status"></div>`;
    $("#pf-on", root).onclick = e => run(e.currentTarget, async () => {
      const r = await api("/api/pfcam/settings", { enabled: true });
      if (r.ok === false) { bad("#pf-on-out", r); return; }
      step = "start"; await load(); HowTo.paint("calibrate");
    });
  }
  function paint() {
    if (!st || !st.enabled) return;
    if (!st.model) { root.innerHTML = `<h2 data-tip="pf.section">Practice field</h2><p class="callout warn">No practice-field file for this season (tools/slothtune/fields).</p>`; return; }
    const p = st.profile;
    const check = st.check;
    root.innerHTML = `<div class="row spread pf-head">
        <h2 data-tip="pf.section">Practice field</h2>
        <div class="seg pf-steps" role="group" aria-label="Practice field steps">${STEPS.map(([id, label]) =>
          `<button type="button" data-pf-step="${id}" class="${id === step ? "on" : ""}" aria-pressed="${id === step}" data-tip="pf.step-${id}">${esc(label)}</button>`).join("")}</div>
        ${p.field ? `<button class="btn" id="pf-check" data-tip="pf.check">Session check (30 s)</button>` : ""}
      </div>
      ${check ? `<p class="callout small ${check.ok || check.passed ? "good" : "warn"}" id="pf-check-out" role="status"><b>Session check:</b> ${esc(check.words)}</p>` : `<p class="small muted" id="pf-check-out" role="status"${p.field ? "" : " hidden"}>Each session, before trusting a measurement: the 30 s check.</p>`}
      <div class="pf-body${step === "robots" ? " pf-solo" : ""}" id="pf-body">
        <figure class="pf-fig">
          <svg id="pf-plan" class="pf-plan" role="img" aria-label="Our practice field from above: its tape lines, elements and floor marks" hidden></svg>
          <img id="pf-live" class="pf-live" alt="The camera's live picture, with what this step finds drawn on it" width="1280" height="720">
          <figcaption class="small muted" id="pf-plan-cap" hidden>${esc(st.model.label || "")}, ${esc(st.alliance)} half, from above. The blue wall is on the left${st.alliance === "red" ? ", off the picture" : ""}. Pick a number to type and its place shows here.</figcaption>
          <figcaption class="small muted" id="pf-live-cap">${esc(p.name)} · ${esc(p.size)}${p.lens ? ` · lens ${p.lens.rms_px.toFixed(2)} px` : " · lens not calibrated"}${p.field ? ` · floor ±${inch(p.field.accuracy.floor_m, 2)}` : ""}.
            Nothing is recorded.</figcaption>
        </figure>
        <div class="pf-pane" id="pf-pane">${pane()}</div>
      </div>
      ${HowTo.steps({ need: "A tape measure. For the camera: it plugged into this laptop (a long, powered USB extension to the ceiling), a printer, tape, scissors. No robot.",
        steps: ["<b>Camera:</b> pick it, its mode (the resolution its lens is calibrated at) and manual exposure. The Practice camera is made-up pictures with a known answer, to try every step first.",
          "<b>Lens:</b> print the ChArUco board, tape it to something flat. Hold it where the tool says until every part of the picture is covered, tilted too, then <b>Fit</b> and save.",
          "<b>Over the field:</b> print floor targets and lay each one's crosshair on a floor mark. Say which mark each is on, then <b>Work out where the camera is</b>. Every target within 1 in, or it is flagged.",
          "<b>Elements:</b> cut each element's marker sheet on its dashed line and lay that edge against the element where the sheet says. Or measure to its tags with a tape measure. The readout says how far to move and turn it.",
          "<b>Tape lines:</b> slide a printed floor target up against each line near both ends, or measure to the tape's edge from the wall.",
          "<b>Save:</b> the elements' tags into the robot's field layout, through the usual preview. Each session after: the 30 s check."],
        good: "the lens under 0.5 px, every floor target within 1 in, and every element and tape line green.",
        learn: `<span class="small muted" data-tip="pf.learn">The lessons:</span>${Learn.chips(["overhead_camera", "apriltag_detect"])}` })}`;
    $$("[data-pf-step]", root).forEach(b => b.onclick = () => go(b.dataset.pfStep));
    if ($("#pf-check", root)) $("#pf-check", root).onclick = sessionCheck;
    wire();
    figure();
    streaming = "";
    syncLive();
  }

  function go(s) {
    step = s; hi = null;
    try { localStorage.setItem("slothtune.pfcam.step", s); } catch (e) { /* storage blocked */ }
    if (!st.missing) api("/api/pfcam/scene", { step: s === "tape" ? "elements" : s });
    $$("[data-pf-step]", root).forEach(b => { b.classList.toggle("on", b.dataset.pfStep === s); b.setAttribute("aria-pressed", String(b.dataset.pfStep === s)); });
    $("#pf-body", root).classList.toggle("pf-solo", s === "robots");
    $("#pf-pane", root).innerHTML = pane();
    $("#pf-pane", root).scrollTop = 0;
    wire();
    figure();
    stopKeep();
    syncLive();
  }

  const printUrl = q => `/api/pfcam/print?${new URLSearchParams(Object.assign({ t: App.token }, q))}`;
  const opt = (v, label, cur) => `<option value="${esc(v)}"${String(v) === String(cur) ? " selected" : ""}>${esc(label)}</option>`;

  function pane() {
    if (st.missing && ["camera", "lens", "floor"].includes(step)) {
      return `<div class="callout warn"><b>OpenCV isn't installed.</b> ${esc(st.missing)}</div>
        <p class="small">The camera steps need it. Elements and Tape lines work now, with a tape measure.</p>`;
    }
    return { start: paneStart, camera: paneCamera, lens: paneLens, floor: paneFloor, elements: paneElements, tape: paneTape, save: paneSave, robots: paneRobots }[step]();
  }

  // ---------------------------------------------------------------- Start: the three jobs, and what's next
  const elNow = () => byTape() ? (st.tape && st.tape.elements) : st.elements;
  const linesNow = () => byTape() ? (st.tape && st.tape.lines) : st.lines;
  function tally(rows, got) {
    const n = rows.length, seen = rows.filter(got), ok = seen.filter(r => r.ok).length;
    return !seen.length ? ["Not measured yet", ""] : ok === n ? [`All ${n} in place`, "good"]
      : [`${ok} of ${n} in place${seen.length < n ? `, ${n - seen.length} not measured` : ""}`, seen.length > ok ? "warn" : ""];
  }
  function paneStart() {
    const p = st.profile, cam = st.missing ? ["OpenCV isn't installed", "warn"] : p.field ? (st.check && !(st.check.ok || st.check.passed) ? ["The session check failed", "warn"] : ["Calibrated", "good"])
      : p.lens ? ["Lens done; next, over the field", ""] : ["Not calibrated yet", ""];
    const el = tally((elNow() || {}).rows || st.model.elements, r => r.found), ln = tally((linesNow() || {}).rows || st.model.lines, r => r.n);
    const at = [cam, el, ln], to = [p.field ? "camera" : p.lens ? "floor" : "camera", "elements", "tape"];
    const label = [p.field ? "Look at it" : p.lens ? "Go on: over the field" : "Start: pick the camera", "Measure the elements", st.model.lines.length ? "Check the tape" : ""];
    return `<div class="pf-grid">
      ${fieldPicks()}
      ${JOBS.map(([t, d], i) => `<section class="pf-job"><h3><span class="pf-n">${i + 1}</span>${esc(t)}<span class="chip ${at[i][1]}">${esc(at[i][0])}</span></h3>
        <p class="small">${esc(d)}</p>${label[i] ? `<div class="row"><button class="btn small${i === 0 && !p.field && !st.missing ? " primary" : ""}" data-pf-to="${to[i]}" data-tip="pf.step-${to[i]}">${esc(label[i])}</button></div>` : ""}</section>`).join("")}
      <p class="small muted">No camera yet? Do 2 and 3 with a tape measure now. ${p.source.kind === "synthetic" ? "The Practice camera (made-up pictures) runs every step with nothing plugged in." : ""}</p>
    </div>`;
  }

  /** The choice between the two ways to measure; the camera's needs steps 2 and 3 first. */
  function howSeg() {
    const cam = !st.missing && !!st.profile.field, t = byTape();
    return `<div class="seg" role="group" aria-label="Measure with">
      <button type="button" data-pf-how="camera" class="${t ? "" : "on"}" aria-pressed="${!t}" ${cam ? "" : "disabled"} data-tip="pf.how-camera">Ceiling camera</button>
      <button type="button" data-pf-how="tape" class="${t ? "on" : ""}" aria-pressed="${t}" data-tip="pf.how-tape">Tape measure</button></div>
      ${cam ? "" : `<span class="small muted">The camera can do this after steps 1 to 3.</span>`}`;
  }

  // ---------------------------------------------------------------- a tape measure's numbers
  /** Inches the way a tape measure shows them: to the nearest 1/8 ("158 3/8"). */
  function eighths(m) {
    const t = Math.round(m / IN * 8), w = Math.floor(t / 8), r = t - 8 * w;
    const f = r ? { 1: "1/8", 2: "1/4", 3: "3/8", 4: "1/2", 5: "5/8", 6: "3/4", 7: "7/8" }[r] : "";
    return f ? (w ? `${w} ${f}` : f) : String(w);
  }
  /** What a person types, in inches: 158.4, 158 3/8, 13' 2 3/8", 13 ft 2 in. "" is an empty box; NaN isn't a length. */
  function readInches(s) {
    let t = String(s).trim().toLowerCase().replace(/[\u2032\u2019]/g, "'").replace(/[\u2033\u201d]/g, '"').replace(/feet|foot|ft\.?/g, "'").replace(/inches|inch|in\.?|"/g, "").trim();
    if (!t) return "";
    let feet = 0;
    const f = /^(\d+(?:\.\d+)?)\s*'\s*(.*)$/.exec(t);
    if (f) { feet = +f[1]; t = f[2].trim(); if (!t) return feet * 12; }
    const m = /^(-?\d+(?:\.\d+)?)?(?:\s*[\s-]\s*)?(?:(\d+)\/(\d+))?$/.exec(t);
    if (!m || (m[1] === undefined && m[2] === undefined) || m[3] === "0") return NaN;
    const frac = m[2] ? +m[2] / +m[3] : 0, whole = +(m[1] || 0);
    return feet * 12 + (whole < 0 ? whole - frac : whole + frac);
  }
  const typed = v => v == null ? "" : String(+(+v).toFixed(3));
  /** One number to measure: what it should be, and a box for what it is. */
  function tapeBox(kind, id, key, label, want, value) {
    return `<label class="pf-tb"><span class="small">${label}</span><span class="pf-want mono small">${eighths(want)}</span>
      <input class="in-6" inputmode="text" autocomplete="off" data-tk="${kind}" data-ti="${esc(id)}" data-tq="${key}" value="${typed(value)}" data-tip="pf.tape-box"></label>`;
  }
  const tapeHead = `<div class="pf-tb pf-tbh small muted" aria-hidden="true"><span>Measure (inches)</span><span>Should be</span><span>It is</span></div>`;
  const railWord = r => r === "top" ? "the top guardrail" : "the bottom guardrail";
  const outCls = (r, got) => got ? (r.ok ? "good-t" : "warn-t") : "muted";
  const elWords = r => r.error ? r.error : r.found ? r.words : "Type its numbers to see how far to move it.";
  const lineWords = r => r.n ? r.words : "Type its numbers to see how far to move it.";
  function elTape() {
    const plan = st.model.tape, rows = (st.tape.elements || {}).rows || [], v = st.tape.typed.elements;
    return `<p class="small">Hang a string with a weight (or hold a level) from the center of each tag to the floor. Measure from there to the ${plan.wall} wall and to the guardrail, square to each.</p>
      ${plan.elements.map((e, i) => `<section class="pf-tel"><h3>${esc(e.name)}</h3>${tapeHead}
        ${e.tags.map(t => tapeBox("elements", t.tag, "wall", `Tag ${t.tag} to the ${plan.wall} wall`, t.wall_m, (v[t.tag] || {}).wall)
          + tapeBox("elements", t.tag, "rail", `Tag ${t.tag} to ${railWord(t.rail)}`, t.rail_m, (v[t.tag] || {}).rail)).join("")}
        <p class="small ${outCls(rows[i] || {}, (rows[i] || {}).found)}${(rows[i] || {}).error ? " warn-t" : ""}" data-tout="el:${esc(e.id)}" role="status">${esc(elWords(rows[i] || {}))}</p></section>`).join("")}`;
  }
  function linesTape() {
    const plan = st.model.tape, rows = Object.fromEntries(((st.tape.lines || {}).rows || []).map(r => [r.id, r])), v = st.tape.typed.lines;
    return `<p class="small">Measure from the ${plan.wall} wall to the tape's <b>nearer edge</b>, square to the wall, about 1 ft in from each guardrail.</p>
      ${plan.lines.map(n => { const r = rows[n.id] || {}; return `<section class="pf-tel"><h3>${esc(n.name)}</h3><p class="small muted">${esc(n.how)}</p>${tapeHead}
        ${tapeBox("lines", n.id, "bottom", "Near the bottom guardrail", n.edge_m, (v[n.id] || {}).bottom)}${tapeBox("lines", n.id, "top", "Near the top guardrail", n.edge_m, (v[n.id] || {}).top)}
        <p class="small ${outCls(r, r.n)}" data-tout="ln:${esc(n.id)}" role="status">${esc(lineWords(r))}</p></section>`; }).join("")}`;
  }
  function marksTape() {
    const M = st.tape.marks, v = st.tape.typed.marks;
    return `<details class="pf-custom" id="pf-lay" ${M.words && !M.ok ? "open" : ""}><summary class="small" data-tip="pf.lay">First time: lay the floor marks…</summary>
      <p class="small">Tape a small cross on the carpet at each mark, measured square from the wall and the guardrail, and leave them down.</p>
      <ul class="small pf-marks">${st.model.marks.filter(m => !m.custom).map(m => `<li>${esc(m.name)}</li>`).join("")}</ul>
      <p class="small">Then measure between them. These long diagonals show a mark that is out of square.</p>
      <div class="pf-tel">${tapeHead}${M.rows.map(r => tapeBox("marks", r.id, "", `${esc(r.a)} <b>to</b> ${esc(r.b)}`, r.want_m, v[r.id])).join("")}
        <p class="small ${M.words ? (M.ok ? "good-t" : "warn-t") : "muted"}" data-tout="marks" role="status">${esc(M.words || "Two distances or more.")}</p></div></details>`;
  }
  // One at a time, in the order typed: two answers crossing on the way left an older one showing.
  let sending = Promise.resolve();
  const sendTape = kind => (sending = sending.then(() => sendTapeNow(kind)).catch(() => {}));
  async function sendTapeNow(kind) {
    const got = {};
    let wrong = null;
    $$(`[data-tk="${kind}"]`, root).forEach(i => {
      const n = readInches(i.value), off = typeof n === "number" && !Number.isFinite(n);
      i.setAttribute("aria-invalid", String(off));
      if (off) { wrong = wrong || i; return; }
      if (kind === "marks") got[i.dataset.ti] = n; else (got[i.dataset.ti] = got[i.dataset.ti] || {})[i.dataset.tq] = n;
    });
    if (wrong) { App.toast(`"${wrong.value}" isn't a length: 158.4, 158 3/8 or 13' 2 3/8".`, 6000); return; }
    const r = await api("/api/pfcam/tape", { kind, got });
    if (r.ok === false) { App.toast(r.error, 6000); return; }
    st.tape = r;
    // Only the answers change: the boxes, and the one being typed in, stay as they are.
    const say = (key, words, cls) => { const o = $$("[data-tout]", root).find(x => x.dataset.tout === key); if (o) { o.textContent = words; o.className = "small " + cls; } };
    r.elements.rows.forEach(x => say("el:" + x.id, elWords(x), x.error ? "warn-t" : outCls(x, x.found)));
    r.lines.rows.forEach(x => say("ln:" + x.id, lineWords(x), outCls(x, x.n)));
    say("marks", r.marks.words || "Two distances or more.", r.marks.words ? (r.marks.ok ? "good-t" : "warn-t") : "muted");
    plan();
  }

  // ---------------------------------------------------------------- the plan: our half of the field from above
  function figure() {
    const svg = $("#pf-plan", root);
    if (!svg) return;
    const on = !viewOf(step) && step !== "robots";
    svg.toggleAttribute("hidden", !on);
    $("#pf-plan-cap", root).hidden = !on;
    $("#pf-live", root).hidden = on;
    $("#pf-live-cap", root).hidden = on;
    if (on) plan();
  }
  function plan() {
    const svg = $("#pf-plan", root);
    if (!svg || svg.hasAttribute("hidden")) return;
    const m = st.model, [x0, x1, y0, y1] = m.area, k = 100, pad = 46;
    const X = x => ((x - x0) * k + pad).toFixed(1), Y = y => ((y1 - y) * k + pad).toFixed(1);
    const w = (x1 - x0) * k + 2 * pad, h = (y1 - y0) * k + 2 * pad;
    const els = Object.fromEntries((((step === "tape" ? null : elNow()) || {}).rows || []).filter(r => r.found).map(r => [r.id, r]));
    const lns = Object.fromEntries(((linesNow() || {}).rows || []).filter(r => r.n).map(r => [r.id, r]));
    const poly = (pose, b) => { const t = pose[2] * Math.PI / 180, c = Math.cos(t), s = Math.sin(t);
      return [[b[0], b[2]], [b[1], b[2]], [b[1], b[3]], [b[0], b[3]]].map(([a, d]) => `${X(pose[0] + c * a - s * d)},${Y(pose[1] + s * a + c * d)}`).join(" "); };
    const P = m.tape, W = P.width, L = P.length, blue = m.area[0] === 0;
    let s = `<rect x="${pad}" y="${pad}" width="${(x1 - x0) * k}" height="${(y1 - y0) * k}" class="pl-floor"/>
      <rect x="${blue ? pad - 12 : w - pad}" y="${pad}" width="12" height="${(y1 - y0) * k}" class="pl-wall ${blue ? "blue" : "red"}"/>
      <text x="${w / 2}" y="${pad - 14}" class="pl-t" text-anchor="middle">top guardrail</text><text x="${w / 2}" y="${h - 12}" class="pl-t" text-anchor="middle">bottom guardrail</text>
      <text transform="translate(${blue ? 22 : w - 14} ${h / 2}) rotate(-90)" class="pl-t" text-anchor="middle">${P.wall} wall</text>`;
    m.lines.forEach(n => { const r = lns[n.id];
      s += `<line x1="${X(n.x0)}" y1="${Y(n.y0)}" x2="${X(n.x1)}" y2="${Y(n.y1)}" class="pl-line ${n.color}${hi && hi.line === n.id ? " hi" : ""}"/>`;
      if (r && !r.ok && r.ends_m) s += `<line x1="${X(n.x0 + r.ends_m[0])}" y1="${Y(n.y0)}" x2="${X(n.x1 + r.ends_m[1])}" y2="${Y(n.y1)}" class="pl-off"/>`; });
    m.elements.forEach(e => { const r = els[e.id];
      if (e.box) s += `<polygon points="${poly(e.official, e.box)}" class="pl-el ${e.alliance}"/>`;
      if (r && e.box) s += `<polygon points="${poly(r.found, e.box)}" class="${r.ok ? "pl-ok" : "pl-off"}"/>`; });
    if (step === "start" || step === "floor") m.marks.forEach(q => { s += `<path d="M${X(q.x - 0.12)} ${Y(q.y)}H${X(q.x + 0.12)}M${X(q.x)} ${Y(q.y - 0.12)}V${Y(q.y + 0.12)}" class="pl-mark"/>`; });
    if (hi) {
      const wx = P.wall === "red" ? L : 0, ry = hi.rail === "top" ? W : 0;
      if (hi.key !== "rail") s += `<line x1="${X(wx)}" y1="${Y(hi.y)}" x2="${X(hi.x)}" y2="${Y(hi.y)}" class="pl-dim"/>
        <text x="${(+X(wx) + +X(hi.x)) / 2}" y="${Y(hi.y) - 10}" class="pl-t pl-d" text-anchor="middle">${eighths(hi.wall_m)} in</text>`;
      if (hi.key === "rail") s += `<line x1="${X(hi.x)}" y1="${Y(ry)}" x2="${X(hi.x)}" y2="${Y(hi.y)}" class="pl-dim"/>
        <text x="${+X(hi.x) + 12}" y="${(+Y(ry) + +Y(hi.y)) / 2}" class="pl-t pl-d">${eighths(hi.rail_m)} in</text>`;
      s += `<circle cx="${X(hi.x)}" cy="${Y(hi.y)}" r="9" class="pl-dot"/>${hi.tag ? `<text x="${+X(hi.x) + 14}" y="${+Y(hi.y) + (hi.key === "rail" ? 28 : 26)}" class="pl-t pl-d">tag ${hi.tag}</text>` : ""}`;
    }
    svg.setAttribute("viewBox", `0 0 ${w.toFixed(0)} ${h.toFixed(0)}`);
    svg.innerHTML = s;
  }
  /** The box being typed in, shown on the plan: the point, and the distance to measure. */
  function showPlace(i) {
    const P = st.model.tape, back = v => P.wall === "red" ? P.length - v : v;
    if (i.dataset.tk === "elements") {
      const t = P.elements.flatMap(e => e.tags).find(x => String(x.tag) === i.dataset.ti);
      hi = { x: back(t.wall_m), y: t.rail === "top" ? P.width - t.rail_m : t.rail_m, wall_m: t.wall_m, rail_m: t.rail_m, rail: t.rail, key: i.dataset.tq, tag: t.tag };
    } else if (i.dataset.tk === "lines") {
      const n = P.lines.find(x => x.id === i.dataset.ti);
      hi = { x: back(n.edge_m), y: i.dataset.tq === "top" ? P.width - 0.3 : 0.3, wall_m: n.edge_m, key: "wall", line: n.id };
    } else hi = null;
    plan();
  }

  // ---------------------------------------------------------------- 1 Camera: will it cover the field?
  // Decision 352 (Stuart 12-19): before buying a camera, from its field of view and resolution, the
  // ceiling height and our field's size: what one camera sees at the robots' tag height (a pinhole
  // lens: straight down, the picture's width = 2 x height x tan(half the angle)), the height it needs,
  // how many it takes at this height, and how many pixels a robot's tag gets (20 or more to be found).
  // Fisheye lenses see more than this, stretched at the edges: the Lens step measures them.
  const COV_PRESETS = { lifecam: { label: "Microsoft LifeCam HD-3000 (68.5° diagonal, 1280 x 720)", fov: 68.5, kind: "diag", lens: "standard", w: 1280, h: 720 } };
  const COV_KEY = "slothtune.pfcam.cov";
  function coverage(o) {
    const deg = Math.PI / 180, W = +o.w, H = +o.h;
    if (!(o.fov > 0 && o.fov < 179 && W > 0 && H > 0 && o.ceil_ft > o.tag_ft && o.field_l_ft > 0 && o.field_w_ft > 0)) return null;
    // Half-angles across and up/down. A standard (rectilinear) lens spreads tan(angle) evenly over the picture,
    // a fisheye spreads the angle itself, so a diagonal view converts differently and a fisheye sees less floor.
    const fish = o.lens === "fisheye", d = o.kind === "diag" ? Math.hypot(W, H) : W, a = o.fov * deg / 2;
    let ah, av;
    if (fish) { ah = a * W / d; av = a * H / d; } else { ah = Math.atan(Math.tan(a) * W / d); av = Math.atan(Math.tan(a) * H / d); }
    if (!(ah < Math.PI / 2 && av < Math.PI / 2)) return null;
    const th = Math.tan(ah), tv = Math.tan(av);
    const hgt = o.ceil_ft - o.tag_ft;                      // from the camera down to the robots' tags
    const seeW = 2 * hgt * th, seeH = 2 * hgt * tv;        // ft, along the picture's width and height
    const L = Math.max(o.field_l_ft, o.field_w_ft), S = Math.min(o.field_l_ft, o.field_w_ft);
    // The long side of the field along the picture's long side (the better way to hang it).
    const need = Math.max(L / (2 * th), S / (2 * tv));
    const cams = Math.ceil(L / seeW) * Math.ceil(S / seeH);
    // Pixels per inch on the floor h ft below. A standard lens is even all over; a fisheye has f/h in the middle
    // and f*cos^2/h (straight out from the middle) at the farthest corner of the field it can see.
    const f = fish ? (W / 2) / ah : (W / 2) / th;
    const pxPerIn = h => {
      if (!fish) return f / (h * 12);
      const x = Math.hypot(Math.min(L, 2 * h * th) / 2, Math.min(S, 2 * h * tv) / 2), c = Math.cos(Math.atan(x / h));
      return f * c * c / (h * 12);
    };
    return { hfov: 2 * ah / deg, vfov: 2 * av / deg, seeW, seeH, covers: seeW >= L && seeH >= S, fisheye: fish,
      needFt: need + o.tag_ft, cams, tagPx: pxPerIn(hgt) * o.tag_in, tagPxAtNeed: pxPerIn(need) * o.tag_in };
  }
  function covIn() {
    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(COV_KEY) || "{}"); } catch (e) { /* storage blocked */ }
    const p = st.profile;
    return Object.assign({ preset: "", fov: 90, kind: "diag", w: p.mode.width, h: p.mode.height, ceil_ft: 12, tag_ft: 2, lens: p.lens && p.lens.model === "fisheye" ? "fisheye" : "standard",
      field_l_ft: 37, field_w_ft: 27, tag_in: 8 }, saved);
  }
  function covOut(o) {
    const r = coverage(o), f1 = v => v.toFixed(1);
    if (!r) return `<span class="small">Fill in every number: the ceiling must be higher than the robots' tags.</span>`;
    const tagOk = r.tagPx >= 20;
    return `<p class="small"><b>One camera sees</b> ${f1(r.seeW)} x ${f1(r.seeH)} ft at the robots' tags (its view: ${f1(r.hfov)}° x ${f1(r.vfov)}°).</p>
      <p class="small ${r.covers ? "ok-t" : "bad-ink"}"><b>${r.covers ? "It covers our field" : "It doesn't cover our field"}</b>${r.covers ? "." : `: it would need to hang ${f1(r.needFt)} ft up, or ${r.cams} of them at this height.`}</p>
      <p class="small ${tagOk ? "ok-t" : "bad-ink"}">A robot's ${o.tag_in} in tag is about <b>${Math.round(r.tagPx)} px</b> across${r.fisheye ? " at the far corner" : ""} at this height (it takes 20 or more to be found).</p>
      ${r.covers ? "" : `<p class="small ${r.tagPxAtNeed >= 20 ? "ok-t" : "bad-ink"}">Hung ${f1(r.needFt)} ft up to see it all, the tag would be about <b>${Math.round(r.tagPxAtNeed)} px</b>${r.tagPxAtNeed >= 20 ? "." : ": too small to find."}</p>`}`;
  }
  function covHtml() {
    const o = covIn(), tip = (key, k, label, step_ = "any", cls = "in-4") =>
      `<label class="small" data-tip="${key}">${label} <input class="${cls}" type="number" step="${step_}" data-pf-cov="${k}" value="${esc(o[k])}"></label>`;
    return `<details class="pf-covcalc"><summary class="small" data-tip="pf.cov">Will this camera cover our field?</summary>
      <div class="pf-grid">
        <label class="small" data-tip="pf.cov-preset">Camera <select data-pf-cov="preset">${opt("", "Type its numbers", o.preset)}${Object.entries(COV_PRESETS).map(([k, v]) => opt(k, v.label, o.preset)).join("")}</select></label>
        <div class="row">${tip("pf.cov-fov", "fov", "View", "any", "in-5")}<label class="small" data-tip="pf.cov-kind">degrees, <select data-pf-cov="kind">${opt("diag", "diagonal", o.kind)}${opt("horiz", "across", o.kind)}</select></label><label class="small" data-tip="pf.cov-lens">lens <select data-pf-cov="lens">${opt("standard", "standard", o.lens)}${opt("fisheye", "fisheye", o.lens)}</select></label></div>
        <div class="row pf-nowrap">${tip("pf.cov-res", "w", "Picture", "1", "in-5")}${tip("pf.cov-res", "h", "x", "1", "in-5")}<span class="small">pixels</span></div>
        <div class="row">${tip("pf.cov-ceil", "ceil_ft", "Ceiling (ft)")}${tip("pf.cov-tagh", "tag_ft", "Robot tags up (ft)")}${tip("pf.cov-tag", "tag_in", "Tag (in)")}</div>
        <div class="row">${tip("pf.cov-field", "field_l_ft", "Our field (ft)")}${tip("pf.cov-field", "field_w_ft", "by")}</div>
        <div id="pf-cov-out" role="status">${covOut(o)}</div>
      </div></details>`;
  }
  function wireCov() {
    const box = $(".pf-covcalc", root);
    if (!box) return;
    box.oninput = box.onchange = e => {
      const k = e.target && e.target.dataset && e.target.dataset.pfCov;
      if (!k) return;
      const o = covIn();
      o[k] = ["preset", "kind", "lens"].includes(k) ? e.target.value : +e.target.value;
      if (k === "preset" && COV_PRESETS[o.preset]) {
        const pr = COV_PRESETS[o.preset];
        Object.assign(o, { fov: pr.fov, kind: pr.kind, lens: pr.lens, w: pr.w, h: pr.h });
        $$("[data-pf-cov]", box).forEach(i => { if (i.dataset.pfCov in pr || ["w", "h"].includes(i.dataset.pfCov)) i.value = o[i.dataset.pfCov]; });
      } else if (k !== "preset") {
        o.preset = "";
        const sel = $('[data-pf-cov="preset"]', box); if (sel) sel.value = "";
      }
      try { localStorage.setItem(COV_KEY, JSON.stringify(o)); } catch (err) { /* storage blocked */ }
      $("#pf-cov-out", box).innerHTML = covOut(o);
    };
  }

  // ---------------------------------------------------------------- 1 Camera
  function paneCamera() {
    const p = st.profile, c = p.controls || {}, d = Object.assign({ decimate: 1, blur: 0, min_px: 16, mask: true, mask_margin_m: 0.9 }, p.detect || {});
    const ms = modes || [{ width: p.mode.width, height: p.mode.height, fps: [p.mode.fps] }];
    const modeOpts = ms.flatMap(m => (m.fps || [0]).map(f => opt(`${m.width}x${m.height}@${f}`, `${m.width} x ${m.height}${f ? `, ${f} fps` : ""}`,
      `${p.mode.width}x${p.mode.height}@${p.mode.fps}`))).join("");
    const ctl = (k, label, step_) => k in c || p.source.kind !== "usb" && (k === "exposure" || k === "gain") ?
      `<label class="small" data-tip="pf.ctl-${k}">${label} <input class="in-6" type="number" step="${step_}" data-pf-ctl="${k}" value="${esc(c[k] ?? "")}"></label>` : "";
    return `<div class="pf-grid">
      <label class="small" data-tip="pf.profile">Camera <select id="pf-profile">${st.profiles.map(x => opt(x.id, x.name, p.id)).join("")}</select></label>
      <div class="row"><button class="btn small" id="pf-find" data-tip="pf.find">Find USB cameras</button>
        <label class="small" data-tip="pf.file">or a file or folder <input class="in-12" id="pf-path" placeholder="C:\\clips\\field.mp4"></label>
        <button class="btn small" id="pf-use-file" data-tip="pf.use-file">Use it</button></div>
      <div id="pf-found" class="row"></div>
      <label class="small" data-tip="pf.name">Name <input class="in-12" id="pf-name" value="${esc(p.name)}"></label>
      <div class="row"><label class="small" data-tip="pf.mode">Video mode <select id="pf-mode">${modeOpts}</select></label>
        <button class="btn small" id="pf-modes" data-tip="pf.modes">What it offers</button></div>
      <label class="small" data-tip="pf.fixed"><input type="checkbox" id="pf-fixed" ${fixed ? "checked" : ""} ${p.lens ? "" : "disabled"}> Show the picture lens-corrected${p.lens ? "" : " (after step 2)"}</label>
      <p class="small muted">The lens is calibrated at one resolution: changing it means steps 2 and 3 again.${p.lens_sizes.length ? ` Calibrated at: ${esc(p.lens_sizes.join(", "))}.` : ""}</p>
      <h3 class="small" data-tip="pf.controls">Image</h3>
      <div class="row">${ctl("exposure", "Exposure", "any")}${ctl("gain", "Gain", "any")}${ctl("brightness", "Brightness", "any")}${ctl("wb", "White balance", "any")}${ctl("focus", "Focus", "any")}
        <button class="btn small" id="pf-light" data-tip="pf.light">Shortest exposure that sees the tags</button></div>
      <div id="pf-light-out" class="small" role="status"></div>
      <h3 class="small" data-tip="pf.detect">Finding tags</h3>
      <div class="row">
        <label class="small" data-tip="pf.decimate">Look at it smaller <select id="pf-dec">${[1, 2, 3, 4].map(v => opt(v, v === 1 ? "no" : `${v} times`, d.decimate)).join("")}</select></label>
        <label class="small" data-tip="pf.blur">Blur (px) <input class="in-4" type="number" min="0" max="3" step="0.5" id="pf-blur" value="${d.blur}"></label>
        <label class="small" data-tip="pf.minpx">Smallest tag (px) <input class="in-4" type="number" min="8" max="80" id="pf-minpx" value="${d.min_px}"></label>
        <label class="small" data-tip="pf.mask"><input type="checkbox" id="pf-mask" ${d.mask ? "checked" : ""}> Only inside the field, plus (ft) <input class="in-4" type="number" min="0" max="10" step="0.5" id="pf-margin" value="${(d.mask_margin_m / 0.3048).toFixed(1)}" data-tip="pf.margin"></label>
        <button class="btn small" id="pf-detect-save" data-tip="pf.detect-save">Use these</button></div>
      <p class="small" data-tip="pf.accuracy"><b>Accuracy:</b> ${p.lens ? `lens ${p.lens.rms_px.toFixed(2)} px (${esc(p.lens.model)})` : "lens not calibrated"}${p.field ? `; on the floor ±${inch(p.field.accuracy.floor_m, 2)}, an element's turn ±${p.field.accuracy.yaw_deg.toFixed(1)}°` : ""}.
        Two cameras, or two settings, compare by these.</p>
      ${covHtml()}
    </div>`;
  }

  // ---------------------------------------------------------------- 2 Lens
  function covGrid(cov) {
    if (!cov) return "";
    return `<div class="pf-cov" role="img" aria-label="How much of each part of the picture the board has covered">${cov.cells.flat().map(n =>
      `<span class="${n >= 15 ? "ok" : n ? "some" : ""}">${n}</span>`).join("")}</div>`;
  }
  function paneLens() {
    const p = st.profile, t = p.targets || {}, cov = st.coverage;
    const f = fitR && fitR.fit;
    return `<div class="pf-grid">
      <div class="row"><label class="small" data-tip="pf.board">Board <select id="pf-board">${Object.entries(st.boards).map(([k, b]) => opt(k, b.name, t.board)).join("")}</select></label>
        <a class="btn small" id="pf-print-board" target="_blank" rel="noopener" href="${printUrl({ kind: "board", paper: t.board || "letter" })}" data-tip="pf.print">Print it…</a>
        <label class="small" data-tip="pf.ruler">Ruler measured (mm) <input class="in-5" type="number" step="0.5" min="80" max="120" id="pf-bruler" value="${t.board_ruler_mm || 100}"></label></div>
      <p class="small muted">${esc((st.boards[t.board || "letter"] || {}).use || "")}</p>
      <div class="pf-cov-row">${covGrid(cov)}
        <div><p class="pf-next" role="status">${esc(cov ? cov.next : "")}</p>
          <p class="small muted">${st.views} view${st.views === 1 ? "" : "s"} · ${cov ? cov.tilted : 0} tilted. Every ninth of the picture needs 15 corners; four views or more tilted about 30°.</p></div></div>
      <div class="row"><button class="btn primary" id="pf-take" data-tip="pf.take">Take this view</button>
        <button class="btn" id="pf-fit" data-tip="pf.fit" ${st.views < 4 ? "disabled" : ""}>Fit</button>
        <button class="btn small" id="pf-lens-reset" data-tip="pf.lens-reset">Start over</button></div>
      <div id="pf-lens-out" role="status">${f ? lensResult(f) : p.lens ? `<p class="small">Saved: ${esc(p.lens.model)} lens, <b>${p.lens.rms_px.toFixed(2)} px</b>, from ${p.lens.views} views.</p>` : ""}</div>
    </div>`;
  }
  function lensResult(f) {
    const row = m => f[m] ? `<tr${f.pick === m ? ' class="pick"' : ""}><td>${m === "pinhole" ? "Standard (pinhole)" : "Fisheye (equidistant)"}</td><td class="mono">${f[m].rms_px.toFixed(3)} px</td><td>${f.pick === m ? "recommended" : ""}</td></tr>`
      : `<tr><td>${m}</td><td colspan="2" class="muted">didn't fit</td></tr>`;
    const good = f.pick && f[f.pick].rms_px < 0.5;
    return `<table class="t"><thead><tr><th data-tip="pf.model" data-quiet>Lens model</th><th data-tip="pf.rms" data-quiet>Error</th><th></th></tr></thead><tbody>${row("pinhole")}${row("fisheye")}</tbody></table>
      ${good ? `<p class="callout good small">Under 0.5 px: a good lens calibration.</p>` : (f.why_not || []).map(w => `<p class="callout warn small">${esc(w)}</p>`).join("")}
      ${(f.worst || []).length ? `<div class="row">${f.worst.map(([i]) => `<button class="btn small" data-pf-drop="${i + 1}" data-tip="pf.drop">Remove view ${i + 1}</button>`).join("")}</div>` : ""}
      ${f.pick ? `<div class="row"><button class="btn primary" id="pf-lens-save" data-tip="pf.lens-save">Save the ${f.pick === "pinhole" ? "standard" : "fisheye"} lens</button>
        ${["pinhole", "fisheye"].filter(m => m !== f.pick && f[m]).map(m => `<button class="btn small" data-pf-save-model="${m}" data-tip="pf.lens-save-other">Save ${m} instead</button>`).join("")}</div>` : ""}`;
  }

  // ---------------------------------------------------------------- 3 Over the field
  function fieldPicks() {
    return `<div class="row">
      <label class="small" data-tip="pf.season">Season <select id="pf-season">${st.seasons.map(s => opt(s.key, s.label, st.season)).join("")}</select></label>
      <label class="small" data-tip="pf.alliance">Setting up <select id="pf-alliance">${opt("blue", "Blue", st.alliance)}${opt("red", "Red", st.alliance)}</select></label>
      <label class="small" data-tip="pf.variant">Field <select id="pf-variant">${opt("welded", "Welded", st.variant)}${opt("andymark", "AndyMark", st.variant)}</select></label></div>
      ${st.model && !st.model.checked ? `<details class="small callout warn pf-note"><summary data-tip="pf.unchecked">Check these numbers against the game manual first</summary><p>${esc(st.model.note)}</p></details>` : ""}`;
  }
  function paneFloor() {
    const p = st.profile, t = p.targets || {}, marks = (st.model && st.model.marks) || [];
    const seen = found || (st.floor && st.floor.seen) || null;
    const sol = solved || (st.floor && st.floor.solved) || null;
    const markOpts = cur => opt("", "not on a mark", cur) + marks.map(m => opt(m.id, m.name, cur)).join("");
    return `<div class="pf-grid">
      ${fieldPicks()}
      ${marksTape()}
      <div class="row"><label class="small" data-tip="pf.floor-size">Floor targets <select id="pf-fsize">${Object.entries(st.floor_sizes).map(([k, v]) => opt(k, v.name, t.floor)).join("")}</select></label>
        <a class="btn small" target="_blank" rel="noopener" href="${printUrl({ kind: "floor", size: t.floor || "large", count: 6 })}" data-tip="pf.print">Print six…</a>
        <label class="small" data-tip="pf.ruler">Ruler (mm) <input class="in-5" type="number" step="0.5" min="80" max="120" id="pf-fruler" value="${t.floor_ruler_mm || 100}"></label></div>
      <div class="row"><button class="btn" id="pf-detect" data-tip="pf.detect-now">Find the targets</button>
        <details class="pf-custom"><summary class="small" data-tip="pf.custom">My own marks…</summary>
          <p class="small muted">A point you measured: inches from the blue wall (x) and from the bottom guardrail (y), as the field map draws it.</p>
          <div id="pf-custom-rows">${(st.model.custom || []).map(customRow).join("") || customRow({})}</div>
          <div class="row"><button class="btn small" id="pf-custom-add" data-tip="pf.custom-add">Add one</button><button class="btn small" id="pf-custom-save" data-tip="pf.custom-save">Use these marks</button></div></details></div>
      ${seen ? `<table class="t pf-seen"><thead><tr><th data-tip="pf.target" data-quiet>Target</th><th data-tip="pf.mark" data-quiet>On the mark</th><th data-tip="pf.tagpx" data-quiet>Size</th></tr></thead><tbody>
        ${seen.map(s => `<tr><td class="mono">${s.id}</td><td><select data-pf-mark="${s.id}" data-tip="pf.mark" aria-label="Target ${s.id}: which mark it is on">${markOpts(s.mark)}</select></td><td class="mono">${Math.round(s.side_px)} px</td></tr>`).join("")}</tbody></table>
        <div class="row"><button class="btn primary" id="pf-solve" data-tip="pf.solve">Work out where the camera is</button></div>` : `<p class="small muted">Lay four or more targets (six is better) on marks spread over the field, then Find the targets.</p>`}
      <div id="pf-solve-out" role="status">${sol ? solveResult(sol) : ""}</div>
    </div>`;
  }
  function customRow(m) {
    return `<div class="row pf-crow"><input class="in-12" data-c="name" placeholder="name" value="${esc(m.name || "")}" data-tip="pf.custom-name" aria-label="Mark name">
      <label class="small" data-tip="pf.custom-x">x (in) <input class="in-5" type="number" step="0.125" data-c="x" value="${m.x != null ? (m.x / IN).toFixed(2) : ""}"></label>
      <label class="small" data-tip="pf.custom-y">y (in) <input class="in-5" type="number" step="0.125" data-c="y" value="${m.y != null ? (m.y / IN).toFixed(2) : ""}"></label></div>`;
  }
  function solveResult(s) {
    const m = s.mount, a = s.accuracy || {};
    return `<p class="small"><b>The camera:</b> ${ftin(m.height_m)} up, tilted ${m.tilt_deg.toFixed(1)}° from straight down, over ${inch(m.x, 0)} from the blue wall and ${inch(m.y, 0)} from the bottom guardrail.</p>
      ${s.truth ? `<p class="small muted">Practice camera's real answer: ${ftin(s.truth.mount.height_m)} up, tilted ${s.truth.mount.tilt_deg.toFixed(1)}°.</p>` : ""}
      <table class="t pf-res"><thead><tr><th>Target</th><th>Mark</th><th data-tip="pf.off" data-quiet>Off</th><th data-tip="pf.loo" data-quiet>Left out</th></tr></thead><tbody>
      ${s.targets.map(r => `<tr class="${r.flag ? "flag" : ""}"><td class="mono">${r.id}</td><td>${esc(r.name || r.mark)}</td><td class="mono">${inch(r.off_m, 2)}</td><td class="mono">${r.loo_m == null ? "–" : inch(r.loo_m, 2)}</td></tr>`).join("")}</tbody></table>
      <p class="small">${s.solved_ok || s.ok ? "Every target within the tolerance." : "A flagged target moved, or is on another mark than picked: check it, then work it out again."}
        Its own estimate: ±${inch(a.floor_m, 2)} on the floor (the lens ±${inch(a.lens_m, 2)} at the far corner, the fit ±${inch(a.fit_m, 2)}).</p>
      <div class="row"><button class="btn primary" id="pf-floor-save" data-tip="pf.floor-save">Save where the camera is</button></div>`;
  }

  // ---------------------------------------------------------------- 4 Elements
  function paneElements() {
    const p = st.profile, t = p.targets || {}, el = st.elements;
    if (byTape()) return `<div class="pf-grid">${fieldPicks()}<div class="row">${howSeg()}</div>${elTape()}</div>`;
    return `<div class="pf-grid">
      ${fieldPicks()}<div class="row">${howSeg()}</div>
      <div class="row"><label class="small" data-tip="pf.marker-size">Marker sheets <select id="pf-msize">${Object.entries(st.marker_sizes).map(([k, v]) => opt(k, v.name, t.marker)).join("")}</select></label>
        <a class="btn small" target="_blank" rel="noopener" href="${printUrl({ kind: "elements" })}" data-tip="pf.print">Print them…</a></div>
      <div class="row"><button class="btn primary" id="pf-measure" data-tip="pf.measure" ${p.field ? "" : "disabled"}>Measure the elements</button>
        <label class="small" data-tip="pf.keep"><input type="checkbox" id="pf-keep"> Keep measuring while I move them</label></div>
      ${p.field ? "" : `<p class="small callout warn">Steps 2 and 3 first: the camera has to know where it is.</p>`}
      <div id="pf-el-out" role="status">${el ? elRows(el) : `<p class="small muted">The live view lays the official field over the camera's picture: slide each element until it matches, then measure for the exact numbers.</p>`}</div>
    </div>`;
  }
  function elRows(el) {
    return `<table class="t pf-els"><thead><tr><th data-tip="pf.element" data-quiet>Element</th><th data-tip="pf.readout" data-quiet>What to do</th></tr></thead><tbody>
      ${el.rows.map(r => `<tr class="${r.found ? (r.ok ? "ok" : "flag") : ""}"><td>${esc(r.name)}</td><td>${r.found ? esc(r.words) : `<span class="muted">Marker ${r.markers.join(" or ")} not seen.</span>`}</td></tr>`).join("")}</tbody></table>
      <p class="small muted">Within ${inch(el.tol_m, 2)} and ${el.tol_deg.toFixed(1)}° is placed (Help &gt; Settings).</p>`;
  }

  // ---------------------------------------------------------------- 5 Tape lines
  function paneTape() {
    if (!st.model.lines.length) return `<div class="pf-grid">${fieldPicks()}<p class="small">This season's file lists no tape lines.</p></div>`;
    if (byTape()) return `<div class="pf-grid">${fieldPicks()}<div class="row">${howSeg()}</div>${linesTape()}</div>`;
    const n = 2 * st.model.lines.length, first = st.floor_ids[0] + 6, L = st.lines;
    return `<div class="pf-grid">${fieldPicks()}<div class="row">${howSeg()}</div>
      <p class="small">Slide a floor target up against the tape's edge (<b>beside</b> the tape, not on it), either side, any edge of the sheet. One near each end of every line. Use other targets than the ones on the floor marks.</p>
      <div class="row"><a class="btn small" target="_blank" rel="noopener" href="${printUrl({ kind: "floor", size: (st.profile.targets || {}).floor || "large", count: n, first })}" data-tip="pf.print">Print ${first} to ${first + n - 1}…</a>
        <button class="btn primary" id="pf-lines" data-tip="pf.lines">Check the tape lines</button></div>
      <div id="pf-ln-out" role="status">${L ? lineRows(L) : `<p class="small muted">The live view draws each official line over the picture.</p>`}</div></div>`;
  }
  function lineRows(L) {
    return `<table class="t pf-els"><thead><tr><th data-tip="pf.line" data-quiet>Line</th><th data-tip="pf.line-words" data-quiet>What to do</th></tr></thead><tbody>
      ${L.rows.map(r => `<tr class="${r.n ? (r.ok ? "ok" : "flag") : ""}"><td>${esc(r.name)}</td><td>${r.n ? esc(r.words) : `<span class="muted">No target against it.</span>`}</td></tr>`).join("")}</tbody></table>
      <p class="small muted">Within ${inch(L.tol_m, 2)} is in place (Help &gt; Settings).${L.accuracy ? ` This camera measures the floor to ±${inch(L.accuracy.floor_m, 2)}.` : ""}</p>`;
  }

  // ---------------------------------------------------------------- 6 Save
  function paneSave() {
    const el = elNow(), n = el ? el.rows.filter(r => r.found).length : 0;
    const saved = st.setup && st.setup.elements_saved;
    return `<div class="pf-grid">
      <div class="row">${howSeg()}</div>
      <p class="small">The elements found give the game tags' places on this field: each tag stays where it sits on its element. They go into the robot's field layout (<span class="mono">surveyed.json</span>) through the usual preview. No robot needs to be connected.</p>
      <p class="small">${n ? `<b>${n}</b> element${n === 1 ? "" : "s"} measured this session.` : "No element measured yet: step 4 first."}
        ${saved ? ` Last saved as the practice field's setup: ${new Date(saved.when * 1000).toLocaleString()}.` : ""}</p>
      <div class="row"><button class="btn primary" id="pf-layout" data-tip="pf.layout" ${n ? "" : "disabled"}>Save to the field layout…</button></div>
      <div id="pf-layout-out" role="status"></div>
      <p class="small muted">Then redeploy, and upload the layout to each robot camera in PhotonVision. Each session after: the 30 s check, and step 4 for anything that was moved.</p>
    </div>`;
  }

  // ---------------------------------------------------------------- Robot tags (C5)
  function robotRow(r, i) {
    return `<tr data-pf-robot="${i}"><td><input class="in-9" data-r="name" value="${esc(r.name)}" data-tip="pf.r-name" aria-label="Robot name"></td>
      <td><input class="in-5" type="number" min="${st.robot_ids[0]}" max="${st.robot_ids[1]}" data-r="tag_id" value="${r.tag_id}" data-tip="pf.r-tag" aria-label="Tag ID"></td>
      <td><input class="in-5" type="number" step="0.25" min="2" max="12" data-r="size" value="${+(r.size_m / IN).toFixed(2)}" data-tip="pf.r-size" aria-label="Tag size, inches"></td>
      <td><input class="in-5" type="number" step="0.25" min="0" max="48" data-r="height" value="${+(r.height_m / IN).toFixed(2)}" data-tip="pf.r-height" aria-label="Tag height, inches"></td>
      <td><input class="in-5" type="number" step="0.125" data-r="ox" value="${+(r.offset_m[0] / IN).toFixed(2)}" data-tip="pf.r-off" aria-label="Tag forward of center, inches"></td>
      <td><input class="in-5" type="number" step="0.125" data-r="oy" value="${+(r.offset_m[1] / IN).toFixed(2)}" data-tip="pf.r-off" aria-label="Tag left of center, inches"></td>
      <td><select data-r="kind" data-tip="pf.r-kind" aria-label="Whose robot">${opt("ours", "ours", r.kind)}${opt("guest", "guest", r.kind)}</select></td>
      <td><button class="btn small" data-pf-rdel="${i}" data-tip="pf.r-del" aria-label="Remove ${esc(r.name)}">✕</button></td></tr>`;
  }
  function paneRobots() {
    return `<div class="pf-grid">
      <p class="small">Each robot's top tag: an ID from ${st.robot_ids[0]} up (clear of the game's), its size, its height above the floor, and its offset from the robot's center, measured once with the robot square to a floor line. Tracking them is a later part.</p>
      <table class="t pf-robots"><thead><tr><th>Robot</th><th data-tip="pf.r-tag" data-quiet>Tag</th><th data-tip="pf.r-size" data-quiet>Size (in)</th><th data-tip="pf.r-height" data-quiet>Height (in)</th>
        <th data-tip="pf.r-off" data-quiet>Forward (in)</th><th data-tip="pf.r-off" data-quiet>Left (in)</th><th data-tip="pf.r-kind" data-quiet>Whose</th><th></th></tr></thead>
        <tbody>${st.robots.map(robotRow).join("")}</tbody></table>
      <div class="row"><button class="btn small" id="pf-radd" data-tip="pf.r-add">Add a robot</button>
        <button class="btn primary" id="pf-rsave" data-tip="pf.r-save">Save</button>
        <a class="btn small" target="_blank" rel="noopener" href="${printUrl({ kind: "robots" })}" data-tip="pf.print">Print the tags…</a></div>
      <div id="pf-r-out" role="status"></div>
    </div>`;
  }

  // ---------------------------------------------------------------- doing things
  async function run(btn, fn) {
    if (busy) return;
    busy = true;
    if (btn) btn.disabled = true;
    try { await fn(); } finally { busy = false; if (btn && document.contains(btn)) btn.disabled = false; }
  }
  const says = (sel, html) => { const o = $(sel, root); if (o) o.innerHTML = html; };
  const bad = (sel, r) => says(sel, `<p class="callout warn small">${esc((r && r.error) || "The app didn't answer.")}</p>`);

  async function change(body) {
    const r = await api("/api/pfcam/source", body);
    if (r.ok === false) { App.toast(r.error, 6000); return r; }
    st = r;
    if (r.message) App.toast(r.message, 9000);
    paint();
    return r;
  }

  function wire() {
    wireCov();
    $$("[data-pf-to]", root).forEach(b => b.onclick = () => go(b.dataset.pfTo));
    $$("[data-pf-how]", root).forEach(b => b.onclick = () => {
      how = b.dataset.pfHow;
      try { localStorage.setItem("slothtune.pfcam.how", how); } catch (e) { /* storage blocked */ }
      go(step);
    });
    $$("[data-tk]", root).forEach(i => { i.onchange = () => sendTape(i.dataset.tk); i.onfocus = () => showPlace(i); });
    const fx = $("#pf-fixed", root);
    if (fx) fx.onchange = () => {
      fixed = fx.checked;
      try { localStorage.setItem("slothtune.pfcam.fixed", fixed ? "1" : "0"); } catch (e) { /* storage blocked */ }
      syncLive();
    };
    const on = (sel, fn) => { const b = $(sel, root); if (b) b.onclick = () => run(b, () => fn(b)); };
    const onc = (sel, fn) => { const b = $(sel, root); if (b) b.onchange = () => fn(b); };
    // 1
    onc("#pf-profile", s => { modes = null; change({ profile: s.value }); });
    on("#pf-find", async () => {
      says("#pf-found", `<span class="small muted">Looking (a few seconds)…</span>`);
      const r = await api("/api/pfcam/cameras", {});
      if (r.ok === false) return bad("#pf-found", r);
      says("#pf-found", r.cameras.length ? r.cameras.map(c => `<button class="btn small" data-pf-usb="${c.index}" data-tip="pf.use-usb">Use USB camera ${c.index} (${c.size.join(" x ")})</button>`).join("")
        : `<span class="small">No USB camera answered: is it plugged in, and closed in every other program?</span>`);
      $$("[data-pf-usb]", root).forEach(b => b.onclick = () => run(b, () => change({ new: { kind: "usb", index: +b.dataset.pfUsb } })));
    });
    on("#pf-use-file", () => change({ new: { kind: "file", path: $("#pf-path", root).value } }));
    onc("#pf-name", i => change({ name: i.value }));
    onc("#pf-mode", s => { const [wh, f] = s.value.split("@"), [w, h] = wh.split("x"); change({ mode: { width: +w, height: +h, fps: +f } }); });
    on("#pf-modes", async () => {
      const r = await api("/api/pfcam/modes", {});
      if (r.ok === false) { App.toast(r.error, 6000); return; }
      modes = r.modes;
      $("#pf-pane", root).innerHTML = pane(); wire();
      App.toast(`${r.modes.length} resolution${r.modes.length === 1 ? "" : "s"} offered.`);
    });
    $$("[data-pf-ctl]", root).forEach(i => i.onchange = () => { const v = parseFloat(i.value); if (Number.isFinite(v)) change({ controls: { [i.dataset.pfCtl]: v } }); });
    on("#pf-light", async () => {
      says("#pf-light-out", "Trying each exposure…");
      const r = await api("/api/pfcam/light", {});
      says("#pf-light-out", r.ok === false ? `<span class="warn-t">${esc(r.error)}</span>` : esc(r.message));
      if (r.ok !== false) load();
    });
    on("#pf-detect-save", () => change({ detect: { decimate: +$("#pf-dec", root).value, blur: +$("#pf-blur", root).value, min_px: +$("#pf-minpx", root).value,
      mask: $("#pf-mask", root).checked, mask_margin_m: +$("#pf-margin", root).value * 0.3048 } }));
    // 2
    onc("#pf-board", s => change({ targets: { board: s.value } }));
    onc("#pf-bruler", i => change({ targets: { board_ruler_mm: +i.value } }));
    on("#pf-take", async () => {
      const r = await api("/api/pfcam/lens/capture", {});
      if (r.ok === false) { App.refuse($("#pf-take", root), r.error); if (r.coverage) { st.coverage = r.coverage; } return; }
      st.coverage = r.coverage; st.views = r.views;
      $("#pf-pane", root).innerHTML = pane(); wire();
      App.toast(`View ${r.views}: ${r.corners} corners${r.tilt >= 0.12 ? ", tilted" : ""}.`);
    });
    on("#pf-fit", async () => {
      says("#pf-lens-out", `<p class="small muted">Fitting both lens models…</p>`);
      fitR = await api("/api/pfcam/lens/fit", {});
      if (!fitR.fit) { bad("#pf-lens-out", fitR); fitR = null; return; }
      says("#pf-lens-out", lensResult(fitR.fit)); wire();
    });
    on("#pf-lens-reset", async () => { fitR = null; const r = await api("/api/pfcam/lens/reset", {}); st.views = r.views; st.coverage = r.coverage; $("#pf-pane", root).innerHTML = pane(); wire(); });
    $$("[data-pf-drop]", root).forEach(b => b.onclick = () => run(b, async () => {
      const r = await api("/api/pfcam/lens/reset", { drop: [+b.dataset.pfDrop] });
      st.views = r.views; st.coverage = r.coverage; fitR = null;
      $("#pf-pane", root).innerHTML = pane(); wire();
      App.toast(`View ${b.dataset.pfDrop} removed: Fit again.`);
    }));
    const saveLens = async model => {
      const r = await api("/api/pfcam/lens/save", model ? { model } : {});
      if (r.ok === false) { bad("#pf-lens-out", r); return; }
      fitR = null; App.toast(r.message, 6000); await load(); HowTo.paint("calibrate");
    };
    on("#pf-lens-save", () => saveLens());
    $$("[data-pf-save-model]", root).forEach(b => b.onclick = () => run(b, () => saveLens(b.dataset.pfSaveModel)));
    // 3 and 4: the field
    const pick = body => run(null, async () => { const r = await api("/api/pfcam/field", body); if (r.ok === false) { App.toast(r.error); return; } st = r; found = null; solved = null; paint(); });
    onc("#pf-season", s => pick({ season: s.value }));
    onc("#pf-alliance", s => pick({ alliance: s.value }));
    onc("#pf-variant", s => pick({ variant: s.value }));
    onc("#pf-fsize", s => change({ targets: { floor: s.value } }));
    onc("#pf-fruler", i => change({ targets: { floor_ruler_mm: +i.value } }));
    onc("#pf-msize", s => change({ targets: { marker: s.value } }));
    on("#pf-detect", async () => {
      const r = await api("/api/pfcam/floor/detect", {});
      if (r.ok === false) { App.refuse($("#pf-detect", root), r.error); return; }
      found = r.seen; solved = null;
      $("#pf-pane", root).innerHTML = pane(); wire();
      if (!r.seen.length) App.toast("No floor targets seen: are they in the picture, and printed at true size?", 6000);
    });
    on("#pf-solve", async () => {
      const assign = {};
      $$("[data-pf-mark]", root).forEach(s => { if (s.value) assign[s.dataset.pfMark] = s.value; });
      $$("[data-pf-mark]", root).forEach(s => { (found || []).forEach(f => { if (String(f.id) === s.dataset.pfMark) f.mark = s.value; }); });
      const r = await api("/api/pfcam/floor/solve", { assign });
      if (r.ok === false) { bad("#pf-solve-out", r); return; }
      solved = r;
      says("#pf-solve-out", solveResult(r)); wire();
    });
    on("#pf-floor-save", async () => {
      const r = await api("/api/pfcam/floor/save", {});
      if (r.ok === false) { bad("#pf-solve-out", r); return; }
      App.toast(r.message, 6000); solved = null; await load(); HowTo.paint("calibrate");
    });
    on("#pf-custom-add", () => { $("#pf-custom-rows", root).insertAdjacentHTML("beforeend", customRow({})); });
    on("#pf-custom-save", async () => {
      const marks = $$(".pf-crow", root).map(r => ({ name: $("[data-c=name]", r).value, x_in: $("[data-c=x]", r).value, y_in: $("[data-c=y]", r).value }))
        .filter(m => m.x_in !== "" && m.y_in !== "");
      const r = await api("/api/pfcam/marks", { marks });
      if (r.ok === false) { App.toast(r.error, 6000); return; }
      App.toast(`${r.marks.length} mark${r.marks.length === 1 ? "" : "s"} of your own.`); await load();
    });
    on("#pf-lines", async () => {
      const r = await api("/api/pfcam/lines", {});
      if (r.ok === false) { bad("#pf-ln-out", r); return; }
      st.lines = r; says("#pf-ln-out", lineRows(r));
    });
    on("#pf-measure", measure);
    const keep = $("#pf-keep", root);
    if (keep) keep.onchange = () => { stopKeep(); if (keep.checked) keepTimer = setInterval(() => { if (!busy && isOpen()) run(null, measure); }, 2500); };
    // 6
    on("#pf-layout", async () => {
      const r = await api("/api/pfcam/layout", byTape() ? { source: "tape" } : {});
      if (r.ok === false) { bad("#pf-layout-out", r); return; }
      const moved = Object.entries(r.moved);
      says("#pf-layout-out", `<p class="small">${r.elements} element${r.elements === 1 ? "" : "s"} measured: ${moved.length} tags move (most ${inch(Math.max(0, ...moved.map(m => m[1].in)) * IN)}).</p>`);
      await App.previewAndSave({ kind: "layout", text: r.text }, "The practice field's layout");
    });
    // robots
    on("#pf-radd", () => {
      const used = new Set($$("[data-r=tag_id]", root).map(i => +i.value));
      let id = st.robot_ids[0]; while (used.has(id)) id++;
      $(".pf-robots tbody", root).insertAdjacentHTML("beforeend", robotRow({ name: "", tag_id: id, size_m: 8 * IN, height_m: 20 * IN, offset_m: [0, 0], kind: "guest" }, $$("[data-pf-robot]", root).length));
      wire();
    });
    $$("[data-pf-rdel]", root).forEach(b => b.onclick = () => { b.closest("tr").remove(); });
    on("#pf-rsave", async () => {
      const robots = $$("[data-pf-robot]", root).map(tr => {
        const v = k => $(`[data-r=${k}]`, tr).value;
        return { name: v("name"), tag_id: +v("tag_id"), size_m: +v("size") * IN, height_m: +v("height") * IN, offset_m: [+v("ox") * IN, +v("oy") * IN], kind: v("kind") };
      });
      const r = await api("/api/pfcam/robots", { robots });
      if (r.ok === false) { bad("#pf-r-out", r); return; }
      st.robots = r.robots; says("#pf-r-out", `<p class="small">Saved: ${r.robots.length} robots.</p>`);
    });
  }

  async function measure() {
    const r = await api("/api/pfcam/elements", {});
    if (r.ok === false) { bad("#pf-el-out", r); stopKeep(); return; }
    st.elements = r;
    says("#pf-el-out", elRows(r));
  }
  function stopKeep() { if (keepTimer) { clearInterval(keepTimer); keepTimer = null; } const k = root && $("#pf-keep", root); if (k) k.checked = false; }

  async function sessionCheck() {
    const b = $("#pf-check", root);
    await run(b, async () => {
      says("#pf-check-out", "Looking at the floor targets…");
      const r = await api("/api/pfcam/check", {});
      const o = $("#pf-check-out", root);
      if (!o) return;
      o.className = `callout small ${r.ok === false ? "warn" : r.passed ? "good" : "warn"}`;
      o.innerHTML = `<b>Session check:</b> ${esc(r.ok === false ? r.error : r.words)}`;
      if (r.ok !== false) { st.check = r; HowTo.paint("calibrate"); }
    });
  }

  // ---------------------------------------------------------------- Help > Settings
  async function settings() {
    const s = await api("/api/pfcam");
    if (!s || s.ok === false) { App.toast("The app didn't answer. Try again in a moment."); return; }
    const t = s.settings, lim = s.floor_limit || {};
    const field = (k, label, unit) => {
      const [, lo, hi] = s.tolerances[k], deg = unit === "°", f = deg ? 1 : 1 / IN;
      return `<label class="small" data-tip="pf.set-${k}">${esc(label)} <input class="in-5" type="number" step="0.05" min="${(lo * f).toFixed(2)}" max="${(hi * f).toFixed(2)}" data-set="${k}" value="${(t[k] * f).toFixed(2)}"> ${unit}</label>
        ${lim[k] ? `<span class="small muted">no tighter than ${(lim[k] * f).toFixed(2)} ${unit} (this camera)</span>` : ""}`;
    };
    App.modal(`<h2>Settings</h2>
      <label class="row pf-switch" data-tip="pf.switch"><input type="checkbox" id="set-pf" ${t.enabled ? "checked" : ""}> <b>Our practice field</b></label>
      <p class="small muted">Field calibration, Practice field: the ceiling camera, the field elements and the tape lines, with a camera or a tape measure. Off, that page only says what it does.</p>
      ${t.enabled ? `<div class="pf-set"><h3 class="small">How close is close enough</h3>
        <div class="row">${field("field_m", "An element is placed within", "in")}${field("field_deg", "and turned within", "°")}</div>
        <div class="row">${field("target_m", "A floor target may sit off by", "in")}</div>
        <div class="row">${field("moved_m", "The camera may have moved by", "in")}</div>
        <p class="small muted">None can be tighter than the camera measures: it would report the camera's own noise as a mistake.</p></div>` : ""}
      <p class="small" id="set-msg" role="status"></p>
      <div class="row"><button class="btn primary" id="set-save" data-tip="pf.set-save">Save</button><button class="btn" id="set-close">Close</button></div>`, box => {
      $("#set-close", box).onclick = () => App.closeModal();
      $("#set-pf", box).onchange = async e => {
        const r = await api("/api/pfcam/settings", { enabled: e.target.checked });
        if (r.ok === false) { $("#set-msg", box).textContent = r.error; return; }
        App.closeModal(); await load(); HowTo.paint("calibrate"); settings();
      };
      $("#set-save", box).onclick = async () => {
        const body = {};
        $$("[data-set]", box).forEach(i => { const v = parseFloat(i.value); body[i.dataset.set] = i.dataset.set.endsWith("_deg") ? v : v * IN; });
        const r = await api("/api/pfcam/settings", body);
        if (r.ok === false) { $("#set-msg", box).textContent = r.error; return; }
        App.closeModal(); App.toast("Saved."); load();
      };
    });
  }

  const sb = $("#settings");
  if (sb) sb.onclick = () => { const l = $("#help-list"); if (l) l.hidden = true; settings(); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount); else mount();
  return { load, settings, go, isOpen, coverage, readInches, eighths };
})();
