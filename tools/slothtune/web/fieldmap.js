// Field calibration's Field map (Stuart 12-09: "a field map with the robot as to where we should put
// it and how we should test it"), and the season every field page uses ("we also need to be able to
// easily load next year's field and AprilTag maps").
//
// FieldMap.key() is the season picked here (a WPILib layout's name, "2026-rebuilt-welded"); Live,
// the survey and this map all ask the server for that one. "" is the server's default: the newest.
// The map draws the field as Live does (PathPlanner's picture when there is one for the season,
// x right from the blue wall, 100 picture pixels a meter) and the spots fieldplan.py picks.
//
// Decision 311 (Stuart 12-11: "we may be put on one side or the other ... also we may be put on the
// top or bottom so 4 possible locations for field calibration"): Where you calibrate picks the
// quarter the event gave the team, or the whole field; every spot stays in it, the rest is dimmed.
"use strict";

const FieldMap = (() => {
  const KEY = "slothtune.field.layout";
  const key = () => { try { return localStorage.getItem(KEY) || ""; } catch (e) { return ""; } };
  const ZKEY = "slothtune.field.zone";
  const zone = () => { try { return localStorage.getItem(ZKEY) || ""; } catch (e) { return ""; } };
  // The season, and the quarter the team calibrates in (only the plan reads it; /api/field ignores it).
  const query = () => { const q = new URLSearchParams(); if (key()) q.set("layout", key()); if (zone()) q.set("zone", zone()); return q.toString() ? "?" + q : ""; };
  const ZONES = [["blue-top", "Blue, top"], ["red-top", "Red, top"], ["blue-bottom", "Blue, bottom"], ["red-bottom", "Red, bottom"]];
  function setKey(k) {
    try { k ? localStorage.setItem(KEY, k) : localStorage.removeItem(KEY); } catch (e) { /* storage blocked */ }
    App.emit("fieldkey", k);
  }

  const NS = "http://www.w3.org/2000/svg";
  const el = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  };

  // The jobs, in the order they are done at a field, each with its spots on the map.
  const STEPS = [
    { id: "light", title: "Tune the camera to the light", spots: p => p.look.filter(s => s.id === p.light),
      text: "Robot disabled at <b>L</b>, a camera facing the tags, 6 to 13 ft away, the field's match lighting on.",
      go: { tab: "calibrate", panel: "cal-newfield" }, goLabel: "New field: 1. Light" },
    { id: "sweep", title: "Sweep at each S", spots: p => p.sweeps, turn: true,
      text: "On the floor, bumpers on, 3 ft clear all round, someone holding the deadman. <b>Sweep here</b> spins it a full turn each way. Then <b>Work out where the tags are</b>.",
      go: { tab: "calibrate", panel: "cal-newfield" }, goLabel: "New field: 2. Tags" },
    { id: "mount", title: "Check the camera mount", spots: p => p.sweeps, turn: true,
      text: "From the same sweeps: spinning in place, the vision pose should stay within about 1 in. If it swings round, measure the camera's position again.",
      go: { tab: "calibrate", panel: "cal-newfield" }, goLabel: "New field: 3. Mount" },
    { id: "floor", title: "Check the floor at F1 and F2", spots: p => p.floor || [], legs: true,
      text: "On the floor, someone holding the deadman. At <b>F1</b>, facing the arrow, <b>Drive along</b>: out and back on the line. Then at <b>F2</b>, <b>Drive across</b>. Face tags at both ends: the vision pose is the ruler.",
      go: { tab: "calibrate", panel: "cal-newfield" }, goLabel: "New field: 4. Floor" },
    { id: "survey", title: "Survey every tag, 1 to the end", spots: p => p.look, route: true,
      text: "Robot disabled. <b>Start recording</b> at 1, then push it (or drive slowly) from spot to spot in order, facing the arrow, a few seconds at each. <b>Stop</b> at the last, then <b>Work it out</b>.",
      go: { tab: "calibrate", panel: "cal-field" }, goLabel: "Field tags" },
  ];

  let root = null, data = null, loadedFor = null, step = "light", fb = null;

  function mount() {
    root = $("#cal-fieldmap");
    if (!root || root._fm) return !!root;
    root._fm = true;
    $("#fm-steps", root).innerHTML = STEPS.map((s, i) => `<li><button class="fm-step" data-fm-step="${s.id}" aria-pressed="false" data-tip="cal.fm-step" data-quiet>
        <span class="fm-n">${i + 1}</span><span><b>${esc(s.title)}</b><span class="small fm-t">${s.text}</span></span></button>
        <div class="fm-go">${HowTo.link(s.goLabel, s.go)}</div></li>`).join("");
    $$("[data-fm-step]", root).forEach(b => b.onclick = () => { step = b.dataset.fmStep; paint(); });
    $("#fm-zone", root).innerHTML = `<div class="small fm-zone-h" data-tip="cal.fm-zone"><b>Where you calibrate</b> <span class="muted">as the map shows it</span></div>
      <div class="fm-zgrid" role="group" aria-label="The quarter of the field the event gave you">${ZONES.map(([z, w]) =>
        `<button type="button" class="fm-z ${z.split("-")[0]}" data-zone="${z}" aria-pressed="false" data-tip="cal.fm-zone">${w}</button>`).join("")}</div>
      <button type="button" class="btn small fm-zall" data-zone="" aria-pressed="false" data-tip="cal.fm-zone-all">The whole field</button>`;
    $$("[data-zone]", root).forEach(b => b.onclick = () => {
      try { b.dataset.zone ? localStorage.setItem(ZKEY, b.dataset.zone) : localStorage.removeItem(ZKEY); } catch (e) { /* storage blocked */ }
      load();
    });
    $("#fm-season", root).onchange = e => { setKey(e.target.value); load(); };
    $("#fm-load", root).onclick = () => { const f = $("#fm-import", root); f.hidden = !f.hidden; if (!f.hidden) $("#fm-file", root).focus(); };
    $("#fm-import", root).onsubmit = ev => { ev.preventDefault(); importSeason(); };
    $("#fm-file", root).onchange = () => {
      const f = $("#fm-file", root).files[0];
      // A file WPILib named ("2027-gamename.json") says its season; anything else asks.
      $("#fm-named", root).hidden = !f || /^\d{4}-[a-z0-9_]+(-(welded|andymark))?\.json$/i.test(f.name);
    };
    return true;
  }

  async function load() {
    if (!mount()) return;
    loadedFor = [(App.state || {}).project || null, key()].join("|");
    data = await App.api("/api/fieldplan" + query());
    fb = null;
    paint();
  }

  function seasonPicker() {
    const sel = $("#fm-season", root), list = (data && data.layouts) || [];
    sel.innerHTML = list.map(L => `<option value="${esc(L.key)}"${L.key === data.key ? " selected" : ""}>${esc(L.label)}${L.added ? " (loaded here)" : ""}</option>`).join("")
      || `<option value="">No field loaded</option>`;
  }

  function build() {
    const svg = $("#fm-svg", root), pic = data.picture, len = data.length, wid = data.width;
    const k = pic ? pic.ppm : 100, m = pic ? pic.margin : 0.3;
    const w = pic ? pic.w : (len + 2 * m) * k, h = pic ? pic.h : (wid + 2 * m) * k;
    const sx = x => (x + m) * k, sy = y => h - (y + m) * k;
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.innerHTML = "";
    el("rect", { x: sx(0), y: sy(wid), width: len * k, height: wid * k, class: "fld" }, svg);
    if (pic) el("image", { href: pic.src, x: 0, y: 0, width: w, height: h, preserveAspectRatio: "none", ...(pic.turned ? { transform: `rotate(180 ${w / 2} ${h / 2})` } : {}) }, svg);
    else {
      el("rect", { x: sx(0) - 0.12 * k, y: sy(wid), width: 0.1 * k, height: wid * k, class: "wall blue" }, svg);
      el("rect", { x: sx(len) + 0.02 * k, y: sy(wid), width: 0.1 * k, height: wid * k, class: "wall red" }, svg);
    }
    // The quarter the event gave the team: the rest of the field dimmed, the quarter outlined.
    const Z = data.plan && data.plan.zone;
    if (Z) {
      el("path", { d: `M ${sx(0)} ${sy(0)} H ${sx(len)} V ${sy(wid)} H ${sx(0)} Z M ${sx(Z.x0)} ${sy(Z.y0)} V ${sy(Z.y1)} H ${sx(Z.x1)} V ${sy(Z.y0)} Z`,
        class: "fm-off", "fill-rule": "evenodd" }, svg);
      el("rect", { x: sx(Z.x0), y: sy(Z.y1), width: (Z.x1 - Z.x0) * k, height: (Z.y1 - Z.y0) * k, class: "fm-zone-box" }, svg);
    }
    for (const t of data.tags) {
      const g = el("g", { transform: `translate(${sx(t.x)} ${sy(t.y)}) rotate(${-t.yaw_deg})`, class: "tag", "data-tag": t.id }, svg);
      el("title", {}, g).textContent = `Tag ${t.id}`;
      el("rect", { x: -0.04 * k, y: -0.11 * k, width: 0.08 * k, height: 0.22 * k, class: "tag-face" }, g);
      el("line", { x1: 0.04 * k, y1: 0, x2: 0.3 * k, y2: 0, class: "tag-dir" }, g);
    }
    const R = data.robot, hx = (R ? R.length / 2 : 0.45) * k, hy = (R ? R.width / 2 : 0.45) * k;
    const layer = el("g", { class: "fm-spots" }, svg);
    const live = el("g", { class: "bot fm-live", style: "display:none" }, svg);
    el("rect", { x: -hx, y: -hy, width: 2 * hx, height: 2 * hy, rx: 0.04 * k, class: "body" }, live);
    el("path", { d: `M ${hx * 0.15} ${-hy * 0.55} L ${hx * 0.8} 0 L ${hx * 0.15} ${hy * 0.55}`, class: "nose" }, live);
    fb = { svg, sx, sy, k, hx, hy, layer, live };
  }

  // One robot outline at a spot, its arrow the way to face (none for a sweep: it turns), and its label.
  function spotShape(s, label, turn) {
    const { sx, sy, k, hx, hy, layer } = fb;
    const g = el("g", { class: "fm-spot" + (turn ? " turn" : ""), transform: `translate(${sx(s.x)} ${sy(s.y)}) rotate(${-(s.heading_deg || 0)})` }, layer);
    el("title", {}, g).textContent = `${label}: x ${U.length(s.x, 0)}, y ${U.length(s.y, 0)}` + (turn ? "" : `, facing ${Math.round(s.heading_deg)}°`)
      + (s.sees ? ` · sees tags ${s.sees.join(", ")}` : "");
    if (turn) el("circle", { r: Math.hypot(hx, hy), class: "fm-turn" }, g);
    el("rect", { x: -hx, y: -hy, width: 2 * hx, height: 2 * hy, rx: 0.06 * k, class: "fm-body" }, g);
    if (!turn) el("path", { d: `M ${-hx * 0.2} ${-hy * 0.45} L ${hx * 0.75} 0 L ${-hx * 0.2} ${hy * 0.45}`, class: "fm-nose" }, g);
    const t = el("text", { x: sx(s.x), y: sy(s.y), class: "fm-label", "text-anchor": "middle", "dominant-baseline": "central" }, layer);
    t.textContent = label;
  }

  function paint() {
    if (!root || !data) return;
    seasonPicker();
    const svg = $("#fm-svg", root), note = $("#fm-note", root);
    if (!data.ok || !data.tags || !data.plan) {
      svg.toggleAttribute("hidden", true);
      note.textContent = (data && data.error) || "No field loaded: load this season's AprilTag layout.";
      return;
    }
    svg.toggleAttribute("hidden", false);
    if (!fb) build();
    $$("[data-zone]", root).forEach(b => b.setAttribute("aria-pressed", String(b.dataset.zone === ((data.plan.zone || {}).name || ""))));
    const p = data.plan, S = STEPS.find(s => s.id === step) || STEPS[0];
    $$("[data-fm-step]", root).forEach(b => b.setAttribute("aria-pressed", String(b.dataset.fmStep === S.id)));
    fb.layer.innerHTML = "";
    const spots = S.spots(p);
    if (S.legs) spots.forEach(s => s.end && el("line", { x1: fb.sx(s.x), y1: fb.sy(s.y), x2: fb.sx(s.end[0]), y2: fb.sy(s.end[1]), class: "fm-route" }, fb.layer));
    if (S.route && spots.length > 1) {
      el("polyline", { points: spots.map(s => `${fb.sx(s.x).toFixed(1)},${fb.sy(s.y).toFixed(1)}`).join(" "), class: "fm-route" }, fb.layer);
    }
    spots.forEach(s => spotShape(s, S.id === "light" ? "L" : s.id, !!S.turn));
    const sees = new Set(spots.flatMap(s => s.sees || []));
    $$(".tag", svg).forEach(g => g.classList.toggle("fm-in-view", sees.has(Number(g.dataset.tag))));
    note.innerHTML = `${esc(data.label || "")}${data.surveyed ? ", tags as surveyed here" : ", official tags"}. `
      + (p.zone ? "Every spot is in your quarter; the survey there covers the tags it can see. " : "")
      + (S.id === "floor" && !spots.length ? "No room for the floor check's legs here: drive it where there is 10 ft clear. " : "")
      + (data.picture ? "Picture from PathPlanner (MIT license). " : "")
      + "The map knows the tags, not the field's other parts: if a spot is on something, move the robot just off it.";
    paintLive();
  }

  // The robot itself, when connected: where it is, and how far from the nearest spot of the job.
  function paintLive() {
    if (!fb || !data || !data.plan) return;
    const L = App.live, pose = (L && L.connected && L.live && L.live.pose) || [];
    const ok = pose.length >= 3 && pose.slice(0, 3).every(Number.isFinite);
    fb.live.style.display = ok ? "" : "none";
    const out = $("#fm-live", root);
    if (!ok) { out.textContent = "Connect the robot to see it on the map, and how far it is from each spot."; return; }
    fb.live.setAttribute("transform", `translate(${fb.sx(pose[0])} ${fb.sy(pose[1])}) rotate(${-pose[2]})`);
    const S = STEPS.find(s => s.id === step) || STEPS[0], spots = S.spots(data.plan);
    if (!spots.length) { out.textContent = ""; return; }
    const d = s => Math.hypot(s.x - pose[0], s.y - pose[1]);
    const near = spots.reduce((a, b) => (d(b) < d(a) ? b : a));
    const off = Math.abs(((pose[2] - (near.heading_deg || 0)) % 360 + 540) % 360 - 180);
    const name = S.id === "light" ? "L" : near.id;
    const there = d(near) <= 0.3 && (S.turn || off <= 15);
    out.innerHTML = there ? `<b class="good-ink">On ${esc(name)}.</b> The robot's own position, from its odometry and camera.`
      : `${esc(U.length(d(near), 0))} from ${esc(name)}${S.turn ? "" : `, facing ${Math.round(off)}° off its arrow`}. Its own position, from odometry and the camera: check it with a tape when it matters.`;
  }

  async function importSeason() {
    const f = $("#fm-file", root).files[0], pf = $("#fm-pic", root).files[0], msg = $("#fm-import-msg", root);
    if (!f) { msg.textContent = "Pick the season's AprilTag layout file first."; return; }
    const text = await f.text();
    let picture_b64 = null;
    if (pf) {
      if (pf.size > 15e6) { msg.textContent = "The picture is over 15 MB: use a smaller one."; return; }
      const buf = new Uint8Array(await pf.arrayBuffer());
      let s = "";
      for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
      picture_b64 = btoa(s);
    }
    msg.textContent = "Loading…";
    const r = await App.api("/api/fieldimport", { layout_text: text, file_name: f.name, year: $("#fm-year", root).value,
      game: $("#fm-game", root).value, picture_b64, picture_blue: $("#fm-blue", root).value });
    if (!r.ok) { msg.textContent = r.error || "Couldn't load it."; return; }
    msg.textContent = `Loaded ${r.label}: ${r.tags} tags${r.picture ? ", with its picture" : ", drawn plain (no picture)"}. The file has ${r.frame}. Every field page uses it now.`;
    setKey(r.key);
    await load();
  }

  App.on("live", () => { if (root && !root.classList.contains("job-off") && root.offsetParent) paintLive(); });
  // Opened (or the robot project changed): load the season's plan.
  function maybeLoad() {
    if (!mount() || root.classList.contains("job-off") || !root.offsetParent) return;
    if (loadedFor !== [(App.state || {}).project || null, key()].join("|")) load();
  }
  App.on("state", maybeLoad);
  App.on("tab", () => setTimeout(maybeLoad, 0));
  document.addEventListener("click", e => { if (e.target.closest("[data-rail-job], [data-go], [data-tab]")) setTimeout(maybeLoad, 0); });

  // The floor check's spot for "along" or "across" (its maneuver: 10 ft, or 5 ft where 10 doesn't fit).
  const floor = axis => ((data && data.plan && data.plan.floor) || []).find(f => f.axis === axis) || null;

  // The season's field drawn into an SVG, as Live draws it, for other pages (After the match's Compare
  // autos, decision 322): PathPlanner's picture when it is this field's size, else the field plain
  // with its walls and middle line; then the tags. ``f``: /api/field's answer (length, width,
  // picture, tags). Returns field meters to picture units: { sx, sy, k, w, h, pic }.
  function base(svg, f) {
    const len = f.length, wid = f.width, p = f.picture;
    const pic = p && Math.abs(p.w / p.ppm - 2 * p.margin - len) < 0.1 && Math.abs(p.h / p.ppm - 2 * p.margin - wid) < 0.1 ? p : null;
    const k = pic ? pic.ppm : 100, m = pic ? pic.margin : 0.3;
    const w = pic ? pic.w : (len + 2 * m) * k, h = pic ? pic.h : (wid + 2 * m) * k;
    const sx = x => (x + m) * k, sy = y => h - (y + m) * k;
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.innerHTML = "";
    el("rect", { x: sx(0), y: sy(wid), width: len * k, height: wid * k, class: "fld" }, svg);
    if (pic) el("image", { href: pic.src, x: 0, y: 0, width: w, height: h, preserveAspectRatio: "none", ...(pic.turned ? { transform: `rotate(180 ${w / 2} ${h / 2})` } : {}) }, svg);
    else {
      el("rect", { x: sx(0) - 0.12 * k, y: sy(wid), width: 0.1 * k, height: wid * k, class: "wall blue" }, svg);
      el("rect", { x: sx(len) + 0.02 * k, y: sy(wid), width: 0.1 * k, height: wid * k, class: "wall red" }, svg);
      el("line", { x1: sx(len / 2), y1: sy(0), x2: sx(len / 2), y2: sy(wid), class: "mid" }, svg);
    }
    for (const t of f.tags || []) {
      const g = el("g", { transform: `translate(${sx(t.x)} ${sy(t.y)}) rotate(${-t.yaw_deg})`, class: "tag" }, svg);
      el("rect", { x: -0.04 * k, y: -0.11 * k, width: 0.08 * k, height: 0.22 * k, class: "tag-face" }, g);
      el("line", { x1: 0.04 * k, y1: 0, x2: 0.3 * k, y2: 0, class: "tag-dir" }, g);
    }
    return { sx, sy, k, w, h, pic };
  }
  return { key, query, setKey, load, floor, base, el };
})();
