// Motors tab: every watched motor's heat, current, stall time and health, and the thermal override.
"use strict";

(() => {
  const root = $("#tab-motors");
  // A column header that explains itself on hover, focus or tap (no printed line: columns are narrow).
  const t = (key, text) => `<span class="term" tabindex="0" data-tip="${key}" data-quiet>${esc(text)}</span>`;
  // Four stages, four looks: OK is plain, WARN a tint, DERATE solid orange, SHUTOFF solid red.
  const STAGE_CLASS = { OK: "", WARN: "warn", DERATE: "derate", SHUTOFF: "shutoff" };
  const STAGE_DO = { WARN: "getting hot: ease off", DERATE: "at half its current limit to cool", SHUTOFF: "cut to 2 A until it cools" };
  // The override's motor list starts on a placeholder: nothing is chosen until someone chooses it.
  // The line above the table: what a row's edge means, or, in the simulator, why the table is empty.
  const EDGE_KEY = "Red edge: broken now, fix it. Orange edge: happened earlier or getting hot, check it.";
  const SIM_KEY = "No heat data in the simulator: its SPARKs report no current or temperature. Heat, current and stalls show on the real robot.";
  const OVR_PICK = `<option value="" selected disabled>Pick a motor</option><option value="ALL">Every motor</option>`;

  /** Asks before an override, naming the motor (or every motor) and the seconds; true to go ahead. */
  function confirmOverride(name, secs) {
    const who = name === "ALL" ? "every motor" : name;
    const whose = name === "ALL" ? "their" : "its";
    return new Promise(resolve => {
      App.modal(`<h2>Keep ${esc(who)} running past ${whose} heat shutoff for ${secs} s?</h2>
        <p>For ${secs} s, a motor cut off for heat runs at half its current limit instead, and gets hotter.
        Stalls still cut out, and a motor 10 °C past its shutoff or at 95% heat is still held off.</p>
        <div class="row"><button class="btn danger" id="ovr-yes">Keep running for ${secs} s</button>
        <button class="btn" id="ovr-no" autofocus>Cancel</button></div>`, box => {
        $("#ovr-no", box).onclick = () => { App.closeModal(); resolve(false); };
        $("#ovr-yes", box).onclick = () => { App.closeModal(); resolve(true); };
      });
    });
  }
  root.innerHTML = `
    <div class="jobs" data-jobs="motors">
    ${HowTo.slot("motors")}
    <div class="job-area">
    <div class="grid2" id="motors-live">
      <div class="stack">
        <div class="panel">
          <h2 data-tip="motors.title">Motor guard: heat and current</h2>
          <p class="hint" id="motor-key">${EDGE_KEY}</p>
          <div id="motor-off" class="callout bad" hidden>The motor guard is switched off in slothtune.json: nothing protects these motors from heat, stalls or failure.</div>
          <div class="tblwrap">
            <table class="t">
              <thead><tr><th>Motor</th><th>${t("motors.kind", "Type")}</th><th>${t("motors.stage", "Stage")}</th><th>${t("motors.heat", "Heat")}</th><th class="num">${t("motors.temp", "Temp")}</th><th class="num">${t("motors.current", "Current")}</th><th class="num">${t("motors.limit", "Limit")}</th><th class="num">${t("motors.stall", "Stall")}</th><th>${t("motors.why", "Why")}</th></tr></thead>
              <tbody id="motor-rows"><tr><td colspan="9" class="muted">Connect to a robot to see its motors.</td></tr></tbody>
            </table>
          </div>
        </div>
      </div>
      <div class="stack motors-side">
        <div class="panel">
          <h3 data-tip="motors.events">Recent changes</h3>
          <ul id="motor-events" class="small mono" style="margin:0;padding-left:18px"></ul>
        </div>
        <!-- UX 154: the override and the guard's policy are for someone who knows what they are doing,
             so both start folded, each with a summary that says what is inside; a newcomer with no
             robot yet sees the motors and what changed first. An override that is on opens its own. -->
        <details class="panel motors-fold" id="ovr-panel">
          <summary><h3 data-tip="motors.override" data-quiet>Thermal override</h3>
            <span class="small muted" id="ovr-sum">Connect to a robot to use it.</span></summary>
          ${HowTo.block(`<p class="small">For the end of a match, when losing a motor costs more than the motor. A motor the guard
            cut off for heat runs at half its current limit instead, for up to <span id="ovr-max">20</span> s. Never lifts a stall cut, and never
            holds off a motor already 10 °C past its shutoff or at 95% heat: past those it is being destroyed.
            The driver's Back button does the same for every motor: a short buzz when it took, a long one when a motor stays off.</p>`, "How it works", { inline: true })}
          <div id="ovr-now" class="callout warn" hidden></div>
          <div class="row" style="margin-top:8px;gap:8px">
            <label class="row small" data-tip="motors.ovr-name">Motor <select id="ovr-name">${OVR_PICK}</select></label>
            <label class="row small" data-tip="motors.ovr-secs">for <input class="in-5" id="ovr-secs" type="number" min="0" max="20" step="1" value="20"> s</label>
            <button id="ovr-go" class="btn danger" data-needs-library data-tip="motors.ovr-go" disabled>Keep running past shutoff</button>
            <button id="ovr-cancel" class="btn" data-needs-library data-tip="motors.ovr-cancel">Cancel override</button>
          </div>
          <div id="ovr-reply" class="small" style="margin-top:6px"></div>
        </details>
        <!-- Decision 341: the brownout guard. Folded like the override: its summary says whether it is on
             and what it last did; a trim happening now opens it. -->
        <details class="panel motors-fold" id="bo-panel">
          <summary><h3 data-tip="motors.brownout" data-quiet>Brownout guard</h3>
            <span class="small muted" id="bo-sum">Connect to a robot to see it.</span></summary>
          ${HowTo.block(`<p class="small">When the battery sags toward the roboRIO's brownout line (a roboRIO 2 cuts every motor
            near 6.75 V), it lowers current limits for a moment: mechanisms first, then the drive, never the steering, never
            below each one's least. It lets go gradually once the battery is back. <b>Off</b>, it only says what it would have
            done, so a practice field can show its effect before you turn it on.</p>`, "How it works", { inline: true })}
          <div id="bo-now" class="callout warn" hidden></div>
          <p class="small" id="bo-live"></p>
          <p class="small" id="bo-last"></p>
          <div class="row small" style="gap:8px">
            <label class="row" data-tip="motors.bo-on"><input type="checkbox" id="bo-on"> On</label>
            <label class="row" data-tip="motors.bo-floor">floor <input class="in-5" id="bo-floor" type="number" min="6.8" max="10" step="0.05"> V</label>
            <label class="row" data-tip="motors.bo-start">starts at <input class="in-5" id="bo-start" type="number" min="7" max="11" step="0.05"> V</label>
            <button class="btn" id="bo-save" data-tip="motors.bo-save" disabled>Save…</button>
          </div>
        </details>
        <details class="panel motors-fold" id="rules-panel">
          <summary><h3 data-tip="motors.rules" data-quiet>How the guard decides</h3>
            <span class="small muted">Its three judges and each motor type's limits.</span></summary>
          <ul class="small" style="margin:0;padding-left:18px">
            <li><b>Heat estimate</b> from current: the only judge fast enough for a NEO 550, whose sensor lags its windings by tens of seconds.</li>
            <li><b>Sensor temperature</b>: a slower second opinion.</li>
            <li><b>Stall timer</b>: at the current limit without turning, a jam. Not used on drive motors, which stall in every pushing match.</li>
            <li><b>WARN</b> tells you. <b>DERATE</b> halves the current limit. <b>SHUTOFF</b> drops it to 2 A. Nothing is saved to the controller's flash; a reboot restores the code's limits.</li>
          </ul>
          <table class="t small" style="margin-top:8px">
            <thead><tr><th>Motor</th><th class="num">${t("motors.policy", "Policy")}</th><th class="num">${t("motors.warn", "Warn")}</th><th class="num">${t("motors.derate", "Derate")}</th><th class="num">${t("motors.shutoff", "Shutoff")}</th></tr></thead>
            <tbody id="motor-kinds"></tbody>
          </table>
        </details>
        <div class="panel">
          <h3 data-tip="motors.startup">At startup</h3>
          <ul id="motor-report" class="small" style="margin:0;padding-left:18px"></ul>
        </div>
      </div>
    </div>
    <div class="panel" id="motor-inventory">
      <div class="row spread">
        <h2 data-tip="motors.inventory">Motors and controllers</h2>
        <div id="inv-art" class="frc-slot inv-art"></div>
        <button class="btn" id="inv-refresh" data-tip="motors.refresh">Check again</button>
      </div>
      ${HowTo.steps({ note: "What each controller is, three ways: what the code creates, what the controller itself reports over CAN (when connected), and what motor it drives, set here by hand or read from the code. A drive_ff run also measures the drive motors' speed per volt, which tells a NEO from a Vortex.",
        steps: ["Connect to the robot, so each controller says what it is and which firmware it runs.",
          "For any row marked red, fix what it says: usually the code creates the wrong controller, or " + Learn.term("yagsl", "YAGSL") + " names the wrong motor (<b>Fix</b> writes all four module files).",
          "Pick each motor's type where it says <i>not said anywhere</i>, then <b>Save the motor inventory</b>.",
          "Old firmware: update it with REV Hardware Client, robot connected by USB."],
        good: "every row the same three ways, every motor named.",
        learn: `<span class="small muted" data-tip="motors.how">How motors work:</span>${Learn.chips(["motor_basics", "brushed_brushless", "inrunner_outrunner", "pole_pairs"])}
          <span class="small muted" data-tip="motors.plugs">Their power plugs:</span>${Learn.chips(["crimp_powerpole", "wire_gauge", "wire_loss"])}` })}
      <div id="inv-body"><p class="hint">Reading the code…</p></div>
    </div></div></div>`;

  // The number sits beside the bar, never on it: on the fill it was 1.4-3.1:1. In the simulator the
  // SPARKs report no current or temperature: a row of empty bars read as broken (decision 160), so the
  // cell says it has nothing, like Temp and Current beside it, and the line above the table says why.
  let noHeatData = false;
  const heatBar = pct => {
    if (noHeatData && !Number.isFinite(pct)) return `<span class="muted">–</span>`;
    const known = Number.isFinite(pct);
    const v = known ? Math.max(0, Math.min(100, pct)) : 0;
    const cls = v >= 85 ? "bad" : v >= 50 ? "warn" : "good";
    return `<div class="heatcell"><div class="heat" aria-hidden="true"><div class="${cls}" style="width:${v}%"></div></div>
      <span class="heat-pct">${known ? fmt(pct, 0) + "%" : "–"}</span></div>`;
  };

  // The live data comes 10 times a second. Each part of the page is written only when what it shows
  // changed, and the table row by row and cell by cell, keyed by motor name: rebuilding the whole
  // table every tick rewrote every cell, idle or not.
  const setHTML = (el, html) => { if (el._html !== html) { el._html = html; el.innerHTML = html; } };
  const setText = (el, s) => { if (el.textContent !== s) el.textContent = s; };
  const setHidden = (el, h) => { if (el.hidden !== h) el.hidden = h; };
  const CELL_CLASS = ["", "muted small", "", "", "num", "num", "num small", "num", "small"];

  /** One motor's row: its class and its nine cells' HTML. */
  function motorCells(m) {
    const limit = m.limit < m.base_limit
      ? `<b style="color:var(--bad)">${fmt(m.limit, 0)}</b> of ${fmt(m.base_limit, 0)} A`
      : `${fmt(m.base_limit, 0)} A`;
    const ovr = m.override_s > 0 ? ` <span class="chip info">override ${fmt(m.override_s, 0)} s</span>` : "";
    // Red: broken now. Orange: happened earlier, or a stage short of a cut.
    const row = m.flags ? "flagged" : (m.history || m.stage === "WARN" || m.stage === "DERATE") ? "history" : "";
    return { row, cells: [
      `<b>${esc(m.name)}</b>`, esc(m.kind),
      `${m.stage === "OK" ? `<span class="muted">OK</span>` : `<span class="chip ${STAGE_CLASS[m.stage] || ""}">${esc(m.stage)}</span>`}${ovr}`,
      heatBar(Number.isFinite(m.amps) ? m.heat_pct : NaN),
      Number.isFinite(m.temp) ? fmt(m.temp, 0) + " °C" : "–",
      Number.isFinite(m.amps) ? fmt(m.amps, 1) + " A" : "–", limit,
      m.stall_s > 0 ? fmt(m.stall_s, 1) + " s" : "–",
      `${STAGE_DO[m.stage] ? `<b>${STAGE_DO[m.stage]}</b>${m.cause ? ": " : ""}` : ""}${esc(m.cause || "")}
          ${m.flags ? `<div class="bad-ink"><b>Broken now:</b> ${esc(m.flags)}</div>` : ""}
          ${m.history ? `<div class="warn-ink">Earlier: ${esc(m.history)}</div>` : ""}`] };
  }

  function paintRows(body, rows, connected) {
    if (!rows.length) {
      setHTML(body, `<tr><td colspan="9" class="muted">No motors are being watched${connected ? "" : " (not connected)"}.</td></tr>`);
      return;
    }
    // Leaving the "no motors" line: start from an empty table of keyed rows.
    if (body._html !== undefined) { body._html = undefined; body.innerHTML = ""; }
    const have = new Map([...body.children].map(tr => [tr.dataset.motor, tr]));
    let at = body.firstElementChild;
    const seen = {};
    for (const m of rows) {
      // Keyed by name; a second motor of the same name gets its own row.
      const n = seen[m.name] = (seen[m.name] || 0) + 1, key = n > 1 ? `${m.name}#${n}` : m.name;
      let tr = have.get(key);
      if (tr) have.delete(key);
      else {
        tr = document.createElement("tr");
        tr.dataset.motor = key;
        CELL_CLASS.forEach(c => { const td = document.createElement("td"); if (c) td.className = c; tr.appendChild(td); });
      }
      const { row, cells } = motorCells(m);
      if (tr.className !== row) tr.className = row;
      cells.forEach((h, i) => setHTML(tr.children[i], h));
      // In the robot's order; a row already in place is not moved.
      if (tr !== at) body.insertBefore(tr, at); else at = at.nextElementSibling;
    }
    have.forEach(tr => tr.remove());
  }

  function paint(L) {
    const rows = (L.live && L.live.motors) || [];
    const guard = L.motor_guard || {};
    setHidden($("#motor-off", root), guard.guard_on !== false);
    noHeatData = App.practice() && rows.length > 0 && !rows.some(m => Number.isFinite(m.amps));
    setText($("#motor-key", root), noHeatData ? SIM_KEY : EDGE_KEY);
    paintRows($("#motor-rows", root), rows, L.connected);

    const events = guard.events || [];
    setHTML($("#motor-events", root), events.length
      ? events.slice().reverse().map(e => `<li>${esc(e)}</li>`).join("")
      : `<li class="muted">No stage changes since the robot started.</li>`);
    const report = guard.report || [];
    setHTML($("#motor-report", root), report.length ? report.map(l => `<li>${esc(l)}</li>`).join("")
      : `<li class="muted">Every motor's current limit is within the team policy.</li>`);

    paintBrownout(guard.brownout);

    const left = Math.max(0, ...rows.map(m => m.override_s || 0));
    setText($("#ovr-sum", root), left > 0 ? `On: ${fmt(left, 0)} s left.` : rows.length ? "End of a match: keep a heat-cut motor running." : "No motors are being watched.");
    // An override that is on is never folded away.
    if (left > 0 && !$("#ovr-panel", root).open) $("#ovr-panel", root).open = true;
    setHidden($("#ovr-now", root), !(left > 0));
    setText($("#ovr-now", root), left > 0 ? `Override on, ${fmt(left, 0)} s left: motors cut off for heat run at half their current limit. Stalls still cut out.` : "");
    const sel = $("#ovr-name", root);
    const names = rows.map(m => m.name);
    if (sel.dataset.names !== names.join("|")) {
      sel.dataset.names = names.join("|");
      const was = sel.value;
      sel.innerHTML = OVR_PICK + names.map(n => `<option>${esc(n)}</option>`).join("");
      if ([...sel.options].some(o => o.value === was && !o.disabled)) sel.value = was;
      goReady();
    }
  }

  // Decision 341: the brownout guard, as the robot reports it (null from robot code without it).
  function paintBrownout(b) {
    const panel = $("#bo-panel", root);
    if (!b) {
      setText($("#bo-sum", root), "Not in this robot's code: update its Sloth Tune library.");
      setHidden($("#bo-now", root), true);
      setText($("#bo-live", root), "");
      setText($("#bo-last", root), "");
      return;
    }
    const on = b.mode === "on";
    setText($("#bo-sum", root), b.now ? (on ? "Trimming now." : "Off: it would be trimming now.")
      : on ? `On${b.episodes ? `: trimmed ${fmt(b.episodes, 0)} time${b.episodes === 1 ? "" : "s"}` : ", nothing trimmed yet"}.`
      : `Off (shadow)${b.episodes ? `: would have trimmed ${fmt(b.episodes, 0)} time${b.episodes === 1 ? "" : "s"}` : ""}.`);
    // A trim that reaches the motors now is never folded away.
    if (on && b.now && !panel.open) panel.open = true;
    setHidden($("#bo-now", root), !b.now);
    setText($("#bo-now", root), b.now ? b.now.charAt(0).toUpperCase() + b.now.slice(1) + "." : "");
    const known = Number.isFinite(b.volts) && b.volts > 1;
    setText($("#bo-live", root), known
      ? `Battery ${fmt(b.volts, 1)} V now; at rest about ${fmt(b.rest_v, 1)} V. Resistance ${fmt(1000 * b.ohms, 0)} mΩ`
        + (b.fitted ? " (measured as the current changed)." : " (assumed until the current changes enough to measure it).")
      : "No battery reading yet.");
    setText($("#bo-last", root), b.last || (on ? "No trims since the robot code started." : "Nothing it would have trimmed since the robot code started."));
  }

  // The setting, from slothtune.json (the state, every second): written into the inputs until someone edits them.
  let boSaved = null;
  const boInputs = () => ["#bo-on", "#bo-floor", "#bo-start"].map(s => $(s, root));
  function fillBrownout(s) {
    if (!s || root.dataset.boEdited) return;
    const key = JSON.stringify(s);
    if (key === boSaved) return;
    boSaved = key;
    const [on, floor, start] = boInputs();
    on.checked = !!s.enabled;
    floor.value = s.floorV;
    start.value = s.startV;
    $("#bo-save", root).disabled = true;
  }
  boInputs().forEach(el => el.oninput = () => { root.dataset.boEdited = "1"; $("#bo-save", root).disabled = false; });
  $("#bo-save", root).onclick = async () => {
    const [on, floor, start] = boInputs();
    const f = Number(floor.value), s = Number(start.value);
    if (!(f >= 6.8 && f <= 10)) { App.toast("The floor must be 6.8 to 10 V."); return; }
    if (!(s >= f + 0.2 && s <= 11)) { App.toast("Trimming must start at least 0.2 V above the floor, and at most 11 V."); return; }
    const at = k => ["brownoutGuard", k];
    const edits = [{ file: "slothtune.json", path: at("enabled"), value: on.checked },
      { file: "slothtune.json", path: at("floorV"), value: f }, { file: "slothtune.json", path: at("startV"), value: s }];
    if (await App.previewAndSave({ kind: "edits", edits }, on.checked ? "Brownout guard on" : "Brownout guard off (shadow)")) {
      delete root.dataset.boEdited;
      boSaved = null;
    }
  };

  // Worst stage across every motor, on the header, whichever tab is open.
  function paintChip(L) {
    const chip = $("#motors-chip");
    const rows = (L && L.live && L.live.motors) || [];
    const order = ["OK", "WARN", "DERATE", "SHUTOFF"];
    const worst = rows.reduce((w, m) => order.indexOf(m.stage) > order.indexOf(w.stage) ? m : w, { stage: "OK" });
    // Only what is broken now is red; a fault that already cleared is "to check".
    const failing = rows.filter(m => m.flags).length, check = rows.filter(m => m.history).length;
    setHidden(chip, !rows.length);
    setChip(chip, failing ? `Motors: ${failing} broken` : worst.stage !== "OK" ? `${worst.name}: ${worst.stage}`
      : check ? `Motors: ${check} to check` : "Motors OK",
      failing ? "bad" : worst.stage !== "OK" ? STAGE_CLASS[worst.stage] : check ? "warn" : "",
      // Decision 219: the motor icon alone while every motor is OK; what is wrong, short, beside it.
      failing ? `${failing} broken` : worst.stage !== "OK" ? `${worst.name}: ${worst.stage}` : check ? `${check} to check` : "");
  }

  async function override(seconds) {
    const r = await App.api("/api/motors/override", { name: $("#ovr-name", root).value, seconds });  // needs-library: helper override
    $("#ovr-reply", root).textContent = r.message || r.error || "";
    $("#ovr-reply", root).className = "small " + (r.ok === false ? "bad-ink" : "");
    if (r.ok === false) App.toast(r.error || "The override did not reach the robot.");
  }
  // Decision 144: no motor is picked until someone picks one, and the override is confirmed by name and
  // seconds; Cancel override stays one click.
  function goReady() { $("#ovr-go", root).disabled = !$("#ovr-name", root).value; }
  $("#ovr-name", root).onchange = goReady;
  $("#ovr-go", root).onclick = async () => {
    const name = $("#ovr-name", root).value;
    const secs = Math.min(20, Math.round(Number($("#ovr-secs", root).value) || 0));
    if (!name) return;
    if (secs <= 0) { App.toast("Set how long: 1 to 20 seconds."); return; }
    if (await confirmOverride(name, secs)) override(secs);  // needs-library: #ovr-go
  };
  $("#ovr-cancel", root).onclick = () => override(0);  // needs-library: #ovr-cancel
  $("#motors-chip").onclick = () => App.show("motors");

  App.on("live", L => {
    paintChip(L);
    if (!L || !L.connected) setText($("#ovr-sum", root), "Connect to a robot to use it.");
    if (!L || !L.connected || !root.classList.contains("on")) return;
    paint(L);
  });
  // ---------------------------------------------------------------- motors and controllers
  let inv = null, pending = {};

  async function paintInventory() {
    const box = $("#inv-body", root);
    const r = await App.api("/api/motors/inventory");
    if (r.ok === false) { box.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    inv = r;
    pending = {};
    // A controller's name: hover, focus or tap it for what its status light means.
    const lit = (s, motor) => {
      const d = Blinks.ORDER.find(n => String(s || "").startsWith(n));
      return d ? `<span class="lit" tabindex="0" data-blink="${esc(d)}"${motor ? ` data-motor="${esc(motor)}"` : ""}>${esc(s)}</span>` : esc(s);
    };
    const chip = s => s === "bad" ? `<span class="chip bad">check</span>` : s === "unknown" ? `<span class="chip warn">name it</span>` : `<span class="muted small">✓ ok</span>`;
    box.innerHTML = `
      ${r.connected ? "" : `<p class="hint">Not connected: "Robot says" fills in when the robot is.</p>`}
      <div class="tblwrap"><table class="t"><thead><tr><th>${t("motors.inv.name", "Name")}</th><th>${t("motors.inv.status", "Status")}</th><th class="num">${t("motors.inv.can", "CAN")}</th><th>${t("motors.inv.code", "Code creates")}</th><th>${t("motors.inv.robot", "Robot says")}</th><th>${t("motors.inv.fw", "Firmware")}</th><th>${t("motors.inv.motor", "Motor type")}</th><th>${t("motors.inv.from", "From")}</th><th>${t("motors.inv.set", "Set it")}</th></tr></thead><tbody>
        ${r.rows.map((x, i) => `<tr><td>${esc(x.name)}</td><td>${chip(x.status)}</td><td class="num">${x.can_id ?? "?"}</td>
          <td>${lit(x.code_controller, x.name)}</td><td>${x.controller ? lit(x.controller, x.name) : `<span class="muted">–</span>`}</td>
          <td class="mono small">${esc(x.firmware || "")}</td>
          <td>${esc(x.motor || "?")}${x.measured ? ` <span class="small muted">(measures as ${esc(x.measured)})</span>` : ""}</td>
          <td class="small muted">${esc(x.motor_source)}</td>
          <td><select data-inv="${i}" data-tip="motors.inv.pick" data-quiet aria-label="What ${esc(x.name)} drives"><option value="">${x.key === x.name ? "leave" : `leave (all ${esc(x.key)})`}</option>
            ${r.choices.map(c => `<option ${c === (r.inventory[x.name] || (x.key !== x.name ? r.inventory[x.key] : "")) ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></td></tr>`).join("")}
      </tbody></table></div>
      ${r.measured_run ? `<p class="small muted">Drive motors measured from ${esc(r.measured_run)}.</p>` : ""}
      <div class="row"><button class="btn primary" id="inv-save" disabled data-tip="motors.inv.save">Save the motor inventory…</button>
        <span class="small muted">Writes slothtune.json's "motors"; redeploy so the motor guard uses it.</span></div>
      ${(r.findings || []).map((f, i) => `<div class="finding"><div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span></div>
        <div class="why">${Learn.link(f.why, 2)}</div>
        ${f.edits ? `<div class="row"><button class="btn" data-fix="${i}" data-tip="motors.fix">Fix the module files…</button></div>` : ""}</div>`).join("")}`;
    $$("[data-fix]", box).forEach(b => b.onclick = async () => {
      const f = r.findings[+b.dataset.fix];
      if (await App.previewAndSave({ kind: "edits", edits: f.edits }, f.title)) paintInventory();
    });
    $$("[data-inv]", box).forEach(sel => sel.onchange = () => {
      const row = r.rows[+sel.dataset.inv];
      pending[row.key === row.name ? row.name : row.key] = sel.value;
      if (row.key !== row.name) {   // one choice for every swerve drive (or steer) motor
        $$("[data-inv]", box).forEach(o => { if (r.rows[+o.dataset.inv].key === row.key) o.value = sel.value; });
      }
      $("#inv-save", box).disabled = false;
    });
    $("#inv-save", box).onclick = async () => {
      const edits = Object.entries(pending).filter(([, v]) => v).map(([k, v]) => ({ file: "slothtune.json", path: ["motors", k], value: v }));
      if (!edits.length) return;
      if (await App.previewAndSave({ kind: "edits", edits }, "Motor inventory")) paintInventory();
    };
  }
  $("#inv-refresh", root).onclick = paintInventory;
  App.on("tab", t => { if (t === "motors") paintInventory(); });

  App.on("state", st => {
    fillBrownout(st.brownout_setting);
    const kinds = st.motor_kinds || {};
    // Written only when it changes: the state arrives every second.
    const most = String(st.max_override_s || 20), mostEl = $("#ovr-max", root);
    if (mostEl.textContent !== most) mostEl.textContent = most;
    setAttr($("#ovr-secs", root), "max", most);
    setHTML($("#motor-kinds", root), Object.values(kinds).map(([label, amps, w, d, s]) =>
      `<tr><td>${esc(label)}</td><td class="num">${amps} A</td><td class="num">${w} °C</td><td class="num">${d} °C</td><td class="num">${s} °C</td></tr>`).join(""));
  });
  // What each controller and motor looks like, from their own drawings: a SPARK MAX and the three
  // NEOs it drives (a NEO V1.1 and a NEO 2.0 spin alike, so only their look tells them apart), and a
  // SPARK Flex docked on its Vortex.
  App.on("tab", t => {
    const art = $("#inv-art", root);
    if (t !== "motors" || !art || art.dataset.drawn) return;
    art.dataset.drawn = "1";
    const fig = (k, cap, cls = "") => {
      const p = FrcMap.pic(k);
      return `<figure class="${cls}"><img src="${p.src}" alt="${esc(p.alt)}" width="${p.w}" height="${p.h}"><figcaption class="small">${cap}</figcaption></figure>`;
    };
    art.innerHTML = `<div class="ctl-pics">
        ${fig("SPARK MAX", "<b>SPARK MAX</b> drives:", "ctl")}${fig("NEO V1.1", "NEO V1.1")}${fig("NEO 2.0", "NEO 2.0")}${fig("NEO 550", "NEO 550")}
        ${fig("SPARK Flex", "<b>SPARK Flex</b> on a NEO Vortex", "ctl")}
      </div>
      <p class="small muted ctl-credit">${FrcMap.PIC_CREDIT}</p>`;
  });
})();
