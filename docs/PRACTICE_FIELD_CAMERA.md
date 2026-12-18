# Practice field overhead camera: requirements (decision 329, draft 1)

Stuart 12-18: "putting a usb camera on the ceiling facing down on to the field, plugged into the laptop
running sloth tune, then placing a april tag on the top of the robot and using this top down view to
A set up the practice field as well as we can with the real field, and B track the practice robot on
the field and compare where it thinks it is vs where it is." These requirements come from his answers
to 28 questions the same day (numbers in brackets, e.g. [Q7], point at the answer each rests on).

The point: every check Sloth Tune has today measures the robot with the robot's own sensors (wheels,
gyro, its own camera). A camera on the ceiling is the first ruler that is not the robot.

## 0. Scope and the space

| | |
|---|---|
| Where | The team's own practice field only [Q12, Q27], used through the season. Nowhere else, so the whole feature is a switch that is off by default [Q21]. |
| Field | A half field plus about 10 ft [Q2] (about 37 x 27 ft), real floor tape, team-built elements [Q3], either alliance's colors [Q11]. |
| Light | Even and bright [Q4]. |
| Camera | One USB camera on a long cable [Q5] (an active, powered USB extension: passive USB stops at about 16 ft), into whichever laptop runs Sloth Tune [Q6]. More cameras may come later; nothing below may assume exactly one. |
| Order | A (field setup) before B (tracking) [Q26]. Calibration (section 1) comes before both. |
| Build now | Everything builds and tests before the camera is mounted, against recorded clips and synthetic frames, so mounting it is followed only by calibration [Q28]. |

### Camera requirements (for buying one; decision 330)
- Sees the whole ~37 x 27 ft area from the mounted height (measure the height first [Q1]). The width
  it needs is 2 x atan(18.5 ft / height): 114 deg at 12 ft, 103 deg at 15 ft, 86 deg at 20 ft.
- Fast enough for a moving robot [Q16]: 60 frames a second or more, a short exposure (a global shutter
  is best: a rolling shutter bends a fast robot's tag).
- Enough pixels that an 8 in robot tag is at least 20 px across at the far corner: 1080p is the floor.
- UVC (no driver to install), fixed focus, manual exposure.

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
**A2.** Exact readouts per element ("move 3 in toward the red wall, turn 2 deg"), from either:
- the game's own AprilTags on the team-built elements [Q8], measured by the robot's camera in Field
  calibration's survey, placed on the field by C2's frame; or
- an optional printed marker sheet set on top of an element while placing it (Sloth Tune prints it).
**A3.** The tag positions found go into the robot's field layout for this field [Q9], the same way the
field survey's do today, through the usual preview and save.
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

## Decisions for Stuart
- **329:** adopt these requirements as draft 1. Recommend yes.
- **330:** the camera, from the requirements above. Recommend: measure the ceiling height first; then
  a 1080p, 60 fps or faster, global-shutter UVC camera with the width the height calls for.
- **331 [Q27]:** read as "our practice field, through the competition season" (not a competition
  venue's practice field), from [Q12]. Recommend yes.
