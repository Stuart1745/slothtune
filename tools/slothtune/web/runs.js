// Runs tab: every saved test, robot and practice, to reopen, compare or finish (tape measurements).
"use strict";

(() => {
  const root = $("#tab-runs");
  let filter = "all";
  let mineOnly = true;
  let limit = 100;   // decision 416: how many of the runs that match the filter are listed
  // Robot runs are the real robot only: the simulator's sensors are perfect, and the practice pod is a model.
  const KIND = x => x.practice ? "practice" : x.env === "SIM" ? "sim" : "robot";
  const stamp = s => {
    const m = /(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)/.exec(s || "");
    if (!m) return s || "";
    const h = +m[4];
    return `${+m[2]}/${+m[3]} ${h % 12 || 12}:${m[5]} ${h < 12 ? "AM" : "PM"}`;
  };

  // Where AdvantageKit and REVLib write their logs: a roboRIO (2026), a SystemCore (2027).
  const LOGS_2026 = "AdvantageKit writes one log per power-up: to the USB stick in the roboRIO (/U/logs) or, on a roboRIO 2 with no stick, to its SD card (/home/lvuser/logs; to download those, set AdvantageScope's roboRIO log folder to that path). A roboRIO 1 without a stick keeps no logs.";
  const LOGS_2027 = "On a 2027 SystemCore, AdvantageKit writes one log per power-up to /home/systemcore/logs, or to a USB stick at /u/logs (its 2027 alpha still names it /U/logs: the same stick).";
  async function paint() {
    const robot = App.state.project;
    // Decision 416: the server filters, so the list is the newest runs of THIS kind and robot.
    const r = await App.api("/api/runs?" + new URLSearchParams({ kind: filter === "all" ? "" : filter, robot: mineOnly && robot ? robot : "", limit }));
    const list = (r.runs || []).filter(x => (filter === "all" || KIND(x) === filter)
      && (!mineOnly || !robot || !x.robot || x.robot === robot));
    // Only this robot's runs: its name in every row says nothing, and the Robot column goes.
    const oneRobot = !!(mineOnly && robot);
    const logs = `<div class="panel runs-logs">
      <h2 data-tip="runs.logs">Match logs</h2>
      <div class="row lg-pick"><label class="row small" data-tip="runs.folder">Log folder <input id="lg-folder" placeholder="USB stick or AdvantageScope downloads"></label>
        <button class="btn" id="lg-browse" data-tip="runs.browse">Browse…</button>
        <button class="btn" id="lg-go" data-tip="runs.list">List logs</button></div>
      ${HowTo.block(`<p class="small">${App.byYear(LOGS_2026, LOGS_2027, LOGS_2026 + " " + LOGS_2027)} Copy them here, or point at the folder AdvantageScope downloads to.</p><p class="small">REVLib also writes its own log of every SPARK, REV_&lt;date&gt;_&lt;time&gt;.revlog, in the same folders, even when the robot code logs nothing. It has each drive motor's volts and speed, so <b>Tune from this log</b> works on it too.</p>`, "Where the logs are")}
      <div id="lg-list"></div><div id="lg-report"></div></div>`;
    root.innerHTML = `<div class="runs2"><div class="panel runs-saved">
      <div class="row spread"><h2 data-tip="runs.saved">Saved runs</h2>
        <div class="row">${robot ? `<label class="row small" data-tip="runs.mine"><input type="checkbox" id="rf-mine"${mineOnly ? " checked" : ""}> Only this robot's runs (${esc(robot)})</label>` : ""}
        <div class="seg" id="rf" role="group" aria-label="Show"><button data-f="robot" data-tip="runs.f.robot">Robot</button><button data-f="sim" data-tip="runs.f.sim">Simulator</button><button data-f="practice" data-tip="runs.f.practice">Practice pod</button><button data-f="all" data-tip="runs.f.all">All</button></div></div></div>
      <p class="hint">Stored in tools/slothtune/runs (not committed). Press a run's time to open it; reopening re-checks it with the current advice.</p>
      ${list.length ? `<div class="tblwrap"><table class="t runs-t"><thead><tr><th><span class="term" tabindex="0" data-tip="runs.when" data-quiet>When</span></th>${oneRobot ? "" : "<th>Robot</th>"}<th>Test</th><th><span class="term" tabindex="0" data-tip="runs.where" data-quiet>Where</span></th><th><span class="term" tabindex="0" data-tip="runs.outcome" data-quiet>Outcome</span></th><th class="num"><span class="term" tabindex="0" data-tip="runs.score" data-quiet>Score</span></th><th>Summary</th></tr></thead><tbody>
        ${list.map(x => `<tr class="${x.outcome && x.outcome !== "DONE" ? "stopped" : ""}"><td class="nowrap"><button class="linkbtn" data-open="${esc(x.file)}">${esc(stamp(x.saved))}</button>
          ${x.test === "straight" ? ` <button class="btn small" data-tape="${esc(x.file)}" data-tip="runs.tape" data-quiet>Enter tape</button>` : ""}</td>
          ${oneRobot ? "" : `<td class="nowrap">${esc(x.robot || "")}</td>`}<td class="nowrap">${esc(testName(x.test))}</td><td class="nowrap">${{ practice: "Practice pod", sim: "Simulator" }[KIND(x)] || esc(whereWord(x.env || ""))}</td>
          <td class="nowrap">${x.outcome === "DONE" ? "finished" : esc((x.outcome || "").toLowerCase())}</td><td class="num">${x.score == null || x.outcome !== "DONE" ? "–" : x.score}</td><td class="small">${esc(x.summary || "")}</td></tr>`).join("")}
      </tbody></table></div>${r.more ? `<div class="row"><button class="btn small" id="runs-more" data-tip="runs.more">Show 100 older runs</button><span class="small muted">Showing the newest ${list.length}.</span></div>` : ""}` : `<div class="empty">No runs ${filter === "all" ? "yet" : "of this kind yet"}.</div>`}</div>${logs}</div>`;
    $$("#rf button", root).forEach(b => { b.classList.toggle("on", b.dataset.f === filter); b.setAttribute("aria-pressed", String(b.dataset.f === filter)); b.onclick = () => { filter = b.dataset.f; paint(); }; });
    $$("[data-open]", root).forEach(b => b.onclick = async () => {
      const d = await App.api("/api/runs/" + encodeURIComponent(b.dataset.open));
      d._file = b.dataset.open;
      App.show("tune");
      Tune.show(d);
    });
    const more = $("#runs-more", root);
    if (more) more.onclick = () => { limit += 100; paint(); };
    $$("[data-tape]", root).forEach(b => b.onclick = () => tape(b.dataset.tape));
    const mineBox = $("#rf-mine", root);
    if (mineBox) mineBox.onchange = () => { mineOnly = mineBox.checked; paint(); };
    let folder = "";
    try { folder = localStorage.getItem("slothtune.logfolder") || ""; } catch (e) { /* storage blocked */ }
    $("#lg-folder", root).value = folder;
    $("#lg-go", root).onclick = () => listLogs($("#lg-folder", root).value);
    $("#lg-browse", root).onclick = async () => {
      const f = await App.pickFolder($("#lg-folder", root).value);
      if (!f) return;
      $("#lg-folder", root).value = f;
      listLogs(f);
    };
    if (folder) listLogs(folder);
  }

  async function listLogs(folder) {
    try { localStorage.setItem("slothtune.logfolder", folder); } catch (e) { /* storage blocked */ }
    const r = await App.api("/api/logs?folder=" + encodeURIComponent(folder));
    const box = $("#lg-list", root);
    if (!r.ok) { box.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    // The log column is narrow: the name over its size and time, the buttons stacked beside them.
    const when = s => new Date(s * 1000).toLocaleString([], { month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit" });
    box.innerHTML = r.files.length ? `<div class="tblwrap"><table class="t"><tbody>${r.files.map(f => `<tr>
        <td><div class="mono small lg-name">${esc(f.name)}</div><div class="small muted">${fmt(f.size / 1e6, 1)} MB · ${when(f.mtime)}</div></td>
        <td class="lg-btns">${f.kind === "revlog" ? "" : `<button class="btn small" data-log="${esc(f.path)}">Summarize</button>`}
          <button class="btn small" data-logtune="${esc(f.path)}" data-tip="runs.logtune" data-quiet>Tune from this log</button></td></tr>`).join("")}</tbody></table></div>`
      : `<p class="hint">No .wpilog or .revlog files in that folder.</p>`;
    $$("[data-log]", box).forEach(b => b.onclick = () => summarize(b.dataset.log));
    $$("[data-logtune]", box).forEach(b => b.onclick = () => logTune(b.dataset.logtune));
  }

  // Tuning from the driving the log recorded (decision 127): each module's drive feedforward fitted
  // from its logged volts and wheel speed, how far to trust it, and the steering's tracking. The
  // gains reach the files only through the save preview, after Write.
  const CONF = { high: ["ok", "high"], medium: ["warn", "medium"], low: ["idle", "low: not offered"], none: ["bad", "no fit"] };
  async function logTune(path) {
    const box = $("#lg-report", root);
    box.innerHTML = `<p class="hint" role="status">Fitting the driving in ${esc(path)}…</p>`;
    const r = await App.api("/api/logtune?file=" + encodeURIComponent(path));
    if (r.ok === false) { box.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    const g = (x, d) => x == null || !isFinite(x) ? "–" : (+x).toFixed(d);
    // The log column is narrow: five columns, and under each number what the files say now.
    const now = (c, k) => c && c[k] != null ? `<div class="small muted">now ${g(c[k], 3)}</div>` : "";
    const rows = r.names.map(n => {
      const m = r.modules[n], d = m.drive, c = m.current;
      const [look, word] = CONF[d.confidence] || CONF.none;
      const reach = d.cover != null ? `${Math.round(d.cover * 100)}% of top speed` : d.top_mps != null ? `to ${g(U.fps(d.top_mps), 1)} ft/s` : "";
      return `<tr><td>${esc(n)}</td><td class="num">${g(d.kS, 3)}${now(c, "kS")}</td><td class="num">${g(d.kV, 3)}${now(c, "kV")}</td><td class="num">${g(d.kA, 3)}${now(c, "kA")}</td>
        <td>${Verdict.html(look, esc(word))}${d.samples != null ? `<div class="small muted">${d.samples} loops${reach ? ", " + reach : ""}</div>` : ""}</td></tr>`;
    }).join("");
    const steer = r.names.filter(n => r.modules[n].steer.p95_deg != null).map(n => {
      const s = r.modules[n].steer;
      return `<tr><td>${esc(n)}</td><td class="num">${g(s.median_deg, 1)}°</td><td class="num">${g(s.p95_deg, 1)}°</td><td class="num">${s.lag_ms == null ? "–" : Math.round(s.lag_ms) + " ms"}</td></tr>`;
    }).join("");
    const notes = [...(r.revlog_notes || []), ...(r.reasons.length > 1 ? r.reasons : []), ...r.steer_notes];
    box.innerHTML = `<h3>${esc(r.summary)}</h3>
      <p class="small muted">${r.source === "revlog" ? "From REVLib's own log of each drive SPARK: its applied volts and how fast it turned" : "From the volts each drive motor logged and how fast its wheel turned"}, while enabled and moving${r.top_mps ? `; top speed ${g(U.fps(r.top_mps), 1)} ft/s` : ""}${r.kv_spread_pct != null ? ` · kV spread ${g(r.kv_spread_pct, 0)}%` : ""}.</p>
      <div class="tblwrap"><table class="t"><thead><tr><th>Module</th><th class="num">${Learn.term("kS", "kS")}</th><th class="num">${Learn.term("kV", "kV")}</th><th class="num">${Learn.term("kA", "kA")}</th>
        <th><span class="term" tabindex="0" data-tip="runs.logtune.conf" data-quiet>Trust</span></th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="small muted">kS: volts to start moving. kV: volts per m/s to hold a speed. kA: volts per m/s² to speed up. As the files keep them. <span class="term" tabindex="0" data-tip="runs.logtune.cover" data-quiet>Speed range</span>: how much of top speed the driving reached.</p>
      ${steer ? `<div class="tblwrap"><table class="t"><thead><tr><th><span class="term" tabindex="0" data-tip="runs.logtune.steer" data-quiet>Steering</span></th><th class="num">Typical off</th><th class="num">Worst 5%</th><th class="num">Late</th></tr></thead><tbody>${steer}</tbody></table></div>` : ""}
      ${notes.length ? `<ul class="small">${notes.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      ${r.edits.length ? `<div class="row"><button class="btn primary" id="lt-apply" data-tip="runs.logtune.apply">Write these gains…</button>
        <span class="small muted">Only the medium and high rows. Shows the change to slothtune.json first; nothing is written until you press Write.</span></div>`
        : `<p class="hint">No gains to offer from this log. The drive_ff test (Tune tab, on blocks) measures them directly.</p>`}`;
    const apply = $("#lt-apply", box);
    if (apply) apply.onclick = () => App.previewAndSave({ kind: "edits", edits: r.edits }, "Drive feedforward from this log");
  }

  async function summarize(path) {
    const box = $("#lg-report", root);
    box.innerHTML = `<p class="hint">Reading ${esc(path)}…</p>`;
    const r = await App.api("/api/logsummary?file=" + encodeURIComponent(path));
    if (r.ok === false) { box.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    const i = r.info || {};
    box.innerHTML = `<h3>${esc(r.summary)}</h3>
      <p class="small muted">${i.FMSAttached ? `${esc(i.EventName || "")} ${esc(i.MatchType || "")} ${esc(i.MatchNumber || "")} · ` : ""}${fmt(r.duration_s, 0)} s ·
        ${r.phases.filter(p => p[2] !== "disabled").map(p => `${p[2]} ${fmt(p[1] - p[0], 0)} s`).join(", ") || "never enabled"}
        ${r.battery_min != null ? ` · battery low ${fmt(r.battery_min, 1)} V` : ""}</p>
      ${(r.findings || []).length ? `<h3>Where to look</h3>${r.findings.map(f => `<div class="finding"><div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span>
        ${f.when ? `<span class="small muted">${esc(f.when)}</span>` : ""}</div><div class="why">${Learn.link(f.why, 3)}</div></div>`).join("")}` : ""}
      <h3>What happened</h3>
      ${r.events.length ? `<ol class="story small">${r.events.map(e => `<li><span class="level ${e.level}">${e.level}</span>
        <span class="mono">${esc(e.when)}</span> ${Learn.link(e.text, 2)}
        <button class="btn small" data-at="${e.t}">See on the wiring map</button></li>`).join("")}</ol>` : `<p class="hint">No trouble in what this log could show.</p>`}
      ${(r.cant_see || []).length ? `<h3>What this log can't show</h3><ul class="small">${r.cant_see.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}`;
    $$("[data-at]", box).forEach(b => b.onclick = () => { Wiring.showLog(path, +b.dataset.at); });
  }

  function tape(file) {
    App.modal(`<h2>Where did it stop?</h2>
      <p>Measure from the start mark to the robot's center where it stopped at the far end, in inches: along the direction it drove (forward) and across it (sideways, left positive).</p>
      <div class="row"><label class="gain" data-tip="runs.tape.f">Forward (in)<input type="number" step="0.125" id="tp-f"></label>
      <label class="gain" data-tip="runs.tape.l">Sideways (in)<input type="number" step="0.125" id="tp-l"></label></div>
      <div class="row"><button class="btn primary" id="tp-go" data-tip="runs.tape.go">Analyze</button><button class="btn" onclick="App.closeModal()">Cancel</button></div>`, box => {
      $("#tp-go", box).onclick = async () => {
        // Typed in inches; the analysis takes meters.
        const m = id => +$(id, box).value ? U.mFromIn(+$(id, box).value) : null;
        const rep = await App.api("/api/analyze", { file, tape_forward: m("#tp-f"), tape_lateral: m("#tp-l") });
        const d = await App.api("/api/runs/" + encodeURIComponent(file));
        d._file = file; d.report = rep;
        App.closeModal();
        App.show("tune");
        Tune.show(d);
      };
    });
  }

  App.on("tab", t => { if (t === "runs") paint(); });
})();
