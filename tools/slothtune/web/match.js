// The Checklist (decision 298 as Match checks; the bar's Checklist since 438): the team's A Check,
// before every match (Pre-flight) and after it
// (Post-flight), with what Sloth Tune can see ticking itself from the robot: robot on, it enables, the
// battery at rest, every motor OK, the robot's own checks, a controller on port 1, a tag in view, the
// newest match log read. The rest are a person's: look, touch, test, confirm. The parts to inspect and
// test come from the robot's code (matchcheck.py). A half-done check survives a reload on this laptop;
// Save this check keeps it, with the match, the batteries and the drive team's notes. Decision 425: an
// item left open three checks running, in the same phase, is named in the rail and marked in the list.
"use strict";

const Match = (() => {
  const root = $("#tab-match");
  let data = null, phase = "pre", logRead = null, battery = null, battAt = 0, autoState = null;
  // This check, as far as it has got: kept per robot and phase until it is saved.
  let cur = blank();

  function blank() { return { match: "", ticks: {}, enabledSeen: false, notes: "", battery_in: "", battery_new: "", beak_in: "", beak_new: "" }; }
  const key = () => `slothtune.match.${(data && data.robot) || ""}.${phase}`;
  function keep() { try { localStorage.setItem(key(), JSON.stringify(cur)); } catch (e) { /* storage blocked */ } }
  function restore() {
    try { cur = Object.assign(blank(), JSON.parse(localStorage.getItem(key()) || "{}")); } catch (e) { cur = blank(); }
  }

  root.innerHTML = `
    <div class="mc">
      <div class="panel mc-rail">
        <h2 data-tip="match.title">Checklist</h2>
        <p class="small muted">The A Check: before you go out, and after you come back.</p>
        <label class="gain" data-tip="match.number">Match <input id="mc-match" class="in-6" placeholder="Q12" autocomplete="off"></label>
        <div class="seg" role="group" aria-label="Which check">
          <button data-phase="pre" data-tip="match.pre">Pre-flight</button>
          <button data-phase="post" data-tip="match.post">Post-flight</button>
        </div>
        <div id="mc-count" class="mc-count" role="status"></div>
        <div class="row"><button class="btn primary" id="mc-save" data-tip="match.save">Save this check</button>
          <button class="btn" id="mc-clear" data-tip="match.clear">Start over</button></div>
        <div class="row"><button class="btn small" id="mc-edit" data-tip="match.edit">Edit the list…</button>
          <button class="btn small" id="mc-first" data-tip="first.open">First day back…</button></div>
        <div id="mc-stuck" class="mc-stuck" hidden></div>
        <h3 data-tip="match.history">Saved checks</h3>
        <ol id="mc-history" class="mc-history"></ol>
      </div>
      <div class="panel mc-list" id="mc-list">
        <div class="row spread"><h2 id="mc-title">Pre-flight</h2><span id="mc-from" class="small muted"></span></div>
        <p id="mc-conn" class="hint" hidden></p>
        <ol id="mc-items" class="mc-items"></ol>
      </div>
      <section class="panel pm-detail" id="mc-pmd" hidden aria-labelledby="pm-dh" tabindex="-1"></section>
      <div class="mc-side">
        <div class="panel" id="mc-robot"><h3 data-tip="match.robot">The robot now</h3><div id="mc-robot-body" class="small"></div></div>
        <div class="panel" id="mc-batt"><h3 data-tip="match.battery">Battery</h3><div id="mc-batt-body"></div></div>
        <section class="panel pm" id="mc-pm" hidden aria-labelledby="pm-h"></section>
        <div class="panel"><h3 data-tip="match.notes"><label for="mc-notes" id="mc-notes-label">Notes</label></h3>
          <textarea id="mc-notes" data-tip="match.notes" rows="4" placeholder="What the driver felt, what broke, what to fix before the next match"></textarea></div>
      </div>
    </div>`;

  // ---------------------------------------------------------------- what the robot says, item by item
  function liveOf(k) {
    const L = App.live || {}, live = L.live;
    if (k === "pit") return pitState();
    if (k === "log") return logRead ? { ok: true, text: "read: " + logRead } : { ok: null, text: "pull the logs (right)" };
    // Decision 340: fresh = fully charged, rested, not used since; the robot keeps each battery's use.
    if (k === "fresh") {
      if (!App.connected()) return { ok: null, text: "connect to check" };
      const f = battery && battery.fresh;
      return f ? { ok: f.ok, text: f.text } : { ok: null, text: "reading the battery" };
    }
    if (!App.connected() || !live) return { ok: null, text: "connect to check" };
    const words = (data && data.live_words) || {};
    if (k === "on") return { ok: true, text: words.on };
    if (k === "enables") {
      // The robot reports DISABLED, ESTOP, or the mode it runs in (TELEOP, AUTO, TEST): any of those is enabled.
      if (live.mode && live.mode !== "DISABLED" && live.mode !== "ESTOP") cur.enabledSeen = true;
      return cur.enabledSeen ? { ok: true, text: words.enables } : { ok: null, text: "enable it at the Driver Station" };
    }
    if (k === "battery") {
      const v = live.bus;
      if (live.mode !== "DISABLED") return { ok: null, text: "read it disabled" };
      if (!(v > 1)) return { ok: null, text: "no voltage from the robot yet" };      // decision 605
      return v >= ((battery && battery.fresh_v) || 12.8) ? { ok: true, text: `${fmt(v, 1)} V at rest` } : { ok: false, text: `${fmt(v, 1)} V at rest: swap it` };
    }
    if (k === "motors") {
      const rows = live.motors || [];
      if (!rows.length) return { ok: null, text: "no motor data yet" };
      const broken = rows.filter(m => m.flags), hot = rows.filter(m => m.stage && m.stage !== "OK");
      if (broken.length) return { ok: false, text: `${broken.length} broken now: ${broken.map(m => m.name).join(", ")}`, go: "motors" };
      if (hot.length) return { ok: false, text: hot.map(m => `${m.name}: ${m.stage}`).join(", "), go: "motors" };
      if (!rows.some(m => m.stage)) return { ok: null, text: "this robot's code doesn't say" };      // decision 605
      return { ok: true, text: words.motors };
    }
    if (k === "checks") {
      const f = L.flags || [];
      return f.length ? { ok: false, text: f[0].text + (f.length > 1 ? ` (and ${f.length - 1} more)` : ""), sym: f[0].symptom } : { ok: true, text: words.checks };
    }
    if (k === "controller") {
      // Decision 597: the team's own code has no library to say it, and silence isn't a controller.
      if (typeof L.deadman_controller !== "boolean") return { ok: null, text: "this robot's code doesn't say: look at the Driver Station's USB tab" };
      return L.deadman_controller === false ? { ok: false, text: "no controller on port 1" } : { ok: true, text: words.controller };
    }
    // Decision 298b: the auto the robot will run (its chooser's pick, or the one its code always builds).
    if (k === "auto") return autoState ? { ok: autoState.ok, text: autoState.text } : { ok: null, text: "reading the robot's auto" };
    if (k === "tags") {
      const seen = L.seen_tags || [];
      return seen.length ? { ok: true, text: `tag ${seen.slice(0, 3).map(t => t.id != null ? t.id : t).join(", ")} in view` } : { ok: null, text: "point the camera at a tag" };
    }
    return { ok: null, text: "" };
  }

  const items = () => (data && data.lists[phase].items) || [];
  const leaves = () => items().flatMap(it => it.sub.length ? it.sub : [it]);
  const isDone = it => !!(cur.ticks[it.id] || (it.live && liveOf(it.live).ok === true));
  const itemDone = it => it.sub.length ? it.sub.every(isDone) && (!it.live || isDone(it)) : isDone(it);
  // Decision 425: the items left open in each of this phase's last three saved checks, or more.
  const stuck = () => (data && data.stuck && data.stuck[phase]) || [];
  const phaseWord = k => `${phase === "pre" ? "Pre-flight" : "Post-flight"}${k === 1 ? "" : "s"}`;

  // ---------------------------------------------------------------- drawing
  function liveChip(k) {
    const s = liveOf(k);
    const cls = s.ok === true ? "ok" : s.ok === false ? "bad" : "off";
    const act = s.pit ? ` <button class="btn small" data-pit data-needs-library data-tip="match.pit">${cur.pit ? "Run it again…" : "Run the pit test…"}</button>`
      : s.go ? ` <button class="btn small" data-go="${s.go}">Open ${s.go === "motors" ? "Motors" : s.go}</button>`
      : s.sym ? ` <button class="btn small" data-sym="${esc(s.sym)}">Troubleshoot</button>` : "";
    return `<span class="mc-live ${cls}" data-live="${k}">${s.ok === true ? "✓ " : s.ok === false ? "! " : ""}live: ${esc(s.text || "")}</span>${act}`;
  }

  function row(it, sub) {
    const done = isDone(it), st = stuck().find(x => x.id === it.id);
    return `<label class="mc-row${sub ? " sub" : ""}${done ? " done" : ""}" data-row="${esc(it.id)}">
      <input type="checkbox" data-id="${esc(it.id)}"${done ? " checked" : ""}>
      <span class="mc-text">${esc(it.text)}</span>${st ? `<span class="mc-open-n" data-tip="match.stuck">left open ${st.checks} ${phaseWord(st.checks)} running</span>` : ""}${it.live ? liveChip(it.live) : ""}</label>`;
  }

  function paintItems() {
    const box = $("#mc-items", root);
    box.innerHTML = items().map((it, i) => `<li class="mc-item${itemDone(it) ? " done" : ""}" data-item="${esc(it.id)}">
      <span class="mc-n">${i + 1}</span><div class="mc-body">${it.sub.length
        ? `<div class="mc-head">${esc(it.text)}${it.live ? liveChip(it.live) : ""}</div>${it.sub.map(s => row(s, true)).join("")}`
        : row(it, false)}${it.battery ? battLine(it.battery) : ""}</div></li>`).join("");
    $$("input[data-id]", box).forEach(cb => cb.onchange = () => {
      cur.ticks[cb.dataset.id] = cb.checked;
      if (!cb.checked) delete cur.ticks[cb.dataset.id];
      keep(); update();
    });
    $$("[data-go]", box).forEach(b => b.onclick = e => { e.preventDefault(); App.show(b.dataset.go); });
    $$("[data-pit]", box).forEach(b => b.onclick = e => { e.preventDefault(); runPit(); });
    $$("[data-sym]", box).forEach(b => b.onclick = e => { e.preventDefault(); App.show("trouble"); Trouble.open(b.dataset.sym); });
    $$("[data-batt-pick]", box).forEach(b => b.onclick = e => { e.preventDefault(); Battery.open(); });
    $$("input[data-beak]", box).forEach(inp => inp.oninput = () => { cur[inp.dataset.beak] = inp.value; keep(); paintBeak(); });
    paintBeak();
  }

  // A battery line under its item: the Battery Beak's reading, and which battery.
  function battLine(kind) {
    const inNow = cur.battery_in || (battery && battery.id) || "";
    const next = battery && battery.next ? battery.next.id : "";
    const beak = (k, min) => `<label class="mc-beak-in small" data-tip="match.beak">Battery Beak <input data-beak="${k}" class="in-4" inputmode="decimal" value="${esc(cur[k] || "")}"> %</label>
      <span class="mc-beak small" data-beak-say="${k}" data-min="${min}"></span>`;
    if (kind === "beak") return `<div class="mc-batt row">${inNow ? `Battery ${esc(inNow)} in.` : "Which battery is in?"} ${beak("beak_in", 100)}</div>`;
    // Decision 340: fresh, not a load test. A stale one: swap it for the next (the freshest good one).
    if (kind === "fresh") return `<div class="mc-batt row"><span data-fresh-say="">${freshSay()}</span>
      <button class="btn small" data-batt-pick data-tip="match.pick">Which battery is in…</button></div>`;
    return `<div class="mc-batt row">Old: ${inNow ? `Battery ${esc(inNow)}` : "?"} ${beak("beak_in", 100)}
      New: ${cur.battery_new ? `<b>Battery ${esc(cur.battery_new)}</b>` : next ? `Battery ${esc(next)} is next` : ""} <button class="btn small" data-batt-pick data-tip="match.pick">Which battery is in…</button>
      <span class="small" data-fresh-say="short">${freshSay(true)}</span></div>`;
  }

  // Decision 340: whether the battery in is fresh, and the one to swap in when it isn't.
  function freshSay(short) {
    const f = battery && battery.fresh, next = battery && battery.next ? battery.next.id : "";
    if (f && f.ok === false) return `<span class="bad-ink">Not fresh.</span>${next ? ` Swap it for <b>Battery ${esc(next)}</b>.` : ""}`;
    if (f && f.ok === true) return `<span class="good-ink">✓ Fresh.</span>`;
    return short ? "" : next ? `Next to use: <b>Battery ${esc(next)}</b>.` : "";
  }

  function paintBeak() {
    $$("[data-beak-say]", root).forEach(s => {
      const v = parseFloat(cur[s.dataset.beakSay]), min = +s.dataset.min;
      s.textContent = isNaN(v) ? "" : v >= min ? "✓ fit for a match" : `under ${min}%: use another battery`;
      s.className = "mc-beak small " + (isNaN(v) ? "" : v >= min ? "good-ink" : "bad-ink");
    });
  }

  // Ten times a second: the live chips and the ticks, without rebuilding the list.
  function update() {
    if (!data) return;
    for (const it of leaves().concat(items())) {
      const r = $(`[data-row="${CSS.escape(it.id)}"]`, root);
      if (r) { const d = isDone(it); r.classList.toggle("done", d); const cb = $("input", r); if (cb.checked !== d) cb.checked = d; }
    }
    $$("[data-live]", root).forEach(sp => {
      const s = liveOf(sp.dataset.live);
      const text = `${s.ok === true ? "✓ " : s.ok === false ? "! " : ""}live: ${s.text || ""}`;
      if (sp.textContent !== text) sp.textContent = text;
      sp.className = "mc-live " + (s.ok === true ? "ok" : s.ok === false ? "bad" : "off");
    });
    items().forEach(it => { const li = $(`[data-item="${CSS.escape(it.id)}"]`, root); if (li) li.classList.toggle("done", itemDone(it)); });
    const all = leaves(), done = all.filter(isDone).length;
    $("#mc-count", root).innerHTML = `<b>${done} of ${all.length}</b> done${done === all.length ? " · ready" : ""}
      <div class="mc-bar"><i style="width:${all.length ? (100 * done / all.length).toFixed(0) : 0}%"></i></div>`;
    paintRobot();
  }

  function paintRobot() {
    const L = App.live || {}, live = L.live, on = App.connected() && live;
    const conn = $("#mc-conn", root);
    setHidden(conn, !!on);
    conn.textContent = "Not connected: the live checks tick once Sloth Tune is connected to the robot. Every other item is a person's.";
    const lines = on ? [
      ["Mode", (live.mode || "").replace("_", " ").toLowerCase()],
      ["Voltage", fmt(live.bus, 1) + " V"],
      ["Motors", liveOf("motors").text],
      ["Robot's checks", liveOf("checks").text],
      ["Tags in view", (L.seen_tags || []).length ? String((L.seen_tags || []).length) : "none"],
    ] : [["Robot", "not connected"]];
    const html = `<dl class="kv">${lines.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v || "–")}</dd>`).join("")}</dl>`;
    const box = $("#mc-robot-body", root);
    if (box.innerHTML !== html) box.innerHTML = html;
  }

  function paintBattery() {
    const b = battery || {};
    $$("[data-fresh-say]", root).forEach(s => { const h = freshSay(s.dataset.freshSay === "short"); if (s.innerHTML !== h) s.innerHTML = h; });
    const f = b.fresh;
    const html = `<p class="small">${b.id ? `In now: <b>Battery ${esc(b.id)}</b>` : "Which battery is in: not said yet."}
      ${b.rest_v ? ` · ${fmt(b.rest_v, 2)} V at rest` : ""}</p>
      ${f && f.ok != null ? `<p class="small ${f.ok ? "good-ink" : "bad-ink"}" data-tip="match.fresh">${esc(f.text)}.</p>` : ""}
      ${b.next ? `<p class="small">Next to use: <b>Battery ${esc(b.next.id)}</b>, ${esc(b.next.why)}</p>` : ""}
      <div class="row"><button class="btn small" id="mc-batt-open" data-tip="match.pick">Which battery is in…</button></div>`;
    const box = $("#mc-batt-body", root);
    if (box.dataset.html === html) return;
    box.dataset.html = html;
    box.innerHTML = html;
    $("#mc-batt-open", root).onclick = () => Battery.open();
  }

  // ---------------------------------------------------------------- After the match (decision 310)
  // The robot's last matches read for what needs fixing (logcheck.js, shared with Troubleshoot's From
  // the logs). An issue opens in the checklist's place; Back to the checklist puts the list back.
  let shown = false;
  const pmc = LogCheck.create({
    panel: $("#mc-pm", root), detail: $("#mc-pmd", root), key: "pm", shop: false, closeLabel: "Back to the checklist",
    onOpen: () => { setHidden($("#mc-list", root), true); setHidden($("#mc-pmd", root), false); $(".mc", root).classList.add("pm-open"); },
    onClose: () => { setHidden($("#mc-pmd", root), true); setHidden($("#mc-list", root), false); $(".mc", root).classList.remove("pm-open"); },
    onRead: t => { logRead = t; update(); },
    symptom: (id, log) => { App.show("trouble"); Trouble.open(id, log); },
    active: () => shown && phase === "post",
  });

  function paintLog() {
    const show = phase === "post";
    $(".mc", root).classList.toggle("post", show);
    setHidden($("#mc-pm", root), !show);
    if (!show) { if (pmc.isOpen()) pmc.close(); return; }
    pmc.paint();
  }

  // Decision 425: the items nobody has ticked in three checks running of this phase, named. It says they
  // were left open, not why: skipped, or tried and not passing.
  function paintStuck() {
    const xs = stuck(), box = $("#mc-stuck", root);
    setHidden(box, !xs.length);
    box.innerHTML = xs.length ? `<h3 data-tip="match.stuck">Left open ${(data && data.stuck_n) || 3} ${phaseWord(2)} running <span class="muted">${xs.length}</span></h3>
      <ul>${xs.map(x => `<li><b>${esc(x.text)}</b> <span class="muted">${x.checks} ${phaseWord(x.checks)}${x.since ? `, since ${esc(x.since)}` : ""}</span></li>`).join("")}</ul>
      <p class="small muted">Not ticked in any of them. Do it this time, or take it off the list if it doesn't apply.</p>` : "";
  }

  function paintHistory() {
    const h = (data && data.history) || [];
    $("#mc-history", root).innerHTML = h.length ? h.slice(0, 12).map(r => {
      const when = (r.t || "").replace("T", " ").slice(5, 16);
      const done = (r.done || []).length, all = r.total || done + (r.open || []).length;
      const batt = r.battery_in || r.battery_new ? ` · battery ${esc(r.battery_in || "?")}${r.battery_new ? " → " + esc(r.battery_new) : ""}` : "";
      return `<li><b>${esc(r.match || "–")}</b> ${r.phase === "pre" ? "Pre" : "Post"} · ${done}/${all}${batt}${r.sim ? " · sim" : ""}
        <span class="muted">${esc(when)}</span>${r.notes ? `<div class="small muted mc-note">${esc(r.notes)}</div>` : ""}</li>`;
    }).join("") : `<li class="muted small">None yet on this laptop.</li>`;
  }

  function paintAll() {
    if (!data) return;
    $$("[data-phase]", root).forEach(b => { const on = b.dataset.phase === phase; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
    $("#mc-title", root).textContent = data.lists[phase].title;
    $("#mc-from", root).textContent = data.lists[phase].from === "default" ? "the A Check" : "the team's list, from slothtune.json";
    $("#mc-match", root).value = cur.match || "";
    $("#mc-notes", root).value = cur.notes || "";
    $("#mc-notes-label", root).textContent = phase === "post" ? "The driver's complaints and notes" : "Notes";
    paintItems(); paintBattery(); paintLog(); paintStuck(); paintHistory(); update();
  }

  async function load() {
    const r = await App.api("/api/matchcheck");
    if (r.ok === false) { $("#mc-items", root).innerHTML = `<li class="hint">${esc(r.error || "")}</li>`; return; }
    data = r;
    try { battery = await App.api("/api/battery"); } catch (e) { battery = null; }
    try { const a = await App.api("/api/matchcheck/auto"); autoState = a && a.ok !== false ? a.state : null; } catch (e) { autoState = null; }
    restore();
    // The battery in when this check started is the "old" one; one picked since is the new one.
    if (!cur.battery_in && battery && battery.id) { cur.battery_in = battery.id; keep(); }
    paintAll();
  }

  async function refreshBattery() {
    try { const a = await App.api("/api/matchcheck/auto"); autoState = a && a.ok !== false ? a.state : null; } catch (e) { autoState = null; }
    try { battery = await App.api("/api/battery"); } catch (e) { return; }
    battAt = Date.now();
    if (battery && battery.id && battery.id !== cur.battery_in && cur.battery_in) { cur.battery_new = battery.id; keep(); }
    paintBattery();
  }

  // ---------------------------------------------------------------- the pit test (decision 298a)
  // Stuart 12-10: "always on blocks in pits". The robot's own tests, one after another, wheels in the
  // air: steering on every wheel, a gentle spin of every wheel both ways, then each mechanism between
  // its two test points (the Systems tab's plan). Each waits its second, the tester holds the deadman
  // throughout, and letting go, ABORT or a refusal stops the rest. Refused on the floor; the
  // simulator is allowed, for practice, and says so.
  let pitBusy = false;
  function pitState() {
    const p = cur.pit;
    if (pitBusy) return { ok: null, text: "running…", pit: true };
    if (!p) return { ok: null, text: "not run yet: robot on blocks", pit: true };
    const ran = p.results.filter(r => !r.skipped), skipped = p.results.length - ran.length;
    const bad = ran.filter(r => r.level === "bad"), warn = ran.filter(r => r.level === "warn");
    const where = p.env === "SIM" ? " in the simulator" : "";
    if (p.stopped) return { ok: false, text: `stopped at ${p.stopped}${where}`, pit: true };
    if (bad.length) return { ok: false, text: `${bad.map(r => r.name).join(", ")} failed${where}`, pit: true };
    // Decision 597: it ticks "every mechanism moves" only when each did. Steering and the wheels are the first two.
    const byHand = skipped ? `, ${skipped} skipped: move ${skipped === 1 ? "it" : "them"} by hand, then tick this`
      : p.results.length <= 2 ? ". The robot's code names no mechanisms here: move each by hand, then tick this" : "";
    return { ok: p.env === "SIM" || byHand ? null : true, pit: true,
      text: `${ran.length} passed${warn.length ? ` (${warn.length} to look at)` : ""}${where}${byHand}` };
  }
  function pitLevel(doc) {
    const F = (doc && doc.report && doc.report.findings) || [];
    return F.some(f => f.level === "error") ? "bad" : F.some(f => f.level === "warn") ? "warn" : "ok";
  }
  function pitText(doc) {
    const r = (doc && doc.report) || {};
    const f = (r.findings || []).find(x => x.level === "error") || (r.findings || []).find(x => x.level === "warn");
    return f ? f.title : r.summary || "done";
  }
  async function runPit() {
    if (pitBusy) return;
    if (!App.connected()) { App.toast("Connect to the robot first."); return; }
    if (App.readonly()) { App.toast("Sloth Tune's library isn't running in this robot's code: the pit test needs it."); return; }
    const env = App.env();
    if (env !== "BLOCKS" && env !== "SIM") {
      App.toast("The pit test runs only on blocks. Put the robot on blocks, wheels off the ground, then choose On blocks.", 7000);
      if (typeof openEnvironment === "function") openEnvironment("BLOCKS", "The pit test runs only on blocks.");
      return;
    }
    // The robot runs a test only while enabled (Teleop or Test): say so now, not after a minute's wait.
    const mode = ((App.live || {}).live || {}).mode || "";
    if (!mode || mode === "DISABLED" || mode === "ESTOP") {
      App.toast("Enable the robot first (Teleop or Test at the Driver Station), with it on blocks, then run the pit test.", 7000);
      return;
    }
    const sys = await App.api("/api/systems");
    const mechs = (sys && sys.systems) || [];
    const steps = [{ name: "Steering", test: "steer_step", args: {} }, { name: "Drive wheels", test: "drive_step", args: {} },
      ...mechs.map(s => s.plan && s.plan.ok
        ? { name: s.name, test: "system_step", args: { system: s.index, a: s.plan.a, b: s.plan.b, vmax: s.plan.vmax, amax: s.plan.amax, hold_s: 1, moves: 2 } }
        : { name: s.name, skip: "no safe test plan yet: Systems, 1. Its physics (Start from the robot's code)" })];
    const go = await new Promise(resolve => App.modal(`<h2>Pit test, on blocks</h2>
      <p>Wheels off the ground, the robot on blocks, nobody's hands in it. The tester holds the deadman (right bumper, Driver
        Station port 1) the whole time; letting go or ABORT stops it.</p>
      <ol class="mc-pit">${steps.map(s => `<li>${esc(s.name)}${s.skip ? ` <span class="small muted">(skipped: ${esc(s.skip)})</span>` : ""}</li>`).join("")}</ol>
      <div class="row"><button class="btn primary" id="pit-go" data-tip="match.pit">Start: moves the robot</button>
        <button class="btn" id="pit-no">Cancel</button></div>`, box => {
      $("#pit-go", box).onclick = () => { App.closeModal(); resolve(true); };
      $("#pit-no", box).onclick = () => { App.closeModal(); resolve(false); };
    }));
    if (!go) return;
    pitBusy = true; update();
    const out = { at: new Date().toISOString(), env, results: [], stopped: null };
    try {
      for (const s of steps) {
        if (s.skip) { out.results.push({ name: s.name, level: "warn", skipped: true, text: "skipped: " + s.skip }); continue; }
        try {
          const doc = await App.runTest(s.test, "ALL", s.args, { what: `pit test: ${s.name.toLowerCase()}` });  // needs-library: [data-pit]
          // A test that didn't finish (disabled, deadman let go, a limit) stops the rest: the next would too.
          if (doc.outcome && doc.outcome !== "DONE") {
            out.results.push({ name: s.name, level: "bad", text: pitText(doc) });
            out.stopped = s.name;
            break;
          }
          out.results.push({ name: s.name, level: pitLevel(doc), text: pitText(doc) });
        } catch (e) {
          out.results.push({ name: s.name, level: "bad", text: e.message });
          out.stopped = s.name;
          break;
        }
      }
    } finally {
      pitBusy = false;
      cur.pit = out; keep();
      paintItems(); update();
    }
    App.toast(out.stopped ? `Pit test stopped at ${out.stopped}.` : `Pit test done: ${out.results.filter(r => r.level === "bad").length} failed.`, 6000);
  }

  // ---------------------------------------------------------------- saving, starting over, editing
  async function save() {
    await refreshBattery();
    const all = leaves();
    // Decision 425: the open items by ID too (the same order as their words), so one left open check
    // after check can be followed; the words stay, for a list that has changed since.
    const left = all.filter(x => !isDone(x));
    const body = { phase, match: cur.match, total: all.length, done: all.filter(isDone).map(x => x.id),
      open: left.map(x => x.text), open_ids: left.map(x => x.id), notes: cur.notes,
      battery_in: cur.battery_in || (battery && battery.id) || "", battery_new: cur.battery_new || "",
      beak_in: cur.beak_in, beak_new: cur.beak_new, pit: cur.pit || null };
    const r = await App.api("/api/matchcheck/save", body);
    if (r.ok === false) { App.toast(r.error || "Not saved."); return; }
    data.history = r.history;
    data.stuck = r.stuck || data.stuck;
    const open = body.open.length;
    App.toast(`Saved: ${cur.match || "this match"}, ${data.lists[phase].title}${open ? `, ${open} not done` : ", every item done"}.`);
    cur = blank(); keep();
    // After the Pre-flight comes the match, then the Post-flight: carry the match number over.
    const was = body.match;
    if (phase === "pre") { phase = "post"; restore(); if (!cur.match) cur.match = was; keep(); }
    paintAll();
  }

  function editList() {
    const t = data.text, d = data.default_text;
    App.modal(`<h2>The team's match checks</h2>
      <p class="small">One item a line. A line starting with <code>- </code> is a sub-item of the item above it.
        <code>[live: on]</code> after the words lets the robot tick it (${Object.keys(data.live_words).map(k => `<code>${k}</code>`).join(", ")}).
        <code>[battery: beak]</code>, <code>fresh</code> or <code>swap</code> adds the Battery Beak box. <code>{each mechanism}</code> stands for every mechanism the robot's code registers.</p>
      <div class="mc-edit">
        <label class="gain">Pre-flight<textarea id="mce-pre" data-tip="match.edit" rows="16">${esc(t.pre)}</textarea></label>
        <label class="gain">Post-flight<textarea id="mce-post" data-tip="match.edit" rows="16">${esc(t.post)}</textarea></label></div>
      <p id="mce-err" class="small bad-ink" role="alert"></p>
      <div class="row"><button class="btn primary" id="mce-save">Save to slothtune.json…</button>
        <button class="btn" id="mce-default">Start from the A Check</button><button class="btn" onclick="App.closeModal()">Cancel</button></div>`, box => {
      $("#mce-default", box).onclick = () => { $("#mce-pre", box).value = d.pre; $("#mce-post", box).value = d.post; };
      $("#mce-save", box).onclick = async () => {
        const p = await App.api("/api/matchcheck/parse", { pre: $("#mce-pre", box).value, post: $("#mce-post", box).value });
        if (!p.ok) { $("#mce-err", box).textContent = (p.errors || []).join(" "); return; }
        App.closeModal();
        if (await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["matchChecks"], value: p.value }, "Save the team's match checks")) load();
      };
    });
  }

  $$("[data-phase]", root).forEach(b => b.onclick = () => { keep(); phase = b.dataset.phase; restore(); paintAll(); });
  $("#mc-match", root).oninput = e => { cur.match = e.target.value.trim(); keep(); };
  $("#mc-notes", root).oninput = e => { cur.notes = e.target.value; keep(); };
  $("#mc-save", root).onclick = save;
  $("#mc-clear", root).onclick = () => { cur = blank(); keep(); paintAll(); };
  $("#mc-edit", root).onclick = () => data && editList();
  $("#mc-first", root).onclick = () => FirstDay.open();

  let last = 0;
  App.on("tab", t => { shown = t === "match"; if (shown) { pmc.reset(); load(); } });
  App.on("live", () => {
    if (!shown || !data) return;
    const now = Date.now();
    if (now - last < 400) return;   // the live feed comes ten times a second; the list needs two
    last = now;
    update();
    if (now - battAt > 5000) refreshBattery();   // a swap in the picker shows here within 5 s
  });
  return { open: () => App.show("match"), load };
})();
