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
            <button class="btn" id="ut-ctl-logs" data-tip="util.ctl-logs" disabled>Old logs…</button>
          </div>
          <p class="small">A roboRIO, as WPILib's ${Learn.term("roborio_team", "roboRIO Team Number Setter")} does it; a fresh or broken one
            needs ${Learn.term("roborio_imaging", "imaging")} first. A 2027 ${Learn.term("systemcore_team", "SystemCore")} is set on its own.</p>
          ${src([["https://docs.wpilib.org/en/stable/docs/software/wpilib-tools/roborio-team-number-setter/index.html", "WPILib: roboRIO Team Number Setter"],
            ["https://github.com/wpilibsuite/allwpilib/tree/v2026.1.1/roborioteamnumbersetter", "its source"],
            ["https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-3/imaging-your-roborio.html", "WPILib: Imaging your roboRIO"]])}
        </div>
        <div class="panel" id="ut-code-p">
          <div class="row spread"><h2 data-tip="util.code">Robot code</h2>
            <span class="row"><button class="btn primary" id="ut-code-deploy" data-tip="util.code-deploy">Deploy…</button>
            <button class="btn" id="ut-code-team" data-tip="util.code-team">Compare settings…</button>
            <button class="btn" id="ut-code-pull" data-tip="util.code-pull">Pull it off the robot</button></span></div>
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
            <input id="ut-fw-sum" class="in-12 mono" maxlength="64" placeholder="its SHA-256" aria-label="Firmware checksum" data-tip="util.fw-sum" autocomplete="off">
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
    ["#ut-ctl-set", "#ut-ctl-reboot", "#ut-ctl-blink", "#ut-ctl-web", "#ut-ctl-logs"].forEach(s => $(s, root).disabled = !on);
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
      const r = await App.api("/api/util/teams", { typed: typed(), radio_password: $("#ut-r-pw", root).value });
      if (!r || !r.table) { App.toast((r && r.error) || "Couldn't read them. Try again.", 7000); return; }
      last = r;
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

  // ---------------------------------------------------------------- decision 462: old logs on the roboRIO
  // Lists the roboRIO's own log folder and deletes its old logs, after a confirm. The page names no file:
  // the server reads the folder again and keeps what a running program has open, the newest of each kind
  // and (unless the box is ticked) every log this laptop has no copy of.
  const LOGS_TITLE = "Old logs on the roboRIO";
  const mb = v => v == null ? "?" : `${(+v).toFixed(+v < 10 ? 1 : 0)} MB`;
  const logsApi = body => App.api("/api/util/logs", Object.assign({ host: last.controller.host, typed: typed() }, body))
    .catch(e => ({ ok: false, error: String(e && e.message || e) }));
  const logsClose = m => { $("#rl-no", m).onclick = () => App.closeModal(); };

  async function logsDialog() {
    App.modal(`<h2>${LOGS_TITLE}</h2><p class="small muted">Reading /home/lvuser/logs on the roboRIO…</p>`);
    paintLogs(await logsApi({ action: "list" }));
  }

  function paintLogs(r, said) {
    if (!r || !r.ok || !r.files) {
      App.modal(`<h2>${LOGS_TITLE}</h2><p class="warn-ink">${esc((r && r.error) || "The roboRIO didn't answer.")}</p>
        <div class="row"><button class="btn" id="rl-no">Close</button></div>`, logsClose);
      return;
    }
    const lone = r.old.n - r.copied.n, loneMb = Math.max(0, r.old.mb - r.copied.mb);
    const rows = r.files.map(f => `<tr><td class="mono">${esc(f.name)}</td><td>${esc(f.kind)}</td><td class="num">${mb(f.size / 1048576)}</td>
      <td>${when(f.mtime)}</td><td>${f.keep ? `<span class="muted">kept: ${esc(f.keep)}</span>`
        : f.here ? `<span class="ok-t">old, copied to this laptop</span>` : `<span class="warn-ink">old, only on the robot</span>`}</td></tr>`).join("");
    App.modal(`<h2>${LOGS_TITLE}</h2>
      ${said ? `<p class="${said.ok ? "ok-t" : "warn-ink"}" aria-live="polite">${esc(said.text)}</p>` : ""}
      <p class="small">The roboRIO has <b>${r.free_mb == null ? "an unknown amount" : mb(r.free_mb)}</b> free. Its own log folder
        (<span class="mono">${esc(r.dir)}</span>) holds ${r.files.length} log${r.files.length === 1 ? "" : "s"}, ${mb(r.total_mb)}.
        A USB stick's logs aren't the roboRIO's storage, so they aren't listed.</p>
      ${r.files.length ? `<div class="tblwrap rl-list"><table class="t"><thead><tr><th>Log</th><th>Kind</th><th class="num">Size</th><th>Written</th><th>What happens</th></tr></thead>
        <tbody>${rows}</tbody></table></div>` : `<p class="small muted">No logs there.</p>`}
      ${lone > 0 ? `<div class="checklist small"><label class="row" data-tip="util.logs-all"><input type="checkbox" id="rl-all">
        <span><b>Also the ${lone} old log${lone === 1 ? "" : "s"} this laptop has no copy of</b> (${mb(loneMb)}). Deleted, they can't be got back.</span></label></div>` : ""}
      <p class="small" id="rl-what" aria-live="polite"></p>
      <div class="row"><button class="btn danger" id="rl-go" data-tip="util.logs-delete">Delete…</button><button class="btn" id="rl-no">Close</button></div>`, m => {
      logsClose(m);
      const all = $("#rl-all", m), go = $("#rl-go", m);
      const pick = () => {
        const n = all && all.checked ? r.old.n : r.copied.n, size = all && all.checked ? r.old.mb : r.copied.mb;
        go.disabled = !n;
        go.textContent = n ? `Delete ${n} old log${n === 1 ? "" : "s"}…` : "Nothing to delete";
        $("#rl-what", m).textContent = n ? `Frees about ${mb(size)}.${r.kept ? ` ${r.kept} log${r.kept === 1 ? " is" : "s are"} kept whatever is picked.` : ""}`
          : r.old.n ? "No old log here has a copy on this laptop. Pull the logs first (Checklist, Post-flight: Pull now), or tick the box."
          : r.files.length ? "Nothing here is old: every log is one the robot code may still be writing." : "";
        return { n, size, lone: all && all.checked ? lone : 0 };
      };
      if (all) all.onchange = pick;
      pick();
      go.onclick = () => {
        const p = pick();
        if (!p.n) return;
        App.modal(`<h2>Delete ${p.n} old log${p.n === 1 ? "" : "s"} from the roboRIO?</h2>
          <p>${mb(p.size)} is deleted from the roboRIO for good.${p.lone ? ` <b class="warn-ink">${p.lone} of them ${p.lone === 1 ? "has" : "have"} no copy on this laptop.</b>` : " Each has a copy on this laptop."}</p>
          <p class="small">The robot must be disabled. The logs a running program has open, and the newest of each kind, stay.</p>
          <div class="row"><button class="btn danger" id="rl-yes">Delete them</button><button class="btn" id="rl-back">Back</button></div>`, c => {
          $("#rl-back", c).onclick = () => paintLogs(r);
          $("#rl-yes", c).onclick = async () => {
            App.modal(`<h2>${LOGS_TITLE}</h2><p class="small muted">Deleting…</p>`);
            const x = await logsApi({ action: "delete", uncopied: p.lone > 0 });
            if (x && x.files) paintLogs(x, { ok: !!x.ok, text: x.message || x.error || "" });
            else paintLogs(r, { ok: false, text: (x && x.error) || "The roboRIO didn't answer." });
          };
        });
      };
    });
  }

  function wire() {
    $("#ut-read", root).onclick = read;
    $("#ut-ctl-logs", root).onclick = logsDialog;
    $("#ut-ctl-team", root).oninput = e => { e.target.value = e.target.value.replace(/\D/g, ""); };
    $("#ut-r-team", root).oninput = e => { e.target.value = e.target.value.replace(/\D/g, ""); };
    $("#ut-ctl-set", root).onclick = async () => {
      const t = $("#ut-ctl-team", root).value;
      const r = await ctl({ action: "team", team: t });
      if (!r.ok) { App.toast(r.error, 6000); return; }
      confirm("Team number set", `<p>${esc(r.message)}</p><p class="small">Then set the same number in the Driver Station, VS Code and the radio: the Team numbers panel checks them all.</p>`,
        async () => { const x = await ctl({ action: "reboot" }); App.toast(x.ok ? x.message : x.error, 6000); }, "Reboot it now");
    };
    $("#ut-ctl-reboot", root).onclick = async () => {
      const u = await App.unsaved.get();
      confirm("Reboot the robot controller?",
        `<p>The robot code stops, and comes back in about a minute. The robot must be disabled.</p>${App.unsaved.html(u)}`,
        async () => { const x = await ctl({ action: "reboot" }); App.toast(x.ok ? x.message : x.error, 6000); }, "Reboot");
      if (u) $("#modal-body #dp-save").onclick = () => App.unsaved.save(u);
    };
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

  // Decision 542: the values saved in this copy against the team's own repository, which this only reads.
  const day = s => s ? new Date(s * 1000).toLocaleDateString([], { month: "short", day: "numeric" }) : "";
  const val = (v, set) => set ? `<span class="mono">${esc(typeof v === "string" ? v : JSON.stringify(v))}</span>` : `<span class="muted">not set</span>`;
  async function teamCode() {
    App.modal(`<h2>Compare settings</h2><p class="hint">Looking for other copies of this robot's code on this laptop…</p>`);
    const r = await App.api("/api/teamcode");
    const close = `<button class="btn" onclick="App.closeModal()">Close</button>`;
    if (!r.ok || !r.copies.length) {
      App.modal(`<h2>Compare settings</h2><p>${esc(r.ok ? `No other copy of ${r.robot} is on this laptop. Pull it off the robot, or clone the team's repository here (GitHub Desktop, or git clone), then look again.` : r.error)}</p>
        <div class="row">${close}</div>`);
      return;
    }
    const opts = r.copies.map((c, i) => `<optgroup label="${esc(c.pulled ? "Off the robot" : c.path)}">${c.branches.map((b, k) =>
      `<option value="${i}:${k}">${esc(b.name)}${c.pulled ? ` · pulled ${esc(when(c.pulled))}` : b.when ? ` · ${esc(day(b.when))}` : ""}</option>`).join("")}</optgroup>`).join("");
    App.modal(`<h2>${esc(r.robot)}: compare settings</h2>
      <p class="small">A deploy puts its own copy's values on the robot. Where two differ, either may be the newer measurement:
        ask before replacing one. Tick settings to take them into this copy, or to pass this copy's on.${r.pulled_other ? ` <span class="warn-t">What was last pulled off a robot is ${esc(r.pulled_other)}, not this one.</span>` : ""}</p>
      <div class="row"><label class="row small">Compare with <select id="tc-src" data-tip="util.code-team-src">${opts}</select></label>
        <span class="small muted" id="tc-when"></span></div>
      <div id="tc-body" class="tc-list" tabindex="0" role="region" aria-label="Settings that differ" aria-live="polite"></div>
      <div class="row"><button class="btn primary" id="tc-save" data-tip="util.code-team-save" disabled>Save a patch for the team</button>
        <button class="btn" id="tc-take" data-tip="util.code-team-take" disabled>Take into this copy…</button>
        <button class="btn" id="tc-none" data-tip="util.code-team-none">Pick none</button>${close}</div>
      <div id="tc-said" class="small" aria-live="polite"></div>`, box => {
      const src = $("#tc-src", box), body = $("#tc-body", box), save = $("#tc-save", box), said = $("#tc-said", box), take = $("#tc-take", box);
      const pick = () => { const [i, k] = src.value.split(":"); const c = r.copies[+i]; return { c, b: c.branches[+k] }; };
      const boxes = () => $$("input[data-tc]", body);
      const ticked = () => boxes().filter(x => x.checked);
      const count = () => {
        const n = ticked().length;
        setHidden(save, !!pick().c.pulled);
        take.classList.toggle("primary", !!pick().c.pulled);
        take.disabled = !ticked().some(x => x.dataset.take);
        save.disabled = !n;
        save.textContent = n ? `Save a patch with ${n} setting${n === 1 ? "" : "s"}` : "Save a patch for the team";
      };
      const show = async () => {
        const { c, b } = pick(), was = src.value;
        said.textContent = "";
        $("#tc-when", box).textContent = c.git ? `${b.subject}${c.fetched ? ` · as fetched ${when(c.fetched)}` : ""}` : "";
        body.innerHTML = `<p class="small muted">Comparing…</p>`;
        count();
        const x = await App.api(`/api/teamcode/compare?path=${encodeURIComponent(c.path)}&ref=${encodeURIComponent(b.ref)}`);
        if (src.value !== was || !body.isConnected) return;
        if (!x.ok) { body.innerHTML = `<p class="bad-t">${esc(x.error)}</p>`; return; }
        let group = null;
        const rows = x.rows.map(q => (q.group !== group ? `<tr><th colspan="4" scope="colgroup">${esc(group = q.group)}</th></tr>` : "") +
          `<tr><td>${q.pick ? `<input type="checkbox" data-tc="${esc(q.id)}" data-set="${esc(q.set || "")}" ${q.take ? `data-take="1"` : ""} data-tip="util.code-team-pick" aria-label="${esc(q.what)}">` : ""}</td>
            <td>${esc(q.what)}</td><td>${val(q.mine, q.mine_set)}</td><td>${val(q.theirs, q.theirs_set)}</td></tr>`).join("");
        const lib = x.only_mine.includes("swerve/slothtune.json");
        const others = x.only_mine.filter(f => f !== "swerve/slothtune.json");
        const inJava = [["This copy's", x.java_mine], [c.pulled ? "The robot's" : "The team's", x.java_theirs]].filter(j => (j[1] || []).length)
          .map(j => `<div class="callout warn small">${esc(j[0])} Java sets the pods' gains itself (${esc(j[1].join(", "))}), after the settings files are read: the steering or drive gains listed for it aren't what it runs.</div>`).join("");
        const years = x.years ? `<div class="callout warn small">This copy is written for YAGSL ${esc(x.years[0])} and that one for ${esc(x.years[1])}: the same name can be in other units, so nothing can be passed either way.</div>` : "";
        body.innerHTML = years + inJava + (rows ? `<table class="t"><thead><tr><th></th><th>Setting</th><th>This copy</th><th>${c.pulled ? "On the robot" : "The team's"}</th></tr></thead><tbody>${rows}</tbody></table>`
          : x.both ? `<p class="ok-t">Every setting both have is the same.</p>` : `<p class="warn-ink">No settings file could be read in both, so nothing was compared.</p>`) +
          (lib && !c.pulled ? `<p class="small">Theirs has no slothtune.json: feedforward, mechanism gains and limits saved there only work with Sloth Tune's library in the code, so they can't be passed on this way.</p>` : "") +
          (others.length ? `<p class="small">Only in this copy: ${esc(others.join(", "))}.</p>` : "") +
          (x.only_theirs.length ? `<p class="small">Only in theirs: ${esc(x.only_theirs.join(", "))}.</p>` : "") +
          (x.bad.length ? `<p class="small warn-t">Not valid JSON, so not compared: ${esc(x.bad.join(", "))}.</p>` : "") +
          `<p class="small muted">Settings files only: the rest of the Java isn't compared.</p>`;
        boxes().forEach(i => i.onchange = () => {
          if (i.dataset.set) boxes().forEach(o => { if (o.dataset.set === i.dataset.set) o.checked = i.checked; });
          said.textContent = "";   // a change shown for other ticks
          count();
        });
        count();
      };
      src.onchange = show;
      take.onclick = async () => {
        const { c, b } = pick();
        const ask = { path: c.path, ref: b.ref, ids: ticked().filter(i => i.dataset.take).map(i => i.dataset.tc) };
        const p = await App.api("/api/teamcode/take", ask);
        if (!p.ok) { said.innerHTML = `<span class="bad-t">${esc(p.error)}</span>`; return; }
        said.innerHTML = `These lines change in this copy. Nothing is written until you press Write.
          <pre class="diff tc-diff" tabindex="0">${colorDiff(p.diff)}</pre>
          <button class="btn primary" id="tc-write" data-tip="save.write">Write files</button>`;
        $("#tc-write", said).onclick = async () => {
          const w = await App.api("/api/teamcode/take", { ...ask, write: true, diff: p.diff });
          if (w.ok) { await show(); App.emit("saved", { kind: "taken" }); await refreshLint(); }
          said.innerHTML = w.ok ? `<b class="ok-t">Written to this copy.</b> <button class="btn small" id="tc-deploy" data-tip="util.code-deploy">Deploy…</button> puts it on the robot; then commit the change.` : `<span class="bad-t">${esc(w.error)}</span>`;
          if (w.ok) $("#tc-deploy", said).onclick = () => App.deploy();
        };
        $("#tc-write", said).scrollIntoView({ block: "nearest" });
      };
      $("#tc-none", box).onclick = () => { boxes().forEach(i => { i.checked = false; }); count(); };
      save.onclick = async () => {
        const { c, b } = pick();
        save.disabled = true;
        const x = await App.api("/api/teamcode/patch", { path: c.path, ref: b.ref, ids: boxes().filter(i => i.checked).map(i => i.dataset.tc) });
        count();
        said.innerHTML = x.ok ? `<b class="ok-t">Saved.</b> Nothing in the team's folder changed. Send them the file; in their repository, on ${esc(b.name)}:
          <pre class="diff">git apply "${esc(x.path)}"</pre>` : `<span class="bad-t">${esc(x.error)}</span>`;
      };
      show();
    });
  }

  App.compareSettings = teamCode;   // decision 546: a deploy that found other settings on the robot sends people here

  function wireCode() {
    $("#ut-code-deploy", root).onclick = () => App.deploy();
    $("#ut-code-team", root).onclick = teamCode;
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
