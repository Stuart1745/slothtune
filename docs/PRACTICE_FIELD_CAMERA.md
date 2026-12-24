# Practice field overhead camera: requirements (decision 329, draft 3)

Stuart 12-18: "putting a usb camera on the ceiling facing down on to the field, plugged into the laptop
running sloth tune, then placing a april tag on the top of the robot and using this top down view to
A set up the practice field as well as we can with the real field, and B track the practice robot on
the field and compare where it thinks it is vs where it is." These requirements come from his answers
to 28 questions the same day (numbers in brackets, e.g. [Q7], point at the answer each rests on).
Draft 2, the same day: 329 adopted; 330 the camera isn't chosen yet, so calibration must work with
any camera and offer several tunable options; 331 it is our practice field for the 2027 season.
Draft 3, the same day: "I'd like to be able to calibrate the overhead field camera and field element
placement without needing a robot to be connected to sloth tune" (section 1a).

The point: every check Sloth Tune has today measures the robot with the robot's own sensors (wheels,
gyro, its own camera). A camera on the ceiling is the first ruler that is not the robot.

## 0. Scope and the space

| | |
|---|---|
| Where | The team's own practice field only, for the 2027 season [Q12, Q27; decision 331]. Nowhere else, so the whole feature is a switch that is off by default [Q21]. |
| Field | A half field plus about 10 ft [Q2] (about 37 x 27 ft), real floor tape, team-built elements [Q3], either alliance's colors [Q11]. |
| Light | Even and bright [Q4]. |
| Camera | One USB camera on a long cable [Q5] (an active, powered USB extension: passive USB stops at about 16 ft), into whichever laptop runs Sloth Tune [Q6]. More cameras may come later; nothing below may assume exactly one. |
| Order | A (field setup) before B (tracking) [Q26]. Calibration (section 1) comes before both. |
| Build now | Everything builds and tests before the camera is mounted, against recorded clips and synthetic frames, so mounting it is followed only by calibration [Q28]. |

### What the camera needs to do (guidance for choosing one; decision 330: not chosen yet)
- Sees the whole ~37 x 27 ft area at the robots' tag height (about 2 ft up), so the height that counts
  is the ceiling's less 2 ft (measure it first [Q1]). BOTH sides of the picture must fit (corrected
  12-19: draft 1 sized only the long side): it needs 2 x atan(18.5 ft / h) across and 2 x atan(13.5 ft / h)
  the other way. For a 12 ft ceiling that is 123 x 107 deg (a 16:9 camera would need 135 deg across, a
  4:3 one 123 deg); 15 ft: 110 x 92 deg (16:9: 123 deg, 4:3: 110 deg); 20 ft: 92 x 74 deg (16:9: 106 deg,
  4:3: 92 deg). That is fisheye territory below about 15 ft. The Camera step's "Will this camera cover
  our field?" (decision 352) works it out for any camera; a Microsoft LifeCam HD-3000 (61 x 37 deg)
  would need to hang about 42 ft up. These are the angles that land on the floor. A fisheye's quoted
  diagonal splits by the picture's shape, not by tangents, so it covers less: a 130 deg diagonal fisheye at
  4:3 is about 104 x 78 deg and needs about 18.7 ft, where a standard lens of 130 deg would need 12.8 ft.
  Set the calculator's lens to fisheye, or measure the camera against a wall (lesson "Field of view and
  lens correction").
