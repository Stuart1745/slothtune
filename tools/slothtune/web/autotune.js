// Auto-tune (Tune drive train, Each pod): every pod's own steering or drive gains, tuned round by
// round while a person holds the deadman (autotune.py). Before it starts, a walkthrough says what to
// check and what will happen; while it runs, a panel says what it is doing now and what each pod has
// done; at the end it offers to save. It never starts a round by itself without the deadman: every
// round is an ordinary test, which waits for it.
"use strict";

const AutoTuneUI = (() => {
  const NAME = { steer: "steering", drive: "drive speed", heading: "heading hold" };
  const PODS = { frontleft: "Front left", frontright: "Front right", backleft: "Back left", backright: "Back right" };
  let panel = null, timer = null, last = null, wasActive = false;
  // Decision 415: the stopped tune this robot can carry on from (the server keeps it), and the walkthrough
  // last opened, so the panel's Carry on can open the same one.
  let carryLeft = null, lastOpen = null;
  const carryFor = o => (o.target !== "practice" && carryLeft && carryLeft.full === !!o.full && (o.full || carryLeft.loop === o.loop)) ? carryLeft : null;
  const carryWhy = c => `${c.title}. It stopped ${c.ago}${c.why ? `: ${c.why}` : ""}`;

  const podName = m => PODS[m] || m;

  /** The walkthrough, then Start. ``o``: {loop, target, surface, gains} from the Tune tab. */
  // Decision 180: the second method, repeat and average. The last choice is remembered per browser.
  const AVG_RUNS = 3;
  const CHECKED_KEY = "slothtune.autotune.checked";
  // Decisions 266-268 (Stuart 12-07): the driving levels each round runs; all three unless this browser chose fewer.
  const LEVEL_WORD = ["Gentle", "Normal", "Flat out"], LEVEL_KEY = ["gentle", "normal", "flat_out"];
  const LEVELS_KEY = "slothtune.autotune.levels";
  const batteryNow = () => ((App.live && App.live.live) || {}).battery_id || "";
  // Decision 524: how long a tune takes, said before it starts, as the choices are made. Seconds from one
  // run's start to the next: drive and steer from 163 back-to-back runs on the robot (12-05), the others from
  // a whole tune in the simulator (12-27), which kept the same pace for those two.
  const RUN_S = { drive: 8, steer: 9, ffBlocks: 15, ffFloor: 19, backlash: 4, spin: 8, straight: 20, heading: 11, slip: 2 };
  const STAGE_ROUNDS = 12, CHECK_RUNS = 4, FF_RUNS = 12, ASK_EVERY = 5;
  const span = s => s < 90 ? `${Math.max(5, Math.round(s / 5) * 5)} s` : s < 3600 ? `${Math.round(s / 60)} min`
    : (m => `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`)(Math.round(s / 300) * 5);
  /** ``c``: {full, loop, floor, levels, repeats, ff, until}. Whole seconds: ``round``, ``ff``, ``ask`` (to the
      first question) and, for Tune everything, ``most`` (every stage using all its rounds). */
  function tuneSeconds(c) {
    const runs = Math.max(1, c.levels) * Math.max(1, c.repeats);
    const stage = loop => (STAGE_ROUNDS + CHECK_RUNS) * runs * RUN_S[loop];
    if (!c.full) {
      const ff = c.ff && c.loop === "drive" ? FF_RUNS * (c.floor ? RUN_S.ffFloor : RUN_S.ffBlocks) : 0;
      return { round: runs * RUN_S[c.loop], ff, ask: ff + ASK_EVERY * runs * RUN_S[c.loop] };
    }
    const pids = stage("drive") + stage("steer");
    const floor = 3 * RUN_S.backlash + FF_RUNS * RUN_S.ffFloor + pids + Math.max(1, c.levels) * (2 * RUN_S.spin + 3 * RUN_S.straight)
      + STAGE_ROUNDS * RUN_S.heading + 3 * RUN_S.slip;
    return { most: floor + (c.floor ? 0 : FF_RUNS * RUN_S.ffBlocks + pids) };
  }
  function timeSaid(c) {
    const t = tuneSeconds(c), runs = Math.max(1, c.levels) * Math.max(1, c.repeats);
    if (!c.full) {
      const ff = t.ff ? `The feedforward first: about ${span(t.ff)}. Then about` : "About";
      return `${ff} <b>${span(t.round)} a round</b>${runs > 1 ? ` (${runs} runs)` : ""}${c.until ? ", until every goal is met." : `: ${span(t.ask)} in all to its first question.`}`;
    }
    if (c.until) return `<b>No set time</b>: each tuning stage runs until every goal is met. With 12 rounds each it would be ${span(t.most)}.`;
    const quick = c.repeats > 1 ? ` With one run a round: ${span(tuneSeconds(Object.assign({}, c, { repeats: 1 })).most)}.` : "";
    return `<b>Up to about ${span(t.most)}</b> with the deadman held. A stage ends sooner once every pod meets its goals.${quick}`;
  }
  // What a round does on the robot, for the second's wait (decision 160) and the Start/Continue buttons.
  const moves = loop => loop === "steer" ? "steers every wheel" : loop === "heading" ? "drives out and back" : "spins every wheel";
  const testOf = loop => loop === "steer" ? "steer_step" : loop === "heading" ? "heading" : "drive_step";

  // Decision 305: the heading tune, on the floor. One set of gains for the whole robot, so none of the
  // pod tune's choices (search, averaging, levels, explore) apply: the walkthrough and Start.
  function openHeading(o) {
    const robot = o.target !== "practice", env = App.env(), live = App.live && App.live.live;
    const volts = live && Number.isFinite(live.bus) ? live.bus : null;
    const blocker = !robot ? "" : !App.connected() ? "Connect to the robot first."
      : env !== "FIELD" && env !== "SIM" ? "The heading tune drives the robot: put it on the floor and set Where: On the floor." : "";
    const checks = !robot ? [] : [
      ["place", "<b>Bumpers on</b>, and <b>10 ft clear ahead</b> of the robot and 3 ft each side: each round drives out about 10 ft and back."],
      ["holder", "<b>One person holds the deadman the whole time</b> (the tester's joystick right bumper, Driver Station port 1, or <b>Hold to run</b> on this page) and watches the robot, ready to let go."],
      ["enabled", `The robot is <b>enabled</b> in the Driver Station (Teleop or ${esc(App.testMode())}), as for any test.`],
      ["battery", `A charged battery: 12.5 V or more at rest${volts != null ? ` (it reads ${fmt(volts, 1)} V now)` : ""}.`],
    ];
    App.modal(`<div class="stack at-dlg"><div><h2>Auto-tune the heading hold</h2>
      <p class="small">YAGSL's <span class="term" tabindex="0" data-learn="heading_correction">heading PID</span>: what <b>heading correction</b> holds the robot's heading with while it drives.${robot ? "" : " On the practice robot: nothing moves."}</p></div>
      ${blocker ? `<div class="callout warn">${esc(blocker)}</div>` : ""}
      ${robot ? `<section><h3>Before you start: tick each one</h3>
      <ul class="checklist">${checks.map(([k, t]) => `<li><label class="row"><input type="checkbox" data-at-check="${k}"> <span>${t}</span></label></li>`).join("")}</ul></section>` : ""}
      <details class="at-how" open><summary data-tip="autotune.how"><b>What happens</b></summary>
      <ol class="small">
        <li>Each round drives out along a line and back to where it started. A second into each leg, the heading it is told to hold <b>jumps 10&deg;</b> (and back on the return), and the turn comes from the heading PID exactly as heading correction would.</li>
        <li>It reads how the heading followed: how fast, how far past, how long to settle, what is left. Then the first change the advice gives to <b>kP or kD</b>, and again, until every goal is met (up to 12 rounds, about 11 s each).</li>
        ${robot ? `<li><b>Let go of the deadman at any time</b>: the round stops and the tuner waits; hold it and press <b>Continue</b>. <b>ABORT</b> (or Esc) stops it for good.</li>` : ""}
        <li>At the end the robot runs the best round's gains. <b>Nothing is written to a file</b> until you press Save, which writes controllerproperties.json.</li>
      </ol></details>
      <div class="row at-foot">
        <button class="btn" id="at-cancel" data-tip="autotune.cancel">Cancel</button>
        <button class="btn ${robot ? "moves" : "primary"}" id="at-start" data-tip="autotune.start" ${robot ? "data-needs-library disabled" : ""}>${robot ? `Start: ${moves("heading")}` : "Start"}</button></div></div>`, root => {
      const boxes = $$("[data-at-check]", root);
      const ready = () => { $("#at-start", root).disabled = !!blocker || !boxes.every(b => b.checked); };
      boxes.forEach(b => b.onchange = ready);
      ready();
      $("#at-cancel", root).onclick = () => App.closeModal();
      $("#at-start", root).onclick = async () => {
        App.closeModal();
        const opener = $("#auto");
        if (robot && !(await App.startSoon(`${moves("heading")} (auto-tune)`, "heading", "ALL"))) {
          App.refuse(opener, App.cancelled().message);
          return;
        }
        const r = await App.api("/api/autotune/start", { loop: "heading", target: o.target, gains: o.gains });  // needs-library: #at-start
        if (!r.ok) { App.refuse(opener, r.error || "The auto-tuner didn't start."); return; }
        show(r);
        poll();
      };
    });
  }

  function open(o) {
    if (o.loop === "heading" && !o.full) return openHeading(o);
    lastOpen = o;
    const robot = o.target !== "practice";
    let method = AVG_RUNS, search = "smart";
    let explore = false;
    try {
      // Decision 254: Average of 3 unless this browser chose One run (the same gains score 8-15 apart).
      method = +(localStorage.getItem("slothtune.autotune.repeats") || AVG_RUNS) === 1 ? 1 : AVG_RUNS;
      search = localStorage.getItem("slothtune.autotune.method") || "smart";
      explore = localStorage.getItem("slothtune.autotune.explore") === "1";
    } catch (e) { /* storage blocked */ }
    let levelsPick = [0, 1, 2];
    try {
      const saved = JSON.parse(localStorage.getItem(LEVELS_KEY) || "null");
      if (Array.isArray(saved) && saved.length) levelsPick = saved.filter(v => [0, 1, 2].includes(v));
    } catch (e) { /* storage blocked or unreadable: all three */ }
    if (!levelsPick.length) levelsPick = [0, 1, 2];
    // Decision 228: PIDF in one tune. On by default for drive; on blocks no feedforward comes out.
    let ffFirst = true;
    try { ffFirst = localStorage.getItem("slothtune.autotune.fffirst") !== "0"; } catch (e) { /* storage blocked */ }
    // Decision 414 (Stuart 12-24): keep going until every goal is met, with no question every few rounds.
    let untilMet = false;
    try { untilMet = localStorage.getItem("slothtune.autotune.until") === "1"; } catch (e) { /* storage blocked */ }
    if (o.ffFirst === true) ffFirst = true;   // decision 235: opened from Feedforward's Auto-tune PIDF
    // Decision 453 (Stuart 12-26): fewer feedforward runs when they agree. Off unless ticked: 12 runs.
    let ffAdapt = false;
    try { ffAdapt = localStorage.getItem("slothtune.autotune.ffadapt") === "1"; } catch (e) { /* storage blocked */ }
    const env = App.env(), live = App.live && App.live.live;
    // Decision 252: the checklist ticked at the last start, if it was in the last 30 min, in the same place
    // and on the same battery: minutes ago, or 0 for "ask again".
    let recent = 0;
    try {
      const c = JSON.parse(localStorage.getItem(CHECKED_KEY) || "null");
      const mins = c ? (Date.now() - c.at) / 60000 : Infinity;
      if (c && mins < 30 && c.env === env && c.battery === batteryNow()) recent = Math.max(1, Math.round(mins));
    } catch (e) { /* storage blocked: ask every time */ }
    const volts = live && Number.isFinite(live.bus) ? live.bus : null;
    const where = env === "FIELD" ? "on the floor" : env === "BLOCKS" ? "on blocks" : env === "SIM" ? "in the simulator" : null;
    // On the robot it needs a connection and a place said: every test refuses without them.
    const blocker = !robot ? "" : !App.connected() ? "Connect to the robot first."
      : !where ? "Say where the robot is first: on blocks or on the floor." : "";
    const floorOnly = o.loop === "drive" && env === "BLOCKS";
    // Decision 184: pods running gains of their own, said before it starts. A Whole drive train tune puts
    // every pod on the shared gains first (autotune.SharedTune); an Each pod tune keeps each pod's own.
    const L = o.loop === "steer" ? "Steer" : "Drive", g = App.gains() || {}, PID = ["kP", "kI", "kD", "IZone"];
    const own = robot ? App.modules().map(m => [m, PID.filter(k => Number.isFinite(g[`Pod/${m}/${L}/${k}`]) && Number.isFinite(g[`${L}/${k}`])
      && Math.abs(g[`Pod/${m}/${L}/${k}`] - g[`${L}/${k}`]) > 1e-12).map(k => `${k} ${+(+g[`Pod/${m}/${L}/${k}`]).toPrecision(4)}`)])
      .filter(([, d]) => d.length) : [];
    const ownNote = !own.length ? "" : `<div class="callout">${o.shared
      ? `<b>These pods run gains of their own:</b> ${own.map(([m, d]) => `${esc(abbr(m))} (${esc(d.join(", "))})`).join("; ")}. The tune first puts every pod on the shared gains (${PID.filter(k => Number.isFinite(g[`${L}/${k}`])).map(k => `${k} ${+(+g[`${L}/${k}`]).toPrecision(4)}`).join(", ")}), so every round is one set of gains.`
      : `<b>Pods run different gains:</b> ${own.map(([m, d]) => `${esc(abbr(m))} (${esc(d.join(", "))})`).join("; ")}. Each pod is tuned from its own.`}</div>`;
    const checks = !robot ? [] : [
      ["place", env === "BLOCKS"
        ? "<b>All four wheels off the ground</b>, free to spin, nothing touching them or the steering."
        : "<b>Bumpers on</b>, the floor clear for 6 ft all round, and everyone back from the robot."],
      ["holder", "<b>One person holds the deadman the whole time</b> (the tester's joystick right bumper, Driver Station port 1, or <b>Hold to run</b> on this page) and watches the robot, ready to let go."],
      ["enabled", `The robot is <b>enabled</b> in the Driver Station (Teleop or ${esc(App.testMode())}), as for any test.`],
      ["battery", `A charged battery: 12.5 V or more at rest${volts != null ? ` (it reads ${fmt(volts, 1)} V now)` : ""}. A sagging battery makes every round look worse.`],
    ];
    // Decision 204: one stack, even gaps between its parts; each part's heading sits on what it heads.
    // Decision 238: Tune everything names its stages, in the order they run.
    const fullPlan = o.full ? `<details class="at-how"><summary data-tip="autotune.stages"><b>14 stages</b> <span class="small muted">the configuration, then feedforward, drive and steering on blocks, then on the floor (tap to read)</span></summary><ol class="small">
        <li><b>Check the configuration</b>: motors, inversions, gearing, offsets; each problem with its fix at the end.</li>
        <li><b>Feedforward on blocks</b>: 12 runs, each free wheel's median kS and kV (live only).</li>
        <li><b>Drive PID on blocks</b>: explore first, then the advice, up to 12 rounds.</li>
        <li><b>Steering on blocks</b>: explore first, then the advice, up to 12 rounds.</li>
        <li><b>Move the robot to the floor</b>: it waits for you to set Where: On the floor, then Continue.</li>
        <li><b>Drive backlash on the floor</b>: 3 runs, each gearbox's slack, so the drive tuning can tell slack from a gain (the robot stays put: the pods push against each other).</li>
        <li><b>Feedforward on the floor</b>: 12 runs, each wheel's median kS, kV and kA: the ones to keep.</li>
        <li><b>Drive PID on the floor</b> and <b>steering on the floor</b>: explore first, up to 12 rounds each.</li>
        <li><b>Spin in place</b> (2 runs) and <b>straight line</b> (3 runs, back to the start mark between): an inverted gyro, wrong module positions, drift.</li>
        <li><b>Heading hold</b>: YAGSL's heading PID, driving out and back, the heading to hold jumping 10&deg; on each leg; up to 12 rounds.</li>
        <li><b>Slip current</b>: front bumper flat against a wall (it waits for you), 3 runs; the median drive current limit, offered as a file change.</li>
        <li><b>Heading correction on</b>, at the end, only when the straight line met every goal without it and the heading PID met every goal; Save keeps it on.</li>
      </ol><p class="small muted">Each stage starts from the best gains of the one before, and a pod counts as done only after 3 rounds in a row that meet every goal. Started on the floor, the blocks stages are skipped. At the end a popup lists every gain it changed and every problem it found.</p></details>` : "";
    App.modal(`<div class="stack at-dlg"><div><h2>${o.full ? "Tune everything" : `Auto-tune every pod's ${NAME[o.loop]}`}</h2>
      ${robot ? `<p class="small">${where ? `The robot is <b>${esc(where)}</b>.` : "Where the robot is: <b>not said yet</b>."}
        <button class="btn small" id="at-where" data-tip="header.env">${where ? "Change where it is" : "Say where it is"}</button></p>` : `<p class="small">On the four practice pods: nothing moves, so this shows how the tuner works.</p>`}</div>
      ${blocker ? `<div class="callout warn">${esc(blocker)}</div>` : ""}
      ${robot && env === "SIM" && o.loop !== "heading" ? `<div class="callout">The simulator's wheels ignore the steering and drive gains, so ${o.full ? "those stages run" : "this runs"} one round and ${o.full ? "change" : "changes"} nothing. To watch a tune search, run it on the practice pods.</div>` : ""}
      ${floorOnly ? `<div class="callout warn">On blocks the wheels carry no weight: the feedforward it measures here (each free wheel's kS and kV) is used live for this tune only, and Save keeps the PID. Measure the feedforward on the floor to keep it.</div>` : ""}
      ${ownNote}
      ${fullPlan}
      ${!o.full && o.loop === "drive" ? `<p class="small callout info">This tunes the <b>drive only</b>: the feedforward (12 runs) and then the drive PID. <b>Tune everything</b>, in the bar at the top, does the feedforward, the drive and the steering, on blocks and then on the floor.</p>` : ""}
      ${robot ? `<section><h3>Before you start: tick each one</h3>
      <!-- Decision 252 (12-05 UX log: ~100 clicks ticking these four before every start): one box ticks all
           four, and a check made in the last 30 min, with Where and the battery unchanged, is remembered. -->
      <label class="row at-all"><input type="checkbox" id="at-all" data-tip="autotune.all"> <b>All four checked</b>${recent ? ` <span class="small muted">(checked ${recent} min ago: same place, same battery)</span>` : ""}</label>
      <ul class="checklist">${checks.map(([k, t]) => `<li><label class="row"><input type="checkbox" data-at-check="${k}" ${recent ? "checked" : ""}> <span>${t}</span></label></li>`).join("")}</ul></section>` : ""}
      <!-- Decision 183: folded, so the checks, the choices and Start fit the laptop without a scroll. -->
      <details class="at-how"><summary data-tip="autotune.how"><b>What happens</b> <span class="small muted">(tap to read)</span></summary>
      <ol class="small">
        <li>It runs the ${o.loop === "steer" ? "steering steps" : "drive speed steps"} on <b>all four pods at once</b>${robot ? ", as soon as the deadman is held" : ""}, then ${o.shared
          ? "reads the <b>whole run</b> and changes the <b>one set of gains every pod shares</b>, as Whole drive train does by hand. Its first change puts every pod on those shared gains: <b>any pod's own gains are replaced</b>."
          : "reads each pod's result <b>on its own</b> and changes <b>only that pod's</b> gains."}${o.loop === "drive" ? " With <b>Feedforward first</b>, on the floor round 1 measures each pod's feedforward (a slow ramp, then steps); Save writes it with the PID." : ""}</li>
        <li>Again, round after round, until every pod meets its goals. Every 5 rounds it stops and asks whether to keep going (after the explore rounds, which run straight through); tick <b>Keep going until every goal is met</b> and it doesn't ask. Each change at most doubles or halves a gain.</li>
        ${robot ? `<li>It starts from this robot's earlier runs in the same place, so it doesn't try again what it already measured. If the battery reads under 12 V before a run it stops once and asks for a charged one.</li>` : ""}
        <li>A pod that meets every goal stops changing; the others carry on. When every pod asks for the same change to a setting they share (a ramp rate), it is made once, for all of them. A pod whose advice needs a person (a limit, a configuration fix) stops and says why.</li>
        ${robot ? `<li><b>Let go of the deadman at any time</b>: the round stops and the tuner waits. Hold it again and press <b>Continue</b> to run that round again.</li>
        <li>If <b>the robot stops or refuses a round</b> (a safety check, a restart, where it is not set), the tuner waits too: fix what it says and press <b>Continue</b>. It puts its gains back if the robot restarted.</li>
        <li><b>ABORT</b> (or Esc) stops it. <b>Carry on</b>, beside Start, then goes on from the stage and the gains it had reached.</li>` : ""}
        <li>At the end every pod goes back to the best gains it ran. <b>Nothing is written to a file</b> until you press Save.</li>
        <li>When the advice stops helping (3 rounds without a new best), it doesn't stop: it goes back to the best gains and tries each gain up and down, in smaller steps each time around, until nothing nearby is better.</li>
      </ol></details>
      <section><h3>How it searches</h3>
      <div class="checklist small" role="radiogroup" aria-label="How it searches">
        <label class="row" data-tip="autotune.smart"><input type="radio" name="at-search" value="smart" ${search === "smart" ? "checked" : ""}> <span><b>Smart</b>: a model of each pod, fitted from its first run, suggests the gains; then a search that learns from every round. It measures how much rounds differ first, and at the end runs its best gains against the starting ones again.</span></label>
        <label class="row" data-tip="autotune.advice"><input type="radio" name="at-search" value="advice" ${search === "advice" ? "checked" : ""}> <span><b>Advice</b>: the advisor's rules, one step at a time (as before).</span></label>
      </div></section>
      <div class="checklist small"><label class="row" data-tip="autotune.until"><input type="checkbox" id="at-until" ${untilMet ? "checked" : ""}> <span><b>Keep going until every goal is met</b>: no question every 5 rounds. It still stops for a tired battery, for ABORT, or for a pod that has stopped getting closer.</span></label>
        ${o.loop === "drive" || o.full ? `<label class="row" data-tip="autotune.ffadapt"><input type="checkbox" id="at-ffadapt" ${ffAdapt ? "checked" : ""}> <span><b>Fewer feedforward runs when they agree</b>: 4 to 12 runs instead of always 12.</span></label>` : ""}</div>
      <section><h3>Each round</h3>
      <div class="checklist small" role="radiogroup" aria-label="How each round is measured">
        <label class="row" data-tip="autotune.method.one"><input type="radio" name="at-method" value="1" ${method === 1 ? "checked" : ""}> <span><b>One run</b>: faster. A noisy run can send it the wrong way.</span></label>
        <label class="row" data-tip="autotune.method.avg"><input type="radio" name="at-method" value="${AVG_RUNS}" ${method !== 1 ? "checked" : ""}> <span><b>Average of ${AVG_RUNS} runs</b> of the same gains: ${AVG_RUNS} times as long, steadier when the same gains measure differently run to run.</span></label>
      </div></section>
      <section><h3 data-tip="autotune.levels">Driving levels</h3>
      <div class="row small at-levels" role="group" aria-label="Driving levels">
        ${[0, 1, 2].map(lv => `<label class="row" data-tip="autotune.level.${LEVEL_KEY[lv]}"><input type="checkbox" data-at-level="${lv}" ${levelsPick.includes(lv) ? "checked" : ""}> <b>${LEVEL_WORD[lv]}</b></label>`).join("")}
        <span class="muted">Every round runs each one ticked<span id="at-each">${method !== 1 ? `, ${AVG_RUNS} runs each` : ""}</span>; a goal counts only when every level meets it.</span>
      </div></section>
      <section ${o.full ? "hidden" : ""}><h3>First</h3>
      <div class="checklist small">${o.loop === "drive" && !o.full ? `<label class="row" data-tip="autotune.fffirst"><input type="checkbox" id="at-fffirst" ${ffFirst ? "checked" : ""}> <span><b>Feedforward first</b>: round 1 measures ${floorOnly ? "each free wheel's kS and kV (live only on blocks; Save keeps the PID)" : "kS, kV and kA"}, then the PID is tuned on top.</span></label>` : ""}
        ${o.full ? "" : `<label class="row" data-tip="autotune.explore"><input type="checkbox" id="at-explore" ${explore ? "checked" : ""}> <span><b>Explore first</b>: before the advice, try kP and kD at half, the same and double (8 more rounds), and start from the best of them.</span></label>`}</div></section>
      <div class="row at-foot">
        ${robot ? `<p class="small at-time" id="at-time" role="status" data-tip="autotune.time"></p>` : ""}
        <button class="btn" id="at-cancel" data-tip="autotune.cancel">Cancel</button>
        ${robot ? `<button class="btn moves" id="at-carry" data-tip="autotune.carry" data-tip-live data-needs-library hidden disabled>Carry on</button>` : ""}
        <button class="btn ${o.target !== "practice" ? "moves" : "primary"}" id="at-start" data-tip="autotune.start" ${o.target !== "practice" ? "data-needs-library" : ""} ${robot ? "disabled" : ""}>${o.target !== "practice" ? `Start: ${moves(o.loop)}` : "Start"}</button></div></div>`, root => {
      const boxes = $$("[data-at-check]", root), all = $("#at-all", root);
      const lvBoxes = $$("[data-at-level]", root);
      const ready = () => {
        const start = $("#at-start", root), noLevel = !lvBoxes.some(b => b.checked);
        start.disabled = !!blocker || !boxes.every(b => b.checked) || noLevel;
        const again = $("#at-carry", root);
        if (again) again.disabled = !!blocker || !boxes.every(b => b.checked);
        if (noLevel) start.dataset.tipNow = "Tick at least one driving level."; else delete start.dataset.tipNow;
        if (all) all.checked = boxes.every(b => b.checked);
      };
      const time = $("#at-time", root), on = id => !!($(id, root) || {}).checked;
      const sayTime = () => {
        $("#at-each", root).textContent = on("input[name=at-method][value='1']") ? "" : `, ${AVG_RUNS} runs each`;
        if (!time) return;
        const n = lvBoxes.filter(b => b.checked).length;
        time.innerHTML = !n ? "" : timeSaid({ full: !!o.full, loop: o.loop, floor: env === "FIELD", levels: n,
          repeats: +(($("input[name=at-method]:checked", root) || {}).value || 1), ff: on("#at-fffirst"), until: on("#at-until") });
      };
      root.addEventListener("change", sayTime);
      sayTime();
      boxes.forEach(b => b.onchange = ready);
      lvBoxes.forEach(b => b.onchange = ready);
      if (all) all.onchange = () => { boxes.forEach(b => { b.checked = all.checked; }); ready(); };
      ready();
      // Decision 261: Smart's model does Explore's job without spending rounds (the server turns it off),
      // so with Smart picked the box says so instead of looking like it will run.
      const ex = $("#at-explore", root);
      const syncExplore = () => {
        if (!ex) return;
        const smart = (($("input[name=at-search]:checked", root) || {}).value || "smart") === "smart";
        ex.disabled = smart;
        ex.closest("label").classList.toggle("muted", smart);
        if (smart) ex.closest("label").dataset.tipNow = "Not with Smart: its model picks the start instead.";
        else delete ex.closest("label").dataset.tipNow;
      };
      root.querySelectorAll("input[name=at-search]").forEach(r => { r.onchange = syncExplore; });
      syncExplore();
      // Decision 415: beside Start when a tune of this kind stopped short on this robot: the same checks, then
      // it goes on from the stage and the gains it had reached. Asked again here, in case it has changed.
      const paintCarry = () => {
        const again = $("#at-carry", root), c = carryFor(o);
        if (!again) return;
        again.hidden = !c;
        if (c) { again.textContent = c.short; again.dataset.tipNow = carryWhy(c); }
      };
      paintCarry();
      if (robot) App.api("/api/autotune").then(x => { carryLeft = (x && x.carry) || null; paintCarry(); });
      const againBtn = $("#at-carry", root);
      if (againBtn) againBtn.onclick = async () => {
        try { localStorage.setItem(CHECKED_KEY, JSON.stringify({ at: Date.now(), env, battery: batteryNow() })); } catch (e) { /* storage blocked */ }
        App.closeModal();
        const opener = $("#auto");
        if (!(await App.startSoon(`${moves(o.loop)} (auto-tune)`, testOf(o.loop), "ALL"))) { App.refuse(opener, App.cancelled().message); return; }
        const r = await App.api("/api/autotune/start", { carry: true, target: "robot" });  // needs-library: #at-carry
        if (!r.ok) { App.refuse(opener, r.error || "The auto-tuner didn't start."); return; }
        show(r);
        poll();
      };
      const w = $("#at-where", root);
      if (w) w.onclick = () => { App.closeModal(); openEnvironment(); };
      $("#at-cancel", root).onclick = () => App.closeModal();
      $("#at-start", root).onclick = async () => {
        const picked = $("input[name=at-method]:checked", root);
        const repeats = picked ? +picked.value : 1;
        const exploreFirst = !!($("#at-explore", root) || {}).checked;
        const searchPick = ($("input[name=at-search]:checked", root) || {}).value || "smart";
        const lvPick = $$("[data-at-level]", root).filter(c => c.checked).map(c => +c.dataset.atLevel);
        const ffBox = $("#at-fffirst", root), ffPick = !!(ffBox && ffBox.checked);
        const untilPick = !!($("#at-until", root) || {}).checked;
        const adaptBox = $("#at-ffadapt", root), adaptPick = !!(adaptBox && adaptBox.checked);
        try {
          localStorage.setItem("slothtune.autotune.repeats", String(repeats));
          if (robot) localStorage.setItem(CHECKED_KEY, JSON.stringify({ at: Date.now(), env, battery: batteryNow() }));
          localStorage.setItem("slothtune.autotune.explore", exploreFirst ? "1" : "0");
          localStorage.setItem("slothtune.autotune.method", searchPick);
          localStorage.setItem(LEVELS_KEY, JSON.stringify(lvPick));
          if (ffBox) localStorage.setItem("slothtune.autotune.fffirst", ffPick ? "1" : "0");
          localStorage.setItem("slothtune.autotune.until", untilPick ? "1" : "0");
          if (adaptBox) localStorage.setItem("slothtune.autotune.ffadapt", adaptPick ? "1" : "0");
        } catch (e) { /* storage blocked */ }
        App.closeModal();
        // Decision 160: on the robot, the second's wait every motor start has (Esc or ABORT cancels);
        // a refusal is said beside Auto-tune, the button that opened this, until the next action.
        const robotRun = o.target !== "practice", opener = $("#auto");
        if (robotRun && !(await App.startSoon(`${moves(o.loop)} (auto-tune)`, testOf(o.loop), "ALL"))) {
          App.refuse(opener, App.cancelled().message);
          return;
        }
        const r = await App.api("/api/autotune/start", { loop: o.loop, target: o.target, surface: o.surface, gains: o.gains, shared: !!o.shared, repeats, explore: o.full ? true : exploreFirst, ff_first: ffPick, full: !!o.full, method: searchPick, levels: lvPick, until_met: untilPick, ff_adapt: adaptPick });  // needs-library: #at-start
        if (!r.ok) { App.refuse(opener, r.error || "The auto-tuner didn't start."); return; }
        show(r);
        poll();
      };
    });
  }

  // Decision 244 (Stuart 12-05: "after the auto tune I would like a popup telling me what the best options
  // are and for it to ask me to apply those constants"), and 245 ("if it detects any configuration error
  // ... alert us and correct for that in the configuration"). The robot already runs the best gains: keep
  // them live, save them to the files, or put back what it had. Each problem found comes with its file
  // fix where there is one (shown before anything is written; a deploy loads it).
  const fmtG = v => v == null ? "-" : Math.abs(v) >= 0.01 || v === 0 ? (+v).toPrecision(4).replace(/\.?0+$/, "") : (+v).toExponential(2);
  function finished(r) {
    const ch = r.changes || [], probs = r.problems || [];
    if (!ch.length && !probs.length) return;
    const blocksFF = r.ff_on_blocks && ch.some(c => c.key.startsWith("FF/"));
    App.modal(`<div class="stack at-dlg at-done"><div><h2>${r.state === "finished" ? "Auto-tune finished" : "Auto-tune stopped"}: what it found</h2>
      <p class="small">${esc(r.message || "")}</p></div>
      ${probs.length ? `<section><h3>${probs.length} problem${probs.length === 1 ? "" : "s"} to fix</h3><ul class="at-probs">${probs.map((p, i) => `<li>
        <b>${esc(p.title || "")}</b>${p.why ? `<div class="small muted">${esc(p.why)}</div>` : ""}
        ${p.fix ? `<button class="btn small" data-fix="${i}" data-tip="autotune.fix">Fix in the files…</button>` : `<span class="small muted">Needs a person: no file change fixes it.</span>`}</li>`).join("")}</ul></section>` : ""}
      ${ch.length ? `<section><h3>The best gains (the robot runs them now)</h3>
        <div class="at-gains"><table class="t small"><thead><tr><th>Gain</th><th class="num">Before</th><th class="num">Best</th></tr></thead><tbody>
        ${ch.map(c => `<tr><td class="mono">${esc(c.key)}</td><td class="num mono">${fmtG(c.before)}</td><td class="num mono"><b>${fmtG(c.after)}</b></td></tr>`).join("")}</tbody></table></div>
        ${blocksFF ? `<p class="small warn-ink">The feedforward was measured on blocks: it is kept live only, and Save leaves it out. Measure it on the floor to keep it.</p>` : ""}</section>` : ""}
      <div class="row at-foot">
        ${ch.length && r.target === "practice" ? `<span class="small muted">Practice pods: nothing to save to the robot.</span><button class="btn primary" id="at-live">Close</button>`
          : ch.length ? `<button class="btn" id="at-undo" data-tip="autotune.undo" data-needs-library>Put back what I had</button>
        <button class="btn" id="at-live" data-tip="autotune.live">Keep them live only</button>
        <button class="btn primary" id="at-keep" data-tip="autotune.save">Save to the robot's files…</button>` : `<button class="btn primary" id="at-live">Close</button>`}</div></div>`, root => {
      $$("[data-fix]", root).forEach(b => b.onclick = async () => {
        const p = probs[+b.dataset.fix];
        await App.previewAndSave(p.fix, `Fix: ${p.title}`);
      });
      $("#at-live", root).onclick = () => App.closeModal();
      const keep = $("#at-keep", root);
      if (keep) keep.onclick = () => { App.closeModal(); save(); };
      const undo = $("#at-undo", root);
      if (undo) undo.onclick = async () => {
        const values = {};
        ch.forEach(c => { if (Number.isFinite(c.before)) values[c.key] = c.before; });
        const res = await App.api("/api/gains", { values, reason: "Auto-tune: put back what it had" });  // needs-library: #at-undo
        if (res.ok) { App.closeModal(); App.toast("Put back: the robot runs the gains it had before the tune.", 6000); }
        else App.refuse(undo, res.error || res.status || "Not put back.");
      };
    });
  }

  function attach(el) {
    panel = el;
    App.api("/api/autotune").then(r => {
      carryLeft = (r && r.carry) || null;
      if (r && r.state && r.state !== "none") { show(r); if (["running", "paused"].includes(r.state)) poll(); }
    });
  }

  function poll() {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const r = await App.api("/api/autotune");
      if (r) carryLeft = r.carry || null;
      if (r && r.state) show(r);
      if (r && ["running", "paused"].includes(r.state)) poll();
      // Decision 244: the moment a tune ends, what it found and what to do with it.
      else if (r && ["finished", "stopped"].includes(r.state) && wasActive) finished(r);
      // Decision 415: what a stopped tune had reached is written as it ends: one more look for it.
      if (r && r.state === "stopped" && wasActive && !r.carry && r.target !== "practice") setTimeout(async () => {
        const x = await App.api("/api/autotune");
        if (x && x.state && !["running", "paused"].includes(x.state)) { carryLeft = x.carry || null; show(x); }
      }, 900);
      wasActive = !!(r && ["running", "paused"].includes(r.state));
    }, 500);
  }

  const CHIP = { running: "warn", paused: "warn", finished: "good", stopped: "" };
  const POD_CHIP = { tuning: "warn", done: "good", stopped: "" };
  const WORD = { running: "running", paused: "paused", finished: "finished", stopped: "stopped" };

  // Why each pod finished, each reason once with the pods it applies to.
  function reasons(pods) {
    const by = new Map();
    pods.filter(p => p.reason).forEach(p => by.set(p.reason, [...(by.get(p.reason) || []), podName(p.pod)]));
    return by.size ? `<ul class="small at-why">${[...by].map(([why, who]) =>
      `<li><b>${esc(who.length === pods.length && pods.length > 1 ? "Every pod" : who.join(", "))}:</b> ${esc(why)}</li>`).join("")}</ul>` : "";
  }

  // Decision 392: is what each pod ended on better than what it started on, past the measured noise?
  const VERDICT = { better: ["good", "better"], same: ["", "no clear gain"], worse: ["warn", "worse when rerun"], start: ["", "start kept"], unchecked: ["warn", "not checked"] };
  function verdicts(pods) {
    const got = pods.filter(p => p.verdict && VERDICT[p.verdict.result]);
    return got.length ? `<ul class="small at-why">${got.map(p => `<li><b>${esc(podName(p.pod))}:</b>
      <span class="chip ${VERDICT[p.verdict.result][0]}" data-tip="autotune.verdict">${VERDICT[p.verdict.result][1]}</span> ${esc(p.verdict.text)}</li>`).join("")}</ul>` : "";
  }

  // Decision 216 (Stuart 12-05: "I'm not sure what cycle I'm on and how long it needs to do the guessing
  // before it's done"): which part of the tune it is in, how many rounds that part has left and about how
  // long, from how long its rounds have taken so far. The advice has no fixed end: it says when it will
  // next stop and ask.
  function progress(r, active) {
    if (!active || !r.phase) return "";
    const now = r.round + 1, secs = r.round_s;
    const about = n => secs && n > 0 ? ` · about ${n * secs >= 90 ? `${Math.round(n * secs / 60)} min` : `${Math.max(5, Math.round(n * secs / 5) * 5)} s`}` : "";
    // Decision 268: a round is every driving level, the runs of each (3 levels x 3 runs = 9).
    const nLv = (r.levels || []).length || 1, runs = nLv * (r.repeats || 1);
    const each = runs > 1 ? ` (each round is ${nLv > 1 ? `${nLv} driving levels × ${r.repeats || 1} run${(r.repeats || 1) > 1 ? "s" : ""} = ` : ""}${runs} runs${secs ? `, about ${Math.round(secs)} s` : ""})` : secs ? ` (about ${Math.round(secs)} s a round)` : "";
    const lvNow = r.level_now != null && LEVEL_WORD[r.level_now] ? ` <span class="chip info" data-tip="autotune.level.${LEVEL_KEY[r.level_now]}" data-tip-live>now: ${LEVEL_WORD[r.level_now].toLowerCase()}</span>` : "";
    let text;
    // Decision 261: the measuring stages (feedforward, backlash, slip, spin, straight) run a set count.
    if (["feedforward", "backlash", "measure"].includes(r.phase)) {
      const n = Math.min(now, r.max_rounds);
      text = `<b>${r.phase === "feedforward" ? "Measuring the feedforward" : "Measuring"}: run ${n} of ${r.ff_adapt ? "up to " : ""}${r.max_rounds}</b>${about(r.max_rounds - n + 1)} left${r.phase === "feedforward" ? "; each wheel keeps the median of them" : ""}.`;
    } else if (r.phase === "explore" && r.explore_total) {
      const at = Math.min(r.explore_total, Math.max(1, r.explore_total - r.explore_left));
      text = `<b>Exploring: round ${at} of ${r.explore_total}</b>${about(r.explore_total - at + 1)} left, then it follows the advice from the best of them${each}.`;
    } else if (r.phase === "check") {
      text = `<b>Checking the best gains against the starting ones: ${r.check_total - r.check_left + 1} of ${r.check_total}</b>${about(r.check_left)} left${each}.`;
    } else if (r.phase === "noise") {
      text = `<b>Measuring how much rounds differ: round ${now}</b> on the starting gains${each}.`;
    } else {
      const word = r.phase === "search" ? "Searching around the best gains" : r.phase === "smart" ? "Smart search, learning from every round" : "Following the advice";
      const ask = r.next_check ? `; it stops and asks at round ${r.next_check}${about(r.next_check - now + 1)}` : "";
      text = `<b>${word}: round ${now}</b>, until every pod meets its goals${ask}${each}.`;
    }
    // Decision 261: its card explains the method this phase uses, and links that lesson.
    const ph = ["explore", "search", "smart", "advice", "feedforward", "backlash", "measure", "noise", "check"].includes(r.phase) ? r.phase : "advice";
    return `<p class="small at-prog" data-tip="autotune.progress.${ph}" data-tip-live>${text}${lvNow}</p>`;
  }

  function show(r) {
    last = r;
    if (!panel) return;
    if (!r || r.state === "none") { panel.hidden = true; return; }
    panel.hidden = false;
    const active = ["running", "paused"].includes(r.state);
    // Decision 261 (Stuart 12-07: "tool tips and explanations for the scores"): each round's score is
    // its own hover card: how its points were earned, goal by goal, and the runs it averaged.
    const roundWhy = x => {
      if (x.score == null) return x.advice || "A measuring round: it has no score.";
      const T = (x.goals || []).map(([name, value, target, met, lib, unit]) => ({ name, value, target, met, lower_is_better: lib, unit }));
      const runs = (x.scores || []).filter(v => v != null);
      // Decision 268: a round over the driving levels says each level's score (its runs in brackets); the
      // goals explained are the worst level's, the one whose advice it follows.
      const lv = (x.levels || []).filter(q => q && q.level != null);
      if (lv.length > 1) {
        const worst = lv.find(q => q.level === x.advice_level) || lv[0];
        const each = lv.map(q => `${LEVEL_WORD[q.level]} ${q.score == null ? "no score" : q.score}${(q.scores || []).filter(v => v != null).length > 1 ? ` (${q.scores.filter(v => v != null).join(", ")})` : ""}`).join(", ");
        return [`Round ${x.round}, ${lv.length} driving levels: ${each}; the round scores their average, 99 at most until every level meets every goal`,
          `Worst, ${LEVEL_WORD[worst.level].toLowerCase()}: ${Learn.scoreWhy(T, worst.score)}`, x.clipped ? "Clipped by the battery: not counted" : "",
          x.advice ? `Next: ${x.advice}` : ""].filter(Boolean).join(". ").replace(/\.\./g, ".");
      }
      return [`Round ${x.round}${lv.length === 1 ? `, ${LEVEL_WORD[lv[0].level].toLowerCase()}` : ""}${runs.length > 1 ? `, the average of ${runs.length} runs (${runs.join(", ")})` : ""}`,
        Learn.scoreWhy(T, x.score), x.clipped ? "Clipped by the battery: not counted" : "",
        x.advice ? `Next: ${x.advice}` : ""].filter(Boolean).join(". ").replace(/\.\./g, ".");
    };
    const scores = p => p.rounds.length ? p.rounds.map((x, i) => `${i ? " → " : ""}<span class="at-score" tabindex="0" data-tip="autotune.round" data-tip-live data-tip-now="${esc(roundWhy(x))}">${x.score == null ? "ff" : x.score}</span>`).join("") : "–";
    const html = `<div class="row spread">
        <h3 data-tip="autotune.panel" data-tip-live>${r.full ? "Tune everything" : `Auto-tune: ${esc(NAME[r.loop] || r.loop)}`}${r.target === "practice" ? " (practice pods)" : ""}</h3>
        <span class="chip ${CHIP[r.state] || ""}">${esc(WORD[r.state] || r.state)} · round ${Math.min(r.round + (active ? 1 : 0), r.max_rounds)}${r.check_every ? "" : ` of ${r.max_rounds}`}${(r.levels || []).length > 1 ? ` · ${r.levels.length} levels × ${r.repeats || 1} run${(r.repeats || 1) > 1 ? "s" : ""}` : r.repeats > 1 ? ` · average of ${r.repeats} runs` : ""}${r.explore ? " · explored first" : ""}</span></div>
      ${r.full ? `<ol class="small at-stages" data-tip="autotune.stages" data-tip-live>${(r.stages || []).map((s, i) => `<li class="${i === r.stage && active ? "now" : ""}"><b>${esc(s.title)}</b> <span class="chip ${s.state === "done" ? "good" : s.state === "running" ? "info" : s.state === "stopped" ? "warn" : ""}">${esc(s.state)}</span>${s.summary ? ` <span class="muted">${esc(s.summary)}</span>` : ""}</li>`).join("")}</ol>` : ""}
      ${progress(r, active)}
      <p class="small ${r.state === "paused" ? "warn-ink" : ""}">${esc(r.message || "")}</p>
      <table class="t small at-pods"><thead><tr><th>Pod</th><th data-tip="autotune.scores" data-tip-live>Score each round</th><th data-tip="autotune.now" data-quiet data-tip-live>Now</th></tr></thead><tbody>
        ${r.pods.map(p => `<tr><td>${esc(podName(p.pod))}</td><td class="mono">${scores(p)}</td>
          <td><span class="chip ${POD_CHIP[p.status] || ""}">${p.status === "tuning" ? "tuning" : p.status === "done" ? "done" : "stopped"}</span></td></tr>`).join("")}</tbody></table>
      ${reasons(r.pods)}
      ${active ? "" : verdicts(r.pods)}
      ${(r.notes || []).length ? `<div class="callout info small">${r.notes.map(esc).join("<br>")}</div>` : ""}
      <div class="row">
        ${r.state === "paused" ? `<button class="btn ${r.target !== "practice" ? "moves" : "primary"}" id="at-continue" data-tip="autotune.continue" ${r.target !== "practice" ? "data-needs-library" : ""}>${r.target !== "practice" ? `Continue: ${moves(r.loop)}` : "Continue"}</button>` : ""}
        ${r.can_check ? `<button class="btn ${r.target !== "practice" ? "moves" : ""}" id="at-finish" data-tip="autotune.finish" ${r.target !== "practice" ? "data-needs-library" : ""}>Check and finish</button>` : ""}
        ${active ? `<button class="btn" id="at-stop" data-tip="autotune.stop">Stop</button>` : ""}
        ${!active && r.state === "stopped" && r.carry && r.target !== "practice" ? `<button class="btn" id="at-again" data-tip="autotune.carry" data-tip-live data-tip-now="${esc(carryWhy(r.carry))}">${esc(r.carry.short)}…</button>` : ""}
        ${!active && r.target !== "practice" && Object.keys(r.best_gains || {}).length ? `<button class="btn primary" id="at-save" data-tip="autotune.save">Save these gains…</button>` : ""}
        ${!active ? `<button class="btn" id="at-close" data-tip="autotune.close">Close</button>` : ""}</div>`;
    if (panel._h !== html) {
      panel._h = html;
      panel.innerHTML = html;
      const b = id => $(id, panel);
      const go = (id, finish) => async () => {
        // On the robot the wheels move again: the second's wait first (decision 160).
        const c = b(id);
        if (r.target !== "practice" && !(await App.startSoon(`${moves(r.loop)} (auto-tune)`,
          testOf(r.loop), "ALL"))) { App.refuse(c, App.cancelled().message); return; }
        App.api("/api/autotune/continue", { practice: r.target === "practice", finish }).then(poll);  // needs-library: #at-continue, #at-finish
      };
      if (b("#at-continue")) b("#at-continue").onclick = go("#at-continue", false);
      if (b("#at-finish")) b("#at-finish").onclick = go("#at-finish", true);
      if (b("#at-stop")) b("#at-stop").onclick = () => App.api("/api/autotune/stop", {}).then(poll);
      // Decision 415: the walkthrough again (its checks first), where Carry on sits beside Start.
      if (b("#at-again")) b("#at-again").onclick = () => {
        const c = r.carry;
        open(lastOpen && carryFor(lastOpen) ? lastOpen
          : { loop: c.full ? "drive" : c.loop, full: c.full, ffFirst: c.full ? true : undefined, target: "robot", shared: c.shared, gains: null });
      };
      if (b("#at-close")) b("#at-close").onclick = () => { panel.hidden = true; panel._h = ""; };
      if (b("#at-save")) b("#at-save").onclick = save;
    }
  }

  // The robot now runs each pod's best gains: save those, this loop's own for every pod.
  async function save() {
    if (!last) return;
    if (last.full) {
      // Decision 238: every stage's best: steering and drive, each pod's own, the shared ramps and filters,
      // and the feedforward when the floor stage measured it.
      const fk = last.ff_floor ? App.modules().map(m => `FF/${m}/`) : [];
      // Decision 306: heading correction too, when this tune turned it on (straight line and heading PID passed).
      const keys = [...App.modules().flatMap(m => [`Pod/${m}/Steer/`, `Pod/${m}/Drive/`]), ...fk, "Steer/", "Drive/", "Heading/k",
        ...(last.heading_on ? ["Heading/Enabled"] : [])];
      if (!last.ff_floor) App.toast("Saving the PID: the feedforward is kept from the floor stage, which didn't run.", 8000);
      await App.previewAndSave({ kind: "gains", keys }, "Save every stage's tuned gains");
      return;
    }
    if (last.loop === "heading") {
      // Decision 305: the heading PID, to controllerproperties.json.
      await App.previewAndSave({ kind: "gains", keys: ["Heading/k"] }, "Save the auto-tuned heading PID");
      return;
    }
    const L = last.loop === "steer" ? "Steer" : "Drive";
    // Each pod's own, and the settings they share that the tuner may have changed for all of them.
    // A Whole drive train tune (decision 180) changed the shared gains: those, and each wheel's feedforward.
    // Decision 236: feedforward measured on blocks (free wheels) is live only: never saved from here.
    const ff = last.loop === "drive" && !last.ff_on_blocks;
    const keys = last.shared ? [`${L}/`, ...(ff ? ["FF/"] : [])]
      : [...App.modules().flatMap(m => [`Pod/${m}/${L}/`, ...(ff ? [`FF/${m}/`] : [])]),
        `${L}/RampS`, ...(last.loop === "drive" ? ["Drive/Vel"] : [])];
    if (last.ff_on_blocks) App.toast("Saving the PID only: the feedforward was measured on blocks. Measure it on the floor to keep it.", 8000);
    await App.previewAndSave({ kind: "gains", keys }, `Save the auto-tuned ${NAME[last.loop]} gains`);
  }

  return { open, attach, state: () => last };
})();
