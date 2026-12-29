// The log checker (decision 310): the robot's last logs read for what needs fixing. Each trouble with
// how often it came in each log, its trend, its evidence and where that came from, where to look, and
// its causes, common first; the robot's numbers log by log (Trends); every hard hit and jam with what
// went wrong right after it (Hits and jams); every Robot Health alert the robot raised, when each began
// and its trend (Alerts, decision 321); the same auto, match after match, on one field (Compare autos,
// decision 322). The logs come off the robot by themselves when it is
// connected and disabled. One checker, two places: the Checklist's Post-flight (after a match) and
// Troubleshoot's From the logs (in the shop). After a match it has two scopes (decision 419): Recent,
// the newest few; and Season, every match kept for this robot, by day: what is chronic (every match,
// getting worse, coming back), what is new, and each number that slid. Each place mounts its own:
//
//   LogCheck.create({ panel, detail, key, shop, closeLabel, onOpen, onClose, onRead, symptom, active, autoOpen })
"use strict";

const LogCheck = (() => {
  let lastPull = 0;   // shared: one automatic pull every 2 minutes, whichever place asked
  const LEVEL = { bad: ["Fix", "error"], warn: ["Check", "warn"], info: ["Note", "info"] };
  const DIR = { worse: "Worse", better: "Better", steady: "Steady" };
  const LIKE = { "common": "Common", "less common": "Less common", "rare": "Rare" };
  const logFolder = () => { try { return localStorage.getItem("slothtune.logfolder") || ""; } catch (e) { return ""; } };
  // "Qual 12" -> Q12, "Practice 3" -> P3; a time stays a time.
  const short = l => { const m = /^(Practice|Qual|Elim) (\d+)$/.exec(l || ""); return m ? m[1][0] + m[2] : (/(\d+:\d\d)/.exec(l || "") || [, l])[1]; };
  const num = v => v == null ? "" : Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? (Number.isInteger(v) ? String(v) : v.toFixed(1))
    : (Number.isInteger(v) ? String(v) : v.toFixed(Math.abs(v) < 1 ? 2 : 1));

  function create(o) {
    const noun = o.shop ? "log" : "match", nouns = o.shop ? "logs" : "matches";
    const n_ = k => `${k} ${k === 1 ? noun : nouns}`;
    const TREND = { worse: "Getting worse", new: "New", every: `Every ${noun}`, again: "Again", better: "Getting better", once: "Once", gone: "Gone lately" };
    const store = (k, v) => { try { localStorage.setItem(`slothtune.${o.key}.${k}`, v); } catch (e) { /* storage blocked */ } };
    const kept = (k, d) => { try { return localStorage.getItem(`slothtune.${o.key}.${k}`) || d; } catch (e) { return d; } };
    let rep = null, busy = false, poll = null, msg = "", open = null, loading = false;
    const frOpen = new Set();   // the alerts whose times are showing, by key
    // Compare autos (decision 322): the server's answer, the matches picked by hand (null: its pick),
    // whether the paths are showing, the scrub time (s into auto), zoomed to the paths, playing.
    let autos = null, aLoading = false, apick = null, aOpen = false, aT = 0, aZoom = true, aPlay = 0, aField = null, aDraw = null;
    let source = kept("source", "robot"), n = +kept("n", "5") || 5, view = kept("view", "fix");
    // Decision 419: the newest few matches, or the whole season (after a match only). The season's
    // answer, whether it is being asked for, the trouble open (its place in sea.issues), the next ask.
    let scope = o.shop ? "recent" : kept("scope", "recent");
    let sea = null, sLoading = false, sOpen = null, sTimer = 0;
    // The timeline (decision 440): the server's answer for one log, whether it is being read, the log
    // picked (its file name; null: the newest), whether the timeline is showing.
    let act = null, tLoading = false, tFile = null, tOpen = false;
    const q = s => $(s, o.panel);
    const status = (html, cls) => { const s = q(".lc-status"); if (s) { s.className = "small pm-status lc-status " + (cls || "muted"); s.innerHTML = html; } };

    function shell() {
      o.panel.innerHTML = `
        <div class="pm-head">
          <h3 id="${o.key}-h" ${o.shop ? 'data-tip="trouble.logs-head"' : 'data-tip="match.after"'}>${o.shop ? "The robot's last logs: what they say" : "After the match: what the logs say"}</h3>
          <button class="btn small primary lc-pull" data-tip="match.after-pull">Pull now</button>
          <button class="btn small lc-pick" data-tip="match.after-pick">Choose folder…</button>
        </div>
        <div class="pm-ctl">
          <div class="seg" role="group" aria-label="Read the logs from">
            <button data-src="robot" data-tip="match.after-robot">The robot</button>
            <button data-src="folder" data-tip="match.after-folder">Log folder</button></div>
          ${o.shop ? "" : `<div class="seg" role="group" aria-label="How far back">
            <button data-scope="recent" data-tip="match.after-scope-recent">Recent</button>
            <button data-scope="season" data-tip="match.after-scope-season">Season</button></div>`}
          <label class="small lc-nl" data-tip="match.after-n">Last <select class="lc-n"><option>3</option><option>5</option><option>8</option><option>12</option></select> ${nouns}</label>
        </div>
        <p class="small muted pm-status lc-status" role="status" aria-live="polite"></p>
        <div class="seg pm-views" role="group" aria-label="Show">
          <button data-view="fix" data-tip="match.after-view-fix">To fix <span class="pm-vn" data-vn="fix"></span></button>
          <button data-view="trends" data-tip="match.after-view-trends">Trends <span class="pm-vn" data-vn="trends"></span></button>
          <button data-view="acute" data-tip="match.after-view-acute">Hits and jams <span class="pm-vn" data-vn="acute"></span></button>
          <button data-view="faults" data-tip="match.after-view-faults">Alerts <span class="pm-vn" data-vn="faults"></span></button>
          <button data-view="autos" data-tip="match.after-view-autos">Compare autos <span class="pm-vn" data-vn="autos"></span></button>
          <button data-view="time" data-tip="match.after-view-time">Timeline</button>
        </div>
        <div class="lc-body"></div>`;
      $$("[data-src]", o.panel).forEach(b => b.onclick = () => { source = b.dataset.src; store("source", source); rep = null; sea = null; msg = ""; close(); paint(); });
      $$("[data-scope]", o.panel).forEach(b => b.onclick = () => {
        if (scope === b.dataset.scope) return;
        if (aOpen) closeAutos();
        if (tOpen) closeTime();
        scope = b.dataset.scope;
        store("scope", scope);
        close();
        paint();
      });
      $$("[data-view]", o.panel).forEach(b => b.onclick = () => {
        const was = view;
        view = b.dataset.view;
        store("view", view);
        if (was === "autos" && view !== "autos" && aOpen) closeAutos();
        if (was === "time" && view !== "time" && tOpen) closeTime();
        paint();
        if (view === "autos" && was !== "autos") openAutos();
        if (view === "time" && was !== "time") openTime();
      });
      q(".lc-n").onchange = e => { n = +e.target.value || 5; store("n", String(n)); rep = null; close(); paint(); };
      q(".lc-pull").onclick = () => pull();
      q(".lc-pick").onclick = () => pick();
      const esc_ = e => {
        if (e.key !== "Escape" || !o.closeLabel) return;
        if (aOpen) { e.stopPropagation(); closeAutos(); paintReport(); }
        else if (tOpen) { e.stopPropagation(); closeTime(); paintReport(); }
        else if (open != null || sOpen != null) { e.stopPropagation(); close(); }
      };
      o.panel.addEventListener("keydown", esc_);
      if (o.detail) o.detail.addEventListener("keydown", esc_);
    }

    function paint() {
      if (!q(".lc-body")) shell();
      $$("[data-src]", o.panel).forEach(b => { const on = b.dataset.src === source; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
      $$("[data-view]", o.panel).forEach(b => { const on = b.dataset.view === view; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
      q(".lc-n").value = String(n);
      q(".lc-pull").hidden = source !== "robot";
      q(".lc-pick").hidden = source !== "folder";
      q(".lc-pick").textContent = logFolder() ? "Change folder…" : "Choose folder…";
      const season = scope === "season";
      // The timeline wants the width: its list of logs is narrow (style.css reads data-narrow).
      o.panel.toggleAttribute("data-narrow", view === "time" && !season);
      $$("[data-scope]", o.panel).forEach(b => { const on = b.dataset.scope === scope; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
      setHidden(q(".lc-nl"), season);
      setHidden(q(".pm-views"), season);
      if (season) { if (!sLoading && (!sea || sea.pending > 0)) loadSeason(!!sea); else paintSeason(); return; }
      if (!rep && !loading) load(); else paintReport();
    }

    async function load() {
      const p = new URLSearchParams({ source, n, noun });
      if (source === "folder") {
        if (!logFolder()) { rep = null; paintReport(); return; }
        p.set("folder", logFolder());
      }
      loading = true;
      autos = null;
      act = null;
      paintReport();
      try { rep = await App.api("/api/postmatch?" + p); } catch (e) { rep = { ok: false, error: String(e.message || e) }; }
      loading = false;
      // Decision 459: the Driver Station's sessions standing in are not the robot's logs having been read.
      const k = rep && rep.ok !== false && !rep.ds_only ? (rep.matches || []).length : 0;
      if (o.onRead) o.onRead(k ? `the last ${n_(k)}` : null);
      paintReport();
      if (o.autoOpen && open == null && view !== "autos" && view !== "time" && rep && rep.ok !== false) {
        const first = (rep.issues || []).findIndex(x => x.trend !== "gone");
        if (first >= 0) openIssue(first, true); else paintEmptyDetail();
      }
    }

    // Decision 599: a log that could not have shown it has a dash, not the empty box that means "none".
    const cell = (x, i) => !x.counts[i] && x.could && !x.could[i] ? { cls: " blind", text: "\u2013", say: "couldn't show it" }
      : { cls: x.counts[i] ? " on" : "", text: x.counts[i] || "", say: x.counts[i] || "none" };
    function cells(x, k) {
      const counts = x.counts;
      if (!counts) return `<span class="pm-across" style="grid-column: span ${k}">across the logs</span>`;
      return counts.map((_, i) => { const c = cell(x, i); return `<span class="pm-c${c.cls}" aria-label="${esc(rep.matches[i].label)}: ${c.say}">${c.text}</span>`; }).join("");
    }

    function issueRow(x, i) {
      const [word, cls] = LEVEL[x.level] || LEVEL.warn;
      return `<li><button class="pm-row${open === i ? " on" : ""}" data-pm="${i}" aria-expanded="${open === i}" data-tip="match.after-issue">
        <span class="level ${cls}">${word}</span><span class="pm-title">${esc(x.title)}</span>
        <span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>${cells(x, rep.matches.length)}</button></li>`;
    }

    // Decision 570: the team's own checks. A change is read again in both scopes.
    const OWN_BTN = `<button class="btn small lc-own" data-tip="own.open">Your own checks…</button>`;
    function wireOwn() {
      const b = q(".lc-own");
      if (b) b.onclick = () => OwnChecks.open({ source, n, folder: source === "folder" ? logFolder() : "" }, () => { rep = null; sea = null; close(); paint(); });
    }

    function paintReport() {
      const body = q(".lc-body");
      if (!body) return;
      if (scope === "season") { paintSeason(); return; }
      if (loading) {
        status(`Reading the last ${n_(n)}: a few seconds each, the first time.`);
        body.innerHTML = `<ul class="pm-list" aria-hidden="true">${"<li><span class=\"pm-skel\"></span></li>".repeat(4)}</ul>`;
        return;
      }
      if (source === "folder" && !logFolder()) {
        status("");
        paintEmptyDetail();
        body.innerHTML = `<p class="small">No folder picked yet. Choose the folder the robot's logs are in: a USB stick from the robot, or AdvantageScope's downloads.</p>
          <button class="btn primary lc-pick2" data-tip="match.after-pick">Choose the folder…</button>`;
        q(".lc-pick2").onclick = () => pick();
        return;
      }
      if (!rep) { body.innerHTML = ""; return; }
      if (rep.ok === false) { status(esc(rep.error || "Couldn't read the logs."), "bad-t"); body.innerHTML = ""; return; }
      const ms = rep.matches || [];
      const from = source === "robot" ? "the robot's logs, copied to this laptop"
        : `<span data-tip-text="${esc(logFolder())}">the folder ${esc(logFolder().split(/[\\/]/).filter(Boolean).pop() || logFolder())}</span>`;
      const many = rep.ds_only ? `${ms.length} Driver Station session${ms.length === 1 ? "" : "s"}` : n_(ms.length);
      if (!busy) status(!ms.length ? (msg ? esc(msg) : "")
        : rep.ds_only ? `No match logs from ${esc(rep.robot || "this robot")} on this laptop, so this is what the Driver Station recorded: ${many}, ${esc(ms[0].label)} to ${esc(ms[ms.length - 1].label)}.${msg ? " " + esc(msg) : ""}`
        : `${many} read, ${esc(ms[0].label)} to ${esc(ms[ms.length - 1].label)}, from ${from}.${msg ? " " + esc(msg) : ""}`);
      if (!ms.length) {
        paintEmptyDetail();
        body.innerHTML = source === "robot"
          ? `<p class="small">No logs from ${esc(rep.robot || "this robot")} on this laptop yet. Connect to the robot and disable it: Sloth Tune copies its newest logs by itself. Or press Pull now.</p>`
          : `<p class="small">No .wpilog files in ${esc(logFolder())}.</p>
            <button class="btn small lc-pick2" data-tip="match.after-pick">Choose another folder…</button>`;
        const p2 = q(".lc-pick2");
        if (p2) p2.onclick = () => pick();
        return;
      }
      const all = rep.issues || [];
      const idx = x => all.indexOf(x);
      const gone = all.filter(x => x.trend === "gone");
      const fix = all.filter(x => x.trend !== "gone" && x.level === "bad");
      const watch = all.filter(x => x.trend !== "gone" && x.level !== "bad");
      const tr = rep.trends || [], ac = rep.acute || [];
      const vn = (k, v) => { const s = $(`[data-vn="${k}"]`, o.panel); if (s) s.textContent = v || ""; };
      const fr = rep.faults || [];
      vn("fix", fix.length + watch.length); vn("trends", tr.filter(r => r.dir === "worse").length); vn("acute", ac.length);
      vn("faults", fr.filter(r => r.trend !== "gone").length);
      vn("autos", autos && autos.ok !== false ? (autos.picked || []).length || "" : "");
      const head = (lead, cls) => `<div class="pm-cols${cls || ""}" style="--n:${ms.length}" aria-hidden="true"><span></span><span class="small muted">${lead}</span><span></span>
        ${ms.map(m => `<span class="pm-mh${short(m.label).length > 3 ? " v" : ""}">${esc(short(m.label))}</span>`).join("")}</div>`;
      if (rep.ds_only && view !== "fix" && view !== "time") {
        body.innerHTML = `<p class="small">A Driver Station log has none of this: it is in the robot's own match log. To fix and Timeline show what the Driver Station recorded.</p>`;
        return;
      }
      if (view === "trends") { body.innerHTML = trendsHtml(ms, tr, head); return; }
      if (view === "acute") { body.innerHTML = acuteHtml(ms, ac); wireAcute(body); return; }
      if (view === "faults") { body.innerHTML = faultsHtml(ms, fr, head); wireFaults(body); return; }
      if (view === "autos") { autosList(body); return; }
      if (view === "time") { timeList(body, ms); return; }
      const group = (title, tip, xs) => xs.length ? `<h4 ${tip}>${title} <span class="muted">${xs.length}</span></h4>
        <ul class="pm-list" style="--n:${ms.length}">${xs.map(x => issueRow(x, idx(x))).join("")}</ul>` : "";
      const clean = rep.clean || [], cant = rep.cant_see || [];
      const mins = s => s < 90 ? `${Math.round(s)} s` : `${(s / 60).toFixed(1)} min`;
      body.innerHTML = (all.length ? head("oldest to newest") : rep.enabled_s === 0 ? `<div class="callout small">The robot was never enabled in the last ${many}, so they can't say whether anything is wrong.</div>`
        : `<div class="callout good small">Nothing to fix in the last ${many}${rep.enabled_s ? ` (${mins(rep.enabled_s)} enabled)` : ""}. ${cant.length > 1 ? "Some things these logs couldn't show: see the bottom of the list. " : ""}${o.shop ? "Still look and touch: the logs can't see everything." : "Still do the Post-flight checks: the logs can't see everything."}</div>`)
        + group(o.shop ? "Fix these first" : "Fix before the next match", 'data-tip="match.after-fix"', fix)
        + group("Keep an eye on", 'data-tip="match.after-watch"', watch)
        + group("Gone lately", 'data-tip="match.after-gone"', gone)
        + (clean.length ? `<details class="pm-more"><summary>Checked and clean <span class="muted">${clean.length}${rep.enabled_s ? `, over ${mins(rep.enabled_s)} enabled` : ""}</span></summary><ul class="small">${clean.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>` : "")
        + ((rep.used || []).length ? `<details class="pm-more"><summary>Other logs read with these <span class="muted">${rep.used.length}</span></summary><ul class="small">${rep.used.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>` : "")
        + (cant.length ? `<details class="pm-more"><summary>What the logs can't see</summary><ul class="small">${cant.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>` : "")
        + (rep.unreadable && rep.unreadable.length ? `<p class="small warn-t">Couldn't read: ${esc(rep.unreadable.join("; "))}</p>` : "")
        + (rep.ds_only ? "" : OWN_BTN);
      wireOwn();
      $$("[data-pm]", body).forEach(b => b.onclick = () => (open === +b.dataset.pm && o.closeLabel ? close() : openIssue(+b.dataset.pm)));
      if (open != null && !all[open]) close();
    }

    // ---------------------------------------------------------------- the season (decision 419)
    // Every match kept for this robot, from their kept reads (season.py). A log with no read yet is
    // read a few at a time: the page asks again until none are left, while this is on screen.
    async function loadSeason(more) {
      if (sLoading) return;
      const p = new URLSearchParams({ source });
      if (source === "folder") {
        if (!logFolder()) { sea = null; paintSeason(); return; }
        p.set("folder", logFolder());
      }
      sLoading = true;
      if (!more) paintSeason();
      let r;
      try { r = await App.api("/api/postmatch/season?" + p); } catch (e) { r = { ok: false, error: String(e.message || e) }; }
      sLoading = false;
      sea = r;
      const k = sea.ok !== false ? (sea.matches || []).length : 0;
      if (o.onRead) o.onRead(k ? `the season's ${n_(k)}` : null);
      if (scope !== "season") return;
      paintSeason();
      clearTimeout(sTimer);
      if (sea.ok !== false && sea.pending > 0) sTimer = setTimeout(() => { if (scope === "season" && o.active()) loadSeason(true); }, 400);
    }

    // "Dec 12, Qual 4"; a log with no match number is named by its day and time already ("Dec 3, 9:00 AM").
    const at = p => (p.label.indexOf(p.day) === 0 ? esc(p.label) : `${esc(p.day)}, ${esc(p.label)}`);

    function seasonRow(x, i) {
      const [word, cls] = LEVEL[x.level] || LEVEL.warn;
      const when = x.seen === 1 ? at(x.first) : `First ${at(x.first)} · last ${at(x.last)}`;
      return `<li><button class="pm-row se-row${sOpen === i ? " on" : ""}" data-se="${i}" aria-expanded="${sOpen === i}" data-tip="match.after-season-row">
        <span class="level ${cls}">${word}</span>
        <span class="se-t"><span class="pm-title">${esc(x.title)}</span><span class="se-when">${when}</span></span>
        <span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>
        <span class="se-n" aria-label="In ${x.seen} of ${x.of} ${nouns}">${x.seen} of ${x.of}</span></button></li>`;
    }

    function paintSeason() {
      const body = q(".lc-body");
      if (!body) return;
      if (source === "folder" && !logFolder()) {
        status("");
        body.innerHTML = `<p class="small">No folder picked yet. Choose the folder the robot's logs are in: a USB stick from the robot, or AdvantageScope's downloads.</p>
          <button class="btn primary lc-pick2" data-tip="match.after-pick">Choose the folder…</button>`;
        q(".lc-pick2").onclick = () => pick();
        return;
      }
      if (!sea) {
        status("Opening the season: every match this robot has a log of. A log not read before takes a few seconds, once.");
        body.innerHTML = `<ul class="pm-list" aria-hidden="true">${"<li><span class=\"pm-skel\"></span></li>".repeat(4)}</ul>`;
        return;
      }
      if (sea.ok === false) { status(esc(sea.error || "Couldn't read the logs."), "bad-t"); body.innerHTML = ""; return; }
      const ms = sea.matches || [], days = sea.days || [], all = sea.issues || [], dr = sea.drift || [];
      const from = source === "robot" ? "the robot's logs, copied to this laptop"
        : `<span data-tip-text="${esc(logFolder())}">the folder ${esc(logFolder().split(/[\\/]/).filter(Boolean).pop() || logFolder())}</span>`;
      const more = sea.pending > 0 ? ` <b>Still reading: ${sea.pending} more ${sea.pending === 1 ? "log" : "logs"}</b>, a few seconds each, once. What shows is the newest ${sea.read} so far.` : "";
      if (!busy) status(ms.length ? `${n_(ms.length)} over ${days.length} ${days.length === 1 ? "day" : "days"}, ${esc(days[0].label)} to ${esc(days[days.length - 1].label)}, from ${from}.${more}${msg ? " " + esc(msg) : ""}`
        : (more || (msg ? esc(msg) : "")));
      if (!ms.length) {
        body.innerHTML = sea.pending > 0 ? "" : source === "robot"
          ? `<p class="small">No ${noun} logs from ${esc(sea.robot || "this robot")} with the robot driven in them on this laptop yet. Connect to the robot and disable it: Sloth Tune copies its newest logs by itself. Or press Pull now.</p>`
          : `<p class="small">No ${noun} logs with the robot driven in them in ${esc(logFolder())}.</p>`;
        body.innerHTML += leftOut();
        return;
      }
      const idx = x => all.indexOf(x);
      const of = c => all.filter(x => x.class === c);
      const chronic = of("chronic"), fresh = of("new"), past = of("past");
      const list = xs => `<ul class="pm-list">${xs.map(x => seasonRow(x, idx(x))).join("")}</ul>`;
      const group = (title, tip, xs) => xs.length ? `<h4 ${tip}>${title} <span class="muted">${xs.length}</span></h4>${list(xs)}` : "";
      const mins = s => s < 90 ? `${Math.round(s)} s` : `${(s / 60).toFixed(1)} min`;
      body.innerHTML = `<ul class="se-days" aria-label="The season, day by day">${days.map(d => `<li><b>${esc(d.label)}</b>${d.event ? ` <span class="muted">${esc(d.event)}</span>` : ""} <span class="se-dn">${d.n}</span></li>`).join("")}</ul>`
        + (dr.length ? `<h4 data-tip="match.after-drift">Sliding over the season <span class="muted">${dr.length}</span></h4>
          <ul class="se-drift">${dr.map(r => `<li><span class="level warn">Drift</span><span>${esc(r.text)}.${r.learn && Learn.L && Learn.L[r.learn] ? ` <span class="small">Learn: ${Learn.term(r.learn, Learn.L[r.learn].title)}</span>` : ""}</span></li>`).join("")}</ul>
          <p class="small muted">The middle of the last 3 ${nouns} with the number against the middle of the first 3. It says the number slid, not why: the battery in, how hard the ${nouns} were and what was changed all move it.</p>` : "")
        + (all.length ? "" : `<div class="callout good small">No trouble in any of the season's ${n_(ms.length)}${sea.enabled_s ? ` (${mins(sea.enabled_s)} enabled)` : ""}. Still do the Post-flight checks: the logs can't see everything.</div>`)
        + group("Chronic: keeps coming back", 'data-tip="match.after-chronic"', chronic)
        + group("New", 'data-tip="match.after-new"', fresh)
        + (past.length ? `<details class="pm-more"${chronic.length + fresh.length ? "" : " open"}><summary data-tip="match.after-past">Once, or gone <span class="muted">${past.length}</span></summary>${list(past)}</details>` : "")
        + (dr.length ? "" : `<p class="small muted">No number slid over the season: each needs 6 ${nouns} with a value, and to move past its own step.</p>`)
        + leftOut()
        + (sea.unreadable && sea.unreadable.length ? `<p class="small warn-t">Couldn't read: ${esc(sea.unreadable.join("; "))}</p>` : "")
        + OWN_BTN;
      wireOwn();
      $$("[data-se]", body).forEach(b => b.onclick = () => (sOpen === +b.dataset.se && o.closeLabel ? close() : openSeason(+b.dataset.se)));
      if (sOpen != null && !all[sOpen]) close();
    }

    // What a season leaves out, and what it doesn't follow: said, not hidden.
    function leftOut() {
      const xs = [...(sea.left_out || []).map(x => "Left out: " + x), sea.not_followed].filter(Boolean);
      return xs.length ? `<details class="pm-more"><summary>What the season leaves out</summary><ul class="small">${xs.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>` : "";
    }

    // One trouble across the season, in the checklist's place: day by day, then what an issue shows.
    function openSeason(i) {
      const x = sea && (sea.issues || [])[i];
      if (!x || !o.detail) return;
      sOpen = i;
      open = null;
      const days = sea.days || [];
      const strip = `<p class="small">${x.seen === 1 ? "Seen" : "First seen"} ${at(x.first)}${x.seen > 1 ? `; last seen ${at(x.last)}` : ""}: in ${x.seen} of ${x.of} ${nouns}${x.times > x.seen ? `, ${x.times} times in all` : ""}.</p>
        <h3>Day by day <span class="small muted">oldest first</span></h3>
        <ul class="se-byday">${days.map((d, k) => `<li class="${x.days[k][0] ? "on" : ""}"><span><b>${esc(d.label)}</b>${d.event ? ` <span class="muted">${esc(d.event)}</span>` : ""}</span>
          <span class="se-bar" aria-hidden="true"><i style="width:${(100 * x.days[k][0] / Math.max(1, x.days[k][1])).toFixed(0)}%"></i></span>
          <span class="se-n">${x.days[k][0] ? `${x.days[k][0]} of ${x.days[k][1]}` : x.days[k][1] ? `none of ${x.days[k][1]}` : "couldn't show it"}</span></li>`).join("")}</ul>`;
      o.detail.innerHTML = detailHtml(x, strip, x.evidence_more ? `<p class="small muted">And ${n_(x.evidence_more)} before these: Recent shows any ${noun}'s own.</p>` : "");
      wireDetail(x);
      paintSeason();
      o.detail.scrollTop = 0;
      o.detail.focus({ preventScroll: true });
    }

    // Trends: each number log by log, the newest against the middle of the ones before it.
    function trendsHtml(ms, rows, head) {
      if (!rows.length) return `<p class="small">Nothing to follow yet: these logs carry no numbers Sloth Tune reads.</p>`;
      const row = r => `<li class="pm-trow t-${r.dir || "none"}" data-tip-text="${esc(r.label)}${r.unit ? ` (${esc(r.unit)})` : ""}, oldest to newest: ${r.values.map(v => v == null ? "not logged" : num(v)).join(", ")}.${r.dir ? ` The newest against the ${nouns} before it: ${esc((DIR[r.dir] || "").toLowerCase())}.` : " More or fewer is neither worse nor better by itself."}">
        <span class="pm-tl">${esc(r.label)}${r.unit ? ` <span class="muted">${esc(r.unit)}</span>` : ""}</span>
        <span class="pm-dir d-${r.dir || "none"}">${esc(DIR[r.dir] || "")}</span>
        ${r.values.map((v, i) => `<span class="pm-v${i === r.values.length - 1 ? " last" : ""}">${esc(num(v))}</span>`).join("")}</li>`;
      const motors = rows.filter(r => r.motor), robot = rows.filter(r => !r.motor);
      return `${head("oldest to newest", " pm-tcols")}<h4>The robot</h4><ul class="pm-list pm-tlist" style="--n:${ms.length}">${robot.map(row).join("")}</ul>
        <h4>Motors that changed</h4>${motors.length ? `<ul class="pm-list pm-tlist" style="--n:${ms.length}">${motors.map(row).join("")}</ul>`
          : `<p class="small muted">None: every motor's wiring, effort and heat held steady (or isn't logged).</p>`}
        <p class="small muted">Each number's newest ${noun} against the middle of the ones before it. A motor that held steady isn't listed.</p>`;
    }

    // Hits and jams: each one, newest log first, with what went wrong in the seconds after it.
    function acuteHtml(ms, ac) {
      const blind = rep.acute_blind || {}, seen = [["damage", "hard hits"], ["jam", "jams"]].filter(k => !blind[k[0]]);      // decision 604
      if (!ac.length && seen.length < 2) return `<div class="callout small">${seen.map(k => `No ${k[1]} in the last ${n_(ms.length)}. `).join("")}${Object.values(blind).map(esc).join(" ")}</div>`;
      if (!ac.length) return `<div class="callout good small">No hard hits or jams in the last ${n_(ms.length)}.</div>
        <p class="small muted">A hard hit: the robot lost speed in an instant without the driver asking. A jam: a mechanism or steering motor powered and pulling current, but not turning.</p>`;
      const by = {};
      ac.forEach(a => (by[a.match] = by[a.match] || []).push(a));
      return Object.keys(by).map(m => `<h4>${esc(m)} <span class="muted">${by[m].length}</span></h4><ul class="pm-acute">${by[m].map(a => `
        <li class="${a.suspect ? "sus" : ""}"><div class="pm-ah"><span class="level ${a.suspect ? "error" : a.kind === "jam" ? "warn" : "info"}">${a.suspect ? "Damage?" : a.kind === "jam" ? "Jam" : "Hit"}</span>
          <span class="small muted">${esc(a.when)}</span>${a.suspect ? `<button class="btn small" data-dmg="${esc((a.parts || []).slice(0, 3).join(", ") || "the robot")}">What to check</button>` : ""}</div>
          <p>${esc(a.text)}</p>${a.after && a.after.length ? `<p class="small bad-t">Then: ${esc(a.after.join("; "))}</p>` : ""}</li>`).join("")}</ul>`).join("")
        + `<p class="small muted">Something that goes wrong within 5 seconds of a hit or jam is marked Damage?: what was hit may be loose, bent or broken.</p>`;
    }

    // Alerts (decision 321): each Robot Health alert the robot raised, how many times it began in each
    // log and its trend; open one for when each began.
    function faultsHtml(ms, rows, head) {
      if (!rep.faults_logged) return `<p class="small">These ${nouns} don't carry the robot's alert counts: its Sloth Tune library is too old. Deploy the current robot library and the next ${nouns} will.</p>`;
      if (!rows.length) return `<div class="callout good small">The robot raised no alerts in the last ${n_(ms.length)}.</div>`;
      const row = (x, i) => {
        const [word, cls] = LEVEL[x.level] || LEVEL.warn;
        const on = frOpen.has(x.key);
        const times = ms.map((m, k) => (x.when[k] || []).length ? `<li><b>${esc(m.label)}</b>: ${esc(x.when[k].join(", "))}${x.on_at_end[k] ? ` <span class="warn-t">(still up when the log ended)</span>` : ""}</li>` : "").filter(Boolean).reverse().join("");
        return `<li><button class="pm-row${on ? " on" : ""}" data-fr="${i}" aria-expanded="${on}" data-tip="match.after-fault">
          <span class="level ${cls}">${word}</span><span class="pm-title">${esc(x.title)}</span>
          <span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>${cells(x, ms.length)}</button>
          ${on ? `<div class="pm-ftimes small"><p>${esc(x.trend_text || "")} When it began, newest ${noun} first:</p><ul>${times}</ul></div>` : ""}</li>`;
      };
      return `${head("times it began, oldest to newest")}<ul class="pm-list" style="--n:${ms.length}">${rows.map(row).join("")}</ul>
        <p class="small muted">The robot's own Robot Health alerts, as the drive team's dashboard showed them, counted in each ${noun}'s log. Red: broken at the time; yellow: it happened.</p>`;
    }

    function wireFaults(body) {
      $$("[data-fr]", body).forEach(b => b.onclick = () => {
        const x = (rep.faults || [])[+b.dataset.fr];
        if (!x) return;
        if (frOpen.has(x.key)) frOpen.delete(x.key); else frOpen.add(x.key);
        paintReport();
        const again = $(`[data-fr="${b.dataset.fr}"]`, o.panel);
        if (again) again.focus({ preventScroll: true });
      });
    }

    function wireAcute(body) {
      $$("[data-dmg]", body).forEach(b => b.onclick = () => {
        const i = (rep.issues || []).findIndex(x => x.key === "damage:" + b.dataset.dmg);
        if (i >= 0) openIssue(i);
      });
    }

    // ---------------------------------------------------------------- Compare autos (decision 322)
    // From DogLog Studio's "Compare autos": the same auto, match after match, on one field, scrubbed
    // through together, with the moment the runs first split. The list (which matches) is here; the
    // field, the scrub and what the split means open in the detail.
    const AC_COLORS = 8;
    const sideWord = s => s === "red" ? "red side" : s === "blue" ? "blue side" : "";

    async function loadAutos() {
      const p = new URLSearchParams({ source, n });
      if (source === "folder") p.set("folder", logFolder());
      if (apick) p.set("pick", apick.join("|"));
      aLoading = true;
      try { autos = await App.api("/api/postmatch/autos?" + p); } catch (e) { autos = { ok: false, error: String(e.message || e) }; }
      aLoading = false;
      if (!aField) {
        try { aField = await App.api("/api/field" + FieldMap.query()); } catch (e) { aField = { ok: false }; }
      }
      if (view !== "autos") return;
      paintReport();
      if (aOpen || !o.closeLabel) paintAutos();
    }

    // The matches, newest first, grouped by the auto each ran (when its log says) and its side.
    function autosList(body) {
      if (!autos) {
        body.innerHTML = `<p class="small muted">Reading each match's auto…</p>`;
        if (!aLoading) loadAutos();
        if (!o.closeLabel) paintAutos();
        return;
      }
      if (autos.ok === false) { body.innerHTML = `<p class="small bad-t">${esc(autos.error || "Couldn't read the autos.")}</p>`; return; }
      const ms = autos.matches || [], picked = new Set(autos.picked || []);
      const groups = [];
      ms.map((m, i) => ({ ...m, c: i % AC_COLORS })).reverse().forEach(m => {
        const k = m.ran ? `${m.auto || ""}|${m.alliance || ""}` : "\u0000";
        let g = groups.find(x => x.k === k);
        if (!g) groups.push(g = { k, auto: m.auto, side: m.alliance, ran: m.ran, ms: [] });
        g.ms.push(m);
      });
      groups.sort((a, b) => (a.ran === b.ran ? 0 : a.ran ? -1 : 1));
      const row = m => m.ran
        ? `<li><label class="ac-row" data-tip="match.after-auto-pick"><input type="checkbox" data-afile="${esc(m.name)}" data-tip="match.after-auto-pick"${picked.has(m.name) ? " checked" : ""}>
            <span class="ac-sw ac-c${m.c}" aria-hidden="true"></span><b>${esc(m.label)}</b><span class="small muted">${fmt(m.length_s, 1)} s of auto</span></label></li>`
        : `<li class="ac-none small"><b>${esc(m.label)}</b> <span class="muted">${esc(m.why || "")}</span></li>`;
      body.innerHTML = `<p class="small">${esc(autos.picked_why || "")}${apick ? ` <button class="btn small ac-auto" data-tip="match.after-auto-reset">Pick for me</button>` : ""}</p>`
        + groups.map((g, gi) => `<div class="ac-group"><h4 class="ac-gh"><span>${g.ran ? (g.auto ? `“${esc(g.auto)}”` : "Auto not named in the log") : "No auto to compare"}
            ${g.ran && g.side ? `<span class="small muted">${sideWord(g.side)}</span>` : ""} <span class="muted">${g.ms.length}</span></span>
            ${g.ran && g.ms.length > 1 ? `<button class="btn small" data-agroup="${gi}" data-tip="match.after-auto-group">Compare these</button>` : ""}</h4>
          <ul class="ac-list">${g.ms.map(row).join("")}</ul></div>`).join("")
        + (autos.named ? "" : `<p class="small muted">The robot can name its auto in the log: one line in <code>autonomousInit</code>, <code>AkLogging.recordAuto("the auto's name")</code>. Then the matches that ran it are grouped here by themselves.</p>`)
        + (o.closeLabel && !aOpen ? `<button class="btn primary small ac-show" data-tip="match.after-auto-show">Show the paths on the field</button>` : "")
        + (autos.unreadable && autos.unreadable.length ? `<p class="small warn-t">Couldn't read: ${esc(autos.unreadable.join("; "))}</p>` : "");
      const pickNow = names => { apick = names; aT = 0; autos = { ...autos, picked: names }; if (o.closeLabel && !aOpen) openAutos(); loadAutos(); };
      $$("[data-afile]", body).forEach(c => c.onchange = () => pickNow($$("[data-afile]", body).filter(x => x.checked).map(x => x.dataset.afile)));
      $$("[data-agroup]", body).forEach(b => b.onclick = () => pickNow(groups[+b.dataset.agroup].ms.filter(m => m.ran).map(m => m.name).reverse()));
      const r = $(".ac-auto", body);
      if (r) r.onclick = () => { apick = null; aT = 0; loadAutos(); };
      const s = $(".ac-show", body);
      if (s) s.onclick = () => openAutos();
    }

    // The timeline (decision 440): one log as what the robot was doing, its problems on the same clock
    // (timeline.js draws it, activity.py reads it). The list picks the log; the detail shows it.
    async function loadTime() {
      const p = new URLSearchParams({ source, n });
      if (source === "folder") p.set("folder", logFolder());
      if (tFile) p.set("file", tFile);
      const asked = tFile;
      tLoading = true;
      paintTime();
      let got;
      try { got = await App.api("/api/postmatch/activity?" + p); } catch (e) { got = { ok: false, error: String(e.message || e) }; }
      tLoading = false;
      if (asked !== tFile) { if (view === "time") loadTime(); return; }   // another log was picked meanwhile
      act = got.ok === false ? { ...got, name: asked } : got;
      if (view === "time") paintTime();
    }

    function timeList(body, ms) {
      const newest = [...ms].reverse();
      if (!tFile || !newest.some(m => m.name === tFile)) tFile = newest[0].name;
      if ((!act || act.name !== tFile) && !tLoading) loadTime();
      const mins = s => s >= 90 ? `${Math.round(s / 60)} min` : `${Math.round(s || 0)} s`;
      body.innerHTML = `<p class="small">${rep.ds_only
        ? "One Driver Station session at a time: the mode, the battery, the roboRIO and the link, with every drop, freeze, error and warning on the same clock. Commands, motors and buttons are in the robot's own match log. Pick the session."
        : `One ${noun} at a time: what the robot was doing, with its errors and warnings on the same clock. Pick the ${noun}.`}</p>
        <ul class="tl-pick">${newest.map(m => `<li><button class="tl-pickb${m.name === tFile ? " on" : ""}" data-tfile="${esc(m.name)}" aria-pressed="${m.name === tFile}" data-tip="match.after-time-pick">
          <b>${esc(m.label)}</b><span class="small">${rep.ds_only ? `${mins(m.duration_s)} connected, ${mins(m.enabled_s)} enabled`
            : (m.events ? `${m.events} event${m.events === 1 ? "" : "s"} logged` : "nothing logged as wrong") + (m.simulated ? ", simulator" : "")}</span></button></li>`).join("")}</ul>
        ${o.closeLabel && !tOpen ? `<button class="btn primary small tl-show" data-tip="match.after-time-show">Show the timeline</button>` : ""}`;
      $$("[data-tfile]", body).forEach(b => b.onclick = () => {
        tFile = b.dataset.tfile;
        if (o.closeLabel && !tOpen) openTime(); else { paintReport(); paintTime(); }
      });
      const s = $(".tl-show", body);
      if (s) s.onclick = () => openTime();
    }

    function openTime() {
      if (!o.detail) return;
      open = null;
      tOpen = true;
      if (o.onOpen) o.onOpen();
      paintTime();
      paintReport();
    }

    function closeTime() {
      tOpen = false;
      if (o.onClose) o.onClose();
      paintEmptyDetail();
    }

    function paintTime() {
      if (!o.detail || view !== "time") return;
      if (!o.closeLabel) tOpen = true;   // the shop's detail is always in view: it now shows the timeline
      if (!tOpen) return;
      const xb = o.closeLabel ? `<button class="btn small pmd-x" data-tip="match.after-close">${esc(o.closeLabel)}</button>` : "";
      const m = ((rep && rep.matches) || []).find(x => x.name === tFile);
      const head = `<div class="pmd-top">${xb}</div><h2 id="${o.key}-dh">Timeline${m ? `: ${esc(m.label)}` : ""}</h2>`;
      const mine = act && act.name === tFile;
      if (tLoading || !mine) {
        o.detail.innerHTML = `${head}<p class="small muted" role="status">Reading the log: a few seconds, the first time.</p>`;
      } else if (act.ok === false) {
        o.detail.innerHTML = `${head}<p class="small bad-t">${esc(act.error || "Couldn't read that log.")}</p>`;
      } else {
        o.detail.innerHTML = `${head}${act.simulated ? `<p class="small muted">A simulator wrote this log: its motors, battery and CAN bus are the simulator's.</p>` : ""}<div class="tl-host"></div>`;
        Timeline.mount($(".tl-host", o.detail), act, { key: o.key + "-tl" });
      }
      const x = $(".pmd-x", o.detail);
      if (x) x.onclick = () => { closeTime(); paintReport(); };
    }

    function openAutos() {
      if (!o.detail) return;
      open = null;
      aOpen = true;
      if (o.onOpen) o.onOpen();
      paintAutos();
      paintReport();
    }

    function closeAutos() {
      stopPlay();
      aOpen = false;
      aDraw = null;
      if (o.onClose) o.onClose();
      paintEmptyDetail();
    }

    const CAVEAT = "Where the robot thought it was: its odometry, with the camera's corrections if its code blends them in. "
      + "Path following steers by this same estimate, so runs can line up here while the real robot stopped in different places: "
      + "if these agree but the auto still misses, the error is in the odometry itself (wheel slip, the wheel's size, the gyro).";

    function paintAutos() {
      if (!o.detail) return;
      stopPlay();
      aDraw = null;
      if (!o.closeLabel) aOpen = true;   // the shop's detail is always in view: it now shows the autos
      const A = autos, head = `<h2 id="${o.key}-dh">Compare autos</h2>`;
      const xb = o.closeLabel ? `<button class="btn small pmd-x" data-tip="match.after-close">${esc(o.closeLabel)}</button>` : "";
      if (!A || A.ok === false) {
        o.detail.innerHTML = `<div class="pmd-top">${xb}</div>${head}<p class="small muted">${A ? esc(A.error || "") : "Reading each match's auto…"}</p>`;
        wireAutos();
        return;
      }
      const tr = traces(), v = A.verdict || {}, len = autoLen();
      aT = Math.min(aT, len);
      const names = [...new Set(tr.map(m => m.auto).filter(Boolean))];
      const left = A.split && A.split.left;
      const learn = (v.learn || []).filter(id => Learn.L && Learn.L[id]).map(id => Learn.term(id, Learn.L[id].title)).join(" · ");
      const tone = { together: "good", pick: "info", start: "warn", late: "warn", heading: "warn" }[v.kind] || "info";
      o.detail.innerHTML = `<div class="pmd-top">${A.split ? `<span class="level warn">Split</span><span class="small muted">at ${fmt(A.split.t, 1)} s into auto</span>`
          : tr.length > 1 && v.kind === "together" ? `<span class="level ok">Together</span>` : ""}${xb}</div>
        <h2 id="${o.key}-dh">Compare autos${names.length === 1 ? `: “${esc(names[0])}”` : ""}</h2>
        <div class="callout ${tone} small ac-verdict"><b>${esc(v.headline || "")}</b></div>
        ${(A.warn || []).map(w => `<p class="small warn-t">${esc(w)}</p>`).join("")}
        ${tr.length ? `<div class="ac-map"><svg class="field-svg ac-field" role="img" aria-label="Each picked match's auto path on the field, one color each"></svg></div>
          <div class="ac-legend">${tr.map(m => `<span class="ac-key"><span class="ac-sw ac-c${m.c}" aria-hidden="true"></span>${esc(m.label)}${m.label === left ? ` <b class="bad-t">left the others</b>` : ""}</span>`).join("")}
            ${tr.length > 1 ? `<span class="small muted">Paths that agree lie on top of each other.</span>` : ""}</div>
          <div class="ac-scrub">
            <button class="btn small ac-play" data-tip="match.after-auto-play" aria-pressed="false">Play</button>
            <input type="range" class="ac-t" min="0" max="${len}" step="${A.dt}" value="${aT}" aria-label="Seconds into auto" data-tip="match.after-auto-scrub">
            <span class="ac-now"></span>
            <button class="btn small ac-zoom" data-tip="match.after-auto-zoom" aria-pressed="${!aZoom}">${aZoom ? "Whole field" : "Zoom to the paths"}</button>
          </div>
          <svg class="ac-gap" data-tip="match.after-auto-gap" role="img" aria-label="How far apart the runs were, second by second through auto"></svg>` : ""}
        <div class="pmd-cols">
          <div>${v.means ? `<h3>What it means</h3><p>${esc(v.means)}</p>` : ""}
            ${(v.look || []).length ? `<h3>What to look at</h3><ul class="pmd-where">${v.look.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</div>
          <div><h3>What these paths are</h3><p class="small">${esc(CAVEAT)}</p>
            <p class="small muted">A split is the first moment two runs are ${esc(String(A.split_in))} in or more apart for ${fmt(0.3, 1)} s: past the inch or so odometry wanders run to run, and about what misses a target.</p>
            ${learn ? `<p class="small">Learn: ${learn}</p>` : ""}
            ${o.symptom ? `<button class="btn small ac-tr" data-tip="match.after-auto-trouble">Troubleshoot: autos end in the wrong place</button>` : ""}</div>
        </div>`;
      wireAutos();
      drawAutos();
    }

    // The picked matches with their paths and colors (a color per match in the list, so it keeps it).
    function traces() {
      const ms = (autos && autos.matches) || [];
      return ((autos && autos.picked) || []).map(nm => {
        const i = ms.findIndex(m => m.name === nm);
        return i < 0 || !ms[i].ran ? null : { ...ms[i], c: i % AC_COLORS };
      }).filter(Boolean);
    }
    const autoLen = () => Math.max(0, ...traces().map(m => (m.points.length - 1) * autos.dt));

    function wireAutos() {
      const d = o.detail, on = (s, f) => { const e = $(s, d); if (e) e.onclick = f; };
      on(".pmd-x", () => { closeAutos(); paintReport(); });
      on(".ac-play", () => (aPlay ? stopPlay() : play()));
      on(".ac-zoom", () => { aZoom = !aZoom; paintAutos(); });
      on(".ac-tr", () => o.symptom("auto_inaccurate"));
      const t = $(".ac-t", d);
      if (t) t.oninput = () => { stopPlay(); setT(+t.value); };
      const g = $(".ac-gap", d);
      if (g) {
        const seek = e => { const r = g.getBoundingClientRect(), G = aDraw && aDraw.gap; if (!G) return; stopPlay(); setT(G.tAt(e.clientX - r.left)); };
        g.onpointerdown = e => { seek(e); g.setPointerCapture(e.pointerId); };
        g.onpointermove = e => { if (e.buttons) seek(e); };
      }
    }

    function drawAutos() {
      const svg = $(".ac-field", o.detail);
      if (!svg) return;
      const f = aField && aField.ok !== false && aField.length ? aField : { length: 16.54, width: 8.07, tags: [] };
      const T = FieldMap.base(svg, f), E = FieldMap.el, tr = traces();
      const W = svg.clientWidth || 600, H = svg.clientHeight || 300;
      let vb = [0, 0, T.w, T.h];
      if (aZoom && tr.length) {
        const xs = tr.flatMap(m => m.points.map(p => T.sx(p[0]))), ys = tr.flatMap(m => m.points.map(p => T.sy(p[1])));
        const pad = 0.75 * T.k;
        let x0 = Math.min(...xs) - pad, x1 = Math.max(...xs) + pad, y0 = Math.min(...ys) - pad, y1 = Math.max(...ys) + pad;
        let bw = x1 - x0, bh = y1 - y0;
        const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, r = W / H;
        if (bw / bh < r) bw = bh * r; else bh = bw / r;
        vb = [cx - bw / 2, cy - bh / 2, bw, bh];
      }
      svg.setAttribute("viewBox", vb.map(x => x.toFixed(1)).join(" "));
      const upp = Math.max(vb[2] / W, vb[3] / H);   // picture units per screen pixel
      const pts = m => m.points.map(p => `${T.sx(p[0]).toFixed(1)},${T.sy(p[1]).toFixed(1)}`).join(" ");
      tr.forEach(m => E("polyline", { points: pts(m), class: "ac-halo" }, svg));
      tr.forEach(m => {
        E("polyline", { points: pts(m), class: `ac-path ac-c${m.c}` }, svg);
        E("circle", { cx: T.sx(m.points[0][0]), cy: T.sy(m.points[0][1]), r: 5 * upp, class: `ac-start ac-c${m.c}` }, svg);
      });
      const S = autos.split, dt = autos.dt;
      if (S) {
        const i = Math.round(S.t / dt);
        const at = tr.map(m => m.points[Math.min(i, m.points.length - 1)]);
        at.forEach(p => E("circle", { cx: T.sx(p[0]), cy: T.sy(p[1]), r: 9 * upp, class: "ac-split" }, svg));
        const top = at.reduce((a, b) => (T.sy(b[1]) < T.sy(a[1]) ? b : a));
        const lab = E("text", { x: T.sx(top[0]), y: T.sy(top[1]) - 16 * upp, "font-size": 13 * upp, "text-anchor": "middle", class: "ac-split-t" }, svg);
        lab.textContent = `Split, ${fmt(S.t, 1)} s`;
      }
      const bots = tr.map(m => {
        const g = E("g", { class: `ac-bot ac-c${m.c}` }, svg);
        E("line", { x1: 0, y1: 0, x2: 16 * upp, y2: 0 }, g);
        E("circle", { r: 6 * upp }, g);
        return { g, m };
      });
      aDraw = { T, bots, gap: drawGap() };
      setT(aT);
    }

    // How far apart the runs were, second by second, against the split's 6 in: where it climbs is where they part.
    function drawGap() {
      const g = $(".ac-gap", o.detail);
      if (!g) return null;
      const E = FieldMap.el, W = g.clientWidth || 600, H = 64, L = 8, R = 8, top = 6, bot = 18;
      const gaps = autos.gaps_in || [], dt = autos.dt, tmax = Math.max(dt, autoLen());
      const vals = gaps.filter(x => x != null), lim = autos.split_in || 6;
      const ymax = Math.max(lim * 2, ...vals) * 1.1;
      const X = t => L + (W - L - R) * t / tmax, Y = v => top + (H - top - bot) * (1 - v / ymax);
      g.setAttribute("viewBox", `0 0 ${W} ${H}`);
      g.innerHTML = "";
      E("line", { x1: L, x2: W - R, y1: Y(0), y2: Y(0), class: "ac-g-axis" }, g);
      E("line", { x1: L, x2: W - R, y1: Y(lim), y2: Y(lim), class: "ac-g-lim" }, g);
      const tl = E("text", { x: W - R, y: Y(lim) - 3, "text-anchor": "end", class: "ac-g-t" }, g);
      tl.textContent = `${lim} in apart`;
      let d = "";
      gaps.forEach((v, i) => { if (v != null) d += `${d && gaps[i - 1] != null ? "L" : "M"}${X(i * dt).toFixed(1)},${Y(v).toFixed(1)}`; });
      E("path", { d, class: "ac-g-line" }, g);
      if (autos.split) E("line", { x1: X(autos.split.t), x2: X(autos.split.t), y1: top, y2: Y(0), class: "ac-g-split" }, g);
      const t0 = E("text", { x: L, y: H - 4, class: "ac-g-t" }, g); t0.textContent = "0 s";
      const t1 = E("text", { x: W - R, y: H - 4, "text-anchor": "end", class: "ac-g-t" }, g); t1.textContent = `${fmt(tmax, 1)} s into auto`;
      const cur = E("line", { y1: top - 4, y2: Y(0) + 2, class: "ac-g-now" }, g);
      return { cur, X, tAt: x => Math.max(0, Math.min(tmax, (x - L) / (W - L - R) * tmax)) };
    }

    function setT(t) {
      aT = t;
      const D = aDraw;
      if (!D) return;
      const dt = autos.dt, i = Math.round(t / dt);
      D.bots.forEach(({ g, m }) => {
        const k = Math.min(i, m.points.length - 1), p = m.points[k];
        g.setAttribute("transform", `translate(${D.T.sx(p[0]).toFixed(1)} ${D.T.sy(p[1]).toFixed(1)}) rotate(${-p[2]})`);
        g.classList.toggle("ended", i > m.points.length - 1);
      });
      const r = $(".ac-t", o.detail);
      if (r && +r.value !== t) r.value = String(t);
      const gap = (autos.gaps_in || [])[i];
      const now = $(".ac-now", o.detail);
      if (now) now.textContent = `${fmt(t, 1)} s` + (gap != null ? ` · ${gap >= 24 ? `${fmt(gap / 12, 1)} ft` : `${fmt(gap, gap < 10 ? 1 : 0)} in`} apart` : "");
      if (D.gap) { const x = D.gap.X(Math.min(t, autoLen())); D.gap.cur.setAttribute("x1", x); D.gap.cur.setAttribute("x2", x); }
    }

    function play() {
      const len = autoLen();
      if (!aDraw || len <= 0) return;
      if (aT >= len - 1e-6) aT = 0;
      let last = performance.now();
      const b = $(".ac-play", o.detail);
      if (b) { b.textContent = "Pause"; b.setAttribute("aria-pressed", "true"); }
      const step = now => {
        setT(Math.min(len, aT + (now - last) / 1000));
        last = now;
        if (aT >= len) { stopPlay(); return; }
        aPlay = requestAnimationFrame(step);
      };
      aPlay = requestAnimationFrame(step);
    }

    function stopPlay() {
      if (aPlay) cancelAnimationFrame(aPlay);
      aPlay = 0;
      const b = o.detail && $(".ac-play", o.detail);
      if (b) { b.textContent = "Play"; b.setAttribute("aria-pressed", "false"); }
    }

    // Redrawn at its new size: the markers are sized in screen pixels.
    let resizeT = 0;
    window.addEventListener("resize", () => { clearTimeout(resizeT); resizeT = setTimeout(() => { if (aDraw && view === "autos") drawAutos(); }, 150); });
    App.on("fieldkey", () => { aField = null; });

    function paintEmptyDetail() {
      if (!o.detail || o.closeLabel) return;
      o.detail.innerHTML = `<h2 id="${o.key}-dh">The issue you pick</h2><p class="small muted">Pick an issue on the left: its evidence, ${noun} by ${noun},
        where on the robot to look, and its possible causes with the check and the fix for each show here.</p>`;
    }

    function openIssue(i, quiet) {
      const x = rep && (rep.issues || [])[i];
      if (!x || !o.detail) return;
      if (aOpen) { stopPlay(); aOpen = false; aDraw = null; }
      open = i;
      sOpen = null;
      const ms = rep.matches;
      o.detail.innerHTML = detailHtml(x, x.counts ? `<div class="pmd-strip" style="--n:${ms.length}">${x.counts.map((_, k) => `<span class="pm-c${cell(x, k).cls}">${cell(x, k).text}</span><span class="pmd-ml">${esc(short(ms[k].label))}</span>`).join("")}</div>` : "", "");
      wireDetail(x);
      paintReport();
      o.detail.scrollTop = 0;
      if (!quiet) o.detail.focus({ preventScroll: true });
    }

    // An issue in the detail: its counts (``strip``: match by match, or day by day), what it means, where
    // to look, its evidence (``after``: what follows it) and its causes.
    function detailHtml(x, strip, after) {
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
      // Decision 427: the measurements behind a finding, as a table (every SPARK's missing frames).
      const tbl = x.table ? `<h3>${esc(x.table.title || "The measurements")}</h3>
        <div class="tblwrap"><table class="t"><thead><tr>${x.table.head.map(h => `<th>${esc(h)}</th>`).join("")}</tr></thead>
        <tbody>${x.table.rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
        ${x.table.note ? `<p class="small muted">${esc(x.table.note)}</p>` : ""}${x.table.map ? gapMapHtml(x.table.map) : ""}` : "";
      return `<div class="pmd-top"><span class="level ${cls}">${word}</span><span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>
          ${x.worst ? `<span class="small muted">${esc(x.worst)}</span>` : ""}${o.closeLabel ? `<button class="btn small pmd-x" data-tip="match.after-close">${esc(o.closeLabel)}</button>` : ""}</div>
        <h2 id="${o.key}-dh">${esc(x.title)}</h2>
        ${x.counts ? strip : ""}<p class="small">${esc(x.trend_text || "")}</p>${x.counts ? "" : strip}
        <div class="pmd-cols">
          <div><h3>What it means</h3><p>${esc(x.what || "")}</p>
            ${x.where && x.where.length ? `<h3>Where to look</h3><ul class="pmd-where">${x.where.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
            ${x.reorder ? `<div class="row"><button class="btn small pmd-order" data-tip="match.after-order">Fix the order from this</button></div>` : ""}
            <h3>The evidence <span class="small muted">newest ${noun} first</span></h3>${ev}${after}</div>
          <div>${causes ? `<h3>Possible causes <span class="small muted">most likely first</span></h3><ol class="pmd-causes">${causes}</ol>` : ""}
            ${learn ? `<p class="small">Learn: ${learn}</p>` : ""}
            ${x.symptom && o.symptom ? `<button class="btn small pmd-tr">Troubleshoot it step by step</button>` : ""}</div>
        </div>${tbl}`;
    }

    // Decision 445: when each SPARK's frames went missing through the newest log. A line is frames
    // arriving and a mark is a gap, so a gap is a place and a time and not only a count.
    function gapMapHtml(m) {
      const rows = m.rows || [], H = 16, h = rows.length * H + 18;
      const at = v => (25 + 74 * Math.max(0, Math.min(1, v))).toFixed(2);
      const marks = rows.map((r, i) => `<text x="0" y="${i * H + 12}" class="fg-n">${esc(r.name)}</text>
        <line x1="25%" x2="99%" y1="${i * H + 8}" y2="${i * H + 8}" class="fg-line"/>`
        + r.gaps.map(([t, s]) => `<rect x="${at(t / m.span_s)}%" y="${i * H + 3}" width="${Math.max(0.4, 74 * s / m.span_s).toFixed(2)}%" height="10" class="fg-gap"/>`).join("")).join("");
      const total = rows.reduce((a, r) => a + r.gaps.length, 0);
      return `<h3>When the frames went missing <span class="small muted">${esc(m.file)}</span></h3>
        <svg class="fg-map" width="100%" height="${h}" role="img" aria-label="${total} gap${total === 1 ? "" : "s"} across ${rows.length} SPARK${rows.length === 1 ? "" : "s"} over ${fmt(m.span_s, 0)} seconds">${marks}
        <text x="25%" y="${h - 3}" class="fg-n">0 s</text><text x="99%" y="${h - 3}" text-anchor="end" class="fg-n">${fmt(m.span_s, 0)} s</text></svg>
        <p class="small muted">A line is frames arriving; a mark is a gap of ${m.min_frames} frames or more. Marks one above another are one moment on the cable.</p>`;
    }

    function wireDetail(x) {
      if (o.onOpen) o.onOpen();
      const xb = $(".pmd-x", o.detail);
      if (xb) xb.onclick = close;
      const ob = $(".pmd-order", o.detail);
      if (ob) ob.onclick = () => Wiring.fixOrder(x.reorder);   // decision 507
      const tb = $(".pmd-tr", o.detail);
      // Decision 505: on the check this problem's evidence points at, with what the logs saw beside it.
      if (tb) tb.onclick = () => o.symptom(x.symptom, x.check ? { check: x.check, said: x.title + (x.worst ? ` (${x.worst})` : "") } : null);
    }

    function close() {
      const was = open, wasS = sOpen;
      open = null;
      sOpen = null;
      tOpen = false;
      if (o.onClose) o.onClose();
      paintEmptyDetail();
      paintReport();
      const b = wasS != null ? $(`[data-se="${wasS}"]`, o.panel) : was != null ? $(`[data-pm="${was}"]`, o.panel) : null;
      if (b) b.focus({ preventScroll: true });
    }

    // The log folder, browsed for on this laptop (App.pickFolder). One folder for every place that
    // reads logs: Runs, Build quality, Wiring and both checkers.
    async function pick() {
      const f = await App.pickFolder(logFolder(), "Find the robot's logs");
      if (!f) return;
      try { localStorage.setItem("slothtune.logfolder", f); } catch (e) { /* storage blocked */ }
      rep = null; sea = null; msg = ""; close(); paint();
    }

    // The logs come off a robot that is connected and disabled: at most every 2 minutes by itself,
    // and never while it is enabled (the server refuses that too).
    function maybeAutoPull() {
      if (!o.active() || source !== "robot" || busy) return;
      const live = (App.live || {}).live;
      if (!App.connected() || !live || live.mode !== "DISABLED" || Date.now() - lastPull < 120000) return;
      pull();
    }

    async function pull() {
      busy = true;
      lastPull = Date.now();
      status("Finding the robot…");
      const pb = q(".lc-pull");
      if (pb) pb.disabled = true;
      let r;
      try { r = await App.api("/api/postmatch/pull", { n, typed: (($("#team") || {}).value || "").trim() }); } catch (e) { r = { ok: false, error: String(e.message || e) }; }
      if (!r.ok) { busy = false; if (pb) pb.disabled = false; status(esc(r.error || "Couldn't reach the robot."), "warn-t"); return; }
      watchPull();
    }

    function watchPull() {
      clearTimeout(poll);
      poll = setTimeout(async () => {
        let p = {};
        try { p = (await App.api("/api/postmatch/pull")).pull || {}; } catch (e) { p = { state: "error", error: String(e.message || e) }; }
        if (p.state === "finding" || p.state === "pulling") {
          status(p.file ? `Copying ${esc(p.file)} from the robot: ${p.total ? Math.round(100 * p.done / p.total) : 0}% of ${fmt((p.total || 0) / 1e6, 1)} MB. Keep it on.`
            : "Copying the logs from the robot…");
          watchPull();
          return;
        }
        busy = false;
        const pb = q(".lc-pull");
        if (pb) pb.disabled = false;
        if (p.state === "error") { status(esc(p.error || "The copy failed."), "warn-t"); return; }
        msg = (p.result || {}).message || "";
        rep = null;
        sea = null;
        if (scope === "season") await loadSeason(); else await load();
      }, 700);
    }

    let last = 0;
    App.on("live", () => {
      const now = Date.now();
      if (now - last < 1000) return;
      last = now;
      maybeAutoPull();
    });

    return { paint, reset: () => { rep = null; autos = null; sea = null; act = null; },
      close: () => { if (aOpen) { closeAutos(); paintReport(); } else if (tOpen) { closeTime(); paintReport(); } else close(); },
      isOpen: () => open != null || aOpen || tOpen || sOpen != null };
  }

  return { create };
})();
