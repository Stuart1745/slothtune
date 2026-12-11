// Match checks (decision 298): the team's A Check, before every match (Pre-flight) and after it
// (Post-flight), with what Sloth Tune can see ticking itself from the robot: robot on, it enables, the
// battery at rest, every motor OK, the robot's own checks, a controller on port 1, a tag in view, the
// newest match log read. The rest are a person's: look, touch, test, confirm. The parts to inspect and
// test come from the robot's code (matchcheck.py). A half-done check survives a reload on this laptop;
// Save this check keeps it, with the match, the batteries and the drive team's notes.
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
        <h2 data-tip="match.title">Match checks</h2>
        <p class="small muted">The A Check: before you go out, and after you come back.</p>
        <label class="gain" data-tip="match.number">Match <input id="mc-match" class="in-6" placeholder="Q12" autocomplete="off"></label>
        <div class="seg" role="group" aria-label="Which check">
          <button data-phase="pre" data-tip="match.pre">Pre-flight</button>
          <button data-phase="post" data-tip="match.post">Post-flight</button>
        </div>
        <div id="mc-count" class="mc-count" role="status"></div>
        <div class="row"><button class="btn primary" id="mc-save" data-tip="match.save">Save this check</button>
          <button class="btn" id="mc-clear" data-tip="match.clear">Start over</button></div>
        <button class="btn small" id="mc-edit" data-tip="match.edit">Edit the list…</button>
        <h3 data-tip="match.history">Saved checks</h3>
        <ol id="mc-history" class="mc-history"></ol>
      </div>
      <div class="panel mc-list" id="mc-list">
        <div class="row spread"><h2 id="mc-title">Pre-flight</h2><span id="mc-from" class="small muted"></span></div>
        <p id="mc-conn" class="hint" hidden></p>
        <ol id="mc-items" class="mc-items"></ol>
      </div>
      <section class="panel pm-detail" id="mc-pmd" hidden aria-labelledby="pmd-h" tabindex="-1"></section>
      <div class="mc-side">
        <div class="panel" id="mc-robot"><h3 data-tip="match.robot">The robot now</h3><div id="mc-robot-body" class="small"></div></div>
        <div class="panel" id="mc-batt"><h3 data-tip="match.battery">Battery</h3><div id="mc-batt-body"></div></div>
        <section class="panel pm" id="mc-pm" hidden aria-labelledby="pm-h">
          <div class="pm-head">
            <h3 id="pm-h" data-tip="match.after">After the match: what the logs say</h3>
            <button class="btn small primary" id="pm-pull" data-tip="match.after-pull">Pull now</button>
          </div>
          <div class="pm-ctl">
            <div class="seg" role="group" aria-label="Read the logs from">
              <button data-src="robot" data-tip="match.after-robot">The robot</button>
              <button data-src="folder" data-tip="match.after-folder">Log folder</button></div>
            <label class="small" data-tip="match.after-n">Last <select id="pm-n"><option>3</option><option>5</option><option>8</option><option>12</option></select> matches</label>
          </div>
          <p id="pm-status" class="small muted pm-status" role="status" aria-live="polite"></p>
          <div class="seg pm-views" role="group" aria-label="Show">
            <button data-view="fix" data-tip="match.after-view-fix">To fix <span class="pm-vn" id="pm-vn-fix"></span></button>
            <button data-view="trends" data-tip="match.after-view-trends">Trends <span class="pm-vn" id="pm-vn-trends"></span></button>
            <button data-view="acute" data-tip="match.after-view-acute">Hits and jams <span class="pm-vn" id="pm-vn-acute"></span></button>
          </div>
          <div id="pm-body"></div>
        </section>
        <div class="panel"><h3 data-tip="match.notes"><label for="mc-notes" id="mc-notes-label">Notes</label></h3>
          <textarea id="mc-notes" data-tip="match.notes" rows="4" placeholder="What the driver felt, what broke, what to fix before the next match"></textarea></div>
      </div>
    </div>`;

  // ---------------------------------------------------------------- what the robot says, item by item
  function liveOf(k) {
    const L = App.live || {}, live = L.live;
    if (k === "pit") return pitState();
    if (k === "log") return logRead ? { ok: true, text: "read: " + logRead } : { ok: null, text: "pull the logs (right)" };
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
      return v >= 12.7 ? { ok: true, text: `${fmt(v, 1)} V at rest` } : { ok: false, text: `${fmt(v, 1)} V at rest: swap it` };
    }
    if (k === "motors") {
      const rows = live.motors || [];
      if (!rows.length) return { ok: null, text: "no motor data yet" };
      const broken = rows.filter(m => m.flags), hot = rows.filter(m => m.stage && m.stage !== "OK");
      if (broken.length) return { ok: false, text: `${broken.length} broken now: ${broken.map(m => m.name).join(", ")}`, go: "motors" };
      if (hot.length) return { ok: false, text: hot.map(m => `${m.name}: ${m.stage}`).join(", "), go: "motors" };
      return { ok: true, text: words.motors };
    }
    if (k === "checks") {
      const f = L.flags || [];
      return f.length ? { ok: false, text: f[0].text + (f.length > 1 ? ` (and ${f.length - 1} more)` : ""), sym: f[0].symptom } : { ok: true, text: words.checks };
    }
    if (k === "controller") {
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
    const done = isDone(it);
    return `<label class="mc-row${sub ? " sub" : ""}${done ? " done" : ""}" data-row="${esc(it.id)}">
      <input type="checkbox" data-id="${esc(it.id)}"${done ? " checked" : ""}>
      <span class="mc-text">${esc(it.text)}</span>${it.live ? liveChip(it.live) : ""}</label>`;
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
    if (kind === "fresh") return `<div class="mc-batt row">${next ? `Next to use: <b>Battery ${esc(next)}</b>.` : ""}
      <button class="btn small" data-batt-pick data-tip="match.pick">Which battery is in…</button> ${beak("beak_new", 107)}</div>`;
    return `<div class="mc-batt row">Old: ${inNow ? `Battery ${esc(inNow)}` : "?"} ${beak("beak_in", 100)}
      New: ${cur.battery_new ? `<b>Battery ${esc(cur.battery_new)}</b>` : next ? `Battery ${esc(next)} is next` : ""} <button class="btn small" data-batt-pick data-tip="match.pick">Which battery is in…</button> ${beak("beak_new", 107)}</div>`;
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
    const html = `<p class="small">${b.id ? `In now: <b>Battery ${esc(b.id)}</b>` : "Which battery is in: not said yet."}
      ${b.rest_v ? ` · ${fmt(b.rest_v, 2)} V at rest` : ""}</p>
      ${b.next ? `<p class="small">Next to use: <b>Battery ${esc(b.next.id)}</b>, ${esc(b.next.why)}</p>` : ""}
      <div class="row"><button class="btn small" id="mc-batt-open" data-tip="match.pick">Which battery is in…</button></div>`;
    const box = $("#mc-batt-body", root);
    if (box.dataset.html === html) return;
    box.dataset.html = html;
    box.innerHTML = html;
    $("#mc-batt-open", root).onclick = () => Battery.open();
  }

  // ---------------------------------------------------------------- After the match (decision 310)
  // The robot's last matches read for what needs fixing: each trouble with how often it came in each
  // match, its trend, its evidence and where that came from, where to look, and its causes, common
  // first. The logs come off the robot by themselves when it is back, connected and disabled.
  let pm = null, pmBusy = false, pmPulledAt = 0, pmPoll = null, pmMsg = "", pmOpen = null, pmLoading = false;
  let pmSource = "robot", pmN = 5, pmView = "fix";
  try {
    pmSource = localStorage.getItem("slothtune.pm.source") || "robot";
    pmN = +localStorage.getItem("slothtune.pm.n") || 5;
    pmView = localStorage.getItem("slothtune.pm.view") || "fix";
  } catch (e) { /* storage blocked */ }
  const TREND = { worse: "Getting worse", new: "New", every: "Every match", again: "Again", better: "Getting better", once: "Once", gone: "Gone lately" };
  const DIR = { worse: "Worse", better: "Better", steady: "Steady" };
  const LEVEL = { bad: ["Fix", "error"], warn: ["Check", "warn"], info: ["Note", "info"] };
  const logFolder = () => { try { return localStorage.getItem("slothtune.logfolder") || ""; } catch (e) { return ""; } };
  // "Qual 12" -> Q12, "Practice 3" -> P3; a time stays a time.
  const short = l => { const m = /^(Practice|Qual|Elim) (\d+)$/.exec(l || ""); return m ? m[1][0] + m[2] : (/(\d+:\d\d)/.exec(l || "") || [, l])[1]; };
  const pmStatus = (html, cls) => { const s = $("#pm-status", root); s.className = "small pm-status " + (cls || "muted"); s.innerHTML = html; };

  function paintLog() {
    const show = phase === "post";
    $(".mc", root).classList.toggle("post", show);
    setHidden($("#mc-pm", root), !show);
    if (!show) { closeIssue(); return; }
    $$("[data-src]", root).forEach(b => { const on = b.dataset.src === pmSource; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
    $$("[data-view]", root).forEach(b => { const on = b.dataset.view === pmView; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
    $("#pm-n", root).value = String(pmN);
    $("#pm-pull", root).hidden = pmSource !== "robot";
    if (!pm && !pmLoading) loadReport(); else paintReport();
  }

  async function loadReport() {
    const q = new URLSearchParams({ source: pmSource, n: pmN });
    if (pmSource === "folder") {
      if (!logFolder()) { pm = null; paintReport(); return; }
      q.set("folder", logFolder());
    }
    pmLoading = true;
    paintReport();
    try { pm = await App.api("/api/postmatch?" + q); } catch (e) { pm = { ok: false, error: String(e.message || e) }; }
    pmLoading = false;
    logRead = pm && pm.ok !== false && pm.matches && pm.matches.length ? `the last ${pm.matches.length} match${pm.matches.length === 1 ? "" : "es"}` : null;
    paintReport();
    update();
  }

  function cells(counts, n) {
    if (!counts) return `<span class="pm-across" style="grid-column: span ${n}">across the logs</span>`;
    return counts.map((c, i) => `<span class="pm-c${c ? " on" : ""}" aria-label="${esc(pm.matches[i].label)}: ${c || "none"}">${c || ""}</span>`).join("");
  }

  function issueRow(x, i) {
    const [word, cls] = LEVEL[x.level] || LEVEL.warn;
    return `<li><button class="pm-row${pmOpen === i ? " on" : ""}" data-pm="${i}" aria-expanded="${pmOpen === i}" data-tip="match.after-issue">
      <span class="level ${cls}">${word}</span><span class="pm-title">${esc(x.title)}</span>
      <span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>${cells(x.counts, pm.matches.length)}</button></li>`;
  }

  function paintReport() {
    const body = $("#pm-body", root);
    if (!body || phase !== "post") return;
    if (pmLoading) {
      pmStatus(`Reading the last ${pmN} matches: a few seconds each, the first time.`);
      body.innerHTML = `<ul class="pm-list" aria-hidden="true">${"<li><span class=\"pm-skel\"></span></li>".repeat(4)}</ul>`;
      return;
    }
    if (pmSource === "folder" && !logFolder()) {
      pmStatus("");
      body.innerHTML = `<p class="small">Pick the folder the logs are in (a USB stick from the robot, or AdvantageScope's downloads) in Runs, Match logs, once.</p>
        <button class="btn small" id="pm-runs">Open Runs</button>`;
      $("#pm-runs", root).onclick = () => App.show("runs");
      return;
    }
    if (!pm) { body.innerHTML = ""; return; }
    if (pm.ok === false) { pmStatus(esc(pm.error || "Couldn't read the logs."), "bad-t"); body.innerHTML = ""; return; }
    const ms = pm.matches || [];
    const from = pmSource === "robot" ? "the robot's logs, copied to this laptop"
      : `<span data-tip-text="${esc(logFolder())}">the folder ${esc(logFolder().split(/[\\/]/).filter(Boolean).pop() || logFolder())}</span>`;
    if (!pmBusy) pmStatus(ms.length ? `${ms.length} match${ms.length === 1 ? "" : "es"} read, ${esc(ms[0].label)} to ${esc(ms[ms.length - 1].label)}, from ${from}.${pmMsg ? " " + esc(pmMsg) : ""}`
      : (pmMsg ? esc(pmMsg) : ""));
    if (!ms.length) {
      body.innerHTML = pmSource === "robot"
        ? `<p class="small">No match logs from ${esc(pm.robot || "this robot")} on this laptop yet. Connect to the robot and disable it: Sloth Tune copies its newest logs by itself. Or press Pull now.</p>`
        : `<p class="small">No .wpilog files in that folder.</p>`;
      return;
    }
    const all = pm.issues || [];
    const idx = x => all.indexOf(x);
    const gone = all.filter(x => x.trend === "gone");
    const fix = all.filter(x => x.trend !== "gone" && x.level === "bad");
    const watch = all.filter(x => x.trend !== "gone" && x.level !== "bad");
    const tr = pm.trends || [], ac = pm.acute || [];
    $("#pm-vn-fix", root).textContent = fix.length + watch.length || "";
    $("#pm-vn-trends", root).textContent = tr.filter(r => r.dir === "worse").length || "";
    $("#pm-vn-acute", root).textContent = ac.length || "";
    const head = (lead, cls) => `<div class="pm-cols${cls || ""}" style="--n:${ms.length}" aria-hidden="true"><span></span><span class="small muted">${lead}</span><span></span>
      ${ms.map(m => `<span class="pm-mh">${esc(short(m.label))}</span>`).join("")}</div>`;
    if (pmView === "trends") { body.innerHTML = paintTrends(ms, tr, head); return; }
    if (pmView === "acute") { body.innerHTML = paintAcute(ms, ac); wireAcute(body); return; }
    const group = (title, tip, xs) => xs.length ? `<h4 ${tip}>${title} <span class="muted">${xs.length}</span></h4>
      <ul class="pm-list" style="--n:${ms.length}">${xs.map(x => issueRow(x, idx(x))).join("")}</ul>` : "";
    const clean = pm.clean || [], cant = pm.cant_see || [];
    body.innerHTML = (all.length ? head("oldest to newest") : `<div class="callout good small">Nothing to fix from the logs of the last ${ms.length} match${ms.length === 1 ? "" : "es"}. Still do the Post-flight checks: the logs can't see everything.</div>`)
      + group("Fix before the next match", 'data-tip="match.after-fix"', fix) + group("Keep an eye on", 'data-tip="match.after-watch"', watch)
      + group("Gone lately", 'data-tip="match.after-gone"', gone)
      + (clean.length ? `<details class="pm-more"><summary>Checked and clean <span class="muted">${clean.length}</span></summary><ul class="small">${clean.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>` : "")
      + (cant.length ? `<details class="pm-more"><summary>What the logs can't see</summary><ul class="small">${cant.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>` : "")
      + (pm.unreadable && pm.unreadable.length ? `<p class="small warn-t">Couldn't read: ${esc(pm.unreadable.join("; "))}</p>` : "");
    $$("[data-pm]", body).forEach(b => b.onclick = () => (pmOpen === +b.dataset.pm ? closeIssue() : openIssue(+b.dataset.pm)));
    if (pmOpen != null && !all[pmOpen]) closeIssue();
  }

  // Trends: each number match by match, the newest against the middle of the ones before it.
  const num = v => v == null ? "" : Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? (Number.isInteger(v) ? String(v) : v.toFixed(1)) : (Number.isInteger(v) ? String(v) : v.toFixed(Math.abs(v) < 1 ? 2 : 1));
  function paintTrends(ms, rows, head) {
    if (!rows.length) return `<p class="small">Nothing to follow yet: these logs carry no numbers Sloth Tune reads.</p>`;
    const row = r => `<li class="pm-trow t-${r.dir || "none"}" data-tip-text="${esc(r.label)}${r.unit ? ` (${esc(r.unit)})` : ""}, oldest to newest: ${r.values.map(v => v == null ? "not logged" : num(v)).join(", ")}.${r.dir ? ` The newest against the matches before it: ${esc((DIR[r.dir] || "").toLowerCase())}.` : " More or fewer is neither worse nor better by itself."}">
      <span class="pm-tl">${esc(r.label)}${r.unit ? ` <span class="muted">${esc(r.unit)}</span>` : ""}</span>
      <span class="pm-dir d-${r.dir || "none"}">${esc(DIR[r.dir] || "")}</span>
      ${r.values.map((v, i) => `<span class="pm-v${i === r.values.length - 1 ? " last" : ""}">${esc(num(v))}</span>`).join("")}</li>`;
    const motors = rows.filter(r => r.motor), robot = rows.filter(r => !r.motor);
    return `${head("oldest to newest", " pm-tcols")}<h4>The robot</h4><ul class="pm-list pm-tlist" style="--n:${ms.length}">${robot.map(row).join("")}</ul>
      <h4>Motors that changed</h4>${motors.length ? `<ul class="pm-list pm-tlist" style="--n:${ms.length}">${motors.map(row).join("")}</ul>`
        : `<p class="small muted">None: every motor's wiring, effort and heat held steady (or isn't logged).</p>`}
      <p class="small muted">Each number's newest match against the middle of the ones before it. A motor that held steady isn't listed.</p>`;
  }

  // Hits and jams: each one, newest match first, with what went wrong in the seconds after it.
  function paintAcute(ms, ac) {
    if (!ac.length) return `<div class="callout good small">No hard hits or jams in the last ${ms.length} match${ms.length === 1 ? "" : "es"}.</div>
      <p class="small muted">A hard hit: the robot lost speed in an instant without the driver asking. A jam: a mechanism or steering motor powered and pulling current, but not turning.</p>`;
    const by = {};
    ac.forEach(a => (by[a.match] = by[a.match] || []).push(a));
    return Object.keys(by).map(m => `<h4>${esc(m)} <span class="muted">${by[m].length}</span></h4><ul class="pm-acute">${by[m].map(a => `
      <li class="${a.suspect ? "sus" : ""}"><div class="pm-ah"><span class="level ${a.suspect ? "error" : a.kind === "jam" ? "warn" : "info"}">${a.suspect ? "Damage?" : a.kind === "jam" ? "Jam" : "Hit"}</span>
        <span class="small muted">${esc(a.when)}</span>${a.suspect ? `<button class="btn small" data-dmg="${esc((a.parts || []).slice(0, 3).join(", ") || "the robot")}">What to check</button>` : ""}</div>
        <p>${esc(a.text)}</p>${a.after && a.after.length ? `<p class="small bad-t">Then: ${esc(a.after.join("; "))}</p>` : ""}</li>`).join("")}</ul>`).join("")
      + `<p class="small muted">Something that goes wrong within 5 seconds of a hit or jam is marked Damage?: what was hit may be loose, bent or broken.</p>`;
  }

  function wireAcute(body) {
    $$("[data-dmg]", body).forEach(b => b.onclick = () => {
      const i = (pm.issues || []).findIndex(x => x.key === "damage:" + b.dataset.dmg);
      if (i >= 0) openIssue(i);
    });
  }

  $$("[data-view]", root).forEach(b => b.onclick = () => {
    pmView = b.dataset.view;
    try { localStorage.setItem("slothtune.pm.view", pmView); } catch (e) { /* storage blocked */ }
    closeIssue(); paintLog();
  });

  const LIKE = { "common": "Common", "less common": "Less common", "rare": "Rare" };
  function openIssue(i) {
    const x = pm && (pm.issues || [])[i];
    if (!x) return;
    pmOpen = i;
    const ms = pm.matches;
    const [word, cls] = LEVEL[x.level] || LEVEL.warn;
    const ev = (x.evidence || []).map(e => {
      const src = (e.items[0] || {}).source || "";
      return `<div class="pmd-ev"><div class="pmd-evh"><b>${esc(e.match)}</b><span class="pm-src" data-tip-text="Where this came from">${esc(src)}</span>
        ${e.count > 1 ? `<span class="small muted">${e.count} times</span>` : ""}</div>
        <ul>${e.items.map(it => `<li>${esc(it.text)}${it.source !== src ? ` <span class="pm-src">${esc(it.source)}</span>` : ""}</li>`).join("")}
        ${e.more ? `<li class="muted">and ${e.more} more like it</li>` : ""}</ul></div>`;
    }).join("");
    const causes = (x.causes || []).map(c => `<li><div class="pmd-ch"><span class="pm-like l-${c.likely.replace(" ", "-")}">${esc(LIKE[c.likely] || c.likely)}</span><b>${esc(c.cause)}</b></div>
      ${c.check ? `<p><span class="pmd-k">Check</span>${esc(c.check)}</p>` : ""}${c.fix ? `<p><span class="pmd-k">Fix</span>${esc(c.fix)}</p>` : ""}</li>`).join("");
    const learn = (x.learn || []).filter(id => Learn.L && Learn.L[id]).map(id => Learn.term(id, Learn.L[id].title)).join(" · ");
    const d = $("#mc-pmd", root);
    d.innerHTML = `<div class="pmd-top"><span class="level ${cls}">${word}</span><span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>
        ${x.worst ? `<span class="small muted">${esc(x.worst)}</span>` : ""}<button class="btn small" id="pmd-x" data-tip="match.after-close">Back to the checklist</button></div>
      <h2 id="pmd-h">${esc(x.title)}</h2>
      ${x.counts ? `<div class="pmd-strip" style="--n:${ms.length}">${x.counts.map((c, k) => `<span class="pm-c${c ? " on" : ""}">${c || ""}</span><span class="pmd-ml">${esc(short(ms[k].label))}</span>`).join("")}</div>` : ""}
      <p class="small">${esc(x.trend_text || "")}</p>
      <div class="pmd-cols">
        <div><h3>What it means</h3><p>${esc(x.what || "")}</p>
          ${x.where && x.where.length ? `<h3>Where to look</h3><ul class="pmd-where">${x.where.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
          <h3>The evidence <span class="small muted">newest match first</span></h3>${ev}</div>
        <div><h3>Possible causes <span class="small muted">most likely first</span></h3><ol class="pmd-causes">${causes}</ol>
          ${learn ? `<p class="small">Learn: ${learn}</p>` : ""}
          ${x.symptom ? `<button class="btn small" id="pmd-tr">Troubleshoot it step by step</button>` : ""}</div>
      </div>`;
    setHidden($("#mc-list", root) || $(".mc-list", root), true);
    setHidden(d, false);
    $(".mc", root).classList.add("pm-open");
    $("#pmd-x", d).onclick = closeIssue;
    const tr = $("#pmd-tr", d);
    if (tr) tr.onclick = () => { App.show("trouble"); Trouble.open(x.symptom); };
    paintReport();
    d.scrollTop = 0;
    d.focus({ preventScroll: true });
  }

  function closeIssue() {
    const was = pmOpen;
    pmOpen = null;
    const d = $("#mc-pmd", root);
    if (!d || d.hidden) return;
    setHidden(d, true);
    setHidden($(".mc-list", root), false);
    $(".mc", root).classList.remove("pm-open");
    paintReport();
    const b = $(`[data-pm="${was}"]`, root);
    if (b) b.focus({ preventScroll: true });
  }

  // The logs come off a robot that is back, connected and disabled: at most every 2 minutes by
  // itself, and never while it is enabled (the server refuses that too).
  function maybeAutoPull() {
    if (phase !== "post" || pmSource !== "robot" || pmBusy) return;
    const live = (App.live || {}).live;
    if (!App.connected() || !live || live.mode !== "DISABLED" || Date.now() - pmPulledAt < 120000) return;
    pull();
  }

  async function pull() {
    pmBusy = true;
    pmPulledAt = Date.now();
    pmStatus("Finding the robot…");
    $("#pm-pull", root).disabled = true;
    let r;
    try { r = await App.api("/api/postmatch/pull", { n: pmN, typed: (($("#team") || {}).value || "").trim() }); } catch (e) { r = { ok: false, error: String(e.message || e) }; }
    if (!r.ok) { pmBusy = false; $("#pm-pull", root).disabled = false; pmStatus(esc(r.error || "Couldn't reach the robot."), "warn-t"); return; }
    watchPull();
  }

  function watchPull() {
    clearTimeout(pmPoll);
    pmPoll = setTimeout(async () => {
      let p = {};
      try { p = (await App.api("/api/postmatch/pull")).pull || {}; } catch (e) { p = { state: "error", error: String(e.message || e) }; }
      if (p.state === "finding" || p.state === "pulling") {
        pmStatus(p.file ? `Copying ${esc(p.file)} from the robot: ${p.total ? Math.round(100 * p.done / p.total) : 0}% of ${fmt((p.total || 0) / 1e6, 1)} MB. Keep it on.`
          : "Copying the logs from the robot…");
        watchPull();
        return;
      }
      pmBusy = false;
      $("#pm-pull", root).disabled = false;
      if (p.state === "error") { pmStatus(esc(p.error || "The copy failed."), "warn-t"); return; }
      pmMsg = (p.result || {}).message || "";
      await loadReport();
    }, 700);
  }

  $$("[data-src]", root).forEach(b => b.onclick = () => {
    pmSource = b.dataset.src;
    try { localStorage.setItem("slothtune.pm.source", pmSource); } catch (e) { /* storage blocked */ }
    pm = null; pmMsg = ""; closeIssue(); paintLog();
  });
  $("#pm-n", root).onchange = e => {
    pmN = +e.target.value || 5;
    try { localStorage.setItem("slothtune.pm.n", String(pmN)); } catch (e2) { /* storage blocked */ }
    pm = null; closeIssue(); paintLog();
  };
  $("#pm-pull", root).onclick = () => pull();
  root.addEventListener("keydown", e => { if (e.key === "Escape" && pmOpen != null) { e.stopPropagation(); closeIssue(); } });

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
    paintItems(); paintBattery(); paintLog(); paintHistory(); update();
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
    return { ok: p.env === "SIM" ? null : true, pit: true,
      text: `${ran.length} passed${warn.length ? ` (${warn.length} to look at)` : ""}${skipped ? `, ${skipped} skipped` : ""}${where}` };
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
    if (App.readonly()) { App.toast("This robot's code has no Sloth Tune library: the pit test needs it."); return; }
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
    const body = { phase, match: cur.match, total: all.length, done: all.filter(isDone).map(x => x.id),
      open: all.filter(x => !isDone(x)).map(x => x.text), notes: cur.notes,
      battery_in: cur.battery_in || (battery && battery.id) || "", battery_new: cur.battery_new || "",
      beak_in: cur.beak_in, beak_new: cur.beak_new, pit: cur.pit || null };
    const r = await App.api("/api/matchcheck/save", body);
    if (r.ok === false) { App.toast(r.error || "Not saved."); return; }
    data.history = r.history;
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

  let shown = false, last = 0;
  App.on("tab", t => { shown = t === "match"; if (shown) { pm = null; load(); } });
  App.on("live", () => {
    if (!shown || !data) return;
    const now = Date.now();
    if (now - last < 400) return;   // the live feed comes ten times a second; the list needs two
    last = now;
    update();
    maybeAutoPull();
    if (now - battAt > 5000) refreshBattery();   // a swap in the picker shows here within 5 s
  });
  return { open: () => App.show("match"), load };
})();
