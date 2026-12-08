// The season's offline installers in one zip (installers.py): NI's Game Tools (2027: the FIRST Driver Station), WPILib, the REV
// Hardware Client, Phoenix, PathPlanner and every vendor library the robots use, for a laptop with
// no internet. The header's Installers button opens it; making the zip runs on the laptop's server,
// and this asks how it goes once a second while the dialog is open.
"use strict";

const Installers = (() => {
  let timer = null;
  const GB = n => (n / 1e9).toFixed(n >= 1e10 ? 0 : 1) + " GB";
  const MB = n => n >= 1e9 ? GB(n) : Math.max(1, Math.round(n / 1e6)) + " MB";
  const STAGE = { checking: "Finding the newest versions", download: "Downloading", check: "Checking each file",
                  zip: "Writing the zip" };

  function stopPolling() { if (timer) { clearTimeout(timer); timer = null; } }

  async function poll() {
    stopPolling();
    if ($("#modal").hidden || !$("#in-box")) return;
    let v;
    try { v = await App.api("/api/installers"); } catch (e) { v = { ok: false, error: String(e) }; }
    paint(v);
    if (v.running) timer = setTimeout(poll, 1000);
  }

  function list(c) {
    return `<div class="tblwrap"><table class="t"><thead><tr><th>Installer</th><th>Version</th><th class="num">Size</th></tr></thead><tbody>
      ${c.items.map(i => `<tr><td><b>${esc(i.name)}</b><div class="small muted">${esc(i.what)}${i.note ? ` ${esc(i.note)}` : ""}</div></td>
        <td class="mono">${esc(i.version)}</td><td class="num nowrap">${MB(i.size)}</td></tr>`).join("")}
      <tr><td><b>Vendor libraries</b><div class="small muted">Every one the robots use, ready to install offline:
        ${c.libraries.map(l => `${esc(l.name)} ${esc(l.version)}${l.why ? ` <span data-tip="inst.why">(${esc(l.why)})</span>` : ""}`).join(", ")}.</div>
        ${c.libraries.some(l => l.missing.length) ? `<div class="small warn">Not found, so these need the internet once:
          ${c.libraries.flatMap(l => l.missing).map(esc).join(", ")}</div>` : ""}</td>
        <td></td><td class="num nowrap">${MB(c.size - c.items.reduce((s, i) => s + i.size, 0))}</td></tr>
      </tbody></table></div>
      ${(c.missing || []).length ? `<div class="callout warn"><b>Not in this zip:</b> ${c.missing.map(m => `${esc(m.name)}: ${esc(m.why)}`).join(" ")}</div>` : ""}`;
  }

  // What the box's controls are: it is drawn again only when that changes. While it works, only the
  // stage line and the bar change; drawing the whole box every second took the Stop button, and the
  // keyboard's place with it, out from under the person.
  let shape = "";
  const nowLine = v => `<b>${esc(STAGE[v.stage] || v.stage)}</b>${v.label ? `: ${esc(v.label)}` : ""}
          ${v.total ? ` <span class="mono">${GB(v.done)} of ${GB(v.total)}</span>` : v.stage === "checking" ? " (about a minute)" : ""}`;

  function paint(v) {
    const box = $("#in-box");
    if (!box) return;
    const c = v.catalog;
    const busy = v.running;
    const pct = v.total ? Math.min(100, 100 * v.done / v.total) : 0;
    const room = v.free != null && c ? v.free >= c.size * 2.1 : true;
    const now = busy ? `busy|${v.ok}|${c ? c.checked : ""}` : "";
    if (busy && now === shape && $("#in-now", box)) {
      $("#in-now", box).innerHTML = nowLine(v);
      $("#in-bar", box).style.width = pct.toFixed(1) + "%";
      return;
    }
    shape = now;
    const had = box.contains(document.activeElement) ? document.activeElement.id : null;
    box.innerHTML = `
      ${!v.ok ? `<div class="callout warn">${esc(v.error)}</div>` : ""}
      ${c ? `<p>For FRC <b>${esc(c.year)}</b>, Windows: <b>${GB(c.size)}</b> in all.
          Checked ${esc(new Date(c.checked).toLocaleString())}.</p>${list(c)}`
        : busy || v.stage === "error" ? "" : `<p class="hint">Not checked yet. Checking asks each publisher's site for this
          season's newest versions: it needs the internet, for about a minute.</p>`}
      ${busy ? `<p id="in-now">${nowLine(v)}</p>
        <div class="bar"><div id="in-bar" style="width:${pct.toFixed(1)}%"></div></div>` : ""}
      ${v.stage === "error" || v.stage === "stopped" ? `<div class="callout warn">${esc(v.message)}${v.detail
        ? `<div class="small muted inst-detail">Details: <span class="mono">${esc(v.detail)}</span></div>` : ""}</div>` : ""}
      ${v.stage === "done" ? `<div class="callout">Made: <span class="mono">${esc(v.zip)}</span>.
          The downloads stay in <span class="mono">${esc(v.cache)}</span>, so the next zip only fetches what changed.</div>` : ""}
      ${c && !busy && v.stage !== "done" ? `<p class="small muted">Saved to <span class="mono">${esc(v.out)}</span>.
          It needs about ${GB(c.size * 2.1)} free while it works (the downloads, then the zip)${v.free != null ? `: ${GB(v.free)} is` : ""}.</p>` : ""}
      ${!room && !busy ? `<div class="callout warn">This drive may not have room, unless most of it is downloaded
          already. Making it says exactly how much it needs.</div>` : ""}
      <div class="row">
        ${busy ? `<button class="btn" id="in-stop" data-tip="inst.stop">Stop</button>` : `
          ${c ? "" : `<button class="btn" id="in-check" data-tip="inst.check">Check the newest versions</button>`}
          <button class="btn primary" id="in-make" data-tip="inst.make">${v.stage === "done" ? "Make it again" : "Make the zip"}</button>
          ${v.stage === "done" ? `<button class="btn" id="in-show" data-tip="inst.show">Show in folder</button>` : ""}`}
        <button class="btn" id="in-close" data-tip="inst.close">Close</button></div>`;
    const on = (id, fn) => { const b = $(id, box); if (b) b.onclick = fn; };
    on("#in-check", () => start("/api/installers/check"));
    on("#in-make", () => start("/api/installers/make"));
    on("#in-stop", async () => { await App.api("/api/installers/stop", {}); poll(); });
    on("#in-show", async () => { const r = await App.api("/api/installers/show", {}); if (!r.ok) App.toast(r.error); });
    on("#in-close", () => { stopPolling(); App.closeModal(); });
    // The box was drawn again under the keyboard (Stop became Make it again): keep focus in it.
    if (had !== null && !box.contains(document.activeElement)) {
      const to = (had && $("#" + had, box)) || $("#in-check, #in-make, #in-close", box);
      if (to) to.focus();
    }
  }

  async function start(url) {
    const r = await App.api(url, {});
    if (!r.ok) App.toast(r.error, 6000);
    poll();
  }

  async function open() {
    App.modal(`<h2>FRC installers, offline</h2>
      <p class="hint">One zip of this season's installers and the robots' vendor libraries, each straight
        from its publisher, to set up a laptop with no internet. The zip's README says the order.</p>
      <div id="in-box"></div>`);
    // Opening it asks nothing of the internet: "Not checked yet" and the Check button until the person
    // presses it (a school network's failure must not greet them as the first thing they see).
    const v = await App.api("/api/installers");
    paint(v);
    // The dialog opened empty, so it took focus itself: now its first control can.
    const first = $("#in-box button");
    if (first && !$("#in-box").contains(document.activeElement)) first.focus();
    if (v.running) poll();
  }

  return { open };
})();

$("#installers").onclick = () => Installers.open();
