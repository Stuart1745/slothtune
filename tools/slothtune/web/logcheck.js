// The log checker (decision 310): the robot's last logs read for what needs fixing. Each trouble with
// how often it came in each log, its trend, its evidence and where that came from, where to look, and
// its causes, common first; the robot's numbers log by log (Trends); every hard hit and jam with what
// went wrong right after it (Hits and jams); every Robot Health alert the robot raised, when each began
// and its trend (Alerts, decision 321). The logs come off the robot by themselves when it is
// connected and disabled. One checker, two places: Match checks' Post-flight (after a match) and
// Troubleshoot's From the logs (in the shop). Each place mounts its own:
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
    let source = kept("source", "robot"), n = +kept("n", "5") || 5, view = kept("view", "fix");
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
          <label class="small" data-tip="match.after-n">Last <select class="lc-n"><option>3</option><option>5</option><option>8</option><option>12</option></select> ${nouns}</label>
        </div>
        <p class="small muted pm-status lc-status" role="status" aria-live="polite"></p>
        <div class="seg pm-views" role="group" aria-label="Show">
          <button data-view="fix" data-tip="match.after-view-fix">To fix <span class="pm-vn" data-vn="fix"></span></button>
          <button data-view="trends" data-tip="match.after-view-trends">Trends <span class="pm-vn" data-vn="trends"></span></button>
          <button data-view="acute" data-tip="match.after-view-acute">Hits and jams <span class="pm-vn" data-vn="acute"></span></button>
          <button data-view="faults" data-tip="match.after-view-faults">Alerts <span class="pm-vn" data-vn="faults"></span></button>
        </div>
        <div class="lc-body"></div>`;
      $$("[data-src]", o.panel).forEach(b => b.onclick = () => { source = b.dataset.src; store("source", source); rep = null; msg = ""; close(); paint(); });
      $$("[data-view]", o.panel).forEach(b => b.onclick = () => { view = b.dataset.view; store("view", view); paint(); });
      q(".lc-n").onchange = e => { n = +e.target.value || 5; store("n", String(n)); rep = null; close(); paint(); };
      q(".lc-pull").onclick = () => pull();
      q(".lc-pick").onclick = () => pick();
      o.panel.addEventListener("keydown", e => { if (e.key === "Escape" && open != null && o.closeLabel) { e.stopPropagation(); close(); } });
      if (o.detail) o.detail.addEventListener("keydown", e => { if (e.key === "Escape" && open != null && o.closeLabel) { e.stopPropagation(); close(); } });
    }

    function paint() {
      if (!q(".lc-body")) shell();
      $$("[data-src]", o.panel).forEach(b => { const on = b.dataset.src === source; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
      $$("[data-view]", o.panel).forEach(b => { const on = b.dataset.view === view; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
      q(".lc-n").value = String(n);
      q(".lc-pull").hidden = source !== "robot";
      q(".lc-pick").hidden = source !== "folder";
      q(".lc-pick").textContent = logFolder() ? "Change folder…" : "Choose folder…";
      if (!rep && !loading) load(); else paintReport();
    }

    async function load() {
      const p = new URLSearchParams({ source, n, noun });
      if (source === "folder") {
        if (!logFolder()) { rep = null; paintReport(); return; }
        p.set("folder", logFolder());
      }
      loading = true;
      paintReport();
      try { rep = await App.api("/api/postmatch?" + p); } catch (e) { rep = { ok: false, error: String(e.message || e) }; }
      loading = false;
      const k = rep && rep.ok !== false ? (rep.matches || []).length : 0;
      if (o.onRead) o.onRead(k ? `the last ${n_(k)}` : null);
      paintReport();
      if (o.autoOpen && open == null && rep && rep.ok !== false) {
        const first = (rep.issues || []).findIndex(x => x.trend !== "gone");
        if (first >= 0) openIssue(first, true); else paintEmptyDetail();
      }
    }

    function cells(counts, k) {
      if (!counts) return `<span class="pm-across" style="grid-column: span ${k}">across the logs</span>`;
      return counts.map((c, i) => `<span class="pm-c${c ? " on" : ""}" aria-label="${esc(rep.matches[i].label)}: ${c || "none"}">${c || ""}</span>`).join("");
    }

    function issueRow(x, i) {
      const [word, cls] = LEVEL[x.level] || LEVEL.warn;
      return `<li><button class="pm-row${open === i ? " on" : ""}" data-pm="${i}" aria-expanded="${open === i}" data-tip="match.after-issue">
        <span class="level ${cls}">${word}</span><span class="pm-title">${esc(x.title)}</span>
        <span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>${cells(x.counts, rep.matches.length)}</button></li>`;
    }

    function paintReport() {
      const body = q(".lc-body");
      if (!body) return;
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
      if (!busy) status(ms.length ? `${n_(ms.length)} read, ${esc(ms[0].label)} to ${esc(ms[ms.length - 1].label)}, from ${from}.${msg ? " " + esc(msg) : ""}` : (msg ? esc(msg) : ""));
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
      const head = (lead, cls) => `<div class="pm-cols${cls || ""}" style="--n:${ms.length}" aria-hidden="true"><span></span><span class="small muted">${lead}</span><span></span>
        ${ms.map(m => `<span class="pm-mh">${esc(short(m.label))}</span>`).join("")}</div>`;
      if (view === "trends") { body.innerHTML = trendsHtml(ms, tr, head); return; }
      if (view === "acute") { body.innerHTML = acuteHtml(ms, ac); wireAcute(body); return; }
      if (view === "faults") { body.innerHTML = faultsHtml(ms, fr, head); wireFaults(body); return; }
      const group = (title, tip, xs) => xs.length ? `<h4 ${tip}>${title} <span class="muted">${xs.length}</span></h4>
        <ul class="pm-list" style="--n:${ms.length}">${xs.map(x => issueRow(x, idx(x))).join("")}</ul>` : "";
      const clean = rep.clean || [], cant = rep.cant_see || [];
      body.innerHTML = (all.length ? head("oldest to newest") : `<div class="callout good small">Nothing to fix from the last ${n_(ms.length)}. ${o.shop ? "Still look and touch: the logs can't see everything." : "Still do the Post-flight checks: the logs can't see everything."}</div>`)
        + group(o.shop ? "Fix these first" : "Fix before the next match", 'data-tip="match.after-fix"', fix)
        + group("Keep an eye on", 'data-tip="match.after-watch"', watch)
        + group("Gone lately", 'data-tip="match.after-gone"', gone)
        + (clean.length ? `<details class="pm-more"><summary>Checked and clean <span class="muted">${clean.length}</span></summary><ul class="small">${clean.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>` : "")
        + (cant.length ? `<details class="pm-more"><summary>What the logs can't see</summary><ul class="small">${cant.map(c => `<li>${esc(c)}</li>`).join("")}</ul></details>` : "")
        + (rep.unreadable && rep.unreadable.length ? `<p class="small warn-t">Couldn't read: ${esc(rep.unreadable.join("; "))}</p>` : "");
      $$("[data-pm]", body).forEach(b => b.onclick = () => (open === +b.dataset.pm && o.closeLabel ? close() : openIssue(+b.dataset.pm)));
      if (open != null && !all[open]) close();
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
      if (!rep.faults_logged) return `<p class="small">These ${nouns} don't carry the robot's alert counts: robot code from before decision 321. Deploy the current robot library and the next ${nouns} will.</p>`;
      if (!rows.length) return `<div class="callout good small">The robot raised no alerts in the last ${n_(ms.length)}.</div>`;
      const row = (x, i) => {
        const [word, cls] = LEVEL[x.level] || LEVEL.warn;
        const on = frOpen.has(x.key);
        const times = ms.map((m, k) => (x.when[k] || []).length ? `<li><b>${esc(m.label)}</b>: ${esc(x.when[k].join(", "))}${x.on_at_end[k] ? ` <span class="warn-t">(still up when the log ended)</span>` : ""}</li>` : "").filter(Boolean).reverse().join("");
        return `<li><button class="pm-row${on ? " on" : ""}" data-fr="${i}" aria-expanded="${on}" data-tip="match.after-fault">
          <span class="level ${cls}">${word}</span><span class="pm-title">${esc(x.title)}</span>
          <span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>${cells(x.counts, ms.length)}</button>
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

    function paintEmptyDetail() {
      if (!o.detail || o.closeLabel) return;
      o.detail.innerHTML = `<h2 id="${o.key}-dh">The issue you pick</h2><p class="small muted">Pick an issue on the left: its evidence, ${noun} by ${noun},
        where on the robot to look, and its possible causes with the check and the fix for each show here.</p>`;
    }

    function openIssue(i, quiet) {
      const x = rep && (rep.issues || [])[i];
      if (!x || !o.detail) return;
      open = i;
      const ms = rep.matches;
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
      o.detail.innerHTML = `<div class="pmd-top"><span class="level ${cls}">${word}</span><span class="pm-trend t-${x.trend}">${esc(TREND[x.trend] || "")}</span>
          ${x.worst ? `<span class="small muted">${esc(x.worst)}</span>` : ""}${o.closeLabel ? `<button class="btn small pmd-x" data-tip="match.after-close">${esc(o.closeLabel)}</button>` : ""}</div>
        <h2 id="${o.key}-dh">${esc(x.title)}</h2>
        ${x.counts ? `<div class="pmd-strip" style="--n:${ms.length}">${x.counts.map((c, k) => `<span class="pm-c${c ? " on" : ""}">${c || ""}</span><span class="pmd-ml">${esc(short(ms[k].label))}</span>`).join("")}</div>` : ""}
        <p class="small">${esc(x.trend_text || "")}</p>
        <div class="pmd-cols">
          <div><h3>What it means</h3><p>${esc(x.what || "")}</p>
            ${x.where && x.where.length ? `<h3>Where to look</h3><ul class="pmd-where">${x.where.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
            <h3>The evidence <span class="small muted">newest ${noun} first</span></h3>${ev}</div>
          <div><h3>Possible causes <span class="small muted">most likely first</span></h3><ol class="pmd-causes">${causes}</ol>
            ${learn ? `<p class="small">Learn: ${learn}</p>` : ""}
            ${x.symptom && o.symptom ? `<button class="btn small pmd-tr">Troubleshoot it step by step</button>` : ""}</div>
        </div>`;
      if (o.onOpen) o.onOpen();
      const xb = $(".pmd-x", o.detail);
      if (xb) xb.onclick = close;
      const tb = $(".pmd-tr", o.detail);
      if (tb) tb.onclick = () => o.symptom(x.symptom);
      paintReport();
      o.detail.scrollTop = 0;
      if (!quiet) o.detail.focus({ preventScroll: true });
    }

    function close() {
      const was = open;
      open = null;
      if (o.onClose) o.onClose();
      paintEmptyDetail();
      paintReport();
      const b = $(`[data-pm="${was}"]`, o.panel);
      if (b && was != null) b.focus({ preventScroll: true });
    }

    // The log folder, browsed for on this laptop (App.pickFolder). One folder for every place that
    // reads logs: Runs, Build quality, Wiring and both checkers.
    async function pick() {
      const f = await App.pickFolder(logFolder(), "Find the robot's logs");
      if (!f) return;
      try { localStorage.setItem("slothtune.logfolder", f); } catch (e) { /* storage blocked */ }
      rep = null; msg = ""; close(); paint();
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
        await load();
      }, 700);
    }

    let last = 0;
    App.on("live", () => {
      const now = Date.now();
      if (now - last < 1000) return;
      last = now;
      maybeAutoPull();
    });

    return { paint, reset: () => { rep = null; }, close, isOpen: () => open != null };
  }

  return { create };
})();
