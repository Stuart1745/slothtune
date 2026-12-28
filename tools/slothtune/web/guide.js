// The Guide (decision 293, Stuart 12-09: Day and the Guide merged into ONE page): every step of
// the robot's record (session.STEPS), stage by stage, in the order that keeps each step honest -
// signs before gains, blocks before floor, steering before speed - and the step picked, in place.
//
// A step the Guide walks itself (2.3 Sensor health, 2.4–2.6 the hand check, the tuning runs) shows
// its page here: where the robot must be, what to press, the result and why it matters. Every other
// step (1.1 two networks, 2.1 every controller heard in Motors) shows its how-to here too: what to do,
// when it passes, the tool that does it, Mark done, and its command for a terminal. Each step shows its
// one ID ("2.3": stages.py serves them, decision 161). Above the step, Today: the session, and Next.
//
// It opens on the next step not done, checks the robot is where that step needs it, and ticks a step
// only from what it measured on the real robot: the simulator and the practice pod teach, but never
// tick. Progress is kept for each robot (server: progress.py), in ONE record (decision 146): a step is
// done whoever did it (a session check on the command line, a mark here, a tool, a run).
"use strict";

const Guide = (() => {
  const root = $("#tab-guide");
  let progress = { runs: {} }, active = null, picked = false, lastWhere = null, handView = "";
  // What a step last showed (a run's verdict, the offsets table), kept across repaints: a new run
  // or a lint refresh repaints the Guide, and must not wipe the result the student is reading.
  const shown = {};

  // The newest real result of a test, recorded by the server when the run was saved.
  const result = (test, env) => (progress.runs || {})[`${test}/${env}`];
  const graded = (test, env, pass = 100) => { const r = result(test, env); return !r ? "todo" : r.score >= pass ? "done" : "attention"; };
  // Steering on the floor is done at every goal, or when nothing is left to tune ("as good as its
  // limits allow": the hardware, not the gains).
  const steerFloor = () => { const r = result("steer_step", "FIELD"); return !r ? "todo" : (r.score === 100 || r.limited) ? "done" : "attention"; };
  // The straight line is graded on a ground truth: a tape entered in Runs, or AprilTags.
  const straightDone = () => { const r = result("straight", "FIELD"); return !r ? "todo" : r.needs_truth ? "attention" : r.score === 100 ? "done" : "attention"; };
  let dirErr = null;  // the directions run's own verdict: a wheel it saw drive backwards
  const sim = () => App.practice();

  // The swerve configuration's findings: PathPlanner's auto checks are for whoever writes the autos.
  const swerveLint = () => ((App.lint && App.lint.findings) || []).filter(f => !String(f.id || "").startsWith("pathplanner"));

  // env: where the robot must be. DISABLED means the Driver Station has it disabled; null means
  // the laptop alone. "where" is the plain description shown under the step's name.
  const STEPS = [
    { id: "connect", env: null, learn: ["control_loop", "gear_ratio", "current_limit"], title: "Connect and check the configuration", where: "Laptop, robot on",
      why: "Most swerve problems are a wrong number in a JSON file. The tool reads every file, does the physics, and lists what does not add up - before anything moves.",
      need: ["The laptop on the robot's network (or the simulator running)"],
      get todo() { const p = ($("#project") || {}).value; return [`Pick this robot's code in the first menu at the top${p ? ` (now: ${p})` : ""}.`, "Press Connect.", "Read every red and orange item on the Get connected screen (1 Get connected on the top bar). Fix the red swerve ones before going on; auto (PathPlanner) problems don't block swerve tuning."]; },
      // Done only when Day's record says the Get connected stage is (decision 146), so the Guide opens
      // where Day's Next is (decision 158). A live connection is live state, said as such in the body,
      // never this step done (decision 152).
      status: () => {
        const c = dayCounts.connect;
        if (App.connected() && swerveLint().some(f => f.level === "error")) return "attention";
        return c && c.of > 0 && c.done >= c.of ? "done" : "todo";
      },
      body: () => {
        const f = swerveLint(), auto = ((App.lint && App.lint.findings) || []).length - f.length;
        const e = f.filter(x => x.level === "error").length, w = f.filter(x => x.level === "warn").length;
        const n = (k, word) => `<b>${k}</b> ${word}${k === 1 ? "" : "s"}`;
        const c = dayCounts.connect;
        const live = !App.connected() ? "Not connected." : `<span class="g-live"><b>Live now:</b> connected to ${sim() ? "the simulator" : "the robot"}.</span>`;
        return `<p>${live} The swerve configuration has ${n(e, "error")} and ${n(w, "warning")}${auto > 0 ? `, plus ${auto} auto (PathPlanner) item${auto === 1 ? "" : "s"} for whoever writes the autos` : ""}.</p>
          ${c ? `<p class="small g-day-count">This stage: <b>${esc(c.short)}, ${c.done} of ${c.of} steps done</b>. Connecting here is not those steps checked.</p>` : ""}
          <div class="row"><button class="btn primary" data-go="config" data-tip="guide.config">Open Get connected</button></div>`;
      } },

    { id: "health", env: "DISABLED", learn: ["quantization", "motor_encoder", "absolute_encoder"], title: "Sensor health", where: "Robot disabled",
      why: "A noisy encoder or a drifting gyro makes every later number wrong. Three seconds standing still finds a noisy or slipped encoder. A gyro's drift is too small to see in three seconds, so it gets a minute of its own in the Calibrate tab.",
      need: ["Robot on, disabled, not moving"],
      todo: ["Leave the robot completely still.", "Press Run health check.",
             { html: `Once per robot, and after the gyro is moved: ${HowTo.link("Calibrate: Gyro", { tab: "calibrate", panel: "cal-gyro" })}, Record a minute still.` }],
      run: { label: "Run health check", test: "capture", args: { duration_s: 3 }, record: "health" },
      status: () => progress.health === "pass" ? "done" : progress.health === "fail" ? "attention" : "todo" },

    { id: "hand", env: "DISABLED", learn: ["hand_check", "coast_mode", "inversion", "motor_encoder", "absolute_encoder", "gear_ratio"], title: "Hand check: every direction", where: "Robot disabled, motors coasting",
      why: "Every later test assumes it knows which way is positive. A backwards sign makes a module run away or fight the others, and it looks like a tuning problem. Turning things by hand finds it in a minute, with nothing powered.",
      need: ["Robot disabled", "Somewhere to stand at each corner"],
      todo: ["First turn every module so its wheel points straight ahead with the bevel gear (the gear on the side of the wheel) facing the robot's LEFT side. A module turned the other way reads backwards, and flipping its setting would hide the real mistake.",
             "Press Record wheels (20 s). Roll each wheel so its TOP moves toward the front of the robot, about one turn. Do all four, one direction only.",
             "Press Record steering (20 s). Turn each module counter-clockwise, seen from above, about a quarter turn. All four, one direction only.",
             "Press Record the gyro (20 s). Robot on the floor: turn the whole robot counter-clockwise, seen from above, about a quarter turn, by hand. Its heading must go up: counter-clockwise is positive.",
             "Every row must say AGREES, and 'motor per module' must be 1.00 ± 0.03."],
      status: () => progress.hand === "pass" ? "done" : progress.hand === "fail" ? "attention" : "todo",
      body: () => `<div class="row"><button class="btn primary" id="g-hw" data-needs-library data-robot data-tip="guide.hw">Record wheels</button><button class="btn primary" id="g-hs" data-needs-library data-robot data-tip="guide.hs">Record steering</button><button class="btn primary" id="g-hg" data-needs-library data-robot data-tip="guide.hg">Record the gyro</button>${offline()}</div>
        <div id="g-hand" class="verdicts">${handView}</div>`,
      mount: box => {
        const go = async (kind) => {
          try {
            App.toast(kind === "wheel" ? "Recording: roll each wheel forward now." : kind === "gyro" ? "Recording: turn the whole robot counter-clockwise now."
              : "Recording: turn each module counter-clockwise now.", 6000);
            const doc = await App.runTest("capture", "ALL", { duration_s: 20, coast: 1 });  // needs-library: #g-hw, #g-hs, #g-hg
            const v = await App.api("/api/handcheck", { file: doc._file, kind, sign: 1 });
            if (kind === "gyro") {
              const g = v.gyro || {}, h = g.heading || {}, ok = h.verdict === "AGREES";
              handView = handView.replace(/<h3 data-k="gyro">[\s\S]*?(?=<h3 data-k=|$)/, "")
                + `<h3 data-k="gyro">Gyro</h3><div class="verdict"><span class="level ${ok ? "ok" : "error"}" data-tip="guide.verdict">${esc(h.verdict || "NO_DATA")}</span>
                  turned ${fmt(h.net || 0, 1)}° (counter-clockwise reads positive when it AGREES)</div>`
                + (h.verdict === "INVERTED" ? `<p class="hint">The gyro reads counter-clockwise as negative: field-relative driving would turn the wrong way. <button class="btn small" id="g-imu-fix" data-tip="guide.imufix">Flip invertedIMU…</button></p>`
                  : ok ? "" : `<p class="hint">NO_MOTION: turn it further (a quarter turn), or the gyro isn't reporting (the top bar). AMBIGUOUS: turn one way only.</p>`);
              const next = { ...progress, handGyro: ok ? "pass" : "fail" };
              next.hand = ["handWheel", "handSteer", "handGyro"].every(k => next[k] === "pass") ? "pass"
                : ["handWheel", "handSteer", "handGyro"].some(k => next[k] === "fail") ? "fail" : "partial";
              await mark({ handGyro: next.handGyro, hand: next.hand });
              paint();
              const fix = $("#g-imu-fix", root);
              if (fix && g.fix) fix.onclick = () => App.previewAndSave({ kind: "edit", file: g.fix.file, path: g.fix.path, value: g.fix.value }, "Flip the gyro's direction");
              return;
            }
            const steerOk = r => r.absolute.verdict === "AGREES" && r.motor.verdict === "AGREES" && Math.abs(r.motor_per_module_deg - 1) < 0.03;
            // The badge shows what is wrong, worst first: AGREES only when the row is right.
            const steerWord = r => r.absolute.verdict !== "AGREES" ? r.absolute.verdict : r.motor.verdict !== "AGREES" ? "MOTOR " + r.motor.verdict
              : Math.abs(r.motor_per_module_deg - 1) >= 0.03 ? "RATIO" : "AGREES";
            const rows = Object.entries(v).map(([name, r]) => kind === "wheel"
              ? `<div class="verdict"><span class="level ${r.drive.verdict === "AGREES" ? "ok" : "error"}" data-tip="guide.verdict">${r.drive.verdict}</span><b>${abbr(name)}</b> wheel: drive encoder moved ${U.length(r.drive.net, 1)}</div>`
              : `<div class="verdict"><span class="level ${steerOk(r) ? "ok" : "error"}" data-tip="guide.verdict">${steerWord(r)}</span>
                 <b>${abbr(name)}</b> steering: absolute ${fmt(r.absolute.net, 1)}°, motor encoder ${r.motor.verdict} ${fmt(r.motor.net, 1)}°, motor per module ${fmt(r.motor_per_module_deg, 3)}</div>`);
            const ok = Object.values(v).every(r => kind === "wheel" ? r.drive.verdict === "AGREES" : steerOk(r));
            handView = handView.replace(new RegExp(`<h3 data-k="${kind}">[\\s\\S]*?(?=<h3 data-k=|$)`), "")
              + `<h3 data-k="${kind}">${kind === "wheel" ? "Wheels" : "Steering"}</h3>` + rows.join("") +
              (ok ? "" : `<p class="hint">INVERTED: flip that setting for that module. NO_MOTION: it did not move far enough, or that sensor is not reporting. AMBIGUOUS: it was rocked; move it one way only and record again. RATIO: the steering motor turned a different number of degrees than the module, so the gear ratio in the files is wrong. <button class="btn small" data-trouble="${kind === "wheel" ? "wheel_backwards" : "gear_ratio"}">Open Troubleshoot</button></p>`);
            const k = kind === "wheel" ? "handWheel" : "handSteer";
            const next = { ...progress, [k]: ok ? "pass" : "fail" };
            next.hand = ["handWheel", "handSteer", "handGyro"].every(k => next[k] === "pass") ? "pass"
              : ["handWheel", "handSteer", "handGyro"].some(k => next[k] === "fail") ? "fail" : "partial";
            await mark({ [k]: next[k], hand: next.hand });
            paint();
          } catch (e) { App.toast(e.message, 6000); }
        };
        box.addEventListener("click", e => { const b = e.target.closest("[data-trouble]"); if (b) Trouble.open(b.dataset.trouble); });
        $("#g-hw", box).onclick = () => go("wheel");
        $("#g-hs", box).onclick = () => go("steer");
        $("#g-hg", box).onclick = () => go("gyro");
      } },

    { id: "offsets", env: "DISABLED", learn: ["offset", "absolute_encoder", "bevel_gear", "straight_edge", "hold_still", "coast_mode", "redeploy"], title: "Set the wheel offsets", where: "Robot disabled, motors coasting",
      why: "The offset tells the code where 'straight ahead' is for each module. One degree off is about 2 in of sideways drift for every 10 ft driven. Copied or rounded offsets are the most common swerve fault.",
      need: ["A straight-edge (a long level or a piece of aluminum extrusion)"],
      todo: ["Turn every module so its wheel points straight ahead with its bevel gear facing the robot's LEFT side. All four the same way.",
             "Hold a straight-edge against the front pair of wheels, then the back pair, so each pair lines up. Square the edge to the frame first: the same distance from the frame rail at both ends.",
             "Press Capture offsets and keep the wheels still for 4 seconds.",
             "Review the change, Write files, redeploy, then press Verify: every module must read within 2° of zero."],
      status: () => progress.offsets === "verified" ? "done" : progress.offsets === "written" ? "attention" : "todo",
      body: () => `<div class="row"><button class="btn primary" id="g-off" data-needs-library data-robot data-tip="guide.off">Capture offsets</button><button class="btn" data-deploy data-tip="util.code-deploy">Deploy…</button><button class="btn" id="g-ver" data-robot data-tip="guide.ver">Verify after redeploy</button>${offline()}</div><div id="g-offres">${shown.offsets || ""}</div>`,
      mount: box => {
        $("#g-off", box).onclick = async () => {
          try {
            const doc = await App.runTest("capture", "ALL", { duration_s: 4, coast: 1 });  // needs-library: #g-off
            const res = await App.api("/api/offsets", { file: doc._file });
            shown.offsets = `<table class="t"><tr><th>Module</th><th class="num" data-tip="guide.off-reads" data-quiet>Reads</th><th class="num" data-tip="guide.off-now" data-quiet>Offset now</th><th class="num" data-tip="guide.off-new" data-quiet>New offset</th><th></th></tr>${Object.entries(res).map(([n, r]) =>
              `<tr><td>${abbr(n)}</td><td class="num">${fmt(r.reading_deg, 2)}°</td><td class="num">${fmt(r.old, 2)}°</td><td class="num">${fmt(r.new, 2)}°</td><td>${r.steady ? "" : "moved: capture again"}</td></tr>`).join("")}</table>`;
            paint();
            if (Object.values(res).every(r => r.steady) && await App.previewAndSave({ kind: "offsets", file: doc._file }, "Write the new offsets")) {
              await mark({ offsets: "written" }); paint();
            }
          } catch (e) { App.toast(e.message, 6000); }
        };
        $("#g-ver", box).onclick = async () => {
          const live = App.live && App.live.live;
          if (!live) { App.toast("Connect first."); return; }
          const bad = (live.steer || []).map((a, i) => [App.modules()[i], wrap180(a)]).filter(([, e]) => Math.abs(e) > 2);
          if (bad.length) App.toast("Still off: " + bad.map(([n, e]) => `${abbr(n)} ${fmt(e, 1)}°`).join(", ") + ". Is the new code deployed and the wheels straight?", 7000);
          else if (await mark({ offsets: "verified" })) { paint(); App.toast("Every wheel reads straight."); }
        };
      } },

    { id: "directions", env: "BLOCKS", learn: ["inversion", "environment"], pic27: "status", title: "On blocks: every wheel drives the right way", where: "On blocks",
      why: "With the robot in the air you can watch each tire. A wheel that rolls backwards fights the other three and drags the robot sideways.",
      need: ["Blocks under the frame, all four wheels clear", "The tool set to On blocks", "The robot enabled in the Driver Station (Teleop or Test; Utility on a 2027 SystemCore): the first step that turns a motor",
             "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["Enable the robot in the Driver Station (Teleop or Test; Utility on a 2027 SystemCore mode). The wheels stay still until you press Run.",
             "Press Run directions, then hold the deadman. The wheels give a short kick first: the tool checking they spin free, off the floor. Then watch the TOP of each tire while the speed is positive: it must roll toward the front of the robot.", "Tick each wheel that did, then Confirm."],
      run: { label: "Run directions: spins every wheel", test: "drive_step", args: { s0: 0.4, s1: 0, s2: -0.4, s3: 0, hold_s: 1.5 } },
      status: () => progress.directions === "pass" ? "done" : progress.directions === "fail" ? "attention" : "todo",
      body: () => `<div class="row">${App.modules().map(m => `<label class="row" data-tip="guide.dir"><input type="checkbox" class="g-dir" value="${esc(m)}" ${((progress.dirs || {})[m]) ? "checked" : ""}> ${abbr(m)} rolled forward</label>`).join("")}</div>
        <div class="row"><button class="btn" id="g-dirok" data-tip="guide.dirok">Confirm</button></div>`,
      mount: box => {
        $("#g-dirok", box).onclick = async () => {
          const dirs = {};
          $$(".g-dir", box).forEach(c => { dirs[c.value] = c.checked; });
          let pass = Object.values(dirs).every(Boolean);
          if (pass && dirErr) { App.toast("The run itself says: " + dirErr + ". Watch the tires again.", 7000); pass = false; }
          if (await mark({ dirs, directions: pass ? "pass" : "fail" })) paint();
          if (!pass) Trouble.open("wheel_backwards");
        };
      } },

    { id: "geometry", env: "DISABLED", learn: ["wheel_size", "gear_ratio", "coast_mode"], title: "Measure the robot: module positions and wheel sizes", where: "On the floor, robot disabled",
      why: "Odometry turns wheel turns into distance with the wheel size, and robot turns into module speeds with the module positions. Measured once and then trusted for everything after - the feedforward's kV is in volts per unit of wheel speed, so the wheel size must be right before it is measured.",
      need: ["A tape measure", "10 ft of straight floor", "Robot disabled"],
      todo: [{ html: `${HowTo.link("Calibrate: Module positions", { tab: "calibrate", panel: "cal-positions" })}: measure wheelbase and track width between wheel centers, compare, save.` },
             { html: `${HowTo.link("Calibrate: Wheel sizes", { tab: "calibrate", panel: "cal-wheels" })}: record a 10 ft push in coast, type the distance, measure, save.` },
             "Redeploy, then come back and press Mark as done."],
      body: () => `<div class="row"><button class="btn primary" data-go="calibrate" data-tip="guide.calibrate">Open Calibrate</button>
        <button class="btn" data-deploy data-tip="util.code-deploy">Deploy…</button>
        <button class="btn" id="g-geo-done" data-tip="guide.mark">${progress.geometry === "done" ? "Done ✓ (press to undo)" : "Mark as done"}</button></div>`,
      mount: box => {
        $("#g-geo-done", box).onclick = async () => { if (await mark({ geometry: progress.geometry === "done" ? "" : "done" })) paint(); };
      },
      status: () => progress.geometry === "done" || ["cal_positions", "cal_wheels"].every(k => (progress[k] || {}).result === "pass") ? "done" : "todo" },

    { id: "steer-blocks", env: "BLOCKS", learn: ["step_response", "kP", "kD", "dead_time", "saturation"], title: "Steering, on blocks", where: "On blocks",
      why: "Get the steering loop stable and quick in the air first, where nothing fights it. It passes at 80 out of 100 here: the floor finishes the job.",
      need: ["On blocks, robot enabled", "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["Open the tuner (Steering, Robot).", "Run, read the advice, press Try this, run again. Repeat until it scores 80 or more (the score is on the result, under the run's title).", "Do not save yet: the floor will change the numbers."],
      tune: "steer",
      status: () => graded("steer_step", "BLOCKS", 80) },

    { id: "steer-floor", env: "FIELD", learn: ["carpet_scrub", "steady_state_error", "kI", "iZone", "what_if"], title: "Steering, on the floor", where: "On the floor (the robot does not drive)",
      why: "Carpet holds a wheel still until the loop pushes hard enough. Gains that look perfect on blocks usually leave each wheel a few degrees short on carpet - and that is sideways drift.",
      need: ["Robot on carpet, enabled", "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["Open the tuner (Steering, Robot). The wheels turn in place; the robot stays put.", "Follow the advice until every goal is met.", "Save to files."],
      tune: "steer",
      status: steerFloor },

    { id: "slip", env: "FIELD", learn: ["traction", "slip_current", "current_limit"], title: "Find where the wheels slip", where: "On the floor, front bumper against a solid wall",
      why: "The drive current limit decides how hard the robot can accelerate. Above the current where a wheel breaks loose, more current only spins the wheel: it wastes battery, wears the tread, and makes odometry count distance the robot never traveled. This measures that current on your carpet, for each corner, so the limit sits just below it instead of at a datasheet number.",
      need: ["A solid wall: the field wall or a shop wall, not a table or a door", "Carpet like the competition's", "A fresh battery", "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["With the robot DISABLED, put the front bumper flat against the wall, every wheel pointing straight at it. Then everyone steps back, nobody between the robot and the wall, and the robot is enabled.",
             "Open the tuner (Slip current, Robot) and Run. The push builds over a few seconds; each wheel chirps once as it slips and is cut at once.",
             "Press Try this on the recommended limit and Write the file. Change PathPlanner's drive current limit to match, redeploy, then measure the feedforward."],
      tune: "slip",
      status: () => graded("slip", "FIELD") },

    { id: "ff", env: "FIELD", learn: ["feedforward", "kS", "kV", "kA", "r_squared"], title: "Measure the feedforward", where: "On the floor, about 10 ft clear",
      why: "Out of the box YAGSL guesses the drive voltage from the motor datasheet, with nothing for friction and nothing for acceleration. Measured per module, the wheel is within a few percent of its target before the PID does anything.",
      need: ["10 ft or more of clear carpet ahead", "A fresh battery", "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["Open the tuner (Feedforward, Robot) and Run. The robot drives forward and back several feet.", "Press Try this when it offers the measured feedforward (if it asks for something else first, do that): it applies them and opens Drive speed, the next step.",
             { html: `Then, in ${HowTo.link("Calibrate: Mass and moment of inertia", { tab: "calibrate", panel: "cal-moi" })}, save the robot's weight (the inspection weight plus bumpers and battery) and measure its moment of inertia: PathPlanner needs both.` },
             "Once a season, and after any drive motor is swapped, run Feedforward on blocks too: each wheel spins free there, so the tool compares those runs to spot a motor getting weaker."],
      tune: "ff",
      status: () => graded("drive_ff", "FIELD") },

    { id: "drive", env: "FIELD", learn: ["feedback", "kP", "velocity_filter", "ff_uses_setpoint"], title: "Drive speed", where: "On the floor",
      why: "With the feedforward measured, the drive PID only has to correct small errors, so it can stay gentle and quiet.",
      need: ["Clear carpet", "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["Open the tuner (Drive speed, Robot).", "Follow the advice until every goal is met.", "Save to files.",
             // Decision 198 (Stuart 12-04): the drive gearboxes' slack, measured on the same carpet.
             "Then measure each drive gearbox's slack: Tune drive train, Whole drive train, Drive backlash. Gentle pushes, too small to move the robot; the test stops if it moves."],
      tune: "drive",
      status: () => graded("drive_step", "FIELD") },

    { id: "spin", env: "FIELD", learn: ["swerve_module", "module_flip", "gyro"], title: "Spin check", where: "On the floor, clear all round",
      why: "Command, gyro and wheels must agree on how fast the robot turns. This finds an inverted gyro and module positions entered wrong.",
      need: ["About 3 ft clear all round", "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["Open the tuner (Spin, Robot) and Run.", "Fix anything it reports."],
      tune: "spin",
      status: () => graded("spin", "FIELD") },

    { id: "straight", env: "FIELD", learn: ["wheel_size", "gear_ratio", "offset"], title: "Straight line", where: "On the floor, 10 ft clear",
      why: "The acceptance test. With no heading correction, whatever the robot does is the drivetrain itself.",
      need: ["A tape measure and a tape mark at the start (AprilTags in view at both ends do it instead)", "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["Mark the floor at the robot's center.", "Open the tuner (Straight line, Robot) and Run. It stops at the far end.", "Measure from the start mark to the robot's center where it stopped, in inches, and enter it in Runs (Measured with a tape). This step ticks only once a tape (or AprilTags) measured the run."],
      tune: "straight",
      status: straightDone },

    { id: "sticks", env: "FIELD", learn: ["field_relative", "robot_mode"], pic27: "gamepad", title: "Drive it with the sticks", where: "On the floor, clear all round",
      why: "Every test so far drove the robot from the tools. The driver's sticks go through the robot code's own mapping, and a sign flipped there makes the robot drive backwards or turn the wrong way at the first match. The 2026 shop runbook called it the likeliest surprise of the day.",
      need: ["About 6 ft clear all round", "The driver's joystick in Driver Station port 0", "The robot enabled in Teleop, at low speed"],
      todo: ["Stand behind the robot, facing the way it faces. Push the LEFT stick gently forward: the robot must drive away from you.",
             "Push the LEFT stick gently left: the robot must slide to your left, without turning.",
             "Push the RIGHT stick gently left: the robot must turn counter-clockwise (to its left), seen from above.",
             "Disable, then press the button that says what happened."],
      status: () => progress.sticks === "pass" ? "done" : progress.sticks === "fail" ? "attention" : "todo",
      body: () => `<div class="row"><button class="btn primary" id="g-sticks-ok" data-tip="guide.sticks.ok">All three went the right way</button>
        <button class="btn" id="g-sticks-bad" data-tip="guide.sticks.bad">Something went the wrong way</button></div>`,
      mount: box => {
        $("#g-sticks-ok", box).onclick = async () => { if (await mark({ sticks: "pass" })) paint(); };
        $("#g-sticks-bad", box).onclick = async () => { if (await mark({ sticks: "fail" })) paint(); Trouble.open("robot_wrong_direction"); };
      } },

    // Decision 305 (Stuart 12-10): YAGSL's heading correction, tuned after the drivetrain passed without it.
    { id: "heading", env: "FIELD", learn: ["heading_correction", "feedback", "overshoot"], title: "Heading hold", where: "On the floor, 10 ft clear",
      why: "With heading correction on, YAGSL holds the robot's heading whenever it drives with the turn stick centered, using its heading PID. Tune that PID here, after the straight line passed with no correction at all: correction hides a drivetrain fault, it doesn't fix it.",
      need: ["10 ft clear ahead and 3 ft each side", "Someone holding the deadman for the whole run: the tester's joystick right bumper (port 1), or Hold to run on screen"],
      todo: ["Open the tuner (Heading, Robot) and Run, or Auto-tune to let it tune kP and kD round by round.",
             "When it meets every goal, Save: the heading PID goes to controllerproperties.json.",
             "To turn heading correction on: Tune's gains, Heading correction 1, and Save (slothtune.json). Deploy to keep it, then drive it with the sticks again."],
      tune: "heading",
      status: () => graded("heading", "FIELD") },

    { id: "profile", env: null, title: "Advanced: second-order motion profiles", where: "After steering and drive pass on the floor",
      learn: ["motion_profile", "trapezoid_profile", "cruise_velocity", "max_acceleration", "ff_uses_setpoint", "maxmotion_position", "maxmotion_velocity", "allowed_profile_error"],
      why: "A step asks a mechanism to be somewhere instantly; a motion profile plans a path it can actually follow, limiting both speed and acceleration. That is second-order control, and REV's MAXMotion runs it inside the SPARK. It only helps once the first-order loops - feedforward and PID - are already right, so this step stays locked until they pass.",
      need: ["Steering on the floor and drive speed both passing their goals"],
      todo: ["Read the lessons below, in order.", "The profile tuner arrives here once the first-order steps pass on a real robot."],
      status: () => firstOrderDone() ? "optional" : "locked" },

    { id: "commit", env: null, title: "Save and commit", where: "Laptop",
      why: "Gains changed live are gone at the next restart. The files in the repository are the robot's real settings.",
      need: ["git"],
      todo: ["Save gains for steering, drive and feedforward (each tuner has Save to files).", "Redeploy, reconnect, and check the Live tab's startup list shows the measured feedforward.",
             "Commit on your branch with a message saying what was measured, and open a pull request.",
             "If the team deploys from its own repository, pass the values on: Utilities, Robot code, Compare settings."],
      status: () => progress.commit === "done" ? "done" : "todo",
      body: () => `<div class="row"><button class="btn" data-deploy data-tip="util.code-deploy">Deploy…</button><button class="btn" id="g-commit" data-tip="guide.mark">${progress.commit === "done" ? "Done ✓ (press to undo)" : "Mark done"}</button></div>`,
      mount: box => { $("#g-commit", box).onclick = async () => { if (await mark({ commit: progress.commit === "done" ? "" : "done" })) paint(); }; } },
  ];

  // A step's state from the record. Live state (connected now) is never a step's state (decision 158).
  const STATE_WORD = { done: "✓ Done", attention: "Needs a look", locked: "Locked", optional: "Optional" };
  // The rail's mark is the state, as every rail's is; the number is Day's ID, beside the title.
  const MARK = { done: "✓", attention: "!" };
  // Each step's stage, as the top bar has them (stages.py writes each stage's Guide steps there): the
  // rail's groups until Day's list (/api/day) answers with the same, counted.
  const STAGE = {};
  $$(".tabs .stage").forEach(s => (s.dataset.guide || "").split(" ").filter(Boolean).forEach(id => {
    STAGE[id] = { id: s.dataset.stage, n: s.dataset.n, short: s.dataset.short };
  }));
  // A robot action needs a robot: off while nothing is connected, and the reason sits beside it.
  const offline = () => `<span class="small muted g-offline" id="g-offline"${App.connected() ? " hidden" : ""}>Connect first (Connect, at the top of the page).</span>`;
  const SAFETY = {
    FIELD: "the robot moves. Bumpers on before it goes on the floor. Clear the space, set On the floor with real measurements, and give the deadman to someone watching the robot. Disable it before anyone walks up to it; enable only when everyone is clear.",
    BLOCKS: "the wheels spin while the deadman is held, starting with a short kick that checks they are off the floor. All four must be clear of the floor, and hands, hair and cables clear of every wheel. Disable before anyone touches a wheel.",
  };
  // A step whose risk differs from its place's: steering on carpet turns the wheels, not the robot.
  const SAFETY_STEP = {
    "steer-floor": "the wheels turn on the carpet; the robot stays put but can twitch. Bumpers on, feet clear of the wheels, deadman held, and disable before anyone touches it.",
    sticks: "the robot drives from the driver's sticks, with no deadman: bumpers on, everyone clear, gentle pushes, and someone at the Driver Station ready to disable.",
  };

  // Saves marks a person or a measurement set. In the simulator nothing is ticked: it teaches the
  // steps, but its sensors are perfect, so its results say nothing about the robot.
  async function mark(changes) {
    if (sim()) { App.toast(`${App.practiceWords()}: the result shows, but nothing is ticked. Tick steps on the real robot.`, 5000); return false; }
    progress = await App.api("/api/progress", changes);
    progress.runs = progress.runs || {};
    return true;
  }

  // First-order tuning is done when steering on the floor and drive speed both pass.
  function firstOrderDone() {
    const d = result("drive_step", "FIELD");
    return steerFloor() === "done" && !!(d && d.score === 100);
  }

  // The robot's steps (session.py, through stages.py /api/day): a page of the Guide's own that is
  // one step takes that step's name, and one that covers several says which, so no work is named twice.
  let dayGuide = null, dayCounts = {}, dayNext = null, dayData = null;
  function take(d) {
    dayData = d;
    // Each stage's count, fresh on every refresh: the one count (stages.day), never one of its own.
    dayCounts = Object.fromEntries((d.stages || []).map(s => [s.id, s]));
    // The next step not done: the Guide opens on it (decision 161).
    dayNext = d.next || null;
    if (dayGuide) return;
    dayGuide = d.guide;
    STEPS.forEach(s => { const g = dayGuide[s.id]; if (g && g.title) Object.assign(s, { title: g.title }); });
  }
  async function names() {
    const d = await App.api("/api/day");
    if (d && d.ok !== false && d.guide) take(d);
  }
  const covers = id => ((dayGuide || {})[id] || {}).covers || [];
  // A page that walks a whole stage without being any one step of it (Connect, 1.1–1.6) is not a row
  // of its own: its steps are, one by one, each with its own how-to and Mark done (decision 293).
  const shownStep = s => { const g = (dayGuide || {})[s.id]; return !g || covers(s.id).length > 0 || !(g.walks || []).length; };
  // Where a step is (decisions 154, 161): its one ID, served (never worked out here): "Step 2.3 of
  // Bring-up", "Steps 2.4–2.6 of Bring-up". A page of the Guide's own (measuring the robot,
  // profiles, saving) has no number and says so.
  function onDay(s) {
    if (s.day) return { num: s.day.num, text: `Step ${s.day.num} of ${s.day.stage_short}`, short: s.day.stage_short };
    const g = (dayGuide || {})[s.id];
    if (!g || !g.num) return { num: "", text: "" };
    return { num: g.num, text: `${g.num.includes("–") ? "Steps" : "Step"} ${g.num} of ${g.short}`, short: g.short };
  }
  // A step done in a tool, or by a person's own look (1.1 two networks, 2.1 every controller heard in
  // Motors): shown in its place, in its own words, with the way to its tool and Mark done.
  const DAY = "day:";
  const WORD = { pass: "passed", warn: "passed, with a warning", fail: "failed", person: "waiting for a person to look",
    skip: "skipped", error: "the check broke" };
  const BY = { day: "marked by a person", mark: "marked by a person", check: "checked in a session", guide: "measured here",
    run: "from a saved run", tool: "found by its tool" };
  const dayState = d => DONE.includes(d.state) ? "done" : ["fail", "error", "person"].includes(d.state) ? "attention" : d.optional ? "optional" : "todo";
  function dayItem(d, st) {
    const day = Object.assign({}, d, { stage: st.id, stage_short: st.short });
    const conn = STEPS.find(s => s.id === "connect");
    return { id: DAY + d.id, day, title: d.title, where: d.where, todo: d.do || [], need: [],
      // The configuration step is where the stage's why lives: most swerve problems are a number in a file.
      why: d.id === "config" ? conn.why : "", learn: d.id === "config" ? conn.learn : [],
      status: () => dayState(d), body: () => dayBody(day), mount: box => dayMount(box, day) };
  }
  // Its how-to's buttons: the tool (the one primary action), then Mark done or Undo, then the command.
  function dayBody(d) {
    const done = DONE.includes(d.state), mine = done && ["day", "mark"].includes(d.by);
    const rec = d.state ? `<p class="small muted cl-rec">On the record: <b>${esc(WORD[d.state] || d.state)}</b>${BY[d.by] ? `, ${BY[d.by]}` : ""}.</p>` : "";
    // Decision 423: a step that passed before and fails now says since when; its last verdicts sit under it.
    const was = (d.regress ? `<p class="small cl-regress" data-tip="day.regress"><b>${esc(d.regress)}.</b> What changed in between?</p>` : "")
      + ((d.history || []).length ? `<details class="small cl-hist"><summary data-tip="day.history">Its last ${d.history.length} results</summary>
        <ul>${d.history.map(h => `<li><span class="mono">${esc(h.when || "earlier")}</span> <b>${esc(WORD[h.verdict] || h.verdict || "mark undone")}</b>${BY[h.by] ? `, ${BY[h.by]}` : ""}${h.note ? `: ${esc(h.note)}` : ""}</li>`).join("")}</ul></details>` : "");
    const markB = practice() ? "" : mine
      ? `<button class="btn small" data-cl-mark="" data-tip="day.undo" aria-label="Undo the mark: ${esc(d.num)} ${esc(d.title)}">Undo the mark</button>`
      : done ? "" : `<button class="btn small" data-cl-mark="pass" data-tip="day.mark" aria-label="Mark done: ${esc(d.num)} ${esc(d.title)}">Mark done…</button>`;
    return `${d.passes ? `<p><b>It passes when:</b> ${esc(d.passes)}</p>` : ""}${rec}${was}
      ${d.go || markB ? `<div class="row">${d.go ? `<button class="btn primary" data-cl-open data-tip="day.open">Open ${esc(d.tool || "it")} →</button>` : ""}${markB}</div>` : ""}
      ${markB && !mine ? `<p class="small muted">Mark done when you checked it yourself${d.go ? `; ${esc(d.tool || "its tool")} ticks it on its own when it finds it done` : ""}.</p>` : ""}
      ${d.command ? terminal([[d.person ? `Mark ${d.num} done` : `Check ${d.num} in a session`, d.command]]) : ""}`;
  }
  function dayMount(box, d) {
    const o = $("[data-cl-open]", box);
    if (o) o.onclick = () => HowTo.go(d.go);
    const m = $("[data-cl-mark]", box);
    if (m) m.onclick = () => m.dataset.clMark ? confirmMark(d) : markStep(d.id, "");
  }
  // Every row, in the record's order: a page of the Guide's own once, where its first step is; every
  // other step on its own; the pages with no number after the page before them in the Guide's order.
  function path() {
    if (!dayGuide) return STEPS.filter(shownStep);
    const out = [], seen = new Set();
    Object.values(dayCounts).forEach(st => (st.steps || []).forEach(d => {
      const g = d.go && d.go.guide && STEPS.find(s => s.id === d.go.guide);
      if (g && shownStep(g)) { if (!seen.has(g.id)) { seen.add(g.id); out.push(g); } } else out.push(dayItem(d, st));
    }));
    STEPS.filter(s => shownStep(s) && !covers(s.id).length).forEach(s => {
      const prev = STEPS.slice(0, STEPS.indexOf(s)).reverse().find(p => out.includes(p));
      out.splice(prev ? out.indexOf(prev) + 1 : out.length, 0, s);
    });
    return out;
  }
  // The row a step's name opens: a page that walks a whole stage opens on its first step not done.
  function resolve(id) {
    const s = STEPS.find(x => x.id === id);
    if (!s || shownStep(s) || !dayGuide) return id;
    const g = dayGuide[id], steps = ((dayCounts[g.stage] || {}).steps || []).filter(d => (g.walks || []).includes(d.id));
    const d = steps.find(x => !DONE.includes(x.state) && !x.optional) || steps[0];
    return d ? DAY + d.id : id;
  }
  // The row of the next step not done (the record's Next).
  function nextRow() {
    if (!dayNext) return null;
    const g = dayNext.guide && STEPS.find(s => s.id === dayNext.guide);
    return g && shownStep(g) ? g.id : DAY + dayNext.id;
  }
  // A step's stage, from the record's list once it has answered: {id, n, short, done, of}.
  function stageOfStep(id) {
    if (id.startsWith(DAY)) return Object.values(dayCounts).find(st => (st.steps || []).some(d => DAY + d.id === id)) || { id: null, n: "", short: "" };
    const g = (dayGuide || {})[id];
    const k = g ? g.stage : (STAGE[id] || {}).id;
    return dayCounts[k] || STAGE[id] || { id: k, n: "", short: "" };
  }

  // ---- Today (what the Day page was): the session, the next step, and the terminal's commands.
  const practice = () => !!(dayData && dayData.practice) || App.practice();
  // The command line, for whoever runs the session from a terminal: there, never in the way.
  function terminal(cmds) {
    return `<details class="day-cli small"><summary data-tip="day.cli">From a terminal</summary>
      ${cmds.map(([what, cmd]) => `<div class="day-cli-row"><span class="muted">${esc(what)}</span><code class="day-cmd">${esc(cmd)}</code><button class="btn small" data-copy="${esc(cmd)}" data-tip="day.copy" aria-label="Copy: ${esc(what)}">Copy</button></div>`).join("")}</details>`;
  }
  function today() {
    const d = dayData;
    if (!d) return "";
    const ses = d.session, n = dayNext, needStart = !ses || !ses.today;
    const start = `py -3.12 tools/slothtune session start --project "${d.project || "Black team"}"`;
    const who = !ses ? `No session yet${d.project ? ` for <b>${esc(d.project)}</b>` : ""}. What is done counts anyway; a session also keeps a record of the day.`
      : `${ses.today ? "Session" : "The last session"} for <b>${esc(ses.project || "")}</b>${ses.who ? ` with ${esc(ses.who)}` : ""}, started ${esc(ses.started_text || "")}.`
        + (ses.sim && !practice() ? ` <span class="muted">That session was in the simulator: the steps show the robot's record.</span>` : "");
    const cmds = [...(needStart ? [["Start today's session", start]] : []),
      n ? [n.person ? `Mark ${n.num} ${n.title} done` : `Check ${n.num} ${n.title}`, n.command] : ["The day's report", "py -3.12 tools/slothtune session report"]];
    const nr = nextRow();
    const next = !n ? `<b class="cl-done">Every step is done.</b>`
      : nr === active ? `<span class="small muted cl-on-next">This is the next step to do.</span>`
        : `<button class="btn" id="cl-next" data-tip="day.next">Next: ${esc(n.num)} ${esc(n.title)} →</button>`;
    return `<div class="panel cl-today" aria-label="Today">
      <div class="cl-ses"><h2>${ses && !ses.today ? "The last session" : "Today"}</h2>
        <p class="small">${who}</p>
        ${practice() ? `<p class="small day-practice">${App.practiceTag()} <span class="muted">Connected to the simulator. The steps and counts are ${esc(App.recordWord.toLowerCase())}; nothing done here is added to it.</span></p>` : ""}
        ${needStart ? `<button class="btn small" id="cl-start" data-tip="day.start">Start today's session</button>` : ""}</div>
      <div class="cl-next">${next}${terminal(cmds)}</div></div>`;
  }
  // A person's mark is their own word that a step passed: it asks once, naming the step by its ID and
  // showing what passing means (decision 161). One confirm, focused, so Enter marks it; Esc or Cancel
  // leaves it as it was (Esc still sends ABORT while a test runs: app.js).
  function confirmMark(s) {
    if (!s) return;
    App.modal(`<h2>Mark ${esc(s.num)} ${esc(s.title)} done?</h2>
      <p>You checked it yourself. The Guide and the tools will all show it done for this robot.</p>
      ${s.passes ? `<p><b>It passes when:</b> ${esc(s.passes)}</p>` : ""}
      <div class="row"><button class="btn primary" id="m-mark" data-tip="day.mark-yes" autofocus>Mark ${esc(s.num)} done</button>
        <button class="btn" id="m-cancel">Cancel</button></div>`, box => {
      $("#m-cancel", box).onclick = () => App.closeModal();
      $("#m-mark", box).onclick = () => { App.closeModal(); markStep(s.id, "pass"); };
    });
  }
  // A mark into the robot's one record (and today's session, if one is open): every page shows it.
  async function markStep(step, verdict) {
    const d = await App.api("/api/step", { step, verdict });
    if (d.ok === false) { App.toast(d.error, 6000); return; }
    App.toast(verdict ? "Marked done." : "Mark undone.");
    // The step on screen marked done: on to the next one, as Next would.
    if (verdict && active === DAY + step) picked = false;
    await refresh();
    const back = (verdict ? $("#gbody h2", root) : $("[data-cl-mark]", root)) || $("#gbody h2", root);
    if (back) back.focus();
  }
  async function startSession() {
    const d = await App.api("/api/session/start", {});
    if (d.ok === false) { App.toast(d.error, 6000); return; }
    App.toast(d.sim ? `Simulator session started. ${App.practiceWords()}.` : "Session started.");
    await refresh();
  }
  async function copy(text) {
    try { await navigator.clipboard.writeText(text); App.toast("Copied."); }
    catch (e) { App.toast("Select the command and copy it: this browser won't let the page."); }
  }

  // Decision 423: the record's steps a page covers that passed before and fail now, each with since when.
  const daySteps = () => Object.values(dayCounts).flatMap(st => st.steps || []);
  function regressed(s) {
    const ids = s.day ? [] : covers(s.id).map(c => c.id);
    return daySteps().filter(d => ids.includes(d.id) && d.regress);
  }

  // A step that is some of the record's steps: their state in the one record (/api/progress "states").
  // Every one done is done; one failed, or waiting for a person, needs a look.
  const DONE = ["pass", "warn", "skip"];
  function joined(s) {
    const cs = covers(s.id);
    if (!cs.length) return s.own();
    const vs = cs.map(c => (progress.states || {})[c.id]);
    if (vs.every(v => DONE.includes(v))) return "done";
    if (vs.some(v => ["fail", "error", "person"].includes(v))) return "attention";
    return "todo";
  }
  STEPS.forEach(s => { s.own = s.status; s.status = () => joined(s); });

  async function refresh() {
    [progress] = await Promise.all([App.api("/api/progress"), names()]);
    progress.runs = progress.runs || {};
    if (!picked) {
      // The next step not done, always (decision 161): its page here, or its how-to when a tool does it.
      // With every step done, the first page of the Guide's own not done (profiles, saving).
      const todo = s => !["done", "locked", "optional"].includes(s.status());
      const list = path();
      active = nextRow() || (list.find(todo) || list[list.length - 1]).id;
    } else active = resolve(active);
    paint();
  }

  // Is the robot where this step needs it? Checked against the live robot, never assumed.
  function whereRow(step) {
    if (!step.env) return "";
    const tip = `data-tip="guide.where"`;
    if (!App.connected()) return `<div class="need-where unmet" ${tip}><b>Needs:</b> ${esc(step.where)}. Connect first.</div>`;
    if (sim()) return `<div class="need-where practice" ${tip}>${App.practiceTag()} <span>Results show; nothing is ticked for the robot.</span></div>`;
    if (step.env === "DISABLED") {
      const m = ((App.live || {}).live || {}).mode;
      return m === "DISABLED" ? `<div class="need-where met" ${tip}><b>✓ Ready:</b> the robot is disabled.</div>`
        : `<div class="need-where unmet" ${tip}><b>Not ready:</b> disable the robot in the Driver Station first.</div>`;
    }
    const now = App.env();
    return now === step.env
      ? `<div class="need-where met" ${tip}><b>✓ Ready:</b> the tool is set to ${whereWord(now)}.</div>`
      : `<div class="need-where unmet" ${tip}><b>Not ready:</b> this step needs ${whereWord(step.env)}; the tool is set to ${esc(whereWord(now))}.
           <button class="btn primary" id="g-where">Set: ${whereWord(step.env)}</button></div>`;
  }
  // State ticks repaint ONLY this row: a full paint would wipe hand-check results and ticked boxes.
  function paintWhere() {
    const box = $("#g-where-row", root), step = path().find(s => s.id === active);
    if (!box || !step) return;
    const off = !App.connected();
    $$("[data-robot]", root).forEach(b => {
      if (b.disabled !== off) b.disabled = off;
      // The reason joins whatever else describes it (Explain's line), and leaves with the cause.
      const ids = (b.getAttribute("aria-describedby") || "").split(/\s+/).filter(x => x && x !== "g-offline");
      if (off) ids.push("g-offline");
      if (ids.length) setAttr(b, "aria-describedby", ids.join(" ")); else b.removeAttribute("aria-describedby");
    });
    setHidden($("#g-offline", root), !off);
    const html = whereRow(step);
    if (html === lastWhere) return;
    lastWhere = html;
    box.innerHTML = html;
    const b = $("#g-where", box);
    if (b) b.onclick = () => openEnvironment(step.env);
  }

  function go(id, focus = true) {
    const to = resolve(id);
    // Before the record has answered, a name is kept and resolved when it does (refresh).
    if (!dayGuide || path().some(s => s.id === to)) { active = to; picked = true; }
    if (root.classList.contains("on")) paint(focus); else App.show("guide");
  }

  function paint(focus = false) {
    // Redoing one part takes the tab over until the person goes back to the whole path.
    if (Parts.on) { Parts.paint(); return; }
    const list = path();
    const idx = Math.max(0, list.findIndex(s => s.id === active));
    const step = list[idx];
    if (dayGuide) active = step.id;   // Today's Next compares with the step on screen
    const st = step.status(), next = list[idx + 1];
    // Every step in a rail, grouped by stage with the stage's count (stages.day): one line each, with
    // its one ID (a page of the Guide's own has none), the mark its state, "in Motors" when a tool
    // does it; the open one says more. Decision 206: each stage lists every one of its steps, in order.
    const groups = [];
    list.forEach(s => {
      const ss = s.status(), st = stageOfStep(s.id), d = onDay(s);
      let g = groups[groups.length - 1];
      if (!g || g.st.id !== st.id) groups.push(g = { st, items: [] });
      const tool = s.day && s.day.go ? ` <span class="st">· in ${esc(s.day.tool || "a tool")}</span>` : "";
      const tipId = s.day ? "day" : s.id;   // a tool's step: one tip for all of them
      g.items.push(`<li><button class="rail-item ${s.id === step.id ? "on" : ""} ${ss}${d.num ? "" : " extra"}" data-s="${esc(s.id)}" data-cl-step="${esc(s.id)}" data-tip="guide.step.${tipId}" data-quiet ${s.id === step.id ? `aria-current="step"` : ""}>
        <span class="n" aria-hidden="true">${MARK[ss] || ""}</span>
        <span class="t"><span class="tt">${d.num ? `<span class="sid">${esc(d.num)}</span> ` : ""}${esc(s.title)}</span>${STATE_WORD[ss] ? ` <span class="st">· ${STATE_WORD[ss]}</span>` : ""}${tool}<span class="sr">${d.text ? `. ${esc(d.text)}` : ". An extra step, with no number"}</span><span class="d">${esc(s.where)}</span></span></button></li>`);
    });
    const rail = groups.map(({ st, items }) => {
      const count = st.of != null && st.done != null ? ` <span class="rail-count">· ${st.done} of ${st.of} done</span>` : "";
      return `<h3 class="rail-group">${st.n ? `${st.n}. ` : ""}${esc(st.short || "")}${count}</h3><ol class="rail">${items.join("")}</ol>`;
    }).join("");
    const here = onDay(step), nextDay = next ? onDay(next) : null;
    root.innerHTML = `<div class="jobs">
      <nav class="panel rail-panel g-rail" aria-label="Guide">
        <div class="rail-head"><h2 data-tip="guide.rail">Guide</h2></div>
        <p class="small muted g-lede">Every step, stage by stage. Pick one for what to do and why. A step done anywhere is ticked here.</p>
        ${sim() ? `<p class="small g-practice">${App.practiceTag()} <span class="muted">Counts: ${esc(App.recordWord.toLowerCase())}.</span></p>` : ""}
        <div class="row"><button class="btn small" id="g-parts" data-tip="guide.parts">Already set up? Redo one part</button></div>
        ${rail}</nav>
      <div class="cl-main">${today()}
      <div class="panel" id="gbody">
        <div class="g-cols"><div>
          <h2 tabindex="-1">${here.num ? `<span class="sid">${esc(here.num)}</span> ` : ""}${esc(step.title)}</h2>
          <p class="small muted g-on-day">${step.day ? `<b>${esc(here.text)}</b>${step.day.go ? `, done in ${esc(step.day.tool || "a tool")}` : ""}${step.day.optional ? " · optional" : ""}${step.day.person ? " · a person checks it" : ""}.`
            : here.text ? `<b>${esc(here.text)}</b>` : `An extra step in ${esc(stageOfStep(step.id).short || "")}, with no number: the stage's count doesn't include it.`}</p>
          ${covers(step.id).length > 1 ? `<p class="small muted g-covers">Covers: ${covers(step.id).map(c => `${esc(c.num)} ${esc(c.title)}`).join(" · ")}</p>` : ""}
          ${regressed(step).map(d => `<p class="small cl-regress" data-tip="day.regress"><b>${covers(step.id).length > 1 ? `${esc(d.num)} ${esc(d.title)}: ` : ""}${esc(d.regress)}.</b> What changed in between?</p>`).join("")}
          <div id="g-where-row"></div>
          ${SAFETY_STEP[step.id] || SAFETY[step.env] ? `<div class="callout safety"><b>Safety:</b> ${SAFETY_STEP[step.id] || SAFETY[step.env]} Esc or ABORT stops everything.</div>` : ""}
          <div><b>Do this</b><ol class="do">${step.todo.map(t => `<li>${typeof t === "string" ? Learn.link(t, 2) : t.html}</li>`).join("")}</ol></div>
          ${step.run || step.tune ? `<div class="row">
            ${step.run ? `<button class="btn ${runCls(step.run.test)}" id="g-run" data-needs-library data-robot data-tip="guide.run">${esc(step.run.label)}</button>${offline()}` : ""}
            ${step.tune ? `<button class="btn primary" id="g-tune" data-tip="guide.tune">Open the tuner</button>` : ""}
          </div>` : ""}
          ${(st === "done" || st === "optional") && next ? `<div class="row"><button class="btn primary" data-step="${next.id}" data-tip="guide.next">Next: ${nextDay.num ? `${esc(nextDay.num)} ` : ""}${esc(next.title)} →</button></div>` : ""}
        </div><div>
          ${step.need.length ? `<div><b>You need</b><ul style="margin:4px 0 0;padding-left:18px">${step.need.map(n => `<li>${Learn.link(n, 2)}</li>`).join("")}</ul></div>` : ""}
          ${step.pic27 ? Learn.pic27(step.pic27) : ""}
          <div id="g-extra">${step.body ? step.body() : ""}</div>
          <div id="g-result">${shown[step.id] || ""}</div>
          ${step.why ? `<p class="g-why"><b>Why this step:</b> ${Learn.link(step.why, 3)}</p>` : ""}
          ${(step.learn || []).length ? `<div class="row learn-row"><span class="small muted">Learn:</span>${Learn.chips(step.learn)}</div>` : ""}
        </div></div>
      </div></div></div>`;
    lastWhere = null;
    paintWhere();
    // The top bar opens the stage of the step on screen, so the bar and the rail agree.
    if (root.classList.contains("on")) markBar("guide");
    $$("[data-s]", root).forEach(b => b.onclick = () => go(b.dataset.s));
    // Today: Next opens the next step here; the session starts from its button; commands copy.
    const nb = $("#cl-next", root);
    // Next follows the next step again: when it is done, the page moves on with it.
    if (nb) nb.onclick = async () => { picked = false; await refresh(); const h = $("#gbody h2", root); if (h) h.focus(); };
    const sb = $("#cl-start", root);
    if (sb) sb.onclick = startSession;
    $$("[data-copy]", root).forEach(b => b.onclick = () => copy(b.dataset.copy));
    const on = $(".rail-item.on", root);
    if (on) on.scrollIntoView({ block: "nearest" });
    $("#g-parts", root).onclick = () => Parts.open();
    $$("[data-step]", root).forEach(b => b.onclick = () => go(b.dataset.step));
    $$("[data-go]", root).forEach(b => b.onclick = () => App.show(b.dataset.go));
    if (step.mount) step.mount($("#gbody", root));
    // The Guide's runs are on every module with the standard steps, whatever Tune was left on.
    if (step.tune) $("#g-tune", root).onclick = () => Tune.open(step.tune, { target: "robot", fresh: true });
    if (step.run) $("#g-run", root).onclick = async () => {
      if (step.env === "BLOCKS" && App.env() !== "BLOCKS" && !sim()) { openEnvironment("BLOCKS"); return; }
      try {
        const doc = await App.runTest(step.run.test, "ALL", step.run.args);  // needs-library: #g-run
        const rep = doc.report || {};
        shown[step.id] = `<div class="panel"><b>${esc(rep.summary || doc.outcome)}</b>${(rep.findings || []).map(f =>
          `<div class="finding"><div class="head"><span class="level ${f.level}">${f.action && f.action.by === "person" ? "stopped" : f.level}</span><span class="title">${esc(f.title)}</span></div><div class="why">${Learn.link(f.why, 2)}</div></div>`).join("")}</div>`;
        if (step.run.record && doc.outcome === "DONE" && !doc.practice && doc.env !== "SIM") {
          await mark({ [step.run.record]: rep.score === 100 ? "pass" : "fail" });
          // With the time it happened, for a part's checklist ("only since it changed").
          if (step.run.record === "health") await App.api("/api/mark", { key: "cal_health", result: rep.score === 100 ? "pass" : "fail", detail: rep.summary || "" });
        }
        if (step.id === "directions") {
          const e = (rep.findings || []).find(f => f.level === "error");
          dirErr = doc.outcome === "DONE" && e ? e.title : null;
        }
        paint();
      } catch (e) { App.toast(e.message, 6000); }
    };
    // A step picked by a person gets focus; a repaint on a timer or a new run never steals it.
    if (focus) { const h = $("#gbody h2", root); if (h) h.focus(); }
  }

  // The one record changes from elsewhere too (a session check on the command line, a tool finding a
  // step done): look every 5 s while the Guide is open, and repaint only when something changed, so
  // a button being pressed is never replaced under the pointer.
  let poll = null;
  async function follow() {
    if (!root.classList.contains("on") || Parts.on) return;
    const [p, d] = await Promise.all([App.api("/api/progress"), App.api("/api/day")]);
    if (!p || p.ok === false || !d || d.ok === false || !d.guide) return;
    if (JSON.stringify(p.states || {}) === JSON.stringify(progress.states || {}) && JSON.stringify(d) === JSON.stringify(dayData)) return;
    // The next step moved: the Guide moves with it, unless a person picked a step.
    if (!picked) { refresh(); return; }
    progress = p;
    progress.runs = progress.runs || {};
    take(d);
    paint();
  }
  App.on("tab", t => {
    clearInterval(poll);
    if (t !== "guide") return;
    refresh();
    poll = setInterval(follow, 5000);
  });
  App.on("lint", () => { if (root.classList.contains("on")) paint(); });
  App.on("run", () => { if (root.classList.contains("on")) refresh(); });
  App.on("state", () => { if (root.classList.contains("on")) paintWhere(); });
  App.on("live", () => { if (root.classList.contains("on")) paintWhere(); });

  /** A page's own words: why it matters. */
  function info(id) {
    const s = STEPS.find(x => x.id === id);
    return s ? { why: s.why, title: s.title } : null;
  }

  /** The stage of the step on screen (the top bar opens it), a tool's step's own stage too. */
  const activeStage = () => stageOfStep(active || "").id || null;

  return { refresh, firstOrderDone, go, info, active: () => active, activeStage };
})();
