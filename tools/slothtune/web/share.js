// Help > Share logs (decisions 291 and 292, Stuart 12-09): sends this laptop's logs to the people who
// build Sloth Tune, so they can see what works, what confuses and what broke. Off until someone at the
// laptop turns it on (a student may); the dialog says exactly what goes and what never does. The
// sending is the server's (telemetry.py), in the background, newest first.
"use strict";

const Share = (() => {
  const sw = document.getElementById("share-t");
  let st = null;

  const ago = t => {
    if (!t) return "never";
    const m = Math.round((Date.now() / 1000 - t) / 60);
    return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 48 * 60 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
  };
  const paintSw = () => { if (sw && st) sw.textContent = `Share logs: ${st.enabled ? "on" : "off"}`; };

  async function load() {
    const d = await App.api("/api/telemetry");
    if (d && d.ok !== false) { st = d; paintSw(); }
    return st;
  }

  function statusLine(s) {
    if (!s.enabled) return "Off. Nothing is sent.";
    if (s.running) return "Sending now…";
    if (s.error) return `On. The last try didn't reach the service (${esc(s.error)}); it tries again in about 10 minutes.`;
    return `On. ${s.files} file${s.files === 1 ? "" : "s"} sent so far; last sent ${ago(s.last_sent)}${s.waiting ? `; ${s.waiting} more waiting for the next round` : ""}.`;
  }

  async function open() {
    const s = await load();
    if (!s) { App.toast("The app didn't answer. Try again in a moment."); return; }
    App.modal(`<h2>Share logs with the Sloth Tune team?</h2>
      <p>While this is on, this laptop sends its logs to the people who build Sloth Tune, so they can see what works, what confuses and what broke, and make it better. Anyone on the team may turn it on or off.</p>
      <div class="share-cols">
        <div><b>What goes</b><ul class="share-list">
          <li>How the app is used (the UX log: screens and buttons pressed), and its error log</li>
          <li>Every saved test run</li>
          <li>The Driver Station's logs (.dslog and .dsevents)</li>
          <li>The open robot's configuration files (src/main/deploy)</li></ul></div>
        <div><b>What never goes</b><ul class="share-list">
          <li>Names, and anything typed into the app</li>
          <li>The session record (it names who ran it)</li>
          <li>Where files are on this laptop</li>
          <li>Passwords or keys</li></ul></div>
      </div>
      <p class="small muted">It goes to a private store only the Sloth Tune team reads. This laptop is known there by a random ID made on it, <code>${esc(s.install.slice(0, 8))}…</code>, not by its name. Newest files first, about 60 MB every 10 minutes while the app is open.</p>
      <p class="small" id="share-status" role="status">${statusLine(s)}</p>
      <div class="row">${s.enabled ? `<button class="btn primary" id="share-go" data-tip="share.off" autofocus>Turn sharing off</button>`
        : `<button class="btn primary" id="share-go" data-tip="share.on" autofocus>Turn sharing on</button>`}
        <button class="btn" id="share-close">Close</button></div>`, box => {
      $("#share-close", box).onclick = () => App.closeModal();
      $("#share-go", box).onclick = async () => {
        const d = await App.api("/api/telemetry", { enabled: !st.enabled });
        if (!d || d.ok === false) { App.toast((d && d.error) || "Not changed.", 6000); return; }
        st = d;
        paintSw();
        App.closeModal();
        App.toast(d.enabled ? "Sharing on: logs start sending within a minute, newest first." : "Sharing off: nothing more is sent.");
      };
    });
  }

  if (sw) sw.addEventListener("click", open);
  load();
  return { open, load };
})();