- Fast enough for a moving robot [Q16]: 60 frames a second or more, a short exposure (a global shutter
  is best: a rolling shutter bends a fast robot's tag).
- Enough pixels that an 8 in robot tag is at least 20 px across at the far corner: 1080p is the floor.
- UVC (no driver to install), fixed focus, manual exposure.

### Any camera: tunable calibration options (decision 330)
Nothing may assume one camera model. Each camera gets a saved **profile**, and its calibration is
tied to the settings it was made with:
- **Video mode:** pick from the resolutions and frame rates the camera itself offers (read over UVC);
  changing the resolution invalidates the lens calibration, and the tool says so.
- **Lens model:** standard (pinhole with radial and tangential distortion) for normal lenses, or
  fisheye (equidistant) for very wide ones (about 120 deg and up); the tool fits both and recommends
  the one with the smaller error.
- **Image controls:** manual exposure, gain, brightness, white balance and focus where the camera has
  them, with a helper like New field's Light: the shortest exposure that still sees the tags, for a
  moving robot.
- **Detection settings:** tag family (36h11 by default), image decimation and blur for speed, the
  smallest tag size in pixels to trust, and a mask that ignores everything outside the field.
- **Calibration targets:** the ChArUco board in several printed sizes (letter, tabloid, a poster
  printed in tiles), its square and marker sizes typed in and checked against the printed ruler; floor
  target sheets in two sizes.
- **Mounting:** height and tilt are measured by C2, never typed; several cameras each get a profile
  (stitching them is for a later draft).
- **An accuracy check** for any profile: error in pixels and in inches on the floor, so two cameras
  or two settings can be compared before choosing.

## 1. Calibration tools (before A and B) [Q28]

**C1. The lens, without the field.** A ChArUco board Sloth Tune prints at true size (letter or
tabloid; a printed 100 mm ruler on the sheet checks the printer didn't scale it). The student holds it
under the camera, or the camera is calibrated on a table before it goes up; the tool says where to hold
it next until the corners and middle are covered, then reports the lens's error in pixels. Saved per
camera. Acceptance: reprojection error under 0.5 px, or the tool says why not.

**C2. Where the camera is, over the field.** The tape measure isn't trusted to an inch [Q1], so the
tool uses what is known exactly:
- printed floor targets (AprilTag sheets Sloth Tune makes, each with a crosshair at its center) laid
  on floor tape intersections whose field position the game manual gives [Q8: the field's own
  markings];
- and the robot itself as the measuring tape: park it at three or more spots; its vision pose (from
  the field's AprilTags, already surveyed by Field calibration) and the overhead camera's view of its
  top tag give the same spot in both frames.
The tool fits the camera's height, tilt and position, shows each target's leftover error in inches,
and flags a target more than 1 in off (moved, or on the wrong tape line). Acceptance: every target
within 1 in, and the fit's own estimate of error shown.

**C1-C3 and all of A work with no robot connected (draft 3).** The robot is never required for the
camera or the field: printed sheets do every job a robot could. The robot-based ways (parking it as a
measuring tape in C2, its camera's survey in A2) stay as optional cross-checks when one happens to be
connected.

**C3. Every session, a 30 s check.** Four floor targets (or the robot at one known spot): if the
camera moved (bumped, a ceiling tile shifted), say so and how much, before any measurement is trusted.

**C4. The camera's delay, for a moving robot [Q16].** The robot spins in place (an existing maneuver);
the overhead heading and the robot's gyro heading are lined up in time; the shift is the camera's
delay. Saved per camera. Times between the laptop and the robot use NetworkTables' server time.

**C5. Each robot's tag [Q13, Q14].** A registry: robot name, tag ID (from 50 up, clear of the game's
IDs), tag size (default 8 in), its height above the floor and its offset from the robot's center,
measured once with the robot square to a floor line. Holds this season's practice and competition
robots, Peashooter, Black team, and guests' robots [Q13]. A guest robot (no Sloth Tune library) can be
tracked and recorded, but has no estimate to compare.

## 2. A: setting up the field [Q7-Q12]

**A1.** A live top-down view with the official field drawing laid over it, for the alliance color
being set up [Q11]: slide each element until it matches [Q7].
**A2.** Exact readouts per element ("move 3 in toward the red wall, turn 2 deg"), with no robot:
- a printed marker sheet (Sloth Tune prints one per element, an AprilTag with the element's name and
  which corner or face it goes on) set flat on top of the element, or against its base, while it is
  placed; the overhead camera sees it and compares it with where the official layout puts that spot.
- Optional, when a robot is connected: the game's own AprilTags on the elements [Q8], measured by the
  robot's camera in Field calibration's survey, as a cross-check of the placement.
**A3.** The element positions found give the game tags' positions on this field (each element's tags
sit at known places on it), written into the robot's field layout [Q9] through the usual preview and
save; no robot needs to be connected to write the file.
**A4.** Tolerance 1 in and 1 deg [Q10]; green when inside, the number when not.
**A5.** Saved as the practice field's setup, and re-checked by C3 each session [Q12].

## 3. B: tracking robots and comparing [Q13-Q20]

**B1.** Track every registered robot's tag, moving [Q16], at the camera's rate, delay-corrected (C4).
**B2.** Compare the truth with all three of the robot's estimates [Q15]: odometry alone, the vision
pose, and the fused pose it drives on. Gaps in inches and degrees, live.
**B3.** Accuracy targets for now [Q17]: within 1 in and 1 deg stopped, within 3 in moving; the tool
reports its own measured accuracy (from C2 and C4) beside every number, so a student never reads 2 in
of camera noise as robot error.
**B4.** Jobs it serves [Q18], each a test with a ground truth: odometry drift over a drive; auto path
accuracy against the planned path; carpet and wheel size; gear ratio; gyro drift; the vision pose;
driver lineup practice.
**B5. Like auto-tuning [Q19].** For each job it runs the maneuver, measures with the ceiling, and
proposes the fix (wheel diameter, drive ratio, camera mount, vision trust, gyro scale), the way
Auto-tune proposes gains: a report with the evidence, then the usual save preview. The real robot's
numbers decide; the ceiling is a measurement, not an override.
**B6.** Past a limit [Q20]: a live warning, a mark on the run, and a finding in After the match and
Troubleshoot.

## 3a. Accuracy settings (Stuart 12-18)

"I would also like to be able to change the accuracy of the robot and the field in the settings."
Every tolerance above is a setting, with the numbers above as defaults, in Settings under the practice
field switch:
- **Field:** how close an element must be to count as placed (A4: 1 in, 1 deg).
- **Robot, stopped and moving:** the accuracy targets (B3: 1 in and 1 deg stopped, 3 in moving), and the
  limits past which a gap warns (B6).
- **Calibration:** how far a floor target may sit off before it is flagged (C2: 1 in), and how far the
  camera may have moved before the session check says recalibrate (C3).
A setting can't be tighter than the camera's own measured accuracy (C2, C4): the tool says so instead
of reporting camera noise as robot error.

## 4. The view [Q21-Q22]

Selectable: a panel in Field calibration, and an overlay in Live, shown only when the practice field
switch is on [Q21]. On the top-down video (or the field drawing when video is off):
- the true robot (solid), its odometry (dashed) and vision pose (dotted), with a fading trail of where
  it really was;
- during an auto, the path the auto intends (PathPlanner's) and the path it really drove;
- each swerve module drawn at its corner with its speed and direction, measured and commanded;
- the robot's states over it: game pieces (loaded, partly loaded, empty: the robot already publishes
  its pieces), the mode, a test running, the motor guard's stage.
Fits 1920x940 and 1536x740, light and dark, mouse and touch, like every Sloth Tune page.

## 5. Recording and replay [Q23-Q24]

**R1.** Every tracked run is recorded: the true path, the robot's estimates and states, beside its log.
**R2.** Video recording is a switch, off by default; replay plays video when it was recorded, else the
paths on the field drawing [Q24].
**R3.** For training drivers [Q24]: replay with the driver's stick inputs and the robot's states; two
runs side by side.
**R4.** Internal only [Q24]: video stays on this laptop, is never committed to the repo, and is never
sent by Help > Share logs. A retention setting (default: keep 30 days) and a delete button.

## 6. Learn [Q25]

A lesson on ground truth (why the robot can't measure itself; what the ceiling sees and what it
can't), one on the camera calibration, and Checklist steps for mounting, calibrating and the session
check.

## 7. Not in this draft
Competitions and other venues [Q12]; more than one camera stitched (allowed for, not built); tracking
robots without a top tag.

## 8. Build order
1. C1, C5 and the printed sheets (ChArUco board, floor targets, robot tags, element markers), tested on
   synthetic frames. New dependency: OpenCV (`opencv-python`), whose AprilTag and ChArUco detectors are
   used; listed in requirements like every other.
2. C2, C3 against a recorded clip of a tag on a floor.
3. A1-A5.
4. C4, B1-B3, the view (section 4).
5. B4-B6, recording and replay, Learn.

## Decisions
- **329:** adopted (Stuart 12-18).
- **330:** the camera isn't chosen; calibration works with any camera, with the tunable options above
  (Stuart 12-18). The guidance under "What the camera needs to do" helps choose one.
- **331:** our practice field, for the 2027 season (Stuart 12-18).

## 9. Part 1, built (12-18): the camera and the field, no robot

Field calibration: Practice field (section 10 has what changed since): 1 Camera, 2 Lens, 3 Over the
field, 4 Elements, 5 Save, Robot tags, and the 30 s session check. Code: tools/slothtune/pfcam.py (data,
words, settings, robot tags), pfcam_cv.py (OpenCV: lens fit, floor fit, session check, element readouts,
synthetic frames), pfcam_src.py (USB, file or clip, the Practice camera), pfcam_api.py (server, live view,
printable sheets); web/pfcam.js. Floor marks and elements are data: fields/<season>.practice.json
(fields/README.md). Tag IDs: robots 50-99, floor targets 100-139, element markers 140-199, the ChArUco
board's own from 200. Not built here (later parts): B (tracking), section 4 (the view), recording, C4.

Needs a real camera to finish: the video modes OpenCV can ask a UVC camera for (it can't list them, so
common ones are tried), which image controls a given camera honors (DirectShow on Windows), the exposure
helper's steps on that camera, and the accuracy a real lens and floor give.

- **347:** the installed app bundles OpenCV (about 60-90 MB more), or only a run from the repo has it.
  Recommended: bundle it.
- **348:** the 2026 file is filled from the layout's numbers, not checked against the manual: its floor
  marks are measured points (2026 has few tape crossings a ceiling camera can see), and each marker's place
  assumes an element's base is flush with its tag face. Recommended: check them on our practice field
  before first use; fill 2027's from the manual after kickoff.
- **349:** element marker sheets default to large (8 in tag, tabloid): a 6 in tag at the far corners of a
  1080p camera 20 ft up is under the 16 px the detector trusts. Small (6 in, letter) stays a choice.
- **350** (rail job always listed since decision 387): no Checklist steps: the Checklist is per robot, and this calibration is the laptop's and the
  field's. Instead a Calibrate rail job (Field calibration stage), only while the switch is on.
- **351:** Settings is a new Help menu item (there was no Settings screen): the switch, and with it on
  the four field and calibration tolerances.

## 10. Decision 387 (12-24): always in Field calibration, the tape lines, and a tape measure

Stuart: "can we allow for field calibration (and all other tabs) to be selected when the robot isn't
connected, and for field calibration I want it to help me calibrate the ceiling camera and practice field
element locations and tape."

- **Every tab opens with no robot.** A stage used to reopen the tool used last, and for Field calibration
  that could be Batteries…, a window that asks something only a connected robot can answer. A stage now
  never opens on a window. Offline, Batteries… shows how each battery is doing and says there is nothing
  to pick.
- **Practice field** is a tool of Field calibration and its rail job is always listed (this replaces
  decision 350's "only while the switch is on"). Until it is set up, the page says what it does and has one button. Its
  Start page has the three jobs, how far each one is, and where to go on.
- **Tape lines** (step 5): `lines` in the season's file, from the game manual. With the camera: a printed
  floor target slid up against the tape's edge near both ends (beside the tape: the starting line runs along
  the bumps, so a sheet can't lie on it). The answer is how far to move each end.
- **With a tape measure:** elements (the floor under two of their AprilTags, from the wall and a guardrail),
  tape lines (the nearer edge, at both ends) and the floor marks' diagonals. No camera, no OpenCV. The same
  tolerances, the same save. Two numbers that can't both be right are refused, and an element whose tags are
  back to back says its turn isn't measured.
- The tape measure is taken as good to 1/4 in over a field's length: an assumption, not measured.

Code: `pfcam.py` (tape_element, line_check, on_line, check_pairs), `pfcam_api.py` (tape_plan, api_tape,
api_lines), `web/pfcam.js`; tests/test_practice_field_387.py.
