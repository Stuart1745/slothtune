// Calibrate tab: measuring the robot itself - where the modules are and how big the wheels really
// are - so odometry starts from the truth. Each tool says what it can and can't measure.
"use strict";

(() => {
  const root = $("#tab-calibrate");
  let pushRun = null, wheels = null, pushes = [];
  let spots = [], surveyTimer = null;

  root.innerHTML = `
    <div class="jobs" data-jobs="calibrate" data-pair>
      ${HowTo.slot("calibrate")}
      <div class="job-area">
      <div class="panel" id="cal-positions">
        <h2 data-tip="cal.positions">Module positions</h2>
        <div class="grid2">
          <div>
            <svg viewBox="0 0 320 300" class="geo-diagram" role="img" aria-label="Top view of the robot: wheelbase is front axle to back axle, track width is left wheel to right wheel">
              <rect x="50" y="40" width="220" height="220" rx="10" class="frame"></rect>
              <text x="160" y="28" text-anchor="middle" class="lbl">FRONT ▲</text>
              ${[[85, 75], [235, 75], [85, 225], [235, 225]].map(([x, y]) => `<rect x="${x - 9}" y="${y - 18}" width="18" height="36" rx="4" class="wheel"></rect><circle cx="${x}" cy="${y}" r="3" class="axle"></circle>`).join("")}
              <line x1="20" y1="75" x2="20" y2="225" class="dim"></line><line x1="14" y1="75" x2="92" y2="75" class="ext"></line><line x1="14" y1="225" x2="92" y2="225" class="ext"></line>
              <text x="12" y="155" class="lbl" transform="rotate(-90 12 155)" text-anchor="middle">wheelbase</text>
              <line x1="85" y1="285" x2="235" y2="285" class="dim"></line><line x1="85" y1="232" x2="85" y2="292" class="ext"></line><line x1="235" y1="232" x2="235" y2="292" class="ext"></line>
              <text x="160" y="280" class="lbl" text-anchor="middle">track width</text>
            </svg>
          </div>
          <div>
            ${HowTo.steps({ need: "A tape measure. The robot anywhere, disabled.",
              steps: ["Measure between the <b>centers of the wheels</b>, not the frame: the wheels sit inside it.",
                "Wheelbase is front axle to back axle; track width is the middle of a left wheel to the middle of the right one. Inches, to the nearest 1/8.",
                "Type both and press <b>Compare with the files</b>. If a module moves, <b>Save to the robot files</b>, then redeploy."],
              good: "every module within 1/4 in of the files. The tool marks anything further off and offers the change." })}
            <div class="row">
              <label class="small" data-tip="cal.wb">Wheelbase (in) <input class="in-7" type="number" id="cg-wb" step="0.125" min="6" max="40"></label>
              <label class="small" data-tip="cal.tw">Track width (in) <input class="in-7" type="number" id="cg-tw" step="0.125" min="6" max="40"></label>
              <button class="btn" id="cg-tape" data-tip="cal.compare">Compare with the files</button>
            </div>
            <div id="cg-tape-out"></div>
            <details class="cg-each" id="cg-each-box"><summary class="small" data-tip="cal.each">Each module on its own: a frame that isn't even</summary>
              <p class="small">The frame's outside size (no bumpers), then for each wheel two short readings from its axle center: to the nearest front or back edge, and to the nearest left or right edge. On MAXSwerve corner modules each is about 1.75 in.</p>
              <div class="row">
                <label class="small" data-tip="cal.frame-l">Frame front to back (in) <input class="in-6" type="number" id="cg-fl" step="0.125" min="12" max="40"></label>
                <label class="small" data-tip="cal.frame-w">Side to side (in) <input class="in-6" type="number" id="cg-fw" step="0.125" min="12" max="40"></label></div>
              <table class="t small fit-w"><thead><tr><th>Module</th><th data-tip="cal.edge-fb" data-quiet>To the front or back edge (in)</th><th data-tip="cal.edge-lr" data-quiet>To the left or right edge (in)</th></tr></thead>
                <tbody>${App.modules().map(n => `<tr><td>${esc(n)}</td><td><input class="in-6" type="number" step="0.0625" min="0" max="20" data-edge-fb="${esc(n)}" data-tip="cal.edge-fb" data-quiet aria-label="${esc(n)}: to the front or back edge, inches"></td>
                  <td><input class="in-6" type="number" step="0.0625" min="0" max="20" data-edge-lr="${esc(n)}" data-tip="cal.edge-lr" data-quiet aria-label="${esc(n)}: to the left or right edge, inches"></td></tr>`).join("")}</tbody></table>
              <div class="row"><button class="btn" id="cg-each" data-tip="cal.compare-each">Compare with the files</button></div>
              <div id="cg-each-out"></div>
            </details>
            ${HowTo.nextLine("positions")}
          </div>
        </div>
      </div>
      <div class="panel" id="cal-wheels">
        <div class="row spread">
          <h2 data-tip="cal.wheels">Wheel sizes</h2>
          <button class="btn" id="cg-wheel-practice" data-tip="cal.practice" data-quiet>Practice</button>
        </div>
        <div data-faults="wheels"></div>
        ${HowTo.block(`<p class="small">Tread wears and compresses, and every distance odometry reports is wheel turns times the wheel size. With the motors coasting, a push makes each wheel roll freely over the same ground, so each one's count against a tape measure is its real size. Driving can't measure this: the speed loop makes every wheel report the speed it was asked for.</p>
        <ol class="small">
          <li>Robot <b>on the floor and disabled</b>. Mark a start and an end <b>10 ft</b> (120 in) apart along a straight line.</li>
          <li>Point every wheel straight ahead.</li>
          <li>Press <b>Record the push</b> (20 s, motors coast), then push the robot slowly and straight from mark to mark. Push on the frame, near the middle, so it doesn't twist.</li>
          <li>Type how far one point of the robot really moved, then <b>Measure</b>.</li>
          <li>Push it <b>again</b>, the same way. Two pushes show how much a push can be off by, and the size is changed only when it is off by more than that.</li>
        </ol>
        <p class="small good-result"><b>A good result:</b> all four wheels within about 1% of each other, and close to the 3 in on the drawing. One wheel far off the others is worn tread, or it slipped during the push.</p>`)}
        <div class="row">
          <button class="btn primary" id="cg-push" data-needs-library data-tip="cal.push">Record the push</button>
          <label class="small" data-tip="cal.distance">Distance moved (in) <input class="in-7" type="number" id="cg-tape-in" step="0.125" min="20" placeholder="tape it"></label>
          <button class="btn" id="cg-measure" disabled data-tip="cal.measure">Measure</button>
          <button class="btn" id="cg-push-reset" hidden data-tip="cal.push-reset">Start over</button>
          <span class="small muted" id="cg-push-state"></span>
        </div>
        <div id="cg-wheel-out"></div>
        ${HowTo.nextLine("wheels")}
      </div>
      <div class="panel" id="cal-spin">
        <h2 data-tip="cal.spin">Check with a spin</h2>
        <div data-faults="spin"></div>
        ${HowTo.steps({ steps: ["After the positions and wheel sizes are in, run the <b>Spin</b> test on the floor (Tune drive train, or the Guide's Spin check).",
          "Press <b>Check the newest floor spin</b>: turning on the spot, the gyro's turn rate against the wheels' speeds says whether the two agree as a whole."],
          good: "the gyro and the wheels agree within a few percent. If they don't, recheck the module positions and wheel sizes before blaming the gyro." })}
        <div class="row"><button class="btn" id="cg-spin" data-tip="cal.spin-check">Check the newest floor spin</button></div>
        <div id="cg-spin-out"></div>
        ${HowTo.nextLine("spin")}
      </div>
      <div class="panel" id="cal-gyro">
        <div class="row spread">
          <h2 data-tip="cal.gyro">Gyro</h2>
          <button class="btn" id="gy-practice" data-tip="cal.practice" data-quiet>Practice</button>
        </div>
        <div data-faults="gyro"></div>
        <div id="cg-box" class="cg-box"></div>
        ${HowTo.block(`<p class="small">Where the gyro sits on the robot doesn't matter for localization: odometry uses only the heading, and every part of the robot turns by the same angle. What matters is how well it reads: does the heading creep while nothing moves, does a full turn read 360 degrees, and is it mounted level.</p>
        <ol class="small">
          <li><b>Standing still:</b> after the gyro has finished calibrating (the top bar), record a minute with nobody touching the robot.</li>
          <li><b>Full turns:</b> line a bumper edge up with a tape line on the floor. Start recording, then turn the robot counter-clockwise (seen from above) exactly that many full turns, with the sticks or by hand, and stop with the same edge back on the line. Press <b>Back on the line</b> (it appears once the recording starts).</li>
        </ol>
        <p class="small good-result"><b>A good result:</b> under 0.5° a minute of drift standing still, and full turns that read within 0.25% of 360° (under 1° a turn). Between 0.25% and 1% the tool warns; past 1% is an error, and only then does the team correct the scale.</p>`)}
        <div class="row">
          <button class="btn" id="gy-still" data-needs-library data-tip="cal.still">Record a minute still</button>
          <label class="small" data-tip="cal.turns">Full turns <input class="in-5" type="number" id="gy-turns" value="5" min="1" max="20"></label>
          <button class="btn" id="gy-turn" data-needs-library data-tip="cal.turn">Start recording the turns</button>
          <button class="btn primary" id="gy-done" hidden data-tip="cal.done">Back on the line</button>
          <span class="small muted" id="gy-state"></span>
        </div>
        <div id="gy-out"></div>
        ${HowTo.nextLine("gyro")}
      </div>
      <div class="panel" id="cal-moi">
        <div class="row spread">
          <h2 data-tip="cal.moi">Mass and moment of inertia</h2>
          <button class="btn" id="mi-practice" data-tip="cal.practice" data-quiet>Practice</button>
        </div>
        <div data-faults="moi"></div>
        ${HowTo.block(`<p class="small">PathPlanner plans every auto from the robot's mass and its moment of inertia (how hard it is to start and stop turning). The mass is the robot as it plays: the inspection weight (no bumpers, no battery, as the inspectors weigh it) plus its bumpers and a battery. The moment of inertia can't be weighed: spinning the robot in place, with every wheel pushing along its circle, measures it against how hard the robot is to push in a straight line.</p>`, "What it's for")}
        <div class="row">
          <label class="small" data-tip="cal.mass">At inspection, no bumpers or battery (lb) <input class="in-6" type="number" id="mi-insp" step="0.1" min="20" max="160"></label>
          <label class="small" data-tip="cal.bumpers">+ bumpers, average set (lb) <input class="in-5" type="number" id="mi-bump" step="0.1" min="0" max="40"></label>
          <label class="small" data-tip="cal.battery-mass">+ battery with leads, average (lb) <input class="in-5" type="number" id="mi-batt" step="0.1" min="8" max="20"></label>
          <span class="small mono" id="mi-total"></span>
          <button class="btn" id="mi-mass-save" data-tip="cal.mass-save">Save the weight…</button>
        </div>
        <div class="small" id="mi-now"></div>
        <div id="mi-assumed" class="callout warn" hidden></div>
        ${HowTo.steps({ steps: ["Type the robot's inspection weight (no bumpers, no battery), the average of its bumper sets and of a battery with its leads, then <b>Save the weight</b>. The tool adds them up.",
          `Measure the feedforward on the floor first (${HowTo.link("Guide: Drive feedforward", { guide: "ff" })}): this compares against it.`,
          "Robot on the floor, at least 3 ft clear all round. Press <b>Spin and measure</b> and hold the deadman for about 20 seconds while it spins each way, slowly, then briskly."],
          good: "a fit the tool calls plausible (it accepts 5,000 to 51,000 lb·in²; a robot like ours lands near 20,000). It saves the number for PathPlanner." })}
        <div class="row"><button class="btn moves" id="mi-run" data-needs-library data-tip="cal.moi-run" data-key-run aria-keyshortcuts="Control+Enter">Spin and measure</button></div>
        <div id="mi-out"></div>
        ${HowTo.nextLine("moi")}
      </div>
      <div class="panel" id="cal-model">
        <div class="row spread"><h2 data-tip="cal.model">Model constants</h2>
          <span class="row"><button class="btn" id="md-numbers" data-tip="cal.numbers">Robot numbers…</button>
          <button class="btn" id="md-get" data-tip="cal.model-get">Get from the robot</button></span></div>
        <p class="small">Each mechanism's model, measured by <b>Measure, then compute</b> in Systems: friction ${Learn.term("kS", "kS")},
          ${Learn.term("kV", "kV")}, ${Learn.term("kA", "kA")}, gravity ${Learn.term("kG", "kG")} and how late its speed reads. Saved to
          slothtune.json like its gains, the robot hands them to its code at startup: <span class="mono">sys.model("kG", 0.3)</span> gives the saved kG, or 0.3 until one is saved.</p>
        <div id="md-out"></div>
        <div id="md-cad" class="md-cad"></div>
      </div>
      <div class="panel" id="cal-lens">
        <h2 data-tip="cal.lens">Camera lens</h2>
        ${HowTo.block(`<p class="small">Every pose is only as good as the camera's lens calibration, and a Luma P1 or P2 ships with none. PhotonVision measures the lens from pictures of the team's ChArUco board, at each resolution separately: calibrate at the one the AprilTag pipeline uses.</p>
        <ol class="small">
          <li>Find the board: the one drawn here. Check a square with a ruler: 1 inch.</li>
          <li>Open the camera's PhotonVision page (port 5800), <b>Cameras</b>, <b>Calibration</b>. Pick the pipeline's resolution and set the board as in the table.</li>
          <li>Lay the board <b>flat</b> and still. Take at least 12 snapshots: near and far, tilted every way, the board in every part of the picture including the corners. Never square-on to the lens. Only take one when the overlay lines up with the board.</li>
          <li>Press <b>Calibrate</b>. Then record it here, with the resolution and the mean error PhotonVision shows.</li>
        </ol>
        <p class="small good-result"><b>A good result:</b> a low mean error, in pixels, and the snapshots spread over the whole picture. One snapshot far worse than the rest: delete it and calibrate again.</p>`)}
        <div class="cal-lens">
          <figure class="board-fig">${boardSvg()}
            <figcaption class="small muted">The board: 9 × 11 in, 8 × 8 squares. Markers drawn for illustration; yours have their own patterns.</figcaption></figure>
          <div>
            <div id="cm-box" class="cm-box"></div>
            <table class="t lens-set"><thead><tr><th>PhotonVision setting</th><th data-tip="cal.lens-set" data-quiet>Set to</th></tr></thead><tbody>
              <tr><td>Board type</td><td class="mono">ChArUco</td></tr>
              <tr><td>Tag family</td><td class="mono">4x4</td></tr>
              <tr><td>Pattern spacing (a square)</td><td class="mono">1.00 in</td></tr>
              <tr><td>Marker size</td><td class="mono">0.75 in</td></tr>
              <tr><td>Board width × height</td><td class="mono">8 × 8</td></tr>
              <tr><td>Old OpenCV pattern</td><td class="mono">off</td></tr></tbody></table>
            <p class="small muted">If your ruler says a square isn't 1 in, type what it is as the pattern spacing, and the marker's own width as the marker size.</p>
            <div class="row" style="gap:10px">
              <label class="small" data-tip="cal.cam">Camera <input class="in-7" id="cl-cam" value="front"></label>
              <label class="small" data-tip="cal.lens-res">Resolution <input class="in-7" id="cl-res" placeholder="1280x800"></label>
              <label class="small" data-tip="cal.lens-err">Mean error <input class="in-4" id="cl-err" inputmode="decimal"> px</label>
              <button class="btn primary" id="cl-done" data-tip="cal.lens-done">Record it</button>
            </div>
            <div id="cl-out" class="small"></div>
          </div>
        </div>
        ${HowTo.nextLine("lens")}
      </div>
      <div class="panel" id="cal-camera">
        <div class="row spread">
          <h2 data-tip="cal.camera">Camera positions</h2>
          <button class="btn" id="cc-practice" data-tip="cal.practice" data-quiet>Practice</button>
        </div>
        ${HowTo.block(`<p class="small">Every vision pose passes through where the code thinks the camera is. A degree of tilt it doesn't know about moves poses about 1.5 in at 7 ft. So measure the mount with the camera itself: one tag on a wall, the robot square to it at a few measured spots.</p>
        <ol class="small">
          <li>Tape one AprilTag <b>flat on a wall</b>, its center at a measured height. FRC tags are 6.5 in across the black square; PhotonVision's tag size must match.</li>
          <li>Put the robot with the camera's side facing the wall, <b>square to it</b>: both bumper corners the same distance from the wall.</li>
          <li>Measure the wall to the robot's <b>center</b> (to the bumper, plus half the robot's length with bumpers), and how far the tag is left (+) or right (-) of the robot's center line, looking from the robot.</li>
          <li><b>Take a sighting</b> (2 s, robot still). Then move: closer, further, to each side. Three spots or more, then <b>Work it out</b>.</li>
        </ol>
        <p class="small good-result"><b>A good result:</b> three or more spots that agree with each other; the tool says how well. A spot that disagrees with the rest was probably measured wrong: remove it and take it again.</p>
        <figure class="cam-lens-fig">
          <span class="row" style="gap:6px"><img src="img/parts/luma-p1.svg" alt="A Luma P1 from the lens side" width="274.36" height="167.96">
            <img src="img/parts/luma-p2.svg" alt="A Luma P2 from the lens side, its LED bar under the name" width="274.36" height="167.96"></span>
          <figcaption class="small">To check the answer with a tape, measure to the middle of the lens. On a <b>Luma P1 or P2</b> (the same
            case size and holes) it is centered across, 0.16 in (4 mm) off the middle of the four holes toward the edge away from the name.
            On a P1 its front is 0.12 in (3 mm) out from the case (±0.06 in: it screws in and out to focus); the P2's drawing shows about the same
            without a number. From Luma's drawings: <a href="https://docs.luma.vision/p1/files/P1%20Assembly%20Public%20Drawing.pdf" target="_blank" rel="noopener">P1</a>,
            <a href="https://docs.luma.vision/p2/files/P2%20Assembly%20Public%20Drawing.pdf" target="_blank" rel="noopener">P2</a>.</figcaption>
        </figure>`)}
        <div class="row" style="gap:10px">
          <label class="small" data-tip="cal.cam">Camera <input class="in-8" id="cc-cam" value="front"></label>
          <label class="small" data-tip="cal.tag">Tag ID <input class="in-5" type="number" id="cc-tag" value="1" min="0"></label>
          <label class="small" data-tip="cal.side">Side facing the wall <select id="cc-side"><option>front</option><option>back</option><option>left</option><option>right</option></select></label>
          <label class="small" data-tip="cal.wall">Wall to center (in) <input class="in-6" type="number" id="cc-d" step="0.125"></label>
          <label class="small" data-tip="cal.left">Tag left of center (in) <input class="in-6" type="number" id="cc-l" step="0.125" value="0"></label>
          <label class="small" data-tip="cal.height">Tag height (in) <input class="in-6" type="number" id="cc-h" step="0.125"></label>
          <button class="btn primary" id="cc-take" data-tip="cal.sight">Take a sighting</button>
        </div>
        <div id="cc-spots"></div>
        <div class="row"><button class="btn" id="cc-solve" disabled data-tip="cal.solve">Work it out</button><button class="btn" id="cc-clear" data-tip="cal.clear">Clear the spots</button></div>
        <div id="cc-out"></div>
        ${HowTo.nextLine("camera")}
      </div>
      <div class="panel" id="cal-fieldmap" data-solo>
        <div class="row spread">
          <h2 data-tip="cal.fieldmap">Field map</h2>
          <div class="row">
            <label class="small" data-tip="cal.fm-season">Field <select id="fm-season"><option value="">Loading…</option></select></label>
            <button class="btn small" id="fm-load" type="button" data-tip="cal.fm-load">Load a new season…</button>
          </div>
        </div>
        <form class="fm-import" id="fm-import" hidden>
          <p class="small">The season's AprilTag layout comes from WPILib (its <span class="mono">apriltag</span> files, named like <span class="mono">2027-gamename.json</span>) or the game manual's downloads. 2026 files put zero at the blue corner; 2027 files put it at the middle of the field and turn it around. Each file says which it is, and the tool turns 2027's to match its maps. A picture of the whole field from above is optional: PathPlanner's is the one to use.</p>
          <div class="row">
            <label class="small" data-tip="cal.fm-file">AprilTag layout (.json) <input type="file" id="fm-file" accept=".json,application/json"></label>
            <label class="small" data-tip="cal.fm-pic">Field picture (optional) <input type="file" id="fm-pic" accept="image/png,image/jpeg"></label>
            <label class="small" data-tip="cal.fm-blue">Blue wall in the picture <select id="fm-blue"><option value="">same as the file</option><option value="left">on the left</option><option value="right">on the right</option></select></label>
          </div>
          <div class="row" id="fm-named" hidden>
            <label class="small" data-tip="cal.fm-year">Season <input class="in-6" id="fm-year" inputmode="numeric" placeholder="2027"></label>
            <label class="small" data-tip="cal.fm-game">Game <input class="in-9" id="fm-game" placeholder="game name"></label>
          </div>
          <div class="row"><button class="btn primary" type="submit" data-tip="cal.fm-import">Load it</button><span class="small" id="fm-import-msg" role="status"></span></div>
          <p class="small muted">The robot code loads its own copy of the layout: change the field it names there too, and redeploy.</p>
        </form>
        <div class="fm-body">
          <figure class="fm-fig">
            <svg class="field-svg fm-svg" id="fm-svg" role="img" aria-label="The field from above: where to put the robot for the job picked beside it"></svg>
            <figcaption class="small" id="fm-live" role="status"></figcaption>
            <p class="small muted" id="fm-note"></p>
          </figure>
          <div class="fm-side"><div class="fm-zone" id="fm-zone"></div>
            <ol class="fm-steps" id="fm-steps" aria-label="The field jobs, in order: pick one to see its spots"></ol></div>
        </div>
      </div>
      <div class="panel" id="cal-field">
        <div class="row spread">
          <h2 data-tip="cal.field">Field tags</h2>
          <button class="btn" id="fs-practice" data-tip="cal.practice" data-quiet>Practice</button>
        </div>
        ${HowTo.block(`<p class="small">Tags on a real field are hung by people: an inch or two off, a degree turned, now and then one on the wrong bracket. This measures where they really are, and the robot localizes with that instead. Measure the camera positions first.</p>
        <ol class="small">
          <li>On the field, robot disabled. Drive slowly (or push the robot) so the camera sees <b>two or more tags at once</b>, within about 13 ft: in front of each hub face, the trenches, the outposts, the towers.</li>
          <li><b>Start recording</b>, cover every group of tags for a minute or two, then <b>Stop</b>.</li>
          <li><b>Work it out</b>. Only tags measured to have really moved are changed; the rest keep their official place.</li>
          <li><b>Save the surveyed layout</b>, redeploy, and upload <span class="mono">surveyed.json</span> to each camera in PhotonVision: the camera solves its multi-tag poses itself.</li>
        </ol>
        <p class="small good-result"><b>A good result:</b> most tags where the field drawing puts them. Only tags measured to have moved by more than the noise change; a move over about 12 in is refused as a misread.</p>`)}
        <div class="row">
          <button class="btn primary" id="fs-start" data-tip="cal.fs-start">Start recording</button>
          <button class="btn" id="fs-stop" disabled data-tip="cal.fs-stop">Stop</button>
          <label class="small" data-tip="cal.fs-variant">Field <select id="fs-variant"><option value="">Tell from the tags</option><option value="welded">Welded</option><option value="andymark">AndyMark</option></select></label>
          <button class="btn" id="fs-solve" data-tip="cal.fs-solve">Work it out</button>
          <span class="small muted" id="fs-state"></span>
        </div>
        <div id="fs-out"></div>
        ${HowTo.nextLine("field")}
      </div>
      <div class="panel" id="cal-newfield">
        <h2 data-tip="cal.newfield">New field</h2>
        ${HowTo.block(`<p class="small">At a new venue the lens is the same, but the light and the tags are not. With the field's match lighting on, in the quarter the event gave you (Field map: Where you calibrate), do these five: the robot does the work, a person holds the deadman for the sweep, the floor and the grip.</p>
        <ol class="small">
          <li><b>Light.</b> Robot still, facing two or more tags 6 to 13 ft away. The tool sets the exposure short enough that a fast turn doesn't blur a tag, then tries the gain from low to high and keeps the lowest that sees the tags well, plus a margin. It stays on the camera; the old settings are kept to put back.</li>
          <li><b>Tags.</b> Robot on the floor (Where: on the floor), bumpers on, 3 ft clear all round, someone holding the deadman. <b>Sweep here</b> spins it slowly, a full turn each way, recording every tag it sees. Do it at two or three spots, then <b>Work out where the tags are</b> (${HowTo.link("Field tags", { tab: "calibrate", panel: "cal-field" })} saves the layout).</li>
          <li><b>Mount.</b> From the same sweeps: spinning in place, the vision pose should stay put. If it swings round, the camera's mount is off. The circle it makes says how far and which way, so the tool works out where the camera sits, forward and left. Its height, tilt and turn a spin can't show: measure those in ${HowTo.link("Camera positions", { tab: "calibrate", panel: "cal-camera" })}.</li>
          <li><b>Floor.</b> Robot on the floor at F1, someone holding the deadman: <b>Drive along</b> goes 10 ft out and back along the field; then at F2, <b>Drive across</b>. Drive each one twice: two passes show how much passes differ, and only more than that is corrected. With the vision pose as the ruler it reads the carpet's nap (one way goes farther than the other), a sideways pull, bumps (seams, cable covers) and a floor that slopes or bows. <b>Correct for this carpet</b> sends the nap and the pull to the robot, which then corrects its odometry for them. The numbers belong to this carpet: at another field, start over.</li>
          <li><b>Grip.</b> Front bumper flat against the field wall, wheels pointing into it: <b>Push the wall</b> raises the drive current until each wheel slips. It gives the drive current limit for this carpet and the carpet's grip (its coefficient of friction), which PathPlanner plans with.</li>
        </ol>
        <p class="small good-result"><b>A good result:</b> tags seen in nearly every frame at a low gain, most tags where the field drawing puts them, and the vision pose within about 1 in while it spins.</p>`)}
        <div class="nf-part"><h3 data-tip="cal.nf-light">1. Light</h3>
          <div class="row"><button class="btn primary" id="nf-light" data-tip="cal.nf-light-go">Tune the camera to this light</button>
            <button class="btn" id="nf-light-stop" data-tip="cal.nf-light-stop" hidden>Stop</button>
            <button class="btn" id="nf-light-back" data-tip="cal.nf-light-back" hidden>Put the old settings back</button>
            <span class="small muted" id="nf-light-msg"></span></div>
          <div id="nf-light-out"></div></div>
        <div class="nf-part"><h3 data-tip="cal.nf-tags">2. Tags</h3>
          <div class="row"><button class="btn moves" id="nf-sweep" data-needs-library data-tip="cal.nf-sweep" data-key-run aria-keyshortcuts="Control+Enter">Sweep here: spins the robot</button>
            <button class="btn" id="nf-solve" data-tip="cal.fs-solve">Work out where the tags are</button>
            <button class="btn" id="nf-reset" data-tip="cal.nf-reset">Start over</button>
            <span class="small muted" id="nf-msg"></span></div>
          <div id="nf-sweeps" class="small"></div></div>
        <div class="nf-part"><h3 data-tip="cal.nf-mount">3. Mount</h3><div id="nf-mount" class="small"><span class="muted">After a sweep.</span></div></div>
        <div class="nf-part"><h3 data-tip="cal.nf-floor">4. Floor</h3>
          <div class="row"><button class="btn moves" id="nf-floor-along" data-needs-library data-tip="cal.nf-floor-along">Drive along at F1</button>
            <button class="btn moves" id="nf-floor-across" data-needs-library data-tip="cal.nf-floor-across">Drive across at F2</button></div>
          <div id="nf-floor" class="nf-floor small"><span class="muted">Carpet, bumps and slope: after a drive.</span></div>
          <div id="nf-carpet" class="nf-carpet small"></div></div>
        <div class="nf-part"><h3 data-tip="cal.nf-grip">5. Grip</h3>
          <div class="row"><button class="btn moves" id="nf-grip" data-needs-library data-tip="cal.nf-grip-go">Push the wall</button></div>
          <div id="nf-grip-out" class="nf-floor small"><span class="muted">The drive current limit and the carpet's grip: after a push.</span></div></div>
      </div>
      <div class="panel" id="cal-accuracy">
        <h2 data-tip="cal.accuracy">Accuracy</h2>
        <div data-faults="accuracy"></div>
        ${HowTo.steps({ need: "Clear floor (the picker says how much; the robot adds room to turn), a tape measure, masking tape, and someone holding the deadman.",
          steps: ["Measure the positions, wheel sizes and gyro first (1 to 4): this checks them all together, the way an auto uses them.",
            "Robot on the floor (top bar: On the floor, with the clear floor ahead and to each side). Tape a mark under the robot's center and a line along the way it faces.",
            "Pick a maneuver and press <b>Run it</b>. Hold the deadman until it stops: it drives each leg on its own odometry, at the speed cap or slower, then stands still.",
            "Measure from the mark to the robot's center: forward along the line, and left of it (right is negative). Type both, and the degrees it faces off if you can, then <b>Score it</b>."],
          good: "within 1 in for every 10 ft driven (a 20 ft maneuver: 2 in), facing within 0.5°. Run a maneuver and its mirror: an error that changes sides with the turn is a turn error that depends on direction." })}
        <div class="row">
          <label class="small" data-tip="cal.ac-pick">Maneuver <select id="ac-pick" style="max-width:30em"></select></label>
          <button class="btn moves" id="ac-run" data-needs-library data-tip="cal.ac-run" data-key-run aria-keyshortcuts="Control+Enter">Run it: drives the robot</button>
          <span class="small muted" id="ac-info"></span>
        </div>
        <div class="row">
          <label class="small" data-tip="cal.ac-fwd">Forward (in) <input class="in-6" type="number" id="ac-fwd" step="0.125"></label>
          <label class="small" data-tip="cal.ac-left">Left (in) <input class="in-6" type="number" id="ac-left" step="0.125"></label>
          <label class="small" data-tip="cal.ac-hdg">Facing off (°, left +) <input class="in-5" type="number" id="ac-hdg" step="0.1"></label>
          <button class="btn" id="ac-score" disabled data-tip="cal.ac-score">Score it</button>
        </div>
        <div id="ac-out"></div>
      </div>
      <!-- Decisions 329, 387: our practice field: its ceiling camera, elements and tape (pfcam.js fills it). -->
      <div class="panel" id="cal-pfcam" data-solo hidden></div>
    </div></div>`;

  function findings(F) {
    return (F || []).map(f => `<div class="finding"><div class="head"><span class="level ${f.level}">${f.level}</span><span class="title">${esc(f.title)}</span></div>
      <div class="why">${Learn.link(f.why, 2)}</div></div>`).join("");
  }

  function saveButton(id, edits) {
    return edits && edits.length ? `<button class="btn primary" id="${id}" data-tip="cal.save">Save to the robot files…</button>` : "";
  }

  // ---------------------------------------------------------------- tape
  // A tape's answer, either way it was measured: the table, the findings, and Save.
  function showTape(out, r, saveId) {
    out.innerHTML = (r.rows.length ? `<div class="tblwrap"><table class="t fit-w"><thead><tr><th>Module</th><th data-tip="cal.tape-now" data-quiet>Front / left now (in)</th><th data-tip="cal.tape-new" data-quiet>From the tape (in)</th><th></th></tr></thead><tbody>
        ${r.rows.map(x => `<tr><td>${esc(x.name)}</td><td class="num mono">${fmt(x.front, 3)} / ${fmt(x.left, 3)}</td>
          <td class="num mono">${fmt(x.new_front, 3)} / ${fmt(x.new_left, 3)}</td>
          <td>${x.change ? `<span class="chip warn">moves ${fmt(x.moved_in, 2)} in</span>` : `<span class="chip good">matches</span>`}</td></tr>`).join("")}
      </tbody></table></div>` : "") + findings(r.findings) + saveButton(saveId, r.edits);
    const b = $("#" + saveId, out);
    if (b) b.onclick = async () => {
      if (await App.previewAndSave({ kind: "edits", edits: r.edits }, "Module positions from the tape")) HowTo.mark("calibrate", "cal_positions", true, "Saved: redeploy.");
    };
    if (r.rows.length && r.rows.every(x => !x.change)) HowTo.mark("calibrate", "cal_positions", true, "Matches the files.");
  }
  $("#cg-tape", root).onclick = async () => {
    const out = $("#cg-tape-out", root);
    const r = await App.api("/api/geometry/tape", { wheelbase_in: $("#cg-wb", root).value, track_in: $("#cg-tw", root).value });
    if (!r.ok) { out.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    showTape(out, r, "cg-tape-save");
    try { localStorage.setItem("slothtune.tape", JSON.stringify({ wb: $("#cg-wb", root).value, tw: $("#cg-tw", root).value })); } catch (e) { /* storage blocked */ }
  };
  // Each module on its own: the frame's size and two readings per wheel (geometry.tape_each_module).
  $("#cg-each", root).onclick = async () => {
    const out = $("#cg-each-out", root), edges = {};
    $$("[data-edge-fb]", root).forEach(i => { (edges[i.dataset.edgeFb] = edges[i.dataset.edgeFb] || {}).fb = i.value; });
    $$("[data-edge-lr]", root).forEach(i => { (edges[i.dataset.edgeLr] = edges[i.dataset.edgeLr] || {}).lr = i.value; });
    const r = await App.api("/api/geometry/tape", { mode: "each", length_in: $("#cg-fl", root).value, width_in: $("#cg-fw", root).value, edges });
    if (!r.ok) { out.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    showTape(out, r, "cg-each-save");
    try { localStorage.setItem("slothtune.tape-each", JSON.stringify({ l: $("#cg-fl", root).value, w: $("#cg-fw", root).value, edges })); } catch (e) { /* storage blocked */ }
  };
  try {
    const e = JSON.parse(localStorage.getItem("slothtune.tape-each") || "null");
    if (e) {
      $("#cg-fl", root).value = e.l; $("#cg-fw", root).value = e.w;
      $$("[data-edge-fb]", root).forEach(i => { i.value = ((e.edges || {})[i.dataset.edgeFb] || {}).fb || ""; });
      $$("[data-edge-lr]", root).forEach(i => { i.value = ((e.edges || {})[i.dataset.edgeLr] || {}).lr || ""; });
    }
  } catch (err) { /* storage blocked */ }
  try {
    const t = JSON.parse(localStorage.getItem("slothtune.tape") || "null");
    if (t) { $("#cg-wb", root).value = t.wb; $("#cg-tw", root).value = t.tw; }
  } catch (e) { /* storage blocked */ }

  // ---------------------------------------------------------------- wheel sizes
  function showWheels(r) {
    const out = $("#cg-wheel-out", root);
    wheels = r.ok ? r : null;
    if (!r.ok) { out.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    out.innerHTML = `${r.practice ? `<div class="callout info">Practice: a made-up push of about 10 ft with one worn wheel and one wheel turned a little. Nothing here can be saved.</div>` : ""}
      ${r.rows.length ? `<div class="tblwrap"><table class="t fit-w"><thead><tr><th>Module</th><th data-tip="cal.wh-encoder" data-quiet>Encoder said</th><th data-tip="cal.wh-angle" data-quiet>Wheel angle</th><th data-tip="cal.wh-diameter" data-quiet>Real diameter</th><th data-tip="cal.wh-average" data-quiet>Against the average</th></tr></thead><tbody>
        ${r.rows.map(x => `<tr><td>${esc(x.name)}</td><td class="num mono">${U.length(x.encoder_m, 1)}</td><td class="num mono">${fmt(x.angle_deg, 1)}°</td>
          <td class="num mono">${fmt(x.diameter_in, 3)} in${x.range_in != null ? ` <span class="muted">± ${fmt(x.range_in / 2, 3)}</span>` : ""}</td>
          <td class="num mono ${Math.abs(x.vs_average) > 0.01 ? "warn-ink" : ""}">${x.vs_average >= 0 ? "+" : ""}${fmt(x.vs_average * 100, 1)}%</td></tr>`).join("")}
      </tbody></table></div>
      <p class="small muted">Average ${fmt(r.average_in, 3)} in; configured ${fmt(r.configured_in, 3)} in.${(r.each_in || []).length ? ` ${r.passes} push${r.passes === 1 ? "" : "es"}: ${r.each_in.map(v => fmt(v, 3)).join(", ")} in${r.spread_in != null ? `, ${fmt(r.spread_in, 3)} in apart` : ""}.` : ""}</p>` : ""}
      ${findings(r.findings)}${r.practice ? "" : saveButton("cg-wheel-save", r.edits)}`;
    const b = $("#cg-wheel-save", out);
    if (b) b.onclick = async () => {
      if (await App.previewAndSave({ kind: "edits", edits: r.edits }, "Wheel diameter from the push")) HowTo.mark("calibrate", "cal_wheels", true, `${fmt(r.average_in, 3)} in, saved: redeploy.`);
    };
    if (!r.practice) {
      const bad = (r.findings || []).find(f => f.level === "error");
      if (bad) HowTo.mark("calibrate", "cal_wheels", false, bad.title);
      else if (r.passes > 1 && !(r.edits || []).length && !(r.findings || []).some(f => f.level === "warn")) HowTo.mark("calibrate", "cal_wheels", true, `${fmt(r.average_in, 3)} in: matches the files.`);
    }
  }

  $("#cg-push", root).onclick = async () => {
    const st = $("#cg-push-state", root);
    try {
      st.textContent = "Recording for 20 s: push now.";
      App.toast("Recording: push the robot from mark to mark now.", 6000);
      const doc = await App.runTest("capture", "ALL", { duration_s: 20, coast: 1 });  // needs-library: #cg-push
      pushRun = doc._file;
      st.textContent = "Recorded. Type the distance and press Measure.";
      $("#cg-measure", root).disabled = false;
    } catch (e) { st.textContent = e.message; }
  };
  $("#cg-measure", root).onclick = async () => {
    if (!pushRun) return;
    // No default: a distance nobody measured would become the wheel size. Typed in inches, sent in meters.
    const tapeIn = +$("#cg-tape-in", root).value;
    if (!(tapeIn > 0)) { App.toast("Type how far the robot moved, in inches, measured with the tape."); $("#cg-tape-in", root).focus(); return; }
    // Decision 395: every push counts, the same recording once (a corrected distance replaces it).
    pushes = [...pushes.filter(p => p.file !== pushRun), { file: pushRun, tape_m: U.mFromIn(tapeIn) }];
    $("#cg-push-reset", root).hidden = false;
    showWheels(await App.api("/api/geometry/wheels", { pushes }));
  };
  $("#cg-push-reset", root).onclick = () => {
    pushes = []; pushRun = null; wheels = null;
    $("#cg-wheel-out", root).innerHTML = "";
    $("#cg-push-state", root).textContent = "";
    $("#cg-measure", root).disabled = true;
    $("#cg-push-reset", root).hidden = true;
  };
  $("#cg-wheel-practice", root).onclick = async () => showWheels(await App.api("/api/geometry/wheels", { practice: true }));

  // ---------------------------------------------------------------- gyro
  // The robot's own gyro: what it is, and for a Canandgyro (the "Boron", next year's gyro) its
  // calibration, its light and its report rates. A navX calibrates only when it powers on.
  // A reading's name that explains itself on hover, focus or tap.
  const cgTerm = (key, text) => `<span class="term" tabindex="0" data-tip="${key}" data-quiet>${esc(text)}</span>`;
  const CG_RATES = [
    ["yawFramePeriodMs", cgTerm("cal.cg.yaw", "Yaw"), 10, 10],
    ["angularPositionFramePeriodMs", cgTerm("cal.cg.position", "Angular position"), 10, 20],
    ["angularVelocityFramePeriodMs", cgTerm("cal.cg.velocity", "Angular velocity"), 20, 100],
    ["accelerationFramePeriodMs", cgTerm("cal.cg.accel", "Acceleration"), 20, 100],
    ["statusFramePeriodMs", cgTerm("cal.cg.status", "Status"), 100, 100],
  ];
  function paintCanandgyro() {
    const box = $("#cg-box", root);
    if (!box) return;
    const L = App.connected() && App.live && App.live.live, g = (L && L.gyro) || [], d = (L && L.gyro_details) || {};
    const fitted = g[0] || "";
    const imu = ((((App.lint || {}).swervedrive || {}).imu) || {}).type || "";
    const cg = fitted === "Canandgyro" || imu.toLowerCase() === "canandgyro";
    const file = (((App.lint || {}).slothtune || {}).canandgyro) || {};
    const status = !fitted ? `<span class="muted">Connect to the robot to read its gyro.</span>`
      : `<b>${esc(fitted)}</b> · ${esc(g[1] || "")} · ${g[2] === "calibrating" ? `<span class="chip warn">calibrating: keep it still</span>` : esc(g[2] || "")}`
        + (d.temperature ? ` · ${esc(d.temperature)} °C` : "") + (d.firmware ? ` · firmware ${esc(d.firmware)}` : "")
        + (g[3] ? ` · <span class="bad-ink">${esc(g[3])}</span>` : "") + (d.sticky ? ` · <span class="warn-ink">earlier: ${esc(d.sticky)}</span>` : "");
    const can = fitted === "Canandgyro";
    const html = `<div class="row cg-status"><span class="small" data-tip="cal.cg.status-line">${status}</span>
        <span class="lit small" tabindex="0" data-blink="${fitted === "navX" ? "navX" : "Canandgyro"}">its light</span></div>
      ${cg ? `<div class="row">
        <button class="btn" id="cg-cal" data-needs-library data-tip="cal.cg.calibrate" ${can ? "" : "disabled"}>Calibrate it</button>
        <button class="btn" id="cg-blink" data-needs-library data-tip="cal.cg.identify" ${can ? "" : "disabled"}>Blink its light</button>
        <button class="btn" id="cg-clear" data-needs-library data-tip="cal.cg.clear" ${can ? "" : "disabled"}>Clear its sticky faults</button>
        <span class="small muted" id="cg-msg"></span></div>
      <details class="cg-rates"><summary data-tip="cal.cg.rates">Canandgyro report rates</summary>
        <p class="small">How often it sends each reading over CAN. ${Learn.term("yagsl", "YAGSL")} (the swerve library) resets the gyro to its factory settings at every startup, so the robot code sets these again each time (not saved on the gyro). Saved to slothtune.json; they take effect when the robot code restarts.</p>
        <table class="t small"><thead><tr><th>Reading</th><th class="num" data-tip="cal.cg.every" data-quiet>Every (ms)</th><th class="num" data-tip="cal.cg.default" data-quiet>Redux default</th></tr></thead><tbody>
          ${CG_RATES.map(([k, name, ours, redux]) => `<tr><td>${name}</td>
            <td class="num"><input class="in-6" type="number" min="0" max="${k === "statusFramePeriodMs" ? 16383 : 65535}" step="1" data-cg="${k}" value="${file[k] != null ? file[k] : ours}" data-tip="cal.cg.rate"></td>
            <td class="num">${redux}</td></tr>`).join("")}</tbody></table>
        <div class="row"><button class="btn" id="cg-save" data-tip="cal.cg.save">Save the report rates…</button></div>
      </details>` : `<p class="small muted">${fitted === "navX" ? "A navX calibrates itself when it powers on: keep the robot still for a few seconds after turning it on (its CAL light goes off when it's done)." : ""}</p>`}`;
    if (box._h === html) return;
    const open = $(".cg-rates", box) && $(".cg-rates", box).open;
    box._h = html;
    box.innerHTML = html;
    if (open && $(".cg-rates", box)) $(".cg-rates", box).open = true;
    const say = r => { const m = $("#cg-msg", box); if (m) m.textContent = r.ok ? r.message : (r.error || r.message || "It didn't work."); };
    if ($("#cg-cal", box)) $("#cg-cal", box).onclick = async () => say(await App.api("/api/gyro/command", { action: "calibrate" }));  // needs-library: #cg-cal
    if ($("#cg-blink", box)) $("#cg-blink", box).onclick = async () => say(await App.api("/api/gyro/command", { action: "identify", seconds: 10 }));  // needs-library: #cg-blink
    if ($("#cg-clear", box)) $("#cg-clear", box).onclick = async () => say(await App.api("/api/gyro/command", { action: "clear_faults" }));  // needs-library: #cg-clear
    if ($("#cg-save", box)) $("#cg-save", box).onclick = () => {
      const edits = $$("[data-cg]", box).map(i => ({ file: "slothtune.json", path: ["canandgyro", i.dataset.cg], value: Math.max(0, Math.round(+i.value || 0)) }));
      App.previewAndSave({ kind: "edits", edits }, "Canandgyro report rates");
    };
  }
  App.on("live", () => { if (root.classList.contains("on")) paintCanandgyro(); });
  App.on("lint", paintCanandgyro);
  App.on("tab", t => { if (t === "calibrate") paintCanandgyro(); });

  function showGyro(r, append) {
    const out = $("#gy-out", root);
    if (r.ok === false) { out.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    const head = r.kind === "still"
      ? `Standing still: drift ${fmt(Math.abs(r.drift_deg_per_min), 2)} degrees a minute${r.tilt_deg != null ? `, mounted ${fmt(r.tilt_deg, 1)} degrees off level` : ""}.`
      : r.scale_error != null ? `${r.turns} turns read ${fmt(Math.abs(r.delta_deg), 1)} degrees (${r.scale_error >= 0 ? "+" : ""}${fmt(r.scale_error * 100, 2)}%).` : "";
    const html = `${r.practice && !append ? `<div class="callout info">Practice: a made-up gyro that drifts a little, reads turns 1.5% short, and sits slightly off level.</div>` : ""}
      ${head ? `<p><b>${esc(head)}</b></p>` : ""}${findings(r.findings)}`;
    out.innerHTML = append ? out.innerHTML + html : html;
    if (!r.practice && (r.kind === "still" || r.kind === "turns")) {
      const bad = (r.findings || []).find(f => f.level === "error" || f.level === "warn");
      HowTo.mark("calibrate", r.kind === "still" ? "cal_gyro_still" : "cal_gyro_turns", !bad, bad ? bad.title : head);
    }
  }

  $("#gy-still", root).onclick = async () => {
    $("#gy-state", root).textContent = "Recording a minute: don't touch the robot.";
    try {
      const doc = await App.runTest("capture", "ALL", { duration_s: 60 });  // needs-library: #gy-still
      showGyro(await App.api("/api/gyro", { kind: "still", file: doc._file }));
      $("#gy-state", root).textContent = "";
    } catch (e) { $("#gy-state", root).textContent = e.message; }
  };
  $("#gy-turn", root).onclick = async () => {
    const turns = +$("#gy-turns", root).value || 5;
    $("#gy-state", root).textContent = `Recording: turn it ${turns} times counter-clockwise, then stop on the line.`;
    $("#gy-done", root).hidden = false;
    try {
      const doc = await App.runTest("capture", "ALL", { duration_s: 120 });  // needs-library: #gy-turn
      showGyro(await App.api("/api/gyro", { kind: "turns", file: doc._file, turns }));
      $("#gy-state", root).textContent = "";
    } catch (e) { $("#gy-state", root).textContent = e.message; }
    $("#gy-done", root).hidden = true;
  };
  $("#gy-done", root).onclick = () => App.api("/api/stop", {});
  $("#gy-practice", root).onclick = async () => {
    showGyro(await App.api("/api/gyro", { kind: "still", practice: true }));
    showGyro(await App.api("/api/gyro", { kind: "turns", practice: true, turns: 5 }), true);
  };

  // ---------------------------------------------------------------- mass and moment of inertia
  function showInertia(doc) {
    const r = doc.report || doc, out = $("#mi-out", root);
    const a = (r.measured || {}).angular || {};
    const act = r.next && r.next.action;
    out.innerHTML = `${doc.practice ? `<div class="callout info">Practice: a made-up robot of 121 lb whose moment of inertia is really about 20,500 lb·in². Nothing here can be saved.</div>` : ""}
      <p><b>${esc(r.summary || "")}</b></p>
      ${a.ok ? `<p class="small muted">Turning, in the code's units: ${Learn.term("kS", "kS")} ${fmt(a.kS, 3)} V, ${Learn.term("kV", "kV")} ${fmt(a.kV, 3)} V per rad/s, ${Learn.term("kA", "kA")} ${fmt(a.kA, 3)} V per rad/s² (${Learn.term("r_squared", "R²")}: speed ${fmt(a.speed_r2, 3)}, acceleration ${fmt(a.accel_r2, 2)}).</p>` : ""}
      ${findings(r.findings)}
      ${act && act.type === "config" && !doc.practice ? `<button class="btn primary" id="mi-save" data-tip="cal.save">Save to slothtune.json…</button>` : ""}`;
    const b = $("#mi-save", out);
    if (b) b.onclick = () => App.previewAndSave({ kind: "edit", file: act.file, path: act.path, value: act.value }, "Moment of inertia");
  }

  async function showMass() {
    const lint = App.lint || await App.api("/api/lint");
    const s = (lint && lint.summary) || {};
    if (s.mass_kg) $("#mi-now", root).textContent = `Now: ${U.mass(s.mass_kg, 1)} (${s.mass_source || ""})`;
    // Fill in what was saved, so changing one part (new bumpers) keeps the others.
    const parts = s.mass_parts || {};
    [["#mi-insp", parts.inspection_kg], ["#mi-bump", parts.bumpers_kg], ["#mi-batt", parts.battery_kg]].forEach(([id, kg]) => {
      const el = $(id, root);
      if (kg != null && el.value === "") el.value = +U.lb(kg).toFixed(1);
    });
    showTotal();
    const assumed = /assumed/.test(s.mass_source || "");
    $("#mi-assumed", root).hidden = !assumed;
    if (!assumed) return;
    // Two different guesses: PathPlanner plans with its own robotMass (74 kg out of the box), and
    // this tool's estimates use its own assumption. Say both, so nobody thinks the autos use ours.
    const pp = await App.api("/api/ppcheck");
    const row = ((pp && pp.rows) || []).find(x => x.key === "robotMass");
    const theirs = row && row.pathplanner != null ? `PathPlanner plans every auto with ${U.mass(row.pathplanner)}${row.status === "unknown" ? " (its default)" : ""}, and this` : "This";
    $("#mi-assumed", root).textContent = `Not weighed yet: ${theirs} tool assumes ${U.mass(s.mass_kg)}. Type its inspection weight, bumpers and battery here, and save.`;
  }
  // The three parts in pounds, as typed; NaN for one left empty.
  const weights = () => ["#mi-insp", "#mi-bump", "#mi-batt"].map(id => {
    const t = $(id, root).value.trim();
    return t === "" ? NaN : +t;
  });
  function showTotal() {
    const w = weights();
    $("#mi-total", root).textContent = w.every(Number.isFinite) ? `= ${fmt(w[0] + w[1] + w[2], 1)} lb` : "";
  }
  ["#mi-insp", "#mi-bump", "#mi-batt"].forEach(id => $(id, root).addEventListener("input", showTotal));
  $("#mi-mass-save", root).onclick = async () => {
    // Typed in pounds; slothtune.json keeps kilograms: the three parts, and robotMassKg, their sum,
    // which is what PathPlanner's check, the slip estimate and the moment of inertia read.
    const [insp, bump, batt] = weights();
    if (!(insp >= 20 && insp <= 160)) { App.toast("Type the inspection weight in pounds (20 to 160): the robot without bumpers or battery."); return; }
    if (!(bump >= 0 && bump <= 40)) { App.toast("Type the bumpers' weight in pounds (0 to 40): the average of the red and blue sets."); return; }
    if (!(batt >= 8 && batt <= 20)) { App.toast("Type a battery's weight in pounds (8 to 20), with its leads and connector."); return; }
    const kg = v => +U.kgFromLb(v).toFixed(3);
    const parts = [["robotInspectionMassKg", kg(insp)], ["bumperMassKg", kg(bump)], ["batteryMassKg", kg(batt)]];
    const total = +parts.reduce((a, [, v]) => a + v, 0).toFixed(3);
    const edits = [...parts, ["robotMassKg", total]].map(([k, v]) => ({ file: "slothtune.json", path: [k], value: v }));
    if (await App.previewAndSave({ kind: "edits", edits }, "Robot weight")) showMass();
  };
  // Decision 160: refused beside the button until the next action; the button keeps the focus while
  // it runs (App.whileRunning), and the robot waits its second before it spins (App.runTest).
  $("#mi-run", root).onclick = async () => {
    const b = $("#mi-run", root);
    if (!["FIELD", "SIM"].includes(App.env())) { App.refuse(b, 'Say where the robot is first: On the floor (the "Where" chip at the top).'); return; }
    $("#mi-out", root).innerHTML = `<p class="hint">Hold the deadman: spinning each way, slowly then briskly (about 20 s)…</p>`;
    await App.whileRunning(b, async () => {
      try { showInertia(await App.runTest("spin_ff", "ALL", {})); } catch (e) { $("#mi-out", root).innerHTML = `<p class="hint">${esc(e.message)}</p>`; }  // needs-library: #mi-run
    });
  };
  $("#mi-practice", root).onclick = async () => showInertia(await App.api("/api/practice", { loop: "spin_ff" }));
  App.on("tab", t => { if (t === "calibrate") showMass(); });

  // The team's calibration board, drawn to scale so a person can tell they have the right one: a
  // 9 x 11 in board, an 8 x 8 checkerboard of 1 in squares, a 0.75 in ArUco marker in each white
  // square. The markers' patterns are illustrations; a real board's are its own.
  // (A function, not a constant: the page's HTML above draws it before this line runs.)
  function boardSvg() {
    const B = { w: 9, h: 11, n: 8, sq: 1, marker: 0.75 }, ox = (B.w - B.n * B.sq) / 2, oy = ox;
    let seed = 7;
    const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
    let cells = "";
    for (let r = 0; r < B.n; r++) {
      for (let c = 0; c < B.n; c++) {
        const x = ox + c * B.sq, y = oy + r * B.sq;
        if ((r + c) % 2 === 0) { cells += `<rect x="${x}" y="${y}" width="${B.sq}" height="${B.sq}" fill="#000"/>`; continue; }
        // A marker: a black border one cell wide around 4 x 4 cells of pattern.
        const m = B.marker, mx = x + (B.sq - m) / 2, my = y + (B.sq - m) / 2, k = m / 6;
        cells += `<rect x="${mx}" y="${my}" width="${m}" height="${m}" fill="#000"/>`;
        for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
          if (rnd() < 0.5) cells += `<rect x="${(mx + k * (j + 1)).toFixed(4)}" y="${(my + k * (i + 1)).toFixed(4)}" width="${k.toFixed(4)}" height="${k.toFixed(4)}" fill="#fff"/>`;
        }
      }
    }
    const g = oy + B.n * B.sq;
    return `<svg class="board-svg" viewBox="-1.2 -1 ${B.w + 1.6} ${B.h + 1.6}" role="img"
        aria-label="The calibration board: a 9 by 11 inch board with an 8 by 8 checkerboard of 1 inch squares, a small square marker in each white square, and its settings printed below">
      <rect x="0" y="0" width="${B.w}" height="${B.h}" fill="#fff" stroke="#888" stroke-width="0.04" rx="0.15"/>
      ${cells}
      <text x="${B.w / 2}" y="${g + 0.8}" text-anchor="middle" font-size="0.42" fill="#000">ChArUco 8 x 8</text>
      <text x="${B.w / 2}" y="${g + 1.4}" text-anchor="middle" font-size="0.32" fill="#333">1 in squares · 0.75 in markers · 4x4</text>
      <g class="board-dim">
        <line x1="0" y1="-0.45" x2="${B.w}" y2="-0.45"/><text x="${B.w / 2}" y="-0.6" text-anchor="middle">9 in</text>
        <line x1="-0.45" y1="0" x2="-0.45" y2="${B.h}"/><text x="-0.6" y="${B.h / 2}" text-anchor="middle" transform="rotate(-90 -0.6 ${B.h / 2})">11 in</text>
        <line x1="${ox}" y1="${g + 0.15}" x2="${ox + B.sq}" y2="${g + 0.15}"/>
      </g>
    </svg>`;
  }

  // The faults that would spoil each measurement: wheel sizes need the drive encoders, a spin and the
  // inertia every swerve motor and the gyro, the gyro checks the gyro.
  const FAULT_SCOPE = {
    wheels: { kind: "drive", what: "the drive motors" },
    spin: { kind: "swerve", gyro: true, what: "the swerve motors and the gyro" },
    gyro: { gyro: true, what: "the gyro" },
    moi: { kind: "swerve", gyro: true, what: "the swerve motors and the gyro" },
    accuracy: { kind: "swerve", gyro: true, what: "the swerve motors and the gyro" },
  };
  $$("[data-faults]", root).forEach(el => Faults.mount(el, FAULT_SCOPE[el.dataset.faults]));

  // A lens calibration done in PhotonVision, recorded for the checklist. Below a pixel is good; a
  // number well above it means snapshots that disagree.
  $("#cl-done", root).onclick = async () => {
    const cam = $("#cl-cam", root).value.trim(), res = $("#cl-res", root).value.trim(), err = parseFloat($("#cl-err", root).value);
    if (!cam || !res || !Number.isFinite(err)) { App.toast("Type the camera, the resolution and the mean error first."); return; }
    const ok = err <= 1.0;
    await HowTo.mark("calibrate", "cal_lens_" + cam, ok, `${res}, mean error ${err} px${ok ? "" : ": over 1 px, take the snapshots again"}`);
    $("#cl-out", root).innerHTML = ok ? `<span class="level ok">ok</span> Recorded: ${esc(cam)} at ${esc(res)}, ${esc(String(err))} px. Recalibrate if you change the resolution.`
      : `<span class="level warn">warn</span> ${esc(String(err))} px is high: delete the snapshots that stand out, or take a fresh set, and calibrate again.`;
  };

  // ---------------------------------------------------------------- camera positions
  // The mount is kept in meters and degrees (slothtune.json); x, y and z read in inches. An inch
  // figure gets a second decimal under an inch, where a tenth is a big share of it.
  const inch = m => m == null || !isFinite(m) ? "–" : U.length(m, Math.abs(U.inches(m)) < 1 ? 2 : 1);
  const cmIn = cm => cm == null || !isFinite(cm) ? "–" : fmt(cm / 2.54, Math.abs(cm / 2.54) < 1 ? 2 : 1);
  const AXES = [{ k: "x", show: inch }, { k: "y", show: inch }, { k: "z", show: inch },
    { k: "roll", show: v => fmt(v, 1) + " °" }, { k: "pitch", show: v => fmt(v, 1) + " °" }, { k: "yaw", show: v => fmt(v, 1) + " °" }];

  function paintSpots() {
    const box = $("#cc-spots", root);
    box.innerHTML = spots.length ? `<div class="tblwrap"><table class="t fit-w"><thead><tr><th>#</th><th>Side</th><th data-tip="cal.wall" data-quiet>Wall to center</th><th data-tip="cal.left" data-quiet>Tag left</th><th data-tip="cal.height" data-quiet>Tag height</th><th>Tag</th><th data-tip="cal.spot-sightings" data-quiet>Sightings</th><th></th></tr></thead><tbody>
      ${spots.map((s, i) => `<tr><td>${i + 1}</td><td>${esc(s.side)}</td><td class="num mono">${inch(s.distance_m)}</td><td class="num mono">${inch(s.lateral_m)}</td>
        <td class="num mono">${inch(s.height_m)}</td><td class="num">${s.tag_id}</td><td class="num">${s.count ?? (s.samples || []).length}</td>
        <td>${s.practice ? "" : `<button class="btn small" data-drop="${i}" data-tip="cal.drop" data-quiet aria-label="Remove spot ${i + 1}">Remove</button>`}</td></tr>`).join("")}
      </tbody></table></div>` : "";
    $$("[data-drop]", box).forEach(b => b.onclick = () => { spots.splice(+b.dataset.drop, 1); paintSpots(); });
    $("#cc-solve", root).disabled = !spots.some(s => !s.practice);
  }

  function showMount(r) {
    const out = $("#cc-out", root);
    if (!r.ok) { out.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    const res = r.result, cur = r.current, truth = r.true_mount;
    out.innerHTML = `${r.practice ? `<div class="callout info">Practice: three made-up spots of a camera whose real mount is known (last column). Nothing here can be saved.</div>` : ""}
      ${res ? `<div class="tblwrap"><table class="t fit-w"><thead><tr><th></th><th data-tip="cal.mount-now" data-quiet>Now in slothtune.json</th><th data-tip="cal.mount-measured" data-quiet>Measured</th>${truth ? `<th data-tip="cal.mount-really" data-quiet>Really</th>` : ""}</tr></thead><tbody>
        ${AXES.map(({ k, show }) => `<tr><td>${k}</td><td class="num mono">${cur && cur[k] != null ? show(cur[k]) : "–"}</td>
          <td class="num mono"><b>${show(res[k])}</b></td>${truth ? `<td class="num mono">${show(truth[k])}</td>` : ""}</tr>`).join("")}
      </tbody></table></div>
      <p class="small muted">From ${r.spread.spots} spot${r.spread.spots === 1 ? "" : "s"}; they agree within ${cmIn(r.spread.cm)} in and ${fmt(r.spread.deg, 1)}°. Pitch is negative when the camera looks up.</p>` : ""}
      ${findings(r.findings)}${r.edits && !r.practice ? saveButton("cc-save", r.edits) : ""}`;
    const b = $("#cc-save", out);
    if (b) b.onclick = async () => {
      if (await App.previewAndSave({ kind: "edits", edits: r.edits }, "Camera position for " + r.camera)) HowTo.mark("calibrate", "cal_camera_" + r.camera, true, "Measured and saved: redeploy.");
    };
  }

  $("#cc-take", root).onclick = async () => {
    spots = spots.filter(s => !s.practice);
    // Typed in inches; the spot (and the solve) keeps meters.
    const spot = { side: $("#cc-side", root).value, distance_m: U.mFromIn(+$("#cc-d", root).value), lateral_m: U.mFromIn(+$("#cc-l", root).value),
      height_m: U.mFromIn(+$("#cc-h", root).value), tag_id: +$("#cc-tag", root).value };
    if (!(spot.distance_m > 0 && spot.height_m > 0)) { App.toast("Type the wall distance and the tag height first."); return; }
    $("#cc-take", root).disabled = true;
    try {
      const r = await App.api("/api/camcal/sample", { camera: $("#cc-cam", root).value, tag_id: spot.tag_id, seconds: 2 });
      if (!r.ok) { App.toast(r.error, 6000); return; }
      if (!r.count) { $("#cc-out", root).innerHTML = `<p class="hint">${esc(r.hint)}</p>`; return; }
      spots.push(Object.assign(spot, { samples: r.samples }));
      paintSpots();
    } finally { $("#cc-take", root).disabled = false; }
  };
  $("#cc-solve", root).onclick = async () => showMount(await App.api("/api/camcal/solve", { camera: $("#cc-cam", root).value, placements: spots.filter(s => !s.practice) }));
  $("#cc-clear", root).onclick = () => { spots = []; paintSpots(); $("#cc-out", root).innerHTML = ""; };
  $("#cc-practice", root).onclick = async () => {
    const r = await App.api("/api/camcal/solve", { camera: "practice", practice: true });
    spots = (r.placements || []).map(p => Object.assign(p, { practice: true }));
    paintSpots();
    showMount(r);
  };

  // ---------------------------------------------------------------- field survey
  async function surveyState() {
    const r = await App.api("/api/survey/state");
    // A dropped connection pauses the recording: said here, so a gap in the sweep isn't a mystery.
    $("#fs-state", root).textContent = `${r.running ? "Recording: " : ""}${r.sightings} sightings, ${r.views} views with two or more tags, ${r.tags.length} tags seen${r.dropped ? ". " + r.dropped : ""}`;
    $("#fs-start", root).disabled = r.running;
    $("#fs-stop", root).disabled = !r.running;
    if (!r.running) { clearInterval(surveyTimer); surveyTimer = null; }
  }

  function fieldMap(r) {
    const f = r.field, W = 760, H = Math.round(W * f.width / f.length), k = W / f.length, EX = 20, MAXPX = 60;
    const X = x => x * k, Y = y => H - y * k;
    const rows = Object.fromEntries((r.rows || []).map(x => [x.id, x]));
    const labels = [];   // tags within a label's height of each other share one label
    const marks = Object.entries(r.official).map(([id, o]) => {
      const row = rows[id], cls = !row ? "unseen" : !row.measured ? "lone" : !row.trusted ? "bad" : row.significant ? "moved" : "ok";
      const a = o.yaw * Math.PI / 180, nx = Math.cos(a) * 9, ny = Math.sin(a) * 9;
      const near = labels.find(l => Math.hypot(l.x - X(o.x), l.y - Y(o.y)) < 14);
      if (near) near.ids.push(id); else labels.push({ x: X(o.x), y: Y(o.y), ids: [id] });
      let arrow = "";
      if (row && row.measured && (row.significant || !row.trusted)) {
        let dx = row.dx_cm / 100 * EX * k, dy = -row.dy_cm / 100 * EX * k;
        const len = Math.hypot(dx, dy);
        if (len > MAXPX) { dx *= MAXPX / len; dy *= MAXPX / len; }   // a wild one still fits the map
        arrow = `<line x1="${X(o.x)}" y1="${Y(o.y)}" x2="${X(o.x) + dx}" y2="${Y(o.y) + dy}" class="fs-arrow ${cls}"></line>`;
      }
      const tip = row ? `Tag ${id}: ${row.measured ? `${cmIn(row.moved_cm)} in, ${fmt(row.turned_deg, 1)}° from official (±${cmIn(row.sigma_cm)} in, ${row.views} views)` : "seen, not measured"}` : `Tag ${id}: not seen`;
      return `<g class="fs-tag ${cls}" data-tip-text="${esc(tip)}">${arrow}
        <line x1="${X(o.x)}" y1="${Y(o.y)}" x2="${X(o.x) + nx}" y2="${Y(o.y) - ny}" class="fs-face"></line>
        <circle cx="${X(o.x)}" cy="${Y(o.y)}" r="5"></circle></g>`;
    }).join("");
    const text = labels.map(l => `<text x="${l.x + 7}" y="${l.y - 7}" class="fs-label">${l.ids.join(", ")}</text>`).join("");
    return `<svg viewBox="-12 -16 ${W + 60} ${H + 30}" class="fs-map" role="img" aria-label="Field map of AprilTags and how far each was measured from its official place">
      <rect x="0" y="0" width="${W}" height="${H}" class="fs-field"></rect>${marks}${text}</svg>
      <p class="hint">Arrows show how far a tag moved, drawn ${EX} times longer (the longest are cut short). <span class="if-mouse">Hover a tag</span><span class="if-touch">Tap a tag</span> for its numbers.
        <span class="fs-key ok">official</span> <span class="fs-key moved">moved</span> <span class="fs-key bad">refused</span> <span class="fs-key lone">not measured</span> <span class="fs-key unseen">not seen</span></p>`;
  }

  function showSurvey(r) {
    const out = $("#fs-out", root);
    if (r.ok === false) { out.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
    const moved = (r.rows || []).filter(x => x.measured && (x.significant || !x.trusted));
    out.innerHTML = `${r.practice ? `<div class="callout info">Practice: a made-up drive on a field with three tags moved (1.6 in, 1.1 in, a 3° turn) and one on the wrong bracket. Nothing here can be saved.</div>` : ""}
      ${r.official ? fieldMap(r) : ""}
      ${moved.length ? `<div class="tblwrap"><table class="t fit-w"><thead><tr><th>Tag</th><th data-tip="cal.fs-moved" data-quiet>Moved</th><th data-tip="cal.fs-xyz" data-quiet>x / y / z (in)</th><th data-tip="cal.fs-turned" data-quiet>Turned</th><th data-tip="cal.fs-sigma" data-quiet>±</th><th data-tip="cal.fs-views" data-quiet>Views</th><th></th></tr></thead><tbody>
        ${moved.map(x => `<tr><td>${x.id}</td><td class="num mono">${cmIn(x.moved_cm)} in</td>
          <td class="num mono">${cmIn(x.dx_cm)} / ${cmIn(x.dy_cm)} / ${cmIn(x.dz_cm)}</td><td class="num mono">${fmt(x.turned_deg, 1)}°</td>
          <td class="num mono small">${cmIn(x.sigma_cm)} in, ${fmt(x.sigma_deg, 1)}°</td><td class="num">${x.views}</td>
          <td>${x.trusted ? `<span class="chip warn">corrected</span>` : `<span class="chip bad">kept official</span>`}</td></tr>`).join("")}
      </tbody></table></div>` : ""}
      ${findings(r.findings)}
      ${r.layout_text && !r.practice && moved.some(x => x.trusted) ? `<button class="btn primary" id="fs-save" data-tip="cal.save">Save the surveyed layout (${esc(r.path || "")})…</button>` : ""}`;
    const b = $("#fs-save", out);
    if (b) b.onclick = async () => {
      if (!(await App.previewAndSave({ kind: "layout", text: r.layout_text }, "Surveyed AprilTag layout"))) return;
      // The robot starts from the official layout this field is built like; the survey moves tags on it.
      if (r.variant) await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["vision", "field"], value: r.variant },
        `This field is the ${r.variant === "andymark" ? "AndyMark" : "welded"} one`);
    };
  }

  $("#fs-start", root).onclick = async () => {
    const r = await App.api("/api/survey/start", {});
    if (!r.ok) { App.toast(r.error, 6000); return; }
    clearInterval(surveyTimer);
    surveyTimer = setInterval(surveyState, 1000);
    surveyState();
  };
  $("#fs-stop", root).onclick = async () => { await App.api("/api/survey/stop", {}); surveyState(); };
  $("#fs-solve", root).onclick = async () => {
    $("#fs-out", root).innerHTML = `<p class="hint">Working it out (a few seconds)…</p>`;
    showSurvey(await App.api("/api/survey/solve", { variant: $("#fs-variant", root).value, layout: FieldMap.key() }));
  };
  // ---------------------------------------------------------------- 9. New field
  // Light, tags and the mount: newfield.py on the server, the camera through CameraUI's connection.
  let nfTimer = null;
  let lightMarked = null;
  function paintLight(L) {
    const out = $("#nf-light-out", root), msg = $("#nf-light-msg", root);
    if (!L || L.state === "none") return;
    msg.textContent = L.message || "";
    const running = L.state === "running";
    $("#nf-light", root).disabled = running;
    $("#nf-light-stop", root).hidden = !running;
    $("#nf-light-back", root).hidden = running || !L.before || !Object.keys(L.before).length;
    out.innerHTML = L.trials && L.trials.length ? `<table class="t small"><thead><tr><th class="num" data-tip="cal.nf-gain" data-quiet>Gain</th><th class="num" data-tip="cal.nf-seen" data-quiet>Frames with a tag</th>
        <th class="num" data-tip="cal.nf-perframe" data-quiet>Tags a frame</th><th class="num" data-tip="cal.nf-ambiguity" data-quiet>Ambiguity</th></tr></thead><tbody>${L.trials.map(t => `<tr class="${L.result && L.result.gain === t.gain ? "now" : ""}">
        <td class="num">${t.gain}</td><td class="num">${Math.round(t.seen * 100)}%</td><td class="num">${fmt(t.tags, 1)}</td>
        <td class="num">${t.ambiguity == null ? "–" : fmt(t.ambiguity, 2)}</td></tr>`).join("")}</tbody></table>
        <p class="small muted">Exposure ${L.exposure_us} µs: a fast turn smears a tag by a few pixels at most.</p>` : "";
    // Finished with a setting found: this venue's light is done (A new field or event counts it).
    if (L.state === "finished" && L.result && lightMarked !== L.message) {
      lightMarked = L.message;
      HowTo.mark("calibrate", "cal_light", true, `Exposure ${L.result.exposure_us} µs, gain ${L.result.gain}.`);
    }
  }
  function paintNewField(r) {
    if (!r || !r.ok) return;
    if (r.default_host && !App.cameraHost) App.cameraHost = r.default_host;
    $("#nf-msg", root).textContent = r.message || "";
    $("#nf-sweep", root).disabled = r.running;
    const sv = r.survey || {};
    $("#nf-sweeps", root).innerHTML = r.sweeps.length ? `${r.sweeps.length} sweep${r.sweeps.length === 1 ? "" : "s"}: ${r.sweeps.map(s =>
        `${esc(s.when)} ${s.outcome === "DONE" ? "done" : esc(s.outcome.toLowerCase())}`).join(", ")}. ${sv.sightings || 0} sightings of ${(sv.tags || []).length} tags, ${sv.views || 0} views with two or more.` : "";
    const m = r.mount;
    $("#nf-mount", root).innerHTML = !m ? `<span class="muted">After a sweep.</span>` : m.ok == null ? `<span class="level warn">warn</span> ${esc(m.why)}`
      : `<span class="level ${m.ok ? "ok" : "error"}">${m.ok ? "ok" : "error"}</span> ${esc(m.why)} <span class="muted">(${m.samples} poses; ${cmIn(m.spread_cm)} in, ${m.heading_offset_deg}°)</span>`;
    // Decision 395: the same spin says where the camera is, not only that it is off.
    const at = r.place;
    if (at && at.why) {
      $("#nf-mount", root).insertAdjacentHTML("beforeend", `<p><span class="level ${at.ok ? "ok" : at.ok === false ? "warn" : "info"}">${at.ok ? "ok" : at.ok === false ? "warn" : "info"}</span> ${esc(at.why)}</p>
        ${at.edit ? `<div class="row"><button class="btn primary" id="nf-place-save" data-tip="cal.nf-place">Save this position…</button></div>` : ""}`);
      const b = $("#nf-place-save", root);
      if (b) b.onclick = async () => {
        if (await App.previewAndSave({ kind: "edits", edits: [at.edit] }, `Camera position from the spin: ${at.camera}`)) pollNewField();
      };
    }
    paintLight(r.lighting);
    if (m && m.ok != null) HowTo.mark("calibrate", "cal_newfield", m.ok, m.why);
    paintFloor(r.floor || [], r.running);
    paintCarpet(r.carpet);
    paintGrip(r.grip, r.running);
  }
  // Decision 311a: the correction the floor drives call for, and the one the robot has.
  function paintCarpet(c) {
    const el = $("#nf-carpet", root);
    const p = c && c.proposed, s = c && c.saved;
    if (!p && !(s && s.on)) { el.innerHTML = ""; return; }
    el.innerHTML = `${c.wrong_frame ? `<p><span class="level error">wrong way</span> ${esc(c.wrong_frame)}</p>` : ""}${s && s.on ? `<p><span class="level ok">on</span> The robot corrects its odometry for the carpet: ${esc((s.words || []).join(" "))}${s.at ? ` <span class="muted">Measured ${esc(new Date(s.at).toLocaleDateString("en-US", { timeZone: "America/Chicago", month: "short", day: "numeric" }))}, for that carpet only.</span>` : ""}</p>` : ""}
      ${c.old ? `<p><span class="level warn">another carpet?</span> ${esc(c.old)}</p>` : ""}
      ${p && p.dirs && Object.keys(p.dirs).length ? `<p>${s && s.on ? "The latest drives call for a new correction" : "These drives call for a correction"}. ${esc(p.words.join(" "))}</p>` : ""}
      ${p && p.refused && p.refused.length ? `<ul class="nf-finds">${p.refused.map(t => `<li><span class="level warn">warn</span> ${esc(t)}</li>`).join("")}</ul>` : ""}
      <div class="row">${p && p.dirs && Object.keys(p.dirs).length ? `<button class="btn primary" id="nf-carpet-on" data-needs-library data-tip="cal.nf-carpet-on">Correct for this carpet</button>` : ""}
        ${s && s.on ? `<button class="btn" id="nf-carpet-off" data-needs-library data-tip="cal.nf-carpet-off">Stop correcting</button>` : ""}</div>`;
    const set = async on => {
      const r = await App.api("/api/newfield/carpet", { on });  // needs-library: #nf-carpet-on, #nf-carpet-off
      App.toast(r.ok ? r.message : r.error);
      pollNewField();
    };
    const on = $("#nf-carpet-on", el), off = $("#nf-carpet-off", el);
    if (on) on.onclick = () => set(true);
    if (off) off.onclick = () => set(false);
  }
  // Stuart 12-11: field calibration redoes the slip test, and measures the carpet's grip.
  function paintGrip(g, running) {
    $("#nf-grip", root).disabled = running;
    if (!g) return;
    const lvl = { ok: "ok", warn: "warn", info: "info", error: "error" };
    const acts = [];
    const rows = Object.entries(g.modules || {});
    $("#nf-grip-out", root).innerHTML = `<div class="nf-floor-run"><b>${g.outcome === "DONE" ? "Pushed" : esc((g.outcome || "").toLowerCase())}</b> <span class="muted">${esc(g.when || "")}</span>
      ${rows.length ? `<table class="t small"><thead><tr>${rows.map(([n]) => `<th class="num">${esc(n)}</th>`).join("")}</tr></thead><tbody><tr>
        ${rows.map(([, m]) => `<td class="num">${m.amps == null ? "–" : fmt(m.amps, 0) + " A"}${m.slipped ? "" : " <span class=\"muted\">held</span>"}</td>`).join("")}</tr></tbody></table>` : ""}
      <ul class="nf-finds">${(g.findings || []).filter(x => x.level === "error" || (x.action && x.action.type === "config") || /grip|limit|slip/i.test(x.title)).map(x => {
        const a = x.action && x.action.type === "config" ? acts.push(x.action) - 1 : -1;
        return `<li><span class="level ${lvl[x.level] || "info"}">${esc(x.level)}</span> <b>${esc(x.title)}</b>${a >= 0 ? ` <button class="btn" data-nf-act="${a}" data-tip="cal.nf-grip-use">Use ${esc(String(acts[a].value))}${/currentLimit/.test(acts[a].path.join(".")) ? " A" : ""}</button>` : ""}</li>`;
      }).join("")}</ul></div>`;
    $$("[data-nf-act]", $("#nf-grip-out", root)).forEach(b => b.onclick = () => {
      const a = acts[+b.dataset.nfAct];
      App.previewAndSave({ kind: "edit", file: a.file, path: a.path, value: a.value }, "This carpet");
    });
  }
  $("#nf-grip", root).onclick = async () => {
    const b = $("#nf-grip", root);
    if (App.env() !== "FIELD") { App.refuse(b, 'Say where the robot is first: On the floor (the "Where" chip at the top), front bumper against the wall.'); return; }
    if (!(await App.startSoon("pushes the robot's bumper into the wall until each wheel slips", "slip", "ALL"))) { $("#nf-msg", root).textContent = App.cancelled().message; return; }
    const r = await App.api("/api/newfield/grip", {});  // needs-library: #nf-grip
    if (!r.ok) { $("#nf-msg", root).textContent = r.error; return; }
    pollNewField();
  };
  // Decision 311: the floor where the team calibrates (fieldfloor.py), along and across.
  function paintFloor(runs, running) {
    $("#nf-floor-along", root).disabled = running;
    $("#nf-floor-across", root).disabled = running;
    if (!runs.length) return;
    const lvl = { ok: "ok", warn: "warn", info: "info" };
    // Decision 395: half of how far apart the passes were, beside their average.
    const half = (f, g, k, by, d) => f.passes > 1 && f.spread && f.spread[g.dir] ? ` <span class="muted">± ${fmt(f.spread[g.dir][k] * by / 2, d)}</span>` : "";
    $("#nf-floor", root).innerHTML = runs.map(f => `<div class="nf-floor-run"><b>${esc(f.axis_words || f.axis)}</b> <span class="muted">${esc(f.when || "")}${f.passes ? ` · ${f.passes === 1 ? "1 pass" : `average of ${f.passes} passes`}` : ""}</span>
      ${f.legs && f.legs.length ? `<table class="t small"><thead><tr><th>Leg</th><th class="num">Wheels said</th><th class="num">Really</th><th class="num">Off</th><th class="num">Sideways</th></tr></thead><tbody>
        ${f.legs.map(g => `<tr><td>${esc(g.dir || "–")}</td><td class="num">${fmt(g.odo_ft, 2)} ft</td><td class="num">${g.true_ft == null ? "–" : fmt(g.true_ft, 2) + " ft"}</td>
          <td class="num">${g.pct == null ? "–" : (g.pct > 0 ? "+" : "") + fmt(g.pct, 1) + "%" + half(f, g, "pct", 1, 1)}</td><td class="num">${g.side_in == null ? "–" : fmt(Math.abs(g.side_in), 1) + " in" + half(f, g, "side_m", 1 / 0.0254, 1)}</td></tr>`).join("")}</tbody></table>` : ""}
      <ul class="nf-finds">${(f.findings || []).map(x => `<li><span class="level ${lvl[x.level] || "info"}">${esc(x.level)}</span> ${esc(x.text)}</li>`).join("")}</ul></div>`).join("");
  }
  async function floorRun(axis) {
    const b = $(`#nf-floor-${axis}`, root), spot = FieldMap.floor(axis);
    if (App.env() !== "FIELD") { App.refuse(b, 'Say where the robot is first: On the floor, with room to drive (the "Where" chip at the top).'); return; }
    if (!(await App.startSoon(`drives the robot out and back ${axis} the field`, "maneuver", "ALL"))) { $("#nf-msg", root).textContent = App.cancelled().message; return; }
    const r = await App.api("/api/newfield/floor", { axis, maneuver: spot ? spot.maneuver : undefined });  // needs-library: #nf-floor-along, #nf-floor-across
    if (!r.ok) { $("#nf-msg", root).textContent = r.error; return; }
    pollNewField();
  }
  $("#nf-floor-along", root).onclick = () => floorRun("along");
  $("#nf-floor-across", root).onclick = () => floorRun("across");
  async function pollNewField() {
    clearTimeout(nfTimer);
    const r = await App.api("/api/newfield");
    paintNewField(r);
    if (r && (r.running || (r.lighting && r.lighting.state === "running"))) nfTimer = setTimeout(pollNewField, 700);
  }
  $("#nf-light", root).onclick = async () => {
    const cam = CameraUI.info() && CameraUI.currentCam();
    if (!cam) { App.toast("Connect to the camera first: 6. Camera lens, Connect to the camera.", 6000); return; }
    const r = await App.api("/api/camera/lighting", { host: CameraUI.host(), camera: cam.unique });
    if (!r.ok) { $("#nf-light-msg", root).textContent = r.error; return; }
    pollNewField();
  };
  $("#nf-light-stop", root).onclick = () => App.api("/api/camera/lighting/stop", {}).then(pollNewField);
  $("#nf-light-back", root).onclick = () => App.api("/api/camera/lighting/restore", {}).then(pollNewField);
  $("#nf-sweep", root).onclick = async () => {
    // It spins the robot: the second's wait and cancel every motor start has (decision 160).
    if (!(await App.startSoon("spins the robot in place", "spin", "ALL"))) { $("#nf-msg", root).textContent = App.cancelled().message; return; }
    const r = await App.api("/api/newfield/sweep", {});  // needs-library: #nf-sweep
    if (!r.ok) { $("#nf-msg", root).textContent = r.error; return; }
    pollNewField();
  };
  $("#nf-reset", root).onclick = () => App.api("/api/newfield/reset", {}).then(pollNewField);
  $("#nf-solve", root).onclick = async () => {
    // Field tags works it out and saves it: show it there.
    showSurvey(await App.api("/api/survey/solve", { variant: $("#fs-variant", root).value, layout: FieldMap.key() }));
    const job = $('#tab-calibrate [data-rail-job="field"]');
    if (job) job.click();
  };
  App.on("tab", t => { if (t === "calibrate") pollNewField(); });
  CameraUI.mount($("#cm-box", root));
  $("#fs-practice", root).onclick = async () => {
    $("#fs-out", root).innerHTML = `<p class="hint">Working it out (a few seconds)…</p>`;
    showSurvey(await App.api("/api/survey/solve", { practice: true }));
  };

  // ---------------------------------------------------------------- spin
  $("#cg-spin", root).onclick = async () => {
    const real = wheels && !wheels.practice && wheels.average_in ? wheels.configured_in / wheels.average_in : 1;
    const r = await App.api("/api/geometry/spin?configured_over_real=" + real);
    $("#cg-spin-out", root).innerHTML = (r.run ? `<p class="small muted">From ${esc(r.run)}${real !== 1 ? `, with the wheel sizes just measured taken out` : ""}.</p>` : "") + findings(r.findings);
    // Another robot's spin is shown, never counted for this one.
    if (r.run && r.robot_match) {
      const bad = (r.findings || []).find(f => f.level === "error" || f.level === "warn");
      HowTo.mark("calibrate", "cal_spin", !bad, bad ? bad.title : "The gyro and the wheels agree.");
    }
  };

  // ---------------------------------------------------------------- 10. Accuracy
  // One maneuver from the 2026 catalog (maneuvers.py, the robot's ManeuverCatalog), asked for by its
  // id so a robot with another list refuses rather than drive the wrong one. The odometry steers the
  // run, so only the tape (or AprilTags) scores it.
  let maneuvers = null, acRun = null;
  const picked = () => (maneuvers || []).find(m => String(m.id) === $("#ac-pick", root).value);
  function paintPick() {
    const m = picked();
    if (!m) return;
    $("#ac-info", root).textContent = `${fmt(m.travel_m * U.FT_PER_M, 0)} ft in all, budget ${U.length(m.budget_m)}; reaches ${U.length(m.ahead_m, 0)} ahead, ${U.length(m.side_m, 0)} to one side`;
    try { localStorage.setItem("slothtune.maneuver", m.name); } catch (e) { /* storage blocked */ }
  }
  async function loadManeuvers() {
    if (maneuvers) return;
    const r = await App.api("/api/maneuvers");
    if (!r.ok) return;
    maneuvers = r.maneuvers;
    const groups = {};
    maneuvers.forEach(m => (groups[m.family_label] = groups[m.family_label] || []).push(m));
    const sel = $("#ac-pick", root);
    sel.innerHTML = Object.entries(groups).map(([label, list]) => `<optgroup label="${esc(label)}">${list.map(m =>
      `<option value="${m.id}">${esc(m.description)} (${fmt(m.travel_m * U.FT_PER_M, 0)} ft)</option>`).join("")}</optgroup>`).join("");
    let last = "";
    try { last = localStorage.getItem("slothtune.maneuver") || ""; } catch (e) { /* storage blocked */ }
    const keep = maneuvers.find(m => m.name === last);
    if (keep) sel.value = String(keep.id);
    paintPick();
  }
  function showAccuracy(doc, rep) {
    const r = rep || doc.report || {}, m = r.measured || {}, out = $("#ac-out", root);
    const deg = d => d == null || !isFinite(d) ? "–" : `${d > 0 ? "+" : ""}${fmt(d, 1)}°`;
    const row = (label, x, y, d, off) => `<tr><td>${label}</td><td class="num mono">${inch(x)}</td><td class="num mono">${inch(y)}</td>
      <td class="num mono">${deg(d)}</td><td class="num mono">${off == null ? "" : `<b>${inch(off)}</b>`}</td></tr>`;
    const truth = m.truth ? row(m.truth === "the tape" ? "Tape" : "AprilTags", m.truth_x_m, m.truth_y_m,
      m.heading_error_deg == null ? null : m.expected_deg + m.heading_error_deg, m.error_m) : "";
    const fam = (r.findings || []).find(f => f.kind === "family");
    const mirror = fam && fam.action && fam.action.args ? (maneuvers || []).find(x => x.id === fam.action.args.id) : null;
    out.innerHTML = `<p><b>${esc(r.summary || "")}</b></p>
      ${m.expected_x_m != null ? `<div class="tblwrap"><table class="t fit-w"><thead><tr><th></th><th data-tip="cal.ac-fwd" data-quiet>Forward</th>
        <th data-tip="cal.ac-left" data-quiet>Left</th><th data-tip="cal.ac-facing" data-quiet>Facing</th><th data-tip="cal.ac-off" data-quiet>From the plan</th></tr></thead><tbody>
        ${row("Plan", m.expected_x_m, m.expected_y_m, m.expected_deg, null)}
        ${row("Odometry", m.odometry_x_m, m.odometry_y_m, m.odometry_deg, m.odometry_residual_m)}${truth}</tbody></table></div>` : ""}
      ${findings((r.findings || []).filter(f => f.learn !== "battery"))}
      ${mirror ? `<div class="row"><button class="btn small moves" id="ac-mirror" data-needs-library data-tip="cal.ac-mirror">Drive its mirror: ${esc(mirror.name)}</button></div>` : ""}`;
    const b = $("#ac-mirror", out);
    if (b) b.onclick = () => { $("#ac-pick", root).value = String(mirror.id); paintPick(); $("#ac-run", root).click(); };
  }
  $("#ac-pick", root).onchange = paintPick;
  $("#ac-run", root).onclick = async () => {
    const m = picked(), b = $("#ac-run", root);
    if (!m) { App.refuse(b, "The maneuver list didn't load: reload the page."); return; }
    if (!["FIELD", "SIM"].includes(App.env())) { App.refuse(b, 'Say where the robot is first: On the floor, with the clear floor ahead and to each side (the "Where" chip at the top).'); return; }
    $("#ac-out", root).innerHTML = `<p class="hint">Hold the deadman: ${esc(m.name)}, ${fmt(m.travel_m * U.FT_PER_M, 0)} ft, leg by leg, until it stands still…</p>`;
    // Decision 160: locked the app's way while it runs, so the keyboard focus stays on it.
    await App.whileRunning(b, async () => {
      try {
        acRun = await App.runTest("maneuver", "ALL", { id: m.id }, { what: `drives the robot: ${m.name}` });  // needs-library: #ac-run
        ["#ac-fwd", "#ac-left", "#ac-hdg"].forEach(id => { $(id, root).value = ""; });
        $("#ac-score", root).disabled = false;
        showAccuracy(acRun);
      } catch (e) { $("#ac-out", root).innerHTML = `<p class="hint">${esc(e.message)}</p>`; }
    });
  };
  $("#ac-score", root).onclick = async () => {
    if (!acRun) return;
    const f = $("#ac-fwd", root).value, l = $("#ac-left", root).value, h = $("#ac-hdg", root).value;
    if (f === "" || l === "") { App.toast("Type where the robot's center stopped: forward and left of the start mark, in inches (0 is fine)."); return; }
    // Typed in inches and degrees; the analysis takes meters.
    showAccuracy(acRun, await App.api("/api/analyze", { file: acRun._file, tape_forward: U.mFromIn(+f), tape_lateral: U.mFromIn(+l),
      tape_heading: h === "" ? null : +h }));
  };
  App.on("tab", t => { if (t === "calibrate") loadManeuvers(); });
  // ---------------------------------------------------------------- model constants (decision 296)
  // Every mechanism's model three ways - in slothtune.json, as the robot loaded it, as its last
  // measuring run found it - and Save, like a mechanism's gains: a preview, then the file.
  const MD_KEYS = [["kS", "kS (V)"], ["kV", "kV"], ["kA", "kA"], ["kG", "kG (V)"], ["offsetRad", "Level at (deg)"], ["delayS", "Speed read late (ms)"], ["r2", "Fit"]];
  const mdShow = (k, v) => v == null || !Number.isFinite(+v) ? "–" : k === "offsetRad" ? fmt(+v * 180 / Math.PI, 1)
    : k === "delayS" ? fmt(+v * 1000, 0) : k === "r2" ? fmt(100 * v, 1) + "%" : (+v).toPrecision(4);
  const mdSame = (a, b) => !!a && !!b && MD_KEYS.every(([k]) => (a[k] == null && b[k] == null) || Math.abs((+a[k] || 0) - (+b[k] || 0)) < 1e-6);
  async function showModels() {
    const out = $("#md-out", root);
    if (!out) return;
    const r = await App.api("/api/models");
    if (!r.ok) { out.innerHTML = `<p class="small muted">${esc(r.error || "")}</p>`; return; }
    const rb = r.robot || {};
    const robotRows = `<table class="t small fit-w"><thead><tr><th>The robot</th><th class="num">Value</th><th>From</th></tr></thead><tbody>
      <tr><td>Weight</td><td class="num mono">${rb.mass_kg ? esc(U.mass(rb.mass_kg)) : "–"}</td><td class="small">${esc(rb.mass_from || "")}</td></tr>
      <tr><td>${Learn.term("moment_of_inertia", "Moment of inertia")}</td><td class="num mono">${rb.moi ? esc(U.inertia(rb.moi)) : "–"}</td><td class="small">${esc(rb.moi_from || "")}</td></tr>
      <tr><td>${Learn.term("wheel_size", "Wheel diameter")}</td><td class="num mono">${rb.wheel_in ? fmt(rb.wheel_in, 3) + " in" : "–"}</td><td class="small">the swerve files (Wheel sizes measures it)</td></tr></tbody></table>`;
    const sys = r.systems || [];
    // A mechanism with nothing anywhere gets one shared line, not an empty table each.
    const empty = s => !s.saved && !(s.robot && s.robot.values && Object.keys(s.robot.values).length) && !s.measured;
    const blank = sys.filter(empty);
    const blankLine = blank.length ? `<p class="small muted">Not measured yet: ${blank.map(s => `<b>${esc(s.name)}</b>${r.connected && !s.registered ? " (not in the robot's code)" : ""}`).join(", ")}.
      To measure one: Systems, pick it, Auto-tune, <b>Measure, then compute</b>.</p>` : "";
    const one = s => {
      const sv = s.saved || null, rv = s.robot ? s.robot.values : null, mv = s.measured || null;
      const cols = [["In slothtune.json", sv], ["On the robot", rv], ["Last measured", mv]];
      const newer = mv && !mdSame(mv, sv);
      const stale = sv && r.connected && s.registered && !mdSame(sv, rv);
      return `<div class="md-sys"><h3>${esc(s.name)}${s.kind ? ` <span class="muted small">${esc(String(s.kind).toLowerCase())}</span>` : ""}</h3>
        <table class="t small"><thead><tr><th></th>${cols.map(([h]) => `<th class="num">${h}</th>`).join("")}</tr></thead><tbody>
        ${MD_KEYS.filter(([k]) => cols.some(([, c]) => c && c[k] != null)).map(([k, label]) => `<tr><td>${esc(label)}</td>${cols.map(([, c]) => `<td class="num mono">${c ? mdShow(k, c[k]) : "–"}</td>`).join("")}</tr>`).join("")
          || `<tr><td colspan="4" class="muted">Not measured yet: Systems, ${esc(s.name)}, Auto-tune, Measure, then compute.</td></tr>`}</tbody></table>
        ${sv && sv.measured ? `<p class="small muted">Saved model measured ${esc(sv.measured)}${sv.units ? `, in ${esc(sv.units)}` : ""}.</p>` : ""}
        ${stale ? `<p class="small warn-ink">The robot is running ${rv ? "a different model" : "without this model"}: redeploy so it loads slothtune.json.</p>` : ""}
        ${r.connected && !s.registered ? `<p class="small muted">The robot's code doesn't register ${esc(s.name)}.</p>` : ""}
        ${newer ? `<div class="row"><button class="btn primary" data-md-save="${esc(s.name)}" data-tip="cal.model-save">Save the measured model…</button></div>` : ""}</div>`;
    };
    out.innerHTML = `${robotRows}${sys.length ? sys.filter(s => !empty(s)).map(one).join("") + blankLine : `<p class="small muted">No mechanism yet: register one in the robot code and set it up in Systems.</p>`}
      ${!r.connected ? `<p class="small muted">Not connected: "On the robot" fills in once it is.</p>` : ""}`;
    $$("[data-md-save]", out).forEach(b => b.onclick = async () => {
      const s = sys.find(x => x.name === b.dataset.mdSave);
      if (s && s.measured && await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["systems", s.name, "model"], value: s.measured },
        `${s.name}: its measured model`)) showModels();
    });
  }
  $("#md-get", root).onclick = () => { showModels(); showCad(); };
  // ---------------------------------------------------------------- physics from the CAD (decision 313)
  // The Onshape URDF export cad2ascope reads (it carries every part's weight): each mechanism's
  // weight and inertia beside the physics it has now, and Use saves them as its "cad" numbers - a
  // starting point, as a ReCalc link is: the first test and first gains come from them, and tuning
  // on the real robot corrects the gains.
  const cadPhys = m => m.kind === "elevator" ? `moves ${U.mass(m.effective_kg, 1)}${Math.abs(m.gravity_kg - m.effective_kg) > 0.05 ? `, holds up ${U.mass(m.gravity_kg, 1)}` : ""}`
    : m.kind === "flywheel" ? U.inertia(m.moi_kgm2, 1)
    : `${U.mass(m.mass_kg, 1)}, center ${U.length(m.com_m, 1)} out, ${U.inertia(m.moi_kgm2, 0)}`;
  const ffPair = ff => ff ? `kA ${ff.kA == null ? "–" : (+ff.kA).toPrecision(3)}${ff.kG ? ` · kG ${(+ff.kG).toPrecision(3)} V` : ""}` : "–";
  async function showCad() {
    const box = $("#md-cad", root);
    if (!box) return;
    const r = await App.api("/api/cad");
    if (!r.ok) { box.innerHTML = ""; return; }
    const pickers = `<span class="row">${(r.found || []).length ? `<select id="cad-found" aria-label="An export in the robot project" data-tip="cal.cad-found">${r.found.map((f, i) =>
        `<option value="${i}">${esc(f)}</option>`).join("")}</select><button class="btn small" id="cad-read" data-tip="cal.cad-read">Read it</button>` : ""}
      <button class="btn small" id="cad-pick" data-tip="cal.cad-file">Pick the export…</button><input type="file" id="cad-file" accept=".zip,.urdf" hidden></span>`;
    const head = `<div class="row spread"><h3 data-tip="cal.cad">From the CAD</h3>${pickers}</div>`;
    if (!r.mechanisms) {
      box.innerHTML = `${head}<p class="small">The robot's ${Learn.term("cad_physics", "Onshape export")} (the URDF zip
        <a href="https://github.com/FRC1076/cad2ascope" target="_blank" rel="noopener">cad2ascope</a> reads) knows every part's weight. From it: each
        mechanism's weight and inertia, and the robot's center of mass. A starting point, like a ReCalc link: tuning on the robot corrects the gains.
        ${(r.found || []).length ? "" : `No export in this robot's <span class="mono">cad/</span> folder: pick the zip.`}</p>`;
    } else {
      const rb = r.robot || {}, now = r.robot_now || {}, imp = r.imported || {};
      const names = Object.keys(r.systems || {});
      const assumed = /^assumed/.test(now.mass_from || ""), moiMeasured = /^slothtune\.json/.test(now.moi_from || "");
      box.innerHTML = `${head}
        <p class="small"><b>${esc(imp.source || "?")}</b>, read ${imp.when ? esc(new Date(imp.when * 1000).toLocaleString([], { month: "numeric", day: "numeric", hour: "numeric", minute: "2-digit" })) : ""}${imp.yaml ? " with cad/advantagescope.yaml" : ""}.
          ${r.stale ? `<span class="warn-ink">The code has changed since: read it again if the CAD did too.</span>` : ""}
          A starting point: the first test and gains come from it, then tuning on the robot corrects them.</p>
        <table class="t small fit-w"><thead><tr><th>The robot</th><th class="num">CAD</th><th class="num">Now</th><th></th></tr></thead><tbody>
          <tr><td>Weight</td><td class="num mono">${esc(U.mass(rb.mass_kg, 1))}</td><td class="num mono">${now.mass_kg ? esc(U.mass(now.mass_kg, 1)) : "–"}</td>
            <td>${assumed ? `<button class="btn small" data-cad-top="robotMassKg" data-v="${rb.mass_kg}" data-tip="cal.cad-use">Use</button>` : `<span class="muted">${esc(now.mass_from || "")}</span>`}</td></tr>
          <tr><td>Center of mass height</td><td class="num mono">${rb.cg_height_m == null ? "–" : esc(U.length(rb.cg_height_m, 1))}</td><td class="num">–</td><td class="muted">${rb.cg_height_m == null ? "no ascope_origin" : "above the floor"}</td></tr>
          <tr><td>${Learn.term("moment_of_inertia", "Moment of inertia")}</td><td class="num mono">${esc(U.inertia(rb.yaw_moi_kgm2))}</td><td class="num mono">${now.moi ? esc(U.inertia(now.moi)) : "–"}</td>
            <td>${moiMeasured ? `<span class="muted">measured</span>` : `<button class="btn small" data-cad-top="robotMoiKgM2" data-v="${rb.yaw_moi_kgm2}" data-tip="cal.cad-use">Use</button>`}</td></tr>
        </tbody></table>
        ${(r.mechanisms || []).length ? `<table class="t small cad-mechs"><thead><tr><th>In the CAD</th><th>The code's</th><th class="num">CAD gives</th><th class="num">Now</th><th></th></tr></thead><tbody>
          ${r.mechanisms.map(m => `<tr><td><b>${esc(m.label)}</b> <span class="muted">${esc(m.kind)}</span><div class="muted">${esc(cadPhys(m))}</div></td>
            <td><select data-cad-match="${esc(m.key)}" aria-label="The code's mechanism for ${esc(m.label)}" data-tip="cal.cad-match">
              <option value="">none</option>${names.map(n => `<option ${n === m.system ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></td>
            <td class="num mono">${m.cad && m.cad.ok ? esc(ffPair(m.cad_ff)) : "–"}</td><td class="num mono">${esc(ffPair(m.now_ff))}</td>
            <td>${!m.system ? "" : m.in_use ? `<span class="ok-t">In use</span>` : m.edits.length
              ? `<button class="btn small primary" data-cad-use="${esc(m.key)}" data-tip="cal.cad-use">Use</button>`
              : `<span class="small warn-ink">Needs ${esc((m.cad && m.cad.missing || []).join("; "))}</span>`}</td></tr>`).join("")}</tbody></table>`
          : `<p class="small muted">No mechanism in the export moves: in Onshape, name the moving mates j_something.</p>`}
        ${(r.warnings || []).length ? `<ul class="small warn-ink cad-warn">${r.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}`;
    }
    const read = $("#cad-read", box);
    if (read) read.onclick = async () => {
      read.disabled = true;
      const x = await App.api("/api/cad/import", { found: +$("#cad-found", box).value });
      if (!x.ok) App.toast(x.error, 8000);
      showCad();
    };
    $("#cad-pick", box).onclick = () => $("#cad-file", box).click();
    $("#cad-file", box).onchange = e => {
      const f = e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = async () => {
        const x = await App.api("/api/cad/import", { name: f.name, data: String(rd.result).split(",")[1] || "" });
        if (!x.ok) App.toast(x.error, 8000);
        showCad();
      };
      rd.readAsDataURL(f);
    };
    $$("[data-cad-match]", box).forEach(sel => sel.onchange = async () => {
      const x = await App.api("/api/cad/match", { key: sel.dataset.cadMatch, system: sel.value || null });
      if (!x.ok) App.toast(x.error, 6000);
      showCad();
    });
    $$("[data-cad-use]", box).forEach(b => b.onclick = async () => {
      const m = r.mechanisms.find(x => x.key === b.dataset.cadUse);
      if (m && await App.previewAndSave({ kind: "edits", edits: m.edits }, `${m.system}: its weights from the CAD`)) { showCad(); showModels(); }
    });
    $$("[data-cad-top]", box).forEach(b => b.onclick = async () => {
      if (await App.previewAndSave({ kind: "edit", file: "slothtune.json", path: [b.dataset.cadTop], value: Math.round(+b.dataset.v * 1e4) / 1e4 },
        b.dataset.cadTop === "robotMassKg" ? "The robot's weight, from the CAD" : "The robot's moment of inertia, from the CAD")) { showCad(); showModels(); }
    });
  }
  // ---------------------------------------------------------------- robot numbers (decision 308)
  // Every physical number this laptop has, where it came from and when, and whether the robot's own
  // copy (kept on the robot, untouched by a deploy) says the same. Share merges the two.
  const numVal = (key, v) => {
    if (v == null) return "cleared";
    if (/MassKg$/.test(key)) return U.mass(v, 1);
    if (key === "robotMoiKgM2") return U.inertia(v);
    if (typeof v === "number") return fmt(v, 3);
    if (typeof v === "string") return v.length > 28 ? v.slice(0, 26) + "…" : v;
    if (typeof v === "object") {
      const parts = Object.entries(v).filter(([k, x]) => x != null && typeof x !== "object" && k !== "calculator").slice(0, 4);
      return parts.map(([k, x]) => `${k} ${typeof x === "number" ? (Number.isInteger(+x) ? x : (+x).toPrecision(3)) : x}`).join(", ") || "set";
    }
    return String(v);
  };
  async function showNumbers() {
    const r = await App.api("/api/numbers");
    const rows = r.numbers || [];
    const said = { same: "same", "only here": "not yet", "only on the robot": "only there", differs: "differs" };
    const where = !r.connected ? "Connect to the robot to compare with its copy."
      : !r.keeps ? "This robot's code keeps no copy yet: deploy it with Sloth Tune's library."
      : `The robot keeps its copy in <span class="mono">${esc(r.where)}</span>, which a code deploy never touches.`;
    App.modal(`<h2>Robot numbers</h2>
      <p class="small">The robot's physical numbers: its weight, turning inertia, and each mechanism's physics, limits and model.
        This laptop keeps them in slothtune.json with the code. ${where} When two copies differ, the better source wins
        (measured on the robot, then CAD, then a calculator, then the code), then the newer.</p>
      <div class="num-scroll">${rows.length ? `<table class="t small"><thead><tr><th>Number</th><th>Value</th><th>From</th><th>When</th>${r.keeps ? "<th>On the robot</th>" : ""}</tr></thead><tbody>
        ${rows.map(n => `<tr><td>${esc(n.label)}</td><td class="mono">${esc(numVal(n.key, n.value))}</td><td>${esc(n.source || "")}</td>
          <td>${esc(n.at ? new Date(n.at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "")}</td>${r.keeps ? `<td>${esc(said[n.robot] || "")}</td>` : ""}</tr>`).join("")}
        </tbody></table>` : `<p class="small muted">No robot numbers saved yet: weigh the robot above, or set a mechanism's physics in Systems.</p>`}</div>
      <div class="row">${r.keeps ? `<button class="btn primary" id="nm-share" data-tip="cal.numbers-share">Share with the robot</button>` : ""}
        <button class="btn" id="nm-close">Close</button></div>`, m => {
      $("#nm-close", m).onclick = () => App.closeModal();
      const s = $("#nm-share", m);
      if (s) s.onclick = async () => { s.disabled = true; const x = await App.syncNumbers(); if (x && !x.took.length && !x.sent.length) App.toast(x.message); showNumbers(); };
    });
  }
  $("#md-numbers", root).onclick = () => showNumbers();
  App.on("tab", t => { if (t === "calibrate") { showModels(); showCad(); } });
})();
