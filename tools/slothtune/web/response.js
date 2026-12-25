// A saved run read as a second-order answer, and gains for the answer you want (decision 412).
// Optional, and made only when its pane or view is opened: the server fits the recorded steps
// (response.py), which takes most of a second. Used by Tune drive train (a steering step test) and
// Systems (a mechanism's step test and its measured model). Nothing here moves the robot or sends a
// gain: the numbers it works out go into the page's own gains box, and that box's button sends them.
"use strict";

const Response = (() => {
  const num = v => v != null && v !== "" && Number.isFinite(+v);
  const ms = v => !num(v) ? "–" : `${fmt(1000 * v, 0)} ms`;
  const g4 = v => !num(v) ? "–" : String(+(+v).toPrecision(4));
  const LEVEL = { warn: "check", info: "note", ok: "good" };
  // What was read, by what was asked: switching panes and back shows it at once. A new run is a new file.
  const kept = new Map();
  let seq = 0;

  const key = q => JSON.stringify(Object.keys(q).sort().map(k => [k, q[k]]));
  const query = q => Object.entries(q).filter(([, v]) => v != null && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");

  function lines(list) {
    return (list || []).map(x => `<div class="finding"><div class="head"><span class="level ${esc(x.level)}">${LEVEL[x.level] || "note"}</span>
      <span class="why">${esc(x.text)}</span></div></div>`).join("");
  }

  function facts(r) {
    const t = r.typical, w = r.worked_out, m = r.margins, known = !t || t.zeta_known !== false;
    const a = t || w;
    if (!a) return "";
    return `<div class="resp-facts">
      ${t && num(t.lag_s) ? `<span data-tip="resp.lag" tabindex="0">Runs behind <b class="mono">${ms(t.lag_s)}</b></span>` : ""}
      ${known ? `<span data-tip="resp.zeta" tabindex="0">Damping ratio <b class="mono">${fmt(a.zeta, 2)}</b> <span class="muted">${esc(a.kind || "")}</span></span>
        <span data-tip="resp.hz" tabindex="0">Natural frequency <b class="mono">${fmt(a.hz, 1)} Hz</b></span>` : ""}
      ${t ? `<span data-tip="resp.dead" tabindex="0">Dead time <b class="mono">${ms(t.delay_s)}</b></span>` : ""}
      ${known && num(a.settle_s) ? `<span data-tip="resp.settles" tabindex="0">A jump settles in <b class="mono">${fmt(a.settle_s, 2)} s</b></span>` : ""}
      ${known && num(a.overshoot_pct) ? `<span data-tip="resp.over" tabindex="0">Overshoot <b class="mono">${fmt(a.overshoot_pct, 0)}%</b></span>` : ""}
      ${m ? `<span data-tip="resp.pm" tabindex="0">Phase margin <b class="mono">${fmt(m.phase_margin_deg, 0)}°</b></span>` : ""}
      ${t ? `<span data-tip="resp.fit" tabindex="0">Fit <b class="mono">${fmt(100 * t.r2, 1)}%</b></span>` : ""}
      ${t ? `<span data-tip="resp.steps" tabindex="0">${r.test === "steer_step" ? "Steps read" : "Moves read"} <b class="mono">${esc(t.steps)}</b></span>` : ""}</div>`;
  }

  function pods(r) {
    const names = Object.keys(r.pods || {});
    if (names.length < 2) return "";
    return `<table class="t small" data-tip="resp.pods"><thead><tr><th>Pod</th><th class="num">Damping ratio</th><th class="num">Natural frequency</th><th class="num">Dead time</th></tr></thead>
      <tbody>${names.map(n => `<tr><td>${esc(n)}</td><td class="num mono">${fmt(r.pods[n].zeta, 2)}</td><td class="num mono">${fmt(r.pods[n].hz, 1)} Hz</td>
        <td class="num mono">${ms(r.pods[n].delay_s)}</td></tr>`).join("")}</tbody></table>`;
  }

  function draw(cv, r, o) {
    const c = r.curve;
    if (!cv || !c) return;
    if (r.test === "steer_step") {
      // One step, from where it was (0) to where it was sent (1), with its description over it.
      Plot.draw(cv, { xlabel: "s", ylabel: "share of the step", series: [
        { x: [c.t[0], c.t[c.t.length - 1]], y: [1, 1], color: "--sp", dash: [6, 4], width: 1.4, label: "setpoint", learn: "setpoint" },
        { x: c.t, y: c.y, color: "--s0", width: 2, label: c.pod || "recorded", learn: "measurement" },
        { x: c.t, y: c.fit, color: "--s1", dash: [3, 3], width: 1.8, label: "second-order", learn: "oscillation" }] });
      return;
    }
    const k = (o.unit && o.unit.k) || 1, by = a => a.map(v => v == null ? v : v * k);
    Plot.draw(cv, { xlabel: "s", ylabel: (o.unit && o.unit.label) || "", series: [
      { x: c.t, y: by(c.sp), color: "--sp", dash: [6, 4], width: 1.4, label: "setpoint", learn: "motion_profile" },
      { x: c.t, y: by(c.y), color: "--s0", width: 2, label: "recorded", learn: "measurement" },
      { x: c.fit_t, y: by(c.fit), color: "--s1", dash: [3, 3], width: 1.8, label: "second-order", learn: "oscillation" }] });
  }

  // ---------------------------------------------------------------- gains for a wanted answer
  function designHtml(r, st) {
    const steer = r.test === "steer_step", can = steer ? !!r.plant : !!(r.model_file || r.test === "system_id");
    if (!can) return "";
    return `<div class="resp-design">
      <h3 data-tip="resp.design" data-quiet>Gains for the answer you want</h3>
      <div class="row small">
        <label data-tip="resp.settle-in">A step settles within <input class="in-5" data-resp="settle" type="number" step="0.01" min="0.02" value="${esc(st.settle)}"> s</label>
        <label data-tip="resp.over-in">going past by at most <input class="in-4" data-resp="over" type="number" step="1" min="0" max="60" value="${esc(st.over)}"> %</label>
        <button class="btn small" data-resp="work" data-tip="resp.work">Work out kP and kD</button></div>
      <div class="resp-result small" data-resp="result">${resultHtml(st.result, steer)}</div></div>`;
  }

  function resultHtml(d, steer) {
    if (!d) return "";
    if (!d.ok) return `<p class="warn-ink">${esc(d.why || d.error || "It couldn't be worked out.")}</p>`;
    const had = d.had || {}, p = d.predicted || {};
    const was = k => num(had[k]) ? ` <span class="muted">(this run: ${g4(had[k])})</span>` : "";
    return `<div class="resp-facts">
        <span>kP <b class="mono">${g4(d.kP)}</b>${was("kP")}</span><span>kD <b class="mono">${g4(d.kD)}</b>${was("kD")}</span>
        <span>damping ratio <b class="mono">${fmt(d.zeta, 2)}</b></span><span>${fmt(d.hz, 1)} Hz</span>
        <span>a jump settles in <b class="mono">${fmt(d.settle_s, 2)} s</b></span><span>overshoot <b class="mono">${fmt(d.overshoot_pct, 0)}%</b></span>
        ${num(d.phase_margin_deg) ? `<span>phase margin <b class="mono">${fmt(d.phase_margin_deg, 0)}°</b></span>` : ""}</div>
      ${!steer && num(p.overshoot_pct) ? `<p>Its model's own run of the step test with these gains (the profiled move, the current limit and the dead time in it): overshoot ${fmt(p.overshoot_pct, 0)}%, ${
        num(p.settle_s) ? `settled ${fmt(p.settle_s, 2)} s after its setpoint arrived` : "not settled by the end of the hold"}${num(p.peak_volts) ? `, at most ${fmt(p.peak_volts, 1)} V` : ""}.</p>` : ""}
      ${lines(d.lines)}
      <div class="row"><button class="btn small primary" data-resp="use" data-tip="resp.use">Put these in the gains box</button>
        <span class="muted">Nothing is sent until that box's own button is pressed.</span></div>`;
  }

  function wire(el, q, o, r, st) {
    const steer = r.test === "steer_step";
    const work = $('[data-resp="work"]', el);
    if (!work) return;
    const paintResult = () => {
      $('[data-resp="result"]', el).innerHTML = resultHtml(st.result, steer);
      const use = $('[data-resp="use"]', el);
      if (use) use.onclick = () => o.use && o.use(st.result.values, st.result);
    };
    $('[data-resp="settle"]', el).oninput = e => { st.settle = e.target.value; };
    $('[data-resp="over"]', el).oninput = e => { st.over = e.target.value; };
    work.onclick = async () => {
      if (!num(st.settle) || +st.settle <= 0) { App.refuse(work, "Type how long a step may take to settle, in seconds."); return; }
      work.disabled = true;
      const d = await App.api("/api/response/design", Object.assign({}, q, { file: r.file, settle_s: +st.settle, overshoot_pct: num(st.over) ? +st.over : null }));
      work.disabled = false;
      st.result = d;
      paintResult();
    };
    paintResult();
  }

  /**
   * Paints the reading of one run into ``el``.
   * ``q``: ``{file, pod}`` (a saved run) or ``{system, kind}`` (a mechanism's newest step test; kind
   * "model": its measuring run). ``o``: ``head()`` html above it and ``wire(el)`` for that html (a
   * view switcher), ``use(values, design)`` puts worked-out gains in the page's gains box, ``unit``
   * ``{label, k}`` the units a mechanism's positions show in, ``none`` what to say with no run.
   */
  async function paint(el, q, o) {
    o = o || {};
    const mine = ++seq, k = key(q), head = o.head ? o.head() : "";
    const frame = body => {
      el.innerHTML = `${head}<div class="resp">${body}</div>`;
      if (o.wire) o.wire(el);
    };
    let got = kept.get(k);
    if (!got) {
      frame(`<p class="hint" role="status">Reading the run: fitting its steps takes a moment…</p>`);
      const r = await App.api("/api/response?" + query(q));
      if (mine !== seq) return;
      // Only a steering run's reading is kept: a mechanism's is compared with its newest measured
      // model, and asked for by name it is the newest run, both of which change (the server keeps those).
      got = { r, st: null };
      if (r && r.ok && q.file && r.test === "steer_step") { if (kept.size > 24) kept.clear(); kept.set(k, got); }
    }
    const r = got.r || {};
    if (!r.ok) {
      frame(`<p class="hint">${esc(r.why || r.error || o.none || "This run can't be read this way.")}</p>`);
      return;
    }
    // What the boxes start at: what the run did, or with moves too gentle to say, what its model says the gains do.
    const a = (r.typical && r.typical.zeta_known !== false && r.typical) || r.predicted || r.worked_out || r.typical || {};
    got.st = got.st || { settle: num(a.settle_s) ? fmt(Math.max(a.settle_s, 0.02), 2) : "", over: num(a.overshoot_pct) ? fmt(Math.min(a.overshoot_pct, 60), 0) : "5", result: null };
    const what = r.test === "steer_step" ? `The steering's biggest steps in this run${q.pod ? ` (${esc(q.pod)})` : ""}, read as a second-order answer`
      : r.test === "system_step" ? `${esc((r.system || {}).name || "Its")} step test, read against its moving goal`
        : `What the gains worked out from ${esc((r.system || {}).name || "its")} measured model do`;
    frame(`<p class="small"><b>${what}.</b> <span class="muted">Optional: the goals and advice judge the run; this says why it moves the way it does.${
        r.practice ? " A practice run: its numbers are the practice pod's." : r.env === "SIM" ? " A simulator run: its numbers are the simulator's." : ""}</span></p>
      ${facts(r)}
      ${r.curve ? `<div class="plotwrap"><canvas class="plot resp-plot" data-resp="plot" role="img" aria-label="A recorded ${r.test === "steer_step" ? "step" : "move"} with its second-order description drawn over it"></canvas></div>` : ""}
      <div class="resp-lines small">${lines(r.lines)}</div>
      ${pods(r)}
      ${designHtml(r, got.st)}`);
    draw($('[data-resp="plot"]', el), r, o);
    wire(el, q, o, r, got.st);
  }

  /** Forgets what was read (a new run was saved, or another robot's project opened). */
  function forget() { kept.clear(); seq++; }

  return { paint, forget };
})();
