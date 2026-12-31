// Core of the Sloth Tune page: talking to the local server, the header, the environment, the
// deadman, polling, and the shared helpers every tab uses.
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
// The tab's icon follows the color scheme like the header's mark (index.html #favicon): black forks
// vanish on a dark tab strip.
(() => {
  const dark = window.matchMedia && matchMedia("(prefers-color-scheme: dark)");
  const set = () => { const l = document.getElementById("favicon"); if (l) l.href = "img/brand/mark-" + (dark && dark.matches ? "dark" : "light") + ".png"; };
  set();
  if (dark && dark.addEventListener) dark.addEventListener("change", set);
})();
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 2) => (v == null || !isFinite(v)) ? "–" : Number(v).toFixed(d).replace(/^-(0(?:\.0+)?)$/, "$1");
// Written only when it changes: setting even the same value is a change to the page, and the header,
// Live and the robot drawing repaint ten times a second.
const setHidden = (el, h) => { if (el && el.hidden !== h) el.hidden = h; };
const setAttr = (el, k, v) => { v = String(v); if (el.getAttribute(k) !== v) el.setAttribute(k, v); };
// An angle as -180 to 180°, like analysis.wrap180. JavaScript's % keeps the sign of what it divides,
// so the old (x + 540) % 360 - 180 gave -360 for steering at 10° with its motor encoder at 730°.
const wrap180 = d => ((((d + 180) % 360) + 360) % 360) - 180;
// A number with its sign always shown: +4.1, -0.3, 0.0.
const signed = (v, d = 1) => (v > 0 && fmt(v, d) !== fmt(0, d) ? "+" : "") + fmt(v, d);
// A troubleshooting verdict: one state (ok, warn, bad, idle), its symbol, its word for a screen reader,
// and the text. Never color alone: the symbol and the word say it too (style.css .verdict).
const Verdict = {
  GLYPH: { ok: "✓", warn: "!", bad: "✕", idle: "·" },
  WORD: { ok: "fine", warn: "check it", bad: "wrong", idle: "not measured yet" },
  html(state, text, extra = "") {
    return `<b class="verdict${extra ? " " + extra : ""}" data-state="${state}"><span aria-hidden="true">${this.GLYPH[state]}</span> ${text}`
      + `<span class="vw"> (${this.WORD[state]})</span></b>`;
  },
};
const ABBR = { frontleft: "FL", frontright: "FR", backleft: "BL", backright: "BR" };
const abbr = n => ABBR[n] || n;
// One word for each place the robot can be, used by every screen (the robot's own names are
// UNSET, BLOCKS, FIELD and SIM; "FIELD" means the shop floor, not the competition field).
const WHERE = { UNSET: "Where: not set", BLOCKS: "On blocks", FIELD: "On the floor", SIM: "Simulator",
  DISABLED: "Robot disabled", ANY: "Anywhere", PRACTICE: "Practice pod", LAPTOP: "At the laptop" };
const whereWord = k => WHERE[k] || k;
const TEST_NAME = { steer_step: "Steering", drive_step: "Drive speed", drive_ff: "Feedforward", slip: "Slip current",
  spin: "Spin", straight: "Straight line", maneuver: "Accuracy maneuver", capture: "Sensor capture", pdh_map: "PDH port finder", motor_test: "Motor test",
  moi: "Moment of inertia", drive_backlash: "Drive backlash", controller: "Joystick check", spin_ff: "Spin feedforward", sensors: "Sensor readout", can_load: "CAN load test", system_limits: "Limits by hand", system_home: "Homing", system_step: "System test", system_id: "System measure",
  system_piece: "Piece test", system_hold: "Hold test", heading: "Heading" };
const testName = k => TEST_NAME[k] || k;
// The tests that move a motor: they need the deadman (the test bar's Hold to run), and the button that
// starts one wears the motion style (style.css .btn.moves): not a capture, a hand check, a joystick
// check, a CAN load or an LED try.
const MOVES = ["drive_step", "drive_ff", "steer_step", "slip", "spin", "spin_ff", "straight", "maneuver", "pdh_map", "drive_backlash",
  "motor_test", "system_step", "system_id", "system_piece", "system_hold",
  "heading"];   // decision 579: Heading was left out, so the page never showed Hold to run for it
// What a motion button wears: "moves" when the test moves a motor, else the action it was (decision 154).
const runCls = (test, other = "primary") => MOVES.includes(test) ? "moves" : other;

// Reads on their way, by path: App.api shares one instead of sending it again.
const pendingGets = new Map();

