// The Day page (decision 89): today's session, stage by stage. The steps and their order are the
// session's (session.py), grouped as the top bar groups the tools (stages.py); each says where in
// the tool it is done, and one button goes to the next step that isn't done. It reads the record the
// command line keeps, so a step checked there shows here within a few seconds.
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
    return `<li class="day-step ${esc(st || "todo")}${isNext ? " next" : ""}">
      <span class="m" aria-hidden="true">${MARK[st || "todo"] || ""}</span>
      <span class="t"><span class="tt">${esc(s.title)}</span>${st ? ` <span class="st">· ${WORD[st]}</span>` : ""}${s.optional ? ` <span class="st">· optional</span>` : ""}${isNext ? ` <span class="chip info next-chip">Next</span>` : ""}
        <span class="d">${esc(s.where)}</span></span>
      ${s.go ? `<button class="btn small" data-open="${esc(s.id)}" data-tip="day.open" data-quiet aria-label="Open: ${esc(s.title)}">Open</button>` : ""}
    </li>`;
  }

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
    const startRow = `<div class="row small"><code class="day-cmd">${esc(start)}</code><button class="btn small" data-copy="${esc(start)}" data-tip="day.copy">Copy</button></div>`;
    const head = !ses ? `<p class="small">No session yet. Start one in a terminal in this repository's folder; this page follows it.</p>${startRow}`
      : `<p class="small">${ses.today ? "Session" : "The last session"} for <b>${esc(ses.project || "")}</b>${ses.who ? ` with ${esc(ses.who)}` : ""}, started ${esc(ses.started_text || "")}.</p>`
        + (ses.today ? "" : `<p class="small">A new day: start today's, and this page follows it.</p>${startRow}`);
    const title = ses && !ses.today ? "The last session" : "Today";
    const next = !n ? `<p><b>Every step is done.</b> The session's report: <code>py -3.12 tools/slothtune session report</code></p>`
      : `<div class="row day-next">
          <button class="btn primary" id="day-next" data-tip="day.next">Next: ${esc(n.title)} →</button>
          <span class="small muted">${esc(n.stage_title)} · ${esc(n.where)}</span></div>
        <div class="row small"><code class="day-cmd">${esc(n.command)}</code><button class="btn small" data-copy="${esc(n.command)}" data-tip="day.copy">Copy</button></div>`;
    const first = d.stages.find(s => s.done < s.of) || d.stages[d.stages.length - 1];
    const shown = d.stages.some(s => s.id === picked) ? picked : (n && n.stage) || (first && first.id);
    const stage = d.stages.find(s => s.id === shown);
    root.innerHTML = `<div class="day">
      <nav class="panel day-stages" aria-label="The session's stages">
        <h2>Stages</h2><ol class="day-stage-list">${d.stages.map(s => stageRow(s, shown)).join("")}</ol></nav>
      <div class="day-main">
        <div class="panel day-head"><h2>${title}</h2>${head}${next}</div>
        ${stage ? stageCard(stage) : ""}</div></div>`;
    $$("[data-day-stage]", root).forEach(b => b.onclick = () => { picked = b.dataset.dayStage; paint(); $(`[data-day-stage="${picked}"]`, root).focus(); });
    const steps = Object.fromEntries(d.stages.flatMap(s => s.steps).map(s => [s.id, s]));
    $$("[data-open]", root).forEach(b => b.onclick = () => HowTo.go(steps[b.dataset.open].go));
    $$("[data-copy]", root).forEach(b => b.onclick = () => copy(b.dataset.copy));
    const nb = $("#day-next", root);
    if (nb) nb.onclick = () => {
      if (n.go) HowTo.go(n.go);
      else { copy(n.command); App.toast("The session checks this one: its command is copied. Run it in a terminal."); }
    };
  }

  async function copy(text) {
    try { await navigator.clipboard.writeText(text); App.toast("Copied."); }
    catch (e) { App.toast("Select the command and copy it: this browser won't let the page."); }
  }

  async function refresh() {
    const d = await App.api("/api/day");
    if (!root.classList.contains("on")) return;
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
