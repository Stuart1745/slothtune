// Brownouts, in the Wiring tab (decisions 338 and 342): the current budget, the lowest voltage the
// robot's own current limits allow in its hardest moments (no robot needed), and the sag test, which
// measures the real one on the floor. Nothing is ever applied: a suggestion goes through the save preview.
"use strict";

const Brownout = (() => {
  const root = $("#tab-wiring");
  const panel = document.createElement("div");
  panel.className = "panel";
  panel.id = "w-brown";
  panel.innerHTML = `
    <div class="row spread">
      <h3 data-tip="brown.title"><span class="term" tabindex="0" data-learn="brownouts">Brownouts: the current budget</span></h3>
      <div class="row">
        <label class="row small" data-tip="brown.floor">Floor <input class="in-4" id="wb-floor" inputmode="decimal" aria-label="Floor, volts"> V</label>
        <button class="btn small" id="wb-floor-save" data-tip="brown.floor-save">Save the floor…</button>
      </div>
    </div>
    ${HowTo.steps({ need: "Nothing for the budget: it reads the robot's files. For the sag test, the robot on the floor with room to drive and a fresh, fully charged battery.",
      steps: ["Read the budget: each row is one of the robot's hardest moments and the lowest voltage it predicts.",
        "Under the floor? Preview the suggestion and write it, then redeploy. The budget checks again.",
        "Measure it: the <b>sag test</b> makes four full-stick starts (and a reversal if ticked), deadman held, and compares what the battery really did."],
      good: "every row above the floor, and a sag test that agrees with the budget." })}
    <div id="wb-out" aria-live="polite"><p class="hint">Working it out…</p></div>
    <h3 data-tip="brown.sag">Measure it: the sag test</h3>
    <div class="row">
      <button class="btn moves" id="wb-sag" data-needs-library data-tip="brown.sag-run">Run the sag test (on the floor)</button>
      <label class="row small" data-tip="brown.sag-rev"><input type="checkbox" id="wb-rev"> and a hard reversal</label>
      <span id="wb-runs" class="row small"></span>
    </div>
    <div id="wb-sag-out"></div>
    ${HowTo.nextLine("brownout")}`;
  $(".job-area", root).insertBefore(panel, $("#w-wiggle", root));

  let savedFloor = null, seq = 0;
  const STATUS = { ok: ["good", "clear"], low: ["warn", "under the floor"], brownout: ["bad", "brownout"] };
  const cap = t => t ? t[0].toUpperCase() + t.slice(1) : t;
  const finding = f => `<div class="finding"><div class="head"><span class="level ${esc(f.level)}">${esc(f.level)}</span><span class="title">${esc(f.title)}</span></div><div class="why">${Learn.link(f.why, 3)}</div></div>`;

  async function paint() {
    const my = ++seq;
    const inp = $("#wb-floor", panel), out = $("#wb-out", panel);
    const typed = parseFloat(inp.value);
    const what = isFinite(typed) && savedFloor != null && Math.abs(typed - savedFloor) > 1e-6 ? "?floor=" + typed : "";
    const r = await App.api("/api/brownout" + what);
    if (my !== seq) return;
    if (!r.ok) { out.innerHTML = `<p class="hint">${esc(r.error || "No budget.")}</p>`; return; }
    savedFloor = r.saved_floor_v;
    if (!inp.value) inp.value = r.floor_v;
    const ctl = r.controller || {};
    out.innerHTML = `
      <p class="small">From the battery to the PDH: ${esc(r.r_source)}. A ${fmt(r.v_rest, 1)} V battery (charged, a little way into a match),
        every motor at its worst moment together. ${esc(cap(ctl.words || ""))}; outputs come back above ${fmt(r.recover_v, 1)} V.</p>
      <div class="tblwrap"><table class="t"><thead><tr><th>Moment</th><th class="num" data-tip="brown.amps" data-quiet>Current</th>
        <th class="num" data-tip="brown.low" data-quiet>Lowest</th><th data-tip="brown.margin" data-quiet>Against the ${fmt(r.floor_v, 1)} V floor</th></tr></thead><tbody>
        ${r.scenarios.map(s => `<tr><td>${esc(s.words)}<div class="small muted">${Object.entries(s.parts).map(([k, a]) => `${esc(k)} ${fmt(a, 0)} A`).join(" · ")}</div></td>
          <td class="num mono">${fmt(s.amps, 0)} A</td><td class="num mono">${fmt(s.min_v, 1)} V</td>
          <td><span class="chip ${STATUS[s.status][0]}">${s.status === "ok" ? `${fmt(s.margin_floor_v, 1)} V to spare` : STATUS[s.status][1]}</span></td></tr>`).join("")}
      </tbody></table></div>
      ${r.suggestions.length ? `<div class="stack">${r.suggestions.map((s, i) => `<div class="finding" data-level="${s.kind === "drive_limit" ? "warn" : "info"}">
          <div class="why">${esc(s.words)}</div>
          ${s.fix && s.fix.kind === "edit" ? `<div class="row"><button class="btn small" data-wb-fix="${i}" data-tip="brown.fix">Preview the change…</button>
            <span class="small muted mono">${esc(s.fix.file)}: ${esc(s.fix.path.join("."))} = ${esc(JSON.stringify(s.fix.value))}</span></div>` : ""}
          ${s.fix && s.fix.kind === "manual" ? `<div class="small mono">${esc(s.fix.file)}: ${esc(s.fix.instruction)}</div>` : ""}</div>`).join("")}</div>`
        : `<p class="small"><span class="level ok">ok</span> Every moment stays above the floor. It is an estimate: the sag test measures it.</p>`}
      <p class="hint">Use a fresh, fully charged battery for every match: a tired one sags more at the same current.</p>
      <div class="row learn-row"><span class="small muted" data-tip="brown.learn">Why it happens:</span>${Learn.chips(["brownouts", "voltage_sag", "current_limit", "power_path"])}</div>`;
    $$("[data-wb-fix]", out).forEach(b => b.onclick = () => {
      const f = r.suggestions[+b.dataset.wbFix].fix;
      App.previewAndSave({ kind: "edit", file: f.file, path: f.path, value: f.value }, "Current budget: " + f.path.join("."));
    });
    paintRuns(r.sag_runs || []);
  }

  function when(saved) {
    const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(saved || "");
    return m ? `${+m[2]}/${+m[3]} ${m[4]}:${m[5]}` : saved || "";
  }

  function paintRuns(list) {
    const box = $("#wb-runs", panel);
    box.innerHTML = list.length ? `<span class="muted">Earlier:</span>${list.map(x => `<button class="btn small" data-wb-run="${esc(x.file)}" data-tip="brown.sag-earlier">${esc(when(x.saved))}${x.env === "SIM" ? " (simulator)" : ""}</button>`).join("")}` : "";
    $$("[data-wb-run]", box).forEach(b => b.onclick = () => showSag(b.dataset.wbRun));
  }

  async function showSag(file) {
    const out = $("#wb-sag-out", panel);
    const typed = parseFloat($("#wb-floor", panel).value);
    const r = await App.api("/api/brownout/sag?run=" + encodeURIComponent(file) + (isFinite(typed) ? "&floor=" + typed : ""));
    if (!r.ok) { out.innerHTML = `<p class="bad-ink">${esc(r.error)}</p>`; return; }
    const p = r.predicted || {};
    out.innerHTML = `<div class="row small" style="gap:18px;margin:6px 0">
        <span data-tip="brown.sag-low"><b>Lowest</b> <span class="mono">${fmt(r.min_v, 1)} V</span></span>
        <span data-tip="brown.sag-peak"><b>Peak</b> <span class="mono">${fmt(r.peak_a, 0)} A</span>${r.measured_current ? "" : " (estimated from the drive motors)"}</span>
        <span data-tip="brown.sag-r"><b>Battery path</b> <span class="mono">${r.fit ? fmt(r.fit.r_ohm * 1000, 0) + " mΩ" : "–"}</span></span>
        ${p.min_v != null ? `<span data-tip="brown.sag-pred"><b>Budget said</b> <span class="mono">${fmt(p.min_v, 1)} V, ${fmt(p.amps, 0)} A</span></span>` : ""}
        <span class="muted">${r.battery ? `Battery ${esc(r.battery)}, ` : ""}${fmt(r.starts, 0)} starts${r.reversal ? " and a reversal" : ""}</span></div>
      ${(r.findings || []).map(finding).join("")}`;
  }

  $("#wb-sag", panel).onclick = async () => {
    const b = $("#wb-sag", panel), out = $("#wb-sag-out", panel);
    if (!App.connected()) { App.refuse(b, "Connect to the robot first."); return; }
    if (!["FIELD", "SIM"].includes(App.env())) { App.refuse(b, 'Say where the robot is first: On the floor, with room to drive (the "Where" chip at the top).'); return; }
    const rev = $("#wb-rev", panel).checked;
    const args = rev ? { level: 2, sag: 1, reverse: 1 } : { level: 2, sag: 1 };
    out.innerHTML = `<p class="muted">Four full-stick starts${rev ? " and a hard reversal" : ""}, about ${rev ? 12 : 9} s. Keep the deadman held; let go to stop.</p>`;
    await App.whileRunning(b, async () => {
      try {
        const doc = await App.runTest("drive_step", "ALL", args, { what: `drives the robot: four full-stick starts${rev ? " and a reversal" : ""}` });  // needs-library: #wb-sag
        await showSag(doc._file);
        paint();
      } catch (e) {
        out.innerHTML = `<p class="bad-ink">${esc(e.message)}</p>`;
      }
    });
  };

  $("#wb-floor", panel).onchange = () => paint();
  $("#wb-floor-save", panel).onclick = async () => {
    const v = parseFloat($("#wb-floor", panel).value);
    // One floor for the budget and the robot's brownout guard (decision 341), in the guard's range.
    if (!(v >= 6.8 && v <= 10)) { App.toast("A floor between 6.8 and 10 V."); return; }
    if (await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["brownoutGuard", "floorV"], value: v }, "Brownout floor")) paint();
  };

  App.on("tab", t => { if (t === "wiring") paint(); });
  App.on("saved", () => { if (root.classList.contains("on")) paint(); });
  return { paint, showSag };
})();
