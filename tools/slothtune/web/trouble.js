// Troubleshoot tab: pick what you see; answer one question at a time; the tool fills in what it
// already knows from the config and the live robot.
"use strict";

const Trouble = (() => {
  const root = $("#tab-trouble");
  let symptoms = [], current = null, answers = [];
  // The four causes (diagnose.CAUSES): Group by cause's headers, for mentors (decision 119).
  let causes = [];
  // The flow chart's start (decision 118): "What is the robot doing?", its branches, the tiers' names.
  let entry = [], tierNames = {}, openBranch = null;
  // The Status lights view: which device, and the symptom it was opened from (to go back to).
  let lightsDevice = "SPARK MAX", lightsFrom = null, lightsNow = "";
  let lightsReturn = null;   // the open problem and its answers, while its Status lights are shown

  async function list() {
    const r = await App.api("/api/symptoms");
    symptoms = r.symptoms || [];
    groupNames = r.groups || groupNames;
    causes = r.causes || [];
    entry = r.entry || []; tierNames = Object.fromEntries((r.tiers || []).map(t => [t.tier, t.name]));
    if (!current) paintList();
  }

  // The problems, grouped by the kind of problem or by the device or system: a problem sits in every
  // group it belongs to. The groups down the left, the chosen group's problems beside them; each
  // card names its groups the other way, so a problem filed under one thing shows what else it is.
  let groupBy = "issues", cat = "all", groupNames = { issues: [], devices: [] };
  try {
    const g = JSON.parse(localStorage.getItem("slothtune.trouble.groups") || "{}");
    if (g.by === "devices" || g.by === "causes") groupBy = g.by;
    if (typeof g.cat === "string") cat = g.cat;
  } catch (e) { /* no storage */ }
  const saveGroups = () => { try { localStorage.setItem("slothtune.trouble.groups", JSON.stringify({ by: groupBy, cat })); } catch (e) { /* no storage */ } };
  const OTHER = { issues: "devices", devices: "issues", causes: "issues" };
  const groupName = (by, k, short) => { const g = (groupNames[by] || []).find(x => x[0] === k); return g ? g[short ? 2 : 1] : k; };
  // An icon for each group (diagnose.ISSUES, DEVICES, CAUSES): line drawings in the text's color, so
  // a card says at a glance what kind of problem it is and what it involves. "power" is both a kind
  // of problem (cuts out, browns out) and a device group (battery, PDH): the same bolt for both.
  const CAT_ICON = {
    connect: "M2 6a9 9 0 0 1 12 0M4.5 8.5a5 5 0 0 1 7 0M8 12h0M2.5 2.5l11 11",
    direction: "M3 5h9l-2.5-2.5M12 5l-2.5 2.5M13 11H4l2.5-2.5M4 11l2.5 2.5",
    shaky: "M1 8l2-4 2 8 2-8 2 8 2-8 2 8 2-4",
    weak: "M2.5 12a5.5 5.5 0 1 1 11 0M8 12 4.8 8.6M2.5 12h11",
    power: "M9.5 1.5 4 9h4l-1.5 5.5L12 7H8z",
    accuracy: "M8 2a6 6 0 1 1 0 12A6 6 0 1 1 8 2M8 5a3 3 0 1 1 0 6A3 3 0 1 1 8 5M8 8h0",
    network: "M2 6a9 9 0 0 1 12 0M4.5 8.5a5 5 0 0 1 7 0M8 12h0",
    controller: "M4.5 4.5h7v7h-7zM6.5 1.5v3M9.5 1.5v3M6.5 11.5v3M9.5 11.5v3M1.5 6.5h3M1.5 9.5h3M11.5 6.5h3M11.5 9.5h3",
    can: "M1 6h14M1 10h14M4 6v4M8 6v4M12 6v4",
    drive: "M8 2a6 6 0 1 1 0 12A6 6 0 1 1 8 2M8 6.2a1.8 1.8 0 1 1 0 3.6A1.8 1.8 0 1 1 8 6.2M8 2v4.2M8 9.8V14M2 8h4.2M9.8 8H14",
    steer: "M13 8a5 5 0 1 1-1.5-3.6M12 1.5v3h-3",
    gyro: "M8 2a6 6 0 1 1 0 12A6 6 0 1 1 8 2M10.5 5.5 9 9l-3.5 1.5L7 7z",
    joysticks: "M4.5 5h7a3.5 3.5 0 0 1 3.5 3.5v.5a2.5 2.5 0 0 1-4.6 1.4L10 10H6l-.4.4A2.5 2.5 0 0 1 1 9v-.5A3.5 3.5 0 0 1 4.5 5zM4.5 6.8v2.4M3.3 8h2.4M11 7.5h0M12.5 9h0",
    autos: "M2.5 13.5c4 0 3-6 6-6s2-5 5-5M2.5 13.5h0M13.5 2.5h0",
    mechanisms: "M1.5 14.5h13M4 14.5 7 7.5l6-3M7 7.5h0M13 4.5v3",
    settings: "M3.5 2v12M8 2v12M12.5 2v12M2 10h3M6.5 5.5h3M11 8.5h3",
    vision: "M1 8s2.5-5 7-5 7 5 7 5-2.5 5-7 5-7-5-7-5zM8 6a2 2 0 1 1 0 4A2 2 0 1 1 8 6",
    leds: "M6 12.5h4M6.5 14.5h3M8 1.5a4 4 0 0 1 2.5 7.1v2.4h-5V8.6A4 4 0 0 1 8 1.5z",
    ids: "M6 2 4.5 14M11.5 2 10 14M2.5 5.5h11M2 10.5h11",
    location: "M8 15s5-5 5-8.5a5 5 0 0 0-10 0C3 10 8 15 8 15zM8 5a1.5 1.5 0 1 1 0 3A1.5 1.5 0 1 1 8 5",
    inversion: "M4.5 2v12M2 11.5 4.5 14 7 11.5M11.5 14V2M9 4.5 11.5 2 14 4.5",
    calibration: "M1.5 11.5 11.5 1.5l3 3-10 10zM4.5 8.5l1.5 1.5M6.5 6.5l1 1M8.5 4.5l1.5 1.5",
  };
  const catIcon = k => CAT_ICON[k] ? `<svg class="cat-ic" viewBox="0 0 16 16" aria-hidden="true"><path d="${CAT_ICON[k]}"/></svg>` : "";
  // A card's groups: its kinds of problem, then the devices it involves, each with its icon.
  const cardCats = s => [...(s.issues || []).map(k => ["issues", k]), ...(s.devices || []).map(k => ["devices", k])]
    .map(([by, k]) => `<span class="cat cat-${by}">${catIcon(k)}${esc(groupName(by, k, true))}</span>`).join("");
  function symptomsHtml() {
    const G = groupNames[groupBy] || [];
    if (cat !== "all" && !G.some(g => g[0] === cat)) cat = "all";
    const S = symptoms.filter(s => cat === "all" || (s[groupBy] || []).includes(cat));
    const count = k => symptoms.filter(s => (s[groupBy] || []).includes(k)).length;
    const cats = [["all", "All problems", symptoms.length], ...G.map(g => [g[0], g[1], count(g[0])])].filter(c => c[2]);
    return `<div class="panel sym-browse">
      <nav class="sym-cats" aria-label="Groups">
        <div class="seg" role="group" aria-label="Group by">${[["issues", "Kind of problem"], ["devices", "Device or system"], ["causes", "Cause"]].map(([k, l]) =>
          `<button data-by="${k}" class="${groupBy === k ? "on" : ""}" aria-pressed="${groupBy === k}" data-tip="trouble.by-${k}">${l}</button>`).join("")}</div>
        <ul>${cats.map(([k, n, c]) => `<li><button data-cat="${esc(k)}" class="${cat === k ? "on" : ""}" aria-pressed="${cat === k}"><span class="cat-name">${catIcon(k)}${esc(n)}</span><span class="n">${c}</span></button></li>`).join("")}</ul>
      </nav>
      <div class="sym-pane">
        <h3>${esc(cat === "all" ? "All problems" : groupName(groupBy, cat))} <span class="muted small">${S.length}</span></h3>
        ${groupBy === "causes" && cat !== "all" ? (c => c ? `<p class="small">${esc(c.what)}</p><p class="small muted">Where: ${esc(c.where)}</p>` : "")(causes.find(x => x.id === cat)) : ""}
        <div class="symptoms">${S.map(s => `<button class="symptom" data-id="${esc(s.id)}" data-tip="trouble.sym.${esc(s.id)}" data-quiet>
          <span class="t">${esc(s.title)}</span><span class="d">${esc(s.looks_like)}</span>
          <span class="g">${cardCats(s)}</span></button>`).join("")}</div>
      </div></div>`;
  }

  // The files' own evidence for each cause, and whether the robot runs these files (/api/causes):
  // read when the view opens and on Check again, not on every repaint.
  let causeStates = null, causeLoading = false;
  async function loadCauses() {
    causeLoading = true;
    try { causeStates = await App.api("/api/causes"); } catch (e) { causeStates = { ok: false, error: String(e.message || e) }; }
    causeLoading = false;
    if (homeView === "symptoms" && !current && $(".ts-entry", root)) repaintKeepingFocus();
  }
  function lintStrip() {
    if (!causeStates) return `<p class="hint">Checking the files…</p>`;
    if (!causeStates.ok) return `<div class="callout warn">${esc(causeStates.error || "Couldn't check the files.")}</div>`;
    // Each chip says its result in words before the cause: a cause is named as the fault ("A CAN ID in
    // the wrong module file"), so a tick beside the bare name read as "yes, that fault is here". The
    // words are what a screen reader hears too; the symbol is only for the eye.
    const LEAD = { ok: "None found", warn: "Maybe", bad: "Found", idle: "Not checked" };
    const lower = s => s.charAt(0).toLowerCase() + s.slice(1);
    const chip = (st, text) => `<span class="chip verdict" data-state="${st}"><span aria-hidden="true">${Verdict.GLYPH[st]}</span> ${esc(text)}</span>`;
    const d = causeStates.deployed || {}, ds = d.state || "idle";
    const DEPLOYED = { ok: "Checked: the robot runs these files", bad: "Found: the robot runs other CAN IDs",
      warn: "Maybe: the robot runs other files", idle: "Not checked: whether the robot runs these files" };
    const found = [...causeStates.causes.flatMap(c => c.found), ...(d.found || [])];
    return `<div class="tr-lint" role="group" aria-label="What the files show">
        <span class="small muted" data-tip="trouble.lint">In the files:</span>
        ${causeStates.causes.map(c => chip(c.state, `${LEAD[c.state] || LEAD.idle}: ${lower(c.name)}`)).join("")}
        ${chip(ds, DEPLOYED[ds] || DEPLOYED.idle)}
        <button class="btn small" id="tr-lint-again" data-tip="trouble.lint-again">Check again</button></div>
      ${found.length ? `<ul class="small tr-lint-found">${found.map(f => `<li>${esc(f)}</li>`).join("")}</ul>`
        : `<p class="small muted">${esc(d.text || "")} A clean file can still hide a swapped cable: the hand checks find that.</p>`}`;
  }

  // "What is the robot doing?": a branch for each kind of trouble; one with several problems lists
  // them to choose from. The grouped list below it still has every problem.
  // Run diagnostics (decision 123): the tool checks everything it can see at once (the network
  // check afresh, the robot's files, the robot's own live checks) and lists what looks wrong, each
  // finding opening the problems it shows up in at the check that failed. Kept until run again.
  let diag = null, diagBusy = false;
  const SOURCE = { files: "in the robot's files", robot: "the robot, live", network: "the network check", log: "the match log" };
  async function runDiagnostics(file) {
    diagBusy = true;
    paintList();
    try { diag = await (typeof file === "string" ? App.api("/api/diagnostics/log", { file }) : App.api("/api/diagnostics", {})); }
    catch (e) { diag = { ok: false, error: String(e.message || e) }; }
    diagBusy = false;
    causeStates = null;   // the files strip reads them again too
    if (homeView === "symptoms" && !current) {
      paintList();
      const h = $("#ts-diag-h", root);
      if (h) h.focus();
    }
  }
  // Run diagnostics on a match log (decision 126): the log replayed through the same live checks.
  async function pickLog() {
    let folder = "";
    try { folder = localStorage.getItem("slothtune.logfolder") || ""; } catch (e) { /* storage blocked */ }
    App.modal(`<h2>Run diagnostics on a match log</h2>
      <p>The log is played back through the robot's live checks, loop by loop, with the robot's files. Use it after a match, when the robot isn't here.</p>
      <div class="row"><label class="row small" data-tip="runs.folder">Log folder <input id="tl-folder" value="${esc(folder)}" placeholder="USB stick or AdvantageScope downloads"></label>
        <button class="btn" id="tl-go" data-tip="runs.list">List logs</button></div>
      <div id="tl-list" class="ts-loglist"></div>
      <div class="row"><button class="btn" id="tl-cancel">Cancel</button></div>`, box => {
      $("#tl-cancel", box).onclick = () => App.closeModal();
      const list = async () => {
        const f = $("#tl-folder", box).value;
        try { localStorage.setItem("slothtune.logfolder", f); } catch (e) { /* storage blocked */ }
        const r = await App.api("/api/logs?folder=" + encodeURIComponent(f));
        const out = $("#tl-list", box);
        if (!r.ok) { out.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
        out.innerHTML = r.files.length ? r.files.slice(0, 12).map(x => `<button class="linkbtn" data-file="${esc(x.path)}" data-tip="trouble.diag-log-file" data-quiet>${esc(x.name)}</button>
          <span class="small muted">${new Date(x.mtime * 1000).toLocaleString()}</span>`).join("<br>") : `<p class="hint">No .wpilog files in that folder.</p>`;
        $$("[data-file]", out).forEach(b => b.onclick = () => { App.closeModal(); runDiagnostics(b.dataset.file); });
      };
      $("#tl-go", box).onclick = list;
      if (folder) list();
    });
  }
  function diagHtml() {
    const btn = `<button class="btn primary" id="ts-diag-run" data-tip="trouble.diag"${diagBusy ? " disabled" : ""}>${diagBusy ? "Checking…" : diag && !diag.log ? "Run diagnostics again" : "Run diagnostics"}</button>
      <button class="btn" id="ts-diag-log" data-tip="trouble.diag-log"${diagBusy ? " disabled" : ""}>From a log…</button>`;
    if (diagBusy) return `<div class="ts-diag"><div class="row">${btn}<span class="hint" role="status">Checking: the network check takes about 15 seconds; a log, a few.</span></div></div>`;
    if (!diag) return `<div class="ts-diag"><div class="row">${btn}<span class="hint">The tool checks everything it can see and suggests what might be wrong.</span></div></div>`;
    if (!diag.ok) return `<div class="ts-diag"><div class="row">${btn}</div><div class="callout warn">${esc(diag.error || "Couldn't run them.")}</div></div>`;
    const F = diag.findings || [];
    const netFailed = diag.net_error ? `<div class="callout warn">The network check didn't finish: ${esc(diag.net_error)}. Its faults aren't in this list; Check the networks runs it again.</div>` : "";
    const L = diag.log;
    const when = L ? `${esc(L.name)}: ${esc(L.about)}${L.simulated ? " A simulator wrote it: its motors aren't real ones." : ""}`
      : `At ${esc(diag.when)}${diag.connected ? ", with the robot" : ", no robot connected: the files and this laptop only"}.`;
    return `<div class="ts-diag"><div class="row">${btn}<span class="small muted">${when}</span></div>
      ${netFailed}
      <h3 id="ts-diag-h" tabindex="-1">${F.length ? `What might be wrong: ${F.length} finding${F.length === 1 ? "" : "s"}, easiest first` : "Nothing the tool can see looks wrong."}</h3>
      ${F.length ? `<ol class="ts-finds">${F.map(f => `<li class="ts-find">
          <div>${Verdict.html(f.state, esc(f.evidence.join("; ")))} <span class="small muted">${esc(SOURCE[f.source] || "")}${f.at_s != null ? `, from ${fmt(f.at_s, 1)} s` : ""} · tier ${f.tier}</span></div>
          ${f.cause ? `<div class="small">${esc(f.cause)}</div>` : ""}
          ${f.fix ? `<div class="small"><b>Fix:</b> ${esc(f.fix)}</div>` : ""}
          ${f.problems.length ? `<div class="small">Shows up as: ${f.problems.map(p => `<button class="linkbtn" data-open="${esc(p.id)}" data-tip="trouble.diag-open" data-quiet>${esc(p.title)}</button>`).join(" · ")}</div>` : ""}
        </li>`).join("")}</ol>` : ""}
      <p class="small muted">It can't see a loose plug, a wire in the wrong terminal or a slipping pulley: those are the checks a person answers in each problem.${diag.connected ? "" : " Connect to the robot for its own checks too."}</p></div>`;
  }

  function entryHtml() {
    if (!entry.length) return "";
    const title = id => (symptoms.find(x => x.id === id) || {});
    const br = entry.find(b => b.key === openBranch);
    if (!causeStates && !causeLoading) loadCauses();
    return `<div class="panel ts-entry"><h3 data-tip="trouble.entry">Start here</h3>
      <div class="ts-files">${lintStrip()}</div>
      ${diagHtml()}
      <div class="ts-branches">${entry.map(b => `<div class="ts-branch-card"><button class="ts-branch${b.key === openBranch ? " on" : ""}" data-branch="${esc(b.key)}"
          aria-expanded="${b.symptoms.length > 1 ? b.key === openBranch : "false"}"><span class="t">${esc(b.label)}</span><span class="d">${esc(b.looks_like)}</span></button>${
          // Decision 156: on a screen tall enough (style.css), each branch lists its problems under it,
          // each one a way straight in, instead of empty space below nine short cards.
          // The first four, most common first; a longer branch says how many more and opens its list.
          b.symptoms.length > 1 ? `<ul class="ts-branch-sx" aria-label="${esc(b.label)}: its problems">${b.symptoms.slice(0, 4).map(id =>
            `<li><button class="linkbtn" data-open="${esc(id)}" data-tip="trouble.sym.${esc(id)}" data-quiet>${esc(title(id).title || id)}</button></li>`).join("")}${
            b.symptoms.length > 4 ? `<li><button class="linkbtn" data-branch="${esc(b.key)}" data-tip="trouble.more" data-quiet>${b.symptoms.length - 4} more…</button></li>` : ""}</ul>` : ""}</div>`).join("")}</div>
      ${br ? `<div class="symptoms ts-branch-list">${br.symptoms.map(id => { const x = title(id); return `<button class="symptom" data-id="${esc(id)}" data-tip="trouble.sym.${esc(id)}" data-quiet>
          <span class="t">${esc(x.title || id)}</span><span class="d">${esc(x.looks_like || "")}</span></button>`; }).join("")}</div>` : ""}
      <p class="small">None of these? <button class="linkbtn" data-home="all" data-tip="trouble.all">See all ${symptoms.length} problems, grouped</button></p></div>`;
  }

  // The first page shows one view at a time: Start here (the one way in), every problem grouped, the
  // robot's messages, or the status lights. Side by side, none fit a laptop screen, and Start here
  // beside the grouped list was two ways in to the same problems. The switch carries the messages'
  // count, red while an error keeps happening.
  let homeView = "symptoms";
  const LIST_VIEWS = ["symptoms", "all"];
  // On a laptop screen the problem views fit the work area, scrolling inside themselves (style.css
  // .ts-home), never the page.
  function paintList() {
    const on = k => `data-home="${k}" class="${homeView === k ? "on" : ""}" aria-pressed="${homeView === k}"`;
    root.innerHTML = `<div class="stack${LIST_VIEWS.includes(homeView) ? " ts-home" : ""}">
      <div class="panel ts-watch" id="ts-watch">${watchHtml(lastWatch)}</div>
      <div class="panel"><div class="row spread">
          <h2 data-tip="trouble.list">${{ symptoms: "What is the robot doing?", all: "Every problem, grouped", msgs: "What the robot keeps reporting", lights: "What does its status light mean?" }[homeView]}</h2>
          <div class="row"><button class="btn" id="tr-net" data-tip="net.check">Check the networks</button>
          <div class="seg" role="group" aria-label="Show">
            <button ${on("symptoms")} data-tip="trouble.list">Start here</button>
            <button ${on("all")} data-tip="trouble.all">All problems</button>
            <button ${on("msgs")} data-tip="trouble.msgs">Robot messages <span id="tr-msgs-count" class="chip"></span></button>
            <button ${on("lights")} data-tip="trouble.lights">Status lights</button></div></div></div>
        ${LIST_VIEWS.includes(homeView) ? `<p class="hint wide">Pick the closest. Then answer one yes/no question at a time: <b>yes means that part is fine</b>, and the first <b>no</b> is usually the cause. The questions go cheapest and most likely first; nothing needs the robot moving until the motionless checks pass.</p>`
          : homeView === "lights" ? `<p class="hint wide">Pick the device, then find its light's color and pattern. Each row says what it means and what to do; with the robot connected, the rows it should be showing now are marked.</p>`
          : `<div class="row spread"><p class="small muted" id="tr-msgs-src"></p>
              <button class="btn small" id="tr-msgs-clear" data-tip="trouble.msgs-clear" data-quiet>Clear the counts</button></div>`}</div>
      ${homeView === "symptoms" ? `<div class="ts-home-body">${entryHtml() || symptomsHtml()}</div>`
        : homeView === "all" ? `<div class="ts-home-body">${symptomsHtml()}</div>`
        : homeView === "lights" ? lightsHtml()
        : `<div class="panel tr-msgs"><div id="tr-msgs-list" class="tr-msgs-list"></div></div>`}</div>`;
    $$(".symptom, [data-open]", root).forEach(b => b.onclick = () => open(b.dataset.id || b.dataset.open));
    $$("[data-branch]", root).forEach(b => b.onclick = () => {
      const br = entry.find(x => x.key === b.dataset.branch);
      if (br && br.symptoms.length === 1) { open(br.symptoms[0]); return; }
      openBranch = openBranch === b.dataset.branch ? null : b.dataset.branch;
      paintList();
      const first = $(".ts-branch-list .symptom", root);
      if (first) first.focus();
    });
    $$("[data-by]", root).forEach(b => b.onclick = () => { groupBy = b.dataset.by; cat = "all"; saveGroups(); paintList(); });
    $$("[data-cat]", root).forEach(b => b.onclick = () => { cat = b.dataset.cat; saveGroups(); paintList(); });
    $("#tr-net", root).onclick = () => App.checkNetworks();
    const run = $("#ts-diag-run", root);
    if (run) run.onclick = () => runDiagnostics();
    const fromLog = $("#ts-diag-log", root);
    if (fromLog) fromLog.onclick = pickLog;
    const again = $("#tr-lint-again", root);
    if (again) again.onclick = () => { causeStates = null; paintList(); };
    $$("[data-home]", root).forEach(b => b.onclick = () => {
      homeView = b.dataset.home; lightsFrom = null; lightsReturn = null;
      if (homeView === "symptoms") causeStates = null;   // the files, or the robot, may have changed
      paintList();
    });
    $$("[data-light-dev]", root).forEach(b => b.onclick = () => { lightsDevice = b.dataset.lightDev; paintList(); });
    $$("[data-light-go]", root).forEach(b => b.onclick = () => Blinks.go(JSON.parse(b.dataset.lightGo)));
    const back = $("#tr-lights-back", root);
    if (back) back.onclick = () => {
      const r = lightsReturn;
      lightsReturn = null;
      if (!r || r.current.id !== lightsFrom) { open(lightsFrom); return; }
      current = r.current;
      answers = r.answers;
      homeView = "symptoms";
      paint();
      focusNow();
    };
    const clear = $("#tr-msgs-clear", root);
    if (clear) clear.onclick = async () => { await App.api("/api/robotlog/clear", {}); loadMessages(true); };
    loadMessages();
    wireWatch();
  }

  // ---------------------------------------------------------------- the live watch
  // At the top of the first page: while the robot is connected, what it keeps reporting, its own
  // live checks and the wiring's live diagnosis, read every 3 s, as what might be wrong (watch.py).
  // Only this panel repaints, and only when its words change, so focus and scrolling stay put.
  let lastWatch = null;
  function watchStatus(w) {
    if (!w) return "Starting…";
    if (!w.connected) return "Not connected. Connect to the robot and this watches what it reports and its live checks, and suggests what might be wrong.";
    const n = (w.items || []).length + (w.hidden || 0);
    const sim = w.sim ? " The simulator: its motors and wiring aren't real ones." : "";
    return n ? `Live, ${esc(w.when)}: ${n} thing${n === 1 ? "" : "s"} might be wrong, most urgent first.${sim}`
      : `Live, ${esc(w.when)}: nothing the robot reports looks wrong right now.${sim}`;
  }
  function watchHtml(w) {
    const I = (w && w.connected && w.items) || [];
    const dot = !w || !w.connected ? "" : !I.length ? "ok" : I.some(i => i.state === "bad") ? "bad" : "warn";
    return `<div class="ts-watch-h"><span class="ts-watch-dot${dot ? " " + dot : ""}" aria-hidden="true"></span>
      <h3 data-tip="trouble.watch">Watching the robot</h3><span class="small muted ts-watch-st" role="status">${watchStatus(w)}</span></div>`
      + (I.length ? `<ol class="ts-watch-list">${I.map(i => `<li class="ts-watch-item" data-state="${esc(i.state)}">
        <div class="ts-watch-t">${Verdict.html(i.state, esc(i.title))}</div>
        <div class="small muted">${esc(i.seen)}${i.more ? ` And ${i.more} more like it.` : ""}</div>
        ${i.cause || i.fix ? `<div class="small">${i.cause ? `<b>Likely:</b> ${esc(i.cause)} ` : ""}${i.fix ? `<b>Try:</b> ${esc(i.fix)}` : ""}</div>` : ""}
        ${i.problems.length || i.tab ? `<div class="small">${i.tab ? `<button class="linkbtn" data-watch-tab="${esc(i.tab)}" data-tip="trouble.watch-wiring" data-quiet>Open the Wiring tab</button>${i.problems.length ? " · " : ""}` : ""}${
          i.problems.map(p => `<button class="linkbtn" data-open="${esc(p.id)}" data-tip="trouble.diag-open" data-quiet>${esc(p.title)}</button>`).join(" · ")}</div>` : ""}
      </li>`).join("")}</ol>${w.hidden ? `<p class="small muted">${w.hidden} more: Robot messages has them all.</p>` : ""}` : "");
  }
  function wireWatch() {
    const box = $("#ts-watch", root);
    if (!box) return;
    $$("[data-open]", box).forEach(b => b.onclick = () => open(b.dataset.open));
    $$("[data-watch-tab]", box).forEach(b => b.onclick = () => App.show(b.dataset.watchTab));
    if (!lastWatch) pollWatch();   // the first paint: don't wait 3 s for the first read
  }
  async function pollWatch() {
    let w;
    try { w = await App.api("/api/watch"); } catch (e) { return; }
    if (!w || w.ok === false) return;
    lastWatch = w;
    const box = $("#ts-watch", root);
    if (!box) return;
    // The time changes every read: an unchanged list keeps its rows (focus, scroll) and updates its line.
    const key = watchHtml(Object.assign({}, w, { when: "" }));
    if (box._k === key) {
      const st = $(".ts-watch-st", box), t = watchStatus(w);
      if (st && st.innerHTML !== t) st.innerHTML = t;
      return;
    }
    box._k = key;
    box.innerHTML = watchHtml(w);
    wireWatch();
  }
  setInterval(() => { if (root.classList.contains("on") && !current) pollWatch(); }, 3000);

  // ---------------------------------------------------------------- what the robot keeps reporting
  // Every error and warning the robot has reported, each once with how often and how recently: not a
  // stream of lines, so what keeps coming back stands out.
  const ago = s => s < 60 ? `${Math.round(s)} s ago` : s < 3600 ? `${Math.round(s / 60)} min ago` : `${(s / 3600).toFixed(1)} h ago`;
  // A repaint of the list (the causes arriving just after it opened) draws the answer it just had
  // instead of asking the server again (it asked twice at startup); the 2 s refresh and Clear ask fresh.
  let lastLog = null, lastLogAt = 0;
  async function loadMessages(fresh = false) {
    const recent = !fresh && lastLog && Date.now() - lastLogAt < 1500;
    const r = recent ? lastLog : await App.api("/api/robotlog");
    if (!recent) { lastLog = r; lastLogAt = Date.now(); }
    if (!r || r.ok === false) return;
    const M0 = r.messages || [], count = $("#tr-msgs-count", root);
    if (count) {
      const hot = M0.some(m => m.ongoing && m.level === "error");
      count.textContent = M0.length;
      count.className = "chip" + (hot ? " bad" : M0.some(m => m.ongoing) ? " warn" : "");
      count.hidden = !M0.length;
    }
    const list = $("#tr-msgs-list", root);
    if (!list) return;
    const src = !r.connected ? "Connect to the robot: it counts what the robot reports from then on."
      : `Since ${r.since_s < 90 ? "just now" : ago(r.since_s).replace(" ago", "") + " ago"}: the robot's alerts, and its console (${esc(r.console)}). "Still happening" means seen in the last minute.`;
    const src_el = $("#tr-msgs-src", root);
    if (src_el._t !== src) { src_el._t = src; src_el.innerHTML = src; }
    const M = r.messages || [];
    const html = !M.length ? (r.connected ? `<p><span class="level ok">ok</span> Nothing reported.</p>` : "")
      : `<table class="t"><tbody>${M.map(m => `<tr class="${m.ongoing ? "ongoing" : ""}">
          <td><span class="level ${m.level === "error" ? "error" : "warn"}">${m.level}</span></td>
          <td><div class="tr-msg-text">${esc(m.text)}</div>
            <div class="small muted">${m.where ? esc(m.where) + " · " : ""}${m.source === "alert" ? "alert" : "console"} · first ${ago(m.first_ago_s)}, last ${ago(m.last_ago_s)}</div></td>
          <td class="num"><b>${m.count}×</b>${m.ongoing ? `<div><span class="chip ${m.level === "error" ? "bad" : "warn"}">still happening</span></div>` : `<div class="small muted">stopped</div>`}</td></tr>`).join("")}</tbody></table>`;
    if (list._h !== html) { list._h = html; list.innerHTML = html; }
  }
  setInterval(() => { if (root.classList.contains("on") && !current) loadMessages(true); }, 2000);

  // ---------------------------------------------------------------- what a status light means
  function lightsHtml() {
    const d = Blinks.DEVICES[lightsDevice], ctx = Blinks.liveCtx(), mode = ctx.mode;
    const from = lightsFrom && symptoms.find(s => s.id === lightsFrom);
    lightsNow = JSON.stringify([lightsDevice, [...Blinks.nowIds(lightsDevice, ctx)]]);
    return `<div class="panel lights-view">
      <div class="row lights-devs" role="group" aria-label="Device">${Blinks.ORDER.map(n => {
        const p = Blinks.DEVICES[n].pic && FrcMap.pic(Blinks.DEVICES[n].pic);
        return `<button class="btn lights-dev ${n === lightsDevice ? "on" : ""}" aria-pressed="${n === lightsDevice}" data-light-dev="${esc(n)}" data-tip="lights.device" data-quiet>${
          p ? `<img src="${p.src}" alt="" width="${p.w}" height="${p.h}">` : ""}${esc(n)}</button>`;
      }).join("")}${from ? `<button class="btn" id="tr-lights-back" data-tip="lights.back" data-quiet>Back to: ${esc(from.title)}</button>` : ""}</div>
      <p class="small">${esc(d.light)} From ${Blinks.source(lightsDevice)}.${mode ? "" : " Connect to the robot to mark what it should show now."}</p>
      <div class="lights-box">${Blinks.table(lightsDevice, { ctx })}</div></div>`;
  }
  // The marks follow the robot (enabled, disabled, E-stopped): repaint only when they change.
  setInterval(() => {
    if (!root.classList.contains("on") || !$(".lights-view", root)) return;
    const now = JSON.stringify([lightsDevice, [...Blinks.nowIds(lightsDevice, Blinks.liveCtx())]]);
    if (now !== lightsNow) repaintKeepingFocus();
  }, 1000);
  function repaintKeepingFocus() {
    const a = document.activeElement;
    let key = null;
    if (a && root.contains(a)) {
      if (a.id) key = `#${CSS.escape(a.id)}`;
      else for (const k of ["data-light-dev", "data-home", "data-cat", "data-by", "data-light-go"]) {
        if (a.hasAttribute(k)) { key = `[${k}="${CSS.escape(a.getAttribute(k))}"]`; break; }
      }
    }
    paintList();
    const b = key && $(key, root);
    if (b) b.focus();
  }
  function showLights(device, from) {
    lightsDevice = device;
    lightsFrom = from || null;
    lightsReturn = current && from === current.id ? { current, answers: answers.slice() } : null;
    current = null;
    homeView = "lights";
    paintList();
  }

  async function open(id) {
    App.show("trouble");
    // Back returns to the list it was picked from: Start here, or every problem grouped.
    if (homeView !== "all") homeView = "symptoms";
    const r = await App.api("/api/diagnose/" + encodeURIComponent(id));
    if (!r || !Array.isArray(r.checks)) {
      App.toast((r && r.error) || "Couldn't open that problem.", 6000);
      current = null;
      paintList();
      return;
    }
    current = r;
    answers = current.checks.map(c => c.auto_answer || null);
    paint();
    focusNow();
  }

  // Which tuner each test lives in. A "run" action opens that tuner; it never starts a test by itself.
  const TEST_LOOP = { steer_step: "steer", drive_step: "drive", drive_ff: "ff", slip: "slip", spin: "spin", straight: "straight" };
  const LOOP_NAME = { steer: "Steering", drive: "Drive speed", ff: "Feedforward", slip: "Slip current", spin: "Spin", straight: "Straight line" };
  const loopOf = a => TEST_LOOP[a.test] || (a.loop === "chassis" ? "spin" : a.loop) || "spin";

  // A check the tool answers in another tab: which tab, by its name on the bar.
  const TAB_NAME = { live: "Live", motors: "Motors", calibrate: "Calibrate", wiring: "Wiring", controllers: "Controllers", runs: "Runs" };
  function actionButton(a) {
    if (!a) return "";
    let label = { guide: "Open that Guide step", troubleshoot: "Open that symptom", config: "Preview the file change",
      netcheck: "Check the networks" }[a.type] || "Do this";
    // A named place in a tab goes there by its name (decision 156): "Open Calibrate: Camera lens".
    if (a.type === "tab") label = a.name ? `Open ${TAB_NAME[a.tab] || a.tab}: ${a.name}` : `Open the ${TAB_NAME[a.tab] || a.tab} tab`;
    if (a.type === "run" || a.type === "tune") {
      const where = a.env && a.env !== "ANY" ? ` (${whereWord(a.env).toLowerCase()})` : "";
      label = a.test === "capture" ? "Open Sensor health in the Guide" : `Open the ${LOOP_NAME[loopOf(a)]} tuner${where}`;
    }
    return `<button class="btn small primary" data-act='${esc(JSON.stringify(a))}' data-tip="trouble.action" data-quiet>${esc(label)}</button>`;
  }
  // A check whose drawing shows a status light: what that light's colors mean.
  const lightsButton = k => k.lights ? `<button class="btn small" data-lights='${esc(JSON.stringify(k.lights))}' data-tip="trouble.check-lights" data-quiet>${
    k.lights.length > 1 ? "What their lights mean" : "What its lights mean"}</button>` : "";

  // One question at a time (decision 118, the UX review's spine). Down the left, every check of this
  // problem grouped by tier, easiest first: what's ruled out, the one now, what's ahead. In the
  // middle, that one question, big, with Yes and No the same weight. Beside it, its picture.
  const TIER_WORD = { 1: "Easiest", 2: "Electrical, then mechanical", 3: "Hardest" };
  function railHtml(c, at) {
    const tiers = [...new Set(c.checks.map(k => k.tier || 1))].sort();
    return `<ol class="ts-path">${tiers.map(t => `<li class="ts-tier"><h3 id="ts-t${t}">Tier ${t}: ${esc(tierNames[t] || TIER_WORD[t] || "")}</h3>
      <ol class="ts-steps" aria-labelledby="ts-t${t}">${c.checks.map((k, i) => {
        if ((k.tier || 1) !== t) return "";
        const a = answers[i];
        const state = a === "no" ? "found" : i === at ? "now" : a === "yes" ? "fine" : "ahead";
        const glyph = { found: "\u2715", now: "\u203a", fine: "\u2713", ahead: "\u00b7" }[state];
        const word = { found: "cause", now: "now", fine: k.auto_answer === "yes" || k.suggest === "yes" ? "fine, checked" : "fine", ahead: "" }[state];
        const inner = `<span class="ts-g" aria-hidden="true">${glyph}</span><span class="ts-s">${esc(k.short || k.q)}</span><span class="ts-w">${word}</span>`;
        return `<li class="ts-step" data-state="${state}"${i === at ? ' aria-current="step"' : ""}>${a ? `<button data-reopen="${i}" data-tip="trouble.reopen" data-quiet>${inner}</button>` : `<span>${inner}</span>`}</li>`;
      }).join("")}</ol></li>`).join("")}</ol>`;
  }
  // What the tool already knows about this check, in words; color carries only the result.
  function evidenceHtml(k) {
    if (k.auto_answer === "no") return `<div class="ts-note bad" data-tip="trouble.found" data-quiet><b>The tool found: not fine.</b><span>${esc((k.evidence || []).join(", "))}</span></div>`;
    if (k.suggest === "yes") return `<div class="ts-note ok" data-tip="trouble.found" data-quiet><b>${k.suggest_by === "net" ? "The network check found this fine." : "The robot's files look fine here."}</b><span>Press Yes if you agree.</span></div>`;
    const auto = k.auto || {};
    if ((auto.monitor || auto.net) && !App.connected()) return `<div class="ts-note"><span>Connect to the robot to check this automatically.</span></div>`;
    return "";
  }
  function nodeHtml(c, i) {
    const k = c.checks[i], a = answers[i], t = k.tier || 1;
    const moves = k.where === "BLOCKS" || k.where === "FIELD";
    return `<div class="ts-kicker">Tier ${t} · check ${i + 1} of ${c.checks.length} · <span class="chip" data-tip="trouble.where" data-quiet>${esc(whereWord(k.where))}</span></div>
      <h2 class="ts-q" id="ts-q" tabindex="-1">${esc(k.q)}</h2>
      ${evidenceHtml(k)}
      <div class="ts-look"><b>Look at:</b> ${Learn.link(k.how, 2)}</div>
      ${moves && a !== "no" ? `<div class="callout safety"><b>The robot moves here.</b> ${k.where === "BLOCKS" ? "Wheels off the floor on blocks" : "Clear floor, bumpers on"}, deadman held, hands clear. Enter disables; the space bar is the emergency stop.</div>` : ""}
      ${a === "no" ? `<div class="ts-note bad"><b>Cause:</b><span>${esc(k.if_no)}</span><b>Fix:</b><span>${esc(k.fix)}</span></div>
          <div class="row">${actionButton(k.action)}${lightsButton(k)}<button class="btn" data-redo="${i}" data-tip="trouble.redo" data-quiet>I fixed it, check again</button></div>`
        : `<div class="ts-answer"><button class="btn" data-yes="${i}" aria-describedby="ts-q" data-tip="trouble.yes" data-quiet>Yes, fine <kbd>Y</kbd></button>
           <button class="btn" data-no="${i}" aria-describedby="ts-q" data-tip="trouble.no" data-quiet>No <kbd>N</kbd></button></div>
           <div class="row">${actionButton(k.action)}${lightsButton(k)}</div>`}`;
  }
  function paint() {
    const c = current;
    const firstOpen = answers.findIndex(a => a === null);
    const failed = answers.indexOf("no");
    const at = failed >= 0 ? failed : firstOpen;
    const k = at >= 0 ? c.checks[at] : null;
    // Its picture: the robot itself for a hand test (decision 116), else where to look on FIRST's drawing.
    const robotAt = k && k.handtest ? at : -1;
    const artAt = robotAt < 0 && k && k.figure ? at : -1;
    const mapAt = robotAt < 0 && artAt < 0 && k && k.diagram ? at : -1;
    const fig = robotAt >= 0 ? `<section class="panel ts-fig tr-where" id="tr-robot"><h3 data-tip="trouble.robot">On the robot</h3>
          <div class="live-result" data-r="result"></div><div class="row" data-r="ctl"></div>
          <svg class="robot-svg" viewBox="-200 -200 400 400" role="img" aria-label="Swerve modules seen from above"></svg></section>`
      : artAt >= 0 ? `<section class="panel ts-fig tr-where"><div class="row spread"><h3>What to look for</h3>
            <button class="btn small" data-art-replay data-tip="trouble.art-replay">Replay</button></div>
            <figure class="ts-art-slot" data-art="${artAt}"></figure></section>`
      : mapAt >= 0 ? `<section class="panel ts-fig tr-where"><h3>Where to look</h3><div class="frc-slot" data-diagram="${mapAt}"></div></section>` : "";
    root.innerHTML = `<div class="ts-wrap">
      <div class="panel ts-head"><div class="row spread"><h2>${esc(c.title)}</h2>
        <button class="btn" id="tr-back" data-tip="trouble.back" data-quiet>All symptoms</button></div><p class="hint wide">${esc(c.looks_like)}
        Yes means that part is fine; the first No is usually the cause.</p>
        ${c.note ? `<div class="callout info">${Learn.link(c.note, 2)}</div>` : ""}</div>
      <div class="ts-run${fig ? "" : " no-fig"}">
        <nav class="panel ts-rail" aria-label="The checks, easiest first">${railHtml(c, at)}</nav>
        <section class="panel ts-node">${at >= 0 ? nodeHtml(c, at)
          : `<h2 class="ts-q" id="ts-q" tabindex="-1">Every usual cause checked out.</h2>
             <p>Record a capture while the problem happens (the Guide's Sensor health step), then bring the saved run to a mentor: the Runs tab has the data.</p>`}</section>
        ${fig}
      </div>
      <div class="vw" role="status" id="ts-said"></div>
    </div>`;
    $("#tr-back", root).onclick = () => { current = null; paintList(); };
    // Where to look, on FIRST's drawing: only for the check being answered, or one that failed.
    $$("[data-diagram]", root).forEach(el => FrcMap.render(el, c.checks[+el.dataset.diagram].diagram));
    $$("[data-art]", root).forEach(el => showArt(el, c.checks[+el.dataset.art].figure));
    $$("[data-art-replay]", root).forEach(b => b.onclick = () => replayArt($(".ts-art-slot", root)));
    $$("[data-yes]", root).forEach(b => b.onclick = () => answer(+b.dataset.yes, "yes"));
    $$("[data-no]", root).forEach(b => b.onclick = () => answer(+b.dataset.no, "no"));
    $$("[data-redo]", root).forEach(b => b.onclick = () => recheck(+b.dataset.redo));
    $$("[data-reopen]", root).forEach(b => b.onclick = () => reopen(+b.dataset.reopen));
    $$("[data-act]", root).forEach(b => b.onclick = () => act(JSON.parse(b.dataset.act)));
    $$("[data-lights]", root).forEach(b => b.onclick = () => showLights(JSON.parse(b.dataset.lights)[0], c.id));
    mountRobot(robotAt >= 0 ? c.checks[robotAt].handtest : null);
  }
  // A check's own drawing (decision 120). The troubleshooting drawings (img/ts/) go in as SVG, so
  // they take the page's paper colors and replay in place; a lesson's drawing stays an <img> and
  // replays by loading afresh. Each plays once and holds still on what to look for.
  const ART = {};
  async function showArt(el, f) {
    if (!f || !f.src) return;
    if (!/^img\/ts\//.test(f.src)) {
      el.innerHTML = `<img class="ts-art-img" src="${esc(f.src)}" alt="${esc(f.alt || "")}">`;
      return;
    }
    try {
      ART[f.src] = ART[f.src] || fetch(f.src).then(r => { if (!r.ok) throw new Error(r.status); return r.text(); });
      const text = await ART[f.src];
      if (!document.body.contains(el)) return;
      el.innerHTML = text.replace(/^<\?xml[^>]*>\s*/, "");
      const svg = $("svg", el);
      if (svg) { svg.setAttribute("aria-label", f.alt || ""); svg.removeAttribute("aria-labelledby"); }
    } catch (e) {
      delete ART[f.src];
      el.innerHTML = `<p class="hint">${esc(f.alt || "")}</p>`;
    }
  }
  function replayArt(el) {
    if (!el) return;
    const img = $("img", el);
    if (img) { img.src = img.getAttribute("src").replace(/[?].*$/, "") + "?r=" + Date.now(); return; }
    const svg = $("svg", el);
    if (svg && svg.getAnimations) svg.getAnimations({ subtree: true }).forEach(a => { a.cancel(); a.play(); });
  }

  // A step already answered, opened again: it and every step after it are asked again.
  function reopen(i) {
    answers[i] = null;
    for (let k = i + 1; k < answers.length; k++) answers[k] = current.checks[k].auto_answer || null;
    paint();
    focusNow();
  }
  // Y and N answer the question open now, while focus is in it (never a page-wide shortcut).
  root.addEventListener("keydown", e => {
    if (e.repeat || !e.target.closest || !e.target.closest(".ts-node") || e.ctrlKey || e.metaKey || e.altKey) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    const b = e.key === "y" || e.key === "Y" ? $("[data-yes]", root) : e.key === "n" || e.key === "N" ? $("[data-no]", root) : null;
    if (b) { e.preventDefault(); b.click(); }
  });

  // The robot beside a hand-test check: its own drawing, the same panel as Live's modes.
  let trRobot = null;
  const KINDS = { wheel: ["wheel"], steer: ["steer"], both: ["wheel", "steer"] };
  function mountRobot(kind) {
    const box = $("#tr-robot", root);
    trRobot = box && kind ? { view: RobotView.create($("svg", box)), kind,
      result: $('[data-r="result"]', box), ctl: $('[data-r="ctl"]', box) } : null;
    if (!trRobot) return;
    paintRobotCtl();
    if (App.live && App.live.connected && App.live.live) paintRobot(App.live);
    else trRobot.result.innerHTML = Verdict.html("idle", "Connect to the robot to see it here.");
  }
  const robotGone = () => !trRobot || !document.body.contains(trRobot.result);
  function paintRobotCtl() {
    if (robotGone()) { trRobot = null; return; }
    if (trRobot.kind === "straight") { trRobot.ctl._h = ""; trRobot.ctl.innerHTML = RobotPanels.STRAIGHT_HINT; return; }
    RobotPanels.hand(trRobot.view, trRobot.result, trRobot.ctl, KINDS[trRobot.kind]);
  }
  function paintRobot(L) {
    if (robotGone()) { trRobot = null; return; }
    if (!L || !L.connected || !L.live) return;
    const by = {};
    for (const f of L.flags || []) (by[f.module] = by[f.module] || new Set()).add(f.rule);
    trRobot.view.paint(L, n => by[n] || new Set());
    if (trRobot.kind === "straight") RobotPanels.straight(trRobot.view, trRobot.result, L);
  }
  App.on("live", L => { if (trRobot) paintRobot(L); });
  HandRun.on(() => { if (trRobot) paintRobotCtl(); });

  // Every answer repaints the list. Focus goes to the question now waiting, not to its Yes: with
  // focus on Yes, Enter twice marked the next check fine with nobody reading it.
  function answer(i, v) {
    answers[i] = v;
    paint();
    focusNow();
    const said = $("#ts-said", root);
    if (said) said.textContent = v === "yes" ? "Marked fine." : "Cause found.";
  }
  function focusNow() {
    const q = $("#ts-q", root);
    if (q) q.focus();
  }
  // "I fixed it, check again": ask the robot and the files again, so the evidence is today's, not
  // what was found before the fix. Later answers depended on this one, so they are asked again too.
  async function recheck(i) {
    const fresh = await App.api("/api/diagnose/" + encodeURIComponent(current.id));
    if (!fresh || !Array.isArray(fresh.checks)) { App.toast((fresh && fresh.error) || "Couldn't check again.", 6000); return; }
    current = fresh;
    for (let k = i; k < answers.length; k++) answers[k] = fresh.checks[k].auto_answer || null;
    paint();
    focusNow();
  }

  function act(a) {
    if (a.type === "run" || a.type === "tune") {
      if (a.test === "capture") { Guide.go("health"); return; }
      Tune.open(loopOf(a), { target: "robot" });
      // Ask where the robot is now, rather than letting Run refuse later.
      if (a.env && a.env !== "ANY" && App.connected() && App.env() !== a.env && App.env() !== "SIM") openEnvironment(a.env);
    } else if (a.type === "tab") {
      if (a.panel) HowTo.go({ tab: a.tab, panel: a.panel }); else App.show(a.tab);
      if (a.why) App.toast(`${TAB_NAME[a.tab] || a.tab}: ${a.why}.`, 6000);
    } else if (a.type === "guide") {
      Guide.go(a.step);
    } else if (a.type === "troubleshoot") {
      open(a.symptom);
    } else if (a.type === "netcheck") {
      // Its findings answer this symptom's checks: open it again once the check is done.
      const id = current && current.id;
      App.checkNetworks().then(() => { if (id) open(id); });
    } else if (a.type === "config") {
      App.previewAndSave({ kind: "edit", file: a.file, path: a.path, value: a.value }, "Change the robot's configuration");
    }
  }

  App.on("tab", t => { if (t === "trouble" && !current) list(); });
  list();
  return { open, showLights };
})();
