// Systems tab: the robot's mechanisms, grouped by subsystem, and the tuning of each one the code
// registers (TunableSystem). Each is set up in order: its physics (a ReCalc link, or the numbers
// typed in), its limits (a person moves it by hand to both ends), its top speed;
// then a closed-loop test that never moves faster than the physics and the team allow.
"use strict";

const Systems = (() => {
  const root = $("#tab-systems");
  // Decision 529: a line for its code, ready to copy, under what it is for.
  const codeLine = f => f.line ? `<pre class="diff">${esc(f.line)}</pre>` : "";
  // Decision 700: a finding that a Troubleshoot problem walks through, one check at a time.
  const walkLink = f => f.action && f.action.type === "troubleshoot"
    ? ` <button class="linkbtn" data-walk="${esc(f.action.symptom)}" data-tip="sys.walk" data-quiet>Walk through it in Troubleshoot</button>` : "";
  // A mechanism's test runs at half its planned speed until someone picks full: the first runs
  // on the real robot go slowly (the walkthrough's half-speed step).
  let data = null, pick = null, last = null, edits = {}, timer = null, speed = "half", view = "test", lastPiece = null;
  const FACTOR = { half: 0.5, full: 1 };
  const KIND = { FLYWHEEL: "flywheel", ROLLER: "roller", PIVOT: "pivot", ELEVATOR: "elevator" };
  const positional = s => s && (s.kind === "PIVOT" || s.kind === "ELEVATOR");
  const n4 = v => v == null || !Number.isFinite(+v) ? "–" : String(+(+v).toPrecision(4));
  // A mechanism's numbers come in its own units (s.units): meters and radians show in inches and
  // degrees ({label, k}: value * k), anything else as it is. A number typed here goes back as / k,
  // so the robot and slothtune.json keep the mechanism's own units.
  const unit = s => U.sys(s && s.units);
  const by = (v, k) => v == null || v === "" || !Number.isFinite(+v) ? v : +v * k;
  const shown = (v, k) => v == null || v === "" || !Number.isFinite(+v) ? "" : n4(+v * k);
  // The typed physics: kept in kg·m², kg and meters, typed in lb·in², lb and inches.
  const PH = { moi_kgm2: ["lb·in²", U.LB_PER_KG * U.IN_PER_M * U.IN_PER_M], load_kg: ["lb", U.LB_PER_KG],
    spool_diameter_m: ["in", U.IN_PER_M], arm_length_m: ["in", U.IN_PER_M] };
  const phIn = (typed, k) => shown(typed[k], PH[k][1]);
  // Each live gain's tip, by the name the robot registers it under.
  const GAIN_TIP = { kP: "kP", kI: "kI", kD: "kD", kS: "kS", kV: "kV", kA: "kA", kG: "kG", kCos: "kCos", iZone: "iZone",
    mmCruise: "mmCruise", mmAccel: "mmAccel", vComp: "vComp", velMs: "velMs", velDepth: "velDepth" };
  const gainTipOf = k => GAIN_TIP[k] || "other";
  // A SPARK setting with no textbook name gets plain words, its SPARK name under them (the robot
  // registers it by that name, and the tip and the code use it). kP, kV, kG and iZone are the lessons' names.
  const PLAIN = { mmCruise: "Cruise speed", mmAccel: "Max accel", vComp: "Fixed volts", velMs: "Speed window", velDepth: "Speed average" };
  const gainLabel = k => PLAIN[k] ? `${esc(PLAIN[k])}<span class="gk">${esc(k)}</span>` : esc(k);
  // What each textbook gain does, in a few plain words under its box, as Tune's gains say it (UX 154:
  // a bare kI or iZone told a first-year student nothing). The tip and lesson carry the units.
  const GAIN_HINT = { kP: "pulls to the target", kI: "fixes a miss that stays", kD: "brakes the swing", iZone: "kI only this close",
    kS: "volts to start moving", kV: "volts per speed", kA: "volts to speed up", kG: "volts to hold it up", kCos: "volts to hold it level" };
  const gainHint = k => GAIN_HINT[k] ? `<span class="unit">${GAIN_HINT[k]}</span>` : "";
  // The scale line in what a student measures (UX 154): one inch of an elevator's travel, one degree
  // of a pivot, one RPM of a wheel; ``per`` is that in the meters, radians or rad/s the code's scale
  // (unitsPerRadian) is kept in.
  const teamUnit = s => s.kind === "ELEVATOR" ? { word: "inch", many: "inches", per: 0.0254 }
    : positional(s) ? { word: "degree", many: "degrees", per: Math.PI / 180 } : { word: "RPM", many: "RPM", per: Math.PI / 30 };
  // Its code's units, said once: "1 meter" or "2 rotations", never "1 meters".
  const unitsOf = (n, units) => { const u = String(units || ""); return n === "1" && u.endsWith("s") ? u.slice(0, -1) : u; };
  // What kind of mechanism it is, in one line: the word opens its lesson and animated drawing.
  const KIND_LINE = {
    ELEVATOR: ["An", "elevator", "mech_elevator", " (continuous or cascade): it moves to heights, and kG holds it up against gravity."],
    PIVOT: ["An", "arm", "mech_arm", " on a pivot: it moves to angles, and kCos holds it up, hardest when it sticks out level."],
    FLYWHEEL: ["A", "flywheel", "mech_flywheel", ": it holds a speed, with no gravity to hold; its weight smooths each shot."],
    ROLLER: ["A", "roller", "mech_roller", " (an intake or feeder): it spins to grab, hold or spit out a piece."] };
  const kindLine = s => { const k = KIND_LINE[s.kind];
    return k ? `<p class="small sys-kind">${k[0]} <span class="term" tabindex="0" data-learn="${k[2]}">${k[1]}</span>${k[3]}</p>` : ""; };

  root.innerHTML = `
    <div class="sys">
      <div class="panel sys-bar">
        <div class="row sys-bar-row">
          <h2 data-tip="sys.title">Systems</h2>
          <p class="hint" id="sys-blurb">Each mechanism the robot code registers, tuned through its own control loop. Set it up top to bottom: physics, limits, top speed; then test it.</p>
          <div class="row"><span class="small mono" id="sys-now"></span>
            <button class="btn small" id="sys-walk" data-tip="sys.walk">First time on the real robot? Walk me through it</button></div></div>
        <div id="sys-faults"></div>
        <div id="sys-watch"></div>
      </div>
      <div class="sys-cols">
        <nav class="panel sys-groups" aria-labelledby="sys-groups-h"><h3 id="sys-groups-h" data-tip="sys.groups">Mechanisms</h3><div id="sys-pick" class="small"></div></nav>
        <div class="panel sys-setup" id="sys-setup"></div>
        <div class="panel sys-test" id="sys-test"></div>
      </div>
    </div>`;

  $("#sys-walk", root).onclick = () => { if (pick) Parts.open("system", pick); else App.toast("Pick a mechanism first."); };

  async function load() {
    // A mechanism planned here and not saved yet (decision 409) is the page's own: it stays through a reload.
    const mine = ((data && data.systems) || []).filter(s => s.local);
    data = await App.api("/api/systems");
    if (!data || data.ok === false) { $("#sys-pick", root).innerHTML = `<p class="hint">${esc((data || {}).error || "")}</p>`; return; }
    data.systems = data.systems || [];
    mine.forEach(s => { if (!data.systems.some(x => x.name === s.name)) data.systems.push(s); });
    const S = data.systems;
    if (!pick || !S.some(s => s.name === pick)) pick = S.length ? (pickOrder()[0] || S[0]).name : null;
    paintPick();
    paintSetup();
    paintTest();
    // Settings typed but not saved yet stay in force: work out their plan again.
    if (Object.keys(edits).length && current()) preview();
  }
  const current = () => ((data && data.systems) || []).find(s => s.name === pick);

  // ONE picker (UX 154): the mechanisms, listed under the subsystem each belongs to. A row of
  // mechanism buttons on the bar beside a list of every subsystem's motors as pills was two pickers
  // for one choice; the motors are now a plain line under their subsystem, and only a mechanism
  // the code registers is a button. One the subsystems don't name lists under "Other".
  function pickGroups() {
    const S = (data && data.systems) || [], named = new Set();
    const G = ((data && data.groups) || []).map(g => {
      const mine = g.systems.map(n => S.find(s => s.name === n)).filter(Boolean);
      mine.forEach(s => named.add(s.name));
      return { g, mine };
    });
    const rest = S.filter(s => !named.has(s.name));
    if (rest.length) G.push({ g: { name: "Other", from: [], aka: [], motors: [], sensors: [] }, mine: rest });
    return G;
  }
  const pickOrder = () => pickGroups().flatMap(x => x.mine);
  function paintPick() {
    const S = (data && data.systems) || [];
    // No mechanism: no walkthrough; the work area says why instead (paintNone).
    $("#sys-walk", root).hidden = !S.length;
    const mech = s => `<li><button class="sys-mech${s.name === pick ? " on" : ""}" data-sys="${esc(s.name)}" aria-pressed="${s.name === pick}" data-tip="sys.pick" data-quiet>
      ${esc(s.name)}${s.name.toLowerCase().includes(KIND[s.kind] || "~") ? "" : ` <span class="muted">${KIND[s.kind] || ""}</span>`}${s.planned && data.connected ? ` <span class="muted">planned</span>` : ""}${s.stale ? ` <span class="warn-ink">${s.stale === "missing" ? "no holding table saved" : "saved table out of date"}</span>` : ""}${flagCount(s.name)}</button></li>`;
    $("#sys-pick", root).innerHTML = pickGroups().map(({ g, mine }) => `<div class="sys-group">
        <b>${esc(g.name)}</b>${g.from.length ? ` <span class="muted">${g.from.join(" + ")}${(g.aka || []).length ? ` · the design file says ${g.aka.map(esc).join(", ")}` : ""}</span>` : ""}
        ${mine.length ? `<ul class="sys-mechs">${mine.map(mech).join("")}</ul>` : ""}
        ${g.motors.length || g.sensors.length ? `<p class="muted sys-parts">${g.motors.length ? `Motors: ${g.motors.map(esc).join(", ")}` : ""}${g.motors.length && g.sensors.length ? "; " : ""}${g.sensors.length ? `sensors: ${g.sensors.map(esc).join(", ")}` : ""}</p>` : ""}</div>`).join("")
      || `<p class="hint">No subsystems found in the code.</p>`;
    // Decision 409: an arm or lift that isn't built yet can be drawn, weighed and given limits.
    $("#sys-pick", root).insertAdjacentHTML("beforeend", `<details class="sys-plan"><summary>Plan a mechanism that isn't built yet</summary>
      <div class="row"><label data-tip="sys.plan-name">Its name <input class="in-9" id="sys-plan-name" placeholder="Arm"></label>
        <button class="btn small" id="sys-plan-add" data-tip="sys.plan-add">Plan it</button></div></details>`);
    $("#sys-plan-add", root).onclick = () => {
      const name = $("#sys-plan-name", root).value.trim();
      if (!name) { App.refuse($("#sys-plan-add", root), "Give it a name first: the one its code will use."); return; }
      if (!S.some(s => s.name === name)) {
        (data.systems = data.systems || []).push({ index: null, name, kind: "PIVOT", units: "deg", motors: [], gains: {}, settings: {}, planned: true, local: true, homed: true,
          plan: { ok: false, missing: ["its code"] }, physics: null, scale: 180 / Math.PI });
      }
      pick = name; edits = {}; last = null; view = "shape";
      MechShape.forget();
      paintPick(); paintSetup(); paintTest();
    };
    $$("#sys-pick [data-sys]", root).forEach(b => b.onclick = () => {
      if (pick === b.dataset.sys) return;
      pick = b.dataset.sys; edits = {}; last = null; speed = "half";
      // One that isn't in the code has nothing to test: its shape is what there is to see.
      if ((current() || {}).planned) view = "shape";
      paintPick(); paintSetup(); paintTest();
      const again = $(`#sys-pick [data-sys="${CSS.escape(pick)}"]`, root);
      if (again) again.focus();
    });
    paintWatch();
  }

  // The robot's own checks on a mechanism, every loop (stopped off its target, not reaching its set
  // speed, past its saved limits): a count on its button, and the picked one's flags with
  // Troubleshoot. Robot Health lists them with the swerve's. Rebuilt only when the flags themselves
  // change, so a click or keyboard focus isn't lost; the numbers in them update in place.
  let watch = [], watchKey = "";
  const watchOf = name => watch.filter(f => f.module === name);
  function flagCount(name) {
    const n = watchOf(name).length;
    return n ? ` <span class="bad-ink small" data-tip="sys.watch">${n} ${n === 1 ? "problem" : "problems"}</span>` : "";
  }
  function takeWatch(L) {
    watch = ((L && L.flags) || []).filter(f => f.source === "robot" && String(f.rule || "").startsWith("system_"));
    const key = JSON.stringify(watch.map(f => [f.rule, f.module]));
    if (key === watchKey) return false;
    watchKey = key;
    return true;
  }
  function paintWatch() {
    const box = $("#sys-watch", root);
    if (!box) return;
    box.innerHTML = watchOf(pick).map((f, k) => `<div class="flagrow">
        <span>${Learn.link(f.text, 2)} <span class="mono small" data-watch-detail="${k}"></span></span>
        <button class="btn small" data-sym="${esc(f.symptom)}" data-tip="live.trouble">Troubleshoot</button></div>`).join("");
    $$("#sys-watch [data-sym]", root).forEach(b => b.onclick = () => Trouble.open(b.dataset.sym));
    paintWatchDetail();
  }
  function paintWatchDetail() {
    watchOf(pick).forEach((f, k) => {
      const d = $(`[data-watch-detail="${k}"]`, root);
      if (d && d.textContent !== (f.detail || "")) d.textContent = f.detail || "";
    });
  }

  // The live line: where it is, or how fast, and its goal.
  function paintNow() {
    const s = current(), { label, k } = unit(s);
    $("#sys-now", root).textContent = !s ? "" : positional(s)
      ? `${s.name}: at ${n4(by(s.position, k))} ${label} · goal ${n4(by(s.goal, k))} · ${n4(by(s.velocity, k))} ${label}/s`
      : `${s.name}: ${n4(by(s.velocity, k))} ${label} · goal ${n4(by(s.goal, k))}`;
  }

  // The gains that apply to its kind: a wheel has no gravity, an elevator's is constant (kG), an
  // arm's follows its angle (kCos). One that doesn't apply shows only if someone set it.
  const OFF_KIND = { FLYWHEEL: ["kG", "kCos"], ROLLER: ["kG", "kCos"], ELEVATOR: ["kCos"], PIVOT: ["kG"] };
  function shownGains(s) {
    const off = OFF_KIND[s.kind] || [];
    return Object.entries(s.gains || {}).filter(([k, g]) => !off.includes(k) || +g.value !== 0);
  }

  // ---------------------------------------------------------------- setup
  // ---------------------------------------------------------------- the gear train (Stuart 12-14)
  // MAXPlanetary stages are exact 3:1, 4:1, 5:1 and 9:1 (revspecs.MAXPLANETARY), stacked up to three;
  // each ratio once, with the fewest stages that make it (revspecs.planetary_stacks does the same).
  function planetaryStacks() {
    const best = new Map(), S = [9, 5, 4, 3];
    for (let n = 1; n <= 3; n++) {
      const rec = (start, combo) => {
        if (combo.length === n) {
          const r = combo.reduce((a, b) => a * b, 1);
          if (!best.has(r)) best.set(r, combo.slice().sort((a, b) => a - b));
          return;
        }
        for (let i = start; i < S.length; i++) { combo.push(S[i]); rec(i, combo); combo.pop(); }
      };
      rec(0, []);
    }
    return [...best.entries()].sort((a, b) => a[0] - b[0]);
  }
  const STAGE_TYPES = [["gear", "Spur gears"], ["belt", "Belt and pulleys"], ["chain", "Chain and sprockets"]];
  const stageRatio = t => t.type === "planetary" ? (t.stages || []).reduce((a, b) => a * b, 1)
    : t.driver > 0 && t.driven > 0 ? t.driven / t.driver : null;
  function trainRatio(train) {
    let r = 1, any = false;
    for (const t of train || []) { const x = stageRatio(t); if (x) { r *= x; any = true; } }
    return any ? r : null;
  }
  function trainWords(train) {
    return (train || []).map(t => t.type === "planetary" ? `MAXPlanetary ${(t.stages || []).join(" × ")}`
      : `${(STAGE_TYPES.find(s => s[0] === t.type) || ["", "stage"])[1].toLowerCase()} ${t.driver || "?"}T to ${t.driven || "?"}T`).join(", then ");
  }
  function readTrain(box) {
    const out = [], pl = $('[data-tr="planetary"]', box);
    if (pl && pl.value) out.push({ type: "planetary", stages: pl.value.split("x").map(Number) });
    $$("[data-tr-type]", box).forEach(sel => {
      const i = sel.dataset.trType, num = q => { const v = +($(q, box) || {}).value; return v > 0 ? v : null; };
      out.push({ type: sel.value, driver: num(`[data-tr-in="${i}"]`), driven: num(`[data-tr-out="${i}"]`) });
    });
    return out;
  }
  function trainHtml(train) {
    const pl = train.find(t => t.type === "planetary"), plKey = pl ? (pl.stages || []).join("x") : "";
    const rest = train.filter(t => t.type !== "planetary"), total = trainRatio(train);
    return `<div class="row small sys-train" id="sys-train"><span class="muted" data-tip="sys.train">Gear train, motor first:</span>
      <label data-tip="sys.ph-stack">MAXPlanetary <select data-tr="planetary" data-tip="sys.ph-stack"><option value="">none</option>${planetaryStacks().map(([r, st]) =>
        `<option value="${st.join("x")}" ${st.join("x") === plKey ? "selected" : ""}>${st.length > 1 ? `${st.join(" × ")} = ` : ""}${r}:1</option>`).join("")}</select></label>
      ${rest.map((t, i) => `<span class="sys-stage">then <select data-tr-type="${i}" data-tip="sys.train-type" aria-label="Stage ${i + 2}">${STAGE_TYPES.map(([v, l]) => `<option value="${v}" ${t.type === v ? "selected" : ""}>${l}</option>`).join("")}</select>
        <input class="in-4" type="number" min="1" step="1" data-tr-in="${i}" data-tip="sys.train-teeth" aria-label="Teeth on the driving gear, pulley or sprocket" value="${t.driver ?? ""}">T to
        <input class="in-4" type="number" min="1" step="1" data-tr-out="${i}" data-tip="sys.train-teeth" aria-label="Teeth on the driven gear, pulley or sprocket" value="${t.driven ?? ""}">T
        <span class="mono">${stageRatio(t) ? `× ${n4(stageRatio(t))}` : ""}</span>
        <button class="btn small" data-tr-del="${i}" data-tip="sys.train-del" aria-label="Remove this stage">✕</button></span>`).join("")}
      <button class="btn small" id="sys-tr-add" data-tip="sys.train-add">+ A gear, belt or chain stage</button>
      ${total && train.length ? `<span>= <b class="mono">${n4(total)}:1</b></span>` : ""}</div>`;
  }

  function val(k) { const s = current(); return k in edits ? edits[k] : ((s && s.settings) || {})[k]; }

  // No mechanism to show: one block across the setup and test columns, not two empty boxes. Not
  // connected, it offers the ways to connect; connected, it says how the code registers one.
  function paintNone(box) {
    const html = data && data.connected
      ? `<div class="empty"><p><b>The robot code registers no mechanism yet.</b> Each mechanism shows here once the code registers it with
          <code>tune.system(...)</code>: its physics, its limits and top speed, then a test. docs/SWERVE_TUNING_GUIDE.md shows where that line goes.</p></div>`
      : Offline.html("Systems lists each mechanism the robot code registers (an arm, an elevator, a flywheel, a roller) and tunes it: its physics, its limits and top speed, then a test. The subsystems on the left come from the code, so they show without a robot.");
    if (box._h !== html) { box._h = html; box.innerHTML = html; }
  }

  function paintSetup() {
    const box = $("#sys-setup", root), s = current();
    root.querySelector(".sys-cols").classList.toggle("none", !s);
    if (!s) { paintNone(box); return; }
    box._h = null;
    const ph = (s.physics || {}), typed = val("physics") || {}, ff = s.feedforward || (s.plan && s.plan.feedforward) || null;
    const kindNow = (s.physics && s.physics.kind) || (KIND[s.kind] === "roller" ? "flywheel" : KIND[s.kind]);
    const { label, k } = unit(s), rate = positional(s) ? "/s" : "", tu = teamUnit(s);
    box.innerHTML = `${kindLine(s)}
      <h3 data-tip="sys.physics">1. Its physics</h3>
      ${starterRow(s)}
      <div class="row"><label class="small sys-link-l" for="sys-link"><b>ReCalc or AMBcalc link</b> (best)</label><input id="sys-link" data-tip="sys.link" placeholder="Its share link, with the motor, gear train and load: the numbers fill in below" value="${esc(val("link") || "")}" style="flex:1">
        <button class="btn" id="sys-read" data-tip="sys.read">Read it</button></div>
      <details ${typed.motor || typed.ratio || (typed.train || []).length ? "open" : ""}><summary class="small">Or type the numbers yourself: motor, gear train and load</summary>
        <div class="row small sys-typed">
          <label data-tip="sys.ph-motor">Motor <select data-ph="motor">${(data.motors || []).map(m => `<option ${typed.motor === m ? "selected" : ""}>${esc(m)}</option>`).join("")}</select></label>
          <label data-tip="sys.ph-count">How many <input class="in-4" data-ph="count" type="number" min="1" value="${esc(typed.count ?? 1)}"></label>
          <label data-tip="sys.ph-ratio">Ratio <input class="in-5" data-ph="ratio" type="number" step="any" value="${esc(typed.ratio ?? "")}" placeholder="50"></label>
          ${kindNow === "flywheel" ? `<label data-tip="sys.ph-moi">Inertia lb·in² <input class="in-6" data-ph="moi_kgm2" type="number" step="any" value="${phIn(typed, "moi_kgm2")}"></label>`
            : kindNow === "elevator" ? `<label data-tip="sys.ph-load">Load lb <input class="in-6" data-ph="load_kg" type="number" step="any" value="${phIn(typed, "load_kg")}"></label>
              <label data-tip="sys.ph-spool">Spool diameter in <input class="in-6" data-ph="spool_diameter_m" type="number" step="any" value="${phIn(typed, "spool_diameter_m")}"></label>`
            : `<label data-tip="sys.ph-arm">Arm length in <input class="in-6" data-ph="arm_length_m" type="number" step="any" value="${phIn(typed, "arm_length_m")}"></label>
              <label data-tip="sys.ph-armload">Load lb <input class="in-6" data-ph="load_kg" type="number" step="any" value="${phIn(typed, "load_kg")}"></label>`}
        </div>
        ${trainHtml(typed.train || [])}</details>
      <p class="small">${s.physics_error ? `<span class="bad-ink">${esc(s.physics_error)}</span>` : !s.physics ? `<span class="muted">No physics yet.</span>`
        : `${esc(ph.count || 1)} × ${esc(ph.motor)} through ${n4(ph.ratio)}:1${(ph.train || []).length ? ` (${esc(trainWords(ph.train))})` : ""}. Free speed ${n4(ff && ff.free_speed * (s.scale || 1) * k)} ${esc(label)}${rate}${ff ? ` · kV ${n4(ff.kV)} V per ${s.kind === "ELEVATOR" ? "m/s" : "rad/s"} · kA ${n4(ff.kA)} V per ${s.kind === "ELEVATOR" ? "m/s²" : "rad/s²"}${ff.kG ? ` · kG ${n4(ff.kG)} V` : ""} <span class="muted">(kV and kA per ${s.kind === "ELEVATOR" ? "meter" : "radian"}: the code's feedforward units.)</span>` : ""}${ph.calculator ? ` <span class="muted">From ${esc(ph.calculator)}.</span>` : ""}${(ph.notes || []).length ? ` <span class="warn-ink">${ph.notes.map(esc).join(" ")}</span>` : ""}`}</p>
      <label class="row small" data-tip="sys.scale">In the code's units: one ${tu.word} of it is <input class="in-6" id="sys-scale" type="number" step="any" value="${n4(+s.scale * tu.per)}"> ${esc(unitsOf(n4(+s.scale * tu.per), s.units))}${label !== s.units ? ` <span class="muted">(the robot code counts ${esc(s.units)}; this page shows ${tu.many})</span>` : ""}</label>
      ${positional(s) ? `<h3 data-tip="sys.limits">2. Its limits</h3>
        <div class="row small"><span style="flex:1">${Number.isFinite(s.min) && Number.isFinite(s.max) ? `${s.homed === false ? `<span class="warn-ink" data-tip="sys.homed">Not homed this boot:</span> ` : ""}${n4(s.min * k)} to ${n4(s.max * k)} ${esc(label)}${s.limits_from ? ` <span class="muted">(${esc(s.limits_from)})</span>` : ""}` : `<span class="warn-ink">Not set: nothing moves it until a person has moved it by hand to both ends.</span>`}</span>
          ${s.homed === false && Number.isFinite(s.min) ? `<button class="btn small primary" id="sys-home" data-tip="sys.home-run">Home it…</button>` : ""}
          <button class="btn small" id="sys-limits" data-tip="sys.limits-run" ${s.planned ? "disabled" : ""}>Set limits by hand…</button></div>` : ""}
      <h3 data-tip="sys.top">${positional(s) ? "3" : "2"}. Its top speed</h3>
      <div class="row small"><label data-tip="sys.vmax">Team's maximum <input class="in-6" id="sys-vmax" type="number" step="any" value="${shown(val("maxVelocity"), k)}"> ${esc(label)}${rate}</label>
        <label data-tip="sys.amax">Max acceleration <input class="in-6" id="sys-amax" type="number" step="any" value="${shown(val("maxAccel"), k)}"> ${esc(label)}/s${positional(s) ? "²" : ""}</label>
        <button class="btn small ${Object.keys(edits).length ? "primary" : ""}" id="sys-save" data-tip="sys.save">Save settings…</button></div>
      ${Object.keys(s.gains || {}).length ? `<div class="row spread"><h3 data-tip="sys.gains">Its gains, live</h3>
          <span class="row small"><span class="muted">In the ${Learn.term("rev_units", "SPARK's units")}. Live only: Auto-tune's Save gains (slothtune.json) or the code keeps a value.</span>
          ${physicsGains(s) ? `<button class="btn small" id="sys-reset" data-needs-library data-tip="sys.reset">Start over from the physics…</button>` : ""}
          <button class="btn small" id="sys-apply" data-needs-library data-tip="sys.apply" data-key-apply aria-keyshortcuts="Control+Shift+Enter">Apply live</button></span></div>
        <div class="gains sys-gains">${shownGains(s).map(([k, g]) => `<label class="gain" data-tip="sys.gain.${gainTipOf(k)}">${gainLabel(k)}<input type="number" step="any" data-g="${esc(k)}" value="${n4(g.value)}">${gainHint(k)}</label>`).join("")}</div>` : ""}`;
    const ap = $("#sys-apply", box);
    if (ap) ap.onclick = async () => {
      const v = {};
      $$("[data-g]", box).forEach(i => { if (i.value !== "" && +i.value !== +((s.gains[i.dataset.g] || {}).value)) v[`${s.name}/${i.dataset.g}`] = +i.value; });
      if (!Object.keys(v).length) { App.refuse(ap, "Nothing changed: type a new gain first."); return; }
      const r = await App.api("/api/systems/gains", { values: v });  // needs-library: #sys-apply
      // A refusal beside Apply live until the next action (decision 160); a change made is news.
      if (r.ok) App.toast(r.status || "Applied.", 6000); else if (r.code !== "READ_ONLY") App.refuse(ap, r.error || r.status || "The robot refused the change.");
      load();
    };
    const rs = $("#sys-reset", box);
    if (rs) rs.onclick = () => resetToPhysics(s);
    const st = $("#sys-starter", box);
    // Decision 300: the physics the code and design file give, as if typed in; Save keeps them.
    if (st) st.onclick = () => { edits.physics = Object.assign({}, s.starter.physics); edits.link = ""; preview(); };
    $("#sys-link", box).onchange = e => { edits.link = e.target.value.trim(); };
    $("#sys-read", box).onclick = () => { edits.link = $("#sys-link", box).value.trim(); delete edits.physics; preview(); };
    // Stuart 12-14: the gear train, motor first: a MAXPlanetary stack, then any spur gears, belts and
    // pulleys, or chains and sprockets. Their product fills the ratio; typing a ratio clears the train.
    // A stage with one tooth count typed isn't drawn again (that would wipe the box being typed in):
    // the page redraws once every stage has both.
    const setTrain = (train, typing) => {
      const p = Object.assign({ kind: kindNow }, val("physics") || {}), r = trainRatio(train);
      p.train = train;
      if (r) p.ratio = +r.toPrecision(6);
      delete p.notes;
      delete p.calculator;
      edits.physics = p;
      edits.link = "";
      if (!typing || train.every(t => t.type === "planetary" || (t.driver > 0 && t.driven > 0))) preview();
    };
    const trainBox = $("#sys-train", box);
    if (trainBox) {
      trainBox.onchange = e => {
        if (e.target.closest("[data-tr], [data-tr-type]")) setTrain(readTrain(box));
        else if (e.target.closest("[data-tr-in], [data-tr-out]")) setTrain(readTrain(box), true);
      };
      trainBox.onclick = e => {
        const del = e.target.closest("[data-tr-del]");
        if (del) {
          const t = readTrain(box), rest = t.filter(x => x.type !== "planetary");
          rest.splice(+del.dataset.trDel, 1);
          setTrain(t.filter(x => x.type === "planetary").concat(rest));
        } else if (e.target.closest("#sys-tr-add")) {
          setTrain(readTrain(box).concat([{ type: "chain", driver: null, driven: null }]));
        }
      };
    }
    $$("[data-ph]", box).forEach(i => i.onchange = () => {
      const p = Object.assign({ kind: kindNow }, val("physics") || {});
      p[i.dataset.ph] = i.tagName === "SELECT" ? i.value : +i.value / ((PH[i.dataset.ph] || [])[1] || 1);
      if (i.dataset.ph === "ratio") delete p.train;
      // Typed by hand: what the code or a calculator said about it no longer applies.
      delete p.notes;
      delete p.calculator;
      edits.physics = p;
      edits.link = "";
      preview();
    });
    // Typed per inch, degree or RPM; kept as the code's number per meter or radian (unitsPerRadian).
    $("#sys-scale", box).onchange = e => { edits.unitsPerRadian = +e.target.value / tu.per; preview(); };
    $("#sys-vmax", box).onchange = e => { edits.maxVelocity = e.target.value === "" ? null : +e.target.value / k; preview(); };
    $("#sys-amax", box).onchange = e => { edits.maxAccel = e.target.value === "" ? null : +e.target.value / k; };
    $("#sys-save", box).onclick = save;
    // Every setting's change bubbles here after its own handler: Save turns primary once there is something to save.
    box.onchange = () => { const b = $("#sys-save", box); if (b) b.classList.toggle("primary", Object.keys(edits).length > 0); };
    const lim = $("#sys-limits", box);
    if (lim) lim.onclick = setLimits;
    const home = $("#sys-home", box);
    if (home) home.onclick = homeIt;
  }

  // Stuart 12-12: "cad numbers and reclc/ambcalc numbers should be used as a starting or reset point
  // it should still be tuned to the actual numbers with the actual physical robot". The physics (a
  // calculator link, typed numbers, the CAD's weights) give the feedforward the tuning starts from;
  // this puts the live feedforward back there - kV, kA, gravity (kCos for a pivot that has it), kS 0 -
  // and leaves kP, kI and kD for the tuning. Live only, like Apply live: Save gains keeps it.
  function physicsGains(s) {
    const ff = s.feedforward, k = +s.scale, g = s.gains || {};
    if (!ff || !(k > 0)) return null;
    const out = {};
    if ("kV" in g && ff.kV) out.kV = ff.kV / k;
    if ("kA" in g && ff.kA) out.kA = ff.kA / k;
    if (positional(s) && ff.kG != null) {
      const grav = s.kind === "PIVOT" && "kCos" in g ? "kCos" : "kG" in g ? "kG" : null;
      if (grav) out[grav] = ff.kG;
    }
    if ("kS" in g) out.kS = 0;
    return Object.keys(out).length ? out : null;
  }

  function resetToPhysics(s) {
    const want = physicsGains(s);
    if (!want) return;
    const ph = s.physics || {};
    const rows = Object.entries(want).map(([key, v]) => `<tr><td>${gainLabel(key)}</td><td class="num mono">${n4((s.gains[key] || {}).value)}</td>
      <td class="num mono">${n4(v)}</td></tr>`).join("");
    App.modal(`<h2>Start ${esc(s.name)} over from its physics?</h2>
      <p class="small">Its feedforward goes back to what its physics say${ph.calculator ? ` (from ${esc(ph.calculator)})` : ""}: the starting point.
        kP, kI and kD stay as they are. Then tune it on the robot again: Auto-tune finds what the real mechanism needs.</p>
      <table class="t small fit-w"><thead><tr><th>Gain</th><th class="num">Now</th><th class="num">From the physics</th></tr></thead><tbody>${rows}</tbody></table>
      <p class="small muted">Live only, like Apply live: Auto-tune's Save gains, or the code, keeps a value.</p>
      <div class="row"><button class="btn primary" id="sr-go">Start over</button><button class="btn" id="sr-no">Cancel</button></div>`, m => {
      $("#sr-no", m).onclick = () => App.closeModal();
      $("#sr-go", m).onclick = async () => {
        App.closeModal();
        const v = {};
        Object.entries(want).forEach(([key, x]) => { v[`${s.name}/${key}`] = +x; });
        const r = await App.api("/api/systems/gains", { values: v });  // needs-library: #sys-reset
        if (r.ok) App.toast(r.status || "Back to the physics.", 6000); else if (r.code !== "READ_ONLY") App.toast(r.error || r.status || "The robot refused the change.", 6000);
        load();
      };
    });
  }

  // Decision 300: a mechanism with no physics yet can start from what its code and design file
  // say (its motors, their motor, its gear ratio): enough for a gentle first test, the pit test's too.
  function starterRow(s) {
    const st = s.starter;
    if (!st || s.physics || edits.physics || edits.link) return "";
    const from = (st.from || []).length ? `From the code: ${st.from.map(esc).join(", ")}.` : "";
    return st.ok
      ? `<div class="row small sys-starter"><span style="flex:1">${from} Enough for a gentle first test.</span>
          <button class="btn small primary" id="sys-starter" data-tip="sys.starter">Start from the robot's code</button></div>`
      : `<p class="small muted sys-starter">${from} To start from the code it still needs ${(st.missing || []).map(esc).join("; ")}.</p>`;
  }

  // What the edited settings give, before saving: the physics and the safe test.
  async function preview() {
    const s = current();
    const r = await App.api("/api/systems/physics", { name: s.name, kind: s.kind, units: s.units, settings: Object.assign({}, s.settings, edits) });
    if (!r.ok) { App.toast(r.error, 6000); return; }
    Object.assign(s, { physics: r.physics, physics_error: null, plan: r.plan, scale: r.scale, feedforward: r.feedforward,
      settings: Object.assign({}, s.settings, edits) });
    paintSetup();
    paintTest();
  }

  async function save() {
    const s = current(), set = Object.assign({}, s.settings, edits), e = [];
    const put = (k, v) => { if (v !== undefined && v !== null && v !== "") e.push({ file: "slothtune.json", path: ["systems", s.name, k], value: v }); };
    put("link", set.link);
    put("physics", set.link ? undefined : set.physics);
    put("unitsPerRadian", edits.unitsPerRadian);
    put("maxVelocity", set.maxVelocity);
    put("maxAccel", set.maxAccel);
    if (positional(s) && Number.isFinite(s.min) && Number.isFinite(s.max)) { put("min", s.min); put("max", s.max); }
    if (!e.length) { App.toast("Nothing to save yet."); return; }
    // Its physics and travel are what its saved holding and limits tables were made from (decision 409).
    if (await App.previewAndSave({ kind: "edits", edits: e.concat(await MechShape.follow(e)) }, `${s.name}: its settings`)) { edits = {}; load(); }
  }

  // ---------------------------------------------------------------- homing
  // Its encoder starts wherever it was when the robot was turned on, so saved limits may sit in the
  // wrong place this boot. Held at one end, its reading moves them back; nothing moves it until then.
  function homeIt() {
    const s = current(), { label, k } = unit(s);
    App.modal(`<h2>${esc(s.name)}: home it</h2>
      <p class="small">Its encoder starts wherever it was when the robot was turned on, so its saved limits may be in the wrong place this boot. Homing puts them back; until then no test moves it.</p>
      <ol class="small"><li><b>Disable the robot.</b></li>
        <li>Move it by hand all the way to one end, against its hard stop, and hold it still. The lower end is the way its reading goes down.</li>
        <li>Press the end it is at.</li></ol>
      <p class="mono" id="sh-live">Reads ${n4(s.position * k)} ${esc(label)}</p>
      <div class="row"><button class="btn primary" id="sh-lo" data-needs-library>At its lower end</button><button class="btn primary" id="sh-hi" data-needs-library>At its upper end</button><button class="btn" id="sh-x">Cancel</button></div>
      <div id="sh-out" class="small"></div>`, m => {
      const poll = setInterval(async () => {
        const r = await App.api("/api/systems");
        const now = ((r && r.systems) || []).find(x => x.name === s.name);
        if (now && $("#sh-live", m)) $("#sh-live", m).textContent = `Reads ${n4(now.position * k)} ${label}`;
      }, 500);
      const done = () => { clearInterval(poll); $("#sh-x", m).textContent = "Close"; };
      $("#sh-x", m).onclick = () => { clearInterval(poll); App.closeModal(); };
      const go = async end => {
        $("#sh-lo", m).disabled = $("#sh-hi", m).disabled = true;
        try {
          const doc = await App.runTest("system_home", "ALL", { system: s.index, end });  // needs-library: #sh-lo, #sh-hi
          const rep = doc.report || {};
          $("#sh-out", m).innerHTML = `<p><b>${esc(rep.summary || "")}</b></p>${(rep.findings || []).map(f => `<div class="${f.level === "error" ? "bad-ink" : f.level === "warn" ? "warn-ink" : ""}">${esc(f.title)}: ${esc(f.why)}</div>`).join("")}`;
          load();
        } catch (e) { $("#sh-out", m).innerHTML = `<p class="bad-ink">${esc(e.message)}</p>`; }
        finally { done(); $("#sh-lo", m).disabled = $("#sh-hi", m).disabled = false; }
      };
      $("#sh-lo", m).onclick = () => go(0);
      $("#sh-hi", m).onclick = () => go(1);
    });
  }

  // ---------------------------------------------------------------- limits, by hand
  function setLimits() {
    const s = current();
    App.modal(`<h2>${esc(s.name)}: its limits, by hand</h2>
      <ol class="small"><li><b>Disable the robot.</b> Its motors will coast while you move it.</li>
        <li>Move it slowly all the way one way, to its hard stop, and all the way the other.</li>
        <li>Press <b>Done</b>. The lowest and highest it read become its limits; nothing tests it beyond them.</li></ol>
      <p class="mono" id="sl-live">Waiting for the robot…</p>
      <div class="row"><button class="btn primary" id="sl-go" data-needs-library>Start</button><button class="btn" id="sl-done" disabled>Done</button><button class="btn" id="sl-x">Cancel</button></div>
      <div id="sl-out" class="small"></div>`, m => {
      let poll = null;
      $("#sl-x", m).onclick = () => { App.api("/api/stop", {}); clearInterval(poll); App.closeModal(); };
      $("#sl-done", m).onclick = () => App.api("/api/stop", {});
      $("#sl-go", m).onclick = async () => {
        $("#sl-go", m).disabled = true;
        $("#sl-done", m).disabled = false;
        poll = setInterval(() => {
          const msg = ((App.live || {}).status || {}).message || (App.state.status || {}).message || "";
          if (msg) $("#sl-live", m).textContent = msg;
        }, 200);
        try {
          const doc = await App.runTest("system_limits", "ALL", { system: s.index, duration_s: 180 });  // needs-library: #sl-go
          const rep = doc.report || {};
          $("#sl-out", m).innerHTML = `<p><b>${esc(rep.summary || "")}</b></p>${(rep.findings || []).map(f => `<div class="${f.level === "error" ? "bad-ink" : ""}">${esc(f.title)}: ${esc(f.why)}</div>`).join("")}`;
          load();
        } catch (e) { $("#sl-out", m).innerHTML = `<p class="bad-ink">${esc(e.message)}</p>`; }
        finally { clearInterval(poll); $("#sl-done", m).disabled = true; $("#sl-x", m).textContent = "Close"; }
      };
    });
  }

  // ---------------------------------------------------------------- the test
  // The test panel: the closed-loop test, or game pieces sensed by current and held by a limit.
  // Decisions 409, 410, 413: a pivot or elevator also has its shape (shape.js): drawn from the side,
  // the volts that hold it, and the limits its keep-out zones allow.
  const viewNow = () => (view === "shape" || view === "response") && !positional(current()) ? "test" : view;
  const viewSeg = () => `<div class="seg" id="sys-view" role="group" aria-label="Show">${[["test", "Test it"], ["pieces", "Game pieces"]]
    .concat(positional(current()) ? [["shape", "Shape and limits"], ["response", "Response"]] : []).map(([k, l]) =>
    `<button data-view="${k}" class="${viewNow() === k ? "on" : ""}" aria-pressed="${viewNow() === k}" data-tip="sys.view-${k}">${l}</button>`).join("")}</div>`;
  function wireView(box) {
    $$("#sys-view [data-view]", box).forEach(b => b.onclick = () => { view = b.dataset.view; paintTest(); });
  }

  // Decision 412 (optional): the mechanism's newest step test read against its moving goal, or with
  // none yet, what the gains worked out from its measured model do. Gains it works out for a wanted
  // answer go into the gains box on the left; Apply live there sends them.
  let respKind = "step";
  function paintResponse(box, s) {
    const seg = () => `${viewSeg()}
      <div class="row spread"><h3 data-tip="sys.response">Its response</h3>
        <div class="seg" id="sys-resp-kind" role="group" aria-label="Read">${[["step", "Its last step test"], ["model", "Its measured model"]].map(([k, l]) =>
          `<button data-kind="${k}" class="${respKind === k ? "on" : ""}" aria-pressed="${respKind === k}" data-tip="sys.response-${k}">${l}</button>`).join("")}</div></div>`;
    const q = last && last._file && respKind === "step" ? { file: last._file } : { system: s.name, kind: respKind };
    Response.paint(box, q, { head: seg, unit: unit(s),
      none: respKind === "step" ? `No step test of ${s.name} is saved yet: run one from Test it, then look here.`
        : `${s.name} has not been measured yet: Auto-tune, measure then compute, measures it.`,
      wire: el => {
        wireView(el);
        $$("#sys-resp-kind [data-kind]", el).forEach(b => b.onclick = () => { respKind = b.dataset.kind; paintTest(); });
      },
      use: values => {
        // Into the gains box as typed, for Apply live to send: never sent from here.
        let put = 0;
        Object.entries(values || {}).forEach(([k, v]) => {
          const inp = $(`#sys-setup [data-g="${CSS.escape(k.split("/").pop())}"]`, root);
          if (inp) { inp.value = String(+(+v).toPrecision(6)); put++; }
        });
        App.toast(put ? "In the gains box on the left. Apply live sends them; then run the step test again." : `${s.name}'s gains aren't shown to set: connect to the robot first.`, 7000);
      } });
  }

  function paintTest() {
    const box = $("#sys-test", root), s = current();
    if (!s) { box.innerHTML = ""; return; }
    if (view === "pieces") { paintPieces(box, s); return; }
    if (viewNow() === "shape") {
      MechShape.paint(box, s, data, { head: viewSeg, wire: wireView, reload: load, setup: paintSetup, settings: () => Object.assign({}, s.settings, edits) });
      return;
    }
    if (viewNow() === "response") { paintResponse(box, s); return; }
    const p = scaled(s), env = App.env(), { label, k } = unit(s), u = esc(label);
    const where = ["BLOCKS", "FIELD", "SIM"].includes(env);
    // What keeps Run off, said beside it when Ctrl+Enter presses it anyway (decision 160).
    const off = s.planned ? (data.connected ? `The robot's code doesn't register ${s.name} yet: it can be tested once it does.` : "Connect to the robot or the simulator first.")
      : !App.connected() ? "Connect to the robot or the simulator first." : !where ? "Say where the robot is first: On blocks or On the floor (the Where chip at the top)."
      : !p.ok ? `Before it can be tested: ${(p.missing || ["its settings"]).join("; ")}.` : "";
    box.innerHTML = `
      ${viewSeg()}
      <div class="row spread"><h3 data-tip="sys.test">${positional(s) ? "4" : "3"}. Test it</h3>
        <div class="row"><div class="seg" id="sys-speed" role="group" aria-label="Test speed">${["half", "full"].map(k =>
          `<button data-speed="${k}" class="${speed === k ? "on" : ""}" aria-pressed="${speed === k}" data-tip="sys.speed-${k}">${k === "half" ? "Half speed" : "Full speed"}</button>`).join("")}</div>
        <button class="btn" id="sys-autotune" data-tip="sys.autotune" data-test-lock ${p.ok && Object.keys(s.gains || {}).length ? "" : "disabled"}>Auto-tune…</button>
        <button class="btn moves" id="sys-run" data-needs-library data-tip="sys.run" data-key-run aria-keyshortcuts="Control+Enter" data-off-why="${esc(off)}" ${off ? "disabled" : ""}>${runLabel(s)}</button></div></div>
      ${p.ok ? "" : `<p class="small warn-ink sys-off">Before it can be tested: ${(p.missing || ["its settings"]).map(esc).join("; ")}.</p>`}
      <div id="sys-at" class="small" hidden></div>
      <p class="small sys-live-note" id="sys-live-note" data-tip="sys.live"></p>
      <div class="plotwrap"><canvas class="plot short" id="sys-plot" role="img" aria-label="The setpoint and where the mechanism is"></canvas></div>
      <div class="plotwrap"><canvas class="plot sys-err" id="sys-err" role="img" aria-label="The error: the setpoint less where the mechanism is"></canvas></div>
      <div id="sys-at-more" class="small" hidden></div>
      <div id="sys-report" class="small"></div>
      ${p.ok ? `<p class="small">${positional(s) ? `Moves between ${n4(by(p.a, k))} and ${n4(by(p.b, k))} ${u}` : `Spins up to ${n4(by(p.a, k))}, then ${n4(by(p.b, k))} ${u}, then down`},
          no faster than <b>${n4(by(p.vmax, k))}</b> ${u}${positional(s) ? "/s" : ""}${speed === "half" ? " (half its planned speed)" : ""}, changing at most ${n4(by(p.amax, k))}${u ? ` ${u}/s${positional(s) ? "²" : ""}` : ` per second${positional(s) ? " per second" : ""}`}.
          <span class="muted">${(p.why || []).map(esc).join("; ")}.</span></p>
        <p class="small muted">Robot enabled ${where ? "" : "<b class=\"warn-ink\">(set On blocks or On the floor first)</b> "}and the deadman held; someone watching it, hands clear. It stops at once if it leaves its limits or goes too fast.</p>`
        : ""}`;
    $("#sys-run", box).onclick = run;
    $("#sys-autotune", box).onclick = () => openAutoTune(s, p);
    if (tuneState && tuneState.system === s.name) paintTune(tuneState);
    wireView(box);
    $$("#sys-speed [data-speed]", box).forEach(b => b.onclick = () => { speed = b.dataset.speed; paintTest(); });
    if (!drawLive()) drawRun();
  }

  // The plan at the chosen speed: a flywheel's goals are speeds too, a pivot's stay where they are.
  function scaled(s) {
    const p = s.plan || {}, f = FACTOR[speed];
    if (!p.ok || f === 1) return p;
    return Object.assign({}, p, { vmax: p.vmax * f, amax: p.amax * f }, positional(s) ? {} : { a: p.a * f, b: p.b * f });
  }

  // Decision 160: one Run, the same as Tune's: "Run again" once a run of this mechanism shows.
  function runLabel(s) { return `${last ? "Run again" : "Run"}: moves ${esc(s.name)}`; }
  // Run keeps the keyboard focus while the test runs (App.whileRunning), the motor waits its second
  // (App.runTest), and a refusal is said beside Run until the next action.
  async function run() {
    const s = current(), p = scaled(s), b = $("#sys-run", root);
    await App.whileRunning(b, async () => {
      try {
        last = await App.runTest("system_step", "ALL", { system: s.index, a: p.a, b: p.b, vmax: p.vmax, amax: p.amax, hold_s: 1, moves: 2 });  // needs-library: #sys-run
      } catch (e) { App.refuse($("#sys-run", root) || b, e.message); }
    }, "#sys-test h3");
    const again = $("#sys-run", root);
    if (again && current() === s && again.innerHTML !== runLabel(s)) again.innerHTML = runLabel(s);
    drawRun();
  }

  // ---------------------------------------------------------------- live graphs
  // While a test of this mechanism runs (a Run, the measuring run, an auto-tune check), the robot
  // sends its newest 0.6 s of rows about ten times a second (SlothTune.publishLive). They are
  // stitched together here, so the graphs grow as it moves: the target and where it is, and below,
  // the error between them (WPILib's error: the target less the measurement). The measuring run has
  // no target: below it, the volts it asks for and the volts the SPARK applies.
  let liveRun = null;
  // Said against the graph above, so it is right whichever way the move goes (WPILib's error:
  // setpoint - measurement).
  const errLine = s => positional(s)
    ? `<span class="term" tabindex="0" data-learn="error">Error</span> = setpoint - where it is: above zero, it is below the setpoint; below zero, above it.`
    : `<span class="term" tabindex="0" data-learn="error">Error</span> = setpoint - its speed: above zero, it is slower than the setpoint; below zero, faster.`;
  // The error axis is symmetric and never tighter than the band the report calls settled (2% of
  // the move, 3% of a speed), so a good run looks small and a bad one big.
  const errRange = (err, s, k) => {
    const p = scaled(s) || {};
    const band = (positional(s) ? 0.02 * Math.abs(p.b - p.a) : 0.03 * Math.max(Math.abs(p.a), Math.abs(p.b))) * k || 1e-6;
    const peak = err.reduce((m, v) => (v == null || !isFinite(v) ? m : Math.max(m, Math.abs(v))), band);
    return [-peak, peak];
  };
  const errSeries = (x, err) => [{ x: [x[0], x[1]], y: [0, 0], color: "--muted", width: 1 }, { x: err.t, y: err.y, color: "--ink", width: 1.6, name: "error" }];
  const STAGE_WORD = ["finding the volts that hold it", "holding still", "a slow sweep", "a quick step", "done"];

  function takeLive(L) {
    const t = L && L.test, tl = L && L.test_live;
    if (!t || !t.running || !tl || !(tl.names || []).length || !/^system_(step|id)$/.test(t.test || "")) return false;
    const ti = tl.names.indexOf("t");
    if (ti < 0) return false;
    // Until the robot itself is running this test, the topic still holds the last run's rows: the
    // last run is not shown as this one (decision 157), so only this run's own rows count.
    const robot = L.status || {};
    if (robot.state !== "RUNNING" || robot.test !== t.test) return !!liveRun && liveRun.seq === t.seq && t.seq != null;
    const key = `${t.test}:${(t.args || {}).system}`;
    const fresh = !liveRun || liveRun.key !== key || liveRun.seq !== t.seq || liveRun.names.join() !== tl.names.join();
    const newest = (tl.rows || []).length ? tl.rows[tl.rows.length - 1][ti] : null;
    const lastT = liveRun && liveRun.rows.length ? liveRun.rows[liveRun.rows.length - 1][ti] : -Infinity;
    // A new run's clock starts again at zero: a fresh graph.
    if (fresh || (newest != null && newest < lastT - 0.5)) {
      liveRun = { key, seq: t.seq, test: t.test, system: (t.args || {}).system, names: tl.names, rows: [] };
    }
    const after = liveRun.rows.length ? liveRun.rows[liveRun.rows.length - 1][ti] : -Infinity;
    for (const r of tl.rows || []) if (r[ti] > after + 1e-9) liveRun.rows.push(r);
    return true;
  }

  // The mechanism a run moves: the one showing, or (an auto-tune's, another screen's) its own.
  const sysAt = i => ((data && data.systems) || []).find(x => +x.index === +i);
  // The test bar names the mechanism a run moves (decision 160): "System test · Elevator".
  App.systemName = i => (sysAt(i) || {}).name || "";
  // Decision 328 (Stuart 12-18): Systems' graph gets the "on target" strip, by the band its report
  // judges settling with (systems.py step report): within 2% of the move for a position, 3% of the
  // speed for a speed, from each new goal. A leg with no size has no band: off.
  function onTargetStrip(s, t, goal, actual) {
    if (!t.length || !goal.some(v => v != null)) return [];
    const pos = positional(s), on = new Array(t.length).fill(false);
    let g = null, band = 0;
    for (let i = 0; i < t.length; i++) {
      const gi = goal[i];
      if (gi != null && gi !== g) {
        const step = g == null ? (actual[i] == null ? 0 : gi - actual[i]) : gi - g;
        band = pos ? 0.02 * Math.abs(step) : 0.03 * Math.abs(gi || step);
        g = gi;
      }
      on[i] = g != null && band > 0 && actual[i] != null && Math.abs(actual[i] - g) <= band;
    }
    return [{ x: t, on, label: "on target", learn: "settling_time",
      text: `Green while ${s.name} is within ${pos ? "2% of the move" : "3% of the speed"} of its goal: the band the report judges settling by.` }];
  }

  function drawLive() {
    const cv = $("#sys-plot", root), ev = $("#sys-err", root), note = $("#sys-live-note", root);
    const s = liveRun && sysAt(liveRun.system);
    if (!cv || !ev || !s || !liveRun || !liveRun.rows.length) return false;
    // Done, another mechanism's run gives the graphs back to this one's own last run.
    const mine = current() && +current().index === +s.index;
    if (!mine && !(App.live && App.live.test && App.live.test.running)) return false;
    note._html = "";
    const N = liveRun.names, R = liveRun.rows;
    const col = n => { const i = N.indexOf(n); return i < 0 ? [] : R.map(r => (r[i] == null || !isFinite(r[i]) ? null : r[i])); };
    const pos = positional(s), { label, k } = unit(s);
    const show = a => a.map(v => v == null ? null : v * k);
    const t = col("t"), actual = show(col(pos ? "pos" : "vel"));
    const xrange = [0, Math.max(5, t[t.length - 1] || 0)];
    const running = !!(App.live && App.live.test && App.live.test.running);
    const lead = running ? `<b class="live-dot">Live</b>` : `<b>Last run</b>`;
    const term = (key, text) => `<span class="term" tabindex="0" data-learn="${key}">${text}</span>`;
    if (liveRun.test === "system_id") {
      const st = col("stage").filter(v => v != null).pop();
      note.innerHTML = `${lead}: ${term("system_id", "the measuring run")}${st != null && STAGE_WORD[st] ? `, ${STAGE_WORD[st]}` : ""}.
        No setpoint here: below are the volts it is testing ${esc(s.name)} with.`;
      Plot.draw(cv, { xlabel: "s", ylabel: label, xrange, series: [
        { x: t, y: actual, color: "--s0", width: 2, label: s.name, learn: "measurement" }] });
      Plot.draw(ev, { xlabel: "s", ylabel: "volts", xrange, series: [
        { x: t, y: col("cmd"), color: "--sp", dash: [6, 4], width: 1.6, label: "volts asked", learn: "control_effort" },
        { x: t, y: col("volts0"), color: "--s1", width: 1.5, label: "volts applied", learn: "control_effort" }] });
      return true;
    }
    const sp = show(col("sp")), goal = show(col("goal"));
    const err = sp.map((v, i) => (v == null || actual[i] == null ? null : v - actual[i]));
    note.innerHTML = `${lead}: the ${term("setpoint", "setpoint")} moves along a limited path toward the ${term("motion_profile", "goal")}, and ${esc(s.name)} follows it. ${errLine(s)}`;
    Plot.draw(cv, { xlabel: "s", ylabel: label, xrange, series: [
      { x: t, y: goal, color: "--muted", dash: [2, 3], width: 1, label: "goal", learn: "motion_profile" },
      { x: t, y: sp, color: "--sp", dash: [6, 4], width: 1.6, label: "setpoint", learn: "setpoint" },
      { x: t, y: actual, color: "--s0", width: 2, label: s.name, learn: "measurement" }],
      strips: onTargetStrip(s, t, goal, actual) });
    Plot.draw(ev, { xlabel: "s", ylabel: `error, ${label}`, xrange, yrange: errRange(err, s, k), series: errSeries(xrange, { t, y: err }) });
    return true;
  }

  // Decision 157: any other test running shows here too, never this mechanism's empty graph: the
  // drive train's live (app.js RunLive) with the step it is on, or, until a test's first rows come,
  // what it is waiting for. Written only when something new comes in.
  let otherKey = "";
  function drawOther(L) {
    const cv = $("#sys-plot", root), ev = $("#sys-err", root), note = $("#sys-live-note", root);
    if (!cv || !ev || !note) return;
    const t = L.test, r = App.RunLive.run(), n = r ? r.rows.length : 0, step = App.stepWords(t);
    const head = n ? `<b class="live-dot">Live</b>: ${esc(testName(t.test))}, ${esc(App.RunLive.who())}${step ? ` · ${esc(step)}` : ""}. `
      + (r.kind === "steer" ? "Each pod's angle (solid) against its setpoint (dashed), from where it started; below, the error."
        : "Each wheel's speed (solid) against the speed asked (dashed); below, the error.")
      : `<b>${esc(testName(t.test))}</b>: ${t.state === "WAITING" ? "waiting for the deadman" : "waiting for the robot to start it"}.`;
    if (note._html !== head) { note.innerHTML = head; note._html = head; }
    const key = t.test + ":" + (n || "none " + t.state);
    if (key === otherKey) return;
    otherKey = key;
    const s = n ? App.RunLive.series() : null;
    if (!s) {
      Plot.draw(cv, { series: [], empty: "The graph draws as soon as the robot starts moving" });
      Plot.draw(ev, { series: [], empty: "" });
      return;
    }
    const xrange = [0, Math.max(5, s.x[s.x.length - 1] || 0)];
    Plot.draw(cv, { xlabel: "s", ylabel: App.RunLive.ylabel(), xrange, series: s.main });
    Plot.draw(ev, { xlabel: "s", ylabel: r.kind === "steer" ? "error, degrees" : "error, ft/s", xrange,
      series: [{ x: [xrange[0], xrange[1]], y: [0, 0], color: "--muted", width: 1 }, ...s.err] });
  }

  let liveWas = false;
  App.on("live", L => {
    if (!root.classList.contains("on")) return;
    if (takeWatch(L)) paintPick(); else paintWatchDetail();
    const running = !!(L && L.test && L.test.running), mine = takeLive(L);
    if (running) {
      if (!mine || !drawLive()) drawOther(L); else otherKey = "";
    } else if (liveWas) {
      // Ended: a mechanism's run stays drawn as its last run; anything else gives the graphs back.
      const other = otherKey;
      otherKey = "";
      if (other || !drawLive()) drawRun();
    }
    liveWas = running;
  });

  function drawRun() {
    const out = $("#sys-report", root), cv = $("#sys-plot", root), ev = $("#sys-err", root), note = $("#sys-live-note", root);
    if (!cv) return;
    if (note) note._html = "";
    if (!last) {
      Plot.draw(cv, { series: [], empty: "The setpoint and where it is show here, live, while a test of it runs" });
      if (ev) Plot.draw(ev, { series: [], empty: "And the error between them here" });
      if (note) note.innerHTML = "";
      out.innerHTML = "";
      return;
    }
    const ch = last.channels || {}, s = current(), pos = positional(s), { label, k } = unit(s);
    // New arrays in the team's units: the run keeps its own.
    const show = a => (a || []).map(v => v == null ? v : v * k);
    // Decision 527: once it has ended, against what its own code asked of the SPARK, as the report judges it.
    const told = (last.report || {}).told;
    const actual = show(pos ? ch.pos : ch.vel);
    const sp = told && ch.told ? show(ch.told.map(v => v == null ? v : told[0] * v + told[1])) : show(ch.sp);
    // The same time axis as the live graphs, so the end of a run doesn't jump.
    const xrange = [0, Math.max(5, (ch.t || [])[(ch.t || []).length - 1] || 0)];
    if (note) note.innerHTML = `<b>Last run</b>: ${errLine(s)}`;
    Plot.draw(cv, { xlabel: "s", ylabel: label, xrange, series: [
      { x: ch.t, y: show(ch.goal), color: "--muted", dash: [2, 3], width: 1, label: "goal", learn: "motion_profile" },
      { x: ch.t, y: sp, color: "--sp", dash: [6, 4], width: 1.6, label: "setpoint", learn: "setpoint" },
      { x: ch.t, y: actual, color: "--s0", width: 2, label: s.name, learn: "measurement" }] });
    if (ev && ch.t) {
      const err = sp.map((v, i) => (v == null || actual[i] == null ? null : v - actual[i]));
      Plot.draw(ev, { xlabel: "s", ylabel: `error, ${label}`, xrange, yrange: errRange(err, s, k), series: errSeries(xrange, { t: ch.t, y: err }) });
    }
    const rep = last.report || {};
    out.innerHTML = `<p><b>${esc(rep.summary || "")}</b>${rep.score != null ? ` · score ${rep.score}` : ""}</p>
      ${(rep.findings || []).map(f => `<div class="finding"><div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span></div><div class="why">${esc(f.why)}${walkLink(f)}</div>${codeLine(f)}</div>`).join("")}
      ${(rep.actions || []).map((a, i) => `<button class="btn small" data-act="${i}" data-needs-library data-tip="sys.try">${esc(a.label)}</button>`).join(" ")}`;
    $$("[data-walk]", out).forEach(b => b.onclick = () => Trouble.open(b.dataset.walk));
    $$("[data-act]", out).forEach(b => b.onclick = async () => {
      const a = rep.actions[+b.dataset.act];
      if (App.simOntoRobot(last)) return;   // decision 519
      const r = await App.api("/api/systems/gains", { values: a.values });  // needs-library: [data-act]
      App.toast((r.status || r.error) + " Run again to see it.", 7000);
      load();
    });
  }

  // ---------------------------------------------------------------- auto-tune
  // Two ways, while a person holds the deadman. Measure, then compute (autotune.py ModelTune,
  // decision 75): one measuring run on blocks, every gain worked out from the fitted model, then
  // check runs against the gains it had. Round by round (SystemTune): its step test, the one change
  // its report asks for, again, up to 8 rounds. Either ends on its best, and Save writes what it
  // changed to slothtune.json.
  let tuneState = null, tuneTimer = null, tuneMethod = "model";
  const MODEL_LESSONS = { learn: ["model_tuning", "system_id", "hold_band", "kG", "least_squares", "lqr", "simc", "velocity_filter",
    "spark_modes", "maxmotion_limits", "voltage_compensation", "check_runs", "sim_vs_real"] };
  const STATE_WORD = { running: "running", paused: "paused", finished: "finished", stopped: "stopped" };

  function openAutoTune(s, p, ticked = []) {
    const env = App.env(), model = tuneMethod === "model";
    // The measuring run turns the motor by voltage with the robot's code paused: on blocks only.
    const places = model ? ["BLOCKS", "SIM"] : ["BLOCKS", "FIELD", "SIM"];
    const robot = App.connected() && places.includes(env);
    const blocker = !App.connected() ? "Not connected: you can try it on a made-up mechanism, or connect to tune the real one."
      : model && env === "FIELD" ? "The measuring run is on blocks only: it runs the motor itself, with the robot's code paused. Put the robot on blocks, or pick Round by round."
      : !robot ? "Say where the robot is first (On blocks or On the floor): every test refuses without it." : "";
    const checks = [
      ["clear", positional(s) ? `<b>${esc(s.name)} moves freely</b> between its limits, nothing and nobody in its way.`
        : `<b>Nothing near ${esc(s.name)}</b> while it spins: no game pieces, hands clear.`],
      ["holder", "<b>One person holds the deadman the whole time</b> and watches it, ready to let go."],
      ["enabled", `The robot is <b>enabled</b> in the Driver Station (Teleop or ${esc(App.testMode())}), as for any test.`],
    ];
    if (model && positional(s)) checks.splice(1, 0, ["limits", `<b>Its limits are right</b>: the measuring run sweeps between them by itself, braking before each end.`]);
    if (model && s.kind === "PIVOT") checks.splice(2, 0, ["held", `<b>Its own code holds it still</b>, clear of both stops: the measuring run starts from the volts holding it there. From 0 V a heavy arm falls, and the run stops.`]);
    const args = { system: s.index, a: p.a, b: p.b, vmax: p.vmax, amax: p.amax, hold_s: 1, moves: 2 };
    const method = `<div class="seg" id="sat-method" role="group" aria-label="How to tune" data-tip="sys.at-method">
      <button data-m="model" class="${model ? "on" : ""}" aria-pressed="${model}" ${model ? "autofocus" : ""}>Measure, then compute</button><button data-m="rounds" class="${model ? "" : "on"}" aria-pressed="${!model}" ${model ? "" : "autofocus"}>Round by round</button></div>`;
    App.modal(`<h2>Auto-tune ${esc(s.name)}</h2>
      <div class="row">${method}<span class="small muted">${model ? "Recommended: one measuring run, then every gain from the model." : "One gain at a time, from each run's advice."}</span></div>
      ${blocker ? `<div class="callout warn">${esc(blocker)}</div>` : ""}
      ${robot ? `<h3>Before you start: tick each one</h3>
      <ul class="checklist">${checks.map(([k, t]) => `<li><label class="row"><input type="checkbox" data-sat-check="${k}" ${ticked.includes(k) ? "checked" : ""}> <span>${t}</span></label></li>`).join("")}</ul>` : ""}
      <h3>What happens</h3>
      ${model ? `<ol class="small">
        <li><b>The measuring run</b> (about half a minute): the robot's code pauses and the motor is run by voltage. ${positional(s)
          ? "It finds the volts that hold it still, sweeps it across its travel slowly, then makes quick steps, braking before each end."
          : "It ramps it up near its top test speed and back down, then makes quick steps."}</li>
        <li>From that it fits the physics (friction, back-EMF, inertia${positional(s) ? ", gravity" : ""}) and works out, at once, every gain the SPARK uses in the mode the code runs it in, with voltage compensation at the battery voltage it held.</li>
        <li><b>Check runs</b>: the step test with the gains it has now first, then with the model's, up to 4 times, trying softer and harder.</li>
        <li>It keeps the best. If the model's can't beat the gains it had, or still ring, it puts back every gain it started with and says why.</li>
        ${robot ? `<li><b>Let go of the deadman at any time</b>: the run stops and it waits. Hold it again and press <b>Continue</b>. <b>ABORT</b> (or Esc) stops it for good.</li>` : ""}
        <li><b>Nothing is written to a file</b> until you press Save, which writes the gains to slothtune.json; the robot sets them every time it starts.</li>
      </ol>
      <div class="row learn-row"><span class="small muted">How it works:</span>${Learn.chips(MODEL_LESSONS.learn)}</div>` : `
      <ol class="small">
        <li>It runs the test you see on this panel (${speed === "half" ? "half" : "full"} speed), reads the result and changes <b>one gain</b>: gravity (kG) or speed (kV) first, from the physics or from the run itself, then kP.</li>
        <li>Again, round after round: up to 8. Each change at most doubles or halves a gain, and stays inside the range the code allows.</li>
        <li>A change that makes it much worse is undone at once and not tried again. It stops when it meets every goal, when the advice needs a person (a gain it doesn't have, a kP of 0), or when two rounds don't beat its best.</li>
        ${robot ? `<li><b>Let go of the deadman at any time</b>: the round stops and it waits. Hold it again and press <b>Continue</b>.</li>
        <li><b>ABORT</b> (or Esc) stops it for good.</li>` : ""}
        <li>At the end it goes back to its best round's gains. <b>Nothing is written to a file</b> until you press Save, which writes them to slothtune.json; the robot sets them every time it starts.</li>
      </ol>`}
      <div class="row" style="justify-content:flex-end">
        <button class="btn" id="sat-cancel" data-tip="autotune.cancel">Cancel</button>
        <button class="btn" id="sat-practice" data-tip="sys.at-practice">Try on a made-up ${positional(s) ? "elevator" : "flywheel"}</button>
        <button class="btn moves" id="sat-start" data-needs-library data-tip="sys.at-start" disabled>Start: moves ${esc(s.name)}</button></div>`, m => {
      const boxes = $$("[data-sat-check]", m);
      const ready = () => { $("#sat-start", m).disabled = !robot || !boxes.every(b => b.checked); };
      boxes.forEach(b => b.onchange = ready);
      ready();
      $("#sat-cancel", m).onclick = () => App.closeModal();
      $$("#sat-method [data-m]", m).forEach(b => b.onclick = () => {
        tuneMethod = b.dataset.m;
        openAutoTune(s, p, boxes.filter(x => x.checked).map(x => x.dataset.satCheck));
      });
      // #sat-practice carries no read-only mark: a practice run drives only a made-up model here.
      const go = async body => {
        App.closeModal();
        // Decision 160: on the robot, the second's wait every motor start has (Esc or ABORT cancels);
        // a refusal is said beside Auto-tune, which opened this, until the next action.
        const opener = $("#sys-autotune", root);
        if (!body.practice && !(await App.startSoon(`moves ${s.name} (auto-tune)`, "system_step", "ALL"))) {
          App.refuse(opener, App.cancelled().message);
          return;
        }
        const full = (s.plan || {}).vmax;
        const r = await App.api("/api/systems/autotune/start", Object.assign({ system: s.name, args, mode: model ? "model" : "rounds",  // needs-library: #sat-start
          id_args: full ? { vmax: full } : {} }, body));
        if (!r.ok) { App.refuse(opener, r.error || "The auto-tuner didn't start."); return; }
        tuneState = r;
        paintTest();
        pollTune();
      };
      $("#sat-start", m).onclick = () => go({});
      $("#sat-practice", m).onclick = () => go({ practice: true, kind: s.kind });
    });
  }

  function pollTune() {
    clearTimeout(tuneTimer);
    tuneTimer = setTimeout(async () => {
      const r = await App.api("/api/systems/autotune");
      if (r && r.state && r.state !== "none") {
        tuneState = r;
        if (current() && current().name === r.system) paintTune(r);
      }
      if (r && ["running", "paused"].includes(r.state)) pollTune();
      else if (r && r.target !== "practice") { last = null; load(); }
    }, 500);
  }

  // A measure-then-compute run: the model it fitted, what it found, and each check against the
  // gains it had (the baseline), predicted beside measured.
  // The strip above the graphs: which tuner, its state and message, and its one or two buttons (the
  // loudest thing after ABORT, like Tune's next step). Paused is orange: Continue is the way on.
  function tuneStrip(r, el, method, changed) {
    const live = ["running", "paused"].includes(r.state);
    const done = r.status === "done" ? "Done" : "Stopped";
    const say = live || !r.reason ? esc(r.message || "") : `<b>${done}:</b> ${esc(r.reason)}`;
    el.className = `small next-step compact${r.state === "paused" ? " paused" : ""}`;
    el.innerHTML = `<p><b data-tip="sys.autotune">Auto-tune ${esc(r.system)}</b>${r.target === "practice" ? " (made-up mechanism)" : ""}
        · ${method} · ${STATE_WORD[r.state] || esc(r.state)}: <span class="${r.state === "paused" ? "warn-ink" : ""}">${say}</span></p>
      <span class="row">
        ${r.state === "paused" ? `<button class="btn small ${r.target !== "practice" ? "moves" : "primary"}" id="sat-continue" ${r.target !== "practice" ? "data-needs-library" : ""} data-tip="sys.at-continue">${r.target !== "practice" ? `Continue: moves ${esc(r.system)}` : "Continue"}</button>` : ""}
        ${live ? `<button class="btn small" id="sat-stop" data-tip="sys.at-stop">Stop</button>` : ""}
        ${!live && changed.length && r.target !== "practice" ? `<button class="btn small primary" id="sat-save" data-tip="sys.at-save">Save gains…</button>` : ""}
        ${!live ? `<button class="btn small" id="sat-close" data-tip="sys.at-close">Close</button>` : ""}</span>`;
    const more = $("#sys-at-more", root);
    const c = $("#sat-continue", el), st = $("#sat-stop", el), cl = $("#sat-close", el);
    if (c) c.onclick = async () => {
      // On the robot it moves again: the second's wait first (decision 160).
      if (r.target !== "practice" && !(await App.startSoon(`moves ${r.system} (auto-tune)`, "system_step", "ALL"))) { App.refuse(c, App.cancelled().message); return; }
      await App.api("/api/systems/autotune/continue", { practice: r.target === "practice" });  // needs-library: #sat-continue
      pollTune();
    };
    if (st) st.onclick = () => App.api("/api/systems/autotune/stop", {});
    if (cl) cl.onclick = () => { tuneState = null; el.hidden = true; el.innerHTML = ""; if (more) { more.hidden = true; more.innerHTML = ""; } };
    return more;
  }

  function paintModelTune(r, el) {
    const live = ["running", "paused"].includes(r.state);
    const m = r.model || {}, fit = m.fit || {}, shown = m.shown || {};
    const before = r.before || {}, best = r.best_gains || {};
    const changed = Object.entries(best).filter(([k, v]) => before[k] !== v);
    const term = (key, text) => `<span class="term" tabindex="0" data-learn="${key}">${text}</span>`;
    const pct = v => v == null ? "–" : `${fmt(v, 0)}%`;
    const rows = [];
    if (r.baseline) rows.push({ name: "The gains it had", agg: null, cost: r.baseline.cost, meas: r.baseline.measured || {}, pred: null, best: false });
    for (const c of r.checks || []) rows.push({ name: `Check ${c.check}${c.integral === false ? ", P only" : c.integral ? ", PI" : ""}`, agg: c.aggressiveness, cost: c.cost, meas: c.measured || {},
      pred: c.predicted || {}, best: r.best && r.best.check === c.check });
    const more = tuneStrip(r, el, "measure, then compute", changed);
    if (!more) return;
    const said = !live && r.message && r.reason && !r.message.includes(r.reason) ? `<p>${esc(r.message)}</p>` : "";
    // Each constant's plus or minus, in the units shown (decision 390).
    const pm = k => fit.pm && fit.pm[k] != null ? ` ± ${n4(fit.pm[k] * (shown[k] != null && fit[k] ? Math.abs(shown[k] / fit[k]) : 1))}` : "";
    more.hidden = !(said || m.summary || rows.length || changed.length);
    more.innerHTML = `<div class="at-panel sys-at-panel">${said}
      ${m.summary ? `<div data-tip="sys.at-model"><b>${term("system_id", "The model")}</b>
        <div class="sys-model-facts">
          <span>${term("kS", "Friction kS")} <b class="mono">${n4(fit.kS)}${pm("kS")} V</b></span>
          <span>${term("kV", "Back-EMF kV")} <b class="mono">${n4(shown.kV ?? fit.kV)}${pm("kV")}</b></span>
          <span>${term("kA", "Inertia kA")} <b class="mono">${n4(shown.kA ?? fit.kA)}${pm("kA")}</b></span>
          ${fit.kG ? `<span>${term("kG", "Gravity kG")} <b class="mono">${n4(fit.kG)} V</b></span>` : ""}
          <span>${term("r_squared", "Fit")} <b class="mono">${(fit.speed_r2 ?? fit.r2) == null ? "–" : fmt(100 * (fit.speed_r2 ?? fit.r2), 1) + "%"}</b></span>
          <span>${term("velocity_filter", "Speed reading late")} <b class="mono">${m.delay_s == null ? "–" : fmt(1000 * m.delay_s, 0) + " ms"}</b></span>
          <span>${term("voltage_compensation", "Compensation")} <b class="mono">${m.volts_comp == null ? "–" : fmt(m.volts_comp, 1) + " V"}</b></span>
        </div>
        <p class="small">${esc(m.summary)}</p>
        ${(m.findings || []).filter(f => f.level !== "info" || /kD|open loop|Not seen|level at/.test(f.title)).map(f =>
          `<div class="finding"><div class="head"><span class="level ${esc(f.level)}">${esc(f.level)}</span>
          <span class="title">${esc(f.title)}</span></div><div class="why">${esc(f.why || "")}</div>${codeLine(f)}</div>`).join("")}</div>` : ""}
      ${rows.length ? `<table class="t" data-tip="sys.at-checks"><thead><tr><th>${term("check_runs", "Run")}</th><th class="num" data-tip="sys.at-hard" data-quiet>How hard</th>
        <th class="num">${term("overshoot", "Overshoot")}</th><th class="num" data-tip="sys.at-said" data-quiet>Model said</th><th data-tip="sys.at-settled" data-quiet>Settled</th><th class="num" data-tip="sys.at-cost">Cost, lower is better</th></tr></thead><tbody>
        ${rows.map(x => `<tr class="${x.best ? "best" : ""}"><td>${esc(x.name)}${x.best ? ` <span class="chip">best</span>` : ""}</td>
          <td class="num mono">${x.agg == null ? "–" : fmt(x.agg, 2) + "x"}</td><td class="num mono">${pct(x.meas.overshoot_pct)}</td>
          <td class="num mono">${x.pred ? pct(x.pred.overshoot_pct) : "–"}</td>
          <td>${x.meas.settled == null ? "–" : x.meas.settled ? "yes" : "no"}</td><td class="num mono">${x.cost == null ? "–" : fmt(x.cost, 1)}</td></tr>`).join("")}</tbody></table>` : ""}
      ${changed.length && !live ? `<table class="t small" data-tip="sys.at-changes"><thead><tr><th>What it changes</th><th class="num" data-tip="sys.at-had" data-quiet>It had</th><th class="num" data-tip="sys.at-now" data-quiet>Now</th></tr></thead><tbody>
        ${changed.map(([k, v]) => `<tr><td>${esc(k.split("/").pop())}</td><td class="num mono">${n4(before[k])}</td><td class="num mono">${n4(v)}</td></tr>`).join("")}</tbody></table>` : ""}
      ${m.model_save && !live ? `<div class="row"><button class="btn" id="sat-model-save" data-tip="sys.model-save">Save the model to slothtune.json…</button>
        <span class="small muted">Its kS, kV, kA${m.model_save.kG != null ? ", kG" : ""} and delay, for the code to read (Calibrate, Model constants).</span></div>` : ""}
      <details class="small"><summary>How it works: the lessons</summary><div class="row learn-row">${Learn.chips(MODEL_LESSONS.learn)}</div></details></div>`;
    more.hidden = false;
    const ms = $("#sat-model-save", el);
    if (ms) ms.onclick = () => App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["systems", r.system, "model"], value: m.model_save, run: r.run },
      `${r.system}: its measured model`);
    const sv = $("#sat-save", el);
    if (sv) sv.onclick = () => App.previewAndSave({ kind: "edits", edits: changed.map(([k, v]) =>
      ({ file: "slothtune.json", path: ["systems", r.system, "gains", k.split("/").pop()], value: +Number(v).toPrecision(6) })), run: (r.best || {}).run },
      `${r.system}: the gains from its model`);
  }

  function paintTune(r) {
    const el = $("#sys-at", root);
    if (!el) return;
    el.hidden = false;
    if (r.mode === "model") { paintModelTune(r, el); return; }
    const live = ["running", "paused"].includes(r.state);
    // The gains it changed: every round's value of each, so each round's change shows.
    const keys = Object.keys((r.rounds[0] || {}).gains || {}).filter(k => new Set(r.rounds.map(x => x.gains[k])).size > 1
      || (r.best && r.best.gains[k] !== (r.rounds[0] || {}).gains[k]));
    const show = keys.length ? keys : Object.keys((r.rounds[0] || {}).gains || {}).filter(k => /\/kP$/.test(k));
    const short = k => k.split("/").pop();
    const changed = r.best ? Object.entries(r.best.gains).filter(([k, v]) => v !== ((r.rounds[0] || {}).gains || {})[k]) : [];
    const more = tuneStrip(r, el, "round by round", changed);
    if (!more) return;
    const said = !live && r.message && r.reason && !r.message.includes(r.reason) ? `<p>${esc(r.message)}</p>` : "";
    more.hidden = !(said || r.rounds.length);
    more.innerHTML = `<div class="at-panel sys-at-panel">${said}
      ${r.rounds.length ? `<table class="t"><thead><tr><th>Round</th>${show.map(k => `<th class="num" data-tip="sys.gain.${gainTipOf(short(k))}" data-quiet>${esc(short(k))}</th>`).join("")}<th class="num" data-tip="sys.at-cost">Cost, lower is better</th><th data-tip="sys.at-then" data-quiet>Then</th></tr></thead><tbody>
        ${r.rounds.map(x => `<tr class="${r.best && r.best.round === x.round ? "best" : ""}"><td>${x.round}${r.best && r.best.round === x.round ? " <span class=\"chip\">best</span>" : ""}</td>
          ${show.map(k => `<td class="num mono">${n4(x.gains[k])}</td>`).join("")}<td class="num mono">${x.cost == null ? "–" : fmt(x.cost, 1)}</td>
          <td>${esc(x.advice || "")}</td></tr>`).join("")}</tbody></table>` : ""}</div>`;
    const sv = $("#sat-save", el);
    if (sv) sv.onclick = () => App.previewAndSave({ kind: "edits", edits: changed.map(([k, v]) =>
      ({ file: "slothtune.json", path: ["systems", r.system, "gains", short(k)], value: +Number(v).toPrecision(6) })), run: (r.best || {}).run },
      `${r.system}: its tuned gains`);
  }
  App.api("/api/systems/autotune").then(r => { if (r && r.state && r.state !== "none") { tuneState = r; if (["running", "paused"].includes(r.state)) pollTune(); } });

  // ---------------------------------------------------------------- game pieces
  // A current sensor on this mechanism's motor is calibrated with a set number of pieces; a hold is
  // tuned like the slip test. Both are runs on the robot, a person helping, the deadman held.
  function paintPieces(box, s) {
    const P = ((data && data.pieces) || []).filter(p => p.system === s.name || s.motors.includes(p.motor));
    const H = ((data && data.holds) || []).filter(h => h.system === s.name || s.motors.includes(h.motor));
    const env = App.env(), ok = App.connected() && ["BLOCKS", "FIELD", "SIM"].includes(env);
    box.innerHTML = `${viewSeg()}
      <h3 data-tip="sys.pieces">Game pieces</h3>
      ${!P.length && !H.length ? `<p class="small muted">The code registers no current sensor or hold on ${esc(s.name)}'s motors. In its subsystem:
          <span class="mono">tune.currentSensor("${esc(s.name)} has piece", "${esc(s.motors[0] || "motor name")}")</span>, or
          <span class="mono">tune.holdCurrent("${esc(s.motors[0] || "motor name")}", motor::set)</span>.</p>` : ""}
      ${P.map(p => `<div class="pc-row"><div><b>${esc(p.name)}</b> <span class="small muted">${esc(p.motor)}, ${esc(p.mode === "aboveBaseline" ? "above its empty current" : p.mode)}</span>
          <div class="small">now ${Number.isFinite(p.amps) ? p.amps.toFixed(1) : "–"} A · ${Number.isFinite(p.threshold) ? `threshold ${p.threshold.toFixed(1)} A` : `<span class="warn-ink">not calibrated: it never sees a piece</span>`}
            ${p.has_piece ? ` · <span class="level ok">has a piece</span>` : ""}</div></div>
        <button class="btn" data-cal="${p.index}" data-tip="sys.piece-cal" ${ok ? "" : "disabled"}>Calibrate with pieces…</button></div>`).join("")}
      ${H.map(h => `<div class="pc-row"><div><b>Hold: ${esc(h.motor)}</b>
          <div class="small">${h.amps.toFixed(0)} A at ${h.duty.toFixed(2)} duty cycle${h.tuned ? "" : ` · <span class="warn-ink">not tuned: half its limit</span>`}${h.on ? ` · <span class="level ok">holding</span>` : ""}</div></div>
        <button class="btn" data-hold="${h.index}" data-tip="sys.hold-tune" ${ok ? "" : "disabled"}>Tune the hold current…</button></div>`).join("")}
      ${ok ? "" : `<p class="small muted">Connect, and say where the robot is (on blocks, or on the floor for a ground intake), to run these.</p>`}
      <div id="pc-report" class="small"></div>`;
    wireView(box);
    $$("[data-cal]", box).forEach(b => b.onclick = () => calibrateWalk(s, P.find(p => p.index === +b.dataset.cal)));
    $$("[data-hold]", box).forEach(b => b.onclick = () => holdWalk(s, H.find(h => h.index === +b.dataset.hold)));
    paintPieceReport();
  }

  function walk(title, checks, body, start, what) {
    App.modal(`<h2>${title}</h2><ul class="checklist">${checks.map((t, k) => `<li><label class="row"><input type="checkbox" data-pc-check="${k}"> <span>${t}</span></label></li>`).join("")}</ul>
      ${body}<div class="row" style="justify-content:flex-end"><button class="btn" id="pc-cancel" data-tip="autotune.cancel">Cancel</button>
      <button class="btn moves" id="pc-go" data-needs-library data-tip="sys.piece-go" disabled>Start: ${what}</button></div>`, m => {
      const boxes = $$("[data-pc-check]", m);
      // A roller needs its speed: Start waits for it too.
      const ready = () => { const g = $("#pc-goal", m); $("#pc-go", m).disabled = !boxes.every(y => y.checked) || (g && !(Math.abs(+g.value) > 0)); };
      boxes.forEach(x => x.onchange = ready);
      const g = $("#pc-goal", m);
      if (g) g.oninput = ready;
      $("#pc-cancel", m).onclick = () => App.closeModal();
      $("#pc-go", m).onclick = () => { const args = start(m); App.closeModal(); runPiece(args); };
    });
  }

  function calibrateWalk(s, p) {
    const pos = positional(s), plan = scaled(s).ok ? scaled(s) : (s.plan || {}), { label, k } = unit(s);
    walk(`Calibrate ${esc(p.name)}`, [
      "The robot is enabled and someone holds the deadman for the whole run.",
      pos ? `${esc(s.name)}'s limits are set, and it is clear to sweep between them.` : "Hands stay clear of the rollers: feed each piece the way the game does (roll it in), never by hand into the rollers.",
      "You have the pieces ready, the same kind the robot will see in a match.",
      env() === "FIELD" ? "On the floor: a ground intake picks pieces off the carpet, as in a match." : "On blocks: for a ground intake, do it on the carpet too (Where: on the floor).",
    ], `<div class="row" style="gap:10px"><label class="small" data-tip="sys.piece-n">Pieces <input class="in-4" type="number" id="pc-n" value="3" min="1" max="10"></label>
      ${pos ? "" : `<label class="small" data-tip="sys.piece-speed">Runs at <input class="in-6" type="number" id="pc-goal" value="${n4((plan.a || 0) * k)}" step="any"> ${esc(label)}</label>`}</div>
      <p class="small">${pos ? "It sweeps slowly between its limits empty, then once with each piece: put a piece in when the banner says, take it out when it says."
        : "It runs empty, then for each piece it starts, the banner says <b>Feed piece 1 now</b>, and it stops so you can take it out. About 7 s a piece."}
       The tool then sets the threshold halfway between empty and a piece, and how long to ignore its spin-up.</p>`,
      m => {
        const n = Math.max(1, Math.min(10, +$("#pc-n", m).value || 3));
        return { test: "system_piece", args: Object.assign({ sensor: p.index, system: s.index, pieces: n },
          pos ? { vmax: (plan.vmax || 0) * 0.5, amax: (plan.amax || 0) * 0.5 } : { goal: (+$("#pc-goal", m).value || 0) / k }) };
      }, `${pos ? "moves" : "spins"} ${esc(s.name)}`);
  }
  const env = () => App.env();

  function holdWalk(s, h) {
    walk(`Tune the hold current: ${esc(h.motor)}`, [
      "A piece is in, held the way it is in a match.",
      "The robot is enabled and someone holds the deadman for the whole run.",
      "Someone pulls the piece out steadily when the banner says, the same way every time (a hand, or a spring scale at a set pull), hands clear of the rollers.",
    ], `<p class="small">It holds at its limit (30 A at most) while the piece seats, then lowers the current every 2.5 s while you pull. When the roller turns, the piece is slipping: it then holds at 1.5 times that current for 10 s, with the pull let go, to see how warm the motor gets. Like the slip test for the drive.</p>`,
      () => ({ test: "system_hold", args: { hold: h.index } }), `runs ${esc(h.motor)}`);
  }

  async function runPiece(r) {
    try {
      lastPiece = await App.runTest(r.test, "ALL", r.args);  // needs-library: #pc-go
    } catch (e) {
      lastPiece = { report: { summary: e.message, findings: [] } };   // a refusal shows where the result would
    }
    view = "pieces";
    paintTest();
  }

  function paintPieceReport() {
    const out = $("#pc-report", root);
    if (!out || !lastPiece) return;
    const rep = lastPiece.report || {};
    const rows = (rep.pieces || []).map(p => `<tr><td>${p.piece}</td><td class="num">${p.peak_a == null ? "–" : p.peak_a.toFixed(1) + " A"}</td></tr>`).join("");
    out.innerHTML = `<p><b>${esc(rep.summary || "")}</b></p>
      ${rows ? `<table class="t small pc-table"><thead><tr><th>Piece</th><th class="num" data-tip="sys.piece-held" data-quiet>Held current</th></tr></thead><tbody>${rows}</tbody></table>` : ""}
      ${(rep.findings || []).map(f => `<div class="finding"><div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span></div><div class="why">${esc(f.why)}</div>${codeLine(f)}</div>`).join("")}
      ${(rep.save || []).length ? `<button class="btn primary" id="pc-save" data-tip="sys.piece-save">Save to slothtune.json…</button>` : ""}`;
    const sv = $("#pc-save", out);
    if (sv) sv.onclick = () => App.previewAndSave({ kind: "edits", edits: rep.save, run: lastPiece._file }, "Save the calibration");
  }

  Faults.mount($("#sys-faults", root), () => {
    const s = current();
    return s && s.motors.length ? { kind: "named", names: s.motors, quiet: true, what: `${s.name}'s motors` } : null;
  });
  App.on("tab", t => {
    clearInterval(timer);
    if (t !== "systems") return;
    load();
    timer = setInterval(async () => {
      const r = await App.api("/api/systems");
      if (r && r.ok) {
        // Only the live numbers: rebuilding the page would lose what is being typed.
        for (const s of r.systems || []) {
          const mine = ((data && data.systems) || []).find(x => x.name === s.name);
          if (mine) Object.assign(mine, { position: s.position, velocity: s.velocity, goal: s.goal, min: s.min, max: s.max, limits_from: s.limits_from });
        }
        if (data && ((r.systems || []).length !== (data.systems || []).filter(s => !s.local).length || !!r.connected !== !!data.connected)) load(); else paintNow();
      }
    }, 1000);
  });
  /** Opens on one mechanism, at a speed: the walkthrough's steps land here. */
  function focus(name, o) {
    o = o || {};
    if (name && name !== pick) { pick = name; edits = {}; last = null; }
    if (o.speed) speed = o.speed;
    load();
  }

  return { load, focus };
})();
