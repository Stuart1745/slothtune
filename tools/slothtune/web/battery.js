// Which battery is in: the header's Battery chip, and the picker the drive team taps after a swap.
// The robot asks again after every boot (a swap means the robot was off); the Driver Station
// dashboard's "Battery" drop-down does the same job when this laptop isn't there.
"use strict";

const Battery = (() => {
  let cache = null, loadedAt = 0, askedBoot = null;
  const WORDS = { good: "good", practice: "practice", retire: "retire" };

  async function load() {
    cache = await App.api("/api/battery");
    loadedAt = Date.now();
    return cache;
  }

  function row(id) {
    return ((cache && cache.batteries) || []).find(b => b.id === id) || {};
  }

  function spark(trend, r) {
    if (!trend || trend.length < 2) return "";
    const lo = Math.min(10, ...trend), hi = Math.max(r.practice_max_mohm + 4, ...trend);
    const pts = trend.map((v, i) => `${(i / (trend.length - 1) * 70).toFixed(1)},${(20 - (v - lo) / (hi - lo) * 18).toFixed(1)}`);
    const y = v => (20 - (v - lo) / (hi - lo) * 18).toFixed(1);
    return `<svg class="batt-spark" viewBox="0 0 70 22" aria-hidden="true">
      <line x1="0" x2="70" y1="${y(r.good_max_mohm)}" y2="${y(r.good_max_mohm)}" class="lim"/>
      <polyline points="${pts.join(" ")}"/></svg>`;
  }

  function when(stamp) {
    const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(stamp || "");
    return m ? `${+m[2]}/${+m[3]} ${m[4]}:${m[5]}` : "";
  }

  /** ``unasked``: opened by a new robot start, not a press. Then it waits for a robot that is really there
   * (one that dropped meanwhile left a list nobody could tap) and never takes another dialog's place. */
  async function open(unasked) {
    const r = await load();
    if (unasked && (!r.connected || !$("#modal").hidden)) { askedBoot = null; return; }
    // Only the team's list (and "Borrowed"); a battery taken off the list keeps its history below.
    const shown = r.batteries.filter(b => b.listed);
    App.modal(`<h2>${r.connected ? "Which battery is in?" : "The team's batteries"}</h2>
      <p>${r.connected ? "Tap the number on the battery; <b>Borrowed</b> for one without a team number."
        : "How each one is doing. The robot isn't connected, so there is nothing to pick now: once it is, tap the battery that went in."}</p>
      ${r.robot_path ? `<div class="callout warn"><b>${esc(r.robot_path.title)}.</b> ${esc(r.robot_path.why)}</div>` : ""}
      ${r.next ? `<p class="batt-next" data-tip="battery.next"><b>Next to use: Battery ${esc(r.next.id)}</b>, ${esc(r.next.why)}</p>` : ""}
      <div class="batt-grid" ${shown.some(b => b.id === r.id) ? "" : "data-nofocus"}>${shown.map(b => `<button class="batt ${b.status || ""} ${b.id === r.id ? "on" : ""}" data-id="${esc(b.id)}" ${b.id === r.id ? "autofocus" : ""}
          ${r.connected ? "" : "disabled"} data-needs-library aria-label="Battery ${esc(b.id)}${b.status ? ", " + WORDS[b.status] : ""}">
          <span class="batt-n${b.id.length > 3 ? " long" : ""}">${esc(b.id)}</span>
          <span class="batt-s">${b.status ? `${WORDS[b.status]} · ${b.mohm} mΩ` : "not measured"}</span>${b.id === r.id ? `<span class="batt-in">in now</span>` : ""}${r.next && b.id === r.next.id ? `<span class="batt-in">next</span>` : ""}</button>`).join("")}</div>
      ${r.id && r.rest_v > 1 ? `<p class="small">Battery ${esc(r.id)} read ${fmt(r.rest_v, 2)} V at rest when it was picked
        (${r.rest_v >= 12.5 ? charge(r.rest_v) : `<b>${charge(r.rest_v)}</b>`}).</p>` : ""}
      <div class="row learn-row"><span class="small muted" data-tip="battery.plug">Its plug and leads:</span>${Learn.chips(["crimp_sb50", "wire_gauge", "wire_loss"])}</div>
      <div class="row learn-row"><span class="small muted" data-tip="battery.how">How a battery works:</span>${Learn.chips(["lead_acid", "battery_charging", "battery_types"])}</div>
      <details class="batt-details"><summary>How each battery is doing</summary>
        <div class="tblwrap"><table class="t"><thead><tr><th>Battery</th><th></th><th data-tip="battery.sag" data-quiet>Sag</th><th data-tip="battery.rest" data-quiet>At rest</th><th data-tip="battery.measured" data-quiet>Measured</th><th data-tip="battery.trend" data-quiet>Trend</th><th>From</th></tr></thead><tbody>
        ${r.batteries.filter(b => b.n).map(b => `<tr><td><b>${esc(b.id)}</b>${b.listed ? "" : ` <span class="muted small">off the list</span>`}</td>
          <td>${b.status ? `<span class="chip ${b.status === "good" ? "good" : b.status === "practice" ? "warn" : "bad"}">${WORDS[b.status]}</span>` : ""}</td>
          <td class="num">${b.mohm != null ? b.mohm + " mΩ" : "–"}</td><td class="num">${b.v_rest != null ? fmt(b.v_rest, 2) + " V" : "–"}</td>
          <td class="small">${b.n ? `${b.n}×, last ${esc(when(b.when))}` : ""}</td><td>${spark(b.trend, r)}</td>
          <td class="small muted">${esc(b.source || "")}</td></tr>`).join("")}
        </tbody></table></div>
        <p class="hint"><span class="term" data-learn="battery">Sag</span> is how far the voltage drops per amp, battery and connections together, in milliohms: lower is better.
        Good up to ${r.good_max_mohm}, practice up to ${r.practice_max_mohm}, retire above. A new ${esc(r.datasheet.name)} alone is about
        ${r.datasheet.r_ohm * 1000} mΩ (its datasheet). Every wheel test and every match log you open measures the battery that was picked.</p>
      </details>
      ${r.robot_grades_stale ? `<p class="small">The robot's Battery check line on the dashboard shows these grades and the
        battery to use next, from the last grades sent. These are newer.</p>` : ""}
      <div class="row">${r.robot_grades_stale ? `<button class="btn primary" id="batt-send" data-tip="battery.send">Send the grades to the robot…</button>` : ""}<button class="btn" id="batt-edit" data-tip="battery.edit">Edit the battery list…</button><button class="btn" id="batt-close">Close</button></div>`,
    root => {
      $$("[data-id]", root).forEach(b => b.onclick = () => pick(b.dataset.id));
      $("#batt-close", root).onclick = () => App.closeModal();
      $("#batt-edit", root).onclick = () => edit(shown.filter(b => b.listed).map(b => b.id));
      const send = $("#batt-send", root);
      if (send) send.onclick = async () => {
        if (await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["batteryGrades"], value: r.robot_grades },
          "Battery grades for the robot")) App.toast("Saved. Redeploy, and the dashboard shows them.", 6000);
      };
    });
  }

  // The charge check on a resting voltage: the same words the robot puts on the dashboard.
  // Decision 340: 12.8 V at rest is fully charged (battery.py REST_FULL_V; BatteryPicker.CHARGED_V).
  const charge = v => !(v > 1) ? "" : v >= 12.8 ? "fully charged" : v >= 12.5 ? "not fully charged" : "CHARGE IT before a match";

  async function pick(id) {
    const r = await App.api("/api/battery/pick", { id });  // needs-library: [data-id]
    if (!r.ok) { App.toast(r.error); return; }
    App.closeModal();
    const b = row(id);
    // The robot reads the battery the moment it is picked; give it a moment, then say what it read.
    await new Promise(res => setTimeout(res, 600));
    const now = await load();
    const read = now.id === id && now.rest_v > 1 ? `: ${fmt(now.rest_v, 2)} V at rest, ${charge(now.rest_v)}` : "";
    App.toast(`Battery ${id} is in${read}${b.status ? `. Sag last time: ${WORDS[b.status]}, ${b.mohm} mΩ` : ""}.`, 6000);
    if (b.status === "retire") setTimeout(() => App.toast(`Battery ${id} sagged hard last time: use another for matches.`, 6000), 6200);
  }

  // Decision 258 (Stuart 12-05: "that was a 2025 battery, so we need not just 1-10 for batteries but the
  // year as well"): each battery by its year and its number ("2025-5"). A battery that was on the list
  // under its number alone keeps its history: "Was" names it, and the laptop counts its measurements
  // under the new name (slothtune.json batteryRenames; the robot ignores the key).
  const YEAR_ID = /^(\d{4})-(.+)$/;
  function edit(ids) {
    const thisYear = new Date().getFullYear();
    const rows = (ids.length ? ids : [""]).filter(i => i !== "Borrowed").map(i => {
      const m = YEAR_ID.exec(i);
      return m ? { year: m[1], num: m[2], was: "" } : { year: "", num: i, was: i };
    });
    const row = r => `<tr><td><input class="batt-year" data-tip="battery.list" inputmode="numeric" maxlength="4" placeholder="${thisYear}" value="${esc(r.year)}" aria-label="Year"></td>
      <td><input class="batt-num" data-tip="battery.list" value="${esc(r.num)}" aria-label="Number"></td>
      <td><input class="batt-was" data-tip="battery.was" value="${esc(r.was)}" placeholder="-" aria-label="Was (its old name, for its history)"></td></tr>`;
    App.modal(`<h2>The team's batteries</h2>
      <p>Each battery by the <b>year</b> and the <b>number</b> written on it: two "5"s from different years are
      different batteries. <b>Was</b> is its old name here (just "5"), so its history carries over. The list
      becomes the choices here and in the dashboard's Battery drop-down after the next deploy; leaving one out
      retires it, its history kept.</p>
      <table class="t small batt-edit"><thead><tr><th>Year</th><th>Number</th><th data-tip="battery.was">Was</th></tr></thead>
        <tbody>${rows.map(row).join("")}</tbody></table>
      <div class="row"><button class="btn" id="batt-add">Add a battery</button></div>
      <div class="row"><button class="btn primary" id="batt-save">Save…</button><button class="btn" id="batt-cancel">Cancel</button></div>`,
    root => {
      $("#batt-cancel", root).onclick = () => App.closeModal();
      $("#batt-add", root).onclick = () => {
        $(".batt-edit tbody", root).insertAdjacentHTML("beforeend", row({ year: String(thisYear), num: "", was: "" }));
      };
      $("#batt-save", root).onclick = async () => {
        const list = [], renames = {};
        for (const tr of $$(".batt-edit tbody tr", root)) {
          const y = $(".batt-year", tr).value.trim(), n = $(".batt-num", tr).value.trim(), was = $(".batt-was", tr).value.trim();
          if (!n) continue;
          if (y && !/^\d{4}$/.test(y)) { App.toast(`"${y}" isn't a year.`); return; }
          const id = y ? `${y}-${n}` : n;
          if (!list.includes(id)) list.push(id);
          if (was && was !== id) renames[was] = id;
        }
        if (!list.length) { App.toast("List at least one battery."); return; }
        const edits = [{ file: "slothtune.json", path: ["batteries"], value: list }];
        if (Object.keys(renames).length) edits.push({ file: "slothtune.json", path: ["batteryRenames"], value: renames });
        await App.previewAndSave({ kind: "edits", edits }, "Battery list");
      };
    });
  }

  // Written only when it changes: the header calls this ten times a second.
  const setTipNow = (el, s) => { if (el.dataset.tipNow !== s) el.dataset.tipNow = s; };
  // Called by the header on every live poll.
  function paintChip(live, robot) {
    const chip = $("#battery-chip");
    if (!chip) return;
    if (!live) { setChip(chip, "Battery –", "", "–"); delete chip.dataset.tipNow; return; }
    const id = live.battery_id || "";
    if ((!cache || Date.now() - loadedAt > 30000) && !paintChip.loading) {
      paintChip.loading = true;
      load().finally(() => { paintChip.loading = false; });
    }
    if (!id) {
      setChip(chip, "Battery ?", "warn", "?");
      setTipNow(chip, "Nobody has said which battery is in. Tap to pick its number.");
      // Once per robot boot, ask straight away - unless something else is on screen or running.
      const boot = robot && robot.boot_id;
      if (boot && askedBoot !== boot && App.env() !== "SIM" && $("#modal").hidden && !(App.state.test || {}).running) {
        askedBoot = boot;
        open(true);
      }
      return;
    }
    const b = row(id);
    setChip(chip, "Battery " + id, b.status === "retire" ? "bad" : b.status === "practice" ? "warn" : b.status === "good" ? "good" : "", String(id));
    setTipNow(chip, b.status ? `Battery ${id}: ${WORDS[b.status]}, ${b.mohm} mΩ when last measured.` : `Battery ${id} has not been measured yet.`);
  }

  $("#battery-chip").onclick = () => open();
  return { open, paintChip, load };
})();
