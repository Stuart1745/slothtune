// Tune drive train tab: run a test, see it, read the advice, try the suggestion, compare, save.
"use strict";

const Tune = (() => {
  const root = $("#tab-tune");
  const LOOPS = {
    steer: { label: "Steering", test: "steer_step", practice: true,
      blurb: "How fast and how precisely each wheel turns to the angle it is told. Run it on blocks first, then on the floor: the robot does not drive, the wheels only turn in place, and carpet is where the real numbers come from." },
    slip: { label: "Slip current", test: "slip", practice: true,
      blurb: "Finds the drive current where each wheel starts to slip on this carpet, so the current limit can sit just below it instead of at a datasheet number. Front bumper flat against a solid wall, every wheel pointing into it. The push ramps up until each wheel breaks loose; each is cut the moment it slips, and the tool recommends a limit." },
    ff: { label: "Feedforward", test: "drive_ff", practice: true,
      blurb: "Measures, per module, the voltage it takes to start moving (kS), to hold each speed (kV) and to accelerate (kA). The biggest single step to a tight drivetrain. Floor for real numbers; blocks finds a binding module." },
    drive: { label: "Drive speed", test: "drive_step", practice: true,
      blurb: "How well each wheel holds the speed it is told, once the feedforward is measured. On blocks it only checks direction and delay; tune it on the floor, where the wheel carries the robot." },
    spin: { label: "Spin", test: "spin", practice: false,
      blurb: "Spins in place both ways and compares command, gyro and wheels. Finds an inverted gyro and wrong module positions." },
    straight: { label: "Straight line", test: "straight", practice: false,
      blurb: "Drives a measured line with no heading correction and stops at the far end. Scores against a tape measure from your start mark, or AprilTags in view at both ends." },
    // Decision 305 (Stuart 12-10): YAGSL's heading PID, the one heading correction holds the heading with.
    heading: { label: "Heading", test: "heading", practice: true,
      blurb: "YAGSL's heading PID: what heading correction holds the robot's heading with while it drives. The robot drives out about 10 ft and back; a second into each leg the heading it holds jumps 10°, and this shows how quickly and cleanly it turns to it. On the floor, 10 ft clear ahead." },
    // Decision 198 (Stuart 12-04): the drive gearboxes' backlash, on the floor.
    backlash: { label: "Drive backlash", test: "drive_backlash", practice: false,
      blurb: "On the floor: pushes each drive motor gently one way, then the other, the diagonals against each other so nothing moves. Too little to move the robot, so each motor turns only through its gearbox's slack: the backlash, at the wheel and at the motor." },
  };
  const GAINS = {
    // The unit lines in plain words (UX review): "output" is the SPARK's duty cycle, 1 being full; "off"
    // is the error. Each PID gain's line says first what it does, for a first-year student (UX 154),
    // then its unit. Each gain's tip and lesson carry the rest.
    steer: [["Steer/kP", "kP", "pulls to the target: output per degree off"], ["Steer/kI", "kI", "fixes a miss that stays: per degree off, each ms"],
            ["Steer/kD", "kD", "brakes the swing: per degree changed in 1 ms"], ["Steer/IZone", "IZone", "degrees: kI only works this close"],
            ["Steer/RampS", "Ramp", "seconds to full output"]],
    // A fourth entry marks a gain per m/s: the box keeps the code's number, and the unit line also gives
    // the same gain in these ft/s words (decision 143).
    drive: [["Drive/kP", "kP", "pulls to the target: output per m/s off", "per ft/s"], ["Drive/kI", "kI", "fixes a miss that stays: per m/s off, each ms", "per ft/s, each ms"],
            ["Drive/kD", "kD", "brakes the swing: per m/s changed in 1 ms", "per ft/s change in 1 ms"], ["Drive/RampS", "Ramp", "seconds to full output"],
            ["Drive/VelPeriodMs", "Speed window", "ms (0 = YAGSL's: 10 ms on a SPARK Flex; 8 or more to change live)"],
            ["Drive/VelDepth", "Speed averaging", "samples (0 = YAGSL's: 2 on a SPARK Flex)"]],
    chassis: [["Chassis/AngVelCoeff", "Skew correction", "seconds (usually -0.15 to 0.15; the robot takes ±0.3)"],
              ["EncoderSync/Enabled", "Encoder auto-sync", "1 = on"],
              ["EncoderSync/DeadbandDeg", "Sync deadband", "degrees"]],
    // Decision 305: YAGSL multiplies the PID's output by the robot's top turn speed, so kP is a share of it.
    heading: [["Heading/kP", "kP", "turns it back: share of top turn speed per radian off"],
              ["Heading/kI", "kI", "fixes a lean that stays: per radian off, each second"],
              ["Heading/kD", "kD", "brakes the swing: per radian per second"],
              ["Heading/Enabled", "Heading correction", "1 = on: holds the heading while it drives"]],
  };
  const COLORS = ["--s0", "--s1", "--s2", "--s3"];

  let loop = "steer", target = "robot", surface = "floor", module = "ALL";
  // Decisions 266-269 (Stuart 12-07: "check for both small light changes normal driving and flat out driving"):
  // every leveled test runs at the driving level picked, "all" (the default) runs gentle, normal and flat out
  // one after another and the report shows each. Remembered per browser.
  const LEVELED_LOOPS = ["steer", "drive", "spin", "straight"];
  const LEVEL_WORD = ["Gentle", "Normal", "Flat out"], LEVEL_KEY = ["gentle", "normal", "flat_out"];
  let level = "all", levelDocs = null;
  try { level = localStorage.getItem("slothtune.tune.level") || "all"; } catch (e) { /* storage blocked */ }
  if (!["all", "0", "1", "2"].includes(level)) level = "all";
  // Each pod first: one pod's steer motor, then its drive motor, each with that pod's own gains.
  // Then the whole drive train: all pods together on the gains they share, and the chassis tests.
  let stage = "pod", pod = "FL";
  const STAGE_LOOPS = { pod: ["steer", "drive"], whole: ["steer", "drive", "ff", "slip", "backlash", "spin", "straight", "heading"] };
  const POD_LABEL = { steer: "Steer motor", drive: "Drive motor" };
  const WHOLE_LABEL = { steer: "All pods: steering", drive: "All pods: drive speed" };
  const POD_BLURB = {
    steer: "This pod's steering motor on its own: the other pods hold still. Tune it until it meets every goal, then the next pod. The gains here are this pod's own; when every pod wants the same, Use on every pod.",
    drive: "This pod's drive motor. The test runs all four wheels (on the floor the robot rolls on all of them), and this shows this pod's response, judged on its own, and changes this pod's gains only.",
  };
  const PODS = { FL: "Front left", FR: "Front right", BL: "Back left", BR: "Back right" };
  const podName = () => App.modules().find(m => abbr(m) === pod) || pod;
  // A shared PID name as the chosen pod's own, on the robot in the Each pod stage.
  const PODDED = /^(Steer|Drive)\/(kP|kI|kD|IZone)$/;
  const podify = k => stage === "pod" && target !== "practice" && PODDED.test(k) ? `Pod/${podName()}/${k}` : k;
  const podifyAll = vals => Object.fromEntries(Object.entries(vals).map(([k, v]) => [podify(k), v]));
  let edits = {}, practiceGains = null, current = null, compare = null, zoom = null;
  let xmod = 0, whatIf = { values: {}, pred: null, seq: 0 }, predTimer = null, stepSel = null;
  // With the whole run in view, only what needs attention is marked; pick a step to see it all.
  const ALARMS = new Set(["saturation", "current_limit", "ramp_rate", "overshoot", "oscillation", "steady_state_error"]);
  // Sliders in the "what if" panel: gain key, lesson, the slider's top end when the gain is 0.
  const XGAINS = {
    steer: [["Steer/kP", "kP", 0.08], ["Steer/kD", "kD", 2.0], ["Steer/kI", "kI", 0.0005], ["Steer/IZone", "iZone", 10]],
    drive: [["Drive/kP", "kP", 0.3], ["FF/{m}/kS", "kS", 0.5], ["FF/{m}/kV", "kV", 4.0]],
  };
  const NOTE_LABEL = { dead_time: "dead time", saturation: "flat out", current_limit: "current limit", oscillation: "ringing",
                       overshoot: "overshoot", steady_state_error: "left", rise_time: "rise", kP: "P max", kD: "D brakes",
                       feedforward: "FF share", ramp_rate: "ramp" };
  const learnKey = key => /kP$/.test(key) ? "kP" : /kI$/.test(key) ? "kI" : /kD$/.test(key) ? "kD" : /IZone$/.test(key) ? "iZone"
    : /RampS$/.test(key) ? "ramp_rate" : /VelPeriodMs|VelDepth/.test(key) ? "velocity_filter" : /kS$/.test(key) ? "kS"
    : /kV$/.test(key) ? "kV" : /kA$/.test(key) ? "kA" : /EncoderSync/.test(key) ? "encoder_sync" : null;
  // The tip for each gain box.
  const gainTip = key => /kP$/.test(key) ? "kP" : /kI$/.test(key) ? "kI" : /kD$/.test(key) ? "kD" : /IZone$/.test(key) ? "iZone"
    : /RampS$/.test(key) ? "ramp" : /VelPeriodMs/.test(key) ? "velwindow" : /VelDepth/.test(key) ? "veldepth"
    : /kS$/.test(key) ? "kS" : /kV$/.test(key) ? "kV" : /kA$/.test(key) ? "kA" : /AngVelCoeff/.test(key) ? "skew"
    : /EncoderSync\/Enabled/.test(key) ? "sync" : "syncdb";
  // A gain by the name its box shows: "Ramp", "FL kV".
  const GAIN_LABEL = Object.fromEntries(Object.values(GAINS).flat().map(([k, l]) => [k, l]));
  const gainName = k => GAIN_LABEL[k] || k.replace(/^FF\/(\w+)\/(k[SVA])$/, (_, m, g) => `${abbr(m)} ${g}`);
  const num = v => v == null || !isFinite(v) ? "–" : String(+(+v).toPrecision(4));
  // A goal's number: a time (unit "s") under a second in ms, longer in seconds (decision 97).
  const goalNum = (t, v) => t.unit !== "s" || v == null || !isFinite(v) ? num(v)
    : Math.abs(v) < 1 ? `${Math.round(v * 1000)} ms` : `${num(v)} s`;
  // The gains a test uses: a steering run's "what changed" is about steering gains only.
  const USES = { steer_step: ["Steer/"], drive_step: ["Drive/", "FF/"], drive_ff: ["FF/", "Drive/"], slip: ["Drive/"], drive_backlash: [],
                 spin: ["Chassis/", "EncoderSync/", "Steer/"], straight: ["Chassis/", "EncoderSync/", "Steer/", "Drive/", "FF/"] };
  const uses = (test, k) => (USES[test] || [""]).some(p => k.startsWith(p));
  const gainDiff = (test, a, b) => [...new Set([...Object.keys(a), ...Object.keys(b)])]
    .filter(k => uses(test, k) && num(a[k] || 0) !== num(b[k] || 0));
  // 12-hour time from a run's stamp, "20261012-211051" -> "9:10 PM". Decision 215 (Stuart 12-05: a
  // 12-03 run's stop read as today's): a run from another day says its day first, "12-03 5:50 PM".
  function clock(stamp) {
    const m = /(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)/.exec(stamp || "");
    if (!m) return "";
    const h = +m[4], d = new Date();
    const today = +m[1] === d.getFullYear() && +m[2] === d.getMonth() + 1 && +m[3] === d.getDate();
    return `${today ? "" : `${+m[2]}-${m[3]} `}${h % 12 || 12}:${m[5]} ${h < 12 ? "AM" : "PM"}`;
  }
  // Decision 160: before the first run the graph's place shows what a run's graph will show (the step
  // response lesson's own drawing and caption), at the size the column has, not an empty column.
  const STEP = Learn.L.step_response;
  const stepFig = STEP && STEP.figure ? `<figure class="tune-empty-fig"><img src="${esc(STEP.figure.src)}" alt="${esc(STEP.figure.alt)}">
      <figcaption class="row small muted"><span>${esc(STEP.figure.caption)}</span>${Learn.chips(["step_response"])}</figcaption></figure>` : "";

  root.innerHTML = `
    <div class="tune">
      <div class="panel tune-bar">
        <!-- Decision 156: four decisions, each under its own name (What, Which pod, Run on, Steps), not
             eleven loose choices in one row. Every option and the [ ] pod keys are as they were. -->
        <div class="row tune-picks" data-tip-clear>
          <div class="tune-group" role="group" aria-labelledby="lbl-what"><span class="tg-l" id="lbl-what">What</span>
            <div class="seg" id="stageseg" role="radiogroup" aria-label="What to tune"><button data-stage="pod" data-tip="tune.stage.pod">Each pod</button><button data-stage="whole" data-tip="tune.stage.whole">Whole drive train</button></div>
            <div class="seg" id="loopseg" role="radiogroup" aria-label="Test">${Object.entries(LOOPS).map(([k, v]) => `<button data-loop="${k}" data-tip="tune.loop.${k}">${v.label}</button>`).join("")}</div></div>
          <div class="tune-group" id="podgroup"><span class="tg-l" id="lbl-pod" aria-hidden="true">Which pod</span>
            <div class="seg" id="podseg" role="radiogroup" aria-label="Which pod (keys [ and ] step through them)">${Object.entries(PODS).map(([k, v]) => `<button data-pod="${k}" data-tip="tune.pod" aria-keyshortcuts="[ ]">${v}</button>`).join("")}</div></div>
          <div class="tune-group"><span class="tg-l" id="lbl-target">Run on</span>
            <div class="seg" id="targetseg" role="radiogroup" aria-labelledby="lbl-target"><button data-t="robot" data-tip="tune.target.robot">Robot (not connected)</button><button data-t="practice" data-tip="tune.target.practice">Practice pod</button></div>
            <span class="row" id="surfacerow"><span class="small muted" id="lbl-surf">on</span>
              <span class="seg" id="surfseg" role="radiogroup" aria-label="Practice surface"><button data-s="floor" data-tip="tune.surface.floor">Floor</button><button data-s="blocks" data-tip="tune.surface.blocks">Blocks</button></span></span></div>
          <!-- Decision 246 (Stuart 12-05): Tune everything is its own button, beside the choices, not under Run. -->
          <!-- Decision 250 (12-05: Auto-tune PIDF was taken for it): filled, and it says what it does. -->
          <button class="btn primary" id="tuneall" data-tip="tune.all" data-test-lock>Tune everything (feedforward → drive → steering)…</button>
          <div class="tune-group" id="modrow"><label class="row" data-tip="tune.level"><span class="tg-l">Driving</span> <select id="level"><option value="all">All three levels</option><option value="0">Gentle</option><option value="1">Normal</option><option value="2">Flat out</option></select></label></div>
        </div>
        <p class="hint" id="blurb"></p>
        <div id="tune-faults"></div>
        <!-- Decision 194: a pod whose two steering encoders stay apart while it sits still, whatever the test. -->
        <p id="enc-warn" class="callout warn small" role="status" hidden></p>
      </div>
      <div class="tune-col tune-left">
        <div class="panel">
          <div class="row spread"><h2 class="h-sub" data-tip="tune.gains">Gains</h2><span class="hint" id="gainsrc"></span></div>
          <div class="gains" id="gains" data-tip-side></div>
          <!-- Decision 187: what this loop is tuned against: its motor's current limit, its ramp and the goals they set. -->
          <p id="tunes-against" class="small muted" hidden></p>
          <div id="podcmp" class="small" hidden></div>
          <div class="row">
            <button class="btn" id="apply" data-tip="tune.apply" data-test-lock data-key-apply aria-keyshortcuts="Control+Shift+Enter">Apply live</button>
            <button class="btn" id="revert" data-tip="tune.revert" data-test-lock>Revert</button>
            <button class="btn" id="save" data-tip="tune.save">Save…</button>
            <label class="row small" id="autosend-wrap" data-tip="tune.autosend"><input type="checkbox" id="autosend"> Send as I type</label>
          </div>
          <div id="needs"></div>
          <!-- Decision 235 (Stuart 12-05, 1536x695: "still having to scroll to start the feed forward test"):
               Run and Auto-tune stay at the foot of the window while the gains above them scroll. -->
          <div class="row run-row"><button class="btn primary" id="run" aria-describedby="needs" data-tip="tune.run" data-test-lock data-key-run aria-keyshortcuts="Control+Enter">Run</button>
            <button class="btn" id="auto" data-tip="tune.auto" data-test-lock hidden>Auto-tune…</button></div>
          <!-- Decisions 192, 195, 197: the steering encoders, folded to one line that says how they stand
               (auto-sync, the warning line, the backlash); opened, auto-sync, the lines, the live gaps and
               the backlash with its suggestions. Below Run: set once, Run is pressed every time. The
               warning itself is in the bar at the top, folded or not. -->
          <details id="syncrow" class="small sync-row" hidden>
            <summary data-tip="tune.encoders"><b>Encoders</b> <span id="sync-sum" class="muted"></span></summary>
            <div class="row">
              <label class="row" data-tip="tune.sync"><input type="checkbox" id="sync-on" data-needs-library> <span><b>Auto-sync</b></span></label>
              <label class="row" data-tip="tune.syncdb"><span>past</span><input type="number" id="sync-db" class="sync-db" step="0.25" min="0.25" max="10" aria-label="Auto-sync deadband, degrees" data-needs-library><span>°</span></label>
              <label class="row" data-tip="tune.encwarn"><span>warn past</span><input type="number" id="enc-warn-deg" class="sync-db" step="0.1" min="0.2" max="10" aria-label="Warn when the steering encoders are apart past, degrees"><span>°</span></label>
            </div>
            <div id="sync-gap" class="muted"></div>
            <div id="sync-bl" class="muted" hidden></div>
          </details>
        </div>
        <details class="panel" id="history-panel" open>
          <summary><h2 class="h-sub" data-tip="tune.history">Earlier runs</h2></summary>
          <div id="history" class="small"></div>
        </details>
      </div>
      <div class="tune-col tune-plots">
        <div class="panel">
          <div class="row spread" style="align-items:flex-start">
            <div><h2 id="res-title" data-tip="tune.title" data-quiet>No run yet</h2><div class="small muted mono" id="res-file"></div>
              <p class="res-flags small warn-ink" id="res-flags" role="note" hidden></p>
              <div class="row small lvl-strip" id="lvl-strip" role="radiogroup" aria-label="Driving levels of this run" hidden></div></div>
            <div class="row">
              <label class="row small" id="cmp-wrap" data-tip="tune.cmp" data-quiet hidden><input type="checkbox" id="cmp" checked> overlay the run before</label>
              <button class="btn small" id="export" data-tip="tune.export" data-quiet hidden>Export</button>
            </div>
          </div>
          <div id="practice-flag" class="practice-flag" hidden>Practice pod: a model of a MAXSwerve module, not your robot.</div>
          <div id="empty-run" class="empty-state"><p><b>Start here.</b> No run yet. The practice pod is a model of one MAXSwerve module: nothing moves, so it's the place to learn what each gain does before touching the robot.</p>
            <div class="row"><button class="btn primary" id="try-practice" data-tip="tune.try-practice" data-test-lock>Try the practice pod</button></div>
            ${stepFig}</div>
          <!-- Decision 157: while a drive-train test runs, its place shows it live (paintLive). -->
          <div id="live-run" class="stack" hidden>
            <p class="small" id="live-head"><b class="live-dot">Live</b> <span id="live-what"></span></p>
            <div class="plotwrap"><canvas class="plot" id="live-plot" role="img" aria-label="Live: the setpoint and what each tested pod is doing"></canvas></div>
          </div>
          <div id="run-view" class="stack" hidden>
            <div class="plotwrap"><canvas class="plot" id="plot" role="img" aria-label="The setpoint and what the mechanism did" aria-describedby="story"></canvas></div>
            <div class="steps" id="steps" role="group" aria-label="Zoom to a step"></div>
            <div id="explain-head" class="row spread" hidden>
              <h3>What the controller <span class="term" tabindex="0" data-learn="error">saw</span> and <span class="term" tabindex="0" data-learn="control_effort">did</span></h3>
              <label class="row small" data-tip="tune.xmod">Module <select id="xmod"></select></label>
            </div>
            <div class="plotwrap" id="plot2wrap" hidden><canvas class="plot short" id="plot2" role="img" aria-label="The controller's output, split into its parts, in volts"></canvas></div>
            <p class="hint" id="explain-hint" hidden>Volts, so the parts add up. <span class="if-mouse">Hover the graph to read every part at that moment (click to pin it); drag across it to <span class="term" tabindex="0" data-learn="measure_graph">measure</span> a stretch; hover a shaded area or a marker</span><span class="if-touch">Tap the graph to read every part at that moment; drag along it to <span class="term" tabindex="0" data-learn="measure_graph">measure</span> a stretch; tap a shaded area or a marker</span> to learn what is happening there.</p>
            <details id="metrics-wrap" hidden><summary data-tip="tune.metrics" data-quiet>Every step, in numbers</summary><div class="tblwrap" id="metrics"></div></details>
          </div>
        </div>
      </div>
      <div class="tune-col tune-right">
        <div class="panel at-panel" id="autotune" hidden></div>
        <div id="next-step" class="next-step" hidden></div>
        <!-- While a test runs, the last run's verdict and advice step aside: beside the live trace they
             read as this run's (decision 157 follow-up). -->
        <p id="live-side" class="small muted" hidden>This run's goals and advice appear here when it ends.</p>
        <!-- The advice, the prediction and the story take turns in one pane. -->
        <div class="panel panes" id="panes" hidden>
          <div class="seg" id="paneseg" role="radiogroup" aria-label="Show">
            <button data-pane="report" data-tip="tune.pane.report">Goals and advice</button>
            <button data-pane="whatif" data-tip="tune.whatif">What if…</button>
            <button data-pane="story-panel" data-tip="tune.story">What this run shows</button>
            <button data-pane="response" data-tip="tune.pane.response">Response</button></div>
          <div class="pane" id="report" hidden></div>
          <div class="pane" id="whatif" hidden>
            <div class="row spread"><span class="small"><span class="term" tabindex="0" data-learn="what_if">What if…</span></span><span class="small" id="wi-quality"></span></div>
            <div class="row"><button class="btn" id="wi-use" data-tip="tune.wi-use">Put these in the gains box</button><button class="btn" id="wi-reset" data-tip="tune.wi-reset">Back to the run's gains</button></div>
            <p class="hint">Drag a gain: the "what if" line on the top graph becomes the prediction for this same run with the new value.</p>
            <div id="wi-sliders" class="wi-sliders"></div>
            <div id="wi-table" class="tblwrap"></div>
          </div>
          <div class="pane" id="story-panel" hidden>
            <h3 id="story-head" class="sr" data-quiet>What this run shows</h3>
            <ol id="story" class="story small"></ol>
          </div>
          <!-- Decision 412 (optional): a steering step test read as a second-order answer. Read only when opened. -->
          <div class="pane" id="response" hidden></div>
        </div>
      </div>
    </div>`;

  // ---------------------------------------------------------------- the pane on the right
  // Goals and advice, What if, and the story take turns. Each tool code shows or hides its pane as
  // before ([hidden] = nothing to show); this picks which of the available ones is in view.
  let pane = "report";
  function paintPanes() {
    const box = $("#panes", root), ids = ["report", "whatif", "story-panel", "response"];
    const has = Object.fromEntries(ids.map(id => [id, !$("#" + id, root).hidden]));
    // A live run: the last run's advice steps aside. Written only on change: this runs from a watcher on
    // [hidden], and writing the same value again is a change it sees, so it would call itself forever.
    setHidden(box, liveOn || !ids.some(id => has[id]));
    if (!has[pane]) pane = ids.find(id => has[id]) || "report";
    ids.forEach(id => $("#" + id, root).classList.toggle("sel", id === pane));
    $$("#paneseg button", root).forEach(b => {
      const on = b.dataset.pane === pane;
      b.disabled = !has[b.dataset.pane];
      b.classList.toggle("on", on);
    });
    App.paintRadios($("#paneseg", root).parentNode);
  }
  function showPane(id) { pane = id; paintPanes(); paintResponse(); }

  // Decision 412: the second-order reading of a steering step test. Offered for a saved steering run,
  // and read only while its pane is the one in view (fitting the steps takes the server a moment).
  let responseFor = "";
  function paintResponse() {
    const el = $("#response", root);
    const on = !!(current && current.test === "steer_step" && current._file);
    setHidden(el, !on);
    if (!on) { responseFor = ""; el.innerHTML = ""; return; }
    const q = { file: current._file, pod: stage === "pod" ? podName() : "" };
    const want = `${q.file}|${q.pod}`;
    if (pane !== "response" || responseFor === want) return;
    responseFor = want;
    Response.paint(el, q, { use: values => {
      Object.assign(edits, podifyAll(values));
      paintGains();
      App.toast(target === "practice" ? "In the gains box. Press Use these, then Run, to see what it does." : "In the gains box. Apply live and Run to see what the robot really does.", 6000);
    } });
  }
  $$("#paneseg button", root).forEach(b => b.onclick = () => showPane(b.dataset.pane));
  new MutationObserver(paintPanes).observe($("#panes", root), { attributes: true, attributeFilter: ["hidden"], subtree: true });

  // ---------------------------------------------------------------- gains
  function liveGains() {
    if (target === "practice") {
      if (!practiceGains) practiceGains = fromFiles();
      return practiceGains;
    }
    return App.gains();
  }

  function fromFiles() {
    const L = App.lint || {}, p = L.pidf || {}, ph = L.physical || {}, tune = L.slothtune || {};
    const g = {
      "Steer/kP": (p.angle || {}).p || 0.01, "Steer/kI": (p.angle || {}).i || 0, "Steer/kD": (p.angle || {}).d || 0,
      "Steer/IZone": (p.angle || {}).iz || 0, "Steer/RampS": (ph.rampRate || {}).angle || 0,
      "Drive/kP": (p.drive || {}).p || 0.002, "Drive/kI": (p.drive || {}).i || 0, "Drive/kD": (p.drive || {}).d || 0,
      "Drive/RampS": (ph.rampRate || {}).drive || 0,
      "Drive/VelPeriodMs": (tune.driveVelocityFilter || {}).periodMs || 0, "Drive/VelDepth": (tune.driveVelocityFilter || {}).depth || 0,
    };
    for (const m of ["frontleft", "frontright", "backleft", "backright"]) {
      const f = (tune.driveFeedforward || {})[m] || {};
      // An unmeasured kV is left out: the practice pod then uses YAGSL's default for its motor.
      g[`FF/${m}/kS`] = f.kS || 0; if (f.kV) g[`FF/${m}/kV`] = f.kV; g[`FF/${m}/kA`] = f.kA || 0;
    }
    return g;
  }

  function fields() {
    // A shared gain in the Each pod stage says so on its unit line: the label stays short, beside its box.
    const own = list => list.map(([k, label, unit, per]) => [podify(k), label, podify(k) === k && stage === "pod" && target !== "practice" ? `${unit}, every pod` : unit, per]);
    if (loop === "steer") return own(GAINS.steer);
    if (loop === "drive") return own(GAINS.drive);
    if (loop === "slip" || loop === "backlash") return [];
    if (loop === "heading") return GAINS.heading;
    if (loop === "ff") {
      const mods = target === "practice" ? ["frontleft"] : App.modules();
      // Each line says first what the gain does, as the PID lines do (decision 160: "kS" alone meant nothing).
      return mods.flatMap(m => [[`FF/${m}/kS`, `${abbr(m)} kS`, "gets it moving: volts"], [`FF/${m}/kV`, `${abbr(m)} kV`, "holds a speed: V per m/s", "V per ft/s"],
        [`FF/${m}/kA`, `${abbr(m)} kA`, "speeds it up: V per m/s²", "V per ft/s²"]]);
    }
    return GAINS.chassis;
  }

  function paintGains() {
    const g = liveGains();
    // Decision 160: where these gains are running, by its live name ("running on the simulator").
    const src = target === "practice" ? "the practice pod's own copy" : (App.connected() ? `running on ${App.onWhat()}` : "connect to see the robot's");
    if ($("#gainsrc", root).textContent !== src) $("#gainsrc", root).textContent = src;
    const box = $("#gains", root);
    const fs = fields();
    if (!fs.length) {
      if (box._keys !== "empty:" + loop) {
        box._keys = "empty:" + loop;
        // Decision 198: the backlash test measures; its one setting is how hard it pushes.
        box.innerHTML = loop === "backlash"
          ? `<p class="hint">Nothing to tune here: it measures each drive gearbox's slack.</p>
             <label class="gain" data-tip="tune.bl-volts"><span class="gl">Push volts</span><input type="number" id="bl-volts" step="0.05" min="0.1" max="1.5" value="0.5"><span class="unit">too little to move the robot: 0.1 to 1.5</span></label>`
          : `<p class="hint">Nothing to set by hand here: the test measures the drive ${Learn.term("current_limit", "current limit")} and offers to write it to the files.</p>`;
      }
      return;
    }
    // Rebuilt only when the boxes themselves change (another loop, pod or target). The page repaints
    // with every state poll, and a rebuilt box loses the keyboard focus and its tip, so otherwise each
    // value is patched in place, and never in the box that has the focus.
    const keys = JSON.stringify(fs);
    if (box._keys !== keys) {
      box._keys = keys;
      // A feedforward has a box per module: the same tip four times would bury the screen, so it shows on hover only.
      box.innerHTML = fs.map(([key, label, unit, per]) =>
        `<label class="gain" data-tip="tune.gain.${gainTip(key)}" ${key.startsWith("FF/") ? "data-quiet" : ""}><span class="gl">${esc(label)}</span><input type="number" step="any" data-key="${esc(key)}"><span class="unit">${esc(unit)}${per ? ` <span class="per-fps" data-unit="${esc(per)}"></span>` : ""}</span></label>`).join("");
      $$("#gains input", root).forEach(inp => inp.oninput = () => {
        const k = inp.dataset.key;
        if (inp.value === "") delete edits[k]; else edits[k] = +inp.value;
        inp.classList.toggle("changed", k in edits);
        perFps(inp, edits[k]);
        autoSendSoon();
      });
    }
    $$("#gains input", root).forEach(inp => {
      const k = inp.dataset.key;
      const v = k in edits ? edits[k] : g[k];
      if (inp !== document.activeElement) {
        const text = v == null || !isFinite(v) ? "" : String(+(+v).toPrecision(6));
        if (inp.value !== text) inp.value = text;
      }
      inp.classList.toggle("changed", k in edits);
      perFps(inp, inp === document.activeElement && inp.value !== "" ? +inp.value : v);
    });
    paintPodCmp();
    paintAgainst();
    paintSync();
  }

  // Decision 194 (Stuart 12-04: "something that notifies us that something is off like that"): a pod
  // whose motor encoder and absolute encoder stay more than 1 deg apart (or the auto-sync deadband, if
  // larger) for a second while the wheel sits still. Gear backlash or drift: the wheel is not where the
  // steering loop thinks. The robot's own fault (SensorsDisagree) only trips past 3 deg; Black team's
  // were about 1 deg on 12-03, enough to read as small-step error.
  const encHist = {};
  const wrapDeg = wrap180;   // app.js's
  // Decision 195 (Stuart 12-04): how far apart the two steering encoders may be, per robot, from its
  // slothtune.json ("steerEncoderWarnDeg"); 1 deg if it doesn't say (advisor.ENCODER_WARN_DEG).
  function encoderWarnDeg() {
    const v = ((App.lint || {}).slothtune || {}).steerEncoderWarnDeg;
    return Number.isFinite(v) && v > 0 ? v : 1.0;
  }
  function paintEncWarn() {
    const el = $("#enc-warn", root), L = App.live && App.live.live, g = liveGains();
    const sync = (g["EncoderSync/Enabled"] || 0) >= 0.5;
    const warnAt = encoderWarnDeg();   // decision 195: the robot's own line
    const limit = Math.max(warnAt, sync && Number.isFinite(g["EncoderSync/DeadbandDeg"]) ? g["EncoderSync/DeadbandDeg"] : warnAt);
    const bad = [];
    if (target !== "practice" && App.connected() && App.env() !== "SIM" && L && Array.isArray(L.steer) && Array.isArray(L.steer_motor)) {
      const now = performance.now() / 1000;
      App.modules().forEach((m, i) => {
        const a = L.steer[i], b = L.steer_motor[i];
        if (!Number.isFinite(a) || !Number.isFinite(b)) { delete encHist[m]; return; }
        const gap = Math.abs(wrapDeg(a - b));
        const h = (encHist[m] = (encHist[m] || []).filter(x => now - x.t < 1.5));
        h.push({ t: now, a, gap });
        const still = now - h[0].t >= 1.0 && h.every(x => Math.abs(wrapDeg(x.a - a)) < 0.3);
        if (still && h.every(x => x.gap > limit)) bad.push(`${abbr(m)} ${gap.toFixed(1)}°`);
      });
    }
    const text = !bad.length ? "" : `Steering encoders apart while the wheel sits still: ${bad.join(", ")}. Gear backlash or drift: `
      + (sync ? "auto-sync is on and hasn't closed it, so check that pod." : "the wheel isn't where the steering loop thinks. Encoder auto-sync (under the steering gains) can correct it.");
    if (el.textContent !== text) el.textContent = text;
    el.hidden = !text;
  }

  // Decision 187 (Stuart 12-04: "make sure we can see that on the tuning page"): what this loop is tuned
  // against, from the robot's files and what it runs now: the motor's current limit and the ramp, and
  // for steering the goals the ramp sets (server: advisor.steer_targets).
  function paintAgainst() {
    const el = $("#tunes-against", root), st = App.state || {}, lim = st.limits || {}, g = liveGains();
    let text = "";
    if (target !== "practice" && loop === "steer" && Number.isFinite(lim.steer)) {
      const goals = st.steer_goals || {}, ramp = g["Steer/RampS"];
      text = `Limit ${num(lim.steer)} A · ramp ${Number.isFinite(ramp) ? num(ramp) + " s" : "–"}`
        + (Number.isFinite(goals.large_rise_s) ? ` · goals: rise ${goalNum({ unit: "s" }, goals.large_rise_s)}, settle ${goalNum({ unit: "s" }, goals.settle_s)}` : "");
    } else if (target !== "practice" && ["drive", "ff", "slip"].includes(loop) && Number.isFinite(lim.drive)) {
      const ramp = g["Drive/RampS"];
      text = `Limit ${num(lim.drive)} A · ramp ${Number.isFinite(ramp) ? num(ramp) + " s" : "–"}`;
    }
    if (el.textContent !== text) el.textContent = text;
    el.hidden = !text;
  }

  // Decision 192 (Stuart 12-04): encoder auto-sync as a switch to turn on and check. YAGSL, when a
  // wheel sits still, resets its steering motor's encoder (the NEO 550's hall sensor, on the motor side
  // of the gearing) to the absolute encoder (on the shaft) if they differ by more than the deadband.
  // Each pod's gap now is beside it, so its effect can be seen. A live gain like the rest: Save writes it.
  function paintSync() {
    const row = $("#syncrow", root);
    const show = loop === "steer" && target !== "practice" && App.connected();
    if (row.hidden === show) row.hidden = !show;
    if (!show) return;
    const g = liveGains(), on = $("#sync-on", root), db = $("#sync-db", root), warn = $("#enc-warn-deg", root);
    if (document.activeElement !== on) on.checked = (g["EncoderSync/Enabled"] || 0) >= 0.5;
    if (document.activeElement !== warn) { const tx = String(encoderWarnDeg()); if (warn.value !== tx) warn.value = tx; }
    if (document.activeElement !== db) {
      const v = g["EncoderSync/DeadbandDeg"], tx = Number.isFinite(v) ? String(+(+v).toPrecision(3)) : "";
      if (db.value !== tx) db.value = tx;
    }
    const L = App.live && App.live.live, mods = App.modules();
    const gap = (a, b) => Number.isFinite(a) && Number.isFinite(b) ? Math.abs(wrap180(a - b)) : NaN;
    const text = L && Array.isArray(L.steer) && Array.isArray(L.steer_motor)
      ? "Motor vs absolute: " + mods.map((m, i) => { const d = gap(L.steer[i], L.steer_motor[i]);
        return `${abbr(m)} ${Number.isFinite(d) ? d.toFixed(1) + "°" : "–"}`; }).join(", ")
      : "";
    const out = $("#sync-gap", root);
    if (out.textContent !== text) out.textContent = text;
    // Folded, the one line says how they stand.
    const bl = Object.values((backlashInfo || {}).backlash || {}).filter(Number.isFinite);
    const sum = [`auto-sync ${on.checked ? "on, past " + num(+db.value || 1) + "°" : "off"}`, `warn past ${num(encoderWarnDeg())}°`,
      bl.length ? `backlash ${num(Math.min(...bl))}–${num(Math.max(...bl))}°` : ""].filter(Boolean).join(" · ");
    const so = $("#sync-sum", root);
    if (so.textContent !== sum) so.textContent = sum;
  }
  // Decision 197 (Stuart 12-04: measure the steering gearing's backlash and calibrate with it): each pod's
  // backlash, the median of this robot's last steering runs (server: api_backlash; one run is noisy), and
  // the lines it suggests, which Use these sets: the auto-sync deadband live, the warning in slothtune.json.
  let backlashInfo = null;
  async function loadBacklash() {
    if (target === "practice") return;
    try { backlashInfo = await App.api("/api/backlash"); } catch (e) { backlashInfo = null; }
    paintBacklash();
  }
  function paintBacklash() {
    const box = $("#sync-bl", root), b = backlashInfo;
    let html = "";
    if (b && b.ok && b.backlash && Object.keys(b.backlash).length) {
      const s = b.suggest || {};
      html = `Backlash, median of the last ${b.runs} steering run${b.runs === 1 ? "" : "s"}: `
        + Object.entries(b.backlash).map(([m, v]) => `${esc(abbr(m))} ${(+v).toFixed(2)}°`).join(", ")
        + (s.encoder_warn_deg ? `. Suggests warn past ${s.encoder_warn_deg}°, auto-sync past ${s.sync_deadband_deg}°.
          <button class="btn small" id="bl-use" data-tip="tune.bl-use" data-needs-library>Use these</button>` : "");
    }
    if (box._h !== html) {
      box._h = html;
      box.innerHTML = html;
      box.hidden = !html;
      const u = $("#bl-use", box);
      if (u) u.onclick = useBacklash;
    }
  }
  async function useBacklash() {
    const s = (backlashInfo || {}).suggest;
    if (!s) return;
    $("#sync-db", root).value = String(s.sync_deadband_deg);
    await sendSync();   // the deadband, live; auto-sync stays on or off as it is
    if (Math.abs(s.encoder_warn_deg - encoderWarnDeg()) > 1e-9) {
      await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["steerEncoderWarnDeg"], value: s.encoder_warn_deg },
        `Warn when steering encoders are ${s.encoder_warn_deg}° apart`);
    }
  }

  function sendSync() {
    const on = $("#sync-on", root).checked, db = +$("#sync-db", root).value;
    return applyEdits({ "EncoderSync/Enabled": on ? 1 : 0, "EncoderSync/DeadbandDeg": Number.isFinite(db) && db >= 0.25 ? db : 1 },  // needs-library: #sync-on, #sync-db
      `Tune drive train: encoder auto-sync ${on ? "on" : "off"}`);
  }

  /** The line under a per-m/s gain's box: the same gain per ft/s, for reading (decision 143). */
  function perFps(inp, v) {
    const out = inp.parentElement && inp.parentElement.querySelector(".per-fps");
    if (!out) return;
    const text = v == null || v === "" || !isFinite(v) ? "" : `(= ${+U.perFps(+v).toPrecision(4)} ${out.dataset.unit})`;
    if (out.textContent !== text) out.textContent = text;
  }

  // This pod's gains against the others', and the way to give every pod the same. Rebuilt only when
  // it changes: the page repaints with every state poll, and a rebuilt button loses the click.
  function paintPodCmp() {
    const box = $("#podcmp", root);
    let html = "";
    const L = loop === "steer" ? "Steer" : "Drive", g = liveGains(), me = podName(), keys = ["kP", "kI", "kD", "IZone"];
    const mine = k => (`Pod/${me}/${L}/${k}` in edits ? edits[`Pod/${me}/${L}/${k}`] : g[`Pod/${me}/${L}/${k}`]);
    if (stage === "pod" && target !== "practice" && ["steer", "drive"].includes(loop)) {
      // The other pods, grouped by what differs: "FR, BL, BR: kP 0.01".
      const groups = {};
      for (const m of App.modules().filter(x => x !== me)) {
        const d = keys.filter(k => Math.abs((g[`Pod/${m}/${L}/${k}`] ?? NaN) - (mine(k) ?? NaN)) > 1e-12)
          .map(k => `${k} ${num(g[`Pod/${m}/${L}/${k}`])}`).join(", ");
        (groups[d] = groups[d] || []).push(abbr(m));
      }
      const same = groups[""] || [];
      delete groups[""];
      // Every pod the same: nothing to compare and nothing to copy, so no line and no button that can't
      // do anything (the bar's blurb says the gains are this pod's own). UX 154: the left column's
      // height goes to Earlier runs.
      html = !Object.keys(groups).length ? ""
        : `<p><b>${esc(abbr(me))}'s own.</b> ${same.length ? `${same.join(", ")}: the same. ` : ""}${Object.entries(groups).map(([d, ms]) =>
        `<span class="warn-ink">${ms.join(", ")}: ${esc(d)}.</span>`).join(" ")}
        <button class="btn small" id="pod-all" data-tip="tune.pod-all" ${target !== "practice" ? "data-needs-library" : ""}>Use on every pod</button></p>`;
    }
    if (box._html !== html) {
      box._html = html;
      box.innerHTML = html;
      box.hidden = !html;
      const b = $("#pod-all", box);
      if (b) b.onclick = () => applyEdits(Object.fromEntries(keys.map(k => [`${L}/${k}`, +mine(k)])),  // needs-library: #pod-all
        `Tune drive train: ${PODS[pod].toLowerCase()}'s ${L.toLowerCase()} gains on every pod`);
    }
    // Which pods' gains differ from the shared ones: a mark on their buttons.
    $$("#podseg button", root).forEach(b => {
      const m = App.modules().find(x => abbr(x) === b.dataset.pod);
      const own = stage === "pod" && m && keys.some(k => Math.abs((g[`Pod/${m}/${L}/${k}`] ?? NaN) - (g[`${L}/${k}`] ?? NaN)) > 1e-12);
      b.classList.toggle("own", !!own);
    });
  }

  async function applyEdits(values, reason) {
    const vals = values || edits;
    if (!Object.keys(vals).length) { App.toast("Nothing changed."); return true; }
    if (target === "practice") {
      Object.assign(practiceGains, vals);
      edits = {};
      paintGains();
      App.toast("Practice gains set. Run again to see the effect.");
      return true;
    }
    if (!App.connected()) { App.refuse(null, "Connect first: the gains go to the robot or the simulator."); return false; }
    // The reason goes into the robot's match log with the change.
    const r = await App.api("/api/gains", { values: vals, reason: reason || "Tune drive train: typed by hand" });  // needs-library: helper applyEdits
    // A refusal is said beside the button that was pressed (decision 160); a change made is news.
    if (r.ok) App.toast(r.status || "Applied.", 6000); else if (r.code !== "READ_ONLY") App.refuse(null, r.error || r.status || "The robot refused the change.");
    if (r.gains) App.state.gains = r.gains;
    edits = {};
    paintGains();
    return r.ok;
  }

  // Send as I type (Stuart 12-03, decision 180): a typed gain goes to the robot once typing pauses, so
  // nobody reaches for Enter (on the Driver Station laptop, Enter disables the robot from any window).
  // Never while a test runs (its gains stay as it started them: the boxes stay orange, and Run or
  // Apply live sends them), never a half-typed number, never to the practice pod (Use these is instant).
  const AUTO_MS = 750;
  let autoTimer = null, autoSend = true;
  try { autoSend = localStorage.getItem("slothtune.autosend") !== "0"; } catch (e) { /* storage blocked */ }
  function autoSendSoon() {
    clearTimeout(autoTimer);
    autoTimer = autoSend && target !== "practice" ? setTimeout(sendTyped, AUTO_MS) : null;
  }
  async function sendTyped() {
    autoTimer = null;
    if (!autoSend || target === "practice" || !App.connected() || App.readonly() || App.busy) return;
    // "0." or "-" mid-number: the box reads as bad input (or not a number); the next keystroke tries again.
    if ($$("#gains input", root).some(inp => inp.validity.badInput || (inp.value !== "" && !isFinite(+inp.value)))) return;
    const vals = { ...edits };
    if (!Object.keys(vals).length) return;
    const r = await App.api("/api/gains", { values: vals, reason: "Tune drive train: sent as typed" });  // needs-library: none - returns above on a read-only link
    if (r.gains) App.state.gains = r.gains;
    if (r.ok) {
      // Only what was sent: a box typed in while it was on its way stays orange and goes next.
      for (const [k, v] of Object.entries(vals)) if (edits[k] === v) delete edits[k];
      App.toast(r.status || "Sent.", 2500);
    } else if (r.code !== "READ_ONLY") App.refuse(null, r.error || r.status || "The robot refused the change.");
    paintGains();
  }

  // ---------------------------------------------------------------- run
  // A run on the robot moves something: its button says what (decision 154), in the motion style.
  function runWords() {
    return { steer: stage === "pod" ? `Run: steers ${PODS[pod].toLowerCase()}` : "Run: steers every wheel",
      drive: "Run: spins every wheel", ff: "Run: spins every wheel", slip: "Run: pushes into the wall",
      backlash: "Run: pushes the wheels gently",
      spin: "Run: spins the robot", straight: "Run: drives the robot", heading: "Run: drives out and back" }[loop] || "Run on the robot";
  }
  // What stands between the student and a run: a blocker disables Run and says how to clear it;
  // an instruction is what to do while it runs.
  function needs() {
    const L = LOOPS[loop];
    const block = text => ({ block: true, text }), say = text => ({ block: false, text });
    if (target === "practice") return L.practice ? say("") : block("Spin and Straight line need a whole robot; the practice pod is one module.");
    if (!App.connected()) return block("Connect to a robot or the simulator first (top of the page), or run it on the practice pod.");
    const env = App.env();
    if (env === "UNSET") return block("Say where the robot is first: press \"Where: not set\" at the top.");
    if (loop === "straight" && env === "BLOCKS") return block("The Straight line test needs the robot on the floor.");
    if (loop === "heading" && env === "BLOCKS") return block("The Heading test drives the robot: put it on the floor, 10 ft clear ahead.");
    if (loop === "heading") return say("10 ft clear ahead and 3 ft each side: it drives out and back. Keep Hold to run (top) or the right bumper held all run.");
    if (loop === "slip" && env === "BLOCKS") return block("The Slip current test needs the robot on carpet with a bumper against a wall: set On the floor.");
    if (loop === "backlash" && env === "BLOCKS") return block("Drive backlash needs the robot on the floor: a wheel in the air turns freely, so there is no slack to find.");
    if (loop === "backlash" && env === "FIELD") return say("On carpet, nothing touching the robot. Keep Hold to run (top) or the right bumper held all run.");
    if (loop === "slip" && env === "FIELD") return say("Front bumper flat against a solid wall, every wheel pointing into it. Hold the deadman for the whole run: the tester's joystick right bumper, or Hold to run on screen.");
    // Decision 183: one short line, not a box. The test row at the top says it again, beside Hold to run.
    if (env === "FIELD") return say("Keep Hold to run (top) or the right bumper held all run.");
    if (env === "BLOCKS") return say("Keep Hold to run (top) or the right bumper held all run.");
    return say("");
  }

  // Decision 160: Run keeps the keyboard focus while its test runs (App.whileRunning locks it the app's
  // way), a motor waits its second first (App.startSoon: the typed gains are not sent until then), and
  // a refusal is said beside Run until the next action, not in a dialog.
  async function run() {
    const L = LOOPS[loop], runB = $("#run", root);
    await App.whileRunning(runB, async () => {
      try {
        // Decision 266: each driving level asked for, one run after another; one level (or a test with
        // no levels): one run, as before.
        const lvls = LEVELED_LOOPS.includes(loop) ? (level === "all" ? [0, 1, 2] : [+level]) : [null];
        const docs = [];
        if (target === "practice") {
          for (const lv of lvls) {
            const d = await App.api("/api/practice", Object.assign({ loop, surface, gains: practiceGains || fromFiles() }, lv == null ? {} : { level: lv }));
            if (d.ok === false) throw new Error(d.error);
            docs.push(d);
          }
        } else {
          const mod = loop === "steer" ? module : "ALL", what = runWords().replace(/^Run: /, "");
          if (!App.connected()) throw new Error("Connect to a robot (or the simulator) first.");
          if (!(await App.startSoon(what, L.test, mod))) throw App.cancelled();
          if (Object.keys(edits).length && !(await applyEdits())) return;  // needs-library: #run
          const blv = loop === "backlash" ? +(($("#bl-volts", root) || {}).value) : NaN;
          const args = loop === "backlash" ? { volts: Number.isFinite(blv) ? Math.min(1.5, Math.max(0.1, blv)) : 0.5 } : {};
          for (const lv of lvls) {
            let d = await App.runTest(L.test, mod, lv == null ? args : Object.assign({}, args, { level: lv }), { counted: true });  // needs-library: #run
            if (stage === "pod") d = await podView(d._file);
            docs.push(d);
            if (d.outcome && d.outcome !== "DONE") break;   // stopped: the next level waits for a fresh Run
          }
        }
        showLevels(docs);
        loadHistory();
      } catch (e) {
        App.refuse(runB, e.message);
      }
    }, $("#res-title", root));
  }

  // A run as one pod sees it: its own channels, judged against its own gains.
  async function podView(file) {
    const d = await App.api("/api/runs/" + encodeURIComponent(file) + (stage === "pod" ? "?pod=" + encodeURIComponent(podName()) : ""));
    d._file = file;
    return d;
  }

  // ---------------------------------------------------------------- results
  // A run's channels are in the robot's units (m/s, meters, rad/s); the graphs show the team's. A new
  // array each time: the run itself is reused (compare, export) and must keep its own numbers.
  const times = (a, k) => (a || []).map(v => v == null ? v : v * k);
  // The unit a loop's error reads in, and the factor from the run's numbers: drive in ft/s, steer as it is.
  const loopUnit = loop => loop === "drive" ? [" ft/s", U.FT_PER_M] : ["°", 1];
  // A response marker (point, rise, band, bracket) sits at a y in the run's units, so it moves with the line.
  const scaleNote = (a, k) => k === 1 ? a : Object.assign({}, a, ...["y", "y0", "y1"].filter(f => a[f] != null).map(f => ({ [f]: a[f] * k })));

  function modIdx(ch, suffix) {
    return Object.keys(ch).filter(k => /^m\d+\./.test(k) && k.endsWith("." + suffix)).map(k => +k.slice(1, k.indexOf("."))).sort();
  }

  // The run before is drawn in full color but dotted, labeled once: faint lines were 1.7:1 and unnamed.
  function seriesFor(doc, faded) {
    const ch = doc.channels || {}, t = ch.t || [], names = (doc.robot && doc.robot.modules) || [];
    const a = faded && !["steer_step", "drive_step"].includes(doc.test) ? 0.35 : 1, out = [];
    let first = true;
    const label = i => {
      if (!faded) return abbr(names[i] || "m" + i);
      const l = first ? "before" : null;
      first = false;
      return l;
    };
    const style = (o, i) => faded ? Object.assign(o, { dash: [1, 3], width: 1.4 }) : Object.assign(o, { learn: "measurement" });
    if (doc.test === "steer_step") {
      const sp = modIdx(ch, "sp");
      // Every module is told the same angles, so one "told" line says it for all of them. An angle's
      // change in a measured span is read the short way round (wrap).
      if (!faded && sp.length) out.push({ x: t, y: ch[`m${sp[0]}.sp`], color: "--sp", dash: [5, 4], width: 1.4, label: "told", learn: "setpoint", wrap: 360 });
      for (const i of sp) out.push(style({ x: t, y: ch[`m${i}.steer`], color: COLORS[i % 4], alpha: a, label: label(i), wrap: 360 }, i));
    } else if (doc.test === "drive_step") {
      if (!faded) out.push({ x: t, y: times(ch.sp, U.FT_PER_M), color: "--sp", dash: [5, 4], width: 1.4, label: "told", learn: "setpoint" });
      for (const i of modIdx(ch, "v")) out.push(style({ x: t, y: times(ch[`m${i}.v`], U.FT_PER_M), color: COLORS[i % 4], alpha: a, label: label(i) }, i));
    } else if (doc.test === "drive_ff") {
      for (const i of modIdx(ch, "volts")) out.push({ x: times(ch[`m${i}.v`], U.FT_PER_M), y: ch[`m${i}.volts`], color: COLORS[i % 4], points: true, alpha: a, label: label(i) });
    } else if (doc.test === "spin") {
      // The gyro's heading is in degrees and the command in rad/s: both shown in degrees a second.
      const h = ch.heading || [], rate = h.map((v, k) => k ? (v - h[k - 1]) / (t[k] - t[k - 1]) : NaN);
      out.push({ x: t, y: times(ch.cmd_omega, U.DEG_PER_RAD), color: "--sp", dash: [5, 4], alpha: a, label: faded ? null : "told °/s" });
      out.push({ x: t, y: rate, color: COLORS[0], alpha: a, label: faded ? null : "gyro °/s" });
    } else if (doc.test === "heading") {
      // Decision 305: the heading it was told to hold and the heading it held, from where it started.
      const h = ch.heading || [], tg = ch.target || [], h0 = tg.find(Number.isFinite) ?? 0;
      if (!faded) out.push({ x: t, y: tg.map(v => v - h0), color: "--sp", dash: [5, 4], width: 1.4, label: "told", learn: "setpoint" });
      out.push({ x: t, y: h.map(v => wrap180(v - h0)), color: COLORS[0], alpha: a, label: faded ? null : "heading" });
    } else if (doc.test === "straight" || doc.test === "maneuver") {
      out.push({ x: times(ch.x, U.IN_PER_M), y: times(ch.y, U.IN_PER_M), color: COLORS[0], alpha: a, label: faded ? null : "odometry path (in)" });
    } else if (doc.test === "slip") {
      for (const i of modIdx(ch, "amps")) out.push({ x: t, y: ch[`m${i}.amps`].map(Math.abs), color: COLORS[i % 4], alpha: a, label: label(i) });
      const cap = (doc.meta || {}).ceiling_a;
      if (cap && !faded) out.push({ x: [t[0], t[t.length - 1]], y: [cap, cap], color: "--bad", dash: [6, 4], width: 1, label: "ceiling" });
    } else if (doc.test === "capture") {
      for (const i of modIdx(ch, "steer")) out.push({ x: t, y: ch[`m${i}.steer`], color: COLORS[i % 4], alpha: a, label: label(i) });
    } else if (doc.test === "drive_backlash") {
      // Decision 198: each wheel's turn from where it started, in degrees at the wheel.
      const d = ((((App.lint || {}).physical || {}).conversionFactors || {}).drive || {}).diameter || 3;
      for (const i of modIdx(ch, "pos")) {
        const p = ch[`m${i}.pos`] || [], p0 = p.find(Number.isFinite);
        out.push({ x: t, y: p.map(v => v == null || p0 == null ? null : (v - p0) / (Math.PI * d * 0.0254) * 360), color: COLORS[i % 4], alpha: a, label: label(i) });
      }
    } else out.push(...otherSeries(doc, ch, t).map(s => Object.assign(s, faded ? { alpha: a, label: null } : {})));
    return out;
  }

  // Decision 578: the runs other pages make (a mechanism's, a motor's, the CAN bus's), opened from Runs. They said
  // "No data yet" over the drive train's legend, with everything they recorded left out. In the mechanism's own
  // units, as Systems draws them; a line with no reading in it is left out.
  const mechOf = doc => { const r = doc.report || {}; return r.system || r.limits || {}; };
  function otherSeries(doc, ch, t) {
    const rep = doc.report || {}, m = mechOf(doc), k = U.sys(m.units).k, out = [];
    const pos = doc.test === "system_limits" || m.kind === "PIVOT" || m.kind === "ELEVATOR";
    const line = (y, label, color, more) => (y || []).some(v => v != null && isFinite(v)) && out.push(Object.assign({ x: t, y, color, width: 1.8, label }, more));
    const told = { dash: [5, 4], width: 1.4, learn: "setpoint" }, named = m.name || "where it is";
    if (doc.test === "system_step") {
      line(times(ch.goal, k), "goal", "--muted", { dash: [2, 3], width: 1, learn: "motion_profile" });
      line(rep.told && ch.told ? ch.told.map(v => v == null ? v : (rep.told[0] * v + rep.told[1]) * k) : times(ch.sp, k), "told", "--sp", told);
      line(times(pos ? ch.pos : ch.vel, k), named, COLORS[0], { learn: "measurement" });
    } else if (doc.test === "system_id") {
      line(times(pos ? ch.pos : ch.vel, k), named, COLORS[0], { learn: "measurement" });
      line(ch.cmd, "volts asked (right axis)", "--sp", { axis: 2, dash: [5, 4], width: 1.2, unit: "V", learn: "control_effort" });
    } else if (doc.test === "system_limits") {
      line(times(ch.pos, k), named, COLORS[0], { learn: "measurement" });
    } else if (doc.test === "system_hold") {
      line(ch.limit, "current limit", "--sp", { dash: [5, 4], width: 1.4, learn: "current_limit" });
      line(ch.amps, "amps", COLORS[0], { learn: "measurement" });
    } else if (doc.test === "system_piece") {
      line(ch.amps, "amps", COLORS[0], { learn: "measurement" });
    } else if (doc.test === "can_load") {
      line(times(ch.util, 100), "CAN bus in use", COLORS[0], { learn: "can_load" });
    } else if (doc.test === "motor_test") {
      for (const i of modIdx(ch, "amps")) line(ch[`m${i}.amps`], ((rep.motors || [])[i] || {}).name || `motor ${i + 1}`, COLORS[i % 4], { learn: "measurement" });
    } else if (doc.test === "pdh_map") {
      // Only the ports a motor drew through: 24 lines at zero say nothing.
      Object.keys(ch).filter(c => /^pdh\d+$/.test(c) && ch[c].some(v => v >= 0.5))
        .forEach((c, n) => line(ch[c], `port ${c.slice(3)}`, COLORS[n % 4]));
    }
    return out;
  }

  // Decision 323: signals worked out from the run's own channels, offered as toggles under the graph
  // only where their inputs were recorded. Error reads on the graph's own axis; power and speed each
  // have their own unit, so they take the right-hand axis one at a time (group "y2").
  function computedFor(doc) {
    const ch = doc.channels || {}, t = ch.t || [], names = (doc.robot && doc.robot.modules) || [], M = Plot.math;
    if (t.length < 3 || axes(doc)[0] !== "s") return [];
    const nm = i => abbr(names[i] || "m" + i);
    const line = (i, y, more) => Object.assign({ x: t, y, color: COLORS[i % 4], width: 1.3 }, more);
    const defs = [];
    const error = (label, make) => defs.push({ id: "error", label, make });
    const right = (id, label, make) => defs.push({ id, label, group: "y2", make });
    const deg = (a, b) => wrap180(a - b);
    if (doc.test === "steer_step" && modIdx(ch, "sp").length) {
      error("error (told - angle)", () => modIdx(ch, "sp").map(i => line(i, M.combine(ch[`m${i}.sp`], ch[`m${i}.steer`], deg), { label: `${nm(i)} error`, learn: "error", unit: "°" })));
      right("speed", "steering speed (°/s)", () => modIdx(ch, "steer").map(i => line(i, M.rate(t, ch[`m${i}.steer`], 0.04, 360), { label: `${nm(i)} speed`, learn: "math_derivative", axis: 2, unit: "°/s" })));
    } else if (doc.test === "drive_step" && modIdx(ch, "v").length) {
      error("error (told - speed)", () => modIdx(ch, "v").map(i => line(i, M.combine(ch[`m${i}.spm`] || ch.sp, ch[`m${i}.v`], (a, b) => (a - b) * U.FT_PER_M), { label: `${nm(i)} error`, learn: "error", unit: "ft/s" })));
    } else if (doc.test === "heading" && ch.heading && ch.target) {
      error("error (told - heading)", () => [line(0, M.combine(ch.target, ch.heading, deg), { label: "heading error", learn: "error", unit: "°" })]);
      right("speed", "turn rate (°/s)", () => [line(0, M.rate(t, ch.heading, 0.04, 360), { label: "turn rate", learn: "math_derivative", axis: 2, unit: "°/s" })]);
    } else if (doc.test === "spin" && ch.heading && ch.cmd_omega) {
      error("error (told - gyro)", () => [line(0, M.combine(times(ch.cmd_omega, U.DEG_PER_RAD), M.rate(t, ch.heading, 0.04, 360), (a, b) => a - b), { label: "turn rate error", learn: "error", unit: "°/s" })]);
    } else if (doc.test === "drive_backlash" && modIdx(ch, "pos").length) {
      const d = ((((App.lint || {}).physical || {}).conversionFactors || {}).drive || {}).diameter || 3;
      right("speed", "wheel speed (°/s)", () => modIdx(ch, "pos").map(i => line(i, M.rate(t, (ch[`m${i}.pos`] || []).map(v => v == null ? null : v / (Math.PI * d * 0.0254) * 360), 0.04), { label: `${nm(i)} wheel speed`, learn: "math_derivative", axis: 2, unit: "°/s" })));
    }
    // Volts times amps. A SPARK reports current without a sign, so this is the power's size.
    const both = modIdx(ch, "amps").filter(i => ch[`m${i}.volts`]);
    if (both.length) right("power", "power (W)", () => both.map(i => line(i, M.combine(ch[`m${i}.volts`], ch[`m${i}.amps`], (v, a) => Math.abs(v * a)), { label: `${nm(i)} power`, axis: 2, unit: "W" })));
    return defs;
  }

  // Decision 323: true/false strips under the graph, only from what the run recorded: the module the
  // lower graph shows inside its settling band and at its current limit (explain.py's own rules), and
  // a test's own phases.
  function stripsFor(doc, ex) {
    const out = [];
    if (ex && ex.t && ex.t.length) {
      // The module's name only when the run has several: a pod's own run says it in its title.
      const t = ex.t, n = t.length, who = abbr(ex.module), several = ((current.explain || {}).modules || []).length > 1;
      const tag = w => several ? `${who} ${w}` : w;
      const bands = (ex.response || []).filter(a => a.type === "band" && isFinite(a.y0) && isFinite(a.y1)).sort((p, q) => p.x0 - q.x0);
      if (bands.length) {
        const on = new Array(n).fill(false);
        for (let k = 0, j = 0; k < n; k++) {
          while (j < bands.length && bands[j].x1 < t[k]) j++;
          const b = bands[j], y = ex.measured[k];
          if (!b || t[k] < b.x0 || y == null || !isFinite(y)) continue;
          const mid = (b.y0 + b.y1) / 2, off = ex.loop === "steer" ? wrap180(y - mid) : y - mid;
          on[k] = Math.abs(off) <= (b.y1 - b.y0) / 2 + 1e-9;
        }
        const tol = ex.loop === "steer" ? "1°" : `${fmt(0.05 * U.FT_PER_M, 2)} ft/s`;
        out.push({ x: t, on, label: tag("on target"), learn: "settling_time",
          text: `Green while ${who} is inside the step's settling band: within ${tol} of the target, or 2% of a big step. Off before the first step.` });
      }
      const amps = ex.amps || [], lim = +ex.amp_limit;
      if (lim > 0 && amps.some(v => v != null && isFinite(v))) {
        out.push({ x: t, on: amps.map(v => v != null && isFinite(v) && Math.abs(v) >= 0.9 * lim), label: tag("at amp limit"), learn: "current_limit",
          text: `Green while ${who}'s motor draws 90% or more of its ${fmt(lim, 0)} A current limit: the SPARK is holding it back, and more gain won't speed it up.` });
      }
    }
    const ch = doc.channels || {}, t = ch.t || [], ph = ch.phase;
    if (ph && t.length && doc.test === "slip") {
      out.push({ x: t, on: ph.map(v => v === 1), label: "ramping", learn: "traction", text: "Green while the test ramps the volts up to find where the wheels slip; before it, the wheels are lining up." });
    } else if (ph && t.length && doc.test === "drive_backlash") {
      out.push({ x: t, on: ph.map(v => v > 0), label: "pushing forward", learn: "backlash", text: "Green while the test pushes each wheel forward against the carpet." });
      out.push({ x: t, on: ph.map(v => v < 0), label: "pushing back", learn: "backlash", text: "Green while the test pushes each wheel back the other way: the slack between them is the backlash." });
    }
    return out;
  }

  function axes(doc) {
    return { steer_step: ["s", "degrees"], drive_step: ["s", "ft/s"], drive_ff: ["ft/s", "volts"], spin: ["s", "°/s"],
             straight: ["x (in)", "y (in)"], heading: ["s", "degrees turned"], maneuver: ["x (in)", "y (in)"], capture: ["s", "degrees"], slip: ["s", "amps"],
             drive_backlash: ["s", "wheel turned (°)"], system_hold: ["s", "amps"], system_piece: ["s", "amps"], can_load: ["s", "% of the bus"],
             motor_test: ["s", "amps"], pdh_map: ["s", "amps"] }[doc.test]
      || ["s", /^system_/.test(doc.test) ? U.sys(mechOf(doc).units).label : ""];
  }

  function explained() {
    const e = current && current.explain;
    return e && e.modules && e.modules[xmod] ? e.modules[xmod] : null;
  }

  function at(ex, x) {
    const t = ex.t;
    let lo = 0, hi = t.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (t[mid] <= x) lo = mid; else hi = mid; }
    return Math.abs(t[hi] - x) < Math.abs(t[lo] - x) ? hi : lo;
  }

  function readout(ex, x) {
    const k = at(ex, x), [u, f] = loopUnit(ex.loop);
    const v = (a, d = 2) => fmt(ex[a][k], d);
    // The setpoint, the wheel and the error in the team's units; the volts below as they are.
    const q = (a, d = 2) => fmt(ex[a][k] == null ? NaN : ex[a][k] * f, d);
    return `<b>${fmt(ex.t[k], 3)} s</b> · ${esc(abbr(ex.module))}<br>
      told ${q("sp")}${u} · ${ex.loop === "steer" ? "wheel" : "wheel speed"} ${q("measured")}${u}<br>
      the loop sees ${q("seen")}${u} · <b>error ${q("error")}${u}</b><br>
      <span class="c-p">P ${v("p")}</span> · <span class="c-i">I ${v("i")}</span> · <span class="c-d">D ${v("d")}</span>${ex.loop === "drive" ? ` · <span class="c-ff">FF ${v("ff")}</span>` : ""} V<br>
      asked <b>${v("asked")} V</b> · applied <b>${v("applied")} V</b> · battery ${v("battery", 1)} V`;
  }

  function notes(list) {
    return (list || []).filter(a => stepSel == null ? ALARMS.has(a.learn) : a.step === stepSel)
      .map(a => Object.assign({ label: stepSel == null ? null : NOTE_LABEL[a.learn] }, a));
  }

  function redraw() {
    if (!current) return;
    const s = seriesFor(current, false);
    if (compare && $("#cmp", root).checked && compare.test === current.test) s.unshift(...seriesFor(compare, true));
    const ex = explained();
    const p = whatIf.pred, f = ex ? loopUnit(ex.loop)[1] : 1;
    if (ex && p && p.ok && whatIf.file === current._file && whatIf.index === ex.index) {
      s.push({ x: p.t, y: times(p.predicted, f), color: "--accent", dash: [8, 3, 2, 3], width: 2.4, label: "what if", learn: "what_if" });
    }
    const [xl, yl] = axes(current);
    $("#cmp-wrap", root).hidden = !(compare && compare.test === current.test);
    const main = $("#plot", root);
    Plot.draw(main, { series: s, empty: "Nothing to draw from this run: its result is in words, beside or below.", xrange: zoom, xlabel: xl, ylabel: yl, strips: stripsFor(current, ex), computed: computedFor(current),
      annotations: ex ? notes(ex.response).map(a => scaleNote(a, f)) : ((current.report || {}).annotations || []), readout: ex ? x => readout(ex, x) : null });
    $("#explain-head", root).hidden = !ex;
    $("#plot2wrap", root).hidden = !ex;
    $("#explain-hint", root).hidden = !ex;
    if (!ex) return;
    const t = ex.t, neg = ex.battery.map(b => -b);
    const c = [
      { x: t, y: ex.battery, color: "--bad", dash: [6, 4], width: 1, label: "battery", learn: "voltage_sag" },
      { x: t, y: neg, color: "--bad", dash: [6, 4], width: 1 },
      ...(ex.loop === "drive" ? [{ x: t, y: ex.ff, color: "--sp", width: 1.6, label: "FF (kS + kV·speed + kA·change)", learn: "feedforward" }] : []),
      { x: t, y: ex.p, color: "--s0", width: 1.4, label: "P", learn: "kP" },
      ...(ex.gains.kI ? [{ x: t, y: ex.i, color: "--s3", width: 1.4, label: "I", learn: "kI" }] : []),
      ...(ex.gains.kD ? [{ x: t, y: ex.d, color: "--s2", width: 1.4, label: "D", learn: "kD" }] : []),
      { x: t, y: ex.asked, color: "--ink", dash: [4, 3], width: 1.2, label: "asked", learn: "control_effort" },
      { x: t, y: ex.applied, color: "--ink", width: 1.8, label: "applied", learn: "saturation" },
    ];
    const lim = Math.max(...ex.battery.filter(isFinite), 12) * 1.15;
    // Lined up under the graph above: its strip names may have widened its left margin.
    Plot.draw($("#plot2", root), { series: c, xrange: zoom, xlabel: "s", ylabel: "volts", yrange: [-lim, lim], left: (main._plot || {}).L,
      annotations: notes(ex.controller), readout: x => readout(ex, x) });
  }

  // ---------------------------------------------------------------- the story and "what if"
  function paintStory() {
    const ex = explained();
    $("#story-panel", root).hidden = !ex || !ex.story.length;
    if (!ex) return;
    const chip = n => `<button class="chip learn-chip" data-lesson="${esc(n.learn)}" data-learn="${esc(n.learn)}">${esc((Learn.L[n.learn] || {}).title || n.learn)}</button>`;
    let items;
    if (stepSel != null) {
      // One step, in time order: what happened, moment by moment.
      items = ex.story.filter(n => n.step === stepSel).map(n => `<li><span class="mono">${fmt(n.t, 2)} s</span> ${chip(n)} ${Learn.link(n.text, 3)}</li>`);
      $("#story-head", root).textContent = `Step ${stepSel}, moment by moment`;
    } else {
      // Whole run: each idea once, from the biggest step that shows it, and how often it happened.
      const steps = new Set(ex.story.map(n => n.step)).size;
      const by = {};
      for (const n of ex.story) {
        const b = by[n.learn] || (by[n.learn] = { n, steps: new Set() });
        b.steps.add(n.step);
        if ((n.size || 0) > (b.n.size || 0)) b.n = n;
      }
      const order = ["dead_time", "kP", "rise_time", "saturation", "current_limit", "ramp_rate", "kD", "overshoot", "oscillation", "settling_time", "steady_state_error", "feedforward"];
      items = Object.values(by).sort((a, b) => order.indexOf(a.n.learn) - order.indexOf(b.n.learn)).map(b =>
        `<li>${chip(b.n)} <span class="muted small">in ${b.steps.size} of ${steps} steps.</span> ${Learn.link(b.n.text, 3)}
          <button class="btn small" data-step="${b.n.step}">Zoom to step ${b.n.step}</button></li>`);
      $("#story-head", root).textContent = "What this run shows";
    }
    $("#story", root).innerHTML = items.join("") + (stepSel == null ? `<li class="muted" style="list-style:none">Pick a step above the graphs to read it moment by moment.</li>` : "");
    $$("[data-step]", root).forEach(b => b.onclick = () => selectStep(+b.dataset.step));
  }

  function wiKeys(ex) {
    return XGAINS[ex.loop].map(([k, lk, top]) => [k.replace("{m}", ex.module), lk, top]);
  }

  function paintWhatIf() {
    const ex = explained();
    const panel = $("#whatif", root);
    panel.hidden = !ex || !current._file;
    if (panel.hidden) return;
    const g = current.gains || {};
    $("#wi-sliders", root).innerHTML = wiKeys(ex).map(([key, lk, top]) => {
      const base = +(g[key] || 0), val = key in whatIf.values ? whatIf.values[key] : base;
      const max = Math.max(top, base * 4);
      return `<label class="wi"><span class="term" data-learn="${lk}">${esc(lk === "iZone" ? "IZone" : lk)}</span>
        <input type="range" min="0" max="${max}" step="${max / 400}" value="${val}" data-key="${esc(key)}" aria-label="${esc(lk)}">
        <span class="mono" data-v="${esc(key)}">${+(+val).toPrecision(3)}</span><span class="muted small">this run: ${+(+base).toPrecision(3)}</span></label>`;
    }).join("");
    $$("#wi-sliders input", root).forEach(inp => inp.oninput = () => {
      whatIf.values[inp.dataset.key] = +inp.value;
      $(`[data-v="${CSS.escape(inp.dataset.key)}"]`, root).textContent = +(+inp.value).toPrecision(3);
      clearTimeout(predTimer);
      predTimer = setTimeout(predictNow, 180);
    });
    paintPrediction();
  }

  async function predictNow() {
    const ex = explained();
    if (!ex || !current._file) return;
    const seq = ++whatIf.seq;
    const r = await App.api("/api/predict", { file: current._file, module: ex.index, gains: whatIf.values, pod: stage === "pod" ? podName() : "" });
    if (seq !== whatIf.seq) return;
    Object.assign(whatIf, { pred: r, file: current._file, index: ex.index });
    paintPrediction();
    redraw();
  }

  function paintPrediction() {
    const p = whatIf.pred, ex = explained();
    const q = $("#wi-quality", root), box = $("#wi-table", root);
    if (!p || !ex || whatIf.file !== current._file || whatIf.index !== ex.index) { q.textContent = ""; box.innerHTML = ""; return; }
    if (!p.ok) { q.textContent = ""; box.innerHTML = `<p class="hint">${esc(p.reason || p.error || "No prediction.")}</p>`; return; }
    q.innerHTML = `<span class="chip ${p.quality === "good" ? "good" : p.quality === "fair" ? "warn" : "bad"}">model ${esc(p.quality)}</span>`;
    // The prediction's numbers are in the run's units: what is left over reads like the graph.
    const S = p.summary, [u, f] = loopUnit(p.loop || ex.loop);
    const row = (label, lk, f) => `<tr><td><span class="term" data-learn="${lk}">${label}</span></td>${["measured", "replay", "predicted"].map(k => `<td class="num">${f(S[k] || {})}</td>`).join("")}</tr>`;
    const ms = v => v == null ? "–" : fmt(v * 1000, 0) + " ms";
    box.innerHTML = `<table class="t"><thead><tr><th></th><th data-tip="tune.wi-run" data-quiet>This run</th><th data-tip="tune.wi-replay" data-quiet>Model replay</th><th data-tip="tune.wi-pred" data-quiet>Prediction</th></tr></thead><tbody>
      ${row("Rise", "rise_time", s => ms(s.rise_time))}
      ${row("Overshoot", "overshoot", s => s.overshoot_pct == null ? "–" : fmt(s.overshoot_pct, 1) + "%")}
      ${row("Settle", "settling_time", s => s.settled === false ? "never" : ms(s.settling_time))}
      ${row("Left over", "steady_state_error", s => s.steady_state_error == null ? "–" : fmt(s.steady_state_error * f, 3) + u)}
      ${row("Swings", "oscillation", s => s.oscillations == null ? "–" : s.oscillations)}</tbody></table>
      <p class="hint">${esc(p.note)} Learned: kS ${fmt(p.model.kS, 3)} V, kV ${fmt(p.model.kV, 4)} V per ${(p.loop || ex.loop) === "steer" ? "°/s" : "m/s"}, kA ${fmt(p.model.kA, 5)} V per ${(p.loop || ex.loop) === "steer" ? "°/s²" : "m/s²"}; the recording runs ${p.delay_ms} ms late.</p>`;
  }

  function paintExplain() {
    const e = current && current.explain;
    const sel = $("#xmod", root);
    sel.innerHTML = e && e.modules ? e.modules.map((m, i) => `<option value="${i}">${esc(abbr(m.module))}</option>`).join("") : "";
    sel.value = String(xmod);
    paintStory();
    paintWhatIf();
    paintResponse();
  }

  function paintSteps() {
    const ch = (current && current.channels) || {};
    const box = $("#steps", root);
    if (!current || !(current.test === "steer_step" || current.test === "drive_step")) { box.innerHTML = ""; return; }
    const sp = current.test === "steer_step" ? ch[`m${modIdx(ch, "sp")[0]}.sp`] : ch.sp;
    const t = ch.t || [];
    if (!sp) { box.innerHTML = ""; return; }
    const segs = [], [unit, f] = loopUnit(current.test === "steer_step" ? "steer" : "drive");
    let start = 0;
    for (let i = 1; i <= sp.length; i++) {
      if (i === sp.length || Math.abs(sp[i] - sp[i - 1]) > 1e-6) { segs.push([start, i - 1]); start = i; }
    }
    box.innerHTML = `<button class="btn small ${stepSel == null ? "on" : ""}" data-z="all" data-tip="tune.steps">Whole run</button>` +
      segs.slice(1).map(([a, b], k) => {
        const d = (sp[a] - sp[a - 1]) * f;
        return `<button class="btn small ${stepSel === k + 1 ? "on" : ""}" data-k="${k + 1}" data-a="${t[a]}" data-b="${t[b]}" data-tip="tune.steps" data-quiet>Step ${k + 1}: ${d > 0 ? "+" : ""}${+d.toFixed(2)}${unit}</button>`;
      }).join("");
    $$("button", box).forEach(b => b.onclick = () => selectStep(b.dataset.z ? null : +b.dataset.k));
  }

  function selectStep(k) {
    const b = k == null ? null : $(`#steps button[data-k="${k}"]`, root);
    stepSel = b ? k : null;
    zoom = b ? [Math.max(0, +b.dataset.a - 0.05), +b.dataset.b] : null;
    // A step picked: the story says what happens in it, moment by moment.
    if (b) showPane("story-panel");
    $$("#steps button", root).forEach(x => x.classList.toggle("on", x === b || (!b && x.dataset.z)));
    paintStory();
    redraw();
  }

  function paintMetrics() {
    const rep = (current && current.report) || {};
    const mods = rep.modules || {};
    const rows = [];
    // A drive step's speeds come in m/s: the table reads in ft/s, like the graph.
    const steer = current && current.test === "steer_step", f = steer ? 1 : U.FT_PER_M, u = steer ? "°" : "ft/s";
    const n = v => v == null ? NaN : v * f;
    for (const [name, m] of Object.entries(mods)) {
      for (const s of (m.steps || [])) {
        rows.push(`<tr><td>${abbr(name)}</td><td class="num">${fmt(n(s.from), 2)} → ${fmt(n(s.to), 2)}</td>
          <td class="num">${fmt(s.dead_time * 1000, 0)}</td><td class="num">${fmt(s.rise_time * 1000, 0)}</td>
          <td class="num">${fmt(s.overshoot_pct, 1)}</td><td class="num">${s.settled ? fmt(s.settling_time * 1000, 0) : "never"}</td>
          <td class="num">${fmt(n(s.steady_state_error), 3)}</td><td class="num">${s.oscillations}</td>
          <td class="num">${s.saturation == null ? "–" : fmt(100 * s.saturation, 0)}</td></tr>`);
      }
      if (m.kV != null || m.kS != null) {
        // Decision 390: each constant with its plus or minus, from fitting again without each tenth of the run.
        const pm = k => fmt(m[k], 3) + (m.pm && m.pm[k] != null ? ` ± ${fmt(m.pm[k], 3)}` : "");
        rows.push(`<tr><td>${abbr(name)}</td><td colspan="8" class="mono">kS ${pm("kS")} V · kV ${pm("kV")} V/(m/s) · kA ${pm("kA")} V/(m/s²) · ${m.speed_r2 == null ? `${Learn.term("r_squared", "R²")} ${fmt(m.r2, 3)}`
          : `${Learn.term("r_squared", "R²")}: speed ${fmt(m.speed_r2, 3)}, acceleration ${fmt(m.accel_r2, 2)}`} · ${m.samples || 0} samples ${m.ok === false ? "· " + esc(m.reason) : ""}</td></tr>`);
      }
    }
    const th = (label, lk) => `<th class="num"><span class="term" tabindex="0" data-learn="${lk}">${label}</span></th>`;
    $("#metrics", root).innerHTML = rows.length ? `<table class="t"><thead><tr><th>Module</th><th class="num" data-tip="tune.step" data-quiet>Step (${u})</th>${th("Delay ms", "dead_time")}
      ${th("Rise ms", "rise_time")}${th("Overshoot %", "overshoot")}${th("Settle ms", "settling_time")}${th(`Left over (${u})`, "steady_state_error")}${th("Swings", "oscillation")}${th("Flat out %", "saturation")}</tr></thead>
      <tbody>${rows.join("")}</tbody></table>` : "";
    $("#metrics-wrap", root).hidden = !rows.length;
  }

  function describeAction(a) {
    if (a.type === "gains") {
      // From what it is now (in the Each pod stage, this pod's own: Try this applies it there). The card
      // is drawn as a run opens, often before the robot's gains arrive: then the gains the run ran with
      // (decision 204: it said "kI – → 0.000048").
      const g = liveGains(), r = (current && current.gains) || {};
      const from = k => [g[podify(k)], g[k], r[podify(k)], r[k]].find(x => x != null && isFinite(x));
      return Object.entries(a.values).map(([k, v]) => `${gainName(k)} ${num(from(k))} → ${num(v)}`).join(", ");
    }
    if (a.type === "run") return `run ${testName(a.test)}${a.env && a.env !== "ANY" ? " (" + whereWord(a.env).toLowerCase() + ")" : ""}`;
    if (a.type === "config") return `edit ${a.file}: ${a.path.join(".")} = ${a.value}`;
    if (a.type === "troubleshoot") return "open the troubleshooter";
    if (a.type === "save") return "save gains to the files";
    return "";
  }

  async function doAction(a, why) {
    if (a.type === "gains" && target !== "practice" && App.simOntoRobot(current)) return;   // decision 519
    if (a.type === "gains") {
      // The advice names the shared gains; in the Each pod stage it is about this pod's own.
      await applyEdits(podifyAll(Object.fromEntries(Object.entries(a.values).map(([k, v]) => [k, +v]))),  // needs-library: [data-i]
        (why ? "Tune drive train, advice: " + why : "Tune drive train, advice") + (stage === "pod" ? ` (${podName()})` : ""));
      if (a.then) {
        // Gains measured by one test are checked by another (the feedforward, by Drive speed).
        const to = Object.entries(LOOPS).find(([, v]) => v.test === a.then.test);
        if (to) { setLoop(to[0]); App.toast(`Applied. Now run ${testName(a.then.test)}.`); return; }
      }
      if (target === "practice") run();
    } else if (a.type === "run") {
      const to = Object.entries(LOOPS).find(([, v]) => v.test === a.test);
      if (to) setLoop(to[0]);
      if (a.env && target === "robot" && App.env() !== a.env && a.env !== "ANY") openEnvironment(a.env);
    } else if (a.type === "troubleshoot") {
      Trouble.open(a.symptom);
    } else if (a.type === "config") {
      let value = a.value;
      if (value === "toggle") value = !(((App.lint || {}).swervedrive || {}).invertedIMU);
      if (typeof value === "string" && value.startsWith("x")) {
        // A scale, e.g. the wheel diameter times the measured wheel scale.
        const d = ((((App.lint || {}).physical || {}).conversionFactors || {}).drive || {}).diameter;
        value = +(d * +value.slice(1)).toFixed(4);
      }
      await App.previewAndSave({ kind: "edit", file: a.file, path: a.path, value, run: current && current._file }, "Change the robot's configuration");
    } else if (a.type === "save") {
      saveGains();
    }
  }

  // What changed since the run before: the gains that differ and the goals that moved.
  function whatChanged() {
    if (!compare || compare.test !== current.test) return "";
    const a = compare.gains || {}, b = current.gains || {};
    const g = gainDiff(current.test, a, b).map(k => `${gainName(k)} ${num(a[k] || 0)} → ${num(b[k] || 0)}`);
    const was = Object.fromEntries(((compare.report || {}).targets || []).map(t => [t.name, t.value]));
    const t = ((current.report || {}).targets || []).filter(x => x.name in was && num(was[x.name]) !== num(x.value))
      .map(x => `${x.name} ${goalNum(x, was[x.name])} → ${goalNum(x, x.value)}`);
    return `<p class="small"><b>Since the run before:</b> ${g.length ? esc(g.join(", ")) : "no gain changed"}${t.length ? " · " + esc(t.join(" · ")) : " · no goal moved"}.</p>`;
  }

  // Decisions 418 and 420: what the earlier sessions of this test say of a problem (new, every session,
  // back again), and for one that is new or back, what differs from the last run that went without it.
  const seenChip = f => f.seen && f.seen.label
    ? `<span class="pm-trend t-${esc(f.seen.word)}" data-tip="run.seen" tabindex="0">${esc(f.seen.label)}</span>` : "";
  function seenWords(f) {
    if (!f.seen) return "";
    const c = f.seen.changed;
    const what = !c ? "" : c.same ? ` It came back between the same two runs as the problem above.` : `<div class="seen-ch"><b>Last without it ${esc(c.clean.when)}; first with it ${esc(c.bad.when)}.</b>
      ${c.items.length ? `What differs between those two runs:<ul>${c.items.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`
        : ` Nothing recorded differs between those two runs: look at what a run doesn't record (the mechanism itself, the carpet, a part working loose).`}
      ${c.unknown.length ? `<span class="muted">Not recorded for both runs: ${esc(c.unknown.join(", "))}.</span>` : ""}
      <span class="row">${c.clean.file ? `<button class="btn small" data-seen-run="${esc(c.clean.file)}" data-tip="run.seen-open">Open the run without it</button>` : ""}
        ${c.bad.file && c.bad.file !== (current && current._file) ? `<button class="btn small" data-seen-run="${esc(c.bad.file)}" data-tip="run.seen-open">Open the first run with it</button>` : ""}</span></div>`;
    return `<div class="small seen">${esc(f.seen.text)}${what}</div>`;
  }
  function goneList(rep) {
    const G = (rep.history && rep.history.gone) || [];
    return G.length ? `<div class="small seen-gone"><b data-tip="run.seen-gone" tabindex="0">No longer seen</b>
      <ul>${G.map(g => `<li><span class="pm-trend t-gone">Gone</span> ${esc(g.title)}${g.part ? ` (${esc(g.part)})` : ""}: ${esc(g.text)}</li>`).join("")}</ul></div>` : "";
  }

  // A finding's badge: its level, except a person's ABORT, which is a stop, not an error.
  const levelWord = f => f.action && f.action.type === "stop" && f.action.by === "person" ? "stopped" : f.level;

  function paintReport() {
    const rep = current && current.report;
    const box = $("#report", root), card = $("#next-step", root);
    box.hidden = false;
    if (!rep) { box.innerHTML = `<span class="hint">No analysis for this run.</span>`; card.hidden = true; return; }
    const T = rep.targets || [];
    const goal = t => `${t.lower_is_better === false ? "at least" : "under"} ${goalNum(t, t.target)}`;
    // Decision 261: each auto-tune goal explains itself (what it measures, its lesson); the score says
    // how its points were earned, goal by goal.
    const goalKey = t => [[/rise time/, "rise"], [/^overshoot/, "overshoot"], [/^settling/, "settle"], [/small-step error/, "small"],
      [/jitter when settled/, "jitter"], [/rocking when settled/, "rock"], [/response delay/, "delay"], [/steady speed error/, "speed_err"], [/module-to-module/, "spread"],
      [/speed jitter/, "speed_jitter"]].find(([re]) => re.test(t.name || ""))?.[1];
    const goalAttr = t => { const k = goalKey(t); return k ? `data-tip="goal.${k}" tabindex="0"` : ""; };
    const scoreAttr = `data-tip="tune.score" tabindex="0" data-tip-now="${esc(Learn.scoreWhy(T, rep.score))}"`;
    const targets = T.map(t => `<div class="target ${t.met ? "met" : "miss"}" ${goalAttr(t)}><span aria-hidden="true">${t.met ? "✓" : "✗"}</span>
      <span><span class="sr">${t.met ? "met:" : "missed:"}</span> ${esc(t.name)}</span><span class="v">${typeof t.value === "number" ? goalNum(t, t.value) : t.value == null ? (t.lower_is_better === false ? "–" : "never") : esc(t.value)}, goal ${goal(t)}</span></div>`).join("");
    // rep.next is a copy of one finding after JSON parsing, so find it by content, not identity.
    const nextIdx = rep.next ? (rep.findings || []).findIndex(f => f.title === rep.next.title
      && JSON.stringify(f.action || null) === JSON.stringify(rep.next.action || null)) : -1;
    const next = nextIdx >= 0 ? rep.findings[nextIdx] : null;
    const where = target === "practice" ? ", then runs again on the practice pod" : next && next.action.type === "gains" ? ", live on the robot" : "";
    // A person's ABORT is the right call, not a fault (decision 152): say so calmly and offer the run again.
    const byYou = !!(next && next.action.type === "stop" && next.action.by === "person");
    // A run in the simulator: its gains change nothing real (the advisor says so beside it), so the
    // offer is a quiet button that says it is practice (decision 158). Real robots are unchanged.
    const simRun = current.env === "SIM" && !current.practice;
    card.innerHTML = `<p><b>${esc(rep.summary || "")}</b></p>
      ${T.length && !/goals met/.test(rep.summary || "") ? `<p class="small"><span ${scoreAttr}>${T.filter(t => t.met).length} of ${T.length} goals met${rep.score != null ? ` · score ${rep.score}` : ""}</span>.</p>`
        : rep.score != null ? `<p class="small"><span ${scoreAttr}>Score ${rep.score}</span>.</p>` : ""}
      ${next && next.action.type !== "stop" ? `<div class="row"><button class="btn${simRun ? "" : " primary"}" data-i="${nextIdx}" data-tip="tune.next" data-quiet ${target !== "practice" && next.action.type === "gains" ? "data-needs-library" : ""}>${simRun ? "Try it (practice only)" : "Try this"}</button>
        <span><b>${esc(next.title)}</b> <span class="small muted">${esc(describeAction(next.action))}${where}</span></span></div>` : ""}
      ${byYou ? `<p class="small">Nothing was scored or changed. <b>Run again</b>, under the gains, starts it over.</p>` : ""}
      ${whatChanged()}`;
    card.hidden = false;
    // The banner already says "practice pod", so its finding would only repeat it.
    // "The next step, above" only when the card above shows one: a stop has no step to try.
    const findings = (rep.findings || []).map((f, i) => f.kind === "practice" ? "" : `<div class="finding">
      <div class="head"><span class="level ${f.level}">${levelWord(f)}</span><span class="title">${esc(f.title)}</span>${seenChip(f)}${i === nextIdx && next.action.type !== "stop" ? `<span class="small muted">· the next step, above</span>` : ""}</div>
      <div class="why">${Learn.link(f.why, 3)}</div>${seenWords(f)}
      ${f.action && i !== nextIdx && f.action.type !== "stop" ? `<div class="row"><button class="btn small" data-i="${i}" data-tip="tune.do" data-quiet ${target !== "practice" && f.action.type === "gains" ? "data-needs-library" : ""}>Do this</button>
        <span class="small muted">${esc(describeAction(f.action))}</span></div>` : ""}</div>`).join("");
    box.innerHTML = `<div class="stack">
      ${targets ? `<div><h3 data-tip="tune.goals">Goals</h3><div class="targets">${targets}</div></div>` : ""}
      <div>${findings}${goneList(rep)}</div></div>`;
    $$("[data-i]", box).concat($$("[data-i]", card)).forEach(b => b.onclick = () => doAction(rep.findings[+b.dataset.i].action, rep.findings[+b.dataset.i].title));
    $$("[data-seen-run]", box).forEach(b => b.onclick = async () => show(await podView(b.dataset.seenRun)));
    sync();   // Run reads "Run again" now a result of it shows (decision 160)
  }

  // ---------------------------------------------------------------- a run, live (decision 157)
  // While a drive-train test runs, from here or anywhere, the result's place shows it live: the
  // setpoint and each tested pod (app.js RunLive) and the step it is on, redrawn only when a new row
  // comes in. The run's own result replaces it when it ends; a run that ends with nothing (ABORT,
  // refused) puts back what was there.
  let liveOn = false, liveDrawn = -1, titleWas = "";
  let sideWas = null;   // the last result's next step, put back if no new result comes
  function liveViews(on) {
    const next = $("#next-step", root);
    if (on && sideWas === null) { sideWas = next.hidden; next.hidden = true; }
    else if (!on && sideWas !== null) { next.hidden = sideWas; sideWas = null; }
    paintPanes();   // it hides the panes while liveOn
    $("#live-side", root).hidden = !on;
    $("#live-run", root).hidden = !on;
    $("#empty-run", root).hidden = on || !!current;
    $("#run-view", root).hidden = on || !current;
    $("#practice-flag", root).hidden = on || !(current && current.practice);
    $("#export", root).hidden = on || !current || !current._file || !!current.practice;
    $("#cmp-wrap", root).hidden = on || !(compare && current && compare.test === current.test);
  }
  function paintLive(L) {
    const t = L && L.test;
    const on = !!(t && t.running && Object.values(LOOPS).some(v => v.test === t.test));
    if (on !== liveOn) {
      liveOn = on;
      liveDrawn = -1;
      if (on) titleWas = $("#res-title", root).textContent;
      else $("#res-title", root).textContent = titleWas;   // a result, when one comes, retitles it
      liveViews(on);
    }
    if (!on) return;
    sayText($("#res-title", root), `${testName(t.test)} · running now`);
    const r = App.RunLive.run(), n = r ? r.rows.length : 0;
    const what = !n ? "" : r.kind === "steer"
      ? `${App.RunLive.who()}: the angle (solid) against the setpoint (dashed), from where each started.`
      : "each wheel's speed (solid) against the speed asked (dashed).";
    sayText($("#live-what", root), [App.stepWords(t), what].filter(Boolean).join(" · ") || "Starting.");
    const key = n || "none " + t.state;   // no rows yet: redrawn only when the state changes
    if (key === liveDrawn) return;
    liveDrawn = key;
    const s = n ? App.RunLive.series() : null;
    const cv = $("#live-plot", root);
    Plot.draw(cv, s
      ? { series: s.main, xlabel: "s", ylabel: App.RunLive.ylabel(), xrange: [0, Math.max(5, s.x[s.x.length - 1] || 0)] }
      : { series: [], empty: t.state === "WAITING" ? "Waiting for the deadman: the graph starts when the robot does."
        : "Waiting for the robot to start: the graph draws as it moves." });
    if (sizeLive()) Plot.draw(cv, cv._plotOpts);
  }
  // Where the screen holds Tune to its height (style.css .tune), the live graph takes what its column
  // leaves, measured once it has its legend: the column never scrolls, and nothing else moves.
  function sizeLive() {
    const col = $(".tune-plots", root), panel = col && col.firstElementChild, cv = $("#live-plot", root);
    if (!col || !panel || !cv || $("#live-run", root).hidden) return false;
    if (getComputedStyle(col).overflowY !== "auto") {
      if (!root.style.getPropertyValue("--live-h")) return false;
      root.style.removeProperty("--live-h");
      return true;
    }
    const h = Math.max(128, Math.floor(cv.clientHeight + col.clientHeight - panel.offsetHeight - 2));
    if (Math.abs(h - cv.clientHeight) < 3) return false;
    root.style.setProperty("--live-h", h + "px");
    return true;
  }
  // Decision 194: the encoder warning and the auto-sync gaps follow the live data (10 a second), not the
  // state poll (once a second, and skipped while gains are being typed).
  App.on("live", L => { if (root.classList.contains("on")) { paintLive(L); paintEncWarn(); paintSync(); } });
  window.addEventListener("resize", () => { if (liveOn && sizeLive()) Plot.draw($("#live-plot", root), $("#live-plot", root)._plotOpts); });

  // Decision 268: a run at several driving levels opens on the level that scored worst (the one to fix),
  // with a chip per level to read the others.
  function showLevels(docs) {
    const scored = d => { const s = (d.report || {}).score; return typeof s === "number" ? s : 101; };
    levelDocs = docs.length > 1 ? docs : null;
    show(docs.length > 1 ? docs.reduce((w, d) => scored(d) < scored(w) ? d : w) : docs[0]);
  }

  function paintLevels(doc) {
    const el = $("#lvl-strip", root);
    if (!el) return;
    if (levelDocs && !levelDocs.includes(doc)) levelDocs = null;
    if (!levelDocs) { el.hidden = true; el.innerHTML = ""; return; }
    const lvOf = d => { const m = d.meta || {}, a = d.args || {}; const v = Math.round(+(m.level != null ? m.level : a.level)); return [0, 1, 2].includes(v) ? v : 1; };
    el.innerHTML = `<span class="muted">Driving levels:</span>` + levelDocs.map((d, k) => {
      const s = (d.report || {}).score, lv = lvOf(d);
      const cls = s == null ? "" : s >= 100 ? "good" : s >= 80 ? "info" : "warn";
      return `<button class="chip ${cls}${d === doc ? " on" : ""}" data-lvl-doc="${k}" role="radio" aria-checked="${d === doc}" data-tip="tune.level.${LEVEL_KEY[lv]}">${LEVEL_WORD[lv]} ${s == null ? "no score" : s}</button>`;
    }).join("");
    el.hidden = false;
    el.querySelectorAll("[data-lvl-doc]").forEach(b => { b.onclick = () => show(levelDocs[+b.dataset.lvlDoc]); });
  }

  function show(doc) {
    if (liveOn) { liveOn = false; liveViews(false); }
    paintLevels(doc);
    latestSeq++;   // a run shown on purpose: a latest-run fetch still on its way never replaces it
    if (current && current.test === doc.test) compare = current;
    current = doc;
    zoom = null;
    stepSel = null;
    xmod = 0;
    whatIf = { values: {}, pred: null, seq: whatIf.seq };
    const where = doc.practice ? "practice pod" : whereWord(doc.env || "").toLowerCase();
    $("#res-title", root).textContent = [testName(doc.test), where, clock(doc.saved || (doc._file || "").slice(0, 15))]
      .filter(Boolean).join(" · ") + (doc.outcome && doc.outcome !== "DONE" ? ` · ${doc.outcome.toLowerCase()}` : "");
    $("#res-file", root).textContent = doc._file || "";
    // Decision 188 (and 184): what about this run to know before reading its graph, said under its
    // title where it can't be missed. Shown again only by a run that has it.
    const rep = doc.report || {}, flags = [];
    if ((rep.flipped || []).length) flags.push(`Turned around 180°: ${rep.flipped.map(abbr).join(", ")}. YAGSL runs `
      + `${rep.flipped.length === 1 ? "that wheel" : "those wheels"} backward on purpose, so ${rep.flipped.length === 1 ? "its" : "their"} speed reads negative; judged with the flip.`);
    // Decision 194: pods whose two steering encoders were apart once settled, in this run.
    const apart = Object.entries(rep.modules || {}).filter(([, v]) => (v.motor_vs_absolute_deg || 0) > (rep.encoder_warn_deg || 1.0))
      .map(([m, v]) => `${abbr(m)} ${(+v.motor_vs_absolute_deg).toFixed(1)}°`);
    if (doc.test === "steer_step" && apart.length) flags.push(`Steering encoders apart when settled: ${apart.join(", ")} (gear backlash or drift; auto-sync can correct it).`);
    if (rep.mixed && Object.keys(rep.mixed).length) flags.push(`The pods ran different gains (${Object.entries(rep.mixed)
      .map(([m, d]) => `${abbr(m)}: ${d}`).join("; ")}): no advice from this run.`);
    const fl = $("#res-flags", root);
    fl.innerHTML = flags.map(f => `<span>${esc(f)}</span>`).join("");
    fl.hidden = !flags.length;
    $("#export", root).hidden = !doc._file || !!doc.practice;
    $("#cmp-wrap", root).hidden = !(compare && compare.test === doc.test);
    $("#empty-run", root).hidden = true;
    $("#run-view", root).hidden = false;
    $("#practice-flag", root).hidden = !doc.practice;
    paintExplain();
    redraw();
    paintSteps();
    paintMetrics();
    paintReport();
    $$("#history tr", root).forEach(tr => tr.toggleAttribute("aria-current", tr.dataset.f === doc._file));
  }

  // Decision 577: a saved run opened from Runs or Troubleshoot. Tune picks that run's own test, so its gains, its
  // Run button and its earlier runs are the ones beside it, and the newest run of another test never takes its
  // place (it did: every saved run but a steering one gave way to the newest steering run). A run no test here
  // makes (CAN load, a mechanism's) stays until a test is picked.
  let asked = null;
  function showSaved(doc) {
    const l = LOOPS[loop].test === doc.test ? loop : Object.keys(LOOPS).find(k => LOOPS[k].test === doc.test);
    if (l && l !== loop) {
      loop = l;
      setStage(STAGE_LOOPS[stage].includes(l) ? stage : "whole");
    }
    asked = doc;
    show(doc);
  }

  async function loadHistory() {
    if (loop === "steer") loadBacklash();   // decision 197: a new steering run may move it
    const r = await App.api("/api/runs");
    const test = LOOPS[loop].test;
    // This robot's runs only: "same gains" against another robot's run means nothing.
    const mine = x => !x.robot || !App.state.project || x.robot === App.state.project;
    const list = (r.runs || []).filter(x => x.test === test && mine(x)).slice(0, 12);
    // What each run changed from the one before it (the list is newest first).
    const changed = (x, prev) => {
      if (!prev) return "";
      const a = prev.gains || {}, b = x.gains || {};
      const d = gainDiff(x.test, a, b);
      return d.length ? d.slice(0, 2).map(k => `${gainName(k)} → ${num(b[k] || 0)}`).join(", ") + (d.length > 2 ? ` +${d.length - 2}` : "") : "same gains";
    };
    $("#history", root).innerHTML = list.length ? `<table class="t"><caption class="sr">Earlier runs of this test</caption>
      <thead><tr><th>When</th><th>Where</th><th class="num" data-tip="tune.hist-score" data-quiet>Score</th><th data-tip="tune.hist-changed" data-quiet>Changed</th></tr></thead><tbody>${list.map((x, i) => `<tr data-f="${esc(x.file)}">
      <td class="nowrap"><button class="linkbtn" data-open="${esc(x.file)}">${esc(clock(x.saved))}</button></td><td>${x.practice ? "practice" : esc(whereWord(x.env || "").toLowerCase())}</td>
      <td class="num">${x.score == null || (x.outcome && x.outcome !== "DONE") ? "–" : x.score}</td><td class="small">${esc(changed(x, list[i + 1]))}</td></tr>`).join("")}</tbody></table>`
      : `<span class="hint">None yet for this test.</span>`;
    $$("#history [data-open]", root).forEach(b => b.onclick = async () => show(await podView(b.dataset.open)));
    if (current) $$("#history tr", root).forEach(tr => tr.toggleAttribute("aria-current", tr.dataset.f === current._file));
    if ((!current || (current.test !== test && current !== asked)) && list.length) openLatest(list, test);
  }

  // Nothing on screen yet, and this test has runs: open the newest one for where it would run now (the
  // robot's, or the practice pod's), so a mentor coming back sees the last result (decision 156). A run
  // started meanwhile, or another test picked, wins.
  let latestSeq = 0;
  async function openLatest(list, test) {
    // Decision 215: the newest run that finished; a stopped one (no score, its reason from then) only
    // when this test has nothing else.
    // Decision 519: connected to the robot, its own runs before the simulator's (and the other way round).
    const kind = list.filter(x => (target === "practice") === !!x.practice), sim = App.connected() && App.env() === "SIM";
    const same = kind.filter(x => (x.env === "SIM") === sim), here = App.connected() && same.length ? same : kind;
    const mine = here.find(x => !x.outcome || x.outcome === "DONE") || here[0] || list[0];
    const seq = ++latestSeq;
    const doc = await podView(mine.file);
    if (seq !== latestSeq || (current && (current.test === test || current === asked)) || LOOPS[loop].test !== test || !doc || doc.ok === false) return;
    show(doc);
  }

  async function saveGains() {
    if (target === "practice") { App.toast("Practice gains are not the robot's. Try them on the robot, then save."); return; }
    if (loop === "slip") { App.toast("Use Try this on the recommended limit to write it to the files."); return; }
    if (loop === "backlash") { App.toast("Nothing to save from this test: it measures the gearboxes."); return; }
    const L = { steer: "Steer", drive: "Drive" }[loop];
    let prefix = { steer: ["Steer", "EncoderSync"], drive: ["Drive"], ff: ["FF"], spin: ["Chassis", "EncoderSync"], straight: ["Chassis", "EncoderSync"] }[loop];
    // Each pod: this pod's own (and the shared ramp and filters it shows). Whole: the shared gains, and
    // every pod's own, so a pod that now runs the shared gains no longer overrides them in the files.
    if (L && stage === "pod") prefix = [`Pod/${podName()}/${L}/`, `${L}/RampS`, ...(L === "Drive" ? ["Drive/Vel"] : [])];
    else if (L) prefix = [L, ...App.modules().map(m => `Pod/${m}/${L}/`)];
    await App.previewAndSave({ kind: "gains", keys: prefix }, "Save the gains the robot is running");
  }

  // The faults on what this test runs: the steer motors (one module's, when one is picked), the drive
  // motors, or all of them and the gyro for a chassis test. None for the practice pod.
  const MODNAME = { FL: "front left", FR: "front right", BL: "back left", BR: "back right" };
  function faultScope() {
    if (target === "practice") return null;
    if (loop === "steer") return { kind: "steer", module, quiet: true, what: module === "ALL" ? "the steer motors" : `the ${MODNAME[module] || module} steer motor` };
    if (loop === "drive" && stage === "pod") return { kind: "drive", module: pod, quiet: true, what: `the ${MODNAME[pod]} drive motor` };
    if (["drive", "ff", "slip"].includes(loop)) return { kind: "drive", quiet: true, what: "the drive motors" };
    return { kind: "swerve", gyro: true, quiet: true, what: "the swerve motors and the gyro" };
  }

  // ---------------------------------------------------------------- controls
  function setStage(s) {
    stage = s;
    module = stage === "pod" ? pod : "ALL";
    $$("#stageseg button", root).forEach(b => b.classList.toggle("on", b.dataset.stage === s));
    $("#podgroup", root).hidden = s !== "pod";
    $$("#loopseg button", root).forEach(b => {
      const k = b.dataset.loop;
      b.hidden = !STAGE_LOOPS[s].includes(k);
      b.textContent = (s === "pod" ? POD_LABEL : WHOLE_LABEL)[k] || LOOPS[k].label;
    });
    setLoop(STAGE_LOOPS[s].includes(loop) ? loop : STAGE_LOOPS[s][0]);
  }
  function setPod(p) {
    pod = p;
    if (stage === "pod") module = pod;
    $$("#podseg button", root).forEach(b => b.classList.toggle("on", b.dataset.pod === p));
    edits = {};
    current = null;
    sync();
    loadHistory();
  }

  function setLoop(l) {
    loop = l;
    asked = null;
    edits = {};
    if (!LOOPS[l].practice) target = "robot";
    $$("#loopseg button", root).forEach(b => b.classList.toggle("on", b.dataset.loop === l));
    $("#blurb", root).innerHTML = Learn.link(stage === "pod" && POD_BLURB[l] ? POD_BLURB[l] : LOOPS[l].blurb, 3)
      + (stage === "pod" ? ' <span class="podkeys">Keys <kbd>[</kbd> and <kbd>]</kbd> step through the pods.</span>' : "");
    $("#modrow", root).hidden = !LEVELED_LOOPS.includes(l);
    sync();
    loadHistory();
  }

  function sync() {
    $$("#targetseg button", root).forEach(b => {
      b.classList.toggle("on", b.dataset.t === target);
      b.disabled = b.dataset.t === "practice" && !LOOPS[loop].practice;
      // Decision 160: the choice names what it runs on: "Simulator", "Robot 1745", "Robot (not connected)".
      if (b.dataset.t === "robot" && b.textContent !== App.targetWord()) b.textContent = App.targetWord();
    });
    $$("#surfseg button", root).forEach(b => b.classList.toggle("on", b.dataset.s === surface));
    $("#surfacerow", root).hidden = target !== "practice";
    const why = needs();
    // Decision 183 (Black team 12-03: scrolling to reach things): a blocker stays a box; an instruction
    // is a line of hint text, so Run and Earlier runs keep their place on a 1920x1080 laptop.
    $("#needs", root).innerHTML = !why.text ? "" : why.block ? `<div class="callout warn">${esc(why.text)}</div>`
      : `<p class="hint">${esc(why.text)}</p>`;
    $("#run", root).disabled = why.block;
    // The auto-tuner, for steering and drive speed: each pod's own gains in the Each pod stage, the shared
    // ones in Whole drive train (decision 180).
    // Decision 235: Feedforward has its auto-tune too, the drive one that measures it first (PIDF, decision 228).
    $("#auto", root).hidden = !(loop === "steer" || loop === "drive" || loop === "ff" || loop === "heading");
    const autoWord = loop === "ff" ? "Auto-tune PIDF\u2026" : "Auto-tune\u2026";
    if ($("#auto", root).textContent !== autoWord) $("#auto", root).textContent = autoWord;
    // Decision 160: one Run. With a result of this very test showing, it reads "Run again" (the
    // result card no longer has its own), in the same place, so the button never moves.
    const again = !!current && current.test === LOOPS[loop].test && !!current.practice === (target === "practice");
    const runB = $("#run", root), runText = (target === "practice" ? "Run on the practice pod" : runWords())
      .replace(/^Run/, again ? "Run again" : "Run");
    const runClass = "btn " + (target === "practice" ? "primary" : "moves");
    if (runB.textContent !== runText) runB.textContent = runText;
    if (runB.className !== runClass) runB.className = runClass;
    $("#apply", root).textContent = target === "practice" ? "Use these" : "Apply live";
    setHidden($("#autosend-wrap", root), target === "practice");
    // On the practice pod nothing reaches the robot: these work on a read-only link too.
    App.needsLibrary($("#run", root), target !== "practice");
    App.needsLibrary($("#apply", root), target !== "practice");
    // Each picker is one choice: a radio group, one Tab stop, the arrow keys choose (decision 156).
    App.paintRadios($(".tune-picks", root));
    paintGains();
  }

  $$("#loopseg button", root).forEach(b => b.onclick = () => setLoop(b.dataset.loop));
  // Decision 259 (12-05 UX log: clicks on a group's name, "What" or "Which pod", did nothing): the name
  // takes you to that group's chosen option, ready for the arrow keys.
  $$(".tune-group > .tg-l", root).forEach(l => l.onclick = () => {
    const g = l.parentElement, b = $("button[aria-checked='true']", g) || $("button", g);
    if (b) b.focus();
  });
  $$("#stageseg button", root).forEach(b => b.onclick = () => setStage(b.dataset.stage));
  $$("#podseg button", root).forEach(b => b.onclick = () => setPod(b.dataset.pod));
  // [ and ] step to the pod before or after, on this screen, outside a text field and a dialog. Never
  // Space: on the Driver Station laptop that is the E-STOP.
  document.addEventListener("keydown", e => {
    if (e.key !== "[" && e.key !== "]") return;
    if (e.ctrlKey || e.metaKey || e.altKey || !root.classList.contains("on") || stage !== "pod") return;
    if (!$("#modal").hidden || (e.target.closest && e.target.closest("input, select, textarea, [contenteditable]"))) return;
    const keys = Object.keys(PODS), i = keys.indexOf(pod);
    const next = keys[(i + (e.key === "]" ? 1 : keys.length - 1)) % keys.length];
    e.preventDefault();
    setPod(next);
    const b = $(`#podseg button[data-pod="${next}"]`, root);
    if (b && root.contains(document.activeElement) && document.activeElement.closest("#podseg")) b.focus();
    App.toast(PODS[next]);
  });
  $$("#targetseg button", root).forEach(b => b.onclick = () => { target = b.dataset.t; edits = {}; sync(); });
  $$("#surfseg button", root).forEach(b => b.onclick = () => { surface = b.dataset.s; sync(); });
  $("#level", root).value = level;
  $("#level", root).onchange = e => {
    level = e.target.value;
    try { localStorage.setItem("slothtune.tune.level", level); } catch (err) { /* storage blocked */ }
  };
  $("#run", root).onclick = run;
  $("#auto", root).onclick = () => AutoTuneUI.open({ loop: loop === "ff" ? "drive" : loop, ffFirst: loop === "ff" ? true : undefined,
    target, surface, shared: stage === "whole" && target !== "practice",
    gains: target === "practice" ? (practiceGains || fromFiles()) : null });
  // Decision 238: every drive-train auto-tune in order, from this tab whatever is picked.
  $("#tuneall", root).onclick = () => AutoTuneUI.open({ loop: "drive", full: true, ffFirst: true, target, surface,
    shared: stage === "whole" && target !== "practice", gains: target === "practice" ? (practiceGains || fromFiles()) : null });
  AutoTuneUI.attach($("#autotune", root));
  $("#try-practice", root).onclick = () => { target = "practice"; edits = {}; sync(); run(); };
  $("#export", root).onclick = async () => {
    if (!current || !current._file) return;
    const r = await App.api("/api/export", { file: current._file });
    App.toast(r.ok ? `Wrote ${r.path}. Open it in AdvantageScope${r.sysid ? " or SysId" : ""}.` : (r.error || "Export failed."), 8000);
  };
  $("#apply", root).onclick = () => applyEdits();  // needs-library: #apply
  $("#revert", root).onclick = () => { clearTimeout(autoTimer); autoTimer = null; edits = {}; paintGains(); };
  $("#sync-on", root).onchange = sendSync;
  $("#sync-db", root).onchange = sendSync;
  // Decision 195: the warning's line is the robot's, kept in its slothtune.json; changing it previews the
  // file change like any other save. The laptop only: the robot doesn't use it.
  $("#enc-warn-deg", root).onchange = async e => {
    const v = +e.target.value;
    if (!(Number.isFinite(v) && v >= 0.2 && v <= 10)) { App.toast("Between 0.2 and 10 degrees."); e.target.value = String(encoderWarnDeg()); return; }
    await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["steerEncoderWarnDeg"], value: v },
      `Warn when steering encoders are ${v}° apart`);
    e.target.blur();
  };
  $("#autosend", root).checked = autoSend;
  $("#autosend", root).onchange = e => {
    autoSend = e.target.checked;
    try { localStorage.setItem("slothtune.autosend", autoSend ? "1" : "0"); } catch (err) { /* storage blocked */ }
    if (autoSend) autoSendSoon(); else { clearTimeout(autoTimer); autoTimer = null; }
  };
  $("#save", root).onclick = saveGains;
  $("#cmp", root).onchange = redraw;
  $("#xmod", root).onchange = e => { xmod = +e.target.value; whatIf = { values: {}, pred: null, seq: whatIf.seq }; paintStory(); paintWhatIf(); redraw(); };
  $("#wi-reset", root).onclick = () => { whatIf = { values: {}, pred: null, seq: whatIf.seq + 1 }; paintWhatIf(); redraw(); };
  $("#wi-use", root).onclick = () => {
    if (!Object.keys(whatIf.values).length) { App.toast("Drag a slider first."); return; }
    Object.assign(edits, podifyAll(whatIf.values));
    paintGains();
    App.toast(target === "practice" ? "In the gains box. Press Use these, then Run, to check the prediction." : "In the gains box. Apply live and Run to see what the robot really does.", 6000);
  };
  window.addEventListener("resize", redraw);

  App.on("state", () => { if (root.classList.contains("on") && !Object.keys(edits).length) { sync(); } });
  App.on("lint", () => { practiceGains = null; paintGains(); });
  // Opened: the runs again (this robot's, now the robot is known), and the newest if nothing shows.
  App.on("tab", t => { if (t === "tune") { sync(); redraw(); paintLive(App.live); loadHistory(); } });
  App.on("run", doc => { if (root.classList.contains("on")) return; if (Object.values(LOOPS).some(v => v.test === doc.test)) show(doc); });

  // On a phone the earlier-runs list starts closed, so the result isn't pushed below it.
  if (window.matchMedia && matchMedia("(max-width: 900px)").matches) $("#history-panel", root).open = false;
  setPod("FL");
  setStage("pod");
  Faults.mount($("#tune-faults", root), faultScope);
  return {
    open(l, opts = {}) {
      if (opts.target) target = opts.target;
      if (opts.fresh) {
        // From the Guide: every pod together, the standard steps. A one-corner run (the
        // troubleshooter's "pick FL only") never stands in for all four.
        level = "all";
        const p = $("#level", root);
        if (p) p.value = "all";
      }
      // One part: the tuner on that pod only (a replaced or misbehaving one).
      if (opts.module) setPod(abbr(opts.module));
      loop = l;
      setStage(opts.module && STAGE_LOOPS.pod.includes(l) ? "pod" : opts.fresh || !STAGE_LOOPS.pod.includes(l) ? "whole" : stage);
      App.show("tune");
    },
    show: showSaved,
  };
})();
