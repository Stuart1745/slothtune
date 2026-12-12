// Decision 309 (Stuart 12-11): the Utilities tab. Along the top, the utility bar: WPILib's tools (and
// NI's Imaging Tool, the Driver Station, REV Hardware Client) one click away. Below it, the three jobs
// that must agree before anything works: every team number (they ARE the addresses), the robot
// controller's name (as WPILib's roboRIO Team Number Setter sets it), and the radio (as its own page
// programs and re-flashes it). Wi-Fi keys and the radio's password are sent to the radio and dropped:
// never saved, logged or put back in a box. Decision 312: the robot's code, pulled off it and matched
// to the robot code on this laptop.
"use strict";

(() => {
  const root = $("#tab-util");
  let last = null;     // the last reading: { table, controller, radio }
  let flashing = null; // the firmware poll's timer

  const typed = () => (($("#team") || {}).value || "").trim();
  const yesNo = v => v === true ? `<span class="ok-t">matches</span>` : v === false ? `<span class="bad-t">DIFFERENT</span>` : `<span class="muted">not read</span>`;

  const src = (pairs) => `<p class="small muted ut-src">Sources: ${pairs.map(([u, t]) =>
    `<a href="${u}" target="_blank" rel="noopener">${t}</a>`).join(", ")}.</p>`;

  function paintShell() {
    root.innerHTML = `
    <div class="util">
      <div class="panel util-bar" role="toolbar" aria-label="WPILib tools">
        <h2 data-tip="util.tools">Tools</h2><span id="ut-tools" class="util-tools"><span class="small muted">Finding them…</span></span>
      </div>
      <div class="util-grid">
        <div class="panel" id="ut-teams-p">
          <div class="row spread"><h2 data-tip="util.teams">Team numbers</h2>
            <button class="btn primary" id="ut-read" data-tip="util.read">Read them all</button></div>
          <p class="small">One number, everywhere: it is the robot's address (team 1745 is 10.17.45.x).
            One place different and the Driver Station, a deploy or a dashboard looks for the wrong robot.
            ${Learn.term("team_numbers", "Why they must match")}.</p>
          <div id="ut-table" class="tblwrap"><p class="small muted">Read them all: the robot code, the Driver Station, the
            robot controller, the radio and this laptop's network, side by side.</p></div>
          ${src([["https://docs.wpilib.org/en/stable/docs/networking/networking-introduction/ip-configurations.html", "WPILib: IP Configurations"],
            ["https://docs.wpilib.org/en/stable/docs/software/vscode-overview/wpilib-commands-vscode.html", "WPILib: VS Code commands"],
            ["https://docs.wpilib.org/en/stable/docs/software/driverstation/driver-station.html", "WPILib: Driver Station"]])}
        </div>
        <div class="panel" id="ut-ctl-p">
          <h2 data-tip="util.controller">Robot controller</h2>
          <div id="ut-ctl" class="small muted">Not read yet. Over USB it is always at 172.22.11.2, even with no team number.</div>
          <div class="row">
            <label class="small" data-tip="util.ctl-team">Team <input id="ut-ctl-team" class="in-6" inputmode="numeric" maxlength="5" autocomplete="off"></label>
            <button class="btn" id="ut-ctl-set" data-tip="util.ctl-set" disabled>Set team number</button>
            <button class="btn" id="ut-ctl-reboot" data-tip="util.ctl-reboot" disabled>Reboot…</button>
          </div>
          <div class="row">
            <button class="btn" id="ut-ctl-blink" data-tip="util.ctl-blink" disabled>Blink its light</button>
            <button class="btn" id="ut-ctl-web" data-tip="util.ctl-web" disabled>Web server…</button>
          </div>
          <p class="small">A roboRIO, as WPILib's ${Learn.term("roborio_team", "roboRIO Team Number Setter")} does it; a fresh or broken one
            needs ${Learn.term("roborio_imaging", "imaging")} first. A 2027 ${Learn.term("systemcore_team", "SystemCore")} is set on its own.</p>
          ${src([["https://docs.wpilib.org/en/stable/docs/software/wpilib-tools/roborio-team-number-setter/index.html", "WPILib: roboRIO Team Number Setter"],
            ["https://github.com/wpilibsuite/allwpilib/tree/v2026.1.1/roborioteamnumbersetter", "its source"],
            ["https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-3/imaging-your-roborio.html", "WPILib: Imaging your roboRIO"]])}
        </div>
        <div class="panel" id="ut-code-p">
          <div class="row spread"><h2 data-tip="util.code">Robot code</h2>
            <button class="btn" id="ut-code-pull" data-tip="util.code-pull">Pull it off the robot</button></div>
          <div id="ut-code" class="small muted" aria-live="polite">What the robot runs: its program, its deploy files and, when the
            program carries it, its source. ${Learn.term("robot_code_pull", "How")}</div>
          <div id="ut-code-match"></div>
        </div>
        <div class="panel" id="ut-radio-p">
          <h2 data-tip="util.radio">Radio</h2>
          <div id="ut-radio" class="small muted">Not read yet. Plug into the radio's DS port (192.168.69.1), or join its Wi-Fi.</div>
          <div class="ut-form">
            <label class="small" data-tip="util.radio-team">Team <input id="ut-r-team" class="in-6" inputmode="numeric" maxlength="5" autocomplete="off"></label>
            <label class="small" data-tip="util.radio-mode">Mode <select id="ut-r-mode"><option value="TEAM_ROBOT_RADIO">On the robot</option>
              <option value="TEAM_ACCESS_POINT">Access point</option></select></label>
            <label class="small" data-tip="util.radio-suffix">Name ending <input id="ut-r-suffix" class="in-8" maxlength="8" autocomplete="off" placeholder="none"></label>
            <label class="small" data-tip="util.radio-key">6 GHz password <input id="ut-r-k6" type="password" maxlength="16" autocomplete="new-password"></label>
            <label class="small" data-tip="util.radio-key">2.4 GHz password <input id="ut-r-k24" type="password" maxlength="16" autocomplete="new-password"></label>
            <label class="small" data-tip="util.radio-password">Radio's own password <input id="ut-r-pw" type="password" autocomplete="off" placeholder="usually none"></label>
          </div>
          <div class="row"><button class="btn" id="ut-r-prog" data-tip="util.radio-program" disabled>Program the radio…</button>
            <span class="small">${Learn.term("radio_program", "How")}</span></div>
          <div class="row ut-fw">
            <input id="ut-fw-file" type="file" aria-label="Radio firmware file" data-tip="util.fw-file">
            <input id="ut-fw-sum" class="in-12 mono" maxlength="64" placeholder="SHA-256 from Vivid's page" aria-label="Firmware checksum" data-tip="util.fw-sum" autocomplete="off">
            <button class="btn" id="ut-fw-go" data-tip="util.fw-flash" disabled>Flash…</button>
            <span class="small">${Learn.term("radio_firmware", "Firmware")}</span>
          </div>
          <div id="ut-fw-msg" class="small" aria-live="polite"></div>
          ${src([["https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-3/radio-programming.html", "WPILib: Programming your Radio"],
            ["https://frc-radio.vivid-hosting.net/overview/firmware-releases", "Vivid-Hosting: Firmware Releases"],
            ["https://frc-radio.vivid-hosting.net/overview/upgrading-firmware", "Upgrading Firmware"],
            ["https://github.com/patfair/frc-radio-api", "frc-radio-api (MIT)"]])}
        </div>
      </div>
    </div>`;
    wire();
  }

  async function paintTools() {
    const r = await App.api("/api/util/tools").catch(() => ({ tools: [] }));
    const box = $("#ut-tools", root);
    box.innerHTML = (r.tools || []).length ? r.tools.map(t => `<button class="btn" data-tool="${esc(t.name)}"
      data-tip-text="${esc(t.name)}: ${esc(t.what)} Starts in its own window.">${esc(t.name)}</button>`).join("")
      : `<span class="small muted">No WPILib found on this laptop: Help, Installers.</span>`;
    $$("[data-tool]", box).forEach(b => b.onclick = async () => {
      const x = await App.api("/api/util/launch", { name: b.dataset.tool });
      App.toast(x.ok ? x.message : x.error);
    });
  }

  function paintTable(t) {
    $("#ut-table", root).innerHTML = `<table class="t small"><thead><tr><th>Where</th><th class="num">Team</th><th>Agrees?</th></tr></thead><tbody>
      ${t.rows.map(r => `<tr><td><b>${esc(r.where)}</b><div class="muted">${esc(r.how)}</div></td><td class="num mono">${r.team ? esc(r.team) : "–"}</td>
        <td>${yesNo(r.ok)}</td></tr>`).join("")}</tbody></table>
      <div class="callout ${t.match ? "good" : "warn"}">${t.team ? (t.match ? `Every place read says <b>${esc(t.team)}</b>.`
        : `Most say <b>${esc(t.team)}</b>; different: ${esc(t.differ.join(", "))}. Fix those, in the row's own words.`)
        : "Nothing could be read: connect a robot, or plug into its radio."}</div>`;
  }

  function paintController(c) {
    const on = !!(c && c.ok);
    $("#ut-ctl", root).className = "small";
    $("#ut-ctl", root).innerHTML = on ? `<b>${esc(c.name || "no name")}</b> at <span class="mono">${esc(c.host)}</span> ·
      team <b>${c.team || "not set"}</b> · serial <span class="mono">${esc(c.serial || "?")}</span> · image ${esc(c.image || "?")} ·
      web server ${c.web_server ? "on" : "off"}` : `<span class="warn-t">${esc((c && c.error) || "Not found.")}</span>`;
    ["#ut-ctl-set", "#ut-ctl-reboot", "#ut-ctl-blink", "#ut-ctl-web"].forEach(s => $(s, root).disabled = !on);
    if (on && !$("#ut-ctl-team", root).value) $("#ut-ctl-team", root).value = (last.table.team || typed() || "");
  }

  function paintRadio(r) {
    const on = !!(r && r.ok);
    $("#ut-radio", root).className = "small";
    $("#ut-radio", root).innerHTML = on ? `VH-109 at <span class="mono">${esc(r.host)}</span> · team <b>${esc(r.team || "not set")}</b> ·
      ${esc(r.mode === "TEAM_ACCESS_POINT" ? "access point" : "on the robot")}${r.ssid_suffix ? ` · name ending ${esc(r.ssid_suffix)}` : ""} ·
      firmware <b>${esc(r.version || "?")}</b>${r.status ? ` · ${esc(r.status)}` : ""}`
      : `<span class="warn-t">${esc((r && r.error) || "Not found.")}</span>`;
    $("#ut-r-prog", root).disabled = !(on || (r && r.locked));
    $("#ut-fw-go", root).disabled = !(on || (r && r.locked));
    if (on) {
      if (!$("#ut-r-team", root).value) $("#ut-r-team", root).value = (last.table.team || typed() || r.team || "");
      if (r.mode) $("#ut-r-mode", root).value = r.mode;
      if (!$("#ut-r-suffix", root).value) $("#ut-r-suffix", root).value = r.ssid_suffix || "";
    }
  }

  async function read() {
    const b = $("#ut-read", root);
    b.disabled = true;
    b.textContent = "Reading…";
    try {
      last = await App.api("/api/util/teams", { typed: typed(), radio_password: $("#ut-r-pw", root).value });
      paintTable(last.table);
      paintController(last.controller);
      paintRadio(last.radio);
    } finally {
      b.disabled = false;
      b.textContent = "Read them all";
    }
  }

  const ctl = body => App.api("/api/util/controller", Object.assign({ host: last.controller.host, typed: typed() }, body));
  const confirm = (title, text, go, label) => App.modal(`<h2>${esc(title)}</h2>${text}
    <div class="row"><button class="btn primary" id="uc-go">${esc(label)}</button><button class="btn" id="uc-no">Cancel</button></div>`, m => {
    $("#uc-no", m).onclick = () => App.closeModal();
    $("#uc-go", m).onclick = async () => { App.closeModal(); await go(); };
  });

  function wire() {
    $("#ut-read", root).onclick = read;
    $("#ut-ctl-team", root).oninput = e => { e.target.value = e.target.value.replace(/\D/g, ""); };
    $("#ut-r-team", root).oninput = e => { e.target.value = e.target.value.replace(/\D/g, ""); };
    $("#ut-ctl-set", root).onclick = async () => {
      const t = $("#ut-ctl-team", root).value;
      const r = await ctl({ action: "team", team: t });
      if (!r.ok) { App.toast(r.error, 6000); return; }
      confirm("Team number set", `<p>${esc(r.message)}</p><p class="small">Then set the same number in the Driver Station, VS Code and the radio: the Team numbers panel checks them all.</p>`,
        async () => { const x = await ctl({ action: "reboot" }); App.toast(x.ok ? x.message : x.error, 6000); }, "Reboot it now");
    };
    $("#ut-ctl-reboot", root).onclick = () => confirm("Reboot the robot controller?",
      `<p>The robot code stops, and comes back in about a minute. The robot must be disabled.</p>`,
      async () => { const x = await ctl({ action: "reboot" }); App.toast(x.ok ? x.message : x.error, 6000); }, "Reboot");
    $("#ut-ctl-blink", root).onclick = async () => { const x = await ctl({ action: "blink" }); App.toast(x.ok ? x.message : x.error); };
    $("#ut-ctl-web", root).onclick = () => {
      const on = last.controller.web_server;
      confirm(on ? "Turn the roboRIO's web server off?" : "Turn the roboRIO's web server on?",
        on ? `<p>It frees memory for the robot code, but the roboRIO Imaging Tool can't reach the roboRIO until it is on again.</p>`
           : `<p>The roboRIO Imaging Tool needs it to reach the roboRIO.</p>`,
        async () => { const x = await ctl({ action: on ? "web_off" : "web_on" }); App.toast(x.ok ? x.message : x.error, 6000); if (x.ok) read(); },
        on ? "Turn it off" : "Turn it on");
    };
    $("#ut-r-prog", root).onclick = () => {
      const f = { team: $("#ut-r-team", root).value, mode: $("#ut-r-mode", root).value, suffix: $("#ut-r-suffix", root).value.trim(),
        key6: $("#ut-r-k6", root).value, key24: $("#ut-r-k24", root).value };
      const name = f.suffix ? `${f.team}-${f.suffix}` : f.team;
      confirm("Program the radio?", `<p>Team <b>${esc(f.team)}</b>, ${f.mode === "TEAM_ACCESS_POINT" ? "as an access point" : "on the robot"}:
        it will broadcast <b>${esc(name)}</b> (6 GHz) and <b>FRC-${esc(name)}</b> (2.4 GHz) and answer at 10.${Math.floor(+f.team / 100)}.${+f.team % 100}.1.
        It takes about a minute, and every laptop on it has to join again with the new password.</p>
        <p class="small">At an event the kiosk programs it again: this is for home and the shop.</p>`, async () => {
        const x = await App.api("/api/util/radio", Object.assign({ host: last.radio.host, typed: typed(), password: $("#ut-r-pw", root).value }, f));
        // The keys go nowhere else: cleared from the boxes either way.
        $("#ut-r-k6", root).value = "";
        $("#ut-r-k24", root).value = "";
        App.modal(`<h2>${x.ok ? "Programming the radio" : "The radio didn't take it"}</h2><p>${esc(x.ok ? x.message : x.error)}</p>
          <div class="row"><button class="btn" onclick="App.closeModal()">Close</button></div>`);
      }, "Program it");
    };
    $("#ut-fw-go", root).onclick = () => {
      const file = $("#ut-fw-file", root).files[0];
      if (!file) { App.toast("Pick the firmware file first: from Vivid-Hosting's Firmware Releases page."); return; }
      confirm("Flash the radio's firmware?", `<p><b>${esc(file.name)}</b> (${(file.size / 1e6).toFixed(1)} MB).
        The radio checks the file against its checksum first and refuses a wrong one, keeping its old firmware.</p>
        <p><b>Then 2 to 3 minutes, rebooting more than once. Do NOT unplug the radio or the laptop until it says done:</b>
        a radio unplugged while flashing can be damaged.</p>`, () => flash(file), "Flash it");
    };
  }

  function flash(file) {
    const msg = $("#ut-fw-msg", root);
    msg.textContent = "Reading the file…";
    const rd = new FileReader();
    rd.onload = async () => {
      const data = String(rd.result).split(",")[1] || "";
      msg.textContent = "Sending it to the radio…";
      const x = await App.api("/api/util/firmware", { host: last.radio.host, typed: typed(), name: file.name, data,
        checksum: $("#ut-fw-sum", root).value.trim(), password: $("#ut-r-pw", root).value });
      msg.innerHTML = `<span class="${x.ok ? "warn-t" : "bad-t"}">${esc(x.ok ? x.message : x.error)}</span>`;
      if (x.ok) watch(Date.now(), last.radio.version);
    };
    rd.onerror = () => { msg.textContent = "The file couldn't be read."; };
    rd.readAsDataURL(file);
  }

  // After a flash: the radio's status every 10 s until it answers again, up to 6 minutes.
  function watch(start, before) {
    clearTimeout(flashing);
    const msg = $("#ut-fw-msg", root);
    flashing = setTimeout(async () => {
      const s = Math.round((Date.now() - start) / 1000);
      const r = await App.api("/api/util/teams", { typed: typed(), only: "radio", radio_password: $("#ut-r-pw", root).value }).catch(() => null);
      const radio = r && r.radio;
      if (radio && radio.ok && s > 60) {
        last.radio = radio;
        paintRadio(radio);
        msg.innerHTML = `<span class="ok-t">Done: the radio answers again with firmware <b>${esc(radio.version || "?")}</b>${before && radio.version === before ? " (the same as before: check the file)" : ""}.</span>`;
        return;
      }
      if (s > 360) { msg.innerHTML = `<span class="bad-t">No answer after 6 minutes. Leave it powered; check its lights (Radio firmware lesson).</span>`; return; }
      msg.innerHTML = `<span class="warn-t">Flashing, ${s} s: do NOT unplug the radio. Done when PWR is solid and SYS blinks slowly.</span>`;
      watch(start, before);
    }, 10000);
  }

  // ---------------------------------------------------------------- decision 312: the robot's code
  // Pulled over SFTP (its jar, its deploy folder, the source the jar carries), then matched to the
  // robot code on this laptop: often the same git checkout is here, and opening it is the right move.
  let codeTimer = null;
  const when = s => s ? new Date(s * 1000).toLocaleString([], { month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit" }) : "?";

  function paintCode(r) {
    const box = $("#ut-code", root), pull = r.pull || {}, last = r.last;
    const btn = $("#ut-code-pull", root);
    const busy = pull.state === "finding" || pull.state === "pulling";
    btn.disabled = busy;
    btn.textContent = busy ? "Pulling…" : last ? "Pull it again" : "Pull it off the robot";
    if (busy) {
      box.className = "small";
      box.innerHTML = pull.state === "finding" ? "Finding the robot…"
        : `Copying ${esc(pull.file || "")}${pull.total ? ` · ${Math.round(100 * (pull.done || 0) / pull.total)}%` : ""}`;
      return;
    }
    const err = pull.state === "error" ? `<span class="bad-t">${esc(pull.error)}</span>` : "";
    if (!last) { if (err) { box.className = "small"; box.innerHTML = err; } return; }
    const info = (last.source || {}).info || {};
    box.className = "small";
    box.innerHTML = (err ? err + "<br>" : "") +
      `<b>${esc(last.name || "Its program")}</b>, deployed ${esc(when(last.jar_mtime))} · ${last.deploy_files} deploy files ·
      ${last.has_source ? (info.commit ? `commit <span class="mono">${esc(info.commit.slice(0, 7))}</span> on ${esc(info.branch || "?")}${info.changed ? `, <span class="warn-t">${info.changed} file${info.changed === 1 ? "" : "s"} changed and not committed</span>` : ""}`
        : "its source came, not which commit") : `<span class="muted">no source in its program: only the deploy files can be matched</span>`}
      <span class="muted">(pulled ${esc(when(last.pulled))} from ${esc(last.host)})</span>`;
  }

  function paintMatches(r) {
    const box = $("#ut-code-match", root), last = r.last;
    if (!last) { box.innerHTML = ""; return; }
    const rows = (r.matches || []).slice(0, 4);
    box.innerHTML = `<div class="row spread ut-code-h"><b class="small">On this laptop</b>
        <span class="row"><button class="btn small" id="ut-code-pick" data-tip="util.code-pick">Pick a folder…</button>
        ${last.has_source ? `<button class="btn small" id="ut-code-make" data-tip="util.code-make">Make it a project</button>` : ""}</span></div>
      ${r.matches === undefined ? `<p class="small muted">Comparing…</p>` : rows.length ? `<ul class="ut-code-list">${rows.map((m, i) => `<li class="${i === 0 && (m.exact || m.same_commit) ? "best" : ""}">
          <div class="row spread"><span><b>${esc(m.name)}</b>${m.team ? ` <span class="muted">(${esc(m.team)})</span>` : ""}</span>
          ${m.yagsl ? `<button class="btn small${i === 0 ? " primary" : ""}" data-open="${esc(m.path)}" data-tip="util.code-open">Open it</button>` : `<span class="muted small">not YAGSL</span>`}</div>
          <div class="mono ut-code-path">${esc(m.path)}</div>
          <div>${esc(m.verdict)}${m.git && m.git.changed ? ` <span class="warn-t">${m.git.changed} changed here, not committed.</span>` : ""}</div></li>`).join("")}</ul>`
        : `<p class="small muted">No robot code on this laptop shares its files. Pick the folder it is in, or make it a project.</p>`}`;
    const pick = $("#ut-code-pick", box);
    if (pick) pick.onclick = async () => {
      const f = await App.pickFolder("", "The robot code's folder on this laptop");
      if (f) compare(f);
    };
    const make = $("#ut-code-make", box);
    if (make) make.onclick = async () => {
      make.disabled = true;
      const x = await App.api("/api/robotcode/project", {});
      make.disabled = false;
      if (!x.ok) { App.toast(x.error, 6000); return; }
      App.toast(`Written to ${x.path}${x.current ? ", and opened" : ""}.`, 8000);
      if (x.current) { await loadProjects(); await refreshLint(); }
    };
    $$("[data-open]", box).forEach(b => b.onclick = async () => {
      const x = await App.api("/api/project", { path: b.dataset.open });
      if (!x.ok) { App.toast(x.error, 6000); return; }
      App.toast(`Opened ${x.current}.`);
      await loadProjects();
      await refreshLint();
    });
  }

  async function compare(folder) {
    const r0 = await App.api("/api/robotcode");
    paintMatches(Object.assign({}, r0, { matches: undefined }));
    const r = await App.api("/api/robotcode?compare=1" + (folder ? "&folder=" + encodeURIComponent(folder) : ""));
    if (r.ok === false) App.toast(r.error, 6000);
    paintMatches(r.ok === false ? r0 : r);
  }

  async function codeState(thenCompare) {
    clearTimeout(codeTimer);
    const r = await App.api("/api/robotcode");
    paintCode(r);
    const st = (r.pull || {}).state;
    if (st === "finding" || st === "pulling") { codeTimer = setTimeout(() => codeState(true), 700); return; }
    if (r.last && (thenCompare || !$("#ut-code-match", root).innerHTML)) compare();
  }

  function wireCode() {
    $("#ut-code-pull", root).onclick = async () => {
      const x = await App.api("/api/robotcode/pull", { typed: typed() });
      if (!x.ok) App.toast(x.error, 6000);
      codeState(true);
    };
  }

  let built = false;
  App.on("tab", t => {
    if (t !== "util") return;
    if (!built) { paintShell(); wireCode(); built = true; }
    paintTools();
    codeState(false);
  });
})();
