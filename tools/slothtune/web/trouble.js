// Troubleshoot tab: pick what you see; answer one question at a time; the tool fills in what it
// already knows from the config and the live robot.
"use strict";

const Trouble = (() => {
  const root = $("#tab-trouble");
  let symptoms = [], current = null, answers = [];
  let overs = new Set();   // decision 472: checks a person marked not the cause here, over the tool's finding
  // Decision 464: the case file of the problem open (what was answered, run, changed and noted), and
  // which pane shows beside the question: the check's picture, or what was tried. A check with a
  // picture opens on it; otherwise the pane picked last stays.
  let caseNow = null, noteDraft = "";
  let sideTab = "case", sideKeep = "case", sideFor = "";
  // Decision 647: the walk. A problem opens on "Is this what you see?". Then each check is walked a step at a
  // time: test it; when it is not fine, fix it, test it again, and try the robot: is the problem gone?
  let seen = false;          // the person said this is what they see
  let again = -1;            // the check being tested again after its fix
  let goneAsk = -1;          // the check whose fix held: is the problem itself gone?
  let solved = -1;           // the check whose fix ended it
  let stepNow = null;        // the walk's page now, for the way back from another tab: [test|again|fix|gone|end, check]
  let refocus = false;       // back from another tab: the question takes the focus once the page is redrawn
  // Decision 698: 25 checks hand over to another problem ("See 'Steering is slow to line up'"). The problem
  // such a check's button opens says where it was opened from, and leads back to that check.
  let cameFrom = null;       // { id, title, n, of, short, to }: the check of another problem that opened this one
  let cameBefore = [];       // the hand-overs before that one, oldest first: one problem can send on to a third
  let handOver = null;       // set by that check's button, taken by the open that follows
  let backing = false;       // going back to it: that problem opens on its check, not on its first page
  let fixedSet = new Set();  // checks fixed that didn't end it
  let tries = {};            // check -> times its fix was tested again and it was still not fine
  let skips = {};            // decision 650: check -> 1 put off until the others are done, 2 couldn't tell
  let pickup = null;         // decision 676: { t, mine } the case was last worked hours or days ago: ask before carrying on
  let redoing = null;        // decision 712: { id, i } the check whose fix is being checked again: its buttons wait
  function resetWalk() { again = -1; goneAsk = -1; solved = -1; fixedSet = new Set(); tries = {}; skips = {}; }
  // Decision 752: the case's record as far as it is about the checks this problem has today. An answer
  // filed under a check that has since moved or gone (a newer version of the tool), or that was never
  // this problem's, is left out of the walk: the page read a check that isn't there, and the problem
  // would not open at all.
  const caseFits = (c, checks) => c && { ...c, entries: (c.entries || []).filter(e => e.kind !== "answer" || typeof e.check !== "number"
    || (!!checks[e.check] && (e.short == null || e.short === String(checks[e.check].short || checks[e.check].q || "").slice(0, 80)))) };
  // What the case's record says of the walk, so a problem opened again carries on at the same step.
  function walkFromCase(c) {
    if (!c || c.status !== "open") return;
    let redo = -1, held = -1;
    const moved = () => { if (held >= 0) fixedSet.add(held); held = -1; };
    for (const e of c.entries || []) {
      if (e.kind === "note" || e.kind === "close" || e.kind === "reopen") { moved(); continue; }
      if (e.kind === "pickup") { if (e.how === "start") { redo = -1; held = -1; fixedSet = new Set(); tries = {}; } continue; }   // decision 676
      if (e.kind !== "answer" || typeof e.check !== "number" || e.by === "tool") continue;
      if (!e.a) { moved(); redo = e.why === "fixed" ? e.check : -1; if (e.why === "deploy") fixedSet.delete(e.check); }
      else if (e.a === "yes" && e.check === redo) { held = redo; redo = -1; }
      else if (e.a === "no" && e.check === redo) tries[redo] = (tries[redo] || 0) + 1;
      else moved();
    }
    again = redo >= 0 ? redo : held;
    goneAsk = held;
  }
  // Decision 465: what the robot is doing, beside the question. The robot's stream has no history, so
  // the page keeps the last minute of the numbers a problem is usually read from; and the newest match
  // log's timeline, read once and kept until the tab is opened again.
  const TRAIL_S = 60;
  let trail = [], trailNames = [], trailAt = 0, liveNow = null;
  let sideAct = null, sideActBusy = false;
  // The four causes (diagnose.CAUSES): Group by cause's headers, for mentors (decision 119).
  let causes = [];
  // The flow chart's start (decision 118): "What is the robot doing?", its branches, the tiers' names.
  let entry = [], tierNames = {};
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
        ${chip(ds, d.chip || DEPLOYED[ds] || DEPLOYED.idle)}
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
      <div class="row"><label class="row small" data-tip="runs.folder">Log folder <input id="tl-folder" value="${esc(folder)}" placeholder="such as D:\\logs"></label>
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

  // Start here (decision 281): the method as a flow chart (what you see, then the likely causes,
  // then the less common, then the rare, then fix one thing and test again), the symptoms as a board
  // of groups with every problem listed, and beside them the fast answer (Run diagnostics, the files)
  // and where to ask for help. Only the board and the lane scroll, each inside itself.
  // The branches as decision 299 regrouped them (diagnose.ENTRY).
  const BRANCH_ICON = { connect: "connect", one: "drive", mech: "mechanisms",
    wrong: "direction", drift: "accuracy", feel: "shaky", autos: "autos", sensors: "gyro", cuts: "power" };
  const iconOf = d => d ? `<svg class="cat-ic" viewBox="0 0 16 16" aria-hidden="true"><path d="${d}"/></svg>` : "";
  const branchIcon = k => iconOf(CAT_ICON[BRANCH_ICON[k]] || BRANCH_ICON[k]);
  // How common each step's causes are: three dots, filled for common.
  const FLOW = [
    { t: "What do you see?", d: "Name the symptom exactly: which part, when, how often. Pick it below.", f: 0 },
    { t: "Most likely", d: "Common, quick checks: power, firmware, network, plugged in, the files.", f: 3, w: "At the laptop or robot disabled" },
    { t: "Less common", d: "Electrical connections, then mechanical.", f: 2, w: "Robot disabled, by hand" },
    { t: "Rare", d: "Only under load, now and then, or a setting.", f: 1, w: "Robot moving" },
    { t: "Fix one thing, test again", d: "The symptom must be gone. If not, the next check starts.", f: 0 },
  ];
  const FREQ = ["", "rare", "less common", "common"];
  // Where an answer comes from: a person looking, the robot's files, the robot live, the network
  // check, or a match log. The board's legend and each check's "Answer from" use the same words.
  const SRC = {
    you: ["You, looking", "M1 8s2.5-5 7-5 7 5 7 5-2.5 5-7 5-7-5-7-5zM8 6a2 2 0 1 1 0 4A2 2 0 1 1 8 6",
      "Most checks: you look, listen or feel, then answer yes or no."],
    files: ["The robot's files", "M4 1.5h5.5l3 3v10h-8.5zM9.5 1.5v3h3M6 8h4.5M6 10.5h4.5",
      "Its code and config, read on this laptop: CAN IDs, inversions, offsets."],
    robot: ["The robot, live", "M1 8h3l2-5 3 10 2-5h4", "Its own checks and what it reports, while connected."],
    network: ["The network check", CAT_ICON.network, "The radio, the robot and this laptop: addresses and links."],
    log: ["A match log", "M3.5 1.5h9v13h-9zM6 5h4.5M6 7.5h4.5M6 10h3", "The robot's live checks played back after a match."],
    runs: ["Saved test runs", "M2.5 3h11v2.5h-11zM2.5 7h11v2.5h-11zM2.5 11h11v2.5h-11z", "The tests saved on this laptop, session after session: the steering's and the gearboxes' slack, each battery's sag."],
  };
  // ``off``: the words for a source that can't answer yet (decision 694: "The robot, once connected").
  const srcChip = (k, off) => `<span class="ts-src${off ? " off" : ""}">${iconOf(SRC[k][1])}${esc(off || SRC[k][0])}</span>`;
  function flowHtml() {
    const dots = n => n ? `<span class="ts-freq" role="img" aria-label="${FREQ[n]}">${[1, 2, 3].map(i => `<i${i <= n ? ' class="on"' : ""}></i>`).join("")}</span>` : "";
    return `<section class="ts-flow" aria-labelledby="ts-flow-h">
      <div class="ts-flow-head"><h3 id="ts-flow-h" data-tip="trouble.flow">How to troubleshoot</h3>
        <details class="ts-how"><summary data-tip="trouble.how">How to think it through, step by step</summary>${howHtml()}</details></div>
      <ol class="ts-flow-steps">${FLOW.map((x, i) => `<li class="ts-flow-step${i === 0 ? " here" : ""}">
        <span class="ts-flow-t"><span class="ts-flow-n" aria-hidden="true">${i + 1}</span>${esc(x.t)}${dots(x.f)}</span>
        <span class="ts-flow-d">${esc(x.d)}</span>${x.w ? `<span class="ts-flow-w">${esc(x.w)}</span>` : ""}</li>`).join("")}</ol>
    </section>`;
  }
  function howHtml() {
    return `<div class="ts-how-body"><ol class="ts-how-steps">
      <li><b>Say exactly what you see, not what you think is broken.</b> "The front-left wheel points 90° off after a reboot" leads somewhere; "the encoder is broken" is a guess.</li>
      <li><b>Ask what the symptom rules in and out.</b> One module, or all four? One points at that module: its wiring, CAN ID or offset. All four point at what they share: the code, the config, the gyro, the power. Always, or only sometimes? Always is usually a setting; sometimes is usually something loose, hot or under load. And what changed last?</li>
      <li><b>Check the common causes first, cheapest first.</b> A quick check that rules out a lot beats a likely one that takes an hour. Every problem here lists its checks in that order: most likely, then less common, then rare.</li>
      <li><b>Answer each check honestly.</b> Yes means that part is fine; the first No is usually the cause. Don't skip one because you're sure.</li>
      <li><b>Change one thing, then test again.</b> Change two at once and you won't know which one fixed it, or which one broke something else.</li>
      <li><b>Still stuck? Ask.</b> Save a capture while it happens, then ask a mentor, Chief Delphi or the FRC Discord. Say what you see and what you've already ruled out.</li></ol>
      <h4>Where the answers come from</h4>
      <ul class="ts-src-list">${Object.keys(SRC).map(k => `<li>${srcChip(k)}<span class="small muted">${esc(SRC[k][2])}</span></li>`).join("")}</ul></div>`;
  }
  function boardHtml() {
    const title = id => (symptoms.find(x => x.id === id) || {}).title || id;
    return `<section class="ts-board" aria-labelledby="ts-board-h">
      <h3 id="ts-board-h" tabindex="-1" data-tip="trouble.entry">What does your robot look like it's doing wrong?</h3>
      <div class="ts-groups">${entry.map(b => `<section class="ts-group" aria-labelledby="ts-g-${esc(b.key)}">
        <h4 id="ts-g-${esc(b.key)}"><span class="ts-group-ic">${branchIcon(b.key)}</span><span>${esc(b.label)}</span></h4>
        <p class="ts-group-d">${esc(b.looks_like)}</p>
        <ul class="ts-group-list">${b.symptoms.map(id => `<li><button class="ts-sym" data-open="${esc(id)}" data-tip="trouble.sym.${esc(id)}" data-quiet>${esc(title(id))}</button></li>`).join("")}</ul>
      </section>`).join("")}</div>
      <p class="small ts-board-foot">Not sure which? <button class="linkbtn" data-board="0" data-tip="trouble.questions" data-quiet>Answer one question at a time</button>.
        None of these? <button class="linkbtn" data-home="all" data-tip="trouble.all">See all ${symptoms.length} problems, grouped</button>.
        Things keep coming loose? <button class="linkbtn" data-home="quality" data-tip="trouble.quality">Check the build quality</button>.
        Just off the field? <button class="linkbtn" data-home="field" data-tip="trouble.field">Check the robot before it is switched off</button>.</p>
    </section>`;
  }
  // Ask for help: Chief Delphi's search with the words a student types (or the problem's title), and
  // the FRC Discord. Both open in a new browser tab; nothing is sent until the student presses.
  const CD_URL = q => "https://www.chiefdelphi.com/search?q=" + encodeURIComponent(q);
  const DISCORD_URL = "https://discord.gg/frc";
  // YAGSL's own Discord (Stuart 12-09): the people who write the swerve library our robots run.
  const YAGSL_DISCORD_URL = "https://discord.gg/yass";
  const SWERVE_BRANCHES = new Set(["wrong", "drift", "feel"]);
  // Decision 699: a mechanism that shakes sits with the shaky drive problems, and is no swerve problem.
  const isSwerve = id => /^(pod_|wheel_)/.test(id) || ["gyro", "drive_encoder", "gear_ratio"].includes(id) ||
    (!/^mechanism_/.test(id) && entry.some(b => SWERVE_BRANCHES.has(b.key) && b.symptoms.includes(id)));
  function helpHtml() {
    return `<h3>Ask for help</h3>
      <p class="small muted">Someone has usually seen it before. Say what you see and what you've ruled out.</p>
      <form class="ts-cd" role="search" data-cd>
        <label class="vw" for="ts-cd-q">Search Chief Delphi for</label>
        <input id="ts-cd-q" type="search" data-tip="trouble.cd-q" placeholder="e.g. swerve module jitters" autocomplete="off">
        <button class="btn" type="submit" data-tip="trouble.cd">Search Chief Delphi</button></form>
      <div class="row"><button class="btn" type="button" data-discord data-tip="trouble.discord">Open the FRC Discord</button>
        <button class="btn" type="button" data-yagsl-discord data-tip="trouble.yagsl-discord">YAGSL Discord</button></div>`;
  }
  function laneHtml() {
    return `<aside class="ts-lane" aria-label="Fast answer and help">
      <section class="ts-lane-box"><h3 data-tip="trouble.diag">Fast answer</h3>
        ${diagHtml()}
        <h4>What the robot's files show</h4><div class="ts-files">${lintStrip()}</div></section>
      <section class="ts-lane-box ts-help">${helpHtml()}</section>
    </aside>`;
  }
  function wireHelp(scope) {
    $$("[data-cd]", scope).forEach(f => f.onsubmit = ev => {
      ev.preventDefault();
      const q = ($("input", f).value || "").trim();
      window.open(CD_URL(q ? q + " FRC" : "FRC troubleshooting"), "_blank", "noopener");
    });
    $$("[data-cd-q]", scope).forEach(b => b.onclick = () => window.open(CD_URL(b.dataset.cdQ + " FRC"), "_blank", "noopener"));
    $$("[data-discord]", scope).forEach(b => b.onclick = () => window.open(DISCORD_URL, "_blank", "noopener"));
    $$("[data-yagsl-discord]", scope).forEach(b => b.onclick = () => window.open(YAGSL_DISCORD_URL, "_blank", "noopener"));
    $$(".ts-how", scope).forEach(d => {
      d.onkeydown = ev => {
        if (ev.key === "Escape" && d.open) { ev.stopPropagation(); d.open = false; $("summary", d).focus(); }
      };
      $("summary", d).onclick = () => howRoom(d);   // as it is pressed, before it opens: never drawn too tall
      d.ontoggle = () => howRoom(d);                  // and however else it opens
    });
  }
  // Decision 731: the pop-up is only as tall as the room under its link, and scrolls inside past that. It
  // was 13 px taller than the room at 1536x740 (69 by finger), and scrolled the whole page.
  function howRoom(d) {
    d.style.setProperty("--how-room", Math.max(120, innerHeight - $("summary", d).getBoundingClientRect().bottom - 18) + "px");
  }

  // Build quality (decision 284, Stuart 12-08: help students find the quality problems already showing
  // in the robot). The server reads the saved runs (backlash growing, every battery) and, with a folder,
  // the newest match logs; each finding says what was seen, what it usually means, what to check, and
  // where it came from. What the records can't see is listed too.
  let bq = null, bqBusy = false;
  const BQ_FROM = { feed: "log", flicker: "log", drops: "log", resets: "log", can_motion: "log", drag: "log",
    hot: "log", main_path: "runs", backlash_steer: "runs", backlash_drive: "runs", backlash_mech: "runs" };
  const bqFolder = () => { try { return localStorage.getItem("slothtune.logfolder") || ""; } catch (e) { return ""; } };
  async function loadBq() {
    const f = ($("#bq-folder", root) || {}).value ?? bqFolder();
    try { localStorage.setItem("slothtune.logfolder", f); } catch (e) { /* storage blocked */ }
    bqBusy = true;
    if (homeView === "quality" && !current) paintList();
    const r = await App.api("/api/buildquality" + (f ? "?folder=" + encodeURIComponent(f) : ""));
    bq = r; bqBusy = false;
    if (homeView === "quality" && !current) paintList();
  }
  function bqFindingHtml(f) {
    const title = id => (symptoms.find(x => x.id === id) || {}).title || id;
    const probs = (f.problems || []).map(id => `<button class="linkbtn" data-open="${esc(id)}" data-tip="trouble.sym.${esc(id)}" data-quiet>${esc(title(id))}</button>`).join(" · ");
    return `<article class="bq-f ${f.level === "bad" ? "bad" : "warn"}">
      <h4><span class="bq-lvl" aria-label="${f.level === "bad" ? "Fix this" : "Look at this"}">${f.level === "bad" ? "✕" : "!"}</span>${esc(f.title)}
        ${f.where ? `<span class="chip">${esc(f.where)}</span>` : ""}</h4>
      <p><b>Seen:</b> ${esc(f.seen)} <span class="ts-from-inline" data-tip="trouble.src" data-quiet>${srcChip(BQ_FROM[f.id] || "log")}</span></p>
      <p><b>Usually:</b> ${esc(f.cause)}</p>
      <p><b>Check:</b> ${esc(f.check)}</p>
      <div class="bq-links">${typeof Learn !== "undefined" && Learn.chips ? Learn.chips(f.learn || []) : ""}${probs ? `<span class="small muted">Problems:</span> ${probs}` : ""}</div>
    </article>`;
  }
  function bqBacklashHtml(b, units) {
    const day = d => `${d.slice(4, 6)}/${d.slice(6, 8)}`;
    const rows = [["steer", "Steering", "°"], ["drive", "Drive gearbox", "°"], ["mech", "Mechanisms", null]]
      .flatMap(([k, label, u]) => Object.entries((b || {})[k] || {}).map(([part, ses]) =>
        `<tr><th scope="row">${esc(part)} <span class="small muted">${label}</span></th>
          <td>${ses.map(([d, v]) => `<span class="bq-ses"><span class="small muted">${day(d)}</span> ${v.toFixed(2)}${esc(u ?? " " + ((units || {})[part] || ""))}</span>`).join(" → ")}</td></tr>`));
    return rows.length ? `<table class="t bq-bl"><tbody>${rows.join("")}</tbody></table>`
      : `<p class="small muted">No backlash measured yet: Tune drive train's steering test measures the steering's every run; the floor test, each drive gearbox.</p>`;
  }
  function bqHtml() {
    const head = `<div class="panel bq-head"><div class="row spread">
        <p class="small">Loose crimps, plugs with no strain relief, CAN wires that rub, bolts backing out: each leaves marks in what the robot records before it fails. This reads them.</p>
        <div class="row"><label class="row small" data-tip="trouble.bq-folder">Match logs from <input id="bq-folder" value="${esc(bqFolder())}" placeholder="this robot's pulled logs, or a folder"></label>
          <button class="btn primary" id="bq-run" data-tip="trouble.bq-run"${bqBusy ? " disabled" : ""}>${bqBusy ? "Reading…" : bq ? "Check again" : "Check the build"}</button></div></div></div>`;
    if (bqBusy && !bq) return head + `<div class="panel"><p class="hint" role="status">Reading the saved runs and the newest logs: a few seconds a log.</p></div>`;
    if (!bq) return head;
    if (!bq.ok) return head + `<div class="panel"><div class="callout warn">${esc(bq.error || "Couldn't read them.")}</div></div>`;
    const F = bq.findings || [], rd = bq.read || {};
    const list = F.length ? F.map(bqFindingHtml).join("")
      : `<div class="callout ok">Nothing found in what was read. That's good news, not proof: see what it can't see.</div>`;
    return head + `<div class="bq-body">
      <section class="bq-list" aria-label="What it found">${bq.unreadable && bq.unreadable.length ? `<p class="small muted">Couldn't read: ${esc(bq.unreadable.join("; "))}</p>` : ""}${list}</section>
      <aside class="bq-side" aria-label="What it read">
        <section class="ts-lane-box"><h3 data-tip="trouble.bq-read">What it read</h3>
          <ul class="small bq-read">
            <li>${srcChip("log")} ${rd.logs ? `${rd.logs} match log${rd.logs === 1 ? "" : "s"}${rd.source === "robot" ? " pulled off this robot" : " in the folder"}, ${rd.hits} hit${rd.hits === 1 ? "" : "s"} found. The same reads as After the match, so the two agree.`
              : rd.source === "robot" ? "No match logs pulled off this robot yet: From the logs copies them, or name a folder above." : "No match logs in that folder."}${rd.simulated_skipped ? ` (${rd.simulated_skipped} from the simulator skipped)` : ""}</li>
            ${rd.can_budget ? `<li>${srcChip("log")} ${esc(rd.can_budget)}</li>` : ""}
            <li>${srcChip("runs")} Steering slack: ${rd.steer_sessions || 0} session${rd.steer_sessions === 1 ? "" : "s"}; drive: ${rd.drive_sessions || 0}${(rd.mechanisms || []).length ? `; mechanisms: ${esc(rd.mechanisms.join(", "))}` : ""}</li></ul></section>
        <section class="ts-lane-box"><h3 data-tip="trouble.bq-backlash"><span class="term" tabindex="0" data-learn="backlash">Backlash</span>, each session</h3>${bqBacklashHtml(bq.backlash, bq.units)}</section>
        <section class="ts-lane-box"><h3 data-tip="trouble.bq-cant">What it can't see</h3>
          <ul class="small bq-cant">${(bq.cant_see || []).map(s => `<li>${esc(s)}</li>`).join("")}</ul></section>
      </aside></div>`;
  }

  // Off the field (decision 439, Stuart 12-25: "plug it in to the robot just as we get off the field
  // to see what we may need to fix or look at"). With the robot still on, the server reads what it
  // counted since it was switched on and what it shows now (offfield.py); Check now also copies its
  // newest log and adds After the match's read of it. One list, the worst first, each item beside
  // where it came from. Opening the view reads what is here already; only the button copies a log.
  let off = null, offBusy = "", offNote = "", offPull = null;
  const OF_LEVELS = [["bad", "Fix before the next match", "✕"], ["warn", "Look at", "!"], ["info", "Worth knowing", "i"]];
  const offWait = ms => new Promise(r => setTimeout(r, ms));
  const offLong = s => s == null ? "" : s < 90 ? `${Math.round(s)} s` : s < 5400 ? `${Math.round(s / 60)} min` : `${Math.round(s / 3600)} h`;
  function paintField() { if (homeView === "field" && !current) paintList(); }
  // The list in a few words, beside the button: "3 to fix, 8 to look at".
  function offTally() {
    const c = (off && off.ok && off.counts) || {};
    const said = [[c.bad, "to fix"], [c.warn, "to look at"], [c.info, "worth knowing"]].filter(x => x[0]).map(x => `${x[0]} ${x[1]}`);
    return !off || !off.ok ? "" : said.length ? said.join(", ") : "Nothing found";
  }
  async function offRead(log) {
    try { return await App.api("/api/offfield" + (log ? "" : "?log=0")); }
    catch (e) { return { ok: false, error: String(e.message || e) }; }
  }
  async function checkField(copy) {
    if (offBusy) return;
    offBusy = "robot"; offNote = ""; offPull = null;
    paintField();
    let r = await offRead(false);
    if (r.ok) { off = r; paintField(); }
    if (copy && r.ok && r.connected) {
      offBusy = "copy";
      paintField();
      try {
        let p = await App.api("/api/postmatch/pull", { n: 1 });
        if (!p.ok) offNote = p.error || "The log copy didn't start.";
        for (let i = 0; p.ok && i < 240 && ["finding", "pulling"].includes((p.pull || {}).state); i++) {
          offPull = p.pull;
          paintField();
          await offWait(500);
          p = await App.api("/api/postmatch/pull");
        }
        if (p.ok && (p.pull || {}).state === "error") offNote = p.pull.error || "The log copy failed.";
      } catch (e) { offNote = String(e.message || e); }
      offPull = null;
    }
    offBusy = "log";
    paintField();
    r = await offRead(true);
    off = r.ok || !off ? r : off;
    offBusy = "";
    paintField();
    const h = $("#of-h", root);
    if (h && homeView === "field" && !current) h.focus();
  }
  function fieldItemHtml(x) {
    const title = id => (symptoms.find(s => s.id === id) || {}).title || id;
    const mark = (OF_LEVELS.find(l => l[0] === x.level) || OF_LEVELS[1])[2];
    const chips = typeof Learn !== "undefined" && Learn.chips ? Learn.chips(x.learn || []) : "";
    const known = x.symptom && symptoms.some(s => s.id === x.symptom);
    return `<article class="bq-f of-f ${esc(x.level)}">
      <h4><span class="bq-lvl" aria-hidden="true">${mark}</span>${esc(x.title)}</h4>
      ${x.seen.length ? `<ul class="of-seen">${x.seen.map(s => `<li>${esc(s)}</li>`).join("")}</ul>` : ""}
      <p class="small muted">From ${esc(x.source)}.</p>
      ${x.where ? `<p><b>Where to look:</b> ${esc(x.where)}</p>` : ""}
      ${x.do ? `<p><b>${x.source === "the match log" ? "First check" : "Do"}:</b> ${esc(x.do)}</p>` : ""}
      <div class="bq-links">${chips}
        ${known ? `<button class="linkbtn" data-open="${esc(x.symptom)}" data-tip="trouble.sym.${esc(x.symptom)}" data-quiet>Work through: ${esc(title(x.symptom))}</button>` : ""}
        ${x.source === "the match log" ? `<button class="linkbtn" data-home="logs" data-tip="trouble.field-log" data-quiet>Its causes and its timeline, in From the logs</button>` : ""}</div>
    </article>`;
  }
  function fieldHtml() {
    const busy = { robot: "Reading the robot…", copy: `Copying the robot's newest log${offPull && offPull.file ? `: ${offPull.file}` : ""}…`, log: "Reading the log: a few seconds…" }[offBusy] || "";
    const head = `<div class="panel bq-head"><div class="row spread">
        <p class="small">Plug in before the robot is switched off: what it counted during the match (drops off the CAN bus, restarts, faults) is lost when it is. This reads those counts, what the robot shows now, and its newest log.</p>
        <div class="row"><span class="small muted" role="status">${esc(busy || offTally())}</span>
          <button class="btn primary" id="of-run" data-tip="trouble.field-run"${offBusy ? " disabled" : ""}>${off ? "Check again" : "Check now"}</button></div></div></div>`;
    if (!off) return head + `<div class="panel"><p class="hint" role="status">${offBusy ? esc(busy) : "Check now reads the robot and copies its newest log. Without a robot it reads the newest log already on this laptop."}</p></div>`;
    if (!off.ok) return head + `<div class="panel"><div class="callout warn">${esc(off.error || "Couldn't check.")}</div></div>`;
    const I = off.items || [], L = off.log;
    const groups = OF_LEVELS.map(([k, label]) => {
      const mine = I.filter(x => x.level === k);
      return mine.length ? `<h3 class="of-group ${k}"${k === (I[0] || {}).level ? ` id="of-h" tabindex="-1"` : ""}>${label} <span class="chip">${mine.length}</span></h3>${mine.map(fieldItemHtml).join("")}` : "";
    }).join("");
    const none = `<div class="callout good" id="of-h" tabindex="-1">Nothing to fix that ${off.connected ? "the robot or its log shows" : L ? "the log shows" : "could be read"}. That's good news, not proof: see what it can't tell.</div>`;
    const robot = !off.connected ? "Not connected: nothing read from the robot."
      : !off.library ? "Connected, but its code doesn't publish Sloth Tune's counts."
      : `Connected${off.mode ? `, ${esc(String(off.mode).toLowerCase())}` : ""}${off.uptime_s != null ? `; up for ${offLong(off.uptime_s)}` : ""}${off.restarted ? " (started after the match)" : ""}.`;
    const log = !off.log_read ? "Not read yet."
      : L ? `${esc(L.label || L.name)} <span class="mono">${esc(L.name)}</span>, ended ${offLong(L.age_s)} ago${L.simulated ? " (a simulator wrote it)" : ""}.${L.left_out ? ` ${L.left_out} more of its issues are in From the logs.` : ""}`
      : "None on this laptop for this robot.";
    const cant = (off.cant || []).concat(L ? (L.cant || []).slice(0, 3) : []);
    return head + `<div class="bq-body">
      <section class="bq-list" aria-label="What to fix or look at">${groups || none}
        <p class="small muted">Whatever this list says, a fresh battery goes in before the next match, and the Post-flight list's checks are still a person's.</p></section>
      <aside class="bq-side" aria-label="What it read">
        <section class="ts-lane-box"><h3 data-tip="trouble.field-read">What it read, at ${esc(off.when || "")}</h3>
          <ul class="small bq-read">
            <li>${srcChip("robot")} ${robot}</li>
            <li>${srcChip("log")} ${log}</li>
            ${offNote ? `<li class="warn-ink">The log wasn't copied: ${esc(offNote)}</li>` : ""}</ul></section>
        <section class="ts-lane-box"><h3 data-tip="trouble.field-clean">Checked and clean</h3>
          ${(off.clean || []).length ? `<ul class="small bq-cant">${off.clean.map(s => `<li>${esc(s)}</li>`).join("")}</ul>` : `<p class="small muted">Nothing could be called clean from what was read.</p>`}</section>
        <section class="ts-lane-box"><h3 data-tip="trouble.field-cant">What it can't tell</h3>
          <ul class="small bq-cant">${cant.map(s => `<li>${esc(s)}</li>`).join("")}
            <li>What only eyes and hands find: a loose bolt, a bent part, worn tread, a frayed belt.</li></ul></section>
      </aside></div>`;
  }

  // Decision 651: Start here asks one thing at a time: what the robot is doing wrong, then which
  // problem is closest. Every problem on one page (the board) stays one press away, and a laptop
  // that chose the board keeps it as its first page.
  let pickGroup = null, boardFirst = false;
  try { boardFirst = localStorage.getItem("slothtune.trouble.board") === "1"; } catch (e) { /* no storage: the questions each time */ }
  function setBoard(on) {
    boardFirst = on;
    pickGroup = null;
    try { localStorage.setItem("slothtune.trouble.board", on ? "1" : "0"); } catch (e) { /* not kept */ }
    paintList();
    focusPick();
  }
  function focusPick() {
    const h = $("#ts-pick-h", root) || $("#ts-board-h", root);
    if (h) h.focus();
  }
  // Decision 705: Start here takes typed words too. They go to findproblem.py, which holds the checks' own
  // words; the problems they fit take the nine choices' place, the closest first, and the student picks.
  let findQ = "", findIds = null, findViews = [], findRead = [], findSeq = 0, findTimer = null;
  // Decision 721: words about a status light, or about parts coming loose, fit a lookup. It is offered before
  // the problems, and the cards stay six in all: more is a list to read, and would not fit a laptop's window.
  const findLooks = () => (findQ.trim() && findViews || []).filter(v => v && (v.view === "lights" || v.view === "quality")).slice(0, 2);
  const findFound = () => (findQ.trim() && findIds || []).map(id => symptoms.find(x => x.id === id)).filter(Boolean).slice(0, 6 - findLooks().length);
  const findMiss = () => !!findQ.trim() && !!findIds && !findFound().length && !findLooks().length;
  // The line over question 1 says which question this is, or what the typed words found: a line of its
  // own under the box put the nine choices 13 px out of a laptop's window.
  // Decision 740: a typed word with a slip of the fingers in it was read as another word. The line says
  // which, so a wrong guess is seen; the rest of it is shorter then, so that it stays one line.
  const findReadAs = () => { const r = (findQ.trim() && findRead || []).filter(p => p && p.length === 2);
    return r.length ? `${r[0][0]} as ${r[0][1]}${r.length > 1 ? ` (and ${r.length - 1} more)` : ""}` : ""; };
  function findNote() {
    const n = findFound().length, looks = findLooks().length, read = findReadAs();
    if (read && (n || looks)) return `Read ${read}: ${[looks ? (looks === 1 ? "a lookup" : "two lookups") : "", n ? (n === 1 ? "1 problem" : n + " problems") : ""]
      .filter(Boolean).join(" and ")} ${looks + n === 1 ? "fits" : "fit"}${looks ? "" : ", the closest first"}. Pick one, or type it again.`;
    if (read && findMiss()) return `Read ${read}: no problem fits. Say what it does and which part, or pick below.`;
    if (looks) return `${looks === 1 ? "A lookup" : "Two lookups"}${n ? ` and ${n === 1 ? "1 problem" : n + " problems"}` : ""} ${
      looks + n === 1 ? "fits" : "fit"} those words. Pick one, or clear the box for the nine choices.`;
    return n ? `${n === 1 ? "1 problem fits" : n + " problems fit"} those words, the closest first. Pick one, or clear the box for the nine choices.`
      : findMiss() ? "No problem fits those words. Say what it does and which part, or pick below."
      : "Question 1 of 2 \u00b7 Pick what you see it do, not what you think is broken.";
  }
  function pickOutHtml() {
    const found = findFound(), looks = findLooks();
    const look = v => v.view === "lights"
      ? `<button class="ts-pick-card" data-view="lights" data-device="${esc(v.device || "")}" data-tip="trouble.lights" data-quiet>
        <span class="ts-pick-t">Look up a status light${v.device && Blinks.DEVICES[v.device] ? ": " + esc(v.device) : ""}</span><span class="ts-pick-s">What each color and blink of a device's light means, and what to do about it.</span></button>`
      : `<button class="ts-pick-card" data-view="quality" data-tip="trouble.quality" data-quiet>
        <span class="ts-pick-t">Check the build quality</span><span class="ts-pick-s">Reads the saved runs and the match logs for loose power joints, plugs that drop out and parts that rub.</span></button>`;
    if (found.length || looks.length) return `<div class="ts-pick-grid two">${looks.map(look).join("")}${found.map(s => `<button class="ts-pick-card" data-open="${esc(s.id)}" data-tip="trouble.sym.${esc(s.id)}" data-quiet>
        <span class="ts-pick-t">${esc(s.title)}</span><span class="ts-pick-s">${esc(s.looks_like)}</span></button>`).join("")}</div>`;
    return `<div class="ts-pick-grid">${entry.map(x => `<button class="ts-pick-card" data-pick="${esc(x.key)}" data-tip="trouble.pick" data-quiet>
        <span class="ts-group-ic">${branchIcon(x.key)}</span><span class="ts-pick-t">${esc(x.label)}</span><span class="ts-pick-s">${esc(x.looks_like)}</span></button>`).join("")}</div>`;
  }
  function wireFind() {
    const out = $("#ts-pick-out", root);
    if (!out) return;
    // A problem opened from here goes back to here: the words and what they fit, not the problem's group.
    $$("[data-open]", out).forEach(b => b.onclick = async () => { await open(b.dataset.open); pickGroup = null; });
    $$("[data-pick]", out).forEach(b => b.onclick = () => { pickGroup = b.dataset.pick || null; paintList(); focusPick(); });
    $$("[data-view]", out).forEach(b => b.onclick = () => {
      if (b.dataset.view === "lights") { showLights(Blinks.DEVICES[b.dataset.device] ? b.dataset.device : lightsDevice, null); return; }
      homeView = "quality"; lightsFrom = null; lightsReturn = null;
      paintList();
      if (!bq && !bqBusy) loadBq();
    });
  }
  function paintFind() {
    const out = $("#ts-pick-out", root);
    if (!out) return;
    out.innerHTML = pickOutHtml();
    const note = $("#ts-find-note", root);
    if (note) { note.textContent = findNote(); note.classList.toggle("warn-ink", findMiss()); }
    wireFind();
  }
  function findNow() {
    clearTimeout(findTimer);
    const q = findQ.trim(), seq = ++findSeq;
    if (!q) { findIds = null; findViews = []; findRead = []; paintFind(); return; }
    App.api("/api/symptoms/find?q=" + encodeURIComponent(q)).then(r => {
      if (seq !== findSeq) return;      // a later keystroke has asked since
      findIds = (r && r.ids) || [];
      findViews = (r && r.views) || [];
      findRead = (r && r.read) || [];
      paintFind();
    }).catch(() => { if (seq === findSeq) { findIds = null; findViews = []; findRead = []; paintFind(); } });
  }
  function pickHtml() {
    const g = entry.find(x => x.key === pickGroup);
    const whole = `<button class="linkbtn" data-board="1" data-tip="trouble.board" data-quiet>${g ? "see" : "See"} every problem on one page</button>`;
    if (!g) return `<section class="ts-board ts-pick" aria-labelledby="ts-pick-h">
      <div class="ts-pick-top"><div>
        <p class="ts-kicker${findMiss() ? " warn-ink" : ""}" id="ts-find-note" role="status">${esc(findNote())}</p>
        <h3 id="ts-pick-h" tabindex="-1" data-tip="trouble.entry">What is the robot doing wrong?</h3></div>
        <label class="ts-find-box"><span>Or type what you see</span>
          <input type="search" id="ts-find-q" data-tip="trouble.find" placeholder="arm falls, wheel backwards" maxlength="120" autocomplete="off" spellcheck="false" enterkeyhint="search" value="${esc(findQ)}"></label></div>
      <div class="ts-pick-out" id="ts-pick-out">${pickOutHtml()}</div>
      <p class="small ts-board-foot">Know which problem it is? ${whole}.
        Things keep coming loose? <button class="linkbtn" data-home="quality" data-tip="trouble.quality">Check the build quality</button>.
        Just off the field? <button class="linkbtn" data-home="field" data-tip="trouble.field">Check the robot before it is switched off</button>.</p>
    </section>`;
    const sym = id => symptoms.find(x => x.id === id) || { title: id, looks_like: "" };
    return `<section class="ts-board ts-pick" aria-labelledby="ts-pick-h">
      <p class="ts-kicker"><button class="linkbtn" data-pick="" data-tip="trouble.pick-back" data-quiet>\u2039 Question 1</button> \u00b7 Question 2 of 2 \u00b7 ${esc(g.label)}</p>
      <h3 id="ts-pick-h" tabindex="-1">Which of these is closest to what you see?</h3>
      <div class="ts-pick-grid${g.symptoms.length > 8 ? "" : " two"}">${g.symptoms.map(id => `<button class="ts-pick-card" data-open="${esc(id)}" data-tip="trouble.sym.${esc(id)}" data-quiet>
        <span class="ts-pick-t">${esc(sym(id).title)}</span><span class="ts-pick-s">${esc(sym(id).looks_like)}</span></button>`).join("")}</div>
      <p class="small ts-board-foot">None of these? Go back to question 1, or ${whole}.</p>
    </section>`;
  }
  function entryHtml() {
    if (!entry.length) return "";
    if (!causeStates && !causeLoading) loadCauses();
    // Decision 703: on question 2 (class q2) a touch screen on a short window drops the five steps, which
    // question 1 showed: a branch of seven problems is four rows of cards, and they need the room.
    return `<div class="panel ts-entry${!boardFirst && pickGroup ? " q2" : ""}">${flowHtml()}<div class="ts-entry-main">${boardFirst ? boardHtml() : pickHtml()}${laneHtml()}</div></div>`;
  }

  // The first page shows one view at a time: Start here (the one way in), every problem grouped, the
  // robot's messages, or the status lights. Side by side, none fit a laptop screen, and Start here
  // beside the grouped list was two ways in to the same problems. The switch carries the messages'
  // count, red while an error keeps happening.
  let homeView = "symptoms";
  // Decision 736: Robot messages too. Its list allowed 110 px for the heading; by finger the heading is taller,
  // and a list longer than the window scrolled the page.
  const LIST_VIEWS = ["symptoms", "all", "quality", "logs", "field", "history", "lights", "msgs"];
  // From the logs (decision 310b, Stuart 12-11: "a version of the match log checker inside of the
  // troubleshooting tab ... while we are troubleshooting things in the shop"): logcheck.js, the same
  // checker as the Checklist's Post-flight, worded for logs, the issue list left and the issue it opens
  // right. Its two panels are made once and moved into each repaint, so what it read and the open
  // issue survive one.
  let lc = null, trShown = false;
  const lcPanel = document.createElement("section"), lcDetail = document.createElement("section");
  lcPanel.className = "panel pm lc-panel";
  lcPanel.setAttribute("aria-labelledby", "lc-h");
  lcDetail.className = "panel pm-detail lc-detail";
  lcDetail.setAttribute("aria-labelledby", "lc-dh");
  lcDetail.tabIndex = -1;
  function mountLogs() {
    const w = $("#ts-lc", root);
    if (!w) return;
    w.append(lcPanel, lcDetail);
    lc = lc || LogCheck.create({ panel: lcPanel, detail: lcDetail, key: "lc", shop: true, closeLabel: null, autoOpen: true,
      symptom: (id, log) => open(id, log), active: () => trShown && homeView === "logs" && !current });
    lc.paint();
  }
  // On a laptop screen the problem views fit the work area, scrolling inside themselves (style.css
  // .ts-home), never the page.
  function paintList() {
    // Decision 705: a repaint while someone types in Start here's box keeps their place in it.
    const typing = document.activeElement && document.activeElement.id === "ts-find-q"
      ? [document.activeElement.selectionStart, document.activeElement.selectionEnd] : null;
    const on = k => `data-home="${k}" class="${homeView === k ? "on" : ""}" aria-pressed="${homeView === k}"`;
    root.innerHTML = `<div class="stack${LIST_VIEWS.includes(homeView) ? " ts-home" : ""}">
      <div class="panel ts-watch" id="ts-watch">${watchHtml(lastWatch)}</div>
      <div class="panel"><div class="row spread">
          <h2 data-tip="trouble.list">${{ symptoms: "Troubleshoot: start from what you see", all: "Every problem, grouped", msgs: "What the robot keeps reporting", lights: "What does its status light mean?", quality: "Build quality: what the robot's records show", logs: "From the logs: what the robot recorded", history: "History: what was tried, problem by problem", field: "Off the field: what to fix before the next match" }[homeView]}</h2>
          <div class="row"><button class="btn" id="tr-net" data-tip="net.check">Check the networks</button>
          <div class="seg" role="group" aria-label="Show">
            <button ${on("symptoms")} data-tip="trouble.list">Start here</button>
            <button ${on("field")} data-tip="trouble.field">Off the field</button>
            <button ${on("all")} data-tip="trouble.all">All problems</button>
            <button ${on("msgs")} data-tip="trouble.msgs">Robot messages <span id="tr-msgs-count" class="chip"></span></button>
            <button ${on("lights")} data-tip="trouble.lights">Status lights</button>
            <button ${on("quality")} data-tip="trouble.quality">Build quality</button>
            <button ${on("logs")} data-tip="trouble.logs">From the logs</button>
            <button ${on("history")} data-tip="trouble.history">History</button></div></div></div>
        ${homeView === "all" ? `<p class="hint wide">Pick the closest. Then answer one yes/no question at a time: <b>yes means that part is fine</b>, and the first <b>no</b> is usually the cause. The questions go cheapest and most likely first; nothing needs the robot moving until the motionless checks pass.</p>`
          : homeView === "lights" ? `<p class="hint wide">Pick the device, then find its light's color and pattern. Each row says what it means and what to do; with the robot connected, the rows it should be showing now are marked.</p>`
          : homeView === "msgs" ? `<div class="row spread"><p class="small muted" id="tr-msgs-src"></p>
              <button class="btn small" id="tr-msgs-clear" data-tip="trouble.msgs-clear" data-quiet>Clear the counts</button></div>` : ""}</div>
      ${homeView === "symptoms" ? `<div class="ts-home-body">${entryHtml() || symptomsHtml()}</div>`
        : homeView === "all" ? `<div class="ts-home-body">${symptomsHtml()}</div>`
        : homeView === "quality" ? `<div class="ts-home-body bq">${bqHtml()}</div>`
        : homeView === "logs" ? `<div class="ts-home-body lc-wrap" id="ts-lc"></div>`
        : homeView === "field" ? `<div class="ts-home-body bq">${fieldHtml()}</div>`
        : homeView === "history" ? `<div class="ts-home-body ts-hist">${histHtml()}</div>`
        : homeView === "lights" ? lightsHtml()
        : `<div class="panel tr-msgs"><div id="tr-msgs-list" class="tr-msgs-list"></div></div>`}</div>`;
    $$(".symptom, [data-open]", root).forEach(b => b.onclick = () => open(b.dataset.id || b.dataset.open));
    markOpening();
    $$("[data-by]", root).forEach(b => b.onclick = () => { groupBy = b.dataset.by; cat = "all"; saveGroups(); paintList(); });
    $$("[data-cat]", root).forEach(b => b.onclick = () => { cat = b.dataset.cat; saveGroups(); paintList(); });
    $("#tr-net", root).onclick = () => App.checkNetworks();
    const run = $("#ts-diag-run", root);
    if (run) run.onclick = () => runDiagnostics();
    const fromLog = $("#ts-diag-log", root);
    if (fromLog) fromLog.onclick = pickLog;
    const again = $("#tr-lint-again", root);
    if (again) again.onclick = () => { causeStates = null; paintList(); };
    const bqRun = $("#bq-run", root);
    if (bqRun) bqRun.onclick = loadBq;
    const bqF = $("#bq-folder", root);
    if (bqF) bqF.onkeydown = ev => { if (ev.key === "Enter") { ev.preventDefault(); loadBq(); } };
    $$("[data-pick]", root).forEach(b => b.onclick = () => { pickGroup = b.dataset.pick || null; paintList(); focusPick(); });
    $$("[data-board]", root).forEach(b => b.onclick = () => setBoard(b.dataset.board === "1"));
    wireFind();
    const fq = $("#ts-find-q", root);
    if (fq) {
      // Its hover card sits where the answers go: the first letter typed puts the card away.
      fq.oninput = () => { findQ = fq.value; if (typeof Learn !== "undefined") Learn.hide(); clearTimeout(findTimer); findTimer = setTimeout(findNow, 180); };
      fq.onkeydown = e => { if (e.key === "Enter") findNow(); };
      if (typing) { fq.focus(); try { fq.setSelectionRange(typing[0], typing[1]); } catch (e) { /* no caret to put back */ } }
    }
    $$("[data-home]", root).forEach(b => b.onclick = () => {
      homeView = b.dataset.home; lightsFrom = null; lightsReturn = null;
      if (homeView === "symptoms") { causeStates = null; pickGroup = null; }   // the files, or the robot, may have changed; the questions start over
      paintList();
      if (homeView === "quality" && !bq && !bqBusy) loadBq();   // the saved runs alone take a moment
      if (homeView === "field" && !off && !offBusy) checkField(false);   // what is here already; Check now copies the log
      if (homeView === "history") loadHist();
    });
    $$("[data-hist]", root).forEach(b => b.onclick = () => openHist(b.dataset.hist));
    const histBtn = $("#ts-hist-go", root);
    if (histBtn) histBtn.onclick = histGo;
    const ofRun = $("#of-run", root);
    if (ofRun) ofRun.onclick = () => checkField(true);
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
    mountLogs();
    wireWatch();
    wireHelp(root);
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
  // The list's words and rows: shared with the pane beside a problem's question (decision 465).
  function messagesSrc(r) {
    const src = !r.connected ? "Connect to the robot: it counts what the robot reports from then on."
      : `Since ${r.since_s < 90 ? "just now" : ago(r.since_s).replace(" ago", "") + " ago"}: the robot's alerts, and its console (${esc(r.console)}). "Still happening" means seen in the last minute.`;
    return src;
  }
  // Decision 736: a message the tool knows says what it means, once for each kind, and names the problems
  // to walk through. The list had every message and its count, and left a person to work out what
  // "timed out while waiting for Periodic Status 0" asks of them. Beside a problem's question, that
  // problem is not named again.
  function meansHtml(m, seen) {
    const k = m.known;
    if (!k) return "";
    if (seen.has(k.title)) return `<div class="small tr-msg-known"><b>What it means:</b> ${esc(k.title)}, as above.</div>`;
    seen.add(k.title);
    const P = (k.problems || []).filter(p => !current || p.id !== current.id);
    return `<div class="small tr-msg-known"><b>What it means:</b> ${esc(k.title)}. <b>Likely:</b> ${esc(k.cause)} <b>Try:</b> ${esc(k.fix)}</div>${
      P.length ? `<div class="small tr-msg-walk"><span>Walk through it:</span>${P.map(p =>
        `<button class="linkbtn" data-open="${esc(p.id)}" data-tip="trouble.msg-open" data-quiet>${esc(p.title)}</button>`).join("")}</div>` : ""}`;
  }
  function messagesHtml(r) {
    const M = r.messages || [], seen = new Set();
    const html = !M.length ? (r.connected ? `<p><span class="level ok">ok</span> Nothing reported.</p>` : "")
      : `<table class="t"><tbody>${M.map(m => `<tr class="${m.ongoing ? "ongoing" : ""}">
          <td><span class="level ${m.level === "error" ? "error" : "warn"}">${m.level}</span></td>
          <td><div class="tr-msg-text">${esc(m.text)}</div>
            <div class="small muted">${m.where ? esc(m.where) + " · " : ""}${m.source === "alert" ? "alert" : "console"} · <span data-msg-now>first ${ago(m.first_ago_s)}, last ${ago(m.last_ago_s)}</span></div>${meansHtml(m, seen)}</td>
          <td class="num"><b data-msg-now>${m.count}×</b>${m.ongoing ? `<div><span class="chip ${m.level === "error" ? "bad" : "warn"}">still happening</span></div>` : `<div class="small muted">stopped</div>`}</td></tr>`).join("")}</tbody></table>`;
    return html;
  }
  // The times and the counts change at every read (every 2 s); a row's own words do not. An unchanged list
  // keeps its rows and only those numbers are written again, as the watch above does: a link that was
  // replaced while it was being pressed lost the press, and focus and its tip with it.
  const NOW = /(<(?:span|b) data-msg-now>)[^<]*/g;
  function putMsgs(box, html) {
    const key = html.replace(NOW, "$1");
    if (box._k === key) {
      const t = document.createElement("div");
      t.innerHTML = html;
      const now = $$("[data-msg-now]", t);
      $$("[data-msg-now]", box).forEach((el, i) => { if (now[i] && el.textContent !== now[i].textContent) el.textContent = now[i].textContent; });
      return;
    }
    box._k = key;
    box.innerHTML = html;
    // Beside a question this leaves one problem for another: handTo notes it in the record and the problem
    // that opens leads back to the check (decision 698). From the list there is nothing to lead back to.
    $$("[data-open]", box).forEach(b => b.onclick = () => handTo(b.dataset.open));
  }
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
    const src = messagesSrc(r);
    const src_el = $("#tr-msgs-src", root);
    if (src_el._t !== src) { src_el._t = src; src_el.innerHTML = src; }
    const html = messagesHtml(r);
    putMsgs(list, html);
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
      else for (const k of ["data-light-dev", "data-home", "data-cat", "data-by", "data-light-go", "data-pick", "data-open"]) {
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

  // While a problem opens, the tab's own refresh waits: it would ask about the problem being left,
  // and its answer, landing second, would make that one's case the open one again.
  let opening = false;
  // ``log`` (decision 505): opened from a problem the match logs show, { check, said }.
  let logFirst = false;   // its check is asked first, until a person goes back to another
  // Decision 713: a problem takes a third of a second to open, longer on a busy laptop: its checks are read
  // against the robot's files and logs first. Until then the list looked as if the press had missed. A
  // second press was a second open at the same moment: the server answers both at once, the page could end
  // on one problem with the other's case the open one, and the next answer went into the wrong record. The
  // problem pressed is marked at once, the tab waits, and problems open one at a time, in the order pressed.
  let openLine = Promise.resolve(), openGuard = 0;
  const openIds = [];     // the problems pressed and not open yet, in the order pressed
  // The list is repainted while a problem opens (showing the tab does it): the mark is put back each time.
  function markOpening() {
    if (openIds.length) $$(".symptom, [data-open]", root).forEach(b => { if (openIds.includes(b.dataset.id || b.dataset.open)) b.setAttribute("aria-busy", "true"); });
  }
  function open(id, log) {
    opening = true;
    openIds.push(id);
    root.classList.add("ts-opening");
    markOpening();
    clearTimeout(openGuard);
    openGuard = setTimeout(() => root.classList.remove("ts-opening"), 8000);   // a server that never answers locks nobody out
    const run = async () => {
      try { await openNow(id, log); } finally {
        openIds.shift();
        if (!openIds.length) { opening = false; clearTimeout(openGuard); root.classList.remove("ts-opening"); }
      }
    };
    return (openLine = openLine.then(run, run));
  }
  async function openNow(id, log) {
    App.show("trouble");
    const same = !!current && current.id === id && seen;   // opened again from inside it (the network check)
    // Back returns to the list it was picked from: Start here, or every problem grouped.
    if (homeView !== "all") homeView = "symptoms";
    pickGroup = (entry.find(b => b.symptoms.includes(id)) || {}).key || null;
    // Decision 464: the problem opens with its case: a new one, or the one left open, answers and all.
    const r = await App.api("/api/trouble/case", { action: "open", symptom: id, ...(log ? { log } : {}) }).catch(() => null);
    const ev = r && r.ev;
    logFirst = true;
    if (!ev || !Array.isArray(ev.checks)) {
      App.toast((r && r.error) || "Couldn't open that problem.", 6000);
      current = null;
      caseNow = null;
      cameFrom = handOver = null;
      cameBefore = [];
      backing = false;
      paintList();
      return;
    }
    current = ev;
    caseNow = r.case || null;
    // Decision 698: where this problem was opened from stays with it while it is the one open.
    const back = backing;
    ({ from: cameFrom, before: cameBefore } = cameTo(ev.id, cameFrom, cameBefore, handOver, back));
    handOver = null;
    backing = false;
    noteDraft = "";
    sideFor = "";
    // Today's evidence first; then what a person answered in this case before.
    const was = r.restored || [];
    overs = new Set(was.map((x, i) => x && x.over ? i : -1).filter(i => i >= 0));   // decision 472
    answers = current.checks.map((c, i) => overs.has(i) ? "yes" : c.auto_answer || (was[i] && was[i].by === "you" ? was[i].a : null));
    resetWalk();
    walkFromCase(caseFits(caseNow, current.checks));
    if (again >= 0 && answers[again] === "yes" && goneAsk < 0) again = -1;
    // Decision 647: a problem picked from the list opens on what it looks like. One the logs sent here, or
    // one already being worked, opens on its check.
    // Decision 672: a deploy since then stopped at a step a person had called fine. That check is open again.
    const asked = r.asked_again || [];
    const worked = was.some(x => x && x.by === "you") || again >= 0 || fixedSet.size > 0;
    // Decision 676: a case last worked hours or days ago. Its answers are as old as that day: the page says
    // so and asks, before a check is skipped on their word.
    pickup = !same && !back && !log && !asked.length && worked && r.picked_up
      ? { t: r.picked_up.t, mine: was.map((x, i) => x && x.by === "you" && (overs.has(i) || !current.checks[i].auto_answer) ? i : -1).filter(i => i >= 0) } : null;
    seen = !pickup && (same || back || !!log || worked || asked.length > 0);
    paint();
    focusNow();
    if (asked.length) saysAgain(current.checks[asked[0]]);
  }

  // ---------------------------------------------------------------- the case file (decision 464)
  // Every answer, test run, change and note made while a problem is open is kept, in order, so the
  // work can be checked later and carried on another day. The server keeps it (caselog.py); this pane
  // repaints by itself, so the question, its picture and a note half typed stay as they are.
  const clock = t => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const dayOf = t => new Date(t * 1000).toLocaleDateString([], { month: "short", day: "numeric" });
  const stamp = t => `${dayOf(t)}, ${clock(t)}`;
  const dot = s => { s = String(s || "").trim(); return !s || /[.!?]$/.test(s) ? s : s + "."; };
  const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
  const val = v => v === undefined ? "not set" : typeof v !== "number" ? String(JSON.stringify(v)).slice(0, 48)
    : Number.isInteger(v) ? String(v) : String(+v.toPrecision(4));
  const changeWords = ch => (ch || []).slice(0, 6).map(x => `${String(x.key).replace(/\//g, " ")} ${val(x.old)} \u2192 ${val(x.new)}`).join("; ")
    + ((ch || []).length > 6 ? `; and ${ch.length - 6} more` : "");
  // Only what there is: "3 answers \u00b7 4 runs", never "0 notes".
  const countsWords = k => [[k.answers, "answer"], [k.runs, "run"], [k.changes, "change"], [k.notes, "note"]]
    .filter(x => x[0]).map(x => plural(x[0], x[1])).join(" \u00b7 ") || "nothing answered yet";
  function snapWords(s) {
    if (!s) return "";
    const flags = (s.flags || []).length ? ` The live watch was flagging: ${s.flags.join("; ")}.` : "";
    if (!s.connected) return "The robot was not connected." + flags;
    const where = s.env === "SIM" ? " (the simulator)" : s.env ? `, ${whereWord(s.env).toLowerCase()}` : "";
    return `The robot was connected${where}${typeof s.battery === "number" ? `, battery ${s.battery.toFixed(1)} V` : ""}.` + flags;
  }
  const backBtn = i => `<button class="btn small" data-case-back="${i}" data-tip="trouble.case-back" data-quiet data-needs-library>Put the gains back</button>`;
  // One entry: its time, a mark (never color alone), what happened, and what can be done with it.
  // ``live``: the case being worked, where a change can be put back; History only reads.
  function logLine(e, i, live) {
    let mark = "\u00b7", tone = "", text = "", btn = "";
    const s = `<b>${esc(e.short || "A check")}</b>`;
    if (e.kind === "open") text = `Opened. ${esc(snapWords(e.snapshot))}`;
    else if (e.kind === "reopen") text = "Opened again.";
    else if (e.kind === "pickup") {
      mark = "\u21ba";
      const since = e.since ? ` (last worked ${esc(stamp(e.since))})` : "";
      text = e.how === "start" ? `Picked up again${since}: <b>started over</b>, every check asked again.` : `Picked up again${since}: carried on with the answers from then.`;
    }
    else if (e.kind === "answer" && e.a === "yes") { mark = "\u2713"; tone = "ok"; text = e.over ? `${s}: the tool flagged it; marked not the cause here.` : `${s}: fine.`; }
    else if (e.kind === "answer" && e.a === "no") {
      mark = "\u2715"; tone = "bad";
      text = e.by === "tool" ? `${s}: the tool found it not fine. ${esc(dot(e.said))}` : `${s}: not fine. Marked as the cause.`;
    } else if (e.kind === "answer") {
      mark = "\u21ba";
      text = e.by === "tool" ? `${s}: the tool no longer finds a problem here.`
        : `${s}: asked again${e.why === "fixed" ? " after a fix" : e.why === "deploy" ? ": a deploy since then stopped at this step" : ""}${e.after ? ", with the checks after it" : ""}.`;
    } else if (e.kind === "note") text = `<span class="ts-log-note">${esc(e.text)}</span>`;
    else if (e.kind === "run") {
      const many = e.n > 1;
      text = `Ran <b>${esc(TEST_NAME[e.test] || e.test)}</b>${many ? ` ${e.n} times, from ${esc(clock(e.first))}` : ""}. ${many ? "The last: " : ""}`
        + esc(dot(e.said || (e.outcome === "DONE" ? "It finished" : `It ended early (${String(e.outcome || "no result").toLowerCase()})`)))
        + (e.found && e.found.length ? ` It found: ${esc(dot(e.found.join("; ")))}` : "")
        + (e.changes ? ` Gains over these runs: ${esc(changeWords(e.changes))}.` : "");
      btn = `<button class="btn small" data-case-run="${esc(e.file)}" data-tip="trouble.case-run" data-quiet>Open the ${many ? "last " : ""}run</button>`
        + (live && e.changes ? backBtn(i) : "");
    } else if (e.kind === "gains") {
      text = `The robot's gains changed: ${esc(changeWords(e.changes))}.${e.why ? ` <span class="muted">${esc(dot(e.why))}</span>` : ""}`;
      btn = live ? backBtn(i) : "";
    } else if (e.kind === "edit") {
      const rows = (e.edits || []).slice(0, 4).map(x => `${esc(x.path.join("."))} ${esc(val(x.old))} \u2192 ${esc(val(x.new))}`);
      const more = (e.n || rows.length) - rows.length;
      text = `Changed ${esc((e.files || []).join(", ") || "a file")}${rows.length ? `: ${rows.join("; ")}${more > 0 ? `; and ${more} more` : ""}` : ""}.`;
      btn = live && (e.edits || []).some(x => "old" in x) ? `<button class="btn small" data-case-undo="${i}" data-tip="trouble.case-undo" data-quiet>Put the file back</button>` : "";
    } else if (e.kind === "deploy") {
      text = e.ok && e.back ? "Put an earlier version of the robot code back." : e.ok ? `Deployed the robot code${(e.changed || []).length ? `, with new ${esc(e.changed.join(", "))}` : ""}.` : `${e.back ? "Putting an earlier version back" : "A deploy"} failed. ${esc(dot(e.said))}`;
      if (!e.ok) { mark = "\u2715"; tone = "bad"; }
    } else if (e.kind === "netcheck") {
      // Decision 687: a failure that says nothing newer than the fix is no mark against it.
      const then = Math.min(e.before_fix || 0, e.fails || 0);
      text = `Checked the networks: ${e.fails ? `${plural(e.fails, "check")} failed${e.found ? ` (${esc(e.found.join("; "))})` : ""}${
        then && then === e.fails ? ", from before the fix" : then ? `, ${then} of them from before the fix` : ""}` : "nothing failed"}${e.warns ? `, ${plural(e.warns, "warning")}` : ""}.`;
      // Decision 684: the newest one's window, while this page still holds it.
      btn = live && App.netHeld() && caseNow && i === caseNow.entries.map(x => x.kind).lastIndexOf("netcheck")
        ? `<button class="btn small" data-net-all data-tip="net.window" data-quiet>See all it checked</button>` : "";
      if (e.fails > then) { mark = "\u2715"; tone = "bad"; }
    } else if (e.kind === "hand") {
      // Decision 768: the hand test beside a check, and what it found.
      const parts = e.parts || [], what = parts.length > 1 ? "wheels and steering" : parts[0] === "steer" ? "steering" : "wheels";
      text = `Ran the <b>hand test</b> (${what})${e.done ? "" : ", stopped early"}. ${esc(dot(e.said || "Every corner moved alone, and the right way"))}`;
      if (!e.ok) { mark = "\u2715"; tone = "bad"; }
    } else if (e.kind === "wiggle") {
      // Decision 766: the Wiggle test walked to its end on the robot, and what it found.
      text = `Ran the <b>Wiggle test</b>. ${esc(dot(e.said || (e.ok ? "Nothing dropped when a plug moved" : "Something dropped when a plug moved")))}`;
      if (!e.ok) { mark = "\u2715"; tone = "bad"; }
    } else if (e.kind === "ohms") {
      // Decision 767: the meter's readings, and what the Termination check made of them.
      text = `Ran the <b>Termination check</b>. ${esc(dot(e.said || (e.ok ? "About 60 ohms: correctly terminated" : "Not the 60 ohms of two terminators")))}`;
      if (!e.ok) { mark = "\u2715"; tone = "bad"; }
    } else if (e.kind === "faults") text = `Cleared the sticky faults. ${esc(dot(e.said))}`;
    else if (e.kind === "close") {
      const fixed = e.result === "fixed";
      mark = fixed ? "\u2713" : "\u00b7"; tone = fixed ? "ok" : "";
      text = `<b>Closed: ${fixed ? "fixed" : "not fixed"}.</b>${e.text ? ` ${esc(dot(e.text))}` : ""}`;
    }
    return `<li class="ts-log-row${tone ? " " + tone : ""}"><time>${esc(clock(e.t))}</time><span class="ts-g" aria-hidden="true">${mark}</span>
      <div class="ts-log-what"><span>${text}</span>${btn ? `<span class="row">${btn}</span>` : ""}</div></li>`;
  }
  function logHtml(c, live) {
    let day = "";
    return c.entries.map((e, i) => {
      const d = dayOf(e.t), head = d !== day ? `<li class="ts-log-day">${esc(d)}</li>` : "";
      day = d;
      return head + logLine(e, i, live);
    }).join("");
  }
  const logEnd = () => { const log = $("#ts-log", root); if (log) log.scrollTop = log.scrollHeight; };
  function wireLog(el, c) {
    $$("[data-case-run]", el).forEach(b => b.onclick = () => openRun(b.dataset.caseRun));
    $$("[data-case-back]", el).forEach(b => b.onclick = () => putGainsBack(c.entries[+b.dataset.caseBack]));
    $$("[data-case-undo]", el).forEach(b => b.onclick = () => putFileBack(c.entries[+b.dataset.caseUndo]));
    $$("[data-net-all]", el).forEach(b => b.onclick = () => App.netWindow());
  }
  function paintCase(fresh) {
    const sum = $("#ts-case-sum", root), log = $("#ts-log", root), foot = $("#ts-case-foot", root), n = $("#ts-case-n", root);
    if (!log) return;
    const c = caseNow;
    if (!c) {
      sum.textContent = "No record is being kept here. Pick the robot's code at the top, then open the problem again.";
      log.innerHTML = "";
      foot.innerHTML = "";
      foot.dataset.state = "";
      if (n) n.textContent = "";
      return;
    }
    const live = c.status === "open";
    sum.textContent = `Case opened ${stamp(c.opened)} \u00b7 ${countsWords(c.counts)}`;
    if (n) n.textContent = String(c.entries.length);
    log.innerHTML = logHtml(c, live);
    wireLog(log, c);
    const state = live ? "open" : "closed";
    if (fresh || foot.dataset.state !== state) {
      foot.dataset.state = state;
      foot.innerHTML = live ? `<div class="ts-note-row"><input type="text" id="ts-note" maxlength="600" placeholder="What did you try, swap or see?" aria-label="A note for the record" data-tip="trouble.case-note">
            <button class="btn small" id="ts-note-add" data-tip="trouble.case-note" data-quiet>Add note</button></div>
          <div class="row"><button class="btn small" id="ts-fixed" data-tip="trouble.case-fixed" data-quiet>It's fixed: close the case</button>
            <button class="btn small" id="ts-stop" data-tip="trouble.case-stop" data-quiet>Not fixed: stop here</button></div>`
        : `<p class="small"><b>Closed: ${c.result === "fixed" ? "fixed" : "not fixed"}</b>, ${esc(stamp(c.touched))}. It is in History.</p>
          <div class="row"><button class="btn small" id="ts-again" data-tip="trouble.case-again" data-quiet>It came back: open it again</button></div>`;
      const note = $("#ts-note", foot);
      if (note) {
        note.value = noteDraft;
        note.oninput = () => { noteDraft = note.value; };
        const addNote = async () => {
          const text = note.value.trim();
          if (!text) { note.focus(); return; }
          const r = await caseSend({ action: "note", text });
          if (r && r.ok) { noteDraft = ""; note.value = ""; }
        };
        note.onkeydown = ev => { if (ev.key === "Enter") { ev.preventDefault(); addNote(); } };
        $("#ts-note-add", foot).onclick = addNote;
        const close = result => async () => {
          const r = await caseSend({ action: "close", result, text: note.value.trim() });
          if (r && r.ok) noteDraft = "";
        };
        $("#ts-fixed", foot).onclick = close("fixed");
        $("#ts-stop", foot).onclick = close("not_fixed");
      }
      const again = $("#ts-again", foot);
      if (again) again.onclick = async () => {
        const r = await App.api("/api/trouble/case", { action: "reopen", id: c.id });
        if (r && r.ok && r.case) { caseNow = r.case; paintCase(true); } else App.toast((r && r.error) || "Couldn't open it again.", 6000);
      };
    }
    logEnd();
  }
  // What a person did goes to the case. A case nobody touched for an hour stopped collecting: it is
  // picked up again first, once.
  async function caseSend(body, quiet) {
    if (!caseNow || caseNow.status !== "open" || !current) return null;
    const id = current.id;
    // Decision 715: what a person did names the problem their page shows. With another problem's case the
    // open one (a second window, or a problem that opened late), the server refuses it as it does with no
    // case open: this problem's case is opened again just below and it is sent again.
    body = { ...body, symptom: id };
    let r = await App.api("/api/trouble/case", body).catch(() => null);
    if (r && r.code === "NO_CASE") {
      const o = await App.api("/api/trouble/case", { action: "open", symptom: id }).catch(() => null);
      if (o && o.case) r = await App.api("/api/trouble/case", body).catch(() => null);
    }
    if (r && r.ok && r.case && current && current.id === id) {
      caseNow = r.case;
      if (!quiet) paintCase();
    }
    return r;
  }
  async function refreshCase() {
    if (!caseNow || !current) return;
    const r = await App.api("/api/trouble/case?id=" + encodeURIComponent(caseNow.id)).catch(() => null);
    if (r && r.ok && r.case && caseNow && r.case.id === caseNow.id) { caseNow = r.case; paintCase(); }
  }
  function leaveCase() {
    if (caseNow) App.api("/api/trouble/case", { action: "leave" }).catch(() => {});
    caseNow = null;
    noteDraft = "";
    sideFor = "";
  }
  async function putGainsBack(e) {
    const values = {};
    for (const x of (e && e.changes) || []) if (typeof x.old === "number") values[x.key] = x.old;
    if (!Object.keys(values).length) return;
    const r = await App.api("/api/gains", { values, reason: "Troubleshoot: put back from the case" });  // needs-library: [data-case-back]
    App.toast(r && r.ok ? "Sent: the robot runs the earlier gains again." : (r && (r.error || r.status)) || "The robot didn't take them.", 6000);
    refreshCase();
  }
  async function putFileBack(e) {
    const edits = ((e && e.edits) || []).filter(x => "old" in x).map(x => ({ file: x.file, path: x.path, value: x.old }));
    if (!edits.length) return;
    await App.previewAndSave({ kind: "edits", edits }, "Put the file back");
    refreshCase();
  }
  function showSide(k) {
    sideTab = k;
    if (k !== "pic") sideKeep = k;
    $$("[data-side]", root).forEach(b => { const on = b.dataset.side === k; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
    $$("[data-ts-pane]", root).forEach(p => { p.hidden = p.dataset.tsPane !== k; });
    if (k === "case") logEnd(); else sidePaint();
  }

  // ---------------------------------------------------------------- History (decision 464)
  // Every case of this robot, newest first, and the one picked with everything tried in it, in order.
  let hist = null, histCase = null;
  async function loadHist() {
    const r = await App.api("/api/trouble/cases").catch(() => null);
    hist = r && r.ok ? r : { cases: [], kept: false };
    if (histCase && !hist.cases.some(x => x.id === histCase.id)) histCase = null;
    if (homeView === "history" && !current) paintList();
  }
  async function openHist(id) {
    const r = await App.api("/api/trouble/case?id=" + encodeURIComponent(id)).catch(() => null);
    histCase = r && r.ok ? r.case : null;
    if (!histCase) App.toast((r && r.error) || "Couldn't open that case.", 6000);
    if (homeView === "history" && !current) paintList();
  }
  async function histGo() {
    const c = histCase;
    if (!c) return;
    const r = await App.api("/api/trouble/case", { action: "reopen", id: c.id });
    if (!r || !r.ok) { App.toast((r && r.error) || "Couldn't open it again.", 6000); return; }
    open(c.symptom);
  }
  const RESULT_CHIP = { Fixed: "good", "Not fixed": "warn", Open: "info" };
  function histHtml() {
    if (!hist) return `<div class="panel"><p class="hint">Reading the history.</p></div>`;
    if (!hist.cases.length) {
      return `<div class="panel"><p class="hint wide">${hist.kept ? "No problem has been worked on this robot yet. Open one from Start here: every answer, test run, change and note is kept, and listed here afterwards."
        : "No record is being kept here. Pick the robot's code at the top first."}</p></div>`;
    }
    const c = histCase;
    return `<section class="panel ts-hist-list" aria-label="Cases, newest first"><ul>${hist.cases.map(x => `<li><button class="ts-hist-item${c && c.id === x.id ? " on" : ""}" data-hist="${esc(x.id)}" aria-pressed="${!!(c && c.id === x.id)}" data-tip="trouble.hist-open" data-quiet>
          <span class="ts-hist-top"><b>${esc(x.title || x.symptom)}</b><span class="chip ${RESULT_CHIP[x.result_word] || ""}">${esc(x.result_word)}</span></span>
          <span class="small muted">${esc(stamp(x.opened))}${x.cause ? ` \u00b7 Cause: ${esc(x.cause)}` : ""} \u00b7 ${countsWords(x.counts)}</span></button></li>`).join("")}</ul></section>
      <section class="panel ts-hist-case" aria-label="The case picked">${c ? `<div class="row spread"><h3>${esc(c.title || c.symptom)}</h3>
            <button class="btn small primary" id="ts-hist-go" data-tip="trouble.hist-go" data-quiet>${c.status === "open" ? "Carry on with it" : "It came back: open it again"}</button></div>
          <p class="small muted">${esc(stamp(c.opened))} to ${esc(stamp(c.touched))} \u00b7 ${esc(c.result_word)} \u00b7 ${countsWords(c.counts)}</p>
          <ol class="ts-log" tabindex="0" aria-label="What was tried, oldest first">${logHtml(c, false)}</ol>`
        : `<p class="hint">Pick a case to see what was tried, in order.</p>`}</section>`;
  }

  // Which tuner each test lives in. A "run" action opens that tuner; it never starts a test by itself.
  const TEST_LOOP = { steer_step: "steer", drive_step: "drive", drive_ff: "ff", slip: "slip", spin: "spin", straight: "straight" };
  const LOOP_NAME = { steer: "Steering", drive: "Drive speed", ff: "Feedforward", slip: "Slip current", spin: "Spin", straight: "Straight line" };
  const loopOf = a => TEST_LOOP[a.test] || (a.loop === "chassis" ? "spin" : a.loop) || "spin";

  // A check the tool answers in another tab: which tab, by its name on the bar.
  const TAB_NAME = { live: "Live", motors: "Motors", calibrate: "Calibrate", wiring: "Wiring", controllers: "Joysticks", runs: "Runs", bringup: "Design check", systems: "Systems", match: "Checklist" };
  function actionButton(a) {
    if (!a) return "";
    let label = { guide: "Open that Guide step", troubleshoot: "Open that problem", config: "Preview the file change",
      netcheck: "Check the networks", deploy: "Open Deploy" }[a.type] || "Do this";
    // Another problem is opened by its name too (decision 698): on the Test step nothing else has named it yet.
    const to = a.type === "troubleshoot" && symptoms.find(s => s.id === a.symptom);
    if (to) label = `Open: ${to.title}`;
    // A named place in a tab goes there by its name (decision 156): "Open Calibrate: Camera lens".
    if (a.type === "config" && !a.path) label = "Open the Config tab";
    if (a.type === "tab") label = a.name ? `Open ${TAB_NAME[a.tab] || a.tab}: ${a.name}` : `Open the ${TAB_NAME[a.tab] || a.tab} tab`;
    if (a.type === "run" || a.type === "tune") {
      const where = a.env && a.env !== "ANY" ? ` (${whereWord(a.env).toLowerCase()})` : "";
      label = a.test === "capture" ? "Open Sensor health in the Guide" : `Open the ${LOOP_NAME[loopOf(a)]} tuner${where}`;
    }
    return `<button class="btn small primary" data-act='${esc(JSON.stringify(a))}' data-tip="trouble.action" data-quiet>${esc(label)}</button>`;
  }
  // Decision 756: a fix that says to deploy has the button that does it. A step that is the deploy ("Deploy the
  // code.", "Redeploy.", "If files changed since the last deploy, deploy them."), or a branch that ends in it
  // ("If it counts down, flip ... and deploy."). Any [data-deploy] opens Deploy's window (deploy.js): it builds
  // first, will not start while the robot is enabled, and asks before it writes. A check whose own button is
  // Open Deploy has it already.
  const DEPLOY_STEP = /^(?:then )?(?:re)?deploy\b|^if [^,]*, (?:.*\band )?(?:re)?deploy\b/i;
  const deployButton = k => (k.action || {}).type !== "deploy" && sentences(k.fix).some(x => DEPLOY_STEP.test(x))
    ? `<button class="btn small" data-deploy data-tip="util.code-deploy" data-quiet>Deploy\u2026</button>` : "";
  // Decision 761: a fix that ends in a deploy was "done" without one, and the same robot was tested again.
  // The robot code picks a new number at every start, and a deploy restarts it. The case keeps that number
  // with each No (a person's or the tool's). Where the fix has a deploy step of its own (not "if you changed
  // it"), and the number now is the one the No was given under, no deploy has reached the robot: the Test
  // again page and the page that says to try the robot say so, with the button that deploys. With no robot
  // connected at either moment, or one without the library, nothing is known and nothing is said. Not in
  // "Code won't deploy": there the deploy is the test.
  const MUST_DEPLOY = /^(?:then )?(?:re)?deploy\b(?!.*\bif\b)/i;
  const mustDeploy = (c, k) => c.id !== "wont_deploy" && sentences(k.fix).some(x => MUST_DEPLOY.test(x));
  const bootNow = () => { const st = App.state || {}; return (st.connected && st.robot && st.robot.boot_id) || 0; };
  // The newest No on this check in the case's record.
  function lastNo(i) {
    const es = (caseNow && caseNow.entries) || [];
    for (let j = es.length - 1; j >= 0; j--) if (es[j].kind === "answer" && es[j].check === i && es[j].a === "no") return es[j];
    return null;
  }
  const sameCode = i => { const e = lastNo(i), b = bootNow(); return !!(e && e.boot && b && e.boot === b); };
  // The note, on the page whenever it could come true, and hidden until it does: the robot's state turns it
  // on and off without redrawing the page (a note being typed beside it stays).
  function sameHtml(c, k, i, then) {
    const e = mustDeploy(c, k) && lastNo(i);
    if (!e || !e.boot) return "";
    return `<div class="ts-note warn" id="ts-same" data-same="${i}" data-tip="trouble.same-code" data-quiet${sameCode(i) ? "" : " hidden"}><span><b>No deploy has reached the robot since ${
      e.by === "tool" ? "the tool found this" : "you answered No here"}.</b> Deploy, ${then}</span><button class="btn small" data-deploy data-tip="util.code-deploy" data-quiet>Deploy\u2026</button></div>`;
  }
  // A check whose drawing shows a status light: what that light's colors mean.
  const lightsButton = k => k.lights ? `<button class="btn small" data-lights='${esc(JSON.stringify(k.lights))}' data-tip="trouble.check-lights" data-quiet>${
    k.lights.length > 1 ? "What their lights mean" : "What its lights mean"}</button>` : "";

  // Decision 764: what the robot's own checks flag while a check is being tested. A flag lasts as long as the
  // fault does: a wheel that runs backwards while it is driven, a module that drops off CAN while its plug is
  // wiggled. The evidence is asked when a page opens, so by the time anyone looked the flag was gone and the
  // page had nothing to say. Each flag the check reads, raised while its Test page is the walk's page (this
  // tab open or not), is kept until the walk leaves that page, and said on it. A suggestion: a person answers.
  let raised = new Map(), raisedKey = null;      // "rule|module" -> the flag's sentence; and the page they belong to
  const raisedPage = () => {
    const kind = current && stepNow ? stepNow[0] : "", at = kind === "test" || kind === "again" ? stepNow[1] : -1;
    return at >= 0 && ((current.checks[at] || {}).auto || {}).monitor ? `${current.id}:${at}:${kind}` : null;
  };
  // "Module frontleft: wheel is turning opposite to its command": the flag's sentence without what may have
  // caused it (the check's Fix step says that). One flag in words, the rest counted: the Live pane lists them.
  const raisedBrief = text => {
    const p = String(text).replace(/\.$/, "").split(": ");
    return p.slice(0, /^(Module |The robot$)/.test(p[0]) ? 2 : 1).join(": ");
  };
  function raisedSaid() {
    const all = [...raised.values()].map(raisedBrief), more = all.length - 1;
    return `${all[0]}${more > 0 ? `, and ${more} more flag${more > 1 ? "s" : ""}` : ""}.`;
  }
  function raisedHtml(c, i, kind) {
    if (!((c.checks[i] || {}).auto || {}).monitor) return "";
    const mine = raisedKey === `${c.id}:${i}:${kind}` && raised.size > 0;
    return `<div class="ts-note warn" id="ts-raised" data-tip="trouble.raised" data-quiet${mine ? "" : " hidden"}><span><b>While this check was open, the robot flagged:</b> <span data-raised-said>${
      mine ? esc(raisedSaid()) : ""}</span> Press No if you agree, even if it is fine again now.</span></div>`;
  }
  // Every reading of the robot (ten a second) is looked at. The page is not redrawn: the note is there,
  // hidden, and its words are written into it.
  function sawFlags(L) {
    const key = raisedPage();
    if (key !== raisedKey) { raisedKey = key; raised = new Map(); }
    if (!key || !L || !L.connected) return;
    const rules = current.checks[stepNow[1]].auto.monitor;
    let fresh = false;
    for (const f of L.flags || []) {
      const id = `${f.rule}|${f.module || ""}`;
      if (rules.includes(f.rule) && !raised.has(id)) { raised.set(id, f.text || f.rule); fresh = true; }
    }
    const el = fresh && $("#ts-raised", root);
    if (!el) return;
    $("[data-raised-said]", el).textContent = raisedSaid();
    el.hidden = false;
    if (trShown) fold();
  }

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
        const state = a === "no" ? "found" : i === solved ? "fine" : i === at ? "now" : a === "yes" ? "fine" : "ahead";
        const glyph = { found: "\u2715", now: "\u203a", fine: "\u2713", ahead: "\u00b7" }[state];
        const word = { found: "cause", now: i === goneAsk ? "try the robot" : i === again ? "test again" : "now",
          fine: i === solved ? "fixed it" : fixedSet.has(i) || i === goneAsk ? "fixed" : overs.has(i) ? "your call" : k.auto_answer === "yes" || k.suggest === "yes" ? "fine, checked" : "fine",
          ahead: skips[i] === 2 ? "couldn't tell" : skips[i] ? "put off" : "" }[state];
        const inner = `<span class="ts-g" aria-hidden="true">${glyph}</span><span class="ts-s">${esc(k.short || k.q)}</span><span class="ts-w">${word}</span>`;
        return `<li class="ts-step" data-state="${state}"${i === at ? ' aria-current="step"' : ""}>${a ? `<button data-reopen="${i}" data-tip="trouble.reopen" data-quiet>${inner}</button>` : `<span>${inner}</span>`}</li>`;
      }).join("")}</ol></li>`).join("")}</ol>`;
  }
  // What the tool already knows about this check, in words; color carries only the result.
  // Decision 505: what sent the person here, over anything else known about the check.
  // Decision 692: once this check's fix is marked done, those logs are from before it, and are said to be.
  const evidenceHtml = (k, i) => (k.from_log && k.auto_answer !== "no" ? (k.from_log_before
    ? `<div class="ts-note" data-tip="trouble.from-log-before" data-quiet><b>Before the fix, the logs pointed here:</b><span>${esc(k.from_log)}</span></div>`
    : `<div class="ts-note warn" data-tip="trouble.from-log" data-quiet><b>The logs point here:</b><span>${esc(k.from_log)}</span></div>`) : "") + knownHtml(k, i);
  // A suggestion that shows its own words, and whose they are (decisions 479, 480 and 512).
  const WHO_SAYS = { live: "The robot says, right now:", code: "The robot's code, read just now:", sticks: "The last joystick checks:",
    deploy: "The last deploy from this page:", wiggle: "The Wiggle test just found:",
    ohms: "The Termination check just found:", hand: "The hand test just found:" };
  // Decision 674: those lines take the picture's place beside the question, where they have room: in the card
  // they pushed the end of the question's own words out of sight on a laptop. A check with a picture, or
  // with no lines to show (one sentence says so), keeps them in the card.
  const codeBeside = k => !!(k && k.code && (k.code.rows || []).length && !k.handtest && !k.figure && !k.diagram);
  // Decision 513: the lines of this robot's code the question asks about. Shown, never judged.
  function codeHtml(k) {
    const c = k.code;
    if (!c) return "";
    // A list to scan (the button bindings) goes one to a line, under the name of the file it is in.
    const rows = c.brief
      ? c.rows.map((r, n) => `${n && c.rows[n - 1].file === r.file ? "" : `<span class="small muted">${esc(r.file)}</span>`}<div class="ts-code-1"><span class="small muted">line ${r.line}</span><code>${esc(r.code)}</code></div>`).join("")
      : c.rows.map(r => `<div><span class="small muted">${esc(r.file)}, line ${r.line}${r.inside ? `, in ${esc(r.inside)}()` : ""}</span><code>${esc(r.code)}</code></div>`).join("");
    return `<div class="ts-note ts-code" data-tip="trouble.code" data-quiet><b>In this robot's code:</b>${rows}${c.more ? `<span class="small muted">and ${c.more} more</span>` : ""}${c.said ? `<span>${esc(c.said)}</span>` : ""}</div>`;
  }
  // Decision 565: what the newest log's auto ran, step by step. Shown, never judged.
  let autoSteps = null;
  const secs = s => s < 0.05 ? "an instant" : `${s.toFixed(1)} s`;
  function stepsHtml(r) {
    if (!r) return `<b>The newest auto in the logs:</b><span class="small muted" role="status">Reading\u2026</span>`;
    if (!r.ok) return `<b>The newest auto in the logs:</b><span>${esc(r.error)}</span>`;
    const rows = r.steps.map(s => `<tr><td style="padding-left:${8 + 14 * s.level}px">${esc(s.name)}</td><td class="num">${s.t.toFixed(1)} s</td><td class="num">${secs(s.s)}</td><td>${esc(s.note || "")}</td></tr>`).join("");
    return `<b>${esc(r.auto)}, ${esc(r.label)}:</b>${rows
      ? `<table class="t ts-ran"><thead><tr><th>Step</th><th class="num">Began</th><th class="num">Ran</th><th></th></tr></thead><tbody>${rows}</tbody></table>${r.more ? `<span class="small muted">and ${r.more} more</span>` : ""}${r.steps.some(s => s.name === "InstantCommand") ? `<span>InstantCommand is a step with nothing to wait for. PathPlanner puts an empty one in for a name the code hasn't registered.</span>` : ""}`
      : `<span>The log has only the auto's name. Deploy the newest Sloth Tune library, then run the auto again.</span>`}`;
  }
  // Decision 567: how far from its planned end each path stopped, by the robot's own position.
  function endsHtml(r) {
    if (!r || !r.ok || !r.steps.length) return stepsHtml(r);
    const rows = r.steps.filter(s => s.off_in != null).map(s => `<tr><td>${esc(s.name)}</td><td class="num">${s.off_in.toFixed(1)} in</td><td class="num">${s.off_deg.toFixed(0)}\u00b0</td><td class="${s.far ? "warn-t" : "ok-t"}">${s.far ? "off its end" : "near its end"}</td></tr>`).join("");
    const e = r.ends;
    return `<b>${esc(r.auto)}, ${esc(r.label)}${r.alliance ? `, ${esc(r.alliance)}` : ""}:</b>${e
      ? `<table class="t ts-ran"><thead><tr><th>Path</th><th class="num">Off by</th><th class="num">Turned</th><th></th></tr></thead><tbody>${rows}</tbody></table><span>${e.far
        ? "The robot knew it was off, so it didn't follow the path."
        : "By its own position it got there. If it stood somewhere else, it was lost: set down wrong, or its wheels or gyro misled it."}</span>`
      : `<span>${r.edited ? "Its path files were saved after this log, so they may not be the paths it drove. Run the auto again to compare." : "No path in it ran to its end with its file in this project, so there is nothing to compare."}</span>`}`;
  }
  const LOG_HTML = { steps: stepsHtml, ends: endsHtml };
  async function loadSteps() {
    if (!$("#ts-steps", root)) return;
    if (!autoSteps) {
      try { autoSteps = await App.api("/api/postmatch/steps"); } catch (e) { autoSteps = { ok: false, error: String(e.message || e) }; }
    }
    const box = $("#ts-steps", root);
    if (box) { box.innerHTML = LOG_HTML[box.dataset.log](autoSteps); fold(); }
  }
  // Decision 679: how old the network check's last run is, in words short enough for a line: "40 min", "3 h".
  const agoShort = s => s < 5400 ? `${Math.max(1, Math.round(s / 60))} min` : `${Math.round(s / 3600)} h`;
  function knownHtml(k, i) {
    const fixing = answers[i] === "no";
    // Decision 690: found after this check's fix, in a line that was not there before it: said, so a person
    // knows it is the robot now and not the log of an hour ago.
    if (k.auto_answer === "no") return `<div class="ts-note bad" data-tip="trouble.found" data-quiet><b>${k.since_fix ? "Since the fix, the tool found: not fine." : "The tool found: not fine."}</b>${(k.evidence || []).map(x => `<span>${esc(x)}</span>`).join("")}${findingFixesHtml(k, i)}</div>`;
    // Decisions 682 and 683: what the logs (the Driver Station's, the robot's own) showed on an earlier day. Not
    // "press No if you agree": nobody can agree with a robot of three weeks ago. The age leads, and the line's
    // own "(22 days ago)" goes; lines of different ages keep theirs under "On earlier days".
    if (k.suggest === "no" && k.suggest_old) {
      const tail = ` (${k.suggest_old})`, said = (k.evidence || []).map(x => x.endsWith(tail) ? x.slice(0, -tail.length) : x);
      return `<div class="ts-note warn" data-tip="trouble.found-then" data-quiet><b>${esc(k.suggest_old[0].toUpperCase() + k.suggest_old.slice(1))}, the logs showed this${fixing ? ":" : ". Is it still so?"}</b><span>${esc(said.join("; "))}</span></div>`;
    }
    // Decisions 466 and 468: a warning from the network check, or a run made for this case, suggests
    // the answer and shows why. A suggestion: the person still presses Yes or No.
    if (k.suggest === "no") return `<div class="ts-note warn" data-tip="trouble.found" data-quiet><b>${k.suggest_by === "run" ? "The run just made for this found:" : WHO_SAYS[k.suggest_by] || "The network check has a warning here:"}</b><span>${esc((k.evidence || []).join("; "))}</span>${fixing ? "" : "<span>Press No if you agree.</span>"}</div>`;
    // Decision 680: on the Fix step the answer is given. Only what was found is shown there: no hint to
    // connect, no offer of the network check, no "looks fine".
    if (fixing) return "";
    // Decisions 770 and 771: these four tools' results can be from before a fix made in another problem: which one is said.
    const theFix = k.before_for ? `the fix for \u201c${esc(k.before_for)}\u201d` : "the fix";
    // Decision 693: the joystick checks saved before this check's fix measured the sticks as they were then.
    if (k.sticks_before) return `<div class="ts-note" data-tip="trouble.sticks-before" data-quiet><b>The last joystick check was made before ${theFix}.</b><span>Before the fix: ${esc(k.sticks_before)}.</span><span>Run it again: press Open the Joysticks tab.</span></div>`;
    // Decision 766: the Wiggle test that was walked before this check's fix found the plug as it was then.
    if (k.wiggle_before) return `<div class="ts-note" data-tip="trouble.wiggle-before" data-quiet><b>The last Wiggle test was made before ${theFix}.</b><span>Before the fix: ${esc(k.wiggle_before)}.</span><span>Run it again: press Open Wiring: Wiggle test.</span></div>`;
    // Decision 767: and the Termination check's verdict on readings taken before the fix.
    if (k.ohms_before) return `<div class="ts-note" data-tip="trouble.ohms-before" data-quiet><b>The last Termination check was made before ${theFix}.</b><span>Before the fix: ${esc(k.ohms_before)}.</span><span>Measure again: press Open Wiring: Termination check.</span></div>`;
    // Decision 768: and the hand test that was run before this check's fix.
    if (k.hand_before) return `<div class="ts-note" data-tip="trouble.hand-before" data-quiet><b>The last hand test was made before ${theFix}.</b><span>Before the fix: ${esc(k.hand_before)}.</span><span>Run it again, on the drawing of the robot.</span></div>`;
    // Decisions 479 and 480: what the robot itself says right now (E-stopped or not; the battery at rest), with the reading.
    if (k.suggest === "yes" && WHO_SAYS[k.suggest_by]) return `<div class="ts-note ok" data-tip="trouble.found" data-quiet><b>${WHO_SAYS[k.suggest_by]}</b><span>${esc((k.evidence || []).join("; "))}</span><span>Press Yes if you agree.</span></div>`;
    if (k.suggest === "yes") return `<div class="ts-note ok" data-tip="trouble.found" data-quiet><b>${k.suggest_by === "net" ? "The network check found this fine." : k.suggest_by === "run" ? "The run just made for this found nothing wrong." : "The robot's files look fine here."}</b><span>Press Yes if you agree.</span></div>`;
    // Decision 601: the files had nothing for this check to read, which is not the same as fine.
    if (k.not_judged) return `<div class="ts-note" data-tip="trouble.found" data-quiet><span>Sloth Tune can't answer this one from the files: ${esc(k.not_judged)}</span></div>`;
    const auto = k.auto || {};
    // Decision 677: a check the network check looks at, while that check has not run. It runs with no robot
    // connected: "connect to the robot" was the wrong thing to say to someone whose robot won't connect.
    // One line, as the hint it replaces was. A check with its own button for it is told to press that; one
    // without gets the button in the line.
    const netGo = (k.action || {}).type === "netcheck";
    // Decision 687: after a fix, what the logs and the network check said before it is no evidence against it.
    // Said as what it is, so a drop from before the fix is not read as "the tool still finds it".
    if (k.net_before) return `<div class="ts-note" data-tip="trouble.net-before" data-quiet><b>${k.net_before_ran ? "The logs show nothing new since the fix." : "The network check has not run since the fix."}</b><span>Before the fix: ${esc(k.net_before.join("; "))}.</span>${
      k.net_before_ran ? "" : netGo ? "<span>Press Check the networks.</span>" : `<span class="ts-first"><button class="btn small" data-act='{"type":"netcheck"}' data-tip="net.check" data-quiet>Check the networks</button></span>`}</div>`;
    // Decision 694: a check the robot answers, with no robot connected, had a box here saying to connect. The
    // "Answer from" row above it says so now ("The robot, once connected"): the box pushed the check's own
    // button and the robot-moves callout out of a laptop's window. What the network check can say comes next.
    // Decision 679: or it ran too long before this walk to answer for the robot as it is now.
    const netOld = current && current.net_ago ? agoShort(current.net_ago) : "";
    if (k.net === "unrun") return `<div class="ts-note" data-tip="trouble.net-first" data-quiet><span class="ts-first">The network check ${netOld ? `last ran ${netOld} ago` : "has not run yet"}${
      netGo ? ": press Check the networks." : `. <button class="btn small" data-act='{"type":"netcheck"}' data-tip="net.check" data-quiet>Check the networks</button>`}</span></div>`;
    // It ran, and had nothing to read for this check (no Driver Station log, say): said, so a person who
    // pressed the button is not left wondering whether it looked.
    // Decision 685: it looked, and the session was too short or too quiet to say: why, in its own words.
    if (k.net === "quiet" && k.net_thin) return `<div class="ts-note" data-tip="trouble.net-thin" data-quiet><span><b>The network check can't say yet.</b> ${esc(k.net_thin.join("; "))}.</span></div>`;
    if (k.net === "quiet" && !auto.monitor && !auto.live) return `<div class="ts-note" data-tip="trouble.net-first" data-quiet><span>The network check ran and had nothing to say on this one: answer it by looking.</span></div>`;
    return "";
  }
  // Decision 394: what the test this check asks for said the last time it ran. Never an answer by itself.
  function lastRunHtml(k) {
    const r = k.last_run;
    if (r === undefined) return "";
    if (!r) return "";     // decision 694: said beside the button that opens the test (noRunHtml)
    return `<div class="ts-note" data-tip="trouble.last-run" data-quiet><b>Last run, ${esc(r.ago)} (${esc(whereWord(r.env).toLowerCase())})</b>
      <span>${esc(r.summary)}${r.missed.length ? ` It found: ${esc(r.missed.join("; "))}.` : ""}</span>
      ${(r.seen || []).map(s => `<span><span class="pm-trend t-${esc(s.word)}">${esc(s.label)}</span> ${esc(s.title)}. ${esc(s.text)}</span>`).join("")}
      ${r.doubts.length ? `<span class="warn-t">${esc(r.doubts.join(" "))} Run it again.</span>` : ""}
      <div class="row"><button class="btn small" data-last-run="${esc(r.file)}" data-tip="trouble.last-run" data-quiet>Open that run</button></div></div>`;
  }
  // Decision 694: no run of the test a check asks for yet. Beside the button that opens the test: in a box
  // of its own it pushed that button, and the robot-moves callout under it, out of a laptop's window.
  function noRunHtml(k) {
    const env = (k.action || {}).env;
    return k.last_run === null ? `<span class="small muted" data-tip="trouble.last-run" data-quiet>No saved run ${env === "FIELD" ? "on the floor " : env === "BLOCKS" ? "on blocks " : ""}yet.</span>` : "";
  }
  // Decision 467: what the tool can change for this cause, each through the usual preview. A config
  // finding's own fix sits with the finding, where it is in view at the small window; a true/false
  // setting is flipped, where the files have it, under the cause.
  const FLIP_WORD = { drive: "Drive motor inverted", angle: "Steering motor inverted", absolute: "Absolute encoder inverted", gyro: "Gyro inverted" };
  const FLIP_ROW = { drive: "Drive motor", angle: "Steering motor", absolute: "Absolute encoder", gyro: "Gyro" };
  function findingFixesHtml(k, i) {
    return (k.fixes || []).map((f, n) => f.kind === "edit"
      ? `<div class="row ts-fix"><button class="btn small primary" data-fix="${i}:${n}" data-tip="trouble.fix" data-quiet>Preview the fix</button><span class="small">${esc(f.file)}: ${esc(f.path.join("."))} = ${esc(JSON.stringify(f.value))}</span></div>`
      : `<span class="small ts-fix"><b>By hand, in ${esc(f.file)}:</b> ${esc(f.instruction || "")}</span>`).join("");
  }
  // One table: a row a setting, a column a module. A button shows what the files have now.
  function flipsHtml(k, i) {
    const groups = k.flips || [];
    if (!groups.length) return "";
    const names = (groups.find(g => g.what !== "gyro") || groups[0]).rows.map(r => r.name || "");
    const cell = (g, n) => (r, m) => `<td><button class="btn small" data-flip="${i}:${n}:${m}" data-tip="trouble.flip" data-quiet aria-label="${
      esc(`${FLIP_WORD[g.what]}${r.name ? ", " + r.name : ""}: ${r.now ? "yes" : "no"} in the files. Flip it.`)}">${r.now ? "yes" : "no"}</button></td>`;
    return `<div class="ts-fixes"><span><b>Fix it from here.</b> Each button shows what the files have now: press one to flip it.</span>
      <table class="t fit-w ts-flips"><thead><tr><th scope="col">Inverted?</th>${names.map(x => `<th scope="col">${esc(x)}</th>`).join("")}</tr></thead>
        <tbody>${groups.map((g, n) => `<tr class="ts-flip"><th scope="row">${FLIP_ROW[g.what]}</th>${g.rows.map(cell(g, n)).join("")}${
          "<td></td>".repeat(Math.max(0, names.length - g.rows.length))}</tr>`).join("")}</tbody></table></div>`;
  }
  // Decision 648: one step on the page at a time. The strip names the four a check can take, and which is on now.
  const WALK = [["test", "Test"], ["fix", "Fix"], ["again", "Test again"], ["gone", "Problem gone?"]];
  function walkHtml(now) {
    const at = WALK.findIndex(w => w[0] === now);
    return `<ol class="ts-walk" aria-label="The steps of this check" data-tip="trouble.walk" data-quiet>${WALK.map(([k, t], n) =>
      `<li class="${n === at ? "on" : n < at ? "done" : ""}"${n === at ? ' aria-current="step"' : ""}><span class="ts-walk-n" aria-hidden="true">${n < at ? "\u2713" : n + 1}</span>${t}</li>`).join("")}</ol>`;
  }
  // A check's words, a sentence at a time. A question stays with its answer ("Files changed? Deploy them."); a
  // full stop inside a number, a file's name or "(...)" ends nothing.
  function sentences(text) {
    const s = String(text || ""), out = [];
    let from = 0;
    for (let i = 0; i < s.length; i++) {
      if (!".!?".includes(s[i])) continue;
      let j = i + 1;
      while (j < s.length && "\"')".includes(s[j])) j++;
      const next = s.slice(j).trimStart();
      if (j < s.length && (!/\s/.test(s[j]) || !/^[A-Z0-9'"(]/.test(next))) continue;
      if (/\b(e\.g|i\.e|vs)\.$/.test(s.slice(from, i + 1))) continue;
      const part = s.slice(from, j).trim();
      if (part) out.push(part);
      from = j;
      i = j - 1;
    }
    const rest = s.slice(from).trim();
    if (rest) out.push(rest);
    return out.reduce((m, p) => { if (m.length && m[m.length - 1].endsWith("?")) m[m.length - 1] += " " + p; else m.push(p); return m; }, []);
  }
  // How to check: what to do first, on a line of its own; what it tells you after it. A check with several
  // things to do (how_do, set in diagnose.py) numbers them like a fix: what a step shows stays under it.
  const howHtmlOf = k => {
    const p = sentences(k.how), d = k.how_do;
    const line = (x, more) => `<span${more ? ' class="ts-look-more"' : ""}>${Learn.link(x, 2)}</span>`;
    if (!d || d.length !== p.length) return `<div class="ts-look"><b>How to check:</b>${p.map(line).join("")}</div>`;
    const steps = [];
    p.forEach((x, n) => { if (d[n] || !steps.length) steps.push([x]); else steps[steps.length - 1].push(x); });
    return `<div class="ts-look"><b>How to check, one step at a time:</b><ol class="ts-do ts-look-do">${steps.map(s => `<li>${s.map(line).join("")}</li>`).join("")}</ol></div>`;
  };
  // The fix, a step a line when it has more than one.
  const fixHtmlOf = k => { const p = sentences(k.fix); return p.length > 1 ? `<ol class="ts-do">${p.map(x => `<li>${esc(x)}</li>`).join("")}</ol>` : `<span>${esc(k.fix)}</span>`; };
  // Decision 737: a question asks one thing. What counts as yes, and when the check does not apply, were in
  // the same heading; diagnose.ask splits them and they are printed under it, each on its own line. The
  // words are the question's own: the Fix step, the list and the record still show it whole.
  const askHtml = k => (k.ask ? `<div class="ts-means" id="ts-means">${k.ask.yes ? `<p><b>Yes means:</b> ${esc(k.ask.yes)}</p>` : ""}${
    k.ask.aside ? `<p class="small muted">${esc(k.ask.aside)}</p>` : ""}</div>` : "");
  function nodeHtml(c, i) {
    const k = c.checks[i], a = answers[i];
    const moves = k.where === "BLOCKS" || k.where === "FIELD";
    const au = k.auto || {}, from = [(au.lint || k.code) && "files", (au.monitor || au.live) && "robot", au.net && "network"].filter(Boolean);
    const retest = again === i, fixing = a === "no";
    // Decision 694: in the card's foot with the answer buttons, which never scroll: at the end of the text it
    // was the first thing a long check pushed out of a laptop's window.
    const safety = moves && !fixing ? `<div class="callout safety"><b>The robot moves here.</b> ${k.where === "BLOCKS" ? "Wheels off the floor on blocks" : "Clear floor, bumpers on"}, deadman held, hands clear. Enter disables; the space bar is the emergency stop.</div>` : "";
    // On the Fix step only what was found is shown: not a hint to connect, or a "looks fine".
    const told = k.auto_answer === "no" || k.suggest === "no" || !!k.from_log;
    // A cause the tool itself finds: it checks again after the fix, and only "not the cause here" passes it.
    const found = k.auto_answer === "no";
    const code = codeBeside(k) ? `<p class="ts-code-at">The lines it asks about are under <b>This robot's code</b>, beside this question.</p>` : codeHtml(k);
    const look = `${howHtmlOf(k)}${code}${au.log ? `<div class="ts-note" id="ts-steps" data-log="${au.log}" ${au.log === "ends" ? 'data-tip="trouble.ends"' : 'data-tip="trouble.steps"'} data-quiet>${LOG_HTML[au.log](autoSteps)}</div>` : ""}`;
    const row = more => k.action || lightsButton(k) ? `<div class="row">${actionButton(k.action)}${lightsButton(k)}${more}</div>` : "";
    const go = row("");
    // Decision 680: where "I did the fix" runs the network check again (678), the Fix step has no second
    // button for it: one fix, then one press.
    const netAgain = k.net === "said";
    // Decision 756: the Fix step's row also holds Deploy, when the fix says to deploy.
    const dep = deployButton(k);
    const goFix = netAgain && (k.action || {}).type === "netcheck" ? (lightsButton(k) || dep ? `<div class="row">${lightsButton(k)}${dep}</div>` : "")
      : dep ? row(dep) || `<div class="row">${dep}</div>` : go;
    // Decision 712: while the fix is checked again, the button that was pressed says so, and both wait.
    const busy = fixing && !!redoing && redoing.id === c.id && redoing.i === i;
    const redoSays = busy ? (netAgain ? ["Checking the networks\u2026", "About 15 seconds."] : ["Checking again\u2026", "One moment."])
      : ["I did the fix", netAgain ? "The network check runs again." : found ? "The tool checks it again." : "Test it again."];
    // The text scrolls; the buttons under it stay in view (as the record's note box does beside it).
    // Decision 695: on the Fix step the cause, and a fix of one sentence, run on from their leads: a line each
    // of their own put the table of settings to flip, and the button under it, out of a laptop's window.
    return `<div class="ts-node-body">${walkHtml(fixing ? "fix" : retest ? "again" : "test")}
      <div class="ts-kicker">Check ${i + 1} of ${c.checks.length} · <span class="chip" data-tip="trouble.where" data-quiet>${esc(k.off ? "Robot off" : whereWord(k.where))}</span>${skips[i] && !fixing ? " · you put this one off" : ""}${fixing && found && answers.slice(0, i).some(x => !x) ? " · the tool found this one, so it comes first" : ""}</div>
      ${fixing ? `<h2 class="ts-q" id="ts-q" tabindex="-1">This is the likely cause. Fix it.</h2><p class="small muted ts-asked">The check: ${esc(k.q)}</p>`
        : `<h2 class="ts-q" id="ts-q" tabindex="-1">${esc(k.ask ? k.ask.q : k.q)}</h2>${askHtml(k)}`}
      ${retest && !fixing ? `<div class="ts-note" data-tip="trouble.retest" data-quiet data-same-not${mustDeploy(c, k) && sameCode(i) ? " hidden" : ""}><span><b>Something changed, so test it again.</b> Only what you find now counts.</span></div>${
        sameHtml(c, k, i, "then test again.")}` : ""}
      ${retest && fixing && tries[i] ? `<div class="ts-note warn"><span><b>${found ? "Checked again, and the tool still finds it." : "Tested again, and it is still not fine."}</b> Go through the fix once more, slowly. The same again? Ask a mentor to look with you before changing anything else.</span></div>` : ""}
      ${fixing || !from.length ? "" : `<div class="ts-from" data-tip="trouble.src" data-quiet><span class="small muted">Answer from:</span> ${[...from, "you"].map(x => srcChip(x, x === "robot" && !App.connected() && "The robot, once connected")).join('<span class="small muted">or</span>')}</div>`}
      ${fixing && !told ? "" : evidenceHtml(k, i)}${fixing ? "" : raisedHtml(c, i, retest ? "again" : "test")}${fixing && !k.last_run ? "" : lastRunHtml(k)}
      ${fixing ? "" : `${look}${row(noRunHtml(k))}`}
      ${fixing ? `<div class="ts-note${found ? "" : " bad"}"><span><b>Cause:</b> ${esc(k.if_no)}</span></div>
          <div class="ts-fixit">${sentences(k.fix).length > 1 ? `<b class="ts-fixhead">How to fix it, one step at a time:</b>${fixHtmlOf(k)}` : `<span><b>How to fix it:</b> ${esc(k.fix)}</span>`}</div>
          ${flipsHtml(k, i)}${goFix}` : ""}</div>
      <div class="ts-node-foot"><div class="ts-more" aria-hidden="true">More below</div>${safety}${fixing ? `<div class="ts-answer"><button class="btn" data-redo="${i}" data-tip="trouble.redo" data-quiet${busy ? ' disabled aria-busy="true"' : ""}><span class="ts-a-t">${redoSays[0]}</span><span class="ts-a-d">${redoSays[1]}</span></button>
            ${found ? `<button class="btn" data-over="${i}" data-tip="trouble.over" data-quiet${busy ? " disabled" : ""}><span class="ts-a-t">Not the cause here: go on</span><span class="ts-a-d">Your call. Next check.</span></button>`
              : `<button class="btn" data-reopen="${i}" data-tip="trouble.unno" data-quiet${busy ? " disabled" : ""}><span class="ts-a-t">It wasn't this</span><span class="ts-a-d">Go back to the check.</span></button>`}</div>`
        : `<p class="ts-ask" id="ts-ask">What did you find?</p>
           <div class="ts-answer"><button class="btn" data-yes="${i}" aria-describedby="ts-q${k.ask ? " ts-means" : ""}" data-tip="trouble.yes" data-quiet><span class="ts-a-t">Yes <kbd>Y</kbd></span><span class="ts-a-d">${retest ? "It is fine now. Try the robot." : "That part is fine. Next check."}</span></button>
           <button class="btn" data-no="${i}" aria-describedby="ts-q${k.ask ? " ts-means" : ""}" data-tip="trouble.no" data-quiet><span class="ts-a-t">No <kbd>N</kbd></span><span class="ts-a-d">${retest ? "Still not fine. Back to the fix." : "Not fine. Show me the fix."}</span></button></div>
           ${retest || skips[i] === 2 ? "" : `<div class="row"><button class="btn small" data-skip="${i}" data-tip="trouble.skip" data-quiet>${skips[i] ? "I still can't tell" : "I can't tell: come back to it"}</button></div>`}`}</div>`;
  }
  // The problems in the same group as this one: the nearest other guesses for what a person sees.
  // Decision 696: a labelled group of links in one row that wraps, their lead first in it. A list under
  // the lead took a line more, and that line put the last step of the last page, and the end of the first
  // page, out of a laptop's window on a problem walked before (its header says what it found then).
  function nearHtml(c, lead) {
    const near = nearOf(c);
    // Decision 704: by finger each link is a 44 px row, so two or more are one button there (style.css shows
    // the links to a mouse and the button to a finger), and it opens them as cards.
    return near.length ? `<div class="ts-near" role="group" aria-labelledby="ts-near-h"><b id="ts-near-h">${lead}</b>${near.map(s => `<button class="linkbtn" data-open="${esc(s.id)}" data-tip="trouble.near" data-quiet>${esc(s.title)}</button>`).join("")}${
      near.length > 1 ? `<button class="btn ts-near-all" data-near-all data-tip="trouble.near-all" data-quiet>See the ${near.length} closest problems</button>` : ""}</div>` : "";
  }
  // Decision 699: a problem may name the ones close to it (a mechanism's are the other mechanism problems).
  // Without a list of its own, they are the rest of its branch. Closest first either way.
  function nearOf(c) {
    return (Array.isArray(c.near) ? c.near : (entry.find(b => b.symptoms.includes(c.id)) || { symptoms: [] }).symptoms.filter(id => id !== c.id))
      .map(id => symptoms.find(s => s.id === id)).filter(Boolean);
  }
  function showNear() {
    App.modal(`<div class="ts-near-pop"><h2>Close to this one</h2>
      <p class="small">Read what each looks like, then pick the one closest to what you see. It opens in place of this problem.</p>
      <div class="ts-pick-grid two">${nearOf(current).map(s => `<button class="ts-pick-card" data-open="${esc(s.id)}" data-tip="trouble.sym.${esc(s.id)}" data-quiet>
        <span class="ts-pick-t">${esc(s.title)}</span><span class="ts-pick-s">${esc(s.looks_like)}</span></button>`).join("")}</div>
      <div class="row"><button class="btn" id="ts-near-close">Close</button></div></div>`, box => {
      $$("[data-open]", box).forEach(b => b.onclick = () => { App.closeModal(); open(b.dataset.open); });
      $("#ts-near-close", box).onclick = () => App.closeModal();
    });
  }
  // Decision 647: a problem opens on what it looks like, so the checks start on the right problem.
  function introHtml(c) {
    const tip = TIPS["trouble.sym." + c.id] || [];
    const n = c.checks.length, by = k => c.checks.filter(x => x.where === k).length;
    const where = [[n - by("BLOCKS") - by("FIELD"), "at the laptop or with the robot disabled"], [by("BLOCKS"), "with the robot on blocks"], [by("FIELD"), "on the floor"]]
      .filter(x => x[0]).map(x => `${x[0]} ${x[1]}`).join(", ");
    // What the tool answered by itself, so starting on check 3 of 5 is no surprise.
    const no = c.checks.filter(k => k.auto_answer === "no").length, yes = c.checks.filter(k => k.auto_answer === "yes").length;
    // Decision 677: one press before the checks start has the network check look at the ones it can. One
    // line, the button first: the page must still fit a laptop window. Once it has run, what came of it.
    const net = c.checks.filter(k => k.net === "unrun" && !k.auto_answer).length, said = c.checks.filter(k => k.net === "said").length;
    const first = net ? `<span class="ts-first"><button class="btn small" data-act='{"type":"netcheck"}' data-tip="net.check" data-quiet>Check the networks first</button> It checks ${net === n ? `all ${n}` : net} of them${c.net_ago ? ` (last ran ${agoShort(c.net_ago)} ago)` : " itself"}.</span>`
      : said ? `<span>The network check ran: it has an answer for ${said === n ? `all ${n}` : said} of these.</span>`
      : c.checks.some(k => k.net === "quiet") ? "<span>The network check ran: nothing to say on these. Answer by looking.</span>" : "";
    const tool = no + yes ? `<span>The tool has already answered ${no + yes} of them itself: ${[no && `${no} not fine, so ${no === 1 ? "it comes" : "they come"} first`, yes && `${yes} fine`].filter(Boolean).join(", ")}.</span>` : "";
    return `<div class="ts-node-body ts-intro"><div class="ts-kicker">Before the checks</div>
      <h2 class="ts-q" id="ts-q" tabindex="-1">Is this what you see?</h2>
      <p class="ts-looks">${esc(c.looks_like)}</p>
      ${c.note ? `<div class="callout info">${Learn.link(c.note, 2)}</div>` : ""}
      ${nearHtml(c, "Not quite it? Close to it:")}
      <div class="ts-note"><b>What comes next:</b><span>${n} check${n === 1 ? "" : "s"}, the quickest and most likely first: ${esc(where)}.</span>${tool}${first}
        ${tip[0] ? `<span class="ts-approach">${esc(tip[0])}</span>` : ""}
        <span>For each: test it. If it is not fine, fix it, test it again, then try the robot.</span></div></div>
      <div class="ts-node-foot"><div class="ts-more" aria-hidden="true">More below</div>
        <div class="ts-answer"><button class="btn" data-start data-tip="trouble.start" data-quiet><span class="ts-a-t">Yes, that's it <kbd>Y</kbd></span><span class="ts-a-d">Start the checks.</span></button>
          <button class="btn" data-not-it data-tip="trouble.not-it" data-quiet><span class="ts-a-t">No <kbd>N</kbd></span><span class="ts-a-d">${cameFrom ? "Back to where you came from." : "Back to the list."}</span></button></div></div>`;
  }
  // Decision 676: a case left open on an earlier day. Its answers are as old as that day and the robot may
  // have been worked on since, so no check is skipped on their word until a person says to carry on.
  const daysAgo = t => Math.round((new Date().setHours(0, 0, 0, 0) - new Date(t * 1000).setHours(0, 0, 0, 0)) / 86400000);
  const agoWords = t => { const d = daysAgo(t); return d <= 0 ? "earlier today" : d === 1 ? "yesterday" : `${d} days ago`; };
  function pickupHtml(c) {
    const names = a => pickup.mine.filter(i => answers[i] === a).map(i => c.checks[i].short || c.checks[i].q);
    const some = xs => esc(xs.slice(0, 4).join("; ")) + (xs.length > 4 ? `; and ${xs.length - 4} more` : "");
    const fine = names("yes"), bad = names("no");
    return `<div class="ts-node-body ts-pickup"><div class="ts-kicker">Picked up again</div>
      <h2 class="ts-q" id="ts-q" tabindex="-1">Carry on where this was left?</h2>
      <p class="ts-looks">This problem was last worked on <b>${esc(stamp(pickup.t))}</b> (${agoWords(pickup.t)}) and left open.</p>
      <div class="ts-note"><b>Answered then:</b>${fine.length ? `<span>\u2713 Fine: ${some(fine)}.</span>` : ""}${bad.length ? `<span>\u2715 Not fine: ${some(bad)}.</span>` : ""}${
        fine.length || bad.length ? "" : "<span>A fix was being tested.</span>"}</div>
      <div class="callout info">Those answers are as old as that day. If the robot was rewired, repaired or given new code since, start over: an old answer may no longer be true.</div></div>
      <div class="ts-node-foot"><div class="ts-answer"><button class="btn" data-carry data-tip="trouble.carry" data-quiet${restarting ? " disabled" : ""}><span class="ts-a-t">Yes, carry on <kbd>Y</kbd></span><span class="ts-a-d">Keep those answers.</span></button>
        <button class="btn" data-start-over data-tip="trouble.start-over" data-quiet${restarting ? ' disabled aria-busy="true"' : ""}>${restarting
          ? '<span class="ts-a-t">Starting over\u2026</span><span class="ts-a-d">Reading the robot and its files again.</span>'
          : '<span class="ts-a-t">No, start over <kbd>N</kbd></span><span class="ts-a-d">Ask every check again.</span>'}</button></div></div>`;
  }
  // The fix held on its check: now the robot itself. Gone ends the problem; not gone, the next check.
  function goneHtml(c, i) {
    const k = c.checks[i];
    return `<div class="ts-node-body">${walkHtml("gone")}
      <div class="ts-kicker">Check ${i + 1} of ${c.checks.length} · fixed: ${esc(k.short || k.q)}</div>
      <h2 class="ts-q" id="ts-q" tabindex="-1">Now try the robot. Is the problem gone?</h2>
      <div class="ts-note"><b>The problem was:</b><span>${esc(c.title)}. ${esc(c.looks_like)}</span></div>${sameHtml(c, k, i, "then try the robot.")}
      <p class="ts-look">Do what made it happen before, the same way, and watch for it. Change nothing else first: one fix, then one test.</p></div>
      <div class="ts-node-foot"><div class="ts-answer"><button class="btn" data-gone="yes" data-tip="trouble.gone-yes" data-quiet><span class="ts-a-t">Yes, it's gone <kbd>Y</kbd></span><span class="ts-a-d">Solved. Close it as fixed.</span></button>
        <button class="btn" data-gone="no" data-tip="trouble.gone-no" data-quiet><span class="ts-a-t">No, it still happens <kbd>N</kbd></span><span class="ts-a-d">There is more. Next check.</span></button></div></div>`;
  }
  function solvedHtml(c, i) {
    const k = c.checks[i], n = answers.filter(a => a === "yes").length;
    return `<div class="ts-node-body"><div class="ts-kicker">Check ${i + 1} of ${c.checks.length}</div>
      <h2 class="ts-q ok-t" id="ts-q" tabindex="-1">Solved.</h2>
      <div class="ts-note ok"><b>What was wrong:</b><span>${esc(k.if_no)}</span><b>What fixed it:</b>${fixHtmlOf(k)}</div>
      <p class="ts-look">${n} check${n === 1 ? "" : "s"} answered to get here.${caseNow ? " It is closed as fixed, with everything that was tried, under History." : ""}</p>
      <p class="small muted">Tell a mentor what it was. If it comes back, the same fix keeps coming undone: look for why.</p>
      ${cameFrom ? `<div class="ts-note"><span><b>You came here from:</b> ${esc(cameFrom.title)}, check ${cameFrom.n} (${esc(cameFrom.short)}). Go back and carry on from that check.</span></div>` : ""}</div>
      <div class="ts-node-foot"><div class="row">${cameFrom ? `<button class="btn primary" data-back-to data-tip="trouble.back-to" data-quiet>Back to that check</button>`
        : `<button class="btn primary" data-done data-tip="trouble.done" data-quiet>Done: back to Start here</button>`}
        <button class="btn" data-came-back data-tip="trouble.came-back" data-quiet>It came back: carry on</button></div></div>`;
  }
  // Every check answered and none the cause: what to do next, in order.
  function doneHtml(c) {
    const lost = c.checks.map((k, i) => [k, i]).filter(([, i]) => skips[i] === 2 && answers[i] === null);
    const fixed = [...fixedSet].map(i => c.checks[i]).filter(Boolean);
    // The fixes are named while they are few: ten of them, a line each, pushed what to do next (and the
    // problems close to this one) out of a laptop's window, and the steps on the left already mark each.
    const near = nearHtml(c, "Close to this one:");
    // Decision 686: the checks answered "fine" against what the tool had: a cause it found and a person passed
    // over, a warning a person answered Yes to. With every check answered and the problem still there, they are
    // the first to look at again, and "every usual cause checked out" is not true of them. Decision 691:
    // they sit in one row beside a short lead (the heading already says to look again), and many fixes are
    // one line: two lines of lead over a list put the steps below out of a laptop's window on seven problems.
    const against = c.checks.map((k, i) => [k, i]).filter(([k, i]) => answers[i] === "yes" && (k.auto_answer === "no" || k.suggest === "no"));
    return `<div class="ts-node-body"><h2 class="ts-q" id="ts-q" tabindex="-1">${lost.length ? "Not found yet: some checks are still open." : against.length ? "Not found yet: look again at what the tool had." : "Every usual cause checked out."}</h2>
      ${against.length ? `<div class="ts-note warn ts-relook" data-tip="trouble.against" data-quiet><b>Flagged by the tool, answered "fine":</b>
          <ul class="ts-lost">${against.map(([k, i]) => `<li><button class="linkbtn" data-reopen="${i}" data-tip="trouble.reopen" data-quiet>${esc(k.short || k.q)}</button></li>`).join("")}</ul></div>` : ""}
      ${fixed.length ? `<div class="ts-note">${fixed.length > 3
        ? `<b>${fixed.length} fixes on the way, and the problem still happens.</b>`
        : `<span><b>Fixed on the way, and the problem still happens:</b> ${esc(fixed.map(k => k.short || k.q).join("; "))}</span>`}</div>` : ""}
      ${lost.length ? `<div class="ts-note warn"><b>You couldn't tell on ${lost.length === 1 ? "this check" : "these checks"}. Do ${lost.length === 1 ? "it" : "them"} with a mentor first:</b>
          <ul class="ts-lost">${lost.map(([k, i]) => `<li><button class="linkbtn" data-reopen="${i}" data-tip="trouble.reopen" data-quiet>${esc(k.short || k.q)}</button></li>`).join("")}</ul></div>` : ""}
      <div class="ts-fixit"><b>What to do next, in order:</b><ol class="ts-do">
        <li>Try the robot once more. If the problem is gone, close it as fixed under What we tried.</li>
        ${cameFrom ? `<li>Go back to where you came from: <button class="linkbtn" data-back-to data-tip="trouble.back-to" data-quiet>${esc(cameFrom.title)}, check ${cameFrom.n}</button>. It has more to check.</li>`
          : `<li>Look again at what the robot does. It may be a different problem${near ? `.${near}` : ": Back to the list has them all."}</li>`}
        <li>Record a capture while it happens: the button below opens it.</li>
        <li>Bring the saved run to a mentor: the Runs tab has the data.</li>
        <li>Still stuck? Search Chief Delphi or ask on the FRC Discord, with what you saw and what you ruled out.</li></ol></div></div>
      <div class="ts-node-foot"><div class="ts-more" aria-hidden="true">More below</div><div class="row"><button class="btn small primary" data-act='${esc(JSON.stringify({ type: "run", test: "capture" }))}' data-tip="trouble.action" data-quiet>Open Sensor health in the Guide</button></div></div>`;
  }
  function paint() {
    const c = current;
    // Decision 650: a check put off waits until the others are answered; one a person couldn't tell twice is
    // left for a mentor and named at the end.
    const fresh = answers.findIndex((a, i) => a === null && !skips[i]);
    const firstOpen = fresh >= 0 ? fresh : answers.findIndex((a, i) => a === null && skips[i] === 1);
    const failed = answers.indexOf("no");
    // Decision 505: the check the logs point at, until it is ruled out: before one the robot's files fail
    // (a current limit a little high has nothing to do with a controller that left the CAN bus).
    const said = logFirst ? c.checks.findIndex((k, i) => k.from_log && answers[i] !== "yes") : -1;
    // The walk first: the fix that ended it, the robot being tried, then the check being tested again.
    const walking = again >= 0 && answers[again] !== "yes";
    const at = solved >= 0 ? solved : goneAsk >= 0 ? goneAsk : walking ? again : said >= 0 ? said : failed >= 0 ? failed : firstOpen;
    const k = at >= 0 && seen ? c.checks[at] : null;
    // Decision 697: what this page is, for the row that leads back to it from another tab. The first page
    // and a solved problem send nobody anywhere.
    stepNow = !seen || solved >= 0 ? null : goneAsk >= 0 ? ["gone", goneAsk]
      : at >= 0 ? [answers[at] === "no" ? "fix" : again === at ? "again" : "test", at] : ["end", -1];
    returnBar();
    // Its picture: the robot itself for a hand test (decision 116), else where to look on FIRST's drawing.
    const robotAt = k && k.handtest ? at : -1;
    const artAt = robotAt < 0 && k && k.figure ? at : -1;
    const mapAt = robotAt < 0 && artAt < 0 && k && k.diagram ? at : -1;
    const codeAt = codeBeside(k) ? at : -1;
    // Beside the question (decision 464), one pane at a time so both fit a laptop screen: the check's
    // picture, or what was tried. Each pane stays in the page while hidden, so a hand test keeps its Stop.
    const pic = robotAt >= 0 ? `<div class="ts-fig tr-where" id="tr-robot">
          <div class="live-result" data-r="result"></div><div class="row" data-r="ctl"></div>
          <svg class="robot-svg" viewBox="-200 -200 400 400" role="img" aria-label="Swerve modules seen from above"></svg></div>`
      : artAt >= 0 ? `<div class="ts-fig tr-where"><div class="row ts-art-ctl">${artYears(k.figure)}<button class="btn small" data-art-replay data-tip="trouble.art-replay">Replay</button></div>
            <figure class="ts-art-slot" data-art="${artAt}"></figure></div>`
      : mapAt >= 0 ? `<div class="ts-fig tr-where"><div class="frc-slot" data-diagram="${mapAt}"></div></div>`
      : codeAt >= 0 ? `<div class="ts-code-pane">${codeHtml(k)}</div>` : "";
    const picName = robotAt >= 0 ? "On the robot" : artAt >= 0 ? "What to look for" : "Where to look";
    // Decision 675: the first page has no picture, and it used to count as the first check's page: after
    // "Yes, that's it" the first check stayed on What we tried, its picture a press away nobody knew to make.
    const key = `${c.id}:${seen ? at : "first page"}`;
    if (key !== sideFor) { sideFor = key; sideTab = pic ? "pic" : sideKeep; }
    else if (sideTab === "pic" && !pic) sideTab = sideKeep;
    const sideOn = id => `data-side="${id}" class="${sideTab === id ? "on" : ""}" aria-pressed="${sideTab === id}"`;
    const side = `<section class="panel ts-side" aria-label="Beside the question">
          <div class="seg ts-side-tabs" role="group" aria-label="Show beside the question">${!pic ? "" : robotAt >= 0 ? `<button ${sideOn("pic")} data-tip="trouble.robot" data-quiet>On the robot</button>`
            : codeAt >= 0 ? `<button ${sideOn("pic")} data-tip="trouble.side-code" data-quiet>This robot's code</button>`
            : `<button ${sideOn("pic")} data-tip="trouble.side-pic" data-quiet>${picName}</button>`}<button ${sideOn("case")} data-tip="trouble.side-case" data-quiet>What we tried <span class="chip" id="ts-case-n"></span></button><button ${sideOn("live")} data-tip="trouble.side-live" data-quiet>Live</button><button ${
              sideOn("msgs")} data-tip="trouble.side-msgs" data-quiet>Messages <span class="chip" id="ts-msgs-n"></span></button><button ${sideOn("match")} data-tip="trouble.side-match" data-quiet>Match log</button></div>
          ${pic ? `<div class="ts-pane" data-ts-pane="pic"${sideTab === "pic" ? "" : " hidden"}>${pic}</div>` : ""}
          <div class="ts-pane ts-case" data-ts-pane="case"${sideTab === "case" ? "" : " hidden"}>
            <p class="small muted" id="ts-case-sum"></p>
            <ol class="ts-log" id="ts-log" tabindex="0" aria-label="What was tried, oldest first"></ol>
            <div class="ts-case-foot" id="ts-case-foot"></div></div>
          <div class="ts-pane ts-live" data-ts-pane="live" id="ts-live"${sideTab === "live" ? "" : " hidden"}></div>
          <div class="ts-pane ts-msgs" data-ts-pane="msgs" id="ts-msgs"${sideTab === "msgs" ? "" : " hidden"}></div>
          <div class="ts-pane ts-match" data-ts-pane="match" id="ts-match"${sideTab === "match" ? "" : " hidden"}></div></section>`;
    root.innerHTML = `<div class="ts-wrap">
      <div class="panel ts-head"><div class="row spread"><h2>${esc(c.title)}</h2>
        <div class="row"><button class="btn" data-cd-q="${esc(c.title)}" data-tip="trouble.cd-problem" data-quiet>Search Chief Delphi</button>
          <button class="btn" data-discord data-tip="trouble.discord" data-quiet>Open the FRC Discord</button>
          ${isSwerve(c.id) ? `<button class="btn" data-yagsl-discord data-tip="trouble.yagsl-discord" data-quiet>YAGSL Discord</button>` : ""}
          ${seen ? `<button class="btn" data-looks data-tip="trouble.looks" data-quiet>What it looks like</button>` : ""}
          <button class="btn" id="tr-back" data-tip="trouble.back" data-quiet>Back to the list</button></div></div>
        ${(c.unasked || []).length || (c.before && !k) ? `<div class="ts-head-body"><div class="ts-head-notes">
        ${(c.unasked || []).length ? `<div class="callout warn ts-unasked"><span><b>The robot's files have ${c.unasked.length === 1 ? "an error" : c.unasked.length + " errors"} these checks don't ask about:</b> ${esc(c.unasked.slice(0, 2).join("; "))}${c.unasked.length > 2 ? `; and ${c.unasked.length - 2} more` : ""}.</span>
          <button class="btn small" data-open-config data-tip="trouble.unasked" data-quiet>Open the Config tab</button></div>` : ""}
        ${c.before && !k ? `<p class="small ts-before" data-tip="trouble.before" tabindex="0"><b>This problem before:</b> ${esc(c.before.text)}</p>` : ""}</div></div>` : ""}</div>
      <div class="ts-run">
        <nav class="panel ts-rail" aria-label="The checks, easiest first">${cameFrom ? `<div class="ts-came"><span class="small muted">You came here from check ${cameFrom.n} of</span>
          <button class="linkbtn" data-back-to data-tip="trouble.back-to" data-quiet>${esc(cameFrom.title)}</button></div>` : ""}${railHtml(c, seen ? at : -1)}</nav>
        <section class="panel ts-node">${!seen ? (pickup ? pickupHtml(c) : introHtml(c)) : solved >= 0 ? solvedHtml(c, solved) : goneAsk >= 0 ? goneHtml(c, goneAsk)
          : at >= 0 ? nodeHtml(c, at) : doneHtml(c)}</section>
        ${side}
      </div>
      <div class="vw" role="status" id="ts-said"></div>
    </div>`;
    $("#tr-back", root).onclick = () => { leaveCase(); current = null; cameFrom = null; cameBefore = []; paintList(); };
    $$("[data-start]", root).forEach(b => b.onclick = () => { seen = true; paint(); focusNow(); });
    $$("[data-not-it]", root).forEach(b => b.onclick = () => cameFrom ? backToCheck() : $("#tr-back", root).click());
    $$("[data-back-to]", root).forEach(b => b.onclick = backToCheck);
    $$("[data-carry]", root).forEach(b => b.onclick = () => carryOn());
    $$("[data-start-over]", root).forEach(b => b.onclick = () => startOver());
    // Solved: the next problem starts from the first question, not from this one's group.
    $$("[data-done]", root).forEach(b => b.onclick = () => { pickGroup = null; $("#tr-back", root).click(); });
    $$("[data-looks]", root).forEach(b => b.onclick = () => { seen = false; paint(); focusNow(); });
    $$(".ts-near [data-open]", root).forEach(b => b.onclick = () => open(b.dataset.open));
    $$("[data-near-all]", root).forEach(b => b.onclick = showNear);
    // Decision 704: on a short window the line of what this problem was before is one row. A tap, a click or
    // Enter opens it, and closes it again.
    $$(".ts-before", root).forEach(p => {
      p.onclick = () => p.classList.toggle("open");
      p.onkeydown = e => { if (e.key === "Enter") p.classList.toggle("open"); };
    });
    $$("[data-gone]", root).forEach(b => b.onclick = () => gone(b.dataset.gone === "yes"));
    $$("[data-came-back]", root).forEach(b => b.onclick = cameBack);
    $$("[data-skip]", root).forEach(b => b.onclick = () => skip(+b.dataset.skip));
    $$("[data-side]", root).forEach(b => b.onclick = () => showSide(b.dataset.side));
    paintCase(true);
    sidePaint();
    wireHelp(root);
    // Where to look, on FIRST's drawing: only for the check being answered, or one that failed.
    $$("[data-diagram]", root).forEach(el => FrcMap.render(el, c.checks[+el.dataset.diagram].diagram));
    $$("[data-art]", root).forEach(el => showArt(el, c.checks[+el.dataset.art].figure));
    $$("[data-art-replay]", root).forEach(b => b.onclick = () => replayArt($(".ts-art-slot", root)));
    $$("[data-art-year]", root).forEach(b => b.onclick = () => {
      const slot = $(".ts-art-slot", root);
      slot.dataset.year = b.dataset.artYear;
      $$("[data-art-year]", root).forEach(x => { x.classList.toggle("on", x === b); x.setAttribute("aria-pressed", String(x === b)); });
      showArt(slot, c.checks[+slot.dataset.art].figure);
    });
    $$("[data-yes]", root).forEach(b => b.onclick = () => answer(+b.dataset.yes, "yes"));
    $$("[data-no]", root).forEach(b => b.onclick = () => answer(+b.dataset.no, "no"));
    $$("[data-redo]", root).forEach(b => b.onclick = () => didFix(+b.dataset.redo));
    $$("[data-over]", root).forEach(b => b.onclick = () => answer(+b.dataset.over, "yes", true));
    $$("[data-reopen]", root).forEach(b => b.onclick = () => reopen(+b.dataset.reopen));
    $$("[data-act]", root).forEach(b => b.onclick = () => act(JSON.parse(b.dataset.act)));
    $$("[data-open-config]", root).forEach(b => b.onclick = () => App.show("config"));
    // A fix written from here: the files and the robot are asked again, so the check shows today's evidence.
    $$("[data-fix]", root).forEach(b => b.onclick = async () => {
      const [i, n] = b.dataset.fix.split(":").map(Number), f = c.checks[i].fixes[n];
      if (await App.previewAndSave({ kind: "edit", file: f.file, path: f.path, value: f.value }, "Fix: " + f.title)) recheck(i);
    });
    $$("[data-flip]", root).forEach(b => b.onclick = async () => {
      const [i, n, m] = b.dataset.flip.split(":").map(Number), g = c.checks[i].flips[n], r = g.rows[m];
      const title = `Flip: ${FLIP_WORD[g.what].toLowerCase()}${r.name ? ", " + r.name : ""}`;
      if (await App.previewAndSave({ kind: "edit", file: r.file, path: r.path, value: !r.now }, title)) recheck(i);
    });
    $$("[data-last-run]", root).forEach(b => b.onclick = () => openRun(b.dataset.lastRun));
    $$("[data-lights]", root).forEach(b => b.onclick = () => showLights(JSON.parse(b.dataset.lights)[0], c.id));
    mountRobot(robotAt >= 0 ? c.checks[robotAt].handtest : null);
    fold();
    // Decision 697: coming back asks the robot and the files again, and that redraws the page: the
    // question keeps the focus through it, so Y and N are one key away.
    if (refocus) { refocus = false; focusNow(); }
  }
  // Decision 729: a card taller than its place scrolled inside, and by finger on a short window the Fix pages
  // with a table of settings hid their last rows under "More below". Such a card now folds what matters
  // least, a level at a time, until it fits: its rows sit closer; then the line that repeats the check's
  // question goes; then, on a Fix page only, the line that counts the checks. A card that fits is left alone.
  function fold() {
    // Decision 757: a fourth level, for the Fix page that holds the tool's finding, two steps and its table of
    // settings: the line over the steps goes. The steps, the cause and the table stay.
    const FOLDS = ["ts-fold-1", "ts-fold-2", "ts-fold-3", "ts-fold-4"];
    const node = $(".ts-node", root), body = node && $(".ts-node-body", node);
    if (!body) return;
    node.classList.remove(...FOLDS);
    node.classList.remove("ts-told-tight");
    const levels = $(".ts-fixit", body) ? FOLDS : FOLDS.slice(0, 2);   // a Test page keeps where the robot must be
    for (const f of levels) {
      if (body.scrollHeight <= body.clientHeight) break;
      node.classList.add(f);
    }
    // Decisions 764 and 767: a Test page still too tall with an answer said on it (a flag the robot raised, or
    // what the robot, a test or the files say of this check): each line of the how-to keeps its first sentence,
    // while the answer is there. A Fix page has its own levels, above.
    const said = $("#ts-raised", body);
    const told = (said && !said.hidden) || $('.ts-note.ok[data-tip="trouble.found"], .ts-note.warn[data-tip="trouble.found"]', body)
      || $('.ts-note[data-tip$="-before"]', body);   // decision 770: or a tool's result from before a fix
    if (told && !$(".ts-fixit", body) && body.scrollHeight > body.clientHeight) node.classList.add("ts-told-tight");
  }
  window.addEventListener("resize", () => {
    cancelAnimationFrame(fold.at);
    fold.at = requestAnimationFrame(() => { fold(); $$(".ts-how[open]", root).forEach(howRoom); });
  });
  // A check's own drawing (decision 120). The troubleshooting drawings (img/ts/) go in as SVG, so
  // they take the page's paper colors and replay in place; a lesson's drawing stays an <img> and
  // replays by loading afresh. Each plays once and holds still on what to look for.
  const ART = {};
  // A drawing with a 2027 twin (the FIRST Driver Station's status pane): the one for the robot code's
  // year; with the year unknown, 2026's, and a switch to see 2027's.
  function artYears(f) {
    if (!f || !f.y2027 || App.wpiYear() !== null) return "";
    return `<div class="seg" role="group" aria-label="Which Driver Station" data-tip="trouble.art-year">
      <button class="on" aria-pressed="true" data-art-year="2026">2026</button><button aria-pressed="false" data-art-year="2027">2027</button></div>`;
  }
  async function showArt(el, f) {
    if (f && f.y2027 && +(el.dataset.year || App.wpiYear() || 0) >= 2027) f = f.y2027;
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
    logFirst = false;
    if (pickup) { pickup = null; seen = true; }   // a step picked by hand from the "Picked up again" page: straight to it
    solved = -1;
    goneAsk = -1;
    if (again >= i) again = -1;
    for (let k = i; k < answers.length; k++) { delete skips[k]; fixedSet.delete(k); }
    answers[i] = null;
    for (let k = i; k < answers.length; k++) overs.delete(k);
    for (let k = i + 1; k < answers.length; k++) answers[k] = current.checks[k].auto_answer || null;
    caseSend({ action: "answer", check: i, after: true });
    paint();
    focusNow();
  }
  // Y and N answer the question open now, while focus is in it (never a page-wide shortcut).
  root.addEventListener("keydown", e => {
    if (e.repeat || !e.target.closest || !e.target.closest(".ts-node") || e.ctrlKey || e.metaKey || e.altKey) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    const b = e.key === "y" || e.key === "Y" ? $('[data-yes], [data-start], [data-carry], [data-gone="yes"]', root)
      : e.key === "n" || e.key === "N" ? $('[data-no], [data-not-it], [data-start-over], [data-gone="no"]', root) : null;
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
  App.on("live", L => {
    sawFlags(L);
    if (trRobot) paintRobot(L);
    keepLive(L);
    if (current && root.classList.contains("on")) paintLivePane();
  });
  HandRun.on(() => { if (trRobot) paintRobotCtl(); });

  // ---------------------------------------------------------------- beside the question: the robot now
  // Decision 465. The last minute of four numbers, a line a module. Every line is quiet but the worst
  // one, which is inked and named in words, so nothing rides on color.
  const wrap180 = d => ((d + 180) % 360 + 360) % 360 - 180;
  const fin = x => typeof x === "number" && isFinite(x);
  function keepLive(L) {
    liveNow = L && L.connected && L.live ? L : null;
    if (!liveNow) return;   // the minute before the robot dropped stays on the page
    const v = L.live, names = L.names || [], at = (arr, i) => fin((arr || [])[i]) ? arr[i] : null;
    const now = performance.now() / 1000;
    trailNames = names;
    trail.push({ t: now, mode: v.mode, bus: [fin(v.bus) && v.bus > 0 ? v.bus : null],
      steer: names.map((_, i) => at(v.steer, i) === null || at(v.steer_sp, i) === null ? null : Math.abs(wrap180(at(v.steer, i) - at(v.steer_sp, i)))),
      drive: names.map((_, i) => at(v.v, i) === null || at(v.v_sp, i) === null ? null : at(v.v, i) - at(v.v_sp, i)),
      temp: names.map((_, i) => { const dr = at(v.drive_temp, i), st = at(v.steer_temp, i); return dr === null ? st : st === null ? dr : Math.max(dr, st); }) });
    while (trail.length && now - trail[0].t > TRAIL_S) trail.shift();
  }
  // lo and hi: the least range a graph shows, so noise on a steady number doesn't fill it.
  const SPARKS = [
    { key: "bus", title: "Battery", one: true, lo: 11, hi: 13, word: v => `${v.toFixed(1)} V`, worst: "min", sum: "Lowest" },
    { key: "steer", title: "Steering error", sp: true, lo: 0, hi: 5, word: v => `${v.toFixed(1)}\u00b0`, worst: "max", sum: "Most" },
    { key: "drive", title: "Wheel speed error", sp: true, lo: -0.3, hi: 0.3, word: v => U.speed(v, 1, true), worst: "abs", sum: "Most" },
    { key: "temp", title: "Motor temperature", lo: 20, hi: 60, word: v => `${v.toFixed(0)} \u00b0C`, worst: "max", sum: "Hottest" },
  ];
  function sparkHtml(s, end) {
    const n = s.one ? 1 : trailNames.length;
    const score = v => s.worst === "min" ? -v : s.worst === "abs" ? Math.abs(v) : v;
    const nm = i => trailNames[i] || `module ${i + 1}`;
    let lo = s.lo, hi = s.hi, w = -1, nowI = -1;
    const far = Array(n).fill(null);   // each line's worst number in the minute
    for (const p of trail) for (let i = 0; i < n; i++) {
      const v = p[s.key][i];
      if (!fin(v)) continue;
      lo = Math.min(lo, v);
      hi = Math.max(hi, v);
      if (far[i] === null || score(v) > score(far[i])) far[i] = v;
    }
    const last = trail.length ? trail[trail.length - 1][s.key] : [];
    for (let i = 0; i < n; i++) {
      if (far[i] !== null && (w < 0 || score(far[i]) > score(far[w]))) w = i;
      if (fin(last[i]) && (nowI < 0 || score(last[i]) > score(last[nowI]))) nowI = i;
    }
    const X = t => ((t - (end - TRAIL_S)) / TRAIL_S * 300).toFixed(1), Y = v => (46 - (v - lo) / ((hi - lo) || 1) * 44).toFixed(1);
    const line = i => {
      let dd = "", pen = false;
      for (const p of trail) {
        const v = p[s.key][i];
        if (!fin(v)) { pen = false; continue; }
        dd += `${pen ? "L" : "M"}${X(p.t)} ${Y(v)}`;
        pen = true;
      }
      return dd;
    };
    // "Now" only while the robot is talking: after it drops, these are the last numbers it sent.
    const when = liveNow ? "now" : "at the last reading";
    // An error is how far a module is from what it was told (sp): a disabled robot is told nothing.
    const off = trail.length && trail[trail.length - 1].mode === "DISABLED" ? " (disabled)" : "";
    const nowWords = nowI >= 0 ? (s.one ? `${s.word(last[nowI])} ${when}` : `worst ${when}: ${nm(nowI)} ${s.word(last[nowI])}`)
      : s.sp ? `told nothing ${when}${off}` : `no number ${when}`;
    const sumWords = w >= 0 ? `${s.sum} in the last minute: ${s.word(far[w])}${s.one ? "" : ` (${nm(w)})`}.`
      : s.sp ? "Enable the robot or run the check's test: the error is how far a module is from what it was told." : "Nothing received yet.";
    return `<div class="ts-spark"><div class="ts-spark-h"><b>${s.title}</b><span>${esc(nowWords)}</span></div>
      <div class="ts-spark-g"><svg viewBox="0 0 300 48" preserveAspectRatio="none" role="img" aria-label="${s.title} over the last minute. ${esc(sumWords)}">${
        Array.from({ length: n }, (_, i) => i === w ? "" : `<path class="q" d="${line(i)}"/>`).join("")}${w >= 0 ? `<path class="w" d="${line(w)}"/>` : ""}</svg>
        <div class="ts-spark-y"><span>${w >= 0 ? esc(s.word(hi)) : ""}</span><span>${w >= 0 ? esc(s.word(lo)) : ""}</span></div></div>
      <div class="small muted">${esc(sumWords)}</div></div>`;
  }
  function paintLivePane(force) {
    const box = $("#ts-live", root);
    if (!box || sideTab !== "live") return;
    const now = performance.now() / 1000;
    if (!force && now - trailAt < 0.5) return;   // twice a second is enough to read
    trailAt = now;
    const L = liveNow, end = L || !trail.length ? now : trail[trail.length - 1].t;
    const asked = new Set((current ? current.checks : []).flatMap(k => (k.auto || {}).monitor || []));
    const flags = L ? L.flags || [] : [];
    const head = !L ? `<p class="small">${trail.length ? `Not connected. These are the last numbers received, ${ago(now - end)}.` : "Connect to the robot: the last minute of its numbers draws here."}</p>`
      : flags.length ? `<div class="ts-live-flags"><b>The live watch flags now:</b><ul>${flags.map(f => `<li>${esc(f.text || f.rule)}${asked.has(f.rule) ? ' <span class="chip">a check here reads this</span>' : ""}</li>`).join("")}</ul></div>`
      : `<p class="small muted">The live watch flags nothing now.</p>`;
    box.innerHTML = head + (trail.length ? `<div class="ts-sparks">${SPARKS.map(s => sparkHtml(s, end)).join("")}</div>` : "");
  }
  // What the robot keeps reporting, as on the first page. Its count shows on the button whichever pane is open.
  async function loadSideMsgs() {
    if (!current) return;
    const r = await App.api("/api/robotlog").catch(() => null);
    const box = $("#ts-msgs", root), n = $("#ts-msgs-n", root);
    if (!r || r.ok === false || !box) return;
    const M = r.messages || [];
    if (n) {
      n.textContent = M.length ? String(M.length) : "";
      n.className = "chip" + (M.some(m => m.ongoing && m.level === "error") ? " bad" : M.some(m => m.ongoing) ? " warn" : "");
    }
    if (sideTab !== "msgs") return;
    const html = `<p class="small muted">${messagesSrc(r)}</p>${messagesHtml(r)}`;
    putMsgs(box, html);
  }
  setInterval(() => { if (root.classList.contains("on") && current) loadSideMsgs(); }, 2000);
  // The newest match log this laptop has from the robot, as the timeline (decision 440); with none,
  // the Driver Station's newest session with this robot (decision 473).
  async function loadSideMatch(again) {
    if (!$("#ts-match", root)) return;
    if (!sideAct || again) {
      if (sideActBusy) return;
      sideActBusy = true;
      $("#ts-match", root).innerHTML = `<p class="small muted" role="status">Reading the newest log\u2026</p>`;
      let got;
      try { got = await App.api("/api/postmatch/activity?source=robot"); } catch (e) { got = { ok: false, error: String(e.message || e) }; }
      sideActBusy = false;
      sideAct = got || { ok: false, error: "Couldn't read a log." };
    }
    const box = $("#ts-match", root), act = sideAct;
    if (!box || !act) return;
    box.innerHTML = `<div class="row spread"><span class="small">${act.ok === false
        ? `${esc(act.error || "Couldn't read a log.")} Connect to the robot and disable it: Sloth Tune copies its newest logs by itself. Then read again.`
        : act.source === "ds" ? `<b>${esc(act.label || "The newest session")}</b> <span class="muted">No match log from this robot is on this laptop, so this is the Driver Station's newest session with it.</span>`
        : `<b>${esc(act.label || "The newest log")}</b> <span class="muted">${esc(act.name || "")}</span>`}</span>
      <button class="btn small" data-match-again data-tip="trouble.match-again" data-quiet>Read again</button></div>${act.ok === false ? "" : `<div class="tl-host"></div>`}`;
    $("[data-match-again]", box).onclick = () => loadSideMatch(true);
    if (act.ok !== false) Timeline.mount($(".tl-host", box), act, { key: "ts-tl" });
  }
  function sidePaint() {
    if (!current) return;
    loadSideMsgs();
    loadSteps();
    if (sideTab === "live") paintLivePane(true);
    else if (sideTab === "match") loadSideMatch();
  }

  // Every answer repaints the list. Focus goes to the question now waiting, not to its Yes: with
  // focus on Yes, Enter twice marked the next check fine with nobody reading it.
  function answer(i, v, over) {
    answers[i] = v;
    delete skips[i];
    if (over) overs.add(i);   // decision 472: the tool flagged it, and a person says it is not the cause here
    // Decision 648: a check tested again after its fix. Fine now: try the robot. Still not fine: back to the fix.
    if (again === i) {
      if (over) again = -1;
      else if (v === "yes") goneAsk = i;
      else tries[i] = (tries[i] || 0) + 1;
    }
    // Decision 424: what this walk-through found is kept, so the next one can say "the same check
    // failed last week". Only a person's own answer: the check that failed, or every check passing.
    const all = current && answers.length === current.checks.length && answers.every(a => a === "yes");
    if (current && (v === "no" || all)) {
      App.api("/api/trouble/outcome", { symptom: current.id, outcome: v === "no" ? "cause" : "clear", check: v === "no" ? i : null }).catch(() => {});
    }
    caseSend(over ? { action: "answer", check: i, a: v, over: true } : { action: "answer", check: i, a: v });
    paint();
    focusNow();
    const said = $("#ts-said", root);
    if (said) said.textContent = over ? "Marked not the cause here." : goneAsk === i ? "Fine now. Try the robot." : v === "yes" ? "Marked fine." : "Cause found.";
  }
  // The robot was tried after a fix. Gone: the problem is closed as fixed. Not gone: that fix stays, and the
  // next check starts.
  function gone(yes) {
    const i = goneAsk, k = current && current.checks[i];
    if (!k) return;
    goneAsk = -1;
    again = -1;
    const short = k.short || k.q;
    if (yes) {
      solved = i;
      App.api("/api/trouble/outcome", { symptom: current.id, outcome: "fixed", check: i }).catch(() => {});
      caseSend({ action: "close", result: "fixed", text: `The fix for "${short}" ended it.` });
    } else {
      fixedSet.add(i);
      caseSend({ action: "note", text: `Fixed "${short}", and the problem still happens: on to the next check.` });
    }
    paint();
    focusNow();
    const said = $("#ts-said", root);
    if (said) said.textContent = yes ? "Solved." : "Not gone yet. The next check.";
  }
  // Solved, and it came back: the same case again, and the checks after the one that was fixed.
  async function cameBack() {
    const i = solved;
    if (caseNow && caseNow.status !== "open") {
      const r = await App.api("/api/trouble/case", { action: "reopen", id: caseNow.id }).catch(() => null);
      if (r && r.ok && r.case) caseNow = r.case;
    }
    solved = -1;
    if (i >= 0) fixedSet.add(i);
    paint();
    focusNow();
  }
  // Decision 650: "I can't tell" is no answer. The check waits until the others are done; a second time, it is
  // left for a mentor and named at the end.
  function skip(i) {
    skips[i] = Math.min(2, (skips[i] || 0) + 1);
    const k = current.checks[i];
    caseSend({ action: "note", text: `Couldn't tell: "${k.short || k.q}". ${skips[i] === 1 ? "Put off until the other checks are done." : "Left for a mentor to look at."}` });
    paint();
    focusNow();
    const said = $("#ts-said", root);
    if (said) said.textContent = skips[i] === 1 ? "Put off. It comes back after the other checks." : "Left for a mentor.";
  }
  function focusNow() {
    const q = $("#ts-q", root);
    if (q) q.focus();
  }
  // Decision 712: "I did the fix" shows at once that it was pressed. The fix goes on the record and the robot
  // and its files are read again (for some checks the networks too), which takes from a moment to fifteen
  // seconds. Until that came back the page looked as if nothing had happened: a second press was a second
  // fix on the record, and its answer, landing after the next step, pulled the page back to this check.
  async function didFix(i) {
    if (!current || (redoing && redoing.id === current.id)) return;   // already checking: a second press does nothing
    const mine = redoing = { id: current.id, i };
    const body = $(".ts-node-body", root), top = body ? body.scrollTop : 0;
    paint();
    const now = $(".ts-node-body", root), q = $("#ts-q", root), said = $("#ts-said", root);
    if (now && top) now.scrollTop = top;    // the fix stays where it was read
    if (q) q.focus({ preventScroll: true });
    if (said) said.textContent = "Checking again.";
    try { await redoFix(i); } finally {
      // Nothing came back, or the person went on meanwhile: the buttons are live again. A check still
      // running for a problem that was left (the network check takes fifteen seconds) holds up no other.
      if (redoing === mine) {
        redoing = null;
        if (current && current.id === mine.id && $("[data-redo][disabled]", root)) paint();
      }
    }
  }
  // Decision 678: what the network check said about a check is as old as its last run. "I did the fix" on
  // such a check runs it again first: without that, "the tool checks it again" read the answer from before
  // the fix and said the cause was still there, however well it had been fixed.
  async function redoFix(i) {
    const id = current.id;
    // Decision 687: the fix goes on the record before anything is read again. What the logs and the network
    // check said before this moment is then not held against it.
    await caseSend({ action: "answer", check: i, after: true, why: "fixed" }, true);
    if (!current || current.id !== id) return;
    if (current.checks[i].net === "said") await netQuietly(true);
    if (current && current.id === id) await recheck(i, true);
  }
  // Decision 684: in the walk the network check answers on the page, on the check it belongs to. Its window of
  // every line (versions, the VPN, the internet) does not open between a person and their next step: the
  // toast says it ran and holds the window one press away, and so does its line in What we tried.
  async function netQuietly(again) {
    const r = await App.checkNetworks({ quiet: true });
    // Decision 688: under the header, not over the Yes and No a person is about to press; the page itself
    // says what was found, so the note only says it ran.
    if (r && !r.error) App.toast(`Checked the networks${again ? " again" : ""}.`, 9000,
      { label: "See all it checked", tip: "net.window", go: () => App.netWindow(), top: true });
    return r;
  }
  // "I fixed it, check again": ask the robot and the files again, so the evidence is today's, not
  // what was found before the fix. Later answers depended on this one, so they are asked again too.
  async function recheck(i, stamped) {
    if (!stamped) await caseSend({ action: "answer", check: i, after: true, why: "fixed" }, true);
    if (!current) return;
    const id = current.id, step = String(stepNow);
    const r = await App.api("/api/trouble/case", { action: "recheck", symptom: current.id }).catch(() => null);
    // Decision 712: an answer that lands after the person went on (another step, another problem, the
    // list) changes nothing. It used to put this problem back on the page, on this check.
    if (!current || current.id !== id || String(stepNow) !== step) return;
    const fresh = r && r.ev;
    if (!fresh || !Array.isArray(fresh.checks)) { App.toast((r && r.error) || "Couldn't check again.", 6000); return; }
    current = fresh;
    if (r.case) caseNow = r.case;
    for (let k = i; k < answers.length; k++) { overs.delete(k); answers[k] = fresh.checks[k].auto_answer || null; }
    deployAsks(r, fresh);
    // Decision 648: the same check again, as "Test again". One the tool now finds fine goes on to trying the robot.
    again = i;
    goneAsk = answers[i] === "yes" ? i : -1;
    if (answers[i] === "no") tries[i] = (tries[i] || 0) + 1;
    if (redoing && redoing.id === id) redoing = null;
    paint();
    focusNow();
  }

  // Decision 676: the two answers of "Carry on where this was left?". Either is written in the case, so the
  // record says it, and the question is not asked again an hour later.
  function carryOn() {
    pickup = null;
    seen = true;
    caseSend({ action: "pickup", how: "carry" });
    paint();
    focusNow();
  }
  // Start over: every answer is dropped (the case keeps them in its record), the evidence is read again, and
  // the walk begins at "Is this what you see?".
  // Decision 720: the press shows at once and a second one does nothing. Starting over reads the robot and
  // its files again, and until that came back the page looked as if nothing had happened: a second press
  // wrote "started over" in the record twice.
  let restarting = false;
  async function startOver() {
    if (!current || restarting) return;
    restarting = true;
    paint();
    focusNow();
    try { await startOverNow(); } finally {
      restarting = false;
      if (current && pickup) paint();     // it could not start over: the two buttons are live again
    }
  }
  async function startOverNow() {
    const id = current.id;
    await caseSend({ action: "pickup", how: "start" }, true);
    if (!current || current.id !== id) return;      // the person left while it was written down
    const r = await App.api("/api/trouble/case", { action: "recheck", symptom: id }).catch(() => null);
    const fresh = r && r.ev;
    if (!fresh || r.stale || !Array.isArray(fresh.checks) || !current || current.id !== id) { App.toast((r && r.error) || "Couldn't start over.", 6000); return; }
    current = fresh;
    if (r.case) caseNow = r.case;
    overs = new Set();
    answers = fresh.checks.map(k => k.auto_answer || null);
    resetWalk();
    pickup = null;
    seen = false;
    logFirst = true;
    paint();
    focusNow();
  }

  // Decision 672: a deploy since then stopped at a step a person had called fine. The server asked that check
  // again on the case, where each answer has its time; the page follows, and says why it went back.
  function saysAgain(k) {
    App.toast(`The last deploy stopped at "${k.short || k.q}", which was answered fine before: it is asked again.`, 8000);
  }
  function deployAsks(r, fresh) {
    if (!r.case) return;      // no case kept: nothing says when an answer was given
    const was = r.restored || [];
    let back = -1;
    fresh.checks.forEach((k, i) => {
      if (was[i] || answers[i] !== "yes" || overs.has(i) || k.suggest !== "no" || k.suggest_by !== "deploy") return;
      answers[i] = null;
      fixedSet.delete(i);
      delete skips[i];
      if (again === i) again = -1;
      if (goneAsk === i) goneAsk = -1;
      if (back < 0) back = i;
    });
    if (back >= 0) saysAgain(fresh.checks[back]);
  }

  // Decision 468: back on this tab after a test or a change made elsewhere, the evidence is asked
  // again. A person's answers stay; a check only the tool had answered takes what the tool says now.
  async function refreshEvidence() {
    if (!current) return;
    const id = current.id, old = current;
    const r = await App.api("/api/trouble/case", { action: "recheck", symptom: id }).catch(() => null);
    const fresh = r && r.ev;
    if (!fresh || r.stale || opening || !Array.isArray(fresh.checks) || current !== old || fresh.checks.length !== answers.length) return;
    current = fresh;
    if (r.case) caseNow = r.case;
    const was = answers.indexOf("no");
    answers = answers.map((a, k) => overs.has(k) ? "yes" : fresh.checks[k].auto_answer || (a && a === old.checks[k].auto_answer ? null : a));
    deployAsks(r, fresh);
    // Decision 648: a cause the tool had found, and no longer finds: something was fixed in another tab. That
    // check is tested again, or, where the tool now says it is fine, the robot is tried.
    if (was >= 0 && answers[was] !== "no" && again < 0 && solved < 0 && goneAsk < 0) {
      again = was;
      if (answers[was] === "yes") goneAsk = was;
    }
    paint();
  }

  async function openRun(file) {
    const d = await App.api("/api/runs/" + encodeURIComponent(file));
    if (!d || d.ok === false || d.error) { App.toast((d && d.error) || "Couldn't open that run.", 6000); return; }
    d._file = file;
    App.show("tune");
    Tune.show(d);
  }

  // Decision 698: where the problem `id` is opened from. `from` and `before` are the hand-overs in force,
  // `hand` the one a check's button just made, `back` whether this open goes back along the last one.
  function cameTo(id, from, before, hand, back) {
    if (hand && hand.id !== id) {
      const all = from ? [...before, from] : [];
      const loop = all.findIndex(f => f.id === id);   // sent to a problem already left: that is a way back, not deeper
      if (loop >= 0) return { from: loop ? all[loop - 1] : null, before: all.slice(0, Math.max(0, loop - 1)) };
      return { from: { ...hand, to: id }, before: all };
    }
    if (back) return { from: before.length ? before[before.length - 1] : null, before: before.slice(0, -1) };
    return from && from.to === id ? { from, before } : { from: null, before: [] };
  }
  // Decision 698: a check that hands over to another problem. The record of the problem being left says
  // so first (while its case is still the open one), and the problem that opens knows where it came from.
  async function handTo(id) {
    const c = current, at = stepNow && stepNow[1] >= 0 ? stepNow[1] : -1, k = c && at >= 0 ? c.checks[at] : null;
    const to = symptoms.find(s => s.id === id);
    if (k && c.id !== id) {
      await caseSend({ action: "note", text: `Opened "${to ? to.title : id}" from "${k.short || k.q}".` });
      handOver = { id: c.id, title: c.title, n: at + 1, of: c.checks.length, short: k.short || k.q };
    }
    return open(id);
  }
  // Back to the check that opened this problem. That problem's case was left open, so its answers are
  // there, and it opens on the check it was on.
  function backToCheck() {
    const f = cameFrom;
    if (!f) return;
    backing = true;
    return open(f.id);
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
      handTo(a.symptom);
    } else if (a.type === "netcheck") {
      // Its findings answer this symptom's checks: open it again once the check is done.
      const id = current && current.id;
      netQuietly().then(() => { if (id) open(id); });
    } else if (a.type === "deploy") {
      App.deploy();   // it builds first, and says in words why it stopped
    } else if (a.type === "config") {
      if (a.path) App.previewAndSave({ kind: "edit", file: a.file, path: a.path, value: a.value }, "Change the robot's configuration");
      else App.show("config");   // no one value to change: the Config tab lists each finding with its own fix
    }
  }

  // Decision 697: a check's button opens another tab (a tuner, a Guide step, the Joysticks tab), and nothing
  // there said which check sent the person, or how to get back to it. While a problem is being walked
  // through, a row under the tabs keeps the thread on every other tab: the problem, the step and what it
  // asks, and one press back to that step.
  const STEP_WORD = { test: "Test", again: "Test again", fix: "Fix" };
  function returnBar() {
    const el = $("#tr-return"), c = current, on = !!(c && stepNow && !trShown);
    el.hidden = !on;
    if (!on) return;
    const [step, at] = stepNow, k = at >= 0 ? c.checks[at] : null;
    const what = step === "gone" ? "Now try the robot: is the problem gone?"
      : step === "end" ? "Not found yet: what to do next is on its last page."
      : `Check ${at + 1} of ${c.checks.length} \u00b7 ${STEP_WORD[step]}: ${step === "fix" ? k.fix : k.q}`;
    const t = $("#tr-return-t");
    t.innerHTML = `<b>Troubleshooting:</b> ${esc(c.title)} \u00b7 ${esc(what)}`;
    t.dataset.tipText = `${c.title}. ${what}`;
    $("#tr-return-b").textContent = step === "fix" ? "Back to the fix" : step === "gone" ? "Back to answer" : step === "end" ? "Back to the problem" : "Back to the check";
  }
  $("#tr-return-b").onclick = () => { refocus = true; App.show("trouble"); focusNow(); };

  App.on("tab", t => {
    trShown = t === "trouble";
    returnBar();
    if (trShown && lc) lc.reset();   // logs pulled from the Checklist since: read them again
    if (trShown) sideAct = null;
    if (trShown) autoSteps = null;
    if (trShown && !current) list();
    if (trShown && current && !opening) refreshEvidence();   // decisions 464, 468: a run or a change made in another tab is on the case, and in the evidence
  });
  App.on("saved", () => { if (current) refreshCase(); });
  // Decision 761: the robot code restarted (a deploy), or the robot went, while the note about it is on the
  // page: the note goes and the usual line is back, and the other way round. Only those two lines change.
  App.on("state", () => {
    const el = trShown && current && $("#ts-same", root);
    if (!el) return;
    const same = sameCode(+el.dataset.same);
    if (same === !el.hidden) return;
    el.hidden = !same;
    const usual = $("[data-same-not]", root);
    if (usual) usual.hidden = same;
    fold();
  });
  // Decision 763: a reading that says "right now" is kept so. The evidence is asked when a problem is opened,
  // when this tab is come back to and when a fix is checked, so a check reached minutes later showed the
  // robot as it was then: every controller "answers on CAN" with a plug pulled since. While the Test page of
  // a check that reads the robot is shown, what the robot says now is compared with what the page was drawn
  // from, every few seconds. Only on a change is the evidence asked again (decision 468's way, which redraws
  // the page), and never with a note half typed, a field in use, a window open over the page or a test
  // running: the redraw would take what is being done.
  const NOW_MS = 3000;
  const saysNow = (k, now) => JSON.stringify((k.auto.live || []).map(x => (now || {})[x] || null));
  let nowBusy = false, nowTried = null;
  async function readAgain() {
    const was = current, at = trShown && was && !opening && stepNow && (stepNow[0] === "test" || stepNow[0] === "again") ? stepNow[1] : -1;
    const k = at >= 0 ? was.checks[at] : null;
    if (!k || !k.auto || !k.auto.live || nowBusy) return;
    const note = $("#ts-note", root), el = document.activeElement, win = document.getElementById("modal");
    if ((note && note.value) || (el && root.contains(el) && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) return;
    if ((win && !win.hidden) || redoing || ((App.state || {}).test || {}).running) return;
    nowBusy = true;
    try {
      const r = await App.api("/api/trouble/now").catch(() => null);
      if (!r || !r.live || current !== was) return;
      const says = saysNow(k, r.live);
      // Asked once for each thing the robot says: a refusal (another problem's case is open) is not asked every tick.
      if (says === saysNow(k, was.now) || nowTried === was.id + at + says) return;
      nowTried = was.id + at + says;
      const held = root.contains(document.activeElement);
      await refreshEvidence();
      if (held && !root.contains(document.activeElement)) focusNow();
    } finally { nowBusy = false; }
  }
  setInterval(readAgain, NOW_MS);
  // Decision 768: a hand test ended beside a check: the check's page takes what it found. Not with a note half
  // typed, a field in use or a window open over the page: then at the next look.
  let handNew = false;
  async function handAgain() {
    if (!handNew || !trShown || !current || opening || redoing) return;
    const note = $("#ts-note", root), el = document.activeElement, win = document.getElementById("modal");
    if ((note && note.value) || (el && root.contains(el) && /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) || (win && !win.hidden)) return;
    handNew = false;
    const held = root.contains(el);
    await refreshEvidence();
    if (held && !root.contains(document.activeElement)) focusNow();
  }
  App.on("hand", () => { handNew = trShown; handAgain(); });   // from another tab: coming back asks anyway
  setInterval(handAgain, NOW_MS);
  // Decision 672: a deploy from the page ended while its problem is open: the checks carry what it said.
  App.on("deployed", () => { if (trShown && current && current.id === "wont_deploy" && !opening) refreshEvidence(); });
  list();
  return { open, showLights, sentences };
})();