const App = {
  state: {}, live: null, lint: null, listeners: {},

  on(evt, fn) { (this.listeners[evt] = this.listeners[evt] || []).push(fn); },
  emit(evt, data) { (this.listeners[evt] || []).forEach(fn => { try { fn(data); } catch (e) { console.error(e); } }); },

  // This run's token, from the page the tool served: every change sends it back (server.py).
  token: (document.querySelector('meta[name="slothtune-token"]') || {}).content || "",

  // The robot's sensor readout line, "Sensors now: Intake beam = true (changed) · Arm = 0.532 turns",
  // as {name: {value, changed}}; null for any other line.
  sensorLine(msg) {
    if (!msg || !msg.startsWith("Sensors now: ")) return null;
    const out = {};
    for (const part of msg.slice(13).split(" \u00b7 ")) {
      const m = /^(.*) = (.*?)( \(changed\))?$/.exec(part);
      if (m) out[m[1]] = { value: m[2], changed: !!m[3] };
    }
    return out;
  },

  async api(path, body) {
    // Read-only (robot code without Sloth Tune's library): what would write to the robot is refused
    // here with the reason, as the server would refuse it.
    if (body !== undefined && this.readonly() && ROBOT_WRITES.includes(path) && !practiceOnly(path, body)) {
      const why = this.state.readonly_why || RO_SHORT;
      App.refuse(null, why);
      return { ok: false, code: "READ_ONLY", error: why, message: why };
    }
    if (body === undefined) {
      // A read already on its way is shared, not sent again: at startup Tune asked for /api/runs, and then
      // the same 145 KB run file, twice, and Day's, the Guide's and the robot log's lists went twice too.
      // Each caller gets its own copy, so one changing what it got never changes another's.
      const first = !pendingGets.has(path);
      if (first) pendingGets.set(path, this.fetchJson(path, {}).finally(() => pendingGets.delete(path)));
      const j = await pendingGets.get(path);
      return first || typeof structuredClone !== "function" ? j : structuredClone(j);
    }
    return this.fetchJson(path, { method: "POST", headers: { "Content-Type": "application/json", "X-SlothTune-Token": this.token }, body: JSON.stringify(body) });
  },
  async fetchJson(path, opt) {
    const r = await fetch(path, opt);
    const j = await r.json().catch(() => ({ ok: false, error: "The tool's server sent something unreadable." }));
    if (!r.ok && j.ok === undefined) j.ok = false;
    return j;
  },

  toast(msg, ms = 3200, act) {
    const t = $("#toast");
    t.textContent = msg; t.hidden = false;
    t.classList.toggle("top", !!(act && act.top));   // decision 688: under the header, where the bottom holds the next press
    if (act) {   // one button, for the next step the words name
      const b = document.createElement("button");
      b.className = "btn small"; b.textContent = act.label; b.dataset.tip = act.tip;
      b.onclick = () => { t.hidden = true; act.go(); };
      t.append(" ", b);
    }
    clearTimeout(this._toast);
    this._toast = setTimeout(() => { t.hidden = true; }, ms);
  },

  /** Opens the dialog. Its first heading names it; the page behind is inert while it is open; focus
   *  moves in, Tab stays inside, and closing puts focus back on what opened it. */
  modal(html, mount) {
    const box = $("#modal .modal-box");
    if ($("#modal").hidden) { modalOpener = document.activeElement; modalHome = disclosureOf(modalOpener); }
    $("#modal-body").innerHTML = html;
    $("#modal").hidden = false;
    setBehindModal(true);
    if (mount) mount($("#modal-body"));
    const head = $("#modal-body h1, #modal-body h2, #modal-body h3");
    if (head) {
      if (!head.id) head.id = "modal-title";
      box.setAttribute("aria-labelledby", head.id);
      box.removeAttribute("aria-label");
    } else {
      box.removeAttribute("aria-labelledby");
      box.setAttribute("aria-label", "Sloth Tune");
    }
    // [autofocus] picks what gets focus; [data-nofocus] means nothing should look chosen yet, so the
    // dialog itself takes focus (a screen reader still lands inside it).
    // The first control a person can see: a field inside a hidden block (the floor sizes, while the
    // robot is on blocks) cannot take focus, and focus then landed nowhere behind an inert page.
    const visible = el => el.getClientRects().length > 0 && !el.disabled;
    const first = $("#modal-body [autofocus]") ||
      $$("#modal-body button, #modal-body input, #modal-body select, #modal-body textarea").find(visible);
    if (first && !$("#modal-body [data-nofocus]")) first.focus();
    else if (!box.contains(document.activeElement)) box.focus();
  },
  /** Stuart 12-10: "browse for the logs on the computer not just be forced to type in a log on a
   *  string". A browser never opens Windows' own folder dialog for a page, so this lists the laptop's
   *  folders one at a time (/api/browse): the usual places, Up, each sub-folder, and the logs in the
   *  folder shown. Resolves to the folder picked, or null for Cancel. */
  pickFolder(start, title = "Find the match logs") {
    return new Promise(resolve => {
      let here = null;
      const finish = v => { App.closeModal(); resolve(v); };
      const when = s => new Date(s * 1000).toLocaleString([], { month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit" });
      const show = async folder => {
        const r = await App.api("/api/browse?folder=" + encodeURIComponent(folder || ""));
        const box = $("#fp-list");
        if (!box) return;
        const msg = $("#fp-msg");
        if (!here) {
          $("#fp-places").innerHTML = (r.places || []).map(p => `<button class="btn small" data-fp="${esc(p.path)}">${esc(p.label)}</button>`).join("");
          $$("#fp-places [data-fp]").forEach(b => b.onclick = () => show(b.dataset.fp));
        }
        if (!r.ok) {
          msg.textContent = r.error || "Can't open that folder.";
          if (!here && folder) show("");
          return;
        }
        here = r.folder;
        msg.textContent = r.logs.length ? `${r.logs.length} log${r.logs.length === 1 ? "" : "s"} in this folder.` : "No .wpilog or .revlog files in this folder.";
        $("#fp-path").textContent = r.folder;
        const up = $("#fp-up");
        up.disabled = !r.parent;
        up.onclick = () => r.parent && show(r.parent);
        box.innerHTML = `<ul class="fp-items">${r.dirs.map(d => `<li><button class="fp-dir" data-dir="${esc(d)}"><span aria-hidden="true">&#128193;</span> ${esc(d)}</button></li>`).join("")}
          ${r.logs.map(f => `<li class="fp-log"><span class="mono small">${esc(f.name)}</span> <span class="small muted">${fmt(f.size / 1e6, 1)} MB &middot; ${when(f.mtime)}</span></li>`).join("")}</ul>`
          + (r.more ? `<p class="hint">${r.more} more not shown.</p>` : "");
        $$("#fp-list [data-dir]").forEach(b => b.onclick = () => show(r.folder.replace(/[\\/]+$/, "") + (r.folder.includes("/") ? "/" : "\\") + b.dataset.dir));
        box.scrollTop = 0;
      };
      App.modal(`<div class="stack fp"><h2>${esc(title)}</h2>
        <div class="row fp-places" id="fp-places" aria-label="Places"></div>
        <div class="row fp-where"><button class="btn small" id="fp-up">Up</button><span class="mono small fp-path" id="fp-path"></span></div>
        <p class="small" id="fp-msg" role="status"></p>
        <div class="fp-list" id="fp-list"></div>
        <div class="row"><button class="btn primary" id="fp-use">Use this folder</button><button class="btn" id="fp-cancel">Cancel</button></div></div>`, root => {
        $("#fp-use", root).onclick = () => finish(here);
        $("#fp-cancel", root).onclick = () => finish(null);
        show(start || "");
      });
    });
  },
  closeModal() {
    const was = !$("#modal").hidden;
    $("#modal").hidden = true; $("#modal-body").innerHTML = "";
    setBehindModal(false);
    const back = modalOpener, home = modalHome;
    modalOpener = modalHome = null;
    if (!was) return;
    // Back to what opened it. An opener that is now hidden (Installers, in the Help menu that closed
    // behind the dialog) or gone (its screen drew itself again) cannot take focus, and focus fell to
    // the page: then the same control drawn again, or the button that showed the hidden one, takes it.
    const can = el => !!el && el.isConnected && typeof el.focus === "function" && !el.closest("[inert]") &&
      el.getClientRects().length > 0;
    const again = back && back.id ? document.getElementById(back.id) : null;
    const to = [back, again, home].find(can);
    if (to) to.focus();
  },

  /** Shows a tab. ``picked``: the bar button that asked for it, when one did. */
  show(tab, picked) {
    // Decision 293: Day and the Guide are one page; an old link, a saved tab or a how-to still lands there.
    if (tab === "day" || !document.getElementById("tab-" + tab)) tab = "guide";
    markBar(tab, picked);
    $$(".tab").forEach(s => s.classList.toggle("on", s.id === "tab-" + tab));
    try { localStorage.setItem("slothtune.tab", tab); } catch (e) { /* storage blocked */ }
    this.emit("tab", tab);
  },

  connected() { return !!(this.state && this.state.connected); },
  readonly() { return !!(this.state && this.state.connected && this.state.readonly); },
  /** Marks a control as one that writes to the robot (``on``), or not: on a read-only link it is
   *  shown off with the reason, and a tap on it is refused (data-needs-library). */
  needsLibrary(el, on = true) {
    if (!el || el.hasAttribute("data-needs-library") === !!on) return;
    el.toggleAttribute("data-needs-library", !!on);
    paintNeedsLibrary();
  },
  env() { return (this.state.environment && this.state.environment.active) || "UNSET"; },
  /** Decision 158: connected to the simulator, where nothing done counts for the robot. Every progress
   *  view (Day, the Guide, each tool's rail) asks this one question and says it with practiceTag(). */
  practice() { return this.connected() && (this.env() === "SIM" || this.state.target === "sim"); },
  /** The one way a progress view says it is practice: the same words, the same chip, everywhere. Its
   *  counts beside it are the robot's own record (recordWord), never anything done in the simulator. */
  practiceTag() { return `<span class="chip info practice-tag" data-tip="practice.tag">${PRACTICE_WORDS}</span>`; },
  practiceWords() { return PRACTICE_WORDS; },
  recordWord: "The robot's record",
  modules() { return (this.state.robot && this.state.robot.modules) || ["frontleft", "frontright", "backleft", "backright"]; },
  gains() { return this.state.gains || {}; },

  /** Decision 160: what a Run runs on, by its live name, for the choice that picks it ("Run on:"):
   *  "Simulator", "Robot 1745" (the team, else the robot code's name), or "Robot (not connected)". */
  targetWord() {
    if (!this.connected()) return "Robot (not connected)";
    return this.simTarget() ? "Simulator" : robotName() || "Robot";
  },
  /** The same, inside a sentence: "on the simulator", "on Robot 1745". */
  onWhat() {
    if (!this.connected()) return "the robot (not connected)";
    return this.simTarget() ? "the simulator" : robotName() || "the robot";
  },
  simTarget() { return this.env() === "SIM" || this.state.target === "sim"; },

  /** Decision 160: a motor never starts on one click. The test bar says what is about to move, and on
   *  what, for START_MS; Esc or ABORT in that time cancels it before anything is sent. Resolves true
   *  to go on, false when cancelled. ``what``: the motion in words ("steers front left"). */
  startSoon(what, test, module) {
    if (starting) return Promise.resolve(false);
    clearStop();   // the next test replaces what the last ABORT left in the bar (decision 157)
    return new Promise(resolve => {
      starting = { what, test, module, at: performance.now(), resolve };
      starting.timer = setTimeout(() => endStart(true), START_MS);
      paintHeader();
    });
  },
  /** The error a cancelled start throws: every caller shows it where its own errors go. */
  cancelled() {
    const e = new Error("Cancelled before it started: nothing was sent.");
    e.cancelled = true;
    return e;
  },

  // Runs a test on the robot and resolves with the saved run (channels + report). A test that moves a
  // motor waits START_MS first (startSoon), unless the caller already did (``opts.counted``).
  // Decision 177: one run at a time from this page. A second click while the first is counting down or
  // on its way (a double click) is that same run: it gets the same answer, never a "Cancelled" that
  // reads as if the first stopped, and never a second test sent behind it. Another test meanwhile is
  // refused, saying why.
  runTest(test, module = "ALL", args = {}, opts = {}) {
    const key = JSON.stringify([test, module, args]);
    if (this._inflight) {
      if (this._inflight.key === key) return this._inflight.p;
      return Promise.reject(new Error("Another test is starting or running: wait for it, or ABORT it."));
    }
    const p = this._runTest(test, module, args, opts);
    const mine = this._inflight = { key, p };
    const clear = () => { if (this._inflight === mine) this._inflight = null; };
    p.then(clear, clear);
    return p;
  },
  async _runTest(test, module, args, opts) {
    if (!this.connected()) throw new Error("Connect to a robot (or the simulator) first.");
    if (this.readonly()) throw new Error(this.state.readonly_why || RO_SHORT);
    if (MOVES.includes(test) && !opts.counted && !(await this.startSoon(opts.what || moveWords(test, module, args), test, module))) {
      throw this.cancelled();
    }
    clearStop();   // the next test replaces what the last ABORT left in the bar (decision 157)
    const r = await this.api("/api/test", { test, module, args });
    if (!r.ok) throw new Error(r.message || r.error);
    for (;;) {
      await new Promise(res => setTimeout(res, 150));
      const st = await this.api("/api/state");
      this.state = st;
      const t = st.test || {};
      if (!t.running) {
        if (t.state === "REFUSED" || t.state === "ERROR") throw new Error(t.message);
        if (!t.run) throw new Error(t.message || "The robot returned no data.");
        const doc = await this.api("/api/runs/" + encodeURIComponent(t.run));
        doc._file = t.run;
        this.emit("run", doc);
        return doc;
      }
    }
  },

  /** Decision 308: this laptop's robot numbers and the robot's, merged; quiet when nothing changed. */
  async syncNumbers() {
    const r = await this.api("/api/numbers/sync", {}).catch(() => null);
    if (!r) return r;
    if ((r.took || []).length) this.emit("saved", { kind: "numbers" });
    if ((r.took || []).length || (r.sent || []).length || (r.keeps && !r.ok)) this.toast(r.message, 6000);
    return r;
  },

  /** Decision 519: a simulator run's numbers are never tried on the robot. True (and said) when that is what
   *  this would do. */
  simOntoRobot(run) {
    if (!run || run.practice || run.env !== "SIM" || !this.connected() || this.env() === "SIM") return false;
    this.toast("That advice is from a simulator run, and the robot is connected. Run the test on the robot, then use its own advice.", 7000);
    return true;
  },

  async previewAndSave(body, title) {
    const p = await this.api("/api/save/preview", body);
    if (!p.ok) { this.toast(p.error); return false; }
    if (!p.diff) { this.toast("The files already say this. Nothing to change."); return false; }
    // Decision 573: the lists only this laptop reads. The robot has no use for them, so no deploy is asked for.
    const here = ["logChecks", "matchChecks"].includes((body.path || [])[0]);
    return new Promise(resolve => {
      this.modal(`<h2>${esc(title || "Save to the robot's files")}</h2>
        <p>These lines change in the robot project. Nothing is written until you press Write. ${here
          ? "They work right away, with no deploy. Commit the change, so the team's other laptops get them."
          : "After writing, redeploy the robot code so it loads them at startup, then commit the change."}</p>
        ${p.warn ? `<div class="callout warn">${esc(p.warn)}</div>` : ""}
        <pre class="diff">${colorDiff(p.diff)}</pre>
        <div class="row"><button class="btn${p.warn ? "" : " primary"}" id="m-write" data-tip="save.write">${p.warn ? "Write them anyway" : "Write files"}</button>
        <button class="btn" id="m-cancel"${p.warn ? " autofocus" : ""}>Cancel</button></div>`, root => {
        $("#m-cancel", root).onclick = () => { this.closeModal(); resolve(false); };
        $("#m-write", root).onclick = async () => {
          const a = await this.api("/api/save/apply", p.warn ? { ...body, from_sim: true } : body);
          this.closeModal();
          if (a.ok && here) this.toast("Written. It works now, with no deploy.");
          else if (a.ok) this.toast("Written. The robot loads it after a deploy.", 9000, { label: "Deploy…", tip: "util.code-deploy", go: () => App.deploy() });
          else this.toast(a.error, 5000);
          this.emit("saved", body);
          if (a.ok && App.connected() && JSON.stringify(body).includes("slothtune.json")) App.syncNumbers();
          resolve(!!a.ok);
        };
      });
    });
  },
};

function colorDiff(text) {
  return text.split("\n").map(l => {
    const cls = l.startsWith("+++") || l.startsWith("---") || l.startsWith("@@") ? "hdr" : l.startsWith("+") ? "add" : l.startsWith("-") ? "del" : "";
    return cls ? `<span class="${cls}">${esc(l)}</span>` : esc(l);
  }).join("\n");
}

// ------------------------------------------------------------------ header
async function loadProjects() {
  const p = await App.api("/api/projects");
  const sel = $("#project");
  // 12-10: Sloth Tune's robots, then any other YAGSL robot code found on this laptop (by its folder).
  const other = (p.code || []).filter(c => c.yagsl);
  if (!p.projects.length && !other.length) {
    // No robots where the tool looks: say so, and how to fix it (robotrepo.py), not "pick one".
    sel.innerHTML = `<option>No robot projects found</option>`;
    sel.disabled = true;
    App.modal(`<h2>No robot projects found</h2><p>${esc(p.none_found)}</p>
      <div class="row"><button class="btn" onclick="App.closeModal()" autofocus>Close</button></div>`);
    return;
  }
  const opt = n => `<option value="${esc(n)}" ${n === p.current && !p.current_path ? "selected" : ""}>${esc(n)}</option>`;
  sel.innerHTML = other.length
    ? `<optgroup label="Sloth Tune's robots">${p.projects.map(opt).join("")}</optgroup>
       <optgroup label="Other robot code on this laptop">${other.map(c => `<option value="path:${esc(c.path)}" ${p.current_path === c.path ? "selected" : ""}>${esc(c.name)}${c.team ? ` (${c.team})` : ""} · ${esc(c.where)}</option>`).join("")}</optgroup>`
    : p.projects.map(opt).join("");
  sel.disabled = false;
  const teamOf = v => v.startsWith("path:") ? (other.find(c => "path:" + c.path === v) || {}).team : (p.teams || {})[v];
  App.knownTeams = p;
  // The team box follows the robot code picked, until a person types their own number.
  const fillTeam = () => { const t = $("#team"); if (!t.dataset.typed) t.value = teamOf(sel.value) || ""; };
  fillTeam();
  sel.onchange = async () => {
    const r = await App.api("/api/project", sel.value.startsWith("path:") ? { path: sel.value.slice(5) } : { name: sel.value });
    if (r.code === "BAD_FILE") App.state.bad_file = r.bad_file, paintBadFile();
    else if (r.ok === false) App.toast(r.error || "Can't use that robot code.", 6000);
    fillTeam();
    await refreshLint();
  };
  findRobots();
}

// 12-10: the team list under the Team box: every team this laptop knows of, and the robots answering
// on the network now (tried at each one's 10.TE.AM.2, the USB address and SystemCore's name).
let robotsAt = 0;
async function findRobots() {
  if (Date.now() - robotsAt < 8000) return;
  robotsAt = Date.now();
  const p = App.knownTeams || {};
  const t = $("#team").value.trim();
  const seen = await App.api("/api/robots" + (/^\d+$/.test(t) ? "?team=" + t : ""));
  const say = {};
  const add = (team, words) => { if (team) (say[team] = say[team] || []).push(words); };
  (seen.robots || []).forEach(r => add(r.team, `answering at ${r.host}`));
  (p.network_teams || []).forEach(n => add(n, "this laptop is on its network"));
  add(p.ds_team, "the Driver Station's team");
  Object.entries(p.teams || {}).forEach(([n, team]) => add(team, n));
  (p.code || []).forEach(c => add(c.team, c.name));
  const usb = (seen.robots || []).filter(r => !r.team).map(r => r.host);
  $("#team-list").innerHTML = Object.entries(say).map(([team, w]) =>
    `<option value="${esc(team)}">${esc([...new Set(w)].slice(0, 3).join(", "))}</option>`).join("");
  App.robotsSeen = { robots: seen.robots || [], usb };
}
$("#team").addEventListener("input", e => {
  const t = e.target;
  t.value = t.value.replace(/\D+/g, "").slice(0, 5);
  if (t.value) t.dataset.typed = "1"; else delete t.dataset.typed;
});
$("#team").addEventListener("focus", findRobots);

// Decision 582: one missing comma in a settings file used to stop Sloth Tune from starting. Now the file
// is named on every tab until it reads, and what can be mended is shown as a change first.
let badShown = "";
function paintBadFile() {
  const b = App.state.bad_file, el = $("#bad-file"), key = b ? [b.robot, b.file, b.why].join("|") : "";
  if (key === badShown) return;
  const was = badShown;
  badShown = key;
  el.hidden = !b;
  if (b) $("#bad-file-t").innerHTML = `<b>${esc(b.robot)}'s ${esc(b.file)} ${esc(b.state)}:</b> ${esc(b.why)}.`;
  else if (was) { App.toast(`${was.split("|")[1]} is right again.`, 6000); loadProjects(); refreshLint(); }
}
async function openBadFile() {
  const r = await App.api("/api/badfile"), b = r.bad;
  if (!b) { App.state.bad_file = null; paintBadFile(); return; }
  const word = f => f.id === "new" ? "What it held isn't used any more. The file is kept in Sloth Tune's data folder." : f.id === "git" ? "What was changed since then goes; the file as it is now is kept aside." : "Only commas and hidden marks change, never a number.";
  App.modal(`<h2>${esc(b.file)} ${esc(b.state)}</h2>
    <p>${esc(b.robot)}: ${esc(b.why)}. ${esc(b.robot_does)}</p>
    ${b.near.length ? `<div class="bf-near" tabindex="0" role="region" aria-label="The lines round it">${b.near.map(l => `<div${l.here ? ' class="here"' : ""}><i>${l.n}</i><span>${esc(l.text) || " "}</span></div>`).join("")}</div>` : ""}
    ${b.fixes.map((f, i) => `<h3 class="bf-h">${f.id === "mend" ? "What would change" : esc(f.say)}</h3><p class="small">${word(f)}</p>${f.diff ? `<pre class="diff">${colorDiff(f.diff)}</pre>` : ""}
      <div class="row"><button class="btn${i ? "" : " primary"}" data-bf="${i}" data-tip="badfile.fix">${esc(f.id === "new" ? "Set it aside" : f.say)}</button></div>`).join("")}
    <p class="small">${b.fixes.length ? "Or fix it" : "Fix it"} in your editor and save: this goes away by itself. The file: <span class="mono bf-path">${esc(b.path)}</span></p>
    <div class="row"><button class="btn" id="bf-close">Close</button></div>`, root => {
    $("#bf-close", root).onclick = () => App.closeModal();
    root.querySelectorAll("[data-bf]").forEach(btn => btn.onclick = async () => {
      const f = b.fixes[+btn.dataset.bf];
      const a = await App.api("/api/badfile/fix", { id: f.id, diff: f.diff });
      App.closeModal();
      App.toast(a.ok ? a.message : a.error, 8000);
      App.state = await App.api("/api/state");
      paintBadFile();
      if (a.more) openBadFile();
    });
  });
}
$("#bad-file-b").onclick = App.fixFile = openBadFile;
// Decision 583: a history this laptop couldn't read was kept aside, and a new one started. Said once.
let asideSeen = 0;
function sayAside() {
  const a = (App.state.aside || []).filter(x => x.t > asideSeen);
  if (!a.length) return;
  asideSeen = a[a.length - 1].t;
  const x = a[a.length - 1];
  App.toast(`${x.what} couldn't be read, so a new one was started. The old file is kept as ${x.file}.`, 14000);
}

async function refreshLint() {
  App.lint = await App.api("/api/lint");
  App.emit("lint", App.lint);
}

$("#target").onchange = () => {
  $("#host").hidden = $("#target").value !== "host";
  $("#team").hidden = $("#target").value !== "robot";
};
$("#connect").onclick = async () => {
  if (App.connected() || App.state.waiting) {
    const was = App.connected();
    await App.api("/api/disconnect", {});
    App.state.waiting = false;
    App.toast(was ? "Disconnected." : "Stopped trying.");
    return;
  }
  $("#connect").disabled = true;
  $("#connect").textContent = "Connecting…";  // paintHeader leaves the label alone while disabled
  const to = { target: $("#target").value, host: $("#host").value,
    team: $("#target").value === "robot" ? $("#team").value.trim() : "" };
  const r = await App.api("/api/connect", to);
  $("#connect").disabled = false;
  if (!r.ok) App.modal(`<h2>Could not connect</h2><p>${esc(r.error)}</p>
      <p class="hint">Robot code must be running with Sloth Tune in it: press Deploy, or run
      <code>py -3.12 tools/slothtune robot deploy --project &lt;robot&gt;</code>, or start the simulator. With the robot on one network and the internet (or a VPN) on another, check how this laptop routes them.</p>
      <div class="row">${r.retry ? `<button class="btn primary" id="cc-keep" data-tip="connect.keep">Keep trying</button>` : ""}
        <button class="btn" id="cc-net" data-tip="net.check">Check the networks</button>
        <button class="btn" data-deploy data-tip="util.code-deploy">Deploy…</button>
        <button class="btn" onclick="App.closeModal()">Close</button></div>`, root => {
        const keep = $("#cc-keep", root);
        if (keep) keep.onclick = async () => {
          App.closeModal();
          const k = await App.api("/api/connect", { ...to, keep: true });
          if (!k.ok) App.toast(k.error, 6000); else App.state.waiting = true;
        };
        $("#cc-net", root).onclick = () => { App.closeModal(); checkNetworks(); };
      });
  else {
    // Decision 487: a read-only link says why at once: code still starting is not code without the library.
    if (r.readonly && r.message) App.toast(r.message, 14000);
    else App.toast(r.address ? `Connected to ${r.address}.` : "Connected.");
    App.state = await App.api("/api/state");
    askWhere(true);
    if (!r.readonly) App.syncNumbers();
    await refreshLint();
  }
};

// "On blocks" or "On the floor" is a person's word about the robot now. The server tells the robot
// UNSET on each new connection and whenever the robot code restarts (server.py, forget_where); each
// time, the checklist comes back for a person to tick again. Not in the simulator: it is always SIM.
let whereSeen = null;
function askWhere(now) {
  const w = App.state.where_asked || { n: 0 };
  const fresh = whereSeen !== null && w.n !== whereSeen;
  whereSeen = w.n;
  if (!(fresh || now) || !App.connected() || App.env() === "SIM" || App.state.target === "sim") return;
  const why = w.why === "restart" ? "The robot code restarted" : "Connected";
  if ($("#modal").hidden) openEnvironment(null, why);
  else App.toast(`${why}: say where the robot is again (the "Where" chip at the top).`, 6000);
}
// Decision 538: a robot that drops comes back on the same connection; one whose code came back with something
// else in it is connected to afresh (server.py refit). Said each time, before what it asks (askWhere).
let relinkSeen = null, wasLost = false;
function sayRelinked() {
  const st = App.state, r = st.relinked || { n: 0 };
  const fresh = relinkSeen !== null && r.n !== relinkSeen;
  relinkSeen = r.n;
  if (fresh && r.error) App.modal(`<h2>The robot runs a different version</h2><p>${esc(r.error)}</p>
    <div class="row"><button class="btn" onclick="App.closeModal()" autofocus>Close</button></div>`);
  else if (fresh && App.connected()) {
    App.toast(st.readonly ? st.readonly_why : r.why === "waited" ? "It answered: connected." : "The robot's code has Sloth Tune's library running now: connected in full.", st.readonly ? 14000 : 6000);
    if (!st.readonly) { App.syncNumbers(); refreshLint(); }
  } else if (wasLost && App.connected()) App.toast("The robot is back: connected again.");
  wasLost = !!st.lost && !st.relinking;
}
// Decision 181: after a restart of the robot code "On blocks" is kept (server.py watch_restart): said,
// not asked, with the Where chip at the top one tap away if the robot moved meanwhile.
let keptSeen = null;
function sayKept() {
  const k = App.state.where_kept || { n: 0 };
  const fresh = keptSeen !== null && k.n !== keptSeen;
  keptSeen = k.n;
  if (!fresh || !App.connected()) return;
  if (k.why === "another") App.toast(`Another laptop is on this robot and says "${whereWord(k.mode)}": kept here too. Changing Where at the top stops a test it is running.`, 12000);
  else App.toast("The robot code restarted: still On blocks. If the robot moved, change Where at the top.", 9000);
}

// ------------------------------------------------------------------ the robot's network, and the internet
// The Driver Station, this laptop's address, the firewall and the radios; and, for Claude, the
// laptop's own Wi-Fi with the VPN beside a USB Wi-Fi adapter on the robot's radio.
// tools/robot_preflight.ps1 reads it all (changing nothing) and slothtune/station.py judges it.
// Decision 684: { quiet: true } is the Troubleshoot walk asking. Its answer shows on the walk's own page, on
// the check it belongs to, so the window with every line closes when the check is done: thirty lines about
// versions and the VPN were a second guide in the middle of the first. App.netWindow opens it again. A check
// that could not run still says so in the window.
let netHeld = null;
async function checkNetworks(opts) {
  App.modal(`<h2>The robot's network</h2><p class="hint">Checking the Driver Station, this laptop, the firewall and the radios: about 15 seconds…</p>`);
  const r = await App.api("/api/netcheck", {});
  netHeld = r && !r.error ? r : null;
  if (opts && opts.quiet === true && netHeld) { App.closeModal(); return r; }
  netWindow(r);
  return r;
}
// Decision 734: the window opens at its top. The focus went to Close, at the far end of two dozen lines, so
// the window opened scrolled to the last of them; now the dialog itself takes it. It says how many lines
// there are to fix and to look at, and shows those first. Every line it read is folded under them, in the
// order it read them; ``all`` opens that fold (the walk's "See all it checked").
function netWindow(r, all) {
  const word = { ok: "ok", warn: "warn", fail: "error", info: "info" };
  const checks = r.checks || [], groups = [];
  for (const c of checks) {
    const g = c.group || "";
    if (!groups.length || groups[groups.length - 1].name !== g) groups.push({ name: g, checks: [] });
    groups[groups.length - 1].checks.push(c);
  }
  const NET_LESSONS = { learn: ["robot_network", "networktables", "nt_topics", "nt_timing", "dashboards"] };
  // Decision 735: a line to fix or to look at names the problems whose walk reads it (the reply's ``walks``).
  // The report is a way into the checks, asked one at a time; it is not the place to stop and guess.
  const walks = r.walks || {};
  const walk = c => ((walks[c.id] || []).length ? `<div class="small nc-walk"><span>Walk through it in Troubleshoot:</span>${walks[c.id].map(p =>
    `<button class="linkbtn" data-net-walk="${esc(p.id)}" data-tip="net.walk" data-quiet>${esc(p.title)}</button>`).join("")}</div>` : "");
  // Decision 738: a line from the Driver Station's log explains itself in up to eleven sentences, which were one
  // paragraph: five such lines filled two windows before the first link into a walk. Past NET_SAYS_WHOLE
  // sentences the first NET_SAYS_FIRST lead (what was found, and where to look), the way into the walk follows,
  // and the others are a fold of one-sentence lines. The words are the line's own, split as a check's are.
  const NET_SAYS_WHOLE = 3, NET_SAYS_FIRST = 2;
  const said = c => { const p = Trouble.sentences(c.why); return p.length > NET_SAYS_WHOLE ? [p.slice(0, NET_SAYS_FIRST).join(" "), p.slice(NET_SAYS_FIRST)] : [c.why, []]; };
  const more = rest => (rest.length ? `<details class="nc-says"><summary data-tip="net.more">More about this line: ${rest.length} more sentences</summary>
    <ul>${rest.map(x => `<li>${esc(x)}</li>`).join("")}</ul></details>` : "");
  const row = (c, where) => { const [lead, rest] = said(c); return `<div class="finding"><div class="head"><span class="level ${word[c.level] || ""}">${esc(c.level)}</span>
      <span class="title">${esc(c.title)}</span>${where && c.group ? `<span class="small muted nc-where">${esc(c.group)}</span>` : ""}</div><div class="why">${esc(lead)}</div>${where ? walk(c) : ""}${more(rest)}</div>`; };
  const fails = checks.filter(c => c.level === "fail"), warns = checks.filter(c => c.level === "warn");
  const lines = n => `${n} ${n === 1 ? "line" : "lines"}`;
  const first = (name, list) => (list.length ? `<h3>${name}</h3>${list.map(c => row(c, true)).join("")}` : "");
  App.modal(`<h2>The robot's network</h2>
    ${r.error ? `<div class="callout warn">${esc(r.error)}</div>` : `
    <p>${r.ok ? "<b>Nothing blocking.</b>" : `<b>${fails.length ? lines(fails.length) : "Something"} to fix</b>, then check again.`}${warns.length ? ` ${lines(warns.length)} to look at when there is time.` : ""}</p>
    ${first("To fix", fails)}${first("To look at", warns)}
    ${r.fix ? `<div class="callout warn"><b>One-time fix, as Administrator.</b> Open PowerShell as Administrator
      (right-click it, Run as administrator) and run:<pre class="diff">${esc(r.fix)}</pre>
      It sets the robot adapter's metric to 500, so it never carries the internet. Nothing else changes.</div>` : ""}
    <details class="nc-all"${all ? " open" : ""}><summary data-tip="net.all">Everything it checked: ${lines(checks.length)}</summary>
    ${groups.map(g => `${g.name ? `<h3>${esc(g.name)}</h3>` : ""}${g.checks.map(c => row(c)).join("")}`).join("")}</details>`}
    <div class="row learn-row"><span class="small muted" data-tip="net.learn">How it works:</span>${Learn.chips(NET_LESSONS.learn)}</div>
    <div class="row" data-nofocus><button class="btn" id="nc-again" data-tip="net.check">Check again</button>
      ${r.error ? "" : `<button class="btn" id="nc-save" data-tip="net.save">Save a copy to send</button>`}
      <button class="btn" onclick="App.closeModal()">Close</button></div>`, root => {
    $("#modal .modal-box").scrollTop = 0;   // the box is every window's: it kept where the last one was scrolled to
    $("#nc-again", root).onclick = checkNetworks;
    $$("[data-net-walk]", root).forEach(b => b.onclick = () => { App.closeModal(); Trouble.open(b.dataset.netWalk); });
    const sv = $("#nc-save", root);
    if (sv) sv.onclick = async () => {
      const s = await App.api("/api/netcheck/save", {});
      App.toast(s.ok ? `Saved: ${s.path}. Send that file to whoever is helping.` : s.error, 8000);
    };
  });
}
App.checkNetworks = checkNetworks;
App.netWindow = () => (netHeld ? netWindow(netHeld, true) : checkNetworks());
App.netHeld = () => !!netHeld;

for (const b of ["#abort", "#abort-pin", "#banner-abort"]) $(b).onclick = () => abortNow();
for (const b of ["#abort", "#abort-pin", "#banner-abort"]) {
  // By touch ABORT acts the moment a finger lands on it (touch.js): a panicked press that slides or
  // holds is still an ABORT. The click that follows is that same press, so it sends nothing more.
  let touchedAt = -1e9;
  $(b).addEventListener("pointerdown", e => { if (e.pointerType === "touch") { touchedAt = performance.now(); abortNow(); } });
  $(b).addEventListener("click", e => { if (performance.now() - touchedAt < 2000) { touchedAt = -1e9; e.stopImmediatePropagation(); } }, true);
}
// Touch (11-28): the banner's ABORT is a long reach from the button just pressed, inside the 1 s
// count. A second tap on a motor button while the count runs cancels it, where the finger already is.
window.addEventListener("click", e => {
  if (!starting || e.pointerType !== "touch" || !(e.target.closest && e.target.closest(".btn.moves"))) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  abortNow();
}, true);
// Esc sends ABORT whenever a test is running, whatever else it closes. With nothing running and a
// dialog or the lessons open, Esc only closes them; otherwise it sends ABORT anyway, and the toast
// says whether anything was running, so "stopped" never becomes a message students learn to ignore.
function testRunning() {
  return !!starting || !!((((App.live || {}).test) || {}).running || ((App.state || {}).test || {}).running);
}

// ------------------------------------------------------------------ starting a motor (decision 160)
// One second between Run and the motor: the bar says what is about to move and on what, and Esc or
// ABORT cancels it before the test is sent. Practice-pod runs move nothing and start at once.
const START_MS = 1000;
let starting = null;
function endStart(go) {
  const s = starting;
  if (!s) return;
  clearTimeout(s.timer);
  starting = null;
  paintHeader();
  s.resolve(go);
}
/** The robot code's WPILib year as a number (2026; 2027 is a SystemCore with the FIRST Driver
 * Station), or null when no project says (server.py api_state "year": "2026", "2027_alpha7"). */
App.wpiYear = () => { const m = /^\s*(20\d\d)/.exec(String((App.state || {}).year || "")); return m ? +m[1] : null; };
/** Words for the robot code's year: ``old`` for 2026, ``neu`` for 2027 (SystemCore), and when the
 * year isn't known ``both`` (default: the 2026 words, then the 2027 ones in brackets). */
App.byYear = (old, neu, both) => {
  const y = App.wpiYear();
  return y === null ? (both || `${old} (${neu} on a 2027 SystemCore)`) : y >= 2027 ? neu : old;
};
/** The Driver Station's mode for a test by hand: Test in 2026, Utility in 2027. */
App.testMode = () => App.byYear("Test", "Utility", "Test (Utility on a 2027 SystemCore)");
/** The robot by its own name: "Robot 1745" (the project's team number), else the robot code's name. */
function robotName() {
  const st = App.state || {};
  return st.team ? `Robot ${st.team}` : (st.robot && st.robot.name) || "";
}
const POD_WORD = { FL: "front left", FR: "front right", BL: "back left", BR: "back right" };
/** Which part a test drives, in words: a pod ("front left"), a mechanism, or every wheel. */
function runWho(test, module, args) {
  const pod = POD_WORD[abbr(module)];
  if (pod) return pod;
  const sys = args && args.system != null && App.systemName ? App.systemName(args.system) : "";
  if (sys) return sys;
  return /^(steer_step|drive_step|drive_ff|slip|spin_ff)$/.test(test) ? "every wheel" : "";
}
/** What a test about to start moves, in words, when its button did not say: "steers front left". */
function moveWords(test, module, args) {
  const verb = { steer_step: "steers", drive_step: "spins", drive_ff: "spins", slip: "pushes", spin: "spins the robot",
    spin_ff: "spins the robot", straight: "drives the robot", maneuver: "drives the robot", pdh_map: "pulses each swerve motor",
    drive_backlash: "pushes each drive motor gently", heading: "drives the robot out and back",
    motor_test: "spins a motor" }[test] || "moves";
  const who = runWho(test, module, args);
  return /robot|motor/.test(verb) || !who ? verb : `${verb} ${who}`;
}
// Decision 157: ABORT that stopped a test is not a 3 s toast. The bar stays where the test's row was,
// saying when it stopped and whether the robot says its motors are idle, until Dismiss, Esc again or
// the next test. ``quiet``: Esc putting that away, which still sends ABORT but says nothing new.
async function abortNow(quiet) {
  if (App.unlatchDeadman) App.unlatchDeadman();   // decision 239: ABORT lets go of Tap to hold too
  // A test still counting down (decision 160) was never sent: cancelling it is the whole stop, so the
  // bar holds no "Stopped by ABORT". ABORT still goes to the robot (harmless, and Esc always sends it).
  if (starting) {
    endStart(false);
    App.api("/api/abort", {}).catch(() => {});
    return;
  }
  const running = testRunning() || barRunning();
  if (running) holdStop();
  let r;
  try { r = await App.api("/api/abort", {}); } catch (e) { r = { ok: false, error: "the tool's server did not answer" }; }
  if (running && stopHeld && r.ok === false) stopHeld.failed = r.error || r.message || "the robot did not answer";
  if (running) paintHeader();
  else if (!quiet) App.toast("Esc always sends ABORT. Nothing was running.");
}

// ------------------------------------------------------------------ what ABORT left (decision 157)
// Held from a person's ABORT until Dismiss, Esc a second time or the next test: when it stopped (the
// laptop's clock, 12-hour), then, once the robot says so, "motors idle", in calm colors. Anything
// else the robot reports (the test still RUNNING, a motor still driven, no robot) is said instead,
// with what to do. The row is not a live region while stopped: #stop-say says the outcome once.
let stopHeld = null;
const clock12 = d => `${d.getHours() % 12 || 12}:${String(d.getMinutes()).padStart(2, "0")} ${d.getHours() < 12 ? "AM" : "PM"}`;
function holdStop() {
  if (stopHeld) { stopHeld.since = performance.now(); stopHeld.failed = null; return; }   // ABORT again
  const L = App.live || {}, t = L.test || {}, st = L.status || {};
  stopHeld = { at: new Date(), since: performance.now(), seq: t.running ? t.seq : st.seq,
    focus: document.activeElement, verdict: "", said: "", failed: null };
  $("#stop-say").textContent = "";
}
function clearStop() {
  if (!stopHeld) return;
  stopHeld = null;
  $("#stop-say").textContent = "";
}
function dismissStop() {
  if (!stopHeld) return;
  const back = stopHeld.focus, had = document.activeElement;
  clearStop();
  paintHeader();
  // Focus is never moved by the stop; only Dismiss, going away under it, hands it back.
  if (had !== $("#stop-dismiss") && had !== document.body) return;
  const can = el => !!el && el.isConnected && !el.closest("[inert]") && el.getClientRects().length > 0;
  const to = [back, $(".tabs button.on")].find(can);
  if (to) to.focus();
}
$("#stop-dismiss").onclick = () => dismissStop();
/** What the robot says since ABORT: {kind: unsure | idle | moving, word, msg}. Idle, once seen, stays. */
function stopVerdict() {
  const s = stopHeld, at = clock12(s.at);
  if (s.failed) return { kind: "moving", word: "ABORT not sent", msg: `at ${at}: ${s.failed}. Disable the robot at the Driver Station.` };
  const L = App.live || {}, st = L.status || {}, live = L.live;
  if (!App.connected() || !live) {
    return { kind: "moving", word: "ABORT sent", msg: `at ${at}, but the robot is not connected, so it cannot say its motors stopped. Disable it at the Driver Station.` };
  }
  if (s.verdict !== "idle") {
    const abs = a => (a || []).filter(v => v != null && isFinite(v)).map(Math.abs);
    const volts = Math.max(0, ...abs(live.drive_volts), ...abs(live.steer_volts));
    const duty = Math.max(0, ...abs((live.motors || []).map(m => m.duty)));
    const busy = st.state === "RUNNING" || st.state === "WAITING";
    const why = busy ? `the robot still reports ${testName(st.test || "a test")} ${st.state}`
      : volts > 1 ? `a motor still shows ${fmt(volts, 1)} V` : duty > 0.08 ? `a motor is still driven at ${Math.round(duty * 100)}%` : "";
    if (!why) s.verdict = "idle";
    else if (performance.now() - s.since < 1500) {
      return { kind: "unsure", word: "Stopping:", msg: `ABORT sent at ${at}. Waiting for the robot to say its motors are idle.` };
    } else return { kind: "moving", word: "ABORT sent", msg: `at ${at}, but ${why}. Press ABORT again, or disable the robot at the Driver Station.` };
  }
  return { kind: "idle", word: "Stopped by ABORT", msg: `at ${at} · motors idle`, say: `Stopped by ABORT at ${at}. Motors idle.` };
}
function paintStop() {
  const v = stopVerdict(), banner = $("#banner"), cls = "banner stop " + v.kind;
  if (banner.className !== cls) banner.className = cls;
  sayText($("#stop-word"), v.word);
  sayText($("#stop-msg"), v.msg);
  // Said once, when the robot has answered (and again only if the answer changes).
  if (v.kind !== "unsure" && stopHeld.said !== v.kind) {
    stopHeld.said = v.kind;
    $("#stop-say").textContent = v.say || `${v.word} ${v.msg}`;
  }
}

$("#env-chip").onclick = () => openEnvironment();
$("#tags-chip").onclick = () => openEnvironment();

function openEnvironment(preset, why) {
  if (!App.connected()) { App.toast("Connect first."); return; }
  const env = App.state.environment || {};
  const sim = App.env() === "SIM";
  let mode = preset || (env.requested && env.requested !== "UNSET" ? env.requested : "BLOCKS");
  // The robot keeps meters and m/s; a person types inches and ft/s.
  const inches = m => m > 0 ? Math.round(U.inches(m)) : "";
  const cap = +U.fps(env.speed_cap || 1.0).toFixed(1);
  // Decision 183: one stack, so the cards, the AprilTags box, the checks and Set have room between them.
  App.modal(`<div class="stack"><h2>Where is the robot?</h2>
    <p>${why ? `<b>${esc(why)}: say where the robot is, and tick each check again.</b> ` : ""}This decides which tests may run and how the robot keeps everyone safe. ${sim ? "<b>Simulation is always SIM.</b>" : ""}</p>
    <div class="grid2" role="radiogroup" aria-label="Where is the robot?">
      <label class="envopt" data-mode="BLOCKS" data-tip="env.blocks"><input type="radio" name="env-mode" value="BLOCKS" class="envradio" ${mode === "BLOCKS" ? "checked autofocus" : ""}><b>On blocks</b>
        <span class="hint">Frame on blocks, all four wheels clear of the floor. Wheels spin only while someone holds the deadman; the robot must not move. If it turns, or a wheel works like it carries weight, the test stops.</span></label>
      <label class="envopt" data-mode="FIELD" data-tip="env.field"><input type="radio" name="env-mode" value="FIELD" class="envradio" ${mode === "FIELD" ? "checked autofocus" : ""}><b>On the floor</b>
        <span class="hint">It will really drive. Bumpers on first. Every motion test needs the deadman held, fits in the space below, and stops on impact or any stick.</span></label>
    </div>
    <div id="field-opts" class="stack">
      <div class="row">
        <label class="gain" data-tip="env.ahead">Clear floor ahead (in)<input type="number" id="env-fwd" step="1" min="0" value="${inches(env.space_forward)}"></label>
        <label class="gain" data-tip="env.side">Clear to each side (in)<input type="number" id="env-side" step="1" min="0" value="${inches(env.space_side)}"></label>
        <label class="gain" data-tip="env.cap">Speed cap (ft/s)<input type="number" id="env-cap" step="0.1" min="0.3" max="9.8" value="${cap}"></label>
      </div>
      <p class="hint">Measure the space; do not guess. Tests are sized to fit inside it and the robot stops if it leaves it.</p>
    </div>
    <label class="row" data-tip="env.tags"><input type="checkbox" id="env-tags" ${env.apriltags ? "checked" : ""}> <span>AprilTags are on this field
      <span class="hint" style="display:block">${env.vision_available ? "Robot code has a vision source." : "Robot code has no vision source yet; tests use the gyro and a tape measure."}</span></span></label>
    <div id="env-checks" class="stack"></div>
    <div class="row"><button class="btn primary" id="env-save" disabled data-tip="env.set" data-needs-library>Set</button>
      <button class="btn" id="env-cancel">Cancel</button></div></div>`, root => {
    // Each check is its own box, ticked by a person: Set waits for every one.
    const CHECKS = {
      FIELD: `<label class="row" data-tip="env.bumpers"><input type="checkbox" class="env-check"> The bumpers are on.</label>
        <label class="row" data-tip="env.confirm"><input type="checkbox" class="env-check"> People are clear of the robot's path.</label>
        <label class="row" data-tip="env.confirm"><input type="checkbox" class="env-check"> The person holding the deadman can see the robot.</label>`,
      BLOCKS: `<label class="row" data-tip="env.confirm"><input type="checkbox" class="env-check"> All four wheels are off the floor and free to spin, hands are clear of them, and the person holding the deadman can see them.</label>`,
    };
    const sync = () => {
      $$(".envopt", root).forEach(o => o.classList.toggle("on", o.dataset.mode === mode));
      $$(".envradio", root).forEach(r => { r.checked = r.value === mode; });
      $("#field-opts", root).hidden = mode !== "FIELD";
      $("#env-checks", root).innerHTML = CHECKS[mode] || "";
      $("#env-save", root).disabled = true;
      $$(".env-check", root).forEach(c => c.onchange = () => {
        $("#env-save", root).disabled = !$$(".env-check", root).every(x => x.checked);
      });
    };
    // A real radio group: Tab reaches it, the arrow keys choose, and a click on the card still works.
    $$(".envradio", root).forEach(r => r.onchange = () => { if (r.checked) { mode = r.value; sync(); } });
    $("#env-cancel", root).onclick = () => App.closeModal();
    $("#env-save", root).onclick = async () => {
      const capFps = +$("#env-cap", root).value;
      const body = { mode, apriltags: $("#env-tags", root).checked, speed_cap: capFps > 0 ? U.mpsFromFps(capFps) : 1.0 };
      if (mode === "FIELD") {
        body.space_forward = U.mFromIn(+$("#env-fwd", root).value);
        body.space_side = U.mFromIn(+$("#env-side", root).value);
        body.bumpers = true;  // its box is ticked: Set waits for every check
      }
      const r = await App.api("/api/env", body);  // needs-library: #env-save
      if (!r.ok) { App.toast(r.error); return; }
      App.closeModal();
      App.toast("The robot now knows it is " + (mode === "FIELD" ? "on the floor." : "on blocks."));
    };
    sync();
  });
}

document.addEventListener("keydown", e => {
  if (e.key === "Escape") {
    const open = !$("#modal").hidden || !!document.querySelector(".learn-drawer:not([hidden])");
    // A running test always stops. Otherwise Esc closes what is open first: a dialog, the lessons, or a
    // card that took the key itself (preventDefault, e.g. a Wiring hover card) sends no ABORT.
    const card = [...document.querySelectorAll('#learn-tip, [role="tooltip"]')].some(t => !t.hidden && t.getClientRects().length);
    // With ABORT's stop held and nothing running, Esc a second time puts it away once the robot says
    // its motors are idle (and sends ABORT again, quietly: Esc always does).
    if (stopHeld && !testRunning() && !barRunning() && !open && !card && !e.defaultPrevented) {
      abortNow(true);
      if (stopHeld.verdict === "idle") dismissStop();
      return;
    }
    if (testRunning() || (!open && !card && !e.defaultPrevented)) abortNow();
    if (!$("#modal").hidden) App.closeModal();
    return;
  }
  // Tab stays inside an open dialog: from the last control to the first, and back.
  if (e.key === "Tab" && !$("#modal").hidden) {
    const box = $("#modal .modal-box");
    const all = $$("button, [href], input, select, textarea, summary, [tabindex]:not([tabindex='-1'])", box)
      .filter(el => !el.disabled && !el.hidden && el.getClientRects().length);
    if (!all.length) { e.preventDefault(); box.focus(); return; }
    const first = all[0], last = all[all.length - 1];
    if (e.shiftKey && (document.activeElement === first || document.activeElement === box)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && (document.activeElement === last || !box.contains(document.activeElement))) { e.preventDefault(); first.focus(); }
  }
});

// What the dialog covers: inert while it is open, so neither Tab nor a screen reader reaches it. The
// toast stays out of it: it is the page's live region and still speaks.
let modalOpener = null, modalHome = null;
// The button that shows the block holding ``el`` (Help, for the Help menu's Installers), kept when a
// dialog opens: if the block is shut by the time the dialog closes, focus goes back to that button.
function disclosureOf(el) {
  for (let p = el && el.parentElement; p && p !== document.body; p = p.parentElement) {
    if (!p.id) continue;
    const b = document.querySelector(`[aria-controls="${CSS.escape(p.id)}"]`);
    if (b && !p.contains(b)) return b;
  }
  return null;
}
function setBehindModal(on) {
  for (const el of document.body.children) {
    // The phone's pinned ABORT sits above the dialog and must always work.
    if (el.id === "modal" || el.id === "toast" || el.id === "refusal" || el.id === "abort-pin" || el.tagName === "SCRIPT") continue;
    if (on && !el.inert) { el.inert = true; el.dataset.modalInert = "1"; }
    else if (!on && el.dataset.modalInert) { el.inert = false; delete el.dataset.modalInert; }
  }
}

// ------------------------------------------------------------------ deadman: the Hold to run button
// Held by mouse or touch, refreshed every 100 ms; anything that could mean "let go" lets go. Never a
// key: on the Driver Station laptop SPACE is the Driver Station's E-STOP, whatever has focus.
let deadmanTimer = null;
function holdDeadman(e) {
  if (App.readonly()) return;  // a hold, not a click: the click guard below can't see it
  if (e.pointerType === "mouse" && e.button !== 0) return;
  e.preventDefault();
  try { e.currentTarget.setPointerCapture(e.pointerId); } catch (_) { /* released anyway on pointerup */ }
  if (deadmanTimer) return;
  const send = () => App.api("/api/deadman", { held: true });  // needs-library: #hold
  send();
  deadmanTimer = setInterval(send, 100);
  $("#hold").classList.add("held");
  $("#hold").textContent = "Holding: let go to stop";
}
function releaseDeadman() {
  // needs-library: none - sends only after a hold started, and #hold is marked
  if (deadmanTimer) { clearInterval(deadmanTimer); deadmanTimer = null; App.api("/api/deadman", { held: false }); }
  $("#hold").classList.remove("held");
  $("#hold").textContent = "Hold to run";
}
$("#hold").addEventListener("pointerdown", holdDeadman);
["pointerup", "pointercancel", "lostpointercapture"].forEach(ev => $("#hold").addEventListener(ev, releaseDeadman));
$("#hold").addEventListener("contextmenu", e => e.preventDefault());  // a long press on a phone
// Enter on Hold to run (a click with no pointer) holds nothing: it says what does (decision 156).
$("#hold").addEventListener("click", e => {
  if (e.detail === 0) App.toast("Hold to run works by mouse, touch or the tester's joystick right bumper. No key holds it: SPACE is the Driver Station's E-STOP.", 6000);
});
window.addEventListener("blur", releaseDeadman);
document.addEventListener("visibilitychange", () => { if (document.hidden) releaseDeadman(); });

// Decision 239 (Stuart 12-05: "a toggle that I can press for it, but if you press any other button or
// click anywhere on the screen it stops"): Tap to hold holds the deadman with nobody's hand on it; the
// first click or tap anywhere (Tap to hold again included), any key, ABORT, leaving the window or the
// page hidden lets go at once. Mouse or touch only, never a key (SPACE is the E-STOP).
let latched = false;
function latchDeadman(e) {
  if (App.readonly() || latched) return;
  if (e.pointerType === "mouse" && e.button !== 0) return;
  e.preventDefault();
  latched = true;
  const send = () => App.api("/api/deadman", { held: true });  // needs-library: #hold-latch
  send();
  if (deadmanTimer) clearInterval(deadmanTimer);
  deadmanTimer = setInterval(send, 100);
  const b = $("#hold-latch");
  b.classList.add("held");
  b.setAttribute("aria-pressed", "true");
  b.textContent = "Held: tap anywhere to stop";
  // Armed after this tap is over, so the tap that latched it doesn't also let go.
  setTimeout(() => {
    if (!latched) return;
    document.addEventListener("pointerdown", unlatch, true);
    document.addEventListener("keydown", unlatch, true);
  }, 0);
}
function unlatch() {
  if (!latched) return;
  latched = false;
  document.removeEventListener("pointerdown", unlatch, true);
  document.removeEventListener("keydown", unlatch, true);
  releaseDeadman();
  const b = $("#hold-latch");
  b.classList.remove("held");
  b.setAttribute("aria-pressed", "false");
  b.textContent = "Tap to hold";
  // The click that let go still does what it was aimed at: ABORT above all, never swallowed here.
}
$("#hold-latch").addEventListener("pointerup", latchDeadman);
$("#hold-latch").addEventListener("click", e => {
  if (e.detail === 0) App.toast("Tap to hold works by mouse or touch only. No key holds it: SPACE is the Driver Station's E-STOP.", 6000);
});
window.addEventListener("blur", () => unlatch());
document.addEventListener("visibilitychange", () => { if (document.hidden) unlatch(); });
App.unlatchDeadman = unlatch;

// ------------------------------------------------------------------ polling
// A chip's classes: "chip", its own (data-chip), and its state. Rewritten on every repaint, so
// nothing else may add classes to a chip.
// Decision 219 (Stuart 12-05, no "2 more"): a chip with an icon (data-icon) shows ``short`` beside it
// (or the icon alone when short is ""); its whole words go to a screen reader and lead its tip.
function setChip(el, text, cls, short) {
  const iconic = short !== undefined && el.hasAttribute("data-icon");
  const shown = iconic ? short : text;
  if (el.textContent !== shown) el.textContent = shown;
  if (iconic) {
    if (el.getAttribute("aria-label") !== text) el.setAttribute("aria-label", text);
    if (el.dataset.say !== text) el.dataset.say = text;
  } else if (el.hasAttribute("aria-label") && el.dataset.say) { el.removeAttribute("aria-label"); delete el.dataset.say; }
  const want = ["chip", el.dataset.chip, cls].filter(Boolean).join(" ");
  if (el.className !== want) el.className = want;
}
// Decision 202 (Black team 12-03: 11 e-stops, every one "DS Spacebar EStop" from a space typed into a
// chat on the Driver Station laptop): while the robot is e-stopped, say what does it and how to get it
// back. The Driver Station takes the space bar from every keyboard and every window, so nothing here
// can stop it; a space typed on this page just before is said, so the cause is plain.
let spaceAt = -1e9, estopSaid = null;
document.addEventListener("keydown", e => { if (e.code === "Space" || e.key === " ") spaceAt = performance.now(); }, true);
function paintEstop(mode) {
  const el = $("#estop-note");
  if (mode !== "ESTOP") { estopSaid = null; if (!el.hidden) el.hidden = true; return; }
  if (estopSaid === null) estopSaid = performance.now() - spaceAt < 1500;
  const text = "E-STOPPED. The Driver Station e-stops the robot on the space bar, from any keyboard and any window: "
    + "a space typed into a chat or a prompt on this laptop does it" + (estopSaid ? " (one was typed on this page just now)" : "")
    + ". To get it back: " + App.byYear("Restart Robot Code (Driver Station, Diagnostics tab), about 20 s, then enable. ",
      "hold Esc and I together for a second on the Driver Station laptop (or Restart Robot Code, FIRST Driver Station, Settings tab), then enable. ",
      "Restart Robot Code (Driver Station, Diagnostics tab; the 2027 FIRST Driver Station: hold Esc and I for a second, or its Settings tab), then enable. ")
    + "While the robot is connected, type messages on another device (Enter on this laptop disables it the same way).";
  if (el.textContent !== text) el.textContent = text;
  if (el.hidden) el.hidden = false;
}
// UTILITY: a 2027 SystemCore's name for test mode (standardnt.py).
const MODE_WORD = { DISABLED: "Disabled", ESTOP: "E-STOPPED", TELEOP: "Enabled (teleop)", AUTO: "Enabled (auto)", TEST: "Enabled (test)",
  UTILITY: "Enabled (utility)" };
// Read-only links (standardnt.py): the page's actions that write to the robot, as the server lists them.
const ROBOT_WRITES = ["/api/test", "/api/env", "/api/gyro/command", "/api/gains", "/api/motors/clear-sticky",
  "/api/motors/override", "/api/systems/gains", "/api/battery/pick", "/api/controllers/robot", "/api/newfield/sweep",
  "/api/sim", "/api/deadman", "/api/autotune/start", "/api/autotune/continue", "/api/systems/autotune/start",
  "/api/systems/autotune/continue", "/api/leds/try"];
// An auto-tune on a made-up practice model drives nothing on the robot, so read-only lets it through
// (server.practice_only decides from the running tuner; a continue says which it is as a hint).
function practiceOnly(path, body) {
  if (path === "/api/autotune/start") return !!body && body.target === "practice";
  if (path.endsWith("/autotune/start") || path.endsWith("/autotune/continue")) return !!body && !!body.practice;
  return false;
}
// Decision 158: the words every progress view uses in the simulator (App.practiceTag).
const PRACTICE_WORDS = "Practice: doesn't count";
const RO_SHORT = "Read-only: Sloth Tune's library isn't running in this robot's code, so tests, gains and the deadman are off.";
$("#mode-chip").addEventListener("click", () => { if (App.readonly()) App.toast(App.state.readonly_why || RO_SHORT, 9000); });
document.addEventListener("click", e => {
  const b = App.readonly() && e.target.closest && e.target.closest("[data-needs-library]");
  if (b) { e.preventDefault(); e.stopImmediatePropagation(); App.refuse(b, App.state.readonly_why || RO_SHORT); }
}, true);
// A control that needs the library: on a read-only link, shown off and still focusable so its tip
// says why (a tap says it too). Run when the header paints and when the page draws new controls (a
// modal, a tab's body), so a control drawn later is marked as it appears.
function paintNeedsLibrary() {
  const ro = App.readonly(), why = (App.state && App.state.readonly_why) || RO_SHORT;
  $$("[data-needs-library], [data-ro-marked]").forEach(b => {
    const want = ro && b.hasAttribute("data-needs-library");
    if (want === b.hasAttribute("data-ro-marked") && (!want || b.dataset.tipNow === why)) return;
    if (want) { b.setAttribute("aria-disabled", "true"); b.dataset.tipNow = why; b.setAttribute("data-ro-marked", ""); }
    else { b.removeAttribute("aria-disabled"); delete b.dataset.tipNow; b.removeAttribute("data-ro-marked"); }
  });
}
let roQueued = false;
new MutationObserver(() => {
  if (roQueued || !(App.readonly() || document.querySelector("[data-ro-marked]"))) return;
  roQueued = true;
  requestAnimationFrame(() => { roQueued = false; paintNeedsLibrary(); });
}).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-needs-library"] });

// How long a running test has left, from how fast its progress has moved so far. Only time spent
// RUNNING counts (a test WAITING for the deadman has its clock stopped), and nothing is guessed
// before 5% or 2 s: a number that swings wildly is worse than none.
let runClock = null;
function timeLeft(key, state, p) {
  const now = performance.now();
  if (!runClock || runClock.key !== key) runClock = { key, ms: 0, at: now };
  if (state === "RUNNING") runClock.ms += now - runClock.at;
  runClock.at = now;
  if (!(p >= 0.05 && p < 1) || runClock.ms < 2000) return "";
  const s = Math.max(1, Math.round(runClock.ms * (1 - p) / p / 1000));
  return s >= 90 ? `about ${Math.round(s / 60)} min left` : `about ${s} s left`;
}

function paintHeader() {
  const st = App.state, live = App.live && App.live.live;
  const on = App.connected();
  const btn = $("#connect");
  // Written only when it changes: this runs ten times a second.
  const btnWord = on ? "Disconnect" : st.waiting ? "Stop trying" : "Connect";
  if (!btn.disabled && btn.textContent !== btnWord) btn.textContent = btnWord;
  btn.classList.toggle("primary", !on && !st.waiting);  // when nothing is connected, Connect is the one thing to do
  // Connected, what it is connected to is the chips' to say (the robot's name, Simulator), and the
  // choice can't change until Disconnect: it gives its room back, so the header stays one row at
  // 1536 px with every chip (decision 154). It is back the moment the link drops.
  setHidden($("#target"), on);
  setHidden($("#host"), on || $("#target").value !== "host");
  setHidden($("#team"), on || $("#target").value !== "robot");
  if (on && st.target && document.activeElement !== $("#target") && $("#target").value !== st.target) $("#target").value = st.target;
  const env = App.env(), ro = App.readonly();
  // Read-only: where the robot is, the battery pick, AprilTags and the deadman need the library.
  ["env-chip", "battery-chip", "tags-chip"].forEach(id => setHidden($("#" + id), !on || ro));
  setHidden($("#bus-chip"), !on);
  setHidden($("#deadman-chip"), !(on && !ro && (env === "FIELD" || env === "BLOCKS")));
  if (document.body.classList.contains("readonly") !== ro) document.body.classList.toggle("readonly", ro);
  paintNeedsLibrary();
  paintEstop(on && live ? live.mode : null);
  if (on && live) {
    const m = live.mode;
    // On a phone the robot code's name is the picker beside it: the chip says only the mode, so
    // Where and the voltage fit beside it (decision 156).
    const named = LAPTOP.matches && st.robot && st.robot.name;
    setChip($("#mode-chip"), (ro ? "Read-only · " : named ? st.robot.name + " · " : "") + (MODE_WORD[m] || m),
      m === "DISABLED" ? "" : m === "ESTOP" ? "bad" : "warn");
    // Disabled, the battery is at rest: grade it like the charge check (12.8 charged, under 12.5
    // charge it). Enabled, it sags with load: orange under 12.2, red under 11.5.
    setChip($("#bus-chip"), ...busChip(live));
  } else {
    setChip($("#mode-chip"), on ? "Connected · waiting for data"
      : st.waiting ? `Waiting for the ${($("#target").value === "sim") ? "simulator" : "robot"} to answer…` : st.relinking ? "Connecting again…" : st.lost ? `Lost the ${st.target === "sim" ? "simulator" : "robot"} · reconnecting` : "Not connected", !on && st.lost ? "warn" : "");
    setChip($("#bus-chip"), "Voltage –", "", "–");
  }
  if (typeof Battery !== "undefined") Battery.paintChip(on && live, st.robot);
  setChip($("#env-chip"), whereWord(env), env === "UNSET" || env === "FIELD" ? "warn" : env === "BLOCKS" ? "info" : env === "SIM" ? "good" : "");
  const tags = st.environment && st.environment.apriltags;
  // Decision 219: the tag icon alone; blue when on, gray and struck through when off.
  setChip($("#tags-chip"), "AprilTags " + (tags ? (st.environment.vision_in_use ? "on" : "on, no source") : "off"), tags ? "info" : "off", "");
  const held = App.live && App.live.deadman;
  // One controller plugged in lands on port 0, where its right bumper is the robot code's own button.
  const noPad = !held && App.live && App.live.deadman_controller === false;
  const deadman = [held ? "Deadman: HELD" : noPad ? "Deadman: no port 1 controller" : "Deadman: not held", held ? "good" : noPad ? "warn" : "",
    held ? "Held" : noPad ? "No pad" : ""];   // decision 219: beside the controller icon (the banner keeps the words)
  setChip($("#deadman-chip"), ...deadman);
  // Decision 593: another Sloth Tune on this robot too (its page, or a command line).
  const tools = on && st.laptops || [];
  setHidden($("#laptops-chip"), tools.length < 2);
  if (tools.length > 1) setChip($("#laptops-chip"), `${tools.length} copies of Sloth Tune on this robot: ${[...new Set(tools)].join(", ")}`, "info", String(tools.length));
  paintBuild(st.build, st.update);

  const t = (App.live && App.live.test) || st.test || {};
  const robot = (App.live && App.live.status) || st.status || {};
  // While a test from this laptop runs, the server's copy of its status is the one matched to it by
  // sequence number: the robot's own status can still carry the previous test's words (decision 153).
  const status = t.running ? { test: t.test, state: t.state, message: t.message, progress: t.progress, seq: t.seq } : robot;
  const banner = $("#banner");
  const running = barRunning();
  // A new test puts away what the last ABORT left (decision 157); until then the row says that.
  if (stopHeld && running && status.seq != null && status.seq !== stopHeld.seq) clearStop();
  const stopped = !!stopHeld;
  setHidden(banner, !(running || stopped));
  setHidden($("#banner-stop"), !stopped);
  if ((!running || stopped) && deadmanTimer) releaseDeadman();
  if (!running) runClock = null;
  if (stopped) paintStop();
  else if (running) {
    const waiting = !starting && (status.state === "WAITING" || t.state === "WAITING");
    const bannerCls = "banner" + (starting ? " starting" : waiting ? " waiting" : "");
    if (banner.className !== bannerCls) banner.className = bannerCls;
    // Written only when it changes: it is a live region, and this repaints ten times a second.
    const say = sayText;
    const test = starting ? starting.test : status.test || t.test || "test";
    if (starting) {
      // Decision 160: what is about to move and on what, before anything is sent; said once.
      say($("#banner-state"), "Starting in 1 s");
      // By touch there is no Esc: ABORT is the one way (touch.js).
      say($("#banner-msg"), `${cap(starting.what)} on ${App.onWhat()}. ${typeof Touch !== "undefined" && Touch.on() ? "Tap ABORT, or the button again, to cancel." : "Esc or ABORT cancels."}`);
      const barW = Math.min(100, Math.round(100 * (performance.now() - starting.at) / START_MS)) + "%";
      if ($("#banner-bar").style.width !== barW) $("#banner-bar").style.width = barW;
      say($("#banner-left"), "");
    } else {
      // Decision 160: what is being driven and where ("Steering · front left", "Running on the
      // simulator"), and the robot's own words only when they say something the state does not.
      const state = status.state || t.state || "";
      say($("#banner-state"), [testName(test), runWho(test, t.module, t.args)].filter(Boolean).join(" · "));
      // The sensor readout's line names every sensor: the banner says only how far it has got.
      const msg = status.message || t.message || "", sl = App.sensorLine(msg);
      const seen = sl ? Object.values(sl) : [];
      const news = sl ? `${seen.filter(x => x.changed).length} of ${seen.length} sensors changed so far. Trip each one by hand; Stop on the Bring-up tab when done.`
        : sayNew(msg, state) ? msg : "";
      // Between two auto-tune rounds the last round's "done" would mislead: the tuner says what's next.
      const between = tunerBetween() && !t.running && state !== "RUNNING" && state !== "WAITING";
      say($("#banner-msg"), between ? App.live.tuner.message || "Auto-tune: the next round starts in a moment. Keep holding."
        : `${STATE_ON[state] || cap(state.toLowerCase()) + " on"} ${App.onWhat()}${news ? ": " + news : "."}`);
      const p = status.progress || t.progress || 0;
      const barW = Math.round(100 * p) + "%";
      if ($("#banner-bar").style.width !== barW) $("#banner-bar").style.width = barW;
      const left = timeLeft((status.test || t.test || "") + ":" + (status.seq != null ? status.seq : ""), state, p);
      // Decision 157: the step it is on, when the test's plan says it (testplan.py), else how much is done.
      const step = t.running && state === "RUNNING" && Array.isArray(t.step) ? t.step : null;
      const done = step ? (step[0] ? `step ${step[0]} of ${step[1]}` : `getting ready, then ${step[1]} steps`) : p > 0 && p < 1 ? barW + " done" : "";
      say($("#banner-left"), done && (left ? done + " · " + left : done));
    }
    // Only a test that moves a motor needs the deadman (MOVES, at the top).
    const deadmanToo = (env === "FIELD" || env === "BLOCKS") && MOVES.includes(test);
    setHidden($("#banner-hold"), !deadmanToo);
    // The header's mode, voltage and deadman chips are under this row: it says them too, the same way
    // (decision 160: Enabled or Disabled is what a person checks before a motor moves).
    setHidden($("#banner-mode"), !(on && live));
    if (on && live) setChip($("#banner-mode"), MODE_WORD[live.mode] || live.mode, live.mode === "DISABLED" ? "" : live.mode === "ESTOP" ? "bad" : "warn");
    setHidden($("#banner-bus"), !(on && live));
    if (on && live) setChip($("#banner-bus"), ...busChip(live));
    setHidden($("#banner-dead"), !(deadmanToo && !ro));
    if (deadmanToo && !ro) setChip($("#banner-dead"), ...deadman);
  }
  // Decision 154: on a laptop the row lies over the header, so what it covers is out of reach too
  // (and stays inert behind an open dialog); an open Help menu closes under it.
  const top = $(".top"), over = (running || stopped) && LAPTOP.matches, inert = over || !!top.dataset.modalInert || !!top.dataset.drawerInert;
  if (top.inert !== inert) top.inert = inert;
  if (over && !$("#help-list").hidden) { $("#help-list").hidden = true; $("#help").setAttribute("aria-expanded", "false"); }
  // No hover cards while a test runs (learn.js): one open as it starts closes.
  if (running && !App.busy && typeof Learn !== "undefined") Learn.hide();
  App.busy = running;
  // "A test is running" is untrue once it ends: that one refusal goes with the test (decision 160).
  if (!running && refusalWhy === BUSY_WHY && !$("[data-run-held]")) clearRefusal();
  paintTestLock();
  fitChips();
}
const LAPTOP = window.matchMedia ? matchMedia("(min-width: 601px)") : { matches: true };
// Written only when it changes: the bar's lines are a live region, and they repaint ten times a second.
function sayText(el, text) { if (el.textContent !== text) el.textContent = text; }
const cap = s => (s ? s[0].toUpperCase() + s.slice(1) : "");
// The bar's second line: the state, then where (decision 160). "RUNNING" with "Running." under it said
// one thing twice.
const STATE_ON = { SENDING: "Sending to", RUNNING: "Running on", WAITING: "Waiting on" };
const plainWords = s => String(s || "").toLowerCase().replace(/[^a-z]+/g, " ").trim();
/** The robot's message says something the state does not: not "Running." under RUNNING, not the
 *  server's "Sending to the robot..." (the line already says what it is sent to). */
function sayNew(msg, state) {
  const m = plainWords(msg);
  return !!m && m !== plainWords(state) && m !== "sending to the robot";
}
/** The robot's auto-tune is running (not paused) and no round's test is: it is between two rounds. */
function tunerBetween() {
  const tn = App.live && App.live.tuner;
  return !!(tn && tn.state === "running");
}
/** The test row is up: a test counting down to its start (decision 160), a test from this laptop, or
 *  the robot RUNNING or WAITING. One that has ended (DONE or ABORTED) drops it at once, even while its
 *  data still lands. */
function barRunning() {
  if (starting) return true;
  // Decision 180: an auto-tune between rounds is still running: the row, and a held Hold to run, stay.
  if (tunerBetween()) return true;
  const t = (App.live && App.live.test) || App.state.test || {};
  const robot = (App.live && App.live.status) || App.state.status || {};
  // While a test from this laptop runs, the server's copy of its status is the one matched to it by
  // sequence number: the robot's own status can still carry the previous test's words (decision 153).
  const status = t.running ? { test: t.test, state: t.state, message: t.message, progress: t.progress, seq: t.seq } : robot;
  const ended = status.state === "DONE" || status.state === "ABORTED";
  const running = !ended && (t.running || robot.state === "RUNNING" || robot.state === "WAITING");
  return !!running;
}
/** The voltage chip, the header's and the test row's alike: [text, state]. Disabled, the battery is at
 *  rest: graded like the charge check (12.8 charged, under 12.5 charge it: battery.py REST_FULL_V and
 *  REST_LOW_V). Enabled, it sags with load: orange under 12.2, red under 11.5. */
// Decision 220 (Stuart 12-05: "so I know it's the latest"): the commit this Sloth Tune runs, beside its
// mark. Orange, in words, when it is not the newest: the files on this laptop moved on since it started
// (restart it), or GitHub's main has commits this checkout lacks (update it). The tip says which.
function paintBuild(b, u) {
  const el = $("#build");
  if (!el) return;
  paintUpdate(u);
  // Decision 264: the installed app has no git checkout: its release number, and the update button.
  if (u && u.installed) {
    const word = `v${u.version}`;
    const say = `Sloth Tune v${u.version}${u.sha ? ` (${String(u.sha).slice(0, 7)})` : ""}. `
      + (u.available ? `Version ${u.latest} is out: Update installs it and restarts Sloth Tune.`
        : u.check_ok === false ? "No internet to check for a newer version. Sloth Tune works without it."
          : u.checked_at ? "The newest version." : "Checking GitHub for a newer version...");
    if (el.textContent !== word) el.textContent = word;
    if (el.dataset.say !== say) { el.dataset.say = say; el.setAttribute("aria-label", say); }
    setHidden(el, false);
    return;
  }
  if (!b || !b.sha) { setHidden(el, true); return; }
  const sha = b.sha.slice(0, 7), when = b.when ? new Date(b.when * 1000) : null;
  const word = b.stale ? "Restart to update" : b.behind ? `${b.behind} behind main` : sha;
  const say = `Sloth Tune ${sha}` + (when ? `, from ${when.toLocaleDateString([], { month: "numeric", day: "numeric" })} `
    + when.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "") + (b.subject ? `: ${b.subject}` : "") + ". "
    + (b.stale ? `The files on this laptop are newer (${String(b.disk || "").slice(0, 7)}): restart Sloth Tune to run them.`
      : b.behind ? `GitHub's main has ${b.behind} newer commit${b.behind === 1 ? "" : "s"}: update this checkout, then restart.`
        : b.fetch_ok === false ? "Couldn't reach GitHub to check for a newer one."
          : b.fetched_at ? "The newest: GitHub's main has nothing newer." : "Checking GitHub for a newer one...");
  const act = !!(b.stale || b.behind);
  const cls = "build mono" + (act ? " warn act" : "");
  if (el.textContent !== word) el.textContent = word;
  if (el.className !== cls) el.className = cls;
  if (el.dataset.say !== say) { el.dataset.say = say; el.setAttribute("aria-label", say); }
  if (el.getAttribute("aria-disabled") !== String(!act)) el.setAttribute("aria-disabled", String(!act));
  el.onclick = act ? () => openRestart(b) : null;
  setHidden(el, false);
}

// Stuart 12-10 ("a restart to update button but it doesnt do anything"): the orange chip restarts Sloth
// Tune on the newer files, and when GitHub's main is ahead, gets it first (a fast-forward of main only).
function openRestart(b) {
  const disk = String(b.disk || "").slice(0, 7), n = b.behind || 0;
  const canPull = n > 0 && b.branch === "main" && b.clean !== false;
  const why = n > 0 && !canPull ? (b.branch !== "main"
    ? `This checkout is on ${esc(b.branch || "another branch")}, not main: update it with git, then restart.`
    : "This checkout has changed files: commit or undo them with git, then restart.") : "";
  const lead = canPull ? `GitHub's main has ${n} newer commit${n === 1 ? "" : "s"}. This gets ${n === 1 ? "it" : "them"} and restarts Sloth Tune: a few seconds.`
    : b.stale ? `The files on this laptop are newer (${esc(disk)}) than the ones running: restarting runs them, in a few seconds.`
      : "";
  const go = canPull ? `<button class="btn primary" id="rs-pull" data-tip="header.restart">Update and restart</button>` : "";
  const plain = b.stale || !canPull ? `<button class="btn${canPull ? "" : " primary"}" id="rs-go" data-tip="header.restart">${canPull ? "Just restart" : "Restart now"}</button>` : "";
  App.modal(`<div class="stack"><h2>Restart Sloth Tune</h2>
    ${lead ? `<p>${lead}</p>` : ""}${why ? `<p class="callout warn">${why}</p>` : ""}
    <p class="small muted">This page reloads on its own when it is back. Your runs, settings and robot projects stay; the
      window that started Sloth Tune keeps running it. Not while a test runs.</p>
    <div class="row">${go}${plain}<button class="btn" id="rs-cancel">Not now</button></div></div>`, root => {
    $("#rs-cancel", root).onclick = () => App.closeModal();
    const start = async (btn, pull) => {
      btn.disabled = true;
      const r = await App.api("/api/restart", { pull });
      btn.disabled = false;
      if (!r.ok) { App.refuse(btn, r.error || "Sloth Tune didn't restart."); return; }
      App.closeModal();
      App.toast(pull ? "Getting the newer version, then restarting..." : "Restarting...", 8000);
      waitForBuild(b.sha);
    };
    const p = $("#rs-pull", root), g = $("#rs-go", root);
    if (p) p.onclick = () => start(p, true);
    if (g) g.onclick = () => start(g, false);
  });
}

// After a restart: reload once the server answers running a different commit (or after it was gone).
function waitForBuild(was) {
  let gone = false, tries = 0;
  const tick = async () => {
    tries += 1;
    try {
      const r = await fetch("/api/state", { cache: "no-store" });
      if (r.ok) {
        const st = await r.json();
        if (gone || (st.build && st.build.sha && st.build.sha !== was)) { location.reload(); return; }
      }
    } catch (e) { gone = true; }
    if (tries < 60) setTimeout(tick, 1000);
    else App.toast("Sloth Tune hasn't come back: look at the window that started it.", 15000);
  };
  setTimeout(tick, 1500);
}

// Decision 264: Update, in the header, only when the installed app has a newer release to install.
function paintUpdate(u) {
  const btn = $("#update");
  if (!btn) return;
  const quit = $("#quit");
  if (quit) {
    setHidden(quit, !(u && u.installed));
    quit.onclick = async () => {
      const r = await App.api("/api/quit", {});
      if (!r.ok) { App.refuse(quit, r.error || "Sloth Tune didn't stop."); return; }
      document.body.innerHTML = "<main style='padding:2rem'><h1>Sloth Tune has stopped.</h1><p>Open it again from the Start menu or Applications. You can close this tab.</p></main>";
    };
  }
  const phase = u && u.phase;
  const show = !!(u && u.installed && (u.available || ["downloading", "installing", "failed"].includes(phase)));
  setHidden(btn, !show);
  if (!show) return;
  const pct = u.size ? Math.min(99, Math.round(100 * u.got / u.size)) : null;
  const word = phase === "downloading" ? `Downloading${pct != null ? ` ${pct}%` : "..."}` : phase === "installing" ? "Installing..."
    : phase === "failed" ? "Update failed" : `Update to v${u.latest}`;
  if (btn.textContent !== word) btn.textContent = word;
  btn.classList.toggle("primary", phase !== "failed");
  const now = phase === "failed" ? `${u.error || "The update didn't install"}. The old version is still running; try again.` : "";
  if ((btn.dataset.tipNow || "") !== now) { if (now) btn.dataset.tipNow = now; else delete btn.dataset.tipNow; }
  btn.disabled = phase === "downloading" || phase === "installing";
  btn.onclick = () => openUpdate(u);
}

function openUpdate(u) {
  const notes = (u.notes || "").trim();
  App.modal(`<div class="stack"><h2>Update Sloth Tune to v${esc(u.latest)}</h2>
    <p>This downloads v${esc(u.latest)} from GitHub, checks it, installs it and starts Sloth Tune again: about a minute.
      This page reloads on its own when it is back. Your runs, settings and robot projects stay as they are.</p>
    ${notes ? `<details><summary>What's new</summary><pre class="small update-notes">${esc(notes)}</pre></details>` : ""}
    <p class="small muted">Running v${esc(u.version)}. Not while a test runs: it waits for the test to end.</p>
    <div class="row"><button class="btn primary" id="upd-go" data-tip="header.update">Update now</button>
      <button class="btn" id="upd-cancel">Not now</button></div></div>`, root => {
    $("#upd-cancel", root).onclick = () => App.closeModal();
    $("#upd-go", root).onclick = async () => {
      const r = await App.api("/api/update/start", {});
      if (!r.ok) { App.refuse($("#upd-go", root), r.error || "The update didn't start."); return; }
      App.closeModal();
      App.toast("Downloading the update: Sloth Tune restarts when it is installed.", 8000);
      waitForRestart(u.version);
    };
  });
}

// After an update the server goes away, then comes back on the new version: reload the page then.
function waitForRestart(was) {
  let gone = false;
  const tick = async () => {
    try {
      const r = await fetch("/api/state", { cache: "no-store" });
      if (r.ok) {
        const st = await r.json();
        if (gone || (st.update && st.update.version && st.update.version !== was)) { location.reload(); return; }
      }
    } catch (e) { gone = true; }
    setTimeout(tick, 2000);
  };
  setTimeout(tick, 3000);
}

function busChip(live) {
  const rest = live.mode === "DISABLED", v = live.bus;
  if (!(v > 1)) return ["Voltage –", "", "–"];      // decision 605: no reading isn't a flat battery
  return ["Voltage " + fmt(v, 1) + " V" + (rest ? " at rest" : ""),
    rest ? (v >= 12.8 ? "good" : v >= 12.5 ? "warn" : "bad") : (v < 11.5 ? "bad" : v < 12.2 ? "warn" : "good"),
    fmt(v, 1) + " V"];   // decision 219: beside the bolt icon, the number alone
}

// ------------------------------------------------------------------ a running test, live (decision 157)
// What a running drive-train test is doing, for the work area's live graph (Tune, Systems). The robot
// sends its live numbers ten times a second (link.live); each poll adds one row while the robot itself
// runs this test. Steering: each tested pod's angle and setpoint, both from where that pod started,
// so the setpoints are one line and a pod that lags or overshoots stands out. Drive: each wheel's
// speed against the speed asked, in ft/s. A mechanism's own test has its own rows (systems.js).
const RunLive = (() => {
  const KIND = { steer_step: "steer", drive_step: "drive", drive_ff: "drive", slip: "drive", spin: "drive",
    spin_ff: "drive", straight: "drive" };
  const COLORS = ["--s0", "--s1", "--s2", "--s3"];
  const POD = { FL: "front left", FR: "front right", BL: "back left", BR: "back right" };
  let run = null;
  /** Adds the newest row; true when it added one. */
  function take(L) {
    const t = L && L.test, st = (L && L.status) || {}, live = L && L.live;
    if (!t || !t.running || !KIND[t.test]) { if (run) run.over = true; return false; }
    const key = t.test + ":" + t.module + ":" + JSON.stringify(t.args || {});
    if (!run || run.key !== key || run.over || (run.seq != null && t.seq != null && run.seq !== t.seq)) {
      run = { key, seq: null, test: t.test, kind: KIND[t.test], module: t.module, names: (L.names || []).slice(),
        t0: null, at: null, start: [], rows: [], over: false };
    }
    // Until the robot runs this very test, its numbers are from before it.
    if (!live || st.state !== "RUNNING" || st.seq !== t.seq || st.test !== t.test || live.t == null || live.t === run.at) return false;
    const steer = run.kind === "steer", sp = steer ? live.steer_sp : live.v_sp, y = steer ? live.steer : live.v;
    if (!sp || !y) return false;
    run.seq = t.seq;
    run.at = live.t;
    if (run.t0 == null) run.t0 = live.t;
    const row = [live.t - run.t0];
    for (let m = 0; m < y.length; m++) {
      if (steer) {
        if (run.start[m] == null && sp[m] != null) run.start[m] = sp[m];
        // A step is never past 175° (SteerStepProcedure), so the setpoint wraps onto -180..180 from
        // the start, and the angle is read around the setpoint: neither jumps a turn.
        const s0 = run.start[m], rel = sp[m] == null || s0 == null ? null : wrap180(sp[m] - s0);
        row.push(rel, rel == null || y[m] == null ? null : rel + wrap180(y[m] - sp[m]));
      } else row.push(sp[m] == null ? null : U.fps(sp[m]), y[m] == null ? null : U.fps(y[m]));
    }
    run.rows.push(row);
    if (run.rows.length > 1800) run.rows.shift();   // three minutes at ten a second
    return true;
  }
  /** The pods a run tests: every one, or the one its module names (FL, or frontleft). */
  function tested(r) {
    const all = r.names.map((n, i) => i);
    if (!r.module || r.module === "ALL" || r.kind !== "steer") return all;
    const one = all.filter(i => abbr(r.names[i]) === r.module || r.names[i] === r.module);
    return one.length ? one : all;
  }
  /** Plot.draw's series for the target graph and the error graph under it. */
  function series(r) {
    const col = c => r.rows.map(row => row[c]), x = col(0), pods = tested(r), steer = r.kind === "steer";
    const asked = col(1 + 2 * pods[0]);
    const any = asked.some(v => v != null && Math.abs(v) > 1e-6);
    const target = steer || any ? [{ x, y: asked, color: "--sp", dash: [6, 4], width: 1.6,
      label: steer ? "setpoint" : "speed asked", learn: "setpoint" }] : [];
    const main = target.concat(pods.map(i => ({ x, y: col(2 + 2 * i), color: COLORS[i % 4], width: 2,
      label: abbr(r.names[i]), learn: "measurement" })));
    const err = steer || any ? pods.map(i => ({ x, color: COLORS[i % 4], width: 1.4, name: abbr(r.names[i]) + " error",
      y: r.rows.map(row => (row[1 + 2 * i] == null || row[2 + 2 * i] == null ? null : row[1 + 2 * i] - row[2 + 2 * i])) })) : [];
    return { main, err, x };
  }
  const live = () => (run && !run.over ? run : null);
  return {
    take,
    /** The drive-train run being recorded, while one is: {test, kind, rows, ...}; null otherwise. */
    run: live,
    series: () => (live() ? series(run) : null),
    /** The y axis's label, in the team's units. */
    ylabel: () => (run && run.kind === "steer" ? "degrees from its start" : "ft/s"),
    /** Which pods, in words: "every pod", "front left". */
    who: () => {
      if (!live()) return "";
      const pods = tested(run);
      return pods.length === run.names.length ? "every pod" : pods.map(i => POD[abbr(run.names[i])] || run.names[i]).join(", ");
    },
  };
})();
App.RunLive = RunLive;
/** The step a running test is on, in words, when its plan says (testplan.py): "Step 4 of 12: to -10°". */
App.stepWords = t => {
  const st = t && t.running && Array.isArray(t.step) ? t.step : null;
  if (!st) return "";
  if (!st[0]) return `Getting ready, then ${st[1]} steps`;
  const plan = t.plan || {}, v = (plan.targets || [])[st[0] - 1];
  const to = v == null ? "" : plan.unit === "deg" ? `: to ${signed(v, 0)}°` : plan.unit === "m/s" ? `: ${signed(U.fps(v), 1)} ft/s` : "";
  return `Step ${st[0]} of ${st[1]}${to}`;
};

// ------------------------------------------------------------------ while a test runs
// Decision 154: what starts a test or changes gains is off while one runs (the server's test, or the
// robot RUNNING or WAITING), with the reason in its tip, so a nervous second click sends nothing
// mid-test. That is every control that writes to the robot (data-needs-library) and any marked
// data-test-lock, except TEST_FREE: the deadman, the motor heat override (a safety action, not a
// test), the LED tries and saying which battery is in. ABORT, Esc, Stop and Hold to run are never
// marked. Shown off like a read-only control (aria-disabled, still focusable so the tip says why);
// a click is refused.
const TEST_FREE = "#hold, #hold-latch, #ovr-go, #ovr-cancel, #led-go, [data-led-back], .batt[data-id]";
const BUSY_WHY = "A test is running. This waits until it ends; ABORT (or Esc) stops it now.";
function paintTestLock() {
  const busy = !!App.busy;
  $$("[data-needs-library], [data-test-lock], [data-test-locked], [data-run-held]").forEach(b => {
    // A read-only link runs no tests: its own marking (paintNeedsLibrary) stands. A button whose own
    // test is under way (App.whileRunning) is locked from its press, before the bar is up.
    const want = !b.hasAttribute("data-ro-marked") && (b.hasAttribute("data-run-held") || (busy
      && (b.hasAttribute("data-test-lock") || (b.hasAttribute("data-needs-library") && !b.matches(TEST_FREE)))));
    if (want === b.hasAttribute("data-test-locked")) return;
    if (want) { b.setAttribute("data-test-locked", ""); b.setAttribute("aria-disabled", "true"); b.dataset.tipNow = BUSY_WHY; }
    else {
      b.removeAttribute("data-test-locked");
      if (!b.hasAttribute("data-ro-marked")) { b.removeAttribute("aria-disabled"); delete b.dataset.tipNow; }
    }
  });
}
// A locked control refuses a click, and says so beside it (decision 160), not in a 3 s toast.
document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest("[data-test-locked]");
  if (b) { e.preventDefault(); e.stopImmediatePropagation(); App.refuse(b, BUSY_WHY); }
}, true);

/** Decision 160 (audit P2): a button that starts a test keeps the keyboard focus while it runs. It is
 *  locked the app's way (data-test-locked, aria-disabled: still focusable, a press refused), never
 *  ``disabled``, which dropped focus to the page. When the test ends focus stays where it is; if the
 *  button itself was drawn again meanwhile, focus goes to its new copy, else to ``result`` (the
 *  result's heading). Resolves with what ``work`` returns. */
App.whileRunning = async (btn, work, result) => {
  const had = !!btn && document.activeElement === btn;
  const key = btn ? controlKey(btn) : "";
  if (btn) { btn.setAttribute("data-run-held", ""); paintTestLock(); }
  try {
    return await work();
  } finally {
    if (btn) { btn.removeAttribute("data-run-held"); paintTestLock(); }
    const lost = !document.activeElement || document.activeElement === document.body;
    if (had && lost && !btn.isConnected) {
      const again = key ? document.querySelector(key) : null;
      const head = typeof result === "string" ? document.querySelector(result) : result;
      const to = [again, head].find(el => el && el.isConnected && el.getClientRects().length && !el.closest("[inert]"));
      if (to) {
        if (to === head && !to.matches("a, button, input, select, textarea, [tabindex]")) to.tabIndex = -1;
        to.focus();
      }
    }
  }
};
/** A selector for the same control drawn again: its id, else its own data-* key (data-run="2"). */
function controlKey(b) {
  if (b.id) return "#" + CSS.escape(b.id);
  const a = [...b.attributes].find(x => /^data-(run|one|all|act|i)$/.test(x.name));
  return a ? `[${a.name}="${CSS.escape(a.value)}"]` : "";
}

// ------------------------------------------------------------------ refusals (decision 160)
// A refusal of what a person just tried (Run refused, Apply refused, read-only, a test running) is
// said beside the control that was refused and stays until their next action: a 3.2 s toast at the
// foot of the screen was gone before anyone in a noisy shop looked down. Toasts stay for passive news.
// One at a time, pinned to the control (it moves nothing on the page), and read out at once (role=alert).
let refusalAt = null, refusalWhy = "", lastActor = null;
App.refuse = (el, msg) => {
  const can = x => !!x && x.isConnected && x.getClientRects().length > 0 && !x.closest("[hidden]");
  const at = can(el) ? el : can(lastActor) ? lastActor : null;
  if (!at) { App.toast(msg, 8000); return; }
  clearRefusal();
  // The control's own hover card would say the same thing behind it.
  if (typeof Learn !== "undefined") Learn.hide();
  refusalWhy = msg;
  const box = $("#refusal");
  box.hidden = false;
  // Written after it shows, so a screen reader hears the same refusal twice in a row too.
  requestAnimationFrame(() => { $("#refusal-text").textContent = msg; placeRefusal(); });
  refusalAt = at;
  const ids = (at.getAttribute("aria-describedby") || "").split(" ").filter(Boolean);
  if (!ids.includes("refusal")) at.setAttribute("aria-describedby", [...ids, "refusal"].join(" "));
  placeRefusal();
};
function clearRefusal() {
  const box = $("#refusal");
  if (!box || box.hidden) return;
  box.hidden = true;
  $("#refusal-text").textContent = "";
  if (refusalAt) {
    const ids = (refusalAt.getAttribute("aria-describedby") || "").split(" ").filter(x => x && x !== "refusal");
    if (ids.length) refusalAt.setAttribute("aria-describedby", ids.join(" ")); else refusalAt.removeAttribute("aria-describedby");
  }
  refusalAt = null;
  refusalWhy = "";
}
App.clearRefusal = clearRefusal;
/** Under the control (above it when there is no room below), inside the screen. */
function placeRefusal() {
  const box = $("#refusal");
  if (box.hidden || !refusalAt) return;
  if (!refusalAt.isConnected || !refusalAt.getClientRects().length) { clearRefusal(); return; }
  const r = refusalAt.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
  const below = r.bottom + 8 + h <= innerHeight - 8 || r.top - 8 - h < 8;
  const left = Math.max(8, Math.min(r.left, innerWidth - w - 8));
  box.classList.toggle("above", !below);
  box.style.top = Math.round(below ? r.bottom + 8 : r.top - 8 - h) + "px";
  box.style.left = Math.round(left) + "px";
  box.style.setProperty("--notch", Math.round(Math.max(12, Math.min(w - 12, r.left + Math.min(r.width / 2, 24) - left))) + "px");
}
// The next action puts it away: any press (before the press is itself refused), Esc, another screen.
window.addEventListener("click", e => {
  if (e.target.closest && e.target.closest("#refusal")) return;
  clearRefusal();
  const c = e.target.closest && e.target.closest("button, [role='button'], a, input, select, label");
  if (c) lastActor = c;
}, true);
window.addEventListener("keydown", e => { if (e.key === "Escape") clearRefusal(); }, true);
window.addEventListener("scroll", () => placeRefusal(), true);
window.addEventListener("resize", () => placeRefusal());
App.on("tab", () => clearRefusal());

// ------------------------------------------------------------------ shortcuts (decision 160)
// Ctrl+Enter: the screen's own Run ([data-key-run]); Ctrl+Shift+Enter: its Apply live ([data-key-apply]).
// Each is a press of that button, so a motor still waits its second (startSoon), and every lock and
// refusal still applies. Never one key, never Space: on the Driver Station laptop Space is the E-STOP.
function keyTarget(sel) {
  const tab = $(".tab.on");
  if (!tab) return null;
  const shown = $$(sel, tab).filter(b => b.getClientRects().length && !b.closest("[hidden]"));
  // Two on one screen (Calibrate's jobs): the one in the panel that has the focus.
  const near = shown.find(b => { const p = b.closest(".panel, details, section"); return p && p.contains(document.activeElement); });
  return near || shown[0] || null;
}
document.addEventListener("keydown", e => {
  if (e.key !== "Enter" || !(e.ctrlKey || e.metaKey) || e.altKey || e.repeat) return;
  if (!$("#modal").hidden) return;   // a dialog's own buttons
  const b = keyTarget(e.shiftKey ? "[data-key-apply]" : "[data-key-run]");
  if (!b) return;
  e.preventDefault();
  clearRefusal();
  lastActor = b;
  if (b.disabled) {
    // Off, so a click would do nothing: say why where the button is (its own note, when it has one).
    const note = (b.getAttribute("aria-describedby") || "").split(" ").filter(id => id !== "refusal")
      .map(id => document.getElementById(id)).filter(Boolean).map(x => x.textContent.trim()).filter(Boolean).join(" ");
    App.refuse(b, b.dataset.offWhy || note || "Not ready to run yet: the notes on this screen say what it needs first.");
    return;
  }
  b.click();
});
// A control drawn while a test runs (a tab's body, a dialog) is marked as it appears.
let lockQueued = false;
new MutationObserver(() => {
  if (lockQueued || !App.busy) return;
  lockQueued = true;
  requestAnimationFrame(() => { lockQueued = false; paintTestLock(); });
}).observe(document.body, { childList: true, subtree: true });

// The header is one row at 1536 px (decision 154). When the chips don't fit (a real robot adds the
// deadman's chip, a long robot name), the ones with nothing to say step aside into one "N more" chip:
// AprilTags, then Motors while OK, then the battery while good. Hovering or focusing it lists them;
// pressing it shows them all. The robot's mode, where it is, the voltage and the deadman never step
// aside, and a tucked chip with news comes straight back: only a calm one tucks.
// On a phone (decision 156) the chips are one row of 366 px under the robot code and Disconnect:
// Where and the voltage lead, then any chip with news (style.css orders them), the calm ones tuck the
// same way, and a row that still overflows scrolls sideways with a fade at the edge that has more.
const TUCK = [["tags-chip", () => true],
  ["motors-chip", el => !/\b(bad|warn|derate|shutoff)\b/.test(el.className)],
  ["battery-chip", el => /\bgood\b/.test(el.className)]];
let chipsAll = false, fitSig = "";
// A narrow or zoomed laptop window (decision 160, style.css): the chips have the header's second row to
// themselves, so they wrap only when that row does.
const TWO_ROW = window.matchMedia ? matchMedia("(min-width: 601px) and (max-width: 1100px)") : { matches: false };
function headerWraps() {
  if (!LAPTOP.matches) { const row = $(".chips"); return row.scrollWidth > row.clientWidth + 1; }
  const mid = e => { const r = e.getBoundingClientRect(); return r.top + r.height / 2; };
  const y = mid($("#mode-chip"));
  return [...$$(".chips > .chip"), ...(TWO_ROW.matches ? [] : [$("#explain"), $("#abort")])]
    .some(e => !e.hidden && e.getClientRects().length && Math.abs(mid(e) - y) > 6);
}
function fitChips(force) {
  const more = $("#more-chip"), chips = $$(".chips > .chip").filter(c => c !== more);
  const sig = [innerWidth, chipsAll, document.documentElement.dataset.input, ...chips.map(c => c.id + (c.hidden ? 0 : 1) + c.className + c.textContent.length)].join("|");
  if (!force && sig === fitSig) return;
  fitSig = sig;
  chips.forEach(c => c.removeAttribute("data-tucked"));
  setHidden(more, true);
  const tucked = [];
  for (const [id, calm] of TUCK) {
    if (!headerWraps()) break;
    const el = $("#" + id);
    if (el.hidden || !calm(el)) continue;
    el.setAttribute("data-tucked", "");
    tucked.push(el);
    more.textContent = `${tucked.length} more`;
    setHidden(more, false);
  }
  if (tucked.length) {
    const names = tucked.map(c => c.textContent.trim()).join(" · ");
    more.dataset.tipNow = names;
    setAttr(more, "aria-label", `${tucked.length} more: ${names}`);
    setAttr(more, "aria-expanded", String(chipsAll));
    if (chipsAll) { tucked.forEach(c => c.removeAttribute("data-tucked")); more.textContent = "Fewer"; }
  }
  chipFade();
}
$("#more-chip").onclick = () => { chipsAll = !chipsAll; fitChips(true); };
/** A chip row that scrolls sideways (a phone) fades at each edge that has more past it. */
function chipFade() {
  const row = $(".chips"), over = row.scrollWidth > row.clientWidth + 1;
  const l = over && row.scrollLeft > 2, r = over && row.scrollLeft + row.clientWidth < row.scrollWidth - 2;
  if (row.classList.contains("fade-l") !== l) row.classList.toggle("fade-l", l);
  if (row.classList.contains("fade-r") !== r) row.classList.toggle("fade-r", r);
}
$(".chips").addEventListener("scroll", chipFade, { passive: true });

async function pollLive() {
  try {
    App.live = await App.api("/api/live");
    RunLive.take(App.live);
    App.emit("live", App.live);
  } catch (e) { App.live = null; }
  paintHeader();
  setTimeout(pollLive, 100);
}

async function pollState() {
  try {
    App.state = await App.api("/api/state");
    App.emit("state", App.state);
    sayRelinked();
    askWhere();
    sayKept();
    paintBadFile();
    sayAside();
  } catch (e) { /* server restarting */ }
  paintHeader();
  setTimeout(pollState, 1000);
}

// ------------------------------------------------------------------ the stage bar
// stages.py writes the bar: the Guide, the six stages a robot is brought up in, the open
// stage's tools after ALL of them (so opening one never moves another, decision 154), then Live and
// Runs, always there. A tool is a tab, or a "go" the how-to follows: a tab's panel, the battery picker.
function barGo(b) { try { return JSON.parse(b.dataset.go || "{}"); } catch (e) { return {}; } }
/** The tab a bar button opens: its own, or its go's (a Guide step opens the Guide). */
function barTab(b) {
  if (b.dataset.tab) return b.dataset.tab;
  const g = barGo(b);
  return g.tab || ("guide" in g ? "guide" : null);
}

/** A stage's own tools, in the bar's tools area. */
function stageTools(s) { return s ? $$(`.tabs .stage-tools[data-for="${s.dataset.stage}"] button`) : []; }
/** The stage a bar button belongs to: its own, or the one whose tools it is. */
function stageOf(b) {
  const box = b && b.closest(".stage-tools");
  return box ? $(`.tabs .stage[data-stage="${box.dataset.for}"]`) : (b && b.closest(".stage"));
}
App.stageTools = stageTools;

/** Opens the stage a tab belongs to and marks its tool. The open stage keeps a tab it has (Calibrate
 * serves three); the Guide opens the stage of the step it shows; Live and Runs leave the stages as
 * they are. The open stage says so to a screen reader (aria-current="step"), the tool showing too
 * (aria-current="page"); on a phone the bar scrolls them into view. */
function markBar(tab, picked) {
  const stages = $$(".tabs .stage");
  // A stage's tools: its tool buttons, or the stage button itself when it has just one tool.
  const toolsOf = s => [...$$(".stage-b[data-tab], .stage-b[data-go]", s), ...stageTools(s)];
  const has = s => !!s && toolsOf(s).some(b => barTab(b) === tab);
  let open = $(".tabs .stage.open");
  if (picked && stageOf(picked)) open = stageOf(picked);
  else if (tab === "guide") {
    // Guide is a top-level const, never a property of the window object: asked for there, it was
    // always undefined, so the Guide never opened the stage of the step it showed.
    const step = typeof Guide !== "undefined" && Guide.active ? Guide.active() : null;
    // Day's Next done in a tool (decision 161) is on no stage's Guide list: its stage, from the Guide.
    const k = typeof Guide !== "undefined" && Guide.activeStage ? Guide.activeStage() : null;
    open = stages.find(s => (s.dataset.guide || "").split(" ").includes(step)) || stages.find(s => k && s.dataset.stage === k)
      || (has(open) ? open : stages.find(has)) || open;
  } else if (!has(open)) open = stages.find(has) || open;
  stages.forEach(s => {
    s.classList.toggle("open", s === open);
    const sb = $(".stage-b", s);
    if (sb.hasAttribute("aria-expanded")) setAttr(sb, "aria-expanded", s === open ? "true" : "false");
  });
  $$(".tabs .stage-tools").forEach(box => box.classList.toggle("open", !!open && box.dataset.for === open.dataset.stage));
  const own = picked && barTab(picked) === tab ? picked
    : (open && toolsOf(open).find(b => barTab(b) === tab))
      || $$(".tabs .guide-b, .tabs .nav-util button").find(b => b.dataset.tab === tab) || null;
  $$(".tabs button").forEach(b => {
    b.classList.toggle("on", b === own);
    // The tool showing is the page; the open stage, when it is not itself that tool, is the step
    // (not while Live or Runs shows: they belong to no stage).
    const cur = b === own ? "page" : open && b === $(".stage-b", open) && !(own && own.closest(".nav-util")) ? "step" : null;
    if (cur) setAttr(b, "aria-current", cur); else b.removeAttribute("aria-current");
  });
  // A phone's bar scrolls sideways: bring the tool showing (or the open stage) into view.
  const bar = $(".tabs"), see = own && own.closest(".tabs") ? own : open && $(".stage-b", open);
  if (bar && see && bar.scrollWidth > bar.clientWidth) {
    const r = see.getBoundingClientRect(), box = bar.getBoundingClientRect();
    if (r.left < box.left + 8) bar.scrollLeft -= box.left + 8 - r.left;
    else if (r.right > box.right - 8) bar.scrollLeft += r.right - (box.right - 8);
  }
  roveBar();
}
App.markBar = markBar;

// ------------------------------------------------------------------ keyboard paths (decision 156)
// Skip to screen: the page's first Tab stop, shown only when it has focus. It moves focus to the
// screen showing (each .tab is tabindex=-1), past the header and the stage bar. No hash: the page
// reads its hash as the tab to open.
$("#skip").addEventListener("click", e => {
  e.preventDefault();
  const tab = $(".tab.on");
  if (tab) { tab.focus(); tab.scrollIntoView({ block: "nearest" }); }
});

/** Arrow keys inside a row of buttons: the next or previous one that shows (Home, End: the ends). */
function arrowStep(e, buttons) {
  const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
  if (!step && e.key !== "Home" && e.key !== "End") return null;
  if (e.altKey || e.ctrlKey || e.metaKey) return null;
  const live = buttons.filter(b => !b.disabled && b.getClientRects().length);
  if (!live.length) return null;
  const i = live.indexOf(document.activeElement);
  e.preventDefault();
  if (e.key === "Home") return live[0];
  if (e.key === "End") return live[live.length - 1];
  return live[(Math.max(i, 0) + step + live.length) % live.length];
}

// The stage bar is one Tab stop (a toolbar): Tab lands on the screen showing, the arrow keys move
// along the bar, and Enter or a click opens one. Moving along it opens nothing: every screen redraws.
function roveBar() {
  const all = $$(".tabs button"), shown = all.filter(b => b.getClientRects().length);
  const cur = shown.find(b => b.getAttribute("aria-current") === "page") || shown[0];
  all.forEach(b => setAttr(b, "tabindex", b === cur ? "0" : "-1"));
}
$(".tabs").addEventListener("keydown", e => {
  const to = e.target.closest("button") && arrowStep(e, $$(".tabs button"));
  if (!to) return;
  $$(".tabs button").forEach(b => setAttr(b, "tabindex", b === to ? "0" : "-1"));
  to.focus();
  to.scrollIntoView({ block: "nearest", inline: "nearest" });
});
// Leaving the bar, Tab comes back to the screen showing, not the last button the arrows reached.
$(".tabs").addEventListener("focusout", e => { if (!$(".tabs").contains(e.relatedTarget)) roveBar(); });

/** Single-choice segments (.seg with role="radiogroup", as Tune's pickers): one Tab stop each, the
 *  arrow keys choose, like the robot-mode cards. The chosen button is the one with .on; call this
 *  after changing it. */
App.paintRadios = root => {
  $$('.seg[role="radiogroup"]', root).forEach(g => {
    const bs = $$("button", g), on = bs.find(b => b.classList.contains("on"));
    const stop = on && !on.disabled && !on.hidden ? on : bs.find(b => !b.disabled && !b.hidden);
    bs.forEach(b => {
      setAttr(b, "role", "radio");
      setAttr(b, "aria-checked", String(b === on));
      setAttr(b, "tabindex", b === stop ? "0" : "-1");
    });
  });
};
document.addEventListener("keydown", e => {
  const g = e.target.closest && e.target.closest('.seg[role="radiogroup"]');
  const to = g && arrowStep(e, $$("button", g));
  if (!to) return;
  to.click();
  to.focus();
});

/** Does a stage's tool open a dialog over the page, not a page (Batteries…)? A stage never opens on one:
 * it asked which battery is in every time Field calibration was pressed, with no robot to answer for
 * (decision 387, Stuart 12-24). */
function opensDialog(b) { return !!(barGo(b) || {}).battery; }

/** A stage's tool, pressed: the stage remembers it (by name: the tools' order changes), and the page goes
 * where it says. */
function openTool(b) {
  const s = stageOf(b);
  if (stageTools(s).includes(b) && !opensDialog(b)) {
    try { localStorage.setItem("slothtune.stage." + s.dataset.stage, b.textContent); } catch (e) { /* storage blocked */ }
  }
  if (b.dataset.tab) { App.show(b.dataset.tab, b); return; }
  HowTo.go(barGo(b));
  if (barTab(b)) markBar(barTab(b), b);
}

$$(".tabs .guide-b, .tabs .nav-util button").forEach(b => b.onclick = () => App.show(b.dataset.tab, b));
$$(".tabs .stage-tools button").forEach(b => b.onclick = () => openTool(b));
// A stage, pressed: its tool used last, or its first.
$$(".tabs .stage-b").forEach(b => b.onclick = () => {
  if (b.dataset.tab || b.dataset.go) { openTool(b); return; }   // a one-tool stage is its tool
  const tools = stageTools(b.closest(".stage"));
  let last = "";
  try { last = localStorage.getItem("slothtune.stage." + b.dataset.stageBtn) || ""; } catch (e) { /* storage blocked */ }
  openTool(tools.find(t => t.textContent === last && !opensDialog(t)) || tools.find(t => !opensDialog(t)) || tools[0]);
});
// The header wraps on a narrow screen, so its height is measured: the test banner and the
// Lessons drawer sit just under it, and ABORT is never covered.
// The work area under them fills the rest of the screen (--work-h in style.css).
if (window.ResizeObserver) {
  const setH = () => {
    const css = document.documentElement.style;
    css.setProperty("--top-h", Math.ceil($(".top").getBoundingClientRect().height) + "px");
    css.setProperty("--bar-h", Math.ceil($(".bar2").getBoundingClientRect().height) + "px");
  };
  const ro = new ResizeObserver(setH);
  ro.observe($(".top"));
  ro.observe($(".bar2"));
}
$("#lessons").onclick = () => Learn.open(null);
// Decision 297: the user manual reads beside the app, so it opens in a tab of its own.
$("#manual").onclick = () => window.open("manual.html", "_blank", "noopener");
// Help: Lessons and Installers behind one button. A choice, a click elsewhere or Esc closes it; Esc
// here takes the key (preventDefault), so it sends no ABORT unless a test runs.
{
  const help = $("#help"), list = $("#help-list");
  const shut = (refocus) => { list.hidden = true; help.setAttribute("aria-expanded", "false"); if (refocus) help.focus(); };
  help.onclick = () => {
    const open = list.hidden;
    list.hidden = !open; help.setAttribute("aria-expanded", String(open));
    if (open) $("button", list).focus();
  };
  list.addEventListener("click", e => { if (e.target.closest("button")) shut(false); });
  $(".help-menu").addEventListener("keydown", e => { if (e.key === "Escape" && !list.hidden) { e.preventDefault(); shut(true); } });
  document.addEventListener("click", e => { if (!list.hidden && !e.target.closest(".help-menu")) shut(false); });
}
$("#modal").addEventListener("click", e => { if (e.target.id === "modal") App.closeModal(); });

window.addEventListener("DOMContentLoaded", async () => {
  await loadProjects();
  await refreshLint();
  pollState();
  pollLive();
  let tab = "guide";
  try { tab = localStorage.getItem("slothtune.tab") || "guide"; } catch (e) { /* storage blocked */ }
  if (location.hash.length > 1) tab = location.hash.slice(1);
  App.show(tab);
});
