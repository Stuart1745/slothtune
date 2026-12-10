// How-to instructions, "where to start" and "what to do next", for every calibration and
// configuration tool. Each tool is a rail, one section, and that section's how-to: the rail lists
// the tool's jobs in order with what the robot's files, the saved runs and the robot itself say is
// done (server: setup.py) and marks the next one; beside it only the section being worked on shows,
// so every job fits one laptop screen; beside that, its how-to instructions, in their own column. Each
// tool has its own switch for them, off until a person turns it on (remembered for that tool on this
// laptop), so a long how-to never fills the screen by default; when a job checks out, its section
// says what comes next, right where the person is looking. A job that IS one of Day's steps shows
// Day's one ID for it ("2.1", served by setup.py from stages.py, decision 161); a tool's own job has
// no number, so nothing on a rail looks like a step it is not.
"use strict";

const HowTo = (() => {
  const KEY = "slothtune.howto.";  // + the tool's tab
  // now: live state (connected this moment), never a job done; practice: the simulator showed it, and it
  // doesn't count (decision 158, setup.py).
  const WORD = { done: "done", attention: "needs a fix", todo: "to do", later: "later", optional: "optional", skip: "not needed",
                 now: "connected now", practice: "seen in practice" };
  const MARK = { done: "✓", attention: "!" };
  // A rail is named for its tool, as the top bar names it (stages.py): "Design check", never its stage's
  // name, so its own count is never read as the stage's.
  // Config is the Get connected stage's one tool, so it takes the stage's name, as the top bar's button does.
  const NAME = { bringup: "Design check", config: "Get connected", motors: "Motors", wiring: "Wiring", calibrate: "Calibrate", controllers: "Joysticks" };
  const toolName = tab => { const b = $(`.tabs .stage-tools button[data-tab="${tab}"]`); return (b && b.textContent.trim()) || NAME[tab] || tab; };
  // A job by its name, with Day's ID first when it is one of Day's steps: "2.1 Every controller heard".
  const named = j => `${j.num ? `${j.num} ` : ""}${j.title}`;
  const plans = {};   // tab -> the last plan shown
  const seqs = {};    // tab -> the newest paint asked for: a slow answer never paints over it

  // The tool on screen: its own switch decides.
  const current = () => { const t = $("section[id^='tab-'].on"); return t ? t.id.slice(4) : ""; };
  // Off until turned on, for each tool (decision 145: a long how-to open by default buried the
  // controls it explains). With storage blocked, remembered for this page only.
  const blocked = {};
  function shown(tab = current()) {
    try { return localStorage.getItem(KEY + tab) === "on"; } catch (e) { return !!blocked[tab]; }
  }
  /** Has a person set this tool's switch, either way? (Decision 205: until then, a short job alone on a
   *  wide screen shows its how-to in the column it would leave empty.) */
  function chosen(tab) {
    try { return localStorage.getItem(KEY + tab) !== null; } catch (e) { return tab in blocked; }
  }
  const WIDE = "(min-width: 1600px)";

  function set(on, tab = current()) {
    try { localStorage.setItem(KEY + tab, on ? "on" : "off"); } catch (e) { blocked[tab] = on; }
    const root = $("#tab-" + tab) || document;
    apply(root, tab);
    $$("[data-howto-switch]", root).forEach(c => { c.checked = on; });
    $$(".job-side", root).forEach(s => { s.hidden = !on || !s._src; });
  }
  // The window crossing the wide line puts the how-to beside a lone job, or takes it away.
  if (window.matchMedia) {
    const mq = matchMedia(WIDE);
    const again = () => $$("[data-jobs]").forEach(w => { const s = $(":scope > .job-side", w); if (s) s.hidden = !s._src || !beside(w); });
    if (mq.addEventListener) mq.addEventListener("change", again);
  }

  /** A panel's instructions, folded away when the switch is off (each one can still be opened). In a
   *  tool with a rail they show in the column beside the section they are for; ``inline`` keeps
   *  them where they are (a panel's own note, in a side column already). */
  function block(html, label = "How to do it", { inline = false } = {}) {
    return `<details class="howto${inline ? " inline" : ""}" data-label="${esc(label)}" ${shown() ? "open" : ""}><summary data-tip="howto.block">${esc(label)}</summary><div class="howto-body">${html}</div></details>`;
  }

  /** A cross-reference that names the place and goes there (decision 156: recognition over recall):
   *  "Calibrate: Gyro", never a panel's number to remember. ``g`` is a go (see go below). */
  function link(label, g) {
    return `<button type="button" class="linkbtn" data-go-to='${esc(JSON.stringify(g))}' data-tip="howto.link">${esc(label)}</button>`;
  }
  document.addEventListener("click", e => {
    const b = e.target.closest && e.target.closest("[data-go-to]");
    if (!b) return;
    let g = null;
    try { g = JSON.parse(b.dataset.goTo); } catch (err) { return; }
    go(g);
  });

  /** Steps, a good result and what you need, in the house layout. */
  function steps({ need, steps: list, good, note, learn } = {}) {
    return block(`${need ? `<p class="small"><b>You need:</b> ${need}</p>` : ""}
      ${list ? `<ol class="small">${list.map(s => `<li>${s}</li>`).join("")}</ol>` : ""}
      ${note ? `<p class="small">${note}</p>` : ""}
      ${good ? `<p class="small good-result"><b>A good result:</b> ${good}</p>` : ""}
      ${learn ? `<div class="row learn-row">${learn}</div>` : ""}`);
  }

  function apply(root, tab) {
    const on = shown(tab);
    $$("details.howto", root).forEach(d => { d.open = on; });
  }

  /** The rail of a tool: wrap the tool as `<div class="jobs" data-jobs="tab">${slot(tab)}<div class="job-area">…sections…</div></div>`.
   *  Each top-level child of .job-area is one section. */
  const slot = tab => `<nav class="panel rail-panel" data-plan="${tab}" aria-label="${esc(NAME[tab] || tab)} jobs"><p class="hint">Working out where to start…</p></nav>`;
  const nextLine = job => `<div class="howto-next" data-job="${job}" hidden></div>`;

  // ---------------------------------------------------------------- sections
  const wrapOf = tab => $(`[data-jobs="${tab}"]`);
  const sectionsOf = wrap => wrap ? [...$(".job-area", wrap).children] : [];
  function keyOf(sec, i) {
    if (!sec.id && !sec.dataset.section) sec.dataset.section = "s" + i;
    return sec.id || sec.dataset.section;
  }
  /** The section that holds an element (a job's go.panel), in its tool. */
  const sectionOf = el => el && el.closest(".job-area > *");
  /** A section's name: its first heading. */
  function labelOf(sec) {
    const h = sec.querySelector("h2, h3");
    return h ? h.textContent.trim() : "";
  }
  function remembered(tab) {
    try { return localStorage.getItem("slothtune.section." + tab) || ""; } catch (e) { return ""; }
  }

  // tab -> the rail item last clicked: two jobs can share one section (Wiring's cable order and its
  // save both work on the map), and only the one being worked on is marked.
  const picked = {};

  /** Shows one section of a tool and marks ONE rail item for it (``pick``, the item clicked, when it
   *  is for that section; else the one clicked last, the Next job, or the first); the rest wait. */
  function select(tab, sec, focusIt, pick) {
    const wrap = wrapOf(tab);
    const secs = sectionsOf(wrap);
    if (!secs.length) return;
    secs.forEach(keyOf);
    if (typeof sec === "string") sec = secs.find(s => keyOf(s) === sec);
    if (!sec || !secs.includes(sec) || sec.hidden) sec = secs[0];
    secs.forEach(s => s.classList.toggle("job-off", s !== sec));
    // Decision 160: a tool that opts in (data-pair) shows the next job's section beside the open one on
    // a wide screen with the how-to off (style.css), so a short job does not leave half of a 1920 px
    // screen empty. The rail still marks only the open one.
    // Decision 204: only a section of the same stage's work (Mass and inertia, a Tuning job, never pairs
    // with Camera lens, a Field one); a section no job names goes with the tool's own stage.
    const g = wrap._group, part = s => (g && g.get(s)) || "";
    // A section that needs the whole width (the Field map) says data-solo, and never shares it.
    const pair = wrap.hasAttribute("data-pair") && !sec.hasAttribute("data-solo") ? secs.slice(secs.indexOf(sec) + 1).find(s => !s.hidden && !s.hasAttribute("data-solo") && part(s) === part(sec)) : null;
    secs.forEach(s => s.classList.toggle("job-pair", s === pair));
    try { localStorage.setItem("slothtune.section." + tab, keyOf(sec)); } catch (e) { /* storage blocked */ }
    const items = $$("[data-rail-job], [data-rail-sec]", wrap), mine = items.filter(b => b._sec === sec);
    const key = b => b.dataset.railJob || b.dataset.railSec;
    if (pick && mine.includes(pick)) picked[tab] = key(pick);
    const one = mine.find(b => key(b) === picked[tab]) || mine.find(b => $(".next-chip", b)) || mine[0];
    items.forEach(b => {
      const on = b === one;
      b.classList.toggle("on", on);
      if (on) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    });
    copyHowTo(wrap, sec, !pair);
    if (focusIt) {
      // The section's heading, not its first button: Enter twice must never start a run.
      const h = sec.querySelector("h2, h3");
      if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
    }
  }

  // The open section's instructions, in their own column beside it (an <aside> after the section;
  // the section's own copy is hidden, so its width goes to its controls and results).
  function copyHowTo(wrap, sec, alone = false) {
    if (!wrap) return;
    wrap._alone = alone;
    let side = $(":scope > .job-side", wrap);
    if (!side) {
      side = document.createElement("aside");
      side.className = "panel job-side";
      side.setAttribute("aria-label", "How to do it");
      wrap.append(side);
    }
    const html = (wrap._about || "") + (sec ? [...sec.querySelectorAll("details.howto:not(.inline)")].map(d =>
      `<section><h3>${esc(d.dataset.label || "How to do it")}</h3><div class="howto-body">${$(".howto-body", d).innerHTML}</div></section>`).join("") : "");
    if (side._src !== html) {
      side._src = html;
      side.innerHTML = html;
    }
    side.hidden = !html || !beside(wrap);
    // The switch says what shows: on while the how-to is beside the job, whoever put it there.
    $$("[data-howto-switch]", wrap).forEach(c => { c.checked = !side.hidden || shown(wrap.dataset.jobs); });
  }
  /** Is the how-to beside the job? Switched on; or (decision 205) the switch never touched, the job alone
   *  (no next job paired beside it) and the screen wide: the column would otherwise sit empty. */
  function beside(wrap) {
    const tab = wrap.dataset.jobs;
    return shown(tab) || (!chosen(tab) && !!wrap._alone && !!window.matchMedia && matchMedia(WIDE).matches);
  }

  function railItem(attrs, cls, mark, title, sub, extra = "") {
    return `<li><button class="rail-item ${cls}" ${attrs} data-tip="howto.go" data-quiet>
      <span class="n" aria-hidden="true">${mark}</span><span class="t">${title}${sub ? `<span class="d">${sub}</span>` : ""}</span></button>${extra}</li>`;
  }

  // Each stage's count is Day's (stages.day, one list: session.py's steps), wherever a stage is counted.
  let dayStages = null, dayAt = 0;
  async function stageCounts() {
    if (dayStages && Date.now() - dayAt < 5000) return dayStages;
    const d = await App.api("/api/day");
    if (d && d.ok !== false && d.stages) { dayStages = Object.fromEntries(d.stages.map(s => [s.id, s])); dayAt = Date.now(); }
    return dayStages || {};
  }

  async function paint(tab) {
    if (!$(`[data-plan="${tab}"]`)) return;
    const wrap0 = wrapOf(tab);
    if (wrap0 && !$(".job-off", wrap0)) select(tab, remembered(tab));
    const my = seqs[tab] = (seqs[tab] || 0) + 1;
    const [p, counts] = await Promise.all([App.api("/api/setup?tab=" + tab), stageCounts()]);
    // The tool may have repainted itself (Config does, on every lint) while this was on its way.
    const box = $(`[data-plan="${tab}"]`);
    if (!box || my !== seqs[tab]) return;
    if (p.ok === false) { box.innerHTML = `<p class="hint">${esc(p.error)}</p>`; return; }
    const before = plans[tab];
    plans[tab] = p;
    const wrap = wrapOf(tab), secs = sectionsOf(wrap);
    secs.forEach(keyOf);
    const inTool = j => j && j.go && j.go.tab === tab && j.go.panel ? sectionOf(document.getElementById(j.go.panel)) : null;
    const owned = new Set(p.jobs.map(inTool).filter(Boolean));
    // A hidden section (the Wiring map's editor while closed) is no place to go.
    const others = secs.filter(s => !owned.has(s) && !s.hidden && labelOf(s));
    const head = !p.done ? "Where to start" : p.next ? "What to do next" : "Done here";
    const parts = { calibrate: "camera", motors: "motor", wiring: "motor" }[tab];
    const ord = p.order || {};
    // The order between tools, and an earlier one still to finish.
    // Where this tool sits: the stage open on the top bar (Calibrate serves three), its tools in order.
    const open = $(".tabs .stage.open");
    const tools = App.stageTools(open);   // the bar's tools area, after every stage (decision 154)
    const here = tools.findIndex(b => b.classList.contains("on"));
    const sc = open ? counts[open.dataset.stage] : null;
    const stageLine = open ? `Stage ${esc(open.dataset.n)} of ${$$(".tabs .stage").length}, ${esc(open.dataset.short)}` : "";
    // One count per stage, everywhere: Day's (decision 149). The rail ticks its own jobs but never
    // counts them, so "3 of 3" can't sit over "0 of 9". In the simulator (decision 158) the rail says
    // so as every progress view does, and its count is labeled as the robot's record.
    const practice = App.practice();
    const stageCount = sc ? `${esc(open.dataset.short)}: ${sc.done} of ${sc.of} steps done` : "";
    const countLine = practice ? App.practiceTag() : stageCount;
    const recordLine = practice && stageCount ? `<p class="small muted rail-record">${esc(App.recordWord)}: ${stageCount}</p>` : "";
    const order = here >= 0 ? `<p class="small muted rail-chain">${stageLine}: ${tools.map((b, i) => i === here ? `<b>${esc(b.textContent)}</b>` : esc(b.textContent)).join(" → ")}</p>`
      : open && open.classList.contains("single") ? `<p class="small muted rail-chain">${stageLine}</p>` : "";
    // Opened for another stage's work (Calibrate's cameras, at a field), this tool's own order says nothing.
    const away = !!(open && ord.stage && open.dataset.stage !== ord.stage.stage);
    // "Get connected comes first: 1 step needs a fix": its unit (its are Day's steps) and whether it is a fix.
    const E = ord.earlier || {}, unit = (E.unit || "job") + (E.count === 1 ? "" : "s");
    const owes = E.fix ? (E.count === 1 ? "needs a fix" : "need a fix") : "to do";
    const earlier = ord.earlier && !away && !practice ? `<div class="callout warn small"><b>${esc(NAME[E.tab])}</b> comes first: ${E.count} ${unit} ${owes}.
      <button class="btn small" data-go-tab="${esc(ord.earlier.tab)}" data-tip="howto.earlier">Start there →</button></div>` : "";
    // A job this tool holds for a later stage (Get connected's PathPlanner and batteries: Field) is listed
    // apart, under that stage's name, and never counted or picked as Next here.
    const railJob = j => {
      const isNext = p.next && j.id === p.next.id, away = !inTool(j) && j.go;
      // The state in words beside the mark (never the mark's shape alone); "to do" goes without saying.
      const title = `<span class="tt">${j.num ? `<span class="sid">${esc(j.num)}</span> ` : ""}${esc(j.title)}</span>${j.status !== "todo" ? ` <span class="st">· ${esc(WORD[j.status])}</span>` : ""}${isNext ? ` <span class="chip info next-chip">Next</span>` : ""}${away ? ` <span class="away" aria-hidden="true">↗</span>` : ""}`;
      // A blocked job's way forward is what it waits for; its own section can't be used yet.
      const first = j.unblock && j.status === "later"
        ? `<button class="btn small rail-first" data-go-unblock="${esc(j.id)}" data-tip="howto.unblock" data-quiet>First: ${esc(j.unblock.label)} →</button>` : "";
      return railItem(`data-rail-job="${esc(j.id)}" aria-label="${esc(named(j))}, ${esc(WORD[j.status])}${isNext ? ", next" : ""}${away ? ", opens elsewhere" : ""}"`,
        j.status, MARK[j.status] || "", title, esc(j.detail || ""), first);
    };
    // Decision 204: opened as another stage's tool (Calibrate as Tuning's Mass and inertia, Testing's
    // Accuracy, Field's Cameras; Get connected's screen as Field's PathPlanner), the rail is named for
    // that tool and leads with that stage's jobs (and the tool's own section); this screen's other jobs
    // fold away under its own name, so its Next never reads as this stage's.
    const onTool = here >= 0 ? tools[here] : null;
    let onGo = {};
    try { onGo = JSON.parse((onTool && onTool.dataset.go) || "{}"); } catch (e) { /* no go */ }
    const stageId = open ? open.dataset.stage : "";
    const toolSec = away && onGo.panel ? sectionOf(document.getElementById(onGo.panel)) : null;
    const viewItem = s => railItem(`data-rail-sec="${esc(keyOf(s))}"`, "view", "", `<span class="tt">${esc(labelOf(s))}</span>`, "");
    const jobs = p.jobs.filter(j => !j.stage).map(railJob).join("");
    const laterStages = [...new Set(p.jobs.filter(j => j.stage && !(away && j.stage === stageId)).map(j => j.stage_short || j.stage))];
    const later = laterStages.map(s => `<h3 class="rail-group">For the ${esc(s)} stage</h3><ol class="rail">${
      p.jobs.filter(j => j.stage && (j.stage_short || j.stage) === s).map(railJob).join("")}</ol>`).join("");
    const also = others.filter(s => s !== toolSec).map(viewItem).join("");
    const mine = away ? p.jobs.filter(j => j.stage === stageId).map(railJob).join("") + (toolSec && others.includes(toolSec) ? viewItem(toolSec) : "") : "";
    const rest = `${jobs ? `<ol class="rail">${jobs}</ol>` : ""}${later}${also ? `<h3 class="rail-group">Also here</h3><ol class="rail">${also}</ol>` : ""}`;
    const title = away && onTool ? onTool.textContent.trim() : toolName(tab);
    // Which part of the work each section belongs to: a short job pairs only with its own (select).
    const group = new Map();
    p.jobs.forEach(j => { const s = inTool(j); if (s && !group.has(s)) group.set(s, j.stage || ""); });
    if (toolSec && !group.has(toolSec)) group.set(toolSec, stageId);
    if (wrap) wrap._group = group;
    // Decision 209 (Stuart 12-04, one fewer kind of help): what the tool is for and what to bring head
    // the How-to column, beside the job, not a fold of their own at the foot of the rail.
    // Opened as another stage's tool (Mass and inertia), the screen's own purpose (all of Calibrate) is
    // not this job's: its section's own "What it's for" says that.
    if (wrap) wrap._about = p.what && !away ? `<section class="job-about" data-tip="howto.about"><h3>What ${esc(title)} is for</h3><p>${esc(p.what)}</p>${
      (p.bring || []).length ? `<p class="small"><b>Bring:</b> ${p.bring.map(esc).join(" · ")}</p>` : ""}</section>` : "";
    box.innerHTML = `<div class="rail-head"><h2 data-tip="howto.plan">${esc(title)}</h2>${countLine ? `<span class="small muted rail-count">${countLine}</span>` : ""}</div>
      <p class="sr-status" aria-live="polite">${esc(head)}: ${p.next ? esc(named(p.next)) : esc((p.after || {}).label || "")}</p>
      ${recordLine}${order}${earlier}
      ${!p.next && p.after && !ord.earlier && !away ? `<button class="btn primary" data-go-after data-tip="howto.after">${esc(p.after.label)} →</button>` : ""}
      ${away ? `${mine ? `<ol class="rail">${mine}</ol>` : ""}
        <details class="rail-other"${mine ? "" : " open"}><summary class="small" data-tip="howto.other">${esc(toolName(tab))}: its other jobs</summary>${rest}</details>`
        : rest}
      <div class="row rail-foot">${parts ? `<button class="btn small" data-parts="${parts}" data-tip="howto.parts">Redo one part</button>` : ""}
        <label class="row small howto-switch" data-tip="howto.switch"><input type="checkbox" data-howto-switch ${shown(tab) ? "checked" : ""}> How-to</label></div>`;
    // Each rail item knows its section: a job in this tool selects it; a job elsewhere goes there.
    $$("[data-rail-job]", box).forEach(b => {
      const j = p.jobs.find(x => x.id === b.dataset.railJob);
      b._sec = inTool(j);
      b.onclick = () => { if (b._sec) select(tab, b._sec, true, b); else go(j && j.go); };
    });
    $$("[data-rail-sec]", box).forEach(b => {
      b._sec = secs.find(s => keyOf(s) === b.dataset.railSec);
      b.onclick = () => select(tab, b._sec, true, b);
    });
    $("[data-howto-switch]", box).onchange = e => set(e.target.checked, tab);
    $$("[data-go-unblock]", box).forEach(b => b.onclick = () => go((p.jobs.find(j => j.id === b.dataset.goUnblock) || {}).unblock));
    const after = $("[data-go-after]", box);
    if (after) after.onclick = () => go(p.after);
    const gt = $("[data-go-tab]", box);
    if (gt) gt.onclick = () => go({ tab: gt.dataset.goTab });
    const pb = $("[data-parts]", box);
    if (pb) pb.onclick = () => Parts.open(pb.dataset.parts);
    // Open the section last worked on; the first time, the next job's.
    const keep = remembered(tab);
    select(tab, secs.find(s => keyOf(s) === keep) || inTool(p.next) || secs[0]);
    const lines = paintNextLines(tab, p);
    // A job that just checked out: say what comes next, once, unless the section already says it on screen.
    if (before) {
      const was = Object.fromEntries(before.jobs.map(j => [j.id, j.status]));
      const now = p.jobs.find(j => j.status === "done" && was[j.id] && was[j.id] !== "done");
      if (now && !lines.has(now.id)) App.toast(`${named(now)}: done.${p.next ? ` Next: ${named(p.next)}.` : p.after ? ` ${p.after.label}.` : ""}`, 6000);
    }
  }

  function goButton(j, label) {
    return `<button class="btn primary" data-go-job="${esc(j.id)}" data-tip="howto.go">${esc(label)}</button>`;
  }

  // In each section: once its job is done, a button to the next one. Returns the jobs it showed.
  function paintNextLines(tab, p) {
    const root = $(`#tab-${tab}`), showing = new Set();
    $$(".howto-next", root).forEach(el => {
      const j = p.jobs.find(x => x.id === el.dataset.job);
      const show = j && j.status === "done";
      el.hidden = !show;
      if (!show) return;
      const r = el.getBoundingClientRect();
      if (r.bottom > 0 && r.top < innerHeight) showing.add(j.id);
      el.innerHTML = `<span class="chip good">✓ done</span> ${esc(j.detail || "")}
        ${p.next ? goButton(p.next, `Next: ${named(p.next)} →`) : p.after ? `<button class="btn primary" data-go-after data-tip="howto.after">${esc(p.after.label)} →</button>` : ""}`;
      $$("[data-go-job]", el).forEach(b => b.onclick = () => go((p.jobs.find(x => x.id === b.dataset.goJob) || {}).go));
      const a = $("[data-go-after]", el);
      if (a) a.onclick = () => go(p.after);
    });
    return showing;
  }

  /** Takes the person to a job: a section in a tool, a Guide step, a tuner, the battery picker, a part. */
  function go(g) {
    if (!g) return;
    if (g.part) { Parts.open(g.part, g.which); return; }
    if (g.battery) { Battery.open(); return; }
    if (g.connect) { const c = $("#connect"); if (c) c.focus(); App.toast("Connect at the top of the page."); return; }
    if (g.tune) { Tune.open(g.tune, { target: "robot", module: g.module }); return; }
    if ("guide" in g) {
      // Redoing one part has the Guide's tab: leave it, or the Guide step never shows.
      Parts.off();
      if (g.guide) Guide.go(g.guide); else { App.show("guide"); Guide.refresh(); }
      return;
    }
    if (g.tab === "systems" && g.system) { App.show("systems"); Systems.focus(g.system, g); return; }
    if (g.tab) {
      App.show(g.tab);
      if (g.camera) { const c = $("#cc-cam"); if (c) c.value = g.camera; }
      const el = g.panel ? $("#" + g.panel) : null;
      const sec = sectionOf(el);
      if (sec) select(g.tab, sec, true);
      const target = el || $(`[data-plan="${g.tab}"]`);
      if (!target) return;
      // Reduced motion: jump, don't glide (prefers-reduced-motion).
      const still = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
      target.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "nearest" });
      target.classList.remove("flash"); void target.offsetWidth; target.classList.add("flash");
      if (!sec) {
        const h = target.querySelector("h2, h3");
        if (h) { h.setAttribute("tabindex", "-1"); setTimeout(() => h.focus({ preventScroll: true }), 400); }
      }
    }
  }

  /** A tool's result for its checklist (the server stamps the time), then the rail again. */
  async function mark(tab, key, ok, detail) {
    await App.api("/api/mark", { key, result: ok ? "pass" : "fail", detail: detail || "" });
    paint(tab);
  }

  const TABS = ["bringup", "calibrate", "config", "motors", "wiring", "controllers"];
  App.on("tab", t => { if (TABS.includes(t)) paint(t); });
  App.on("saved", () => TABS.forEach(t => { if ($(`#tab-${t}`).classList.contains("on")) paint(t); }));
  App.on("run", () => TABS.forEach(t => { if ($(`#tab-${t}`).classList.contains("on")) paint(t); }));

  return { block, steps, slot, nextLine, paint, mark, go, select, shown, set, apply, link };
})();
