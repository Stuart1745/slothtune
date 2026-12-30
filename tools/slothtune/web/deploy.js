/* Decision 546: Deploy from the page. "Redeploy" used to send a person to a terminal or VS Code, and a deploy
   from there skips the look at what is on the robot (decision 545). deploying.py does the work; this asks it. */
"use strict";
(() => {
  let timer = null, box = null;
  const cell = (v, set) => set === false ? `<span class="muted">not set</span>` : `<span class="mono">${esc(typeof v === "string" ? v : JSON.stringify(v))}</span>`;
  const open = () => !!box && box.isConnected && !!$("#dp-body", box);

  function table(rows, a, b, get) {
    const most = 40, more = rows.length - most;
    return `<div class="tc-list" tabindex="0" role="region" aria-label="Settings"><table class="t"><thead><tr><th>Setting</th><th>${a}</th><th>${b}</th></tr></thead>
      <tbody>${rows.slice(0, most).map(r => `<tr><td>${esc(r.what)}</td>${get(r).map(x => `<td>${x}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
      ${more > 0 ? `<p class="small">And ${more} more.</p>` : ""}`;
  }

  // Decision 548: gains applied live and in no file: a restart of the robot code loses them.
  function unsavedHtml(u) {
    if (!u) return "";
    const n = u.rows.length;
    return `<div class="callout warn"><b>The robot runs ${n} gain${n === 1 ? "" : "s"} that ${n === 1 ? "isn't" : "aren't"} saved. This restarts its code, which loses ${n === 1 ? "it" : "them"}.</b>
      ${table(u.rows, "On the robot", "In the files", x => [cell(x.robot), cell(x.file, x.file_set)])}
      ${(u.java || []).length ? `<p class="small">This code's Java also sets the pods' gains itself (${esc(u.java.join(", "))}): put the ones to keep there too.</p>` : ""}
      <div class="row"><button class="btn primary" id="dp-save" data-tip="deploy.save">Save ${n === 1 ? "it" : "them"} first…</button></div></div>`;
  }
  const saveThem = u => App.previewAndSave({ kind: "edits", edits: u.edits }, "Save the gains the robot is running");
  App.unsaved = { get: async () => ((await App.api("/api/unsaved").catch(() => null)) || {}).unsaved, html: unsavedHtml, save: saveThem };

  // Decision 561: what the configuration check calls an error in the files about to go on the robot.
  function wrongHtml(rows, bad) {
    if (!rows.length) return "";
    const most = 4, more = rows.length - most;
    return `<div class="callout bad"><b>The configuration check finds ${rows.length === 1 ? "an error" : `${rows.length} errors`} in this copy:</b>
      <ul class="small">${rows.slice(0, most).map(x => `<li><b>${esc(x.title)}.</b> ${esc(x.why)}</li>`).join("")}</ul>
      ${more > 0 ? `<p class="small">And ${more} more.</p>` : ""}
      ${bad ? "" : `<div class="row"><button class="btn primary" id="dp-config" data-tip="deploy.config">Open the check</button></div>`}</div>`;
  }

  function first(r) {
    const wrong = r.wrong || [];
    const n = r.changes ? r.changes.length : 0;
    const what = r.changes === null ? `<p class="small">Sloth Tune on this laptop hasn't deployed ${esc(r.robot)} before.</p>`
      : n ? `<p class="small">Saved here since the last deploy from this laptop:</p>${table(r.changes, "On the robot", "This copy", x => [cell(x.was), cell(x.now)])}`
        : `<p class="small">No setting has changed here since the last deploy from this laptop.</p>`;
    return `<p>Builds this copy of ${esc(r.robot)}'s code and puts it on the robot${r.team ? ` (team ${esc(r.team)})` : ""}. The robot's
        program stops and starts again: <b>disable the robot first</b>, and put the arm or lift down.</p>${lastHtml(r)}${wrongHtml(wrong, r.bad)}${unsavedHtml(r.unsaved)}${what}
      ${r.blocked ? `<div class="callout warn">${esc(r.blocked)}</div>` : ""}
      <div class="row">${r.bad ? `<button class="btn primary" id="dp-fix" data-tip="header.bad-file">Fix it…</button>` : `<button class="btn${r.unsaved || wrong.length ? "" : " primary"}" id="dp-go" data-tip="deploy.go">Deploy${wrong.length ? " anyway" : r.unsaved ? " without them" : ""}</button>`}${backBtn(r)}<button class="btn" id="dp-close">Close</button></div>`;
  }

  // Decision 547: what the robot ran before, kept by each deploy.
  const when = s => s ? new Date(s * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "?";
  const backBtn = r => (r.kept || []).length ? `<button class="btn" id="dp-back" data-tip="deploy.back">Put an earlier one back…</button>` : "";
  function earlier(r) {
    $("#dp-body", box).innerHTML = `<p>What ${esc(r.robot)} ran before, as kept on this laptop. Putting one back needs no build and no internet. The robot's
        program stops and starts again: <b>disable the robot first</b>. This copy of the code on the laptop stays as it is.</p>${unsavedHtml(r.unsaved)}
      <div class="tc-list" tabindex="0" role="region" aria-label="Earlier versions"><table class="t"><thead><tr><th>Put on the robot</th><th>Commit</th><th></th></tr></thead><tbody>
      ${r.kept.map(k => `<tr><td>${esc(when(k.deployed))}</td><td>${k.commit ? `<span class="mono">${esc(k.commit)}</span>${k.branch ? ` ${esc(k.branch)}` : ""}${k.changed ? `, ${k.changed} file${k.changed === 1 ? "" : "s"} not committed` : ""}` : `<span class="muted">not known</span>`}</td>
        <td><button class="btn small" data-back="${esc(k.id)}" data-tip="deploy.back-go">Put it back</button></td></tr>`).join("")}</tbody></table></div>
      ${r.blocked ? `<div class="callout warn">${esc(r.blocked)}</div>` : ""}
      <div class="row"><button class="btn" id="dp-close">Close</button></div>`;
    $$("[data-back]", box).forEach(b => b.onclick = () => go(null, b.dataset.back));
    $("#dp-close", box).onclick = () => App.closeModal();
    if (r.unsaved) $("#dp-save", box).onclick = () => saveThem(r.unsaved);
  }

  const log = v => `<details id="dp-log"><summary class="small">What the build says</summary><pre class="diff tc-diff" tabindex="0">${esc((v.log || []).join("\n"))}</pre></details>`;
  const again = `<button class="btn primary" id="dp-go" data-tip="deploy.go">Try again</button>`;
  // Decision 666: a deploy that stopped at a step Troubleshoot walks offers that walk. The problem opens with
  // this deploy's own words on the check for that step (decision 664).
  const WALKS = ["compile", "library", "no_robot", "half"];
  const walkBtn = v => v.state === "error" && !v.back && WALKS.includes(v.why) ? `<button class="btn" id="dp-walk" data-tip="deploy.walk">Walk through it</button>` : "";
  // Decision 671: opened again after a deploy that failed, the box showed its first page as if nothing had
  // happened: what stopped it, and the walk for it, went when the box closed. The server still has both.
  const clock = s => s ? ` at ${new Date(s * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}` : "";
  function lastHtml(r) {
    const v = r.job || {};
    if (v.running || v.state !== "error" || v.robot !== r.robot) return "";
    const walk = walkBtn(v);
    return `<div class="callout bad" id="dp-last"><b>${v.back ? "Putting an earlier one back" : "The last deploy from this page"} stopped${clock(v.ended)}.</b>
      ${esc(v.text || "It didn't run.")}${(v.lines_out || []).length ? `<pre class="diff">${esc(v.lines_out.join("\n"))}</pre>` : ""}
      ${(v.log || []).length ? log(v) : ""}${walk ? `<div class="row">${walk}</div>` : ""}</div>`;
  }

  function paint(r) {
    if (!open()) return;
    const v = r.job, body = $("#dp-body", box), was = $("#dp-log", box), shown = !!was && was.open;
    if (v.running) {
      body.innerHTML = `<p aria-live="polite"><b>${esc(v.stage || "Starting")}…</b></p>
        <progress aria-label="Deploying"></progress>
        <p class="small">${v.writing ? "Leave the robot on and connected until this ends." : v.back ? "Nothing on the robot has changed yet." : "The first build takes a minute or two. Closing this doesn't stop it."}</p>${log(v)}
        <div class="row"><button class="btn" id="dp-stop" data-tip="deploy.stop"${v.writing ? " disabled" : ""}>Stop</button><button class="btn" id="dp-close">Close</button></div>`;
    } else if (v.state === "asks") {
      const differs = v.why === "differs";
      body.innerHTML = `<div class="callout warn">${esc(v.text)}</div>
        ${v.rows.length ? table(v.rows, "On the robot", "This copy", x => [cell(x.theirs, x.theirs_set), cell(x.mine, x.mine_set)]) : ""}
        ${v.kept ? `<p class="small">Nothing has changed yet. A copy of what the robot runs is kept on this laptop.</p>` : ""}
        <div class="row">${differs ? `<button class="btn primary" id="dp-compare" data-tip="deploy.compare">Choose which to keep…</button>` : ""}
          <button class="btn${v.why === "no_robot" ? "" : " danger"}" id="dp-yes" data-tip="deploy.yes">${v.why === "no_robot" ? "Try anyway" : differs ? "Replace them all" : `Put ${esc(v.robot)} on it`}</button>
          <button class="btn" id="dp-close">Cancel</button></div>`;
    } else if (v.state === "done") {
      body.innerHTML = `<p class="ok-t"><b>${esc(v.text)}</b></p>
        <p>${App.connected() || r.reconnects ? "Sloth Tune connects again by itself." : "Then press Connect at the top."} ${v.back ? "The code on this laptop is still the newer one: the next deploy puts that one on again." : "Commit the change once the robot runs well with it."}</p>
        <div class="row"><button class="btn primary" id="dp-close">Close</button>${v.back ? "" : backBtn(r)}</div>`;
    } else {
      body.innerHTML = `<div class="callout ${v.state === "stopped" ? "" : "bad"}"><b>${esc(v.text || "It didn't run.")}</b>
        ${(v.lines_out || []).length ? `<pre class="diff">${esc(v.lines_out.join("\n"))}</pre>` : ""}</div>${(v.log || []).length ? log(v) : ""}
        <div class="row">${v.back ? "" : again}${walkBtn(v)}${backBtn(r)}<button class="btn" id="dp-close">Close</button></div>`;
    }
    const d = $("#dp-log", box);
    if (d && shown) { d.open = true; const p = $("pre", d); p.scrollTop = p.scrollHeight; }
    wire(r);
  }

  function wire(r) {
    const on = (id, f) => { const b = $(id, box); if (b) b.onclick = f; };
    on("#dp-close", () => App.closeModal());
    on("#dp-go", () => go());
    on("#dp-walk", () => { App.closeModal(); App.show("trouble"); Trouble.open("wont_deploy"); });
    on("#dp-fix", () => App.fixFile());
    on("#dp-save", () => saveThem(r.unsaved));
    on("#dp-config", () => { App.closeModal(); App.show("config"); });
    on("#dp-yes", () => go(r.job.token, r.job.back));
    on("#dp-back", () => earlier(r));
    on("#dp-compare", () => App.compareSettings());
    on("#dp-stop", async () => {
      const x = await App.api("/api/deploy/stop", {});
      if (!x.ok) App.toast(x.error, 5000);
    });
  }

  async function go(yes, back) {
    const x = await App.api(back ? "/api/deploy/back" : "/api/deploy", { ...(yes ? { yes } : {}), ...(back ? { id: back } : {}) });
    if (!x.ok) {
      if (open()) { $("#dp-said", box).innerHTML = `<span class="bad-t">${esc(x.error)}</span>`; }
      return;
    }
    if (open()) $("#dp-said", box).textContent = "";
    watch();
  }

  async function watch() {
    clearTimeout(timer);
    const r = await App.api("/api/deploy").catch(() => null);
    if (!r || !r.job) { timer = setTimeout(watch, 2000); return; }
    if (open()) paint(r);
    if (r.job.running) { timer = setTimeout(watch, 700); return; }
    if (r.job.state !== "asks") App.emit("deployed", r.job);   // decision 672: Troubleshoot's walk of a deploy hears it end
    if (!open()) App.toast(r.job.state === "asks" ? "The deploy has a question: open Deploy again." : r.job.text || "The deploy ended.", 8000);
  }

  // Any step that ends in "redeploy" can carry a <button data-deploy>.
  document.addEventListener("click", e => { if (e.target.closest("[data-deploy]")) App.deploy(); });

  App.deploy = async () => {
    const r = await App.api("/api/deploy");
    if (!r.ok) { App.toast(r.error, 6000); return; }
    App.modal(`<h2>Deploy ${esc(r.robot)}</h2><div id="dp-body" class="dp"></div><div id="dp-said" class="small" aria-live="polite"></div>`, b => {
      box = b;
      // One still going, or one waiting for an answer about this robot, is shown as it is.
      if (r.job.running) { paint(r); watch(); }
      else if (r.job.state === "asks" && r.job.robot === r.robot) paint(r);
      else { $("#dp-body", b).innerHTML = first(r); wire(r); }
    });
  };
})();
