// Troubleshoot tab: pick what you see; answer one question at a time; the tool fills in what it
// already knows from the config and the live robot.
"use strict";

const Trouble = (() => {
  const root = $("#tab-trouble");
  let symptoms = [], current = null, answers = [];
  // Which cause: the four causes, what each looks like, and the order to check from nothing (diagnose.py).
  let causes = [], triage = [], order = [];
  // The Status lights view: which device, and the symptom it was opened from (to go back to).
  let lightsDevice = "SPARK MAX", lightsFrom = null, lightsNow = "";

  async function list() {
    const r = await App.api("/api/symptoms");
    symptoms = r.symptoms || [];
    groupNames = r.groups || groupNames;
    causes = r.causes || []; triage = r.triage || []; order = r.order || [];
    paintList();
  }

  // The problems, grouped by the kind of problem or by the device or system: a problem sits in every
  // group it belongs to. The groups down the left, the chosen group's problems beside them; each
  // card names its groups the other way, so a problem filed under one thing shows what else it is.
  let groupBy = "issues", cat = "all", groupNames = { issues: [], devices: [] };
  try {
    const g = JSON.parse(localStorage.getItem("slothtune.trouble.groups") || "{}");
    if (g.by === "devices") groupBy = "devices";
    if (typeof g.cat === "string") cat = g.cat;
  } catch (e) { /* no storage */ }
  const saveGroups = () => { try { localStorage.setItem("slothtune.trouble.groups", JSON.stringify({ by: groupBy, cat })); } catch (e) { /* no storage */ } };
  const OTHER = { issues: "devices", devices: "issues" };
  const groupName = (by, k, short) => { const g = (groupNames[by] || []).find(x => x[0] === k); return g ? g[short ? 2 : 1] : k; };
  function symptomsHtml() {
    const G = groupNames[groupBy] || [];
    if (cat !== "all" && !G.some(g => g[0] === cat)) cat = "all";
    const S = symptoms.filter(s => cat === "all" || (s[groupBy] || []).includes(cat));
    const count = k => symptoms.filter(s => (s[groupBy] || []).includes(k)).length;
    const cats = [["all", "All problems", symptoms.length], ...G.map(g => [g[0], g[1], count(g[0])])].filter(c => c[2]);
    return `<div class="panel sym-browse">
      <nav class="sym-cats" aria-label="Groups">
        <div class="seg" role="group" aria-label="Group by">${[["issues", "Kind of problem"], ["devices", "Device or system"]].map(([k, l]) =>
          `<button data-by="${k}" class="${groupBy === k ? "on" : ""}" aria-pressed="${groupBy === k}" data-tip="trouble.by-${k}">${l}</button>`).join("")}</div>
        <ul>${cats.map(([k, n, c]) => `<li><button data-cat="${esc(k)}" class="${cat === k ? "on" : ""}" aria-pressed="${cat === k}"><span>${esc(n)}</span><span class="n">${c}</span></button></li>`).join("")}</ul>
      </nav>
      <div class="sym-pane">
        <h3>${esc(cat === "all" ? "All problems" : groupName(groupBy, cat))} <span class="muted small">${S.length}</span></h3>
        <div class="symptoms">${S.map(s => `<button class="symptom" data-id="${esc(s.id)}" data-tip="trouble.sym.${esc(s.id)}" data-quiet>
          <span class="t">${esc(s.title)}</span><span class="d">${esc(s.looks_like)}</span>
          <span class="g">${(s[OTHER[groupBy]] || []).map(k => esc(groupName(OTHER[groupBy], k, true))).join(" · ")}</span></button>`).join("")}</div>
      </div></div>`;
  }

  // Which cause: what it looks like against the four causes, each row opening its problem; and,
  // starting from nothing, the session's own steps in order, stopping at the first that fails.
  // The files' own evidence for each cause, and whether the robot runs these files (/api/causes):
  // read when the view opens and on Check again, not on every repaint.
  let causeStates = null, causeLoading = false;
  async function loadCauses() {
    causeLoading = true;
    try { causeStates = await App.api("/api/causes"); } catch (e) { causeStates = { ok: false, error: String(e.message || e) }; }
    causeLoading = false;
    if (homeView === "cause" && $(".tr-start", root)) paintList();
  }
  function lintStrip() {
    if (!causeStates) return `<p class="hint">Checking the files…</p>`;
    if (!causeStates.ok) return `<div class="callout warn">${esc(causeStates.error || "Couldn't check the files.")}</div>`;
    const chip = (st, label) => `<span class="chip verdict" data-state="${st}">${Verdict.GLYPH[st]} ${esc(label)}`
      + `<span class="vw"> (${Verdict.WORD[st]})</span></span>`;
    const d = causeStates.deployed || {};
    const found = [...causeStates.causes.flatMap(c => c.found), ...(d.found || [])];
    return `<div class="tr-lint" role="group" aria-label="What the files show">
        <span class="small muted" data-tip="trouble.lint">In the files:</span>
        ${causeStates.causes.map(c => chip(c.state, c.name)).join("")}
        ${chip(d.state || "idle", "The robot runs these files")}
        <button class="btn small" id="tr-lint-again" data-tip="trouble.lint-again">Check again</button></div>
      ${found.length ? `<ul class="small tr-lint-found">${found.map(f => `<li>${esc(f)}</li>`).join("")}</ul>`
        : `<p class="small muted">${esc(d.text || "")} A clean file can still hide a swapped cable: the hand checks find that.</p>`}`;
  }

  function causeHtml() {
    const name = id => (causes.find(c => c.id === id) || {}).name || id;
    const title = id => (symptoms.find(s => s.id === id) || {}).title || id;
    const stateOf = id => ((causeStates && causeStates.causes) || []).find(c => c.id === id);
    const causeChip = id => { const s = stateOf(id); return s && s.state !== "ok"
      ? `<span class="chip verdict" data-state="${s.state}">${Verdict.GLYPH[s.state]} ${esc(name(id))}<span class="vw"> (the files show it)</span></span>`
      : `<span class="chip">${esc(name(id))}</span>`; };
    if (!causeStates && !causeLoading) loadCauses();
    return `<div class="panel">${lintStrip()}</div>
    <div class="tr-start">
      <div class="panel"><h3 data-tip="trouble.cause-table">What it looks like, and the likely cause</h3>
        <div class="tblwrap"><table class="t"><thead><tr><th>What it looks like</th><th>Most likely, first</th><th></th></tr></thead><tbody>
        ${triage.map(t => `<tr><td>${esc(t.looks)}</td><td>${t.causes.map(causeChip).join(" ")}</td>
          <td class="nowrap"><button class="btn small nowrap" data-open="${esc(t.symptom)}" data-tip="trouble.cause-open" data-quiet>Check it</button></td></tr>`).join("")}
        </tbody></table></div>
        <h3>The four causes</h3>
        <div class="tr-causes">${causes.map(c => `<div class="tr-cause"><b>${esc(c.name)}</b><div class="small">${esc(c.what)}</div>
          <div class="small muted">Where: ${esc(c.where)}</div></div>`).join("")}</div></div>
      <div class="panel"><h3 data-tip="trouble.order">Starting from nothing: stop at the first that fails</h3>
        <ol class="tr-order">${order.map(o => `<li><b>${esc(o.title)}</b> <span class="small muted">${esc(o.where)}</span>
          <div class="small">${esc(o.pass)}</div>
          <div class="small">If not: <button class="linkbtn" data-open="${esc(o.symptom)}">${esc(title(o.symptom))}</button>
            <span class="muted">· <code>session check ${esc(o.step)}</code></span></div></li>`).join("")}</ol>
        <p class="small muted">Adapted for YAGSL on REV hardware from Industrial Monitor Direct's swerve troubleshooting guide.</p></div>
    </div>`;
  }

  // The first page shows the symptoms or the robot's messages, one at a time: side by side, neither
  // fit a laptop screen. The switch carries the messages' count, red while an error keeps happening.
  let homeView = "symptoms";
  function paintList() {
    root.innerHTML = `<div class="stack">
      <div class="panel"><div class="row" style="justify-content:space-between;flex-wrap:wrap">
          <h2 data-tip="trouble.list">${{ symptoms: "What is the robot doing?", cause: "Which cause is it?", msgs: "What the robot keeps reporting", lights: "What does its status light mean?" }[homeView]}</h2>
          <div class="row"><button class="btn" id="tr-net" data-tip="net.check">Check the networks</button>
          <div class="seg" role="group" aria-label="Show">
            <button data-home="symptoms" class="${homeView === "symptoms" ? "on" : ""}" aria-pressed="${homeView === "symptoms"}" data-tip="trouble.list">Symptoms</button>
            <button data-home="cause" class="${homeView === "cause" ? "on" : ""}" aria-pressed="${homeView === "cause"}" data-tip="trouble.cause">Which cause?</button>
            <button data-home="msgs" class="${homeView === "msgs" ? "on" : ""}" aria-pressed="${homeView === "msgs"}" data-tip="trouble.msgs">Robot messages <span id="tr-msgs-count" class="chip"></span></button>
            <button data-home="lights" class="${homeView === "lights" ? "on" : ""}" aria-pressed="${homeView === "lights"}" data-tip="trouble.lights">Status lights</button></div></div></div>
        ${homeView === "symptoms" ? `<p class="hint wide">Pick the closest. Then answer one yes/no question at a time: <b>yes means that part is fine</b>, and the first <b>no</b> is usually the cause. The questions go cheapest and most likely first; nothing needs the robot moving until the motionless checks pass.</p>`
          : homeView === "cause" ? `<p class="hint wide">Every swerve fault that makes the robot go, point or turn wrong comes down to one of four causes. Find what it looks like for the likely ones, or start from nothing and stop at the first check that fails.</p>`
          : homeView === "lights" ? `<p class="hint wide">Pick the device, then find its light's color and pattern. Each row says what it means and what to do; with the robot connected, the rows it should be showing now are marked.</p>`
          : `<div class="row" style="justify-content:space-between"><p class="small muted" id="tr-msgs-src"></p>
              <button class="btn small" id="tr-msgs-clear" data-tip="trouble.msgs-clear" data-quiet>Clear the counts</button></div>`}</div>
      ${homeView === "symptoms" ? symptomsHtml()
        : homeView === "cause" ? causeHtml()
        : homeView === "lights" ? lightsHtml()
        : `<div class="panel tr-msgs"><div id="tr-msgs-list" class="tr-msgs-list"></div></div>`}</div>`;
    $$(".symptom, [data-open]", root).forEach(b => b.onclick = () => open(b.dataset.id || b.dataset.open));
    $$("[data-by]", root).forEach(b => b.onclick = () => { groupBy = b.dataset.by; cat = "all"; saveGroups(); paintList(); });
    $$("[data-cat]", root).forEach(b => b.onclick = () => { cat = b.dataset.cat; saveGroups(); paintList(); });
    $("#tr-net", root).onclick = () => App.checkNetworks();
    const again = $("#tr-lint-again", root);
    if (again) again.onclick = () => { causeStates = null; paintList(); };
    $$("[data-home]", root).forEach(b => b.onclick = () => {
      homeView = b.dataset.home; lightsFrom = null;
      if (homeView === "cause") causeStates = null;   // the files, or the robot, may have changed
      paintList();
    });
    $$("[data-light-dev]", root).forEach(b => b.onclick = () => { lightsDevice = b.dataset.lightDev; paintList(); });
    $$("[data-light-go]", root).forEach(b => b.onclick = () => Blinks.go(JSON.parse(b.dataset.lightGo)));
    const back = $("#tr-lights-back", root);
    if (back) back.onclick = () => open(lightsFrom);
    const clear = $("#tr-msgs-clear", root);
    if (clear) clear.onclick = async () => { await App.api("/api/robotlog/clear", {}); loadMessages(); };
    loadMessages();
  }

  // ---------------------------------------------------------------- what the robot keeps reporting
  // Every error and warning the robot has reported, each once with how often and how recently: not a
  // stream of lines, so what keeps coming back stands out.
  const ago = s => s < 60 ? `${Math.round(s)} s ago` : s < 3600 ? `${Math.round(s / 60)} min ago` : `${(s / 3600).toFixed(1)} h ago`;
  async function loadMessages() {
    const r = await App.api("/api/robotlog");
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
  setInterval(() => { if (root.classList.contains("on") && !current) loadMessages(); }, 2000);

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
    homeView = "lights";
    paintList();
  }

  async function open(id) {
    App.show("trouble");
    homeView = "symptoms";
    current = await App.api("/api/diagnose/" + encodeURIComponent(id));
    answers = current.checks.map(c => c.auto_answer || null);
    paint();
  }

  // Which tuner each test lives in. A "run" action opens that tuner; it never starts a test by itself.
  const TEST_LOOP = { steer_step: "steer", drive_step: "drive", drive_ff: "ff", slip: "slip", spin: "spin", straight: "straight" };
  const LOOP_NAME = { steer: "Steering", drive: "Drive speed", ff: "Feedforward", slip: "Slip current", spin: "Spin", straight: "Straight line" };
  const loopOf = a => TEST_LOOP[a.test] || (a.loop === "chassis" ? "spin" : a.loop) || "spin";

  function actionButton(a) {
    if (!a) return "";
    let label = { guide: "Open that Guide step", troubleshoot: "Open that symptom", config: "Preview the file change",
      netcheck: "Check the networks" }[a.type] || "Do this";
    if (a.type === "run" || a.type === "tune") {
      const where = a.env && a.env !== "ANY" ? ` (${whereWord(a.env).toLowerCase()})` : "";
      label = a.test === "capture" ? "Open Sensor health in the Guide" : `Open the ${LOOP_NAME[loopOf(a)]} tuner${where}`;
    }
    return `<button class="btn small primary" data-act='${esc(JSON.stringify(a))}' data-tip="trouble.action" data-quiet>${esc(label)}</button>`;
  }
  // A check whose drawing shows a status light: what that light's colors mean.
  const lightsButton = k => k.lights ? `<button class="btn small" data-lights='${esc(JSON.stringify(k.lights))}' data-tip="trouble.check-lights" data-quiet>${
    k.lights.length > 1 ? "What their lights mean" : "What its lights mean"}</button>` : "";

  function paint() {
    const c = current;
    const firstOpen = answers.findIndex(a => a === null);
    const failed = answers.indexOf("no");
    const at = failed >= 0 ? failed : firstOpen;
    // One drawing, beside the checks: where to look for the check being answered (or the one that failed).
    const mapAt = at >= 0 && c.checks[at] && c.checks[at].diagram && answers[at] !== "yes" ? at : -1;
    // A hand-test check: the robot itself beside it, live (decision 116), in place of FIRST's drawing.
    const robotAt = at >= 0 && c.checks[at] && c.checks[at].handtest && answers[at] !== "yes" ? at : -1;
    const sideAt = robotAt >= 0 ? robotAt : mapAt;
    root.innerHTML = `<div class="tr-view">
      <div class="panel"><div class="row" style="justify-content:space-between"><h2>${esc(c.title)}</h2>
        <button class="btn" id="tr-back" data-tip="trouble.back" data-quiet>All symptoms</button></div><p class="hint wide">${esc(c.looks_like)}</p>
        ${c.note ? `<div class="callout info">${Learn.link(c.note, 2)}</div>` : ""}
        <p class="small"><b>Yes</b> means that part is fine. The first <b>No</b> is usually the cause.</p></div>
      <div class="tr2 ${sideAt >= 0 ? "has-map" : ""}"><div class="checks">${c.checks.map((k, i) => {
        const a = answers[i];
        const state = a === "yes" ? "passed" : a === "no" ? "failed" : i === at ? "current" : "";
        return `<div class="check ${state}">
          <div class="row" style="justify-content:space-between"><span class="q" id="tq-${i}" tabindex="-1">${a === "yes" ? `<span class="level ok">fine</span> ` : ""}${i + 1}. ${esc(k.q)}</span><span class="chip" data-tip="trouble.where" data-quiet>${esc(whereWord(k.where))}</span></div>
          ${a === "yes" ? "" : `<div class="hint">${Learn.link(k.how, 2)}</div>`}
          ${k.auto_answer === "no" ? `<div class="small"><span class="level error" data-tip="trouble.found" data-quiet>tool found</span> ${esc((k.evidence || []).join(", "))}</div>` : ""}
          ${k.suggest === "yes" && a === null ? (k.suggest_by === "net"
            ? `<div class="small"><span class="level ok" data-tip="trouble.found" data-quiet>network check: fine</span> the network check found this part fine: press Yes if you agree</div>`
            : `<div class="small"><span class="level ok" data-tip="trouble.found" data-quiet>config looks fine</span> the configuration check found nothing wrong here: press Yes if you agree</div>`) : ""}
          ${a === "no" ? `<div class="callout safety"><b>Cause:</b> ${esc(k.if_no)}<br><b>Fix:</b> ${esc(k.fix)}</div>
             <div class="row">${actionButton(k.action)}${lightsButton(k)}<button class="btn small" data-redo="${i}" data-tip="trouble.redo" data-quiet>I fixed it, check again</button></div>` : ""}
          ${i === at && a === null ? `<div class="row"><button class="btn small" data-yes="${i}" aria-describedby="tq-${i}" data-tip="trouble.yes" data-quiet>Yes</button>
             <button class="btn small" data-no="${i}" aria-describedby="tq-${i}" data-tip="trouble.no" data-quiet>No</button>${actionButton(k.action)}${lightsButton(k)}</div>` : ""}
        </div>`;
      }).join("")}</div>
      ${robotAt >= 0 ? `<div class="panel tr-where" id="tr-robot"><h3 data-tip="trouble.robot">On the robot: check ${robotAt + 1}</h3>
          <div class="live-result" data-r="result" role="status"></div><div class="row" data-r="ctl"></div>
          <svg class="robot-svg" viewBox="-200 -200 400 400" role="img" aria-label="Swerve modules seen from above"></svg></div>`
        : mapAt >= 0 ? `<div class="panel tr-where"><h3>Where to look: check ${mapAt + 1}</h3><div class="frc-slot" data-diagram="${mapAt}"></div></div>` : ""}</div>
      ${failed < 0 && firstOpen < 0 ? `<div class="panel"><b>Every usual cause checked out.</b>
        <p>Record a capture while the problem happens (the Guide's Sensor health step), then bring the saved run to a mentor - the Runs tab has the data.</p></div>` : ""}
    </div>`;
    $("#tr-back", root).onclick = () => { current = null; paintList(); };
    // Where to look, on FIRST's drawing: only for the check being answered, or one that failed.
    $$("[data-diagram]", root).forEach(el => FrcMap.render(el, c.checks[+el.dataset.diagram].diagram));
    $$("[data-yes]", root).forEach(b => b.onclick = () => answer(+b.dataset.yes, "yes"));
    $$("[data-no]", root).forEach(b => b.onclick = () => answer(+b.dataset.no, "no"));
    $$("[data-redo]", root).forEach(b => b.onclick = () => recheck(+b.dataset.redo));
    $$("[data-act]", root).forEach(b => b.onclick = () => act(JSON.parse(b.dataset.act)));
    $$("[data-lights]", root).forEach(b => b.onclick = () => showLights(JSON.parse(b.dataset.lights)[0], c.id));
    mountRobot(robotAt >= 0 ? c.checks[robotAt].handtest : null);
  }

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
    if (trRobot.kind === "straight") { trRobot.ctl.innerHTML = RobotPanels.STRAIGHT_HINT; return; }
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
  }
  function focusNow() {
    const q = $(".check.current .q, .check.failed .q", root);
    if (q) q.focus();
  }
  // "I fixed it, check again": ask the robot and the files again, so the evidence is today's, not
  // what was found before the fix. Later answers depended on this one, so they are asked again too.
  async function recheck(i) {
    const fresh = await App.api("/api/diagnose/" + encodeURIComponent(current.id));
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
