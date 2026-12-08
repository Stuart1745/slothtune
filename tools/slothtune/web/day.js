// The Day page (decision 89): today's session, stage by stage. The steps and their order are the
// session's (session.py), grouped as the top bar groups the tools (stages.py); each says where in
// the tool it is done, and one button goes to the next step that isn't done. Its states are the
// robot's ONE record (decision 146, progress.py): a step checked on the command line, marked here,
// ticked in the Guide or found by a tool shows here within a few seconds, and everywhere else too.
// A first-year starts here with a button, not a terminal: the commands are folded away beneath.
// Decision 154: ONE primary action, the next step; the session's button and Mark done are quiet;
// one "From a terminal" holds every command; and the room beside Next shows that step's how-to (the
// session's own words for it, and the Guide's why when the Guide is where it is done).
// Decision 161: each step shows its ONE ID ("2.3": its stage, its place there), served by stages.py
// and shown the same on the Guide, every tool's rail, each Next and the command line. Mark done sits
// with the step's pass condition, apart from Next, and asks once: a mark is a person's own word.
// Decision 158: in the simulator Day says "Practice: doesn't count" (App.practiceTag, the words every
// progress view uses), its counts are the robot's record, and nothing here can be marked.
"use strict";

const Day = (() => {
  const root = $("#tab-day");
  const MARK = { pass: "✓", warn: "!", fail: "✗", person: "?", skip: "–", error: "✗", todo: "○" };
  const WORD = { pass: "passed", warn: "passed, with a warning", fail: "failed", person: "a person to look",
    skip: "skipped", error: "the check broke" };
  let data = null, timer = null;
  // The stage whose steps show: the next step's, until a person picks another (kept while the page is open).
  let picked = null;

  function stepLine(s) {
    const st = s.state || "";
    const isNext = data.next && data.next.id === s.id;
    // Each step's own how (the session's words), where a tall screen has room for it (style.css shows
    // .how from 860 px high); the next step's is already in the head, beside Next.
    const how = !isNext && ((s.do || []).length || s.passes)
      ? `<span class="how">${(s.do || []).map(esc).join(" ")}${s.passes ? ` <b>Passes when:</b> ${esc(s.passes)}` : ""}</span>` : "";
    return `<li class="day-step ${esc(st || "todo")}${isNext ? " next" : ""}">
      <span class="m" aria-hidden="true">${MARK[st || "todo"] || ""}</span>
      <span class="t"><span class="tt"><span class="dn">${esc(s.num)}</span> ${esc(s.title)}</span>${st ? ` <span class="st">· ${WORD[st]}</span>` : ""}${s.optional ? ` <span class="st">· optional</span>` : ""}${isNext ? ` <span class="chip info next-chip">Next</span>` : ""}
        <span class="d">${esc(s.where)}</span>${how}</span>
      <span class="day-acts">${markButton(s)}${s.go ? `<button class="btn small" data-open="${esc(s.id)}" data-tip="day.open" data-quiet aria-label="Open: ${esc(s.title)}">Open</button>` : ""}</span>
    </li>`;
  }

  // A person's own mark can be undone here; a step only a person can judge (no tool checks it) can
  // be marked here. Checks, Guide results and runs are undone by doing the work again.
  function markButton(s) {
    if (practice()) return "";   // the simulator never marks a step for the robot
    const done = ["pass", "warn", "skip"].includes(s.state);
    if (done && ["day", "mark"].includes(s.by))
      return `<button class="btn small" data-mark="${esc(s.id)}" data-verdict="" data-tip="day.undo" data-quiet aria-label="Undo the mark: ${esc(s.title)}">Undo</button>`;
    if (!done && s.person)
      return `<button class="btn small" data-mark="${esc(s.id)}" data-verdict="pass" data-tip="day.mark" data-quiet aria-label="Mark done: ${esc(s.num)} ${esc(s.title)}">Mark done…</button>`;
    return "";
  }

  // The command line, for whoever runs the session from a terminal: there, never in the way. One
  // disclosure holds every command the card offers, each with what it does.
  function terminal(cmds) {
    return `<details class="day-cli small"><summary data-tip="day.cli">From a terminal</summary>
      ${cmds.map(([what, cmd]) => `<div class="day-cli-row"><span class="muted">${esc(what)}</span><code class="day-cmd">${esc(cmd)}</code><button class="btn small" data-copy="${esc(cmd)}" data-tip="day.copy" aria-label="Copy: ${esc(what)}">Copy</button></div>`).join("")}</details>`;
  }

  // Where a step sits, by its one ID: "Step 2.3 of Bring-up" (the Guide says it the same way).
  const place = s => `${s.optional ? "Optional step" : "Step"} ${esc(s.num)} of ${esc(s.stage_short)}`;

  // The next step's how-to, in the room beside Next: the session's own words for it (what to do, when
  // it passes) and, when the Guide is where it is done, the Guide's why. Mark done sits under its pass
  // condition, a column away from Next, so a click meant for Next never lands on it.
  // Decision 280: the steps done at the Driver Station show it as a 2027 SystemCore robot has it (the
  // FIRST Driver Station), while the robot's year is 2027 or unknown (Learn.pic27).
  const PIC27 = { link: "status", deadman: "gamepad" };
  function howTo(n) {
    const g = n.go && n.go.guide && typeof Guide !== "undefined" ? Guide.info(n.go.guide) : null;
    return `<section class="day-howto" aria-label="How to do it: ${esc(n.title)}">
      <h3>How to do it</h3>
      ${(n.do || []).length ? `<ol class="day-do">${n.do.map(t => `<li>${esc(t)}</li>`).join("")}</ol>` : ""}
      ${n.passes ? `<p><b>It passes when:</b> ${esc(n.passes)}</p>` : ""}
      ${g && g.why ? `<p class="muted"><b>Why:</b> ${esc(g.why)}</p>` : ""}
      ${PIC27[n.id] ? Learn.pic27(PIC27[n.id]) : ""}
      ${practice() ? "" : `<div class="row day-mark-row"><button class="btn small" data-mark="${esc(n.id)}" data-verdict="pass" data-tip="day.mark" aria-label="Mark done: ${esc(n.num)} ${esc(n.title)}">Mark done…</button>
        <span class="small muted">When you checked it yourself.</span></div>`}</section>`;
  }

  // Connected to the simulator now (decision 158): the server's answer, or the page's own.
  const practice = () => !!(data && data.practice) || App.practice();

  const about = s => s.title.replace(/^\d+\.\s*[^:]*:?\s*/, "");

  // One line a stage: its number, name, what it is, and how many of its steps are done. Every count of
  // a stage in the app is this one (stages.day): the tools' rails show it too.
  function stageRow(s, shown) {
    const all = s.of > 0 && s.done === s.of;
    return `<li><button class="day-stage-b${s.id === shown ? " on" : ""}${all ? " all" : ""}" data-day-stage="${esc(s.id)}" aria-pressed="${s.id === shown}"
        data-tip="day.stage" data-quiet aria-label="${esc(s.short)}: ${s.done} of ${s.of} done">
      <span class="sn" aria-hidden="true">${all ? "✓" : s.n}</span>
      <span class="t"><span class="tt">${esc(s.short)}</span><span class="d">${esc(about(s))}</span></span>
      <span class="c">${s.done} of ${s.of}</span></button></li>`;
  }

  function stageCard(s) {
    return `<section class="panel day-stage" aria-label="${esc(s.title)}">
      <div class="row day-stage-head"><h3>${s.n}. ${esc(s.short)}</h3><span class="small muted">${s.done} of ${s.of} done</span></div>
      ${about(s) ? `<p class="small muted day-about">${esc(about(s))}</p>` : ""}
      <ol class="day-steps">${s.steps.map(stepLine).join("")}</ol></section>`;
  }

  function paint() {
    const d = data, n = d.next, ses = d.session;
    const start = `py -3.12 tools/slothtune session start --project "${d.project || "Black team"}"`;
    const needStart = !ses || !ses.today;
    // The session is a record, not the work: its button is quiet, and with nothing left to do it leads.
    const startRow = needStart ? `<div class="row day-start"><button class="btn${n ? " small" : " primary"}" id="day-start" data-tip="day.start">Start today's session</button>
      <span class="small muted">Keeps today's checks in order, with who did them and when.</span></div>` : "";
    const head = (!ses ? `<p class="small">No session yet${d.project ? ` for <b>${esc(d.project)}</b>` : ""}. What is done counts anyway; a session also keeps a record of the day.</p>`
      : `<p class="small">${ses.today ? "Session" : "The last session"} for <b>${esc(ses.project || "")}</b>${ses.who ? ` with ${esc(ses.who)}` : ""}, started ${esc(ses.started_text || "")}.</p>`
        + (ses.sim && !practice() ? `<p class="small muted">That session was in the simulator. ${App.practiceWords()}: the steps show the robot's record.</p>` : ""))
      + (practice() ? `<p class="small day-practice">${App.practiceTag()} <span class="muted">Connected to the simulator. The steps and counts are the robot's record; nothing done here is added to it.</span></p>` : "") + startRow;
    const title = ses && !ses.today ? "The last session" : "Today";
    const cmds = [...(needStart ? [["Start today's session", start]] : []),
      n ? [n.person ? `Mark ${n.num} ${n.title} done` : `Check ${n.num} ${n.title}`, n.command] : ["The day's report", "py -3.12 tools/slothtune session report"]];
    const next = !n ? `<p class="day-done"><b>Every step is done.</b></p>`
      : `<div class="day-next">
          <button class="btn primary day-go" id="day-next" data-tip="day.next">Next: ${esc(n.num)} ${esc(n.title)} →</button>
          <p class="small muted">${place(n)} · ${esc(n.where)}</p></div>`;
    const first = d.stages.find(s => s.done < s.of) || d.stages[d.stages.length - 1];
    const shown = d.stages.some(s => s.id === picked) ? picked : (n && n.stage) || (first && first.id);
    const stage = d.stages.find(s => s.id === shown);
    root.innerHTML = `<div class="day">
      <nav class="panel day-stages" aria-label="The session's stages">
        <h2>Stages</h2>${practice() ? `<p class="small muted day-record">${App.recordWord}</p>` : ""}<ol class="day-stage-list">${d.stages.map(s => stageRow(s, shown)).join("")}</ol></nav>
      <div class="day-main">
        <div class="panel day-head${n ? " has-howto" : ""}"><div class="day-now"><h2>${title}</h2>${head}${next}${terminal(cmds)}</div>
          ${n ? howTo(n) : ""}</div>
        ${stage ? stageCard(stage) : ""}</div></div>`;
    $$("[data-day-stage]", root).forEach(b => b.onclick = () => { picked = b.dataset.dayStage; paint(); $(`[data-day-stage="${picked}"]`, root).focus(); });
    const steps = Object.fromEntries(d.stages.flatMap(s => s.steps).map(s => [s.id, s]));
    $$("[data-open]", root).forEach(b => b.onclick = () => HowTo.go(steps[b.dataset.open].go));
    $$("[data-copy]", root).forEach(b => b.onclick = () => copy(b.dataset.copy));
    $$("[data-mark]", root).forEach(b => b.onclick = () => b.dataset.verdict ? confirmMark(steps[b.dataset.mark]) : mark(b.dataset.mark, ""));
    const sb = $("#day-start", root);
    if (sb) sb.onclick = startSession;
    const nb = $("#day-next", root);
    if (nb) nb.onclick = () => {
      if (n.go) HowTo.go(n.go);
      else { copy(n.command); App.toast("The session checks this one: its command is copied. Run it in a terminal."); }
    };
  }

  // A person's mark is their own word that a step passed: it asks once, naming the step by its ID and
  // showing what passing means (decision 161). One confirm, focused, so Enter marks it; Esc or Cancel
  // leaves it as it was (Esc still sends ABORT while a test runs: app.js).
  function confirmMark(s) {
    if (!s) return;
    App.modal(`<h2>Mark ${esc(s.num)} ${esc(s.title)} done?</h2>
      <p>You checked it yourself. Day, the Guide and the tools will all show it done for this robot.</p>
      ${s.passes ? `<p><b>It passes when:</b> ${esc(s.passes)}</p>` : ""}
      <div class="row"><button class="btn primary" id="m-mark" data-tip="day.mark-yes" autofocus>Mark ${esc(s.num)} done</button>
        <button class="btn" id="m-cancel">Cancel</button></div>`, box => {
      $("#m-cancel", box).onclick = () => App.closeModal();
      $("#m-mark", box).onclick = () => { App.closeModal(); mark(s.id, "pass"); };
    });
  }

  // A mark into the robot's one record (and today's session, if one is open): every page shows it.
  async function mark(step, verdict) {
    const d = await App.api("/api/step", { step, verdict });
    if (d.ok === false) { App.toast(d.error, 6000); return; }
    App.toast(verdict ? "Marked done." : "Mark undone.");
    await refresh(true);
    const back = $(`[data-mark="${step}"]`, root) || $("#day-next", root);
    if (back) back.focus();
  }

  async function startSession() {
    const d = await App.api("/api/session/start", {});
    if (d.ok === false) { App.toast(d.error, 6000); return; }
    App.toast(d.sim ? `Simulator session started. ${App.practiceWords()}.` : "Session started.");
    await refresh(true);
    const nb = $("#day-next", root);
    if (nb) nb.focus();
  }

  async function copy(text) {
    try { await navigator.clipboard.writeText(text); App.toast("Copied."); }
    catch (e) { App.toast("Select the command and copy it: this browser won't let the page."); }
  }

  async function refresh(force) {
    const d = await App.api("/api/day");
    if (!root.classList.contains("on")) return;
    if (force) data = null;
    if (d.ok === false) { root.innerHTML = `<div class="panel"><p class="hint">${esc(d.error)}</p></div>`; return; }
    // Repaint only on a change, so a button being pressed is never replaced under the pointer.
    if (data && JSON.stringify(d) === JSON.stringify(data)) return;
    data = d;
    paint();
  }

  App.on("tab", t => {
    clearInterval(timer);
    if (t !== "day") return;
    refresh();
    timer = setInterval(refresh, 5000);
  });

  return { refresh };
})();
