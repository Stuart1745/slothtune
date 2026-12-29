// The first day back with the robots (decision 622): docs/ROBOT_DAY.md's tables as a list to tick off, with
// what each check said. The plan is only in that file (firstday.py reads it); the answers stay on this laptop.
"use strict";

const FirstDay = (() => {
  const LAST = "slothtune.firstday.group";
  const words = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`(.+?)`/g, "<code>$1</code>");
  const CLS = { ok: "ok-t", other: "bad-t", skip: "muted" };

  async function open() {
    let d;
    try { d = await App.api("/api/firstday"); } catch (e) { d = { ok: false, error: String(e.message || e) }; }
    if (!d.ok) { App.toast(d.error); return; }
    let at = null;
    try { at = localStorage.getItem(LAST); } catch (e) { /* storage blocked */ }
    App.modal(`<div class="row spread"><h2>The first day back</h2><span id="fd-total" class="small muted" role="status"></span></div>
      <p class="small">What has never run on a real robot, in an order that works. Do one, then say what came of it on <b>${esc(d.robot)}</b>.</p>
      <div class="fd"><div class="fd-nav" role="group" aria-label="Part of the plan"></div><div class="fd-body" tabindex="-1"></div></div>
      <div class="row"><button class="btn" id="fd-copy" data-tip="first.copy">Copy what was found</button>
        <button class="btn" id="fd-close">Close</button></div>`, box => {
      const nav = $(".fd-nav", box), body = $(".fd-body", box);
      const groups = () => [{ key: "hour", title: "Only an hour?" }, ...d.groups];
      if (!groups().some(g => g.key === at)) at = d.done ? d.groups[0].key : "hour";
      const paintNav = () => {
        $("#fd-total", box).textContent = `${d.done} of ${d.total} done`;
        nav.innerHTML = groups().map(g => `<button class="fd-g${g.key === at ? " on" : ""}" data-fd-g="${esc(g.key)}" aria-pressed="${g.key === at}" data-tip="first.group">
          <b>${g.rows ? esc(g.key) + ". " : ""}${esc(g.title)}</b>${g.rows ? `<span class="small">${g.done} of ${g.rows.length}${g.odd ? ` · <span class="bad-t">${g.odd} something else</span>` : ""}</span>` : ""}</button>`).join("");
        $$("[data-fd-g]", nav).forEach(b => b.onclick = () => {
          at = b.dataset.fdG;
          try { localStorage.setItem(LAST, at); } catch (e) { /* storage blocked */ }
          paintNav(); paint(); body.scrollTop = 0;
          $(`[data-fd-g="${at}"]`, nav).focus();
        });
      };
      const row = r => {
        const m = r.mine;
        return `<li data-fd="${r.id}"><p>${words(r.do)}</p><p class="small muted">${words(r.expect)}</p>
          <div class="row"><div class="seg" role="group" aria-label="What came of it">${Object.entries(d.results).map(([k, w]) =>
            `<button data-fd-set="${k}" class="${m && m.result === k ? "on" : ""}" aria-pressed="${!!m && m.result === k}" data-tip="first.${k}">${esc(w)}</button>`).join("")}</div>
          ${r.others.map(a => `<span class="small">${esc(a.robot)}: <span class="${CLS[a.result]}">${esc(d.results[a.result])}</span></span>`).join("")}</div>
          ${m ? `<label class="fd-note small">${m.result === "ok" ? "Anything to write down" : m.result === "skip" ? "Why not" : "What it said or did"}
            <textarea rows="2" maxlength="600" data-tip="first.note">${esc(m.note)}</textarea></label>` : ""}</li>`;
      };
      const paint = () => {
        const g = groups().find(x => x.key === at);
        body.innerHTML = g.rows ? `${g.intro ? `<p class="small">${words(g.intro)}</p>` : ""}<ol class="fd-rows">${g.rows.map(row).join("")}</ol>`
          : `<p class="small">Do these, in this order. The rest can wait for another day.</p><ol class="fd-hour">${d.hour.map(x => `<li>${words(x)}</li>`).join("")}</ol>`;
        $$("[data-fd]", body).forEach(li => {
          const r = g.rows.find(x => x.id === li.dataset.fd), note = $("textarea", li);
          $$("[data-fd-set]", li).forEach(b => b.onclick = async () => {
            const k = b.dataset.fdSet, off = r.mine && r.mine.result === k;
            if (!await send(r, off ? null : k, note ? note.value : "")) return;
            paintNav(); paint();
            const back = $(`[data-fd="${r.id}"]`, body);
            const to = !off && k !== "ok" ? $("textarea", back) : $(`[data-fd-set="${k}"]`, back);
            if (to) to.focus();
          });
          if (note) note.onchange = () => send(r, r.mine.result, note.value);
        });
      };
      const send = async (r, result, note) => {
        let a;
        try { a = await App.api("/api/firstday", { id: r.id, result, note }); } catch (e) { a = { ok: false, error: String(e.message || e) }; }
        if (!a.ok) { App.toast(a.error); return false; }
        // The page's own rows are kept, so a note being typed somewhere else isn't lost.
        d.done = a.done;
        d.groups.forEach((g, i) => { g.done = a.groups[i].done; g.odd = a.groups[i].odd; });
        r.mine = result ? { result, note } : null;
        return true;
      };
      $("#fd-copy", box).onclick = async () => {
        let a;
        try { a = await App.api("/api/firstday/report"); await navigator.clipboard.writeText(a.text); App.toast("Copied. Read it before you send it: it has your notes in it."); }
        catch (e) { App.toast("Couldn't copy it: " + (e.message || e)); }
      };
      $("#fd-close", box).onclick = () => App.closeModal();
      paintNav(); paint();
    });
  }
  return { open };
})();
