// Your own checks (decision 570): what After the match looks for in every log because this team asked it to.
// A check is one thing the robot logs, a limit, how long, and when (ownchecks.py). Pick it from the newest log,
// try it on the last ones, and it is saved in slothtune.json with the robot's code.
"use strict";

const OwnChecks = (() => {
  const blank = () => ({ id: "", name: "", key: "", op: "over", value: "", for_s: 0.5, when: "enabled", level: "warn", do: "" });
  const val = v => v == null ? "" : Math.abs(v) >= 1e6 ? v.toExponential(2) : String(+v.toPrecision(4));

  // ``where``: { source, folder, n }, the logs After the match is showing. ``saved``: called when the list changed.
  async function open(where, saved, draft) {
    let d;
    try { d = await App.api("/api/ownchecks?" + new URLSearchParams(where)); } catch (e) { d = { ok: false, error: String(e.message || e) }; }
    if (!d.ok) { App.toast(d.error); return; }
    const plain = c => { const k = { ...c }; delete k.words; return k; };
    let cur = draft || blank();
    const write = async (list, title) => {
      App.closeModal();
      const ok = await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["logChecks"], value: list }, title);
      if (ok && saved) saved();
      return ok;
    };
    const opt = (o, on) => Object.entries(o).map(([k, w]) => `<option value="${k}"${k === on ? " selected" : ""}>${esc(w)}</option>`).join("");
    App.modal(`<h2>Your own checks</h2>
      <p class="small">Something this robot does that Sloth Tune doesn't know to look for. Each check runs on every log and shows in To fix when it finds something.</p>
      <div class="oc">
        <div><h3>This robot's checks</h3>
          ${d.checks.length ? `<ul class="oc-list">${d.checks.map((c, i) => `<li><b>${esc(c.name)}</b><span class="small muted">${esc(c.words)}</span>
            <span class="row"><button class="btn small" data-oc-edit="${i}" data-tip="own.edit">Change</button><button class="btn small danger" data-oc-gone="${i}" data-tip="own.remove">Remove…</button></span></li>`).join("")}</ul>`
          : `<p class="small muted">None yet. An idea: a mechanism's current over its usual for a second, or a sensor that stays on.</p>`}</div>
        <div><h3 id="oc-what"></h3>
          <label class="oc-f">Name<input id="oc-name" maxlength="60" autocomplete="off" data-tip="own.name"></label>
          <label class="oc-f">What to watch${d.log ? ` <span class="small muted">from ${esc(d.log)}</span>` : ""}<input id="oc-find" type="text" placeholder="Type part of its name" autocomplete="off" data-tip="own.find"></label>
          <select id="oc-key" size="6" aria-label="What to watch" data-tip="own.key"></select>
          <p class="small" id="oc-range" aria-live="polite"></p>
          <div class="oc-row"><label>Is <select id="oc-op" data-tip="own.op">${opt({ over: "over", under: "under", on: "on", off: "off" }, cur.op)}</select></label>
            <label id="oc-vl"><span class="sr">Limit</span><input id="oc-value" class="in-6" inputmode="decimal" data-tip="own.value"></label>
            <label>for <input id="oc-for" class="in-4" inputmode="decimal" data-tip="own.for"> s</label>
            <select id="oc-when" aria-label="When to look" data-tip="own.when">${opt(d.when, cur.when)}</select>
            <label>Show as <select id="oc-level" data-tip="own.level">${opt({ warn: "Check", bad: "Fix" }, cur.level)}</select></label></div>
          <label class="oc-f">What to do about it<input id="oc-do" maxlength="300" autocomplete="off" data-tip="own.do"></label>
          <div class="row"><button class="btn" id="oc-try" data-tip="own.try">Try it on the last logs</button>
            <button class="btn primary" id="oc-save" data-tip="own.save">Save to slothtune.json…</button><button class="btn" id="oc-close">Close</button></div>
          <div id="oc-out" class="small" role="status">${d.why ? `<span class="warn-t">${esc(d.why)}</span>` : ""}</div></div>
      </div>`, box => {
      const f = id => $("#oc-" + id, box);
      const names = d.names.slice();
      const show = () => {
        f("what").textContent = cur.id ? "Change this check" : "A new check";
        f("name").value = cur.name; f("value").value = cur.value ?? ""; f("for").value = cur.for_s; f("do").value = cur.do;
        f("op").value = cur.op; f("when").value = cur.when; f("level").value = cur.level;
        f("find").value = "";
        // A check on something the newest log doesn't have keeps its name, so changing its limit doesn't lose it.
        if (cur.key && !names.some(x => x.key === cur.key)) names.unshift({ key: cur.key, label: cur.key.replace(/^\/(RealOutputs\/)?/, ""), missing: true });
        fill();
      };
      const fill = () => {
        const w = f("find").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
        const xs = names.filter(x => x.key === cur.key || w.every(k => x.label.toLowerCase().includes(k)));
        f("key").innerHTML = xs.map(x => `<option value="${esc(x.key)}"${x.key === cur.key ? " selected" : ""}>${esc(x.label)}</option>`).join("");
        range();
      };
      const range = () => {
        const x = names.find(k => k.key === cur.key);
        setHidden(f("vl"), cur.op === "on" || cur.op === "off");
        f("range").textContent = !x ? "" : x.missing ? "The newest log doesn't have this." : x.onoff ? "On or off." : x.min == null ? "No reading while enabled in the newest log."
          : `In the newest log, while enabled: ${val(x.min)} to ${val(x.max)}.`;
      };
      const read = () => { cur = { ...cur, name: f("name").value, value: f("value").value, for_s: f("for").value, do: f("do").value, op: f("op").value, when: f("when").value, level: f("level").value }; return cur; };
      const say = (html, cls) => { f("out").innerHTML = `<span class="${cls || ""}">${html}</span>`; };
      const ask = async () => {
        say("Reading the last logs…");
        let r;
        try { r = await App.api("/api/ownchecks/try", { ...where, check: read() }); } catch (e) { r = { ok: false, error: String(e.message || e) }; }
        if (!r.ok) say(esc(r.error), "bad-t");
        return r;
      };
      f("find").oninput = fill;
      f("key").onchange = () => {
        read(); cur.key = f("key").value;
        const x = names.find(k => k.key === cur.key), sw = cur.op === "on" || cur.op === "off";
        if (x && x.onoff !== undefined && x.onoff !== sw) { cur.op = x.onoff ? "on" : "over"; f("op").value = cur.op; }
        range();
      };
      f("op").onchange = () => { read(); range(); };
      f("try").onclick = async () => {
        const r = await ask();
        if (!r.ok) return;
        const hit = r.logs.filter(x => x.count).length;
        f("out").innerHTML = `<b>${esc(r.words)}</b>${r.logs.length ? `<span>${hit ? `Found in ${hit} of the last ${r.logs.length}.` : `Never in the last ${r.logs.length}.`}</span>
          <ul>${r.logs.map(x => `<li><b>${esc(x.label)}</b> ${x.error ? `couldn't be read: ${esc(x.error)}` : !x.has ? "doesn't have it" : x.count ? `${x.count} time${x.count === 1 ? "" : "s"}: ${esc(x.events.map(e => e.text).join("; "))}${x.count > x.events.length ? "; and more" : ""}` : "none"}</li>`).join("")}</ul>` : `<span>${esc(r.why || "")}</span>`}`;
      };
      f("save").onclick = async () => {
        const r = await ask();
        if (!r.ok) return;
        const c = r.check, list = d.checks.map(plain), at = cur.id ? list.findIndex(x => x.id === cur.id) : -1;
        if (at >= 0) list[at] = c;
        else if (list.some(x => x.id === c.id)) { say("Another check already has that name.", "bad-t"); return; }
        else list.push(c);
        if (!await write(list, `Save "${c.name}"`)) open(where, saved, cur);
      };
      f("close").onclick = () => App.closeModal();
      $$("[data-oc-edit]", box).forEach(b => b.onclick = () => { cur = plain(d.checks[+b.dataset.ocEdit]); f("out").innerHTML = ""; show(); f("name").focus(); });
      $$("[data-oc-gone]", box).forEach(b => b.onclick = async () => {
        const gone = d.checks[+b.dataset.ocGone];
        await write(d.checks.filter(x => x !== gone).map(plain), `Remove "${gone.name}"`);
        open(where, saved);
      });
      show();
    });
  }
  return { open };
})();
