"""The swerve troubleshooter: symptoms in a student's words, causes in order of likelihood.

Each symptom is a list of checks. Every check is a yes/no question where **yes means healthy**,
asked in the order a good mentor would ask them: cheapest and most likely first, nothing that
needs the robot moving until the motionless checks have passed. The first check that answers
"no" names the cause and the fix.

A check can carry automatic evidence the tool gathers itself:

* ``lint``    - config findings from :mod:`yagslcfg` (no robot needed)
* ``monitor`` - live telemetry rules from :mod:`monitor` (robot on, any mode)
* ``test``    - a test to run, judged by :mod:`advisor`
* ``net``     - the network check's findings (:mod:`station`): the Driver Station, this laptop's
  address, the firewall and the radios. Its ``netcheck`` action runs that check.

When evidence exists the tool pre-answers the question and shows why; the student confirms.
Where only eyes can tell - which way the top of a tire moves - the check says exactly what to
watch for.
"""

from __future__ import annotations

# Shorthand for the "where" of each check.
DISABLED = "DISABLED"   # robot on, disabled: safest, nothing can move
LAPTOP = "LAPTOP"       # at the Driver Station laptop: its settings, nothing on the robot
BLOCKS = "BLOCKS"       # wheels in the air
FIELD = "FIELD"         # on the floor, it moves


# A hand test the page runs beside a check (web/handtest.js): "wheel" (each wheel rolled), "steer"
# (each module turned), "both", or "straight" (every wheel set straight reads 0°).
HANDTESTS = ("wheel", "steer", "both", "straight")


def check(q, how, where, if_no, fix, action=None, auto=None, diagram=None, handtest=None):
    c = {"q": q, "how": how, "where": where, "if_no": if_no, "fix": fix}
    if handtest:
        c["handtest"] = handtest
    if action:
        c["action"] = action
    if auto:
        c["auto"] = auto
    if diagram:
        c["diagram"] = diagram
        if diagram.get("lights"):
            c["lights"] = diagram["lights"]   # Troubleshoot's Status lights (web/blinks.js), by device
    return c


# Where to look, on FIRST's drawing of the control system (web/frcmap.js: a view, parts to outline).
def _spot(part, label):
    return {"part": part, "state": "here", "label": label}


SEE_POWER = {"view": "power", "lights": ["REV PDH", "roboRIO"], "focus": [_spot("battery", "Battery: 12.5 V or more at rest"),
                                        _spot("breaker", "120 A main breaker: tight lugs"),
                                        _spot("pdh_battery", "Battery leads into the PDH: no wobble"),
                                        _spot("pdh_display", "The PDH shows the voltage")]}
SEE_CAN = {"view": "can", "wires": "can", "lights": ["SPARK MAX", "SPARK Flex", "REV PDH"], "focus": [_spot("rio_can", "One end: the roboRIO, 120 ohms inside"),
                                                    _spot("pdh_can", "CAN at the PDH"),
                                                    _spot("pdh_term", "The other end: TERM ON")]}
SEE_FAULT = {"view": "controllers", "lights": ["SPARK MAX", "SPARK Flex"], "focus": [_spot("sparkmax", "SPARK MAX: its light blinks on a fault"),
                                              _spot("sparkflex", "SPARK Flex: the same light")]}
SEE_RADIO = {"view": "radio", "lights": ["VH-109 radio"], "focus": [_spot("radio", "The radio: PWR and SYS lights"),
                                        _spot("radio_power", "Its power: tight")]}
SEE_RIO_LINK = {"view": "rio", "lights": ["roboRIO"], "focus": [_spot("rio_ethernet", "Ethernet to the radio's RIO port"),
                                         _spot("rio_leds", "Its power and status lights")]}
NETCHECK = {"type": "netcheck"}
SEE_FEED = {"view": "controllers", "lights": ["SPARK MAX", "SPARK Flex", "REV PDH"], "focus": [_spot("sparkmax", "Its V+ and V- leads"), _spot("sparkflex", "Its V+ and V- leads"),
                                             _spot("pdh", "Its PDH port and breaker (Wiring tab: which port)")]}


SYMPTOMS = [
    {
        "id": "pod_wrong_direction",
        "title": "A wheel points the wrong way",
        "looks_like": "While driving, one or more wheels point a different direction from the "
                      "others, sideways, or backwards.",
        "checks": [
            check("Were the absolute encoder offsets captured on this robot?",
                  "Guide, Set the wheel offsets. Copied, duplicated or round-number offsets are the "
                  "most common cause of a misaimed wheel.",
                  DISABLED,
                  "The offsets do not describe these modules.",
                  "Capture offsets: robot disabled, every wheel set straight ahead with a "
                  "straight-edge, every bevel gear facing the robot's LEFT. The tool writes the "
                  "numbers.",
                  {"type": "guide", "step": "offsets"},
                  {"lint": ["offsets_duplicate", "offsets_round"]}),
            check("With every wheel set straight by hand, does each module read close to 0° in the "
                  "Live view?",
                  "Disable the robot, square each wheel to the frame, look at the four pods.",
                  DISABLED,
                  "A module reading far from 0° (often 90° or 180°) has a wrong offset.",
                  "Recapture offsets for that module. A module near 180° with its drive motor "
                  "inverted is the same mistake in disguise - see 'One wheel drives backwards'.",
                  {"type": "guide", "step": "offsets"}, handtest="straight"),
            check("Turning a module counter-clockwise by hand (seen from above), does its angle "
                  "go UP?",
                  "Guide, Hand check: the tool records it with the motors in coast.",
                  DISABLED,
                  "The absolute encoder counts backwards for that module.",
                  "Flip absoluteEncoderInverted in that module's JSON. On MAXSwerve every module "
                  "should have the same value.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["abs_inversion_mixed"]}),
            check("In the hand check, did the steering motor's encoder move about the same number "
                  "of degrees as the absolute encoder?",
                  "The hand check reports 'motor degrees per module degree'; it should be 1.00.",
                  DISABLED,
                  "If it is near -1, the steering motor inversion is wrong. If it is a different "
                  "positive number, the steering gear ratio in the config is wrong.",
                  "MAXSwerve steering is 46.42:1 (angle gearRatio in physicalproperties.json). "
                  "Fix the ratio or the angle inversion, redeploy, repeat the hand check.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["angle_inversion_mixed"]}),
            check("Does the Steering test on blocks move the RIGHT module, and does it reach each target?",
                  "Tune drive train, Steering, pick FL only, run on blocks. Watch which physical module "
                  "turns.",
                  BLOCKS,
                  "Another module turned (CAN IDs swapped between module files), or it ran away "
                  "(motor and encoder disagree on direction), or it barely moved.",
                  "Swapped: swap the drive/angle IDs between the two module JSON files. Ran away: "
                  "revisit the inversion checks above. Barely moved: see 'A module won't steer'.",
                  {"type": "run", "test": "steer_step", "env": BLOCKS}),
            check("After a few minutes of driving, does the motor encoder still agree with the "
                  "absolute encoder within 2°?",
                  "Live view: each module shows both. Or run the Guide's Sensor health step after driving.",
                  DISABLED,
                  "The steering motor encoder has drifted from the truth since boot (a gear skip, "
                  "a bad boot read).",
                  "Turn on encoder auto-sync, or steer on the absolute encoder. See 'Lines up at "
                  "boot, worse later'.",
                  {"type": "troubleshoot", "symptom": "pod_drifts"},
                  {"monitor": ["motor_vs_absolute"], "lint": ["steer_feedback"]}),
        ],
    },
    {
        "id": "wheel_backwards",
        "title": "One wheel drives backwards or fights the others",
        "looks_like": "One wheel spins the opposite way to the rest, the robot scrubs or "
                      "shudders, or it pulls to one side.",
        "checks": [
            check("Do all four modules have the same drive inversion in their JSON files?",
                  "Config tab. Identical modules should be identical here.",
                  DISABLED,
                  "One module's drive was inverted to hide an offset that is 180° out.",
                  "Recapture that module's offset with its bevel gear facing LEFT like the others, "
                  "then set its drive inversion to match the rest.",
                  {"type": "guide", "step": "offsets"},
                  {"lint": ["drive_inversion_mixed"]}),
            check("On blocks, with all wheels pointed forward and driving slowly forward, does the "
                  "TOP of every tire roll toward the front of the robot?",
                  "Tune drive train, Drive speed, run it on blocks and watch the tops of the tires. That "
                  "is the direction the robot would go.",
                  BLOCKS,
                  "That wheel would push the robot backwards.",
                  "Look at its module in the Live view: if it shows about 180° while the others show "
                  "0°, its offset is 180° out (recapture it). If it shows 0° like the others, its "
                  "drive motor inversion is wrong: flip inverted.drive in that module's JSON.",
                  {"type": "run", "test": "drive_step", "env": BLOCKS}),
            check("Does the Live view show every wheel's measured speed with the same sign as its "
                  "setpoint?",
                  "Live view while driving slowly on blocks: speed arrows should point the same "
                  "way as the setpoint arrows.",
                  BLOCKS,
                  "The drive motor and its encoder disagree with the command.",
                  "Flip that module's drive inversion.",
                  None, {"monitor": ["drive_backwards"]}),
        ],
    },
    {
        "id": "robot_wrong_direction",
        "title": "The robot goes the wrong way",
        "looks_like": "Forward on the stick drives backwards, left goes right, or it turns the "
                      "opposite way to the stick.",
        "checks": [
            check("Have the wheel and offset checks passed ('A wheel points the wrong way', 'One "
                  "wheel drives backwards')?",
                  "Each module has to be right on its own before the chassis can be.",
                  BLOCKS,
                  "A module-level problem is showing up as a chassis-level one.",
                  "Work through those two first.",
                  {"type": "troubleshoot", "symptom": "wheel_backwards"}),
            check("Pushing the left stick FORWARD, does the robot drive away from you AND does the "
                  "Live view's pose x go UP?",
                  "On the floor, slowly, field-relative, robot facing away from the driver "
                  "station. Watch both the robot and the Pose readout.",
                  FIELD,
                  "Robot goes backwards with x going down: the code asks for -x - the stick is "
                  "not negated (an Xbox stick pushed forward reads -1). Robot goes forward but x "
                  "goes DOWN: every module is 180° out (or every drive motor inverted), so "
                  "odometry runs backwards even though teleop looks fine.",
                  "Stick: negate getLeftY() (and getLeftX(), getRightX()) where they enter the "
                  "drive command. All modules flipped: recapture all offsets with bevels LEFT and "
                  "make every drive inversion the same. Autos and heading control depend on this "
                  "being right.",
                  None),
            check("Pushing the right stick LEFT, does the robot turn counter-clockwise (seen from "
                  "above) AND does the heading go UP?",
                  "On the floor, slowly. Watch the heading in the Live view.",
                  FIELD,
                  "Turns the wrong way: the rotation stick needs negating. Turns right way but "
                  "heading goes down: the gyro is inverted.",
                  "Negate getRightX() in the drive command, or flip invertedIMU in "
                  "swervedrive.json. Run the spin test to confirm.",
                  {"type": "run", "test": "spin", "env": FIELD}),
        ],
    },
    {
        "id": "drives_sideways",
        "title": "Drives sideways when pushed forward",
        "looks_like": "Forward on the stick goes diagonally or sideways, or a spin in place sweeps "
                      "round in an arc: a corner is wired, numbered or placed where the code "
                      "thinks another one is.",
        "checks": [
            check("Rolling only the front-left wheel by hand, does only FL's Speed move in the Live "
                  "view? And the same for each corner?",
                  "Robot disabled, motors coasting. One wheel at a time, the others still: rolling "
                  "all four together, as the hand check does, can't show a swap.",
                  DISABLED,
                  "Another corner's number moved: that corner's drive SPARK has the CAN ID the "
                  "other module's file names (IDs swapped between two files).",
                  "Swap the drive IDs between the two module files, or set the SPARKs' IDs with the "
                  "REV Hardware Client to match their labels. Redeploy, roll the wheels again.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["can_duplicate"]}, handtest="wheel"),
            check("Turning only the front-left module by hand, does only FL's angle change? And the "
                  "same for each corner?",
                  "Robot disabled. The absolute encoder plugs into the steering SPARK's data port, "
                  "so it reports under that SPARK's CAN ID: a swapped steering ID moves another "
                  "corner's angle.",
                  DISABLED,
                  "That corner's steering SPARK (and the encoder on it) has the ID another "
                  "module's file names.",
                  "Swap the angle IDs between the two module files, or renumber the SPARKs in the "
                  "REV Hardware Client. Then capture the offsets again: they belong to the "
                  "encoders, and those just moved files.",
                  {"type": "guide", "step": "hand"}, handtest="steer"),
            check("Does every module file's location match its name (+front toward the robot's "
                  "front, +left toward its left)?",
                  "Config tab. Front-left is +front +left, front-right +front -left, back-left "
                  "-front +left, back-right -front -left.",
                  DISABLED,
                  "A corner's location has a sign swapped, so the robot's turning sends it the "
                  "wrong speed and direction.",
                  "Fix the signs in that module file's location.",
                  None, {"lint": ["location_sign"]}),
            check("Are the locations in inches, each about half the axle-to-axle distance?",
                  "YAGSL's module files take inches. Meters typed in (0.3 for 12 in) make a robot "
                  "an inch across, and every turn becomes a lurch.",
                  DISABLED,
                  "The locations are in the wrong units, or measured from the frame rail rather "
                  "than the wheel's axle.",
                  "Measure axle center to axle center front-to-back and side-to-side, halve each, "
                  "and write them in inches.",
                  None, {"lint": ["location_units"]}),
            check("Does the spin test turn the robot in place, without sliding off?",
                  "Tune drive train, Spin, on the floor.",
                  FIELD,
                  "Something above is still wrong, or a corner is weaker than the rest.",
                  "Work back up this list; then 'Won't drive straight'.",
                  {"type": "run", "test": "spin", "env": FIELD}),
        ],
    },
    {
        "id": "field_relative_wrong",
        "title": "Field-relative driving is off",
        "looks_like": "Forward is not away from the driver station, or it drifts further off as "
                      "the robot turns.",
        "checks": [
            check("Turning the robot counter-clockwise by hand, does the heading go UP?",
                  "Robot disabled, on the floor, push it round by hand, watch the heading.",
                  DISABLED,
                  "Goes DOWN: the gyro is inverted, so field-relative rotates the wrong way as the "
                  "robot turns. Doesn't change at all: the gyro isn't reporting, so 'forward' "
                  "turns with the robot and anything that holds a heading turns without stopping.",
                  "Down: flip invertedIMU in swervedrive.json. Not changing: check the gyro's "
                  "connection (Black team's navX: its SPI on the roboRIO's MXP port, and its lights) "
                  "and that swervedrive.json names the gyro it really is.",
                  None),
            check("Was the robot facing straight away from the driver station when the heading "
                  "was zeroed?",
                  "Field-relative uses the heading at boot (or at the reset button) as forward.",
                  DISABLED,
                  "Forward is wherever the robot faced when the heading was zeroed.",
                  "Face the robot away from the driver station and press the zero-gyro button "
                  "(Peashooter: Y).", None),
            check("Sitting still for a minute, does the heading stay within 0.5°?",
                  "The Guide's Sensor health step, or watch the heading in the Live view.",
                  DISABLED,
                  "The gyro is drifting.",
                  "Keep the robot completely still for the first few seconds after power-on while "
                  "the navX calibrates; check it is mounted solidly.",
                  {"type": "run", "test": "capture", "env": "ANY", "args": {"duration_s": 30}}),
            check("Does the spin test show gyro, wheels and command agreeing?",
                  "Tune drive train, Spin, on the floor.",
                  FIELD,
                  "Module locations in the config do not match the robot, or the gyro scale is "
                  "off.",
                  "Measure axle center to axle center and fix the module location values.",
                  {"type": "run", "test": "spin", "env": FIELD}),
        ],
    },
    {
        "id": "sim_ok_robot_wrong",
        "title": "Right in the simulator, wrong on the robot",
        "looks_like": "Every test passes in the simulator, but the real robot points, drives or "
                      "turns wrong.",
        "note": "The simulator runs ideal modules: it never reads a CAN ID, an inversion, an "
                "absolute encoder offset or how the gyro is mounted, so it can't catch any of them. "
                "These checks are the ones only the real robot answers.",
        "checks": [
            check("Does every SPARK the code creates answer, with no faults?",
                  "Live view, or the session's controllers step. A SPARK on the wrong ID, or two "
                  "on the same one, shows up here first.",
                  DISABLED,
                  "A SPARK is missing, duplicated or faulted on the CAN bus.",
                  "See 'A motor does nothing': its CAN ID in the REV Hardware Client, the CAN "
                  "wiring, its status light.",
                  {"type": "troubleshoot", "symptom": "motor_dead"},
                  {"monitor": ["faults"], "lint": ["can_duplicate"]}),
            check("Does each corner's hand check move only that corner's numbers?",
                  "Roll one wheel, turn one module: only its own row should change.",
                  DISABLED,
                  "CAN IDs are swapped between module files.",
                  "See 'Drives sideways when pushed forward'.",
                  {"type": "troubleshoot", "symptom": "drives_sideways"}, handtest="both"),
            check("Do the hand checks pass: wheels, steering and gyro all count the right way?",
                  "The Guide's hand checks, motors coasting.",
                  DISABLED,
                  "An inversion the simulator can't see.",
                  "Flip the setting the hand check names, for that module only.",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["drive_inversion_mixed", "abs_inversion_mixed", "angle_inversion_mixed"]}),
            check("Were the offsets captured on this robot?",
                  "Copied, duplicated or round-number offsets come from a template, not these "
                  "modules.",
                  DISABLED,
                  "The offsets describe some other set of modules.",
                  "Capture them: wheels straight against a straight-edge, bevel gears to the LEFT.",
                  {"type": "guide", "step": "offsets"},
                  {"lint": ["offsets_duplicate", "offsets_round"]}),
            check("On blocks, does the top of every tire roll toward the front when driving forward?",
                  "Tune drive train, Drive speed, on blocks.",
                  BLOCKS,
                  "A drive inversion is wrong on that module.",
                  "See 'One wheel drives backwards'.",
                  {"type": "run", "test": "drive_step", "env": BLOCKS}),
        ],
    },
    {
        "id": "pod_oscillates",
        "title": "A module shakes, buzzes or oscillates",
        "looks_like": "A wheel wobbles back and forth around its angle, or a drive motor buzzes "
                      "or whines while holding speed.",
        "checks": [
            check("Is the steering ramp near the 0.25 s our robots run?",
                  "Under 0.25 s our robots' steering jittered; over it the ramp adds lag, and lag "
                  "plus kP is how oscillation starts.",
                  DISABLED,
                  "The steering ramp is off the 0.25 s that steadied our robots.",
                  "Set the steering Ramp to 0.25 s live, run the Steering test, compare.",
                  {"type": "tune", "loop": "steer"},
                  {"lint": ["steer_ramp", "steer_ramp_low"]}),
            check("Turning the module counter-clockwise by hand, do its absolute encoder AND its "
                  "steering motor both count up?",
                  "The Guide's hand check, motors coasting. Worst on slow turns: the modules fight "
                  "or grind instead of settling.",
                  DISABLED,
                  "The steering motor and the absolute encoder disagree on direction, so the loop "
                  "pushes the wrong way: the module slams back and forth or runs away.",
                  "Flip inverted.angle or absoluteEncoderInverted, whichever the hand check names, "
                  "for that module. On MAXSwerve both are the same on every module (Black team: "
                  "absoluteEncoderInverted true, inverted.angle false).",
                  {"type": "guide", "step": "hand"},
                  {"lint": ["abs_inversion_mixed", "angle_inversion_mixed"]}),
            check("Does the Steering test show under 10% overshoot and no ringing?",
                  "Tune drive train, Steering, on blocks then on the floor.",
                  BLOCKS,
                  "Steering gains are too aggressive for this module.",
                  "Follow the tuner's advice: add kD (about kP x 5 on a SPARK), or lower kP.",
                  {"type": "run", "test": "steer_step", "env": BLOCKS},
                  {"monitor": ["steer_oscillation"]}),
            check("Is the drive kP gentle (under about 0.3) with kD at 0?",
                  "Config tab. Drive buzz is almost always too much drive kP or any drive kD.",
                  DISABLED,
                  "The measured speed is a little late and a little noisy; big gains turn every "
                  "flicker into a voltage kick.",
                  "Measure the feedforward, then tune drive kP down from there.",
                  {"type": "tune", "loop": "drive"},
                  {"lint": ["drive_p_hot"]}),
            check("With the robot disabled, does the module wiggle freely by less than a degree?",
                  "Grab the wheel and rock it. Free play here becomes oscillation under a stiff "
                  "loop.",
                  DISABLED,
                  "Backlash or something loose: set screw, pinion, bearing, module bolts.",
                  "Fix the mechanism; then retune, since the gains were fighting the slop.",
                  None),
            check("Is the absolute encoder quiet at rest (no read issues, under 0.3° noise)?",
                  "The Guide's Sensor health step.",
                  DISABLED,
                  "A noisy or flickering sensor feeds noise straight into the loop.",
                  "Reseat the encoder cable and check the magnet.",
                  {"type": "run", "test": "capture", "env": "ANY", "args": {"duration_s": 3}},
                  {"monitor": ["absolute_read_issue"]}),
        ],
    },
    {
        "id": "pod_slow",
        "title": "Steering is slow to line up",
        "looks_like": "Wheels take a visible moment to point where the stick says, the robot "
                      "skids on direction changes, or one module lags the others.",
        "checks": [
            check("Is the steering ramp rate no more than the 0.25 s our robots run?", "Config tab.", DISABLED,
                  "Every steering correction is slew-limited more than it needs.",
                  "Set it to 0.25 s. Lower lines up faster if the wheels stay steady: try it live.",
                  {"type": "tune", "loop": "steer"}, {"lint": ["steer_ramp"]}),
            check("Does the Steering test ON THE FLOOR meet the rise-time target?",
                  "Tune drive train, Steering, floor (the robot does not drive; wheels turn in place).",
                  FIELD,
                  "Steering kP is soft for carpet, or the current limit is the ceiling.",
                  "Follow the tuner: it says whether kP or the current limit is the lever.",
                  {"type": "run", "test": "steer_step", "env": FIELD},
                  {"lint": ["steer_p_soft"]}),
            check("Does the Steering test show both directions equally fast?",
                  "The tuner reports direction asymmetry.", BLOCKS,
                  "Gains are symmetric, so asymmetry is mechanical: rubbing, a tight bearing, a "
                  "wire dragging.",
                  "Turn the module by hand in coast, both ways, and compare with the others.",
                  {"type": "run", "test": "steer_step", "env": BLOCKS}),
        ],
        # Not a check: its yes would have to mean "a fault", so it is said up front instead.
        "note": "Only at a crawl? Below about 1% of top speed YAGSL deliberately holds each wheel's "
                "last angle so the wheels don't jitter around a stick at rest. That is intended, "
                "not a fault; if it bothers the drivers, the stick deadband is the place to look.",
    },
    {
        "id": "pod_not_moving",
        "title": "A module won't steer at all",
        "looks_like": "One wheel never changes direction, or drifts freely.",
        "checks": [
            check("Does the Driver Station or the Live view show no faults on that module?",
                  "Live view lists SPARK faults per module.",
                  DISABLED,
                  "A CAN, sensor or motor-type fault on that controller.",
                  "Check its CAN wiring and ID with the REV Hardware Client; a motor-type fault "
                  "means it is set to brushed or the wrong motor.",
                  None, {"monitor": ["faults"]}, diagram=SEE_FAULT),
            check("Turning it by hand, does its angle change in the Live view?",
                  "Robot disabled.", DISABLED,
                  "The absolute encoder is not reporting.",
                  "Reseat the encoder cable at the SPARK's data port.",
                  {"type": "guide", "step": "hand"}, {"monitor": ["absolute_read_issue"]}),
            check("Is the steering motor's breaker or PDH channel fine, and does the motor make a "
                  "sound when the Steering test runs?",
                  "Run the Steering test on blocks with only that module.", BLOCKS,
                  "No power to the motor, or the motor is not turning the gears.",
                  "Check the breaker/fuse and the pinion set screw.",
                  {"type": "run", "test": "steer_step", "env": BLOCKS}, diagram=SEE_FEED),
        ],
    },
    {
        "id": "wont_drive_straight",
        "title": "Won't drive straight, or spins out",
        "looks_like": "On a straight command the robot curves, crabs or turns; or it starts "
                      "spinning and will not stop, especially in auto.",
        "checks": [
            check("Does it spin out only when something controls heading (auto, heading lock)?",
                  "If it is fine in plain teleop but spins in auto: positive feedback on heading.",
                  FIELD,
                  "Heading control is pushing the wrong way: an inverted gyro, or every module "
                  "180° out (teleop looks fine, but commanded rotation goes the other way while "
                  "the gyro measures the truth).",
                  "Run 'The robot goes the wrong way' to find which, then the spin test to "
                  "confirm.",
                  {"type": "troubleshoot", "symptom": "robot_wrong_direction"}),
            check("Are the offsets right (wheels straight read 0° within a degree)?",
                  "A degree of offset is about 2 in of sideways drift per 10 ft.", DISABLED,
                  "An offset is out.", "Recapture offsets.", {"type": "guide", "step": "offsets"}),
            check("Does the Steering test on the floor show small-step error under 0.75°?",
                  "Carpet holds a soft steering loop a few degrees short.", FIELD,
                  "Wheels settle a little off their target angle.",
                  "Raise steering kP following the tuner.",
                  {"type": "run", "test": "steer_step", "env": FIELD}),
            check("Do all four modules hold the same speed in the Drive speed test (spread under 5%)?",
                  "One weak corner pulls the robot round.", FIELD,
                  "A corner is weaker or slower.",
                  "Measure the per-module feedforward (the Feedforward test); a big difference is mechanical.",
                  {"type": "run", "test": "drive_step", "env": FIELD}),
            check("Does the straight-line test hold heading within 1° with no correction?",
                  "Tune drive train, Straight; tape-measure where it stops if there are no AprilTags.",
                  FIELD,
                  "The drivetrain itself is not straight.",
                  "Work back up this list. Turn on heading correction only once the cause is "
                  "fixed - it hides problems rather than solving them.",
                  {"type": "run", "test": "straight", "env": FIELD}),
        ],
    },
    {
        "id": "skew_when_rotating",
        "title": "Drifts sideways when turning while driving",
        "looks_like": "Driving one way while spinning, the robot's path curves instead of going "
                      "straight.",
        "checks": [
            check("Is steering fast (Steering test rise under 120 ms)?",
                  "Slow steering lags the rotating wheel directions.", FIELD,
                  "Steering lag skews the path.", "Tune steering first.",
                  {"type": "run", "test": "steer_step", "env": FIELD}),
            check("Have you tried YAGSL's angular velocity compensation?",
                  "Live gains, Chassis/AngVelCoeff: drive straight while spinning, adjust in 0.02 "
                  "steps until the path straightens; expected range -0.15 to 0.15.",
                  FIELD,
                  "Some skew remains from the loop's delay even when everything is tuned.",
                  "Find the coefficient live, then Save.",
                  {"type": "tune", "loop": "chassis"}),
        ],
    },
    {
        "id": "robot_slow",
        "title": "The robot is slow",
        "looks_like": "Full stick does not reach the speed it should, or it feels sluggish.",
        "checks": [
            check("Is the max speed handed to YAGSL close to the module's real top speed?",
                  "Config tab.", DISABLED,
                  "The code's speed scaling does not match the hardware.",
                  "Fix the createSwerveDrive max speed.", None,
                  {"lint": ["max_speed_unreal", "max_speed_low"]}),
            check("Does the measured kV match the motor physics (within 15%)?",
                  "Run the Feedforward test on the floor; the report compares kV with the theoretical value.",
                  FIELD,
                  "The configured gear ratio or wheel size is not what is on the robot.",
                  "Count the pinion teeth (MAXSwerve: 12T = 5.50, 13T = 5.08, 14T = 4.71) and "
                  "measure the wheel.",
                  {"type": "run", "test": "drive_ff", "env": FIELD}),
            check("On blocks, does every module need about the same voltage to start turning?",
                  "The Feedforward test on blocks compares kS per module.", BLOCKS,
                  "One module is binding.",
                  "Spin it by hand against the others; fix the drag.",
                  {"type": "run", "test": "drive_ff", "env": BLOCKS}),
            check("Is the battery at 12.5 V or more at rest?", "Live view.", DISABLED,
                  "A tired battery.", "Swap it.", None, diagram=SEE_POWER),
        ],
    },
    {
        "id": "wheel_slip",
        "title": "Wheels spin when accelerating",
        "looks_like": "Wheels break loose on hard acceleration, and autos end short.",
        "checks": [
            check("Is the drive current limit at or below where the wheels really slip?",
                  "Guide: 'Find where the wheels slip' measures it with a bumper against a wall. "
                  "Until then the Config tab gives an estimate from the robot's weight.", FIELD,
                  "The motors can push harder than the carpet holds, so they spin the wheels.",
                  "Run the slip test and use the limit it recommends: 90% of the weakest corner.",
                  {"type": "run", "test": "slip", "env": FIELD},
                  {"lint": ["drive_current_over_traction"]}),
            check("Is the tread in good shape?", "Look at it.", DISABLED,
                  "Worn tread grips less and changes the wheel diameter.", "Replace it.", None),
        ],
    },
    {
        "id": "brownout",
        "title": "Stutters or browns out",
        "looks_like": "Motors cut out briefly, the robot stutters, or the Driver Station shows "
                      "brownouts.",
        "checks": [
            check("Is four times the drive current limit sensible for a 120 A main breaker?",
                  "Config tab.", DISABLED,
                  "Four drive motors at a high limit draw far more than the breaker sustains.",
                  "Lower the drive current limit.", None,
                  {"lint": ["drive_current_over_traction"]}),
            check("Is the battery healthy?", "Live view at rest: 12.5 V or more.", DISABLED,
                  "A tired battery sags under load.", "Swap it.", None, diagram=SEE_POWER),
            check("Are there no CAN faults in the Live view?", "Faults per module.", DISABLED,
                  "CAN errors look like stutters.", "Check CAN wiring and termination.", None,
                  {"monitor": ["faults"]}, diagram=SEE_CAN),
        ],
    },
    {
        "id": "auto_inaccurate",
        "title": "Autos end in the wrong place",
        "looks_like": "Paths run but finish off target, or drift through the path.",
        "checks": [
            check("Does PathPlanner's robot config match YAGSL's?", "Config tab.", DISABLED,
                  "PathPlanner is planning for a different robot.",
                  "Fix the listed values in the PathPlanner app.", None,
                  {"lint": ["pathplanner_mismatch", "pathplanner_defaults"]}),
            check("Does odometry go the right way (robot forward = pose x up)?",
                  "'The robot goes the wrong way', second check.", FIELD,
                  "Odometry runs backwards, so every path is mirrored.",
                  "See 'The robot goes the wrong way'.",
                  {"type": "troubleshoot", "symptom": "robot_wrong_direction"}),
            check("Does the straight-line test agree with a tape measure within 1%?",
                  "Straight test, then enter the tape distance.", FIELD,
                  "The wheel diameter in the config is not the real one.",
                  "Apply the measured wheel scale.", {"type": "run", "test": "straight", "env": FIELD}),
            check("Is the drive feedforward measured?", "The Feedforward test, on the floor.", FIELD,
                  "PathPlanner's velocity requests are reached late or not at all.",
                  "Measure and save the feedforward.", {"type": "run", "test": "drive_ff", "env": FIELD}),
            check("Is the drive current limit below the traction limit?", "Config tab.", DISABLED,
                  "Slipping wheels lose distance odometry never sees.",
                  "Lower the drive current limit.", None, {"lint": ["drive_current_over_traction"]}),
        ],
    },
    {
        "id": "auto_first_run",
        "title": "The first auto after a boot fails; the second works",
        "looks_like": "Right after the robot is turned on, the auto stalls, lurches or goes the wrong "
                      "way. Put the robot back and run it again, and it works every time after.",
        "checks": [
            check("Does the robot code build the auto at startup, not when auto starts?",
                  "Config tab, or look at autonomousInit: it should only schedule the auto.", LAPTOP,
                  "Building an auto in autonomousInit reads its files and, the first time after a boot, "
                  "loads every PathPlanner class, so the robot loop stalls just as auto begins.",
                  "Build the auto once in the Robot constructor (AutoBuilder.buildAuto or an auto "
                  "chooser) and only schedule it in autonomousInit. Redeploy.", None,
                  {"lint": ["auto_built_late"]}),
            check("Does the robot code run PathPlanner's warmup at startup?",
                  "Look for FollowPathCommand.warmupCommand() in the Robot constructor.", LAPTOP,
                  "PathPlanner's docs: the first path command after a boot runs much slower than later "
                  "ones, while every class it uses loads.",
                  "Add CommandScheduler.getInstance().schedule(FollowPathCommand.warmupCommand()); to the "
                  "Robot constructor (and PathfindingCommand.warmupCommand() if you pathfind). It never "
                  "drives the robot. Redeploy.", None,
                  {"lint": ["pathplanner_no_warmup"]}),
            check("Does every auto reset odometry to its start pose?",
                  "In PathPlanner, open the auto: Reset Odom is on.", LAPTOP,
                  "The auto starts from wherever odometry thinks the robot is. After a boot that is the "
                  "code's starting pose, not where the robot stands; pushing it back by hand moves "
                  "odometry with it, so the second run looks right.",
                  "Turn Reset Odom on for the auto, or set the pose from vision before auto starts.", None,
                  {"lint": ["auto_no_reset_odom"]}),
            check("Is the Driver Station log free of loop overruns as the first auto starts?",
                  "Driver Station log viewer: look for 'Loop time of 0.02s overrun' in the first second "
                  "of auto. Its timing list names the slow part.", DISABLED,
                  "Something else holds up the loop the first time: a log, a camera or a motor being "
                  "set up when auto starts.",
                  "Move that work to startup, so it is done before the match.", None),
            check("Was the robot kept still after it was turned on, until its gyro finished calibrating?",
                  "Both robots' navX calibrates its gyro as it powers up and must be held still while it "
                  "does: about 15 s on an original navX-MXP, about 1 s on a navX2 (Kauai Labs). Next "
                  "year's Canandgyro takes about 7 s (docs/GYRO_CANANDGYRO.md).", DISABLED,
                  "A gyro moved while it calibrates drifts more, so the heading wanders through the auto.",
                  "Turn the robot on where it sits and touch nothing for 15 seconds. Then check its drift: "
                  "Calibrate tab, 4. Gyro.", None),
        ],
    },
    {
        "id": "twitchy",
        "title": "Driving is twitchy, hard to control slowly",
        "looks_like": "Small stick movements give big speed changes; hard to line up precisely.",
        "checks": [
            check("Is the max speed handed to YAGSL realistic?", "Config tab.", DISABLED,
                  "The stick is scaled to a speed the robot cannot reach, so it saturates early.",
                  "Fix createSwerveDrive's max speed.", None, {"lint": ["max_speed_unreal"]}),
            check("Are stick inputs shaped (deadband plus squaring or cubing)?",
                  "Look at the drive command: applyDeadband, and squaring keeps the sign.",
                  DISABLED,
                  "A linear stick gives coarse control at low speed.",
                  "Square the stick magnitude (keeping its sign) after the deadband; YAGSL's "
                  "SwerveInputStream can do this for you.", None),
            check("Is the drive kP gentle?", "Config tab.", DISABLED,
                  "An aggressive velocity loop makes every stick change a lurch.",
                  "Tune drive following the tuner.", {"type": "tune", "loop": "drive"},
                  {"lint": ["drive_p_hot"]}),
        ],
    },
    {
        "id": "pod_jitter",
        "title": "Modules twitch while the robot sits still",
        "looks_like": "Enabled with the sticks centered, wheels twitch or buzz.",
        "checks": [
            check("With sticks centered, do the setpoints in the Live view stay still?",
                  "Stick drift below the deadband should command nothing.", BLOCKS,
                  "The sticks are drifting through the deadband.",
                  "Raise the deadband (0.08-0.1) or replace the joystick.", None),
            check("Is the absolute encoder quiet at rest?", "The Guide's Sensor health step.", DISABLED,
                  "Sensor noise is driving the loop.", "Reseat cable, check magnet.",
                  {"type": "run", "test": "capture", "env": "ANY", "args": {"duration_s": 3}},
                  {"monitor": ["absolute_read_issue"]}),
            check("Is steering kD modest (not more than about kP x 10)?", "Config tab.", DISABLED,
                  "Too much kD amplifies encoder noise into motion.",
                  "Halve steering kD and rerun the Steering test.", {"type": "tune", "loop": "steer"}),
        ],
    },
    {
        "id": "gear_ratio",
        "title": "A module seems geared differently",
        "looks_like": "One corner scrubs or fights the others, the robot crabs, a module's angle "
                      "drifts away on every move, or the tool says a ratio looks wrong.",
        "checks": [
            check("In the hand check, did every module's steering motor move 1.00 times as far "
                  "as the module (within 3%)?",
                  "Guide, Hand check, Record steering. The motor encoder is converted with the "
                  "configured steering ratio and the absolute encoder sits on the module itself, "
                  "so their ratio is the real ratio over the configured one.",
                  DISABLED,
                  "The steering ratio in physicalproperties.json is not the module's real ratio, or "
                  "one module has a different gearbox.",
                  "MAXSwerve steering is 46.42:1. If every module is off by the same factor, fix the "
                  "config; if one module is, inspect that module.",
                  {"type": "guide", "step": "hand"}),
            check("Driving straight on the floor, do all four modules report the same distance "
                  "(within 3%)?",
                  "Live view while driving straight for 10 ft or so, or the module comparison in "
                  "a Feedforward or Spin run on the floor. On blocks this cannot be seen: the motor encoder "
                  "cannot see the gearbox, only the floor couples the wheels.",
                  FIELD,
                  "A module reporting more or less distance than the others has a different "
                  "reduction. On MAXSwerve the ratio is 3 x spur / pinion: 12T pinion 5.50, 13T "
                  "5.08, 14T 4.71.",
                  "Count that module's pinion and spur teeth. Fix the part, or give every module "
                  "the same gearing; YAGSL uses one drive ratio for all four.",
                  {"type": "run", "test": "drive_ff", "env": FIELD},
                  {"monitor": ["drive_ratio_mismatch"]}),
            check("Does the straight-line test agree with a tape measure within 3%?",
                  "Straight line, then enter the tape distance in Runs.",
                  FIELD,
                  "Every module is geared differently from the config (more than 4% off matches a "
                  "pinion step), or the wheel size is wrong (1-3% is tread wear).",
                  "The report names the likely gearing. Count a pinion before changing the wheel "
                  "diameter.",
                  {"type": "run", "test": "straight", "env": FIELD}),
        ],
    },
    {
        "id": "motor_hot",
        "title": "A motor gets hot, goes weak or cuts out",
        "looks_like": "A wheel or mechanism loses power partway through a match or a practice, "
                      "the Driver Station shows a [motors] warning, or the Motors panel shows "
                      "WARN, DERATE or SHUTOFF.",
        "checks": [
            check("Is every motor's current limit within the team policy: NEO 550 20 A, NEO V1.1 "
                  "60 A, NEO 2.0 80 A, NEO Vortex 80 A?",
                  "Config tab, and the startup report at the top of the Motors panel: the robot "
                  "lowers any limit over the policy at boot and says which.",
                  DISABLED,
                  "A limit over the policy lets a motor make heat faster than it can shed it. In "
                  "REV's tests a NEO 550 at 40 A burnt out in about 27 s.",
                  "Set the limit in the code (or physicalproperties.json for swerve) to the policy. "
                  "Tell slothtune.json what each NEO really is: a NEO 1.1 and a NEO 2.0 look "
                  "identical to the robot.",
                  {"type": "config", "file": "modules/physicalproperties.json"},
                  {"lint": ["drive_current_over_policy", "steer_current_over_policy"]}),
            check("Robot disabled and in coast, does the mechanism turn freely by hand?",
                  "Binding, a rubbing belt, a bent shaft or a tight bearing makes a motor work all "
                  "the time. On swerve, the tool compares each motor with the same motor on the "
                  "other modules.",
                  DISABLED,
                  "Drag: the motor is working against friction, not the job.",
                  "Find and free the binding. A swerve motor much hotter than its three siblings "
                  "is the giveaway.",
                  None,
                  {"monitor": ["motor_hotter_than_siblings"]}),
            check("Is the motor free of jams and hard stops (stall time stays at 0 in the Motors "
                  "panel)?",
                  "Motors panel, Stall column, while the mechanism is used.",
                  BLOCKS,
                  "A motor pushing into a hard stop draws its full limit and does nothing; the "
                  "stall timer derates it and then cuts it.",
                  "Add a soft limit or a limit switch, hold with less current, or end the command "
                  "at the target instead of pushing on.",
                  None,
                  {"monitor": ["motor_hot"]}),
            check("Does it stay cool through a full, hard practice match?",
                  "Watch the heat estimate across a practice match. A NEO 550 has very little "
                  "metal to soak up heat; its windings heat in seconds and its sensor lags by tens "
                  "of seconds, which is why the guard trusts its heat estimate first.",
                  FIELD,
                  "The motor is too small or geared too fast for the job.",
                  "Gear it down, add a fan (a NEO 550 benefits most), share the load between two "
                  "motors, or move up a motor size. The thermal override is for the last seconds of "
                  "a match only: it never lifts a stall cut."),
        ],
    },
    {
        "id": "motor_dead",
        "title": "A motor does nothing, or runs weak or rough",
        "looks_like": "A motor that should run does not, buzzes, cogs, or is clearly weaker than "
                      "its twin; or the Motors panel shows a flag next to it.",
        "checks": [
            check("Is its controller free of faults?",
                  "Motors tab, the Why column; the SPARK's LED blinks orange or red on a fault.",
                  DISABLED,
                  "The fault names the problem: 'sensor' is the encoder or hall cable, 'gate "
                  "driver' is a shorted phase or a burnt motor.",
                  "Reseat the encoder cable and check the power leads. A gate driver fault that "
                  "comes back after clearing means replacing the motor or the controller.",
                  None,
                  {"monitor": ["motor_failing"]}, diagram=SEE_FAULT),
            check("When it is told to run, does current flow?",
                  "Motors tab, the Current column. Output with no current and no motion is flagged "
                  "automatically after half a second.",
                  BLOCKS,
                  "Output without current: an unplugged power lead, a broken phase wire, or a "
                  "burnt winding.",
                  "Check all three motor phase leads and the power connector. A burnt motor often "
                  "turns lumpy by hand and smells of varnish.",
                  None,
                  {"monitor": ["motor_failing"]}, diagram=SEE_FEED),
            check("Unplugged, does the motor turn smoothly by hand, with no grinding or cogging?",
                  "Disconnect the phase leads first: a shorted winding makes a motor feel lumpy "
                  "even unpowered.",
                  DISABLED,
                  "Damaged bearings or windings.",
                  "Replace the motor."),
            check("For a drive motor: does the Feedforward test measure the same kV as on the other modules "
                  "and in its own earlier runs?",
                  "Run the Feedforward test on blocks; the report compares each module's kV and kS with the "
                  "others and with earlier saved runs.",
                  BLOCKS,
                  "kV falling over weeks means magnets weakened by heat; kS rising means growing "
                  "drag in the bearings or gearbox.",
                  "Replace the motor, or clean and re-shim the module, before it fails in a match.",
                  {"type": "run", "test": "drive_ff", "env": BLOCKS}),
        ],
    },
    # The robot's mechanism checks (ModuleWatch) point here: each compares a SPARK's setpoint
    # with its own encoder, and Robot Health and the Live tab name the mechanism.
    {
        "id": "mechanism_off",
        "title": "An arm, elevator or shooter doesn't get where it's told",
        "looks_like": "An arm or elevator stops short of its target, a shooter never gets up to speed, or a "
                      "mechanism ends up past its limits; Robot Health or the Live tab names it.",
        "checks": [
            # Each flag sits on the question it answers: Troubleshoot marks that one "no" while it shows.
            check("Is it homed this boot, or does it read an absolute encoder? (A shooter or roller: yes.)",
                  "A relative encoder starts at wherever the mechanism was at power-on. The Systems tab offers "
                  "Home it until its limits line up this boot.",
                  DISABLED,
                  "It started somewhere else (a battery swap with the arm resting up), so its targets and "
                  "limits sit in the wrong place.",
                  "Home it from the Systems tab, start the robot with it resting at its home, or read an "
                  "absolute encoder (a REV Through Bore)."),
            check("Robot disabled and in coast, does it move freely by hand through all its travel?",
                  "Feel for a tight spot: a rubbing belt, a bent shaft, a cable caught in it.",
                  DISABLED,
                  "Something blocks or drags it: the motor works against that, not the job.",
                  "Free the binding, then try it again."),
            check("Does its belt or chain stay tight, with its pulleys and sprockets fast on their shafts?",
                  "Mark a pulley and its shaft with a paint pen: after a few moves the marks still line up. "
                  "Past its limits once homed means it lost its place.",
                  DISABLED,
                  "A belt or chain that skips, or a pulley slipping on its shaft, loses the mechanism's place: "
                  "it then stops off its target, or runs past the limits it was given.",
                  "Tension the belt or chain and tighten the set screws or clamping hubs. Then home it, or set "
                  "its limits by hand again (Systems tab).",
                  None,
                  {"monitor": ["system_past_limit"]}),
            check("On a charged battery, does a shooter or roller reach its speed? (An arm or elevator: yes.)",
                  "Systems tab: its speed against its goal, with the battery at 12.5 V or more at rest.",
                  BLOCKS,
                  "More speed than the motor can give, or a weak battery: its loop runs out of volts.",
                  "Ask for a speed it reaches with volts to spare, or gear it for less speed. Check the battery "
                  "(Batteries).",
                  None,
                  {"monitor": ["system_below_speed"]}),
            check("Do its gains hold it there: a kG for an arm or elevator, a kV for a shooter?",
                  "Systems tab, Test it: a step shows how far short it settles and how long it takes.",
                  BLOCKS,
                  "With kP alone an arm or elevator settles short, where gravity balances the push, and a "
                  "shooter runs under its speed.",
                  "Run the Systems tab's tests (or Auto-tune) and save the gains they find: kG for an arm "
                  "or elevator, kV for a shooter.",
                  None,
                  {"monitor": ["system_off_target"]}),
        ],
    },
    {
        "id": "pod_drifts",
        "title": "Lines up at boot, gets worse during a match",
        "looks_like": "Wheels are straight after a restart but slowly stop lining up as the "
                      "robot drives.",
        "checks": [
            check("Does the steering motor encoder stay within 2° of the absolute encoder while "
                  "driving?",
                  "Live view: each module shows both.", FIELD,
                  "The loop runs on the motor encoder, which has drifted from the truth.",
                  "Turn on encoderAutoSync in slothtune.json (resyncs whenever the modules are "
                  "still), or steer on the absolute encoder (factor 360 + steerFeedback "
                  "absolute). Try on blocks first.",
                  {"type": "config", "file": "slothtune.json",
                   "path": ["encoderAutoSync", "enabled"], "value": True},
                  {"monitor": ["motor_vs_absolute"], "lint": ["steer_feedback"]}),
            check("Is the steering pinion tight and the belt/gears intact?",
                  "A slipping pinion is exactly this symptom.", DISABLED,
                  "The motor turns without the module following.",
                  "Tighten or replace the set screw / pinion.", None),
        ],
    },
    {
        "id": "wrong_after_restart",
        "title": "Wrong after a restart or a battery change",
        "looks_like": "A wheel, or the heading, is wrong straight after the robot boots, and "
                      "another restart fixes it; or it went wrong after a battery swap or repair.",
        "note": "The Through Bore absolute encoder keeps its position with the power off, so it "
                "never needs zeroing again after a restart. What is set once at boot is the "
                "steering motor's own encoder (copied from the absolute encoder) and the gyro's "
                "zero: those are where a bad boot shows.",
        "checks": [
            check("Is the steering resynced from the absolute encoder after boot?",
                  "Config tab: encoderAutoSync in slothtune.json, or steering on the absolute "
                  "encoder. Without either, YAGSL copies the absolute encoder into the NEO 550's "
                  "encoder once at boot and never looks again.",
                  DISABLED,
                  "One bad read at boot leaves that module pointing wrong until the next restart.",
                  "Turn on encoderAutoSync (resyncs whenever the modules are still), or steer on "
                  "the absolute encoder. Try it on blocks first.",
                  {"type": "config", "file": "slothtune.json",
                   "path": ["encoderAutoSync", "enabled"], "value": True},
                  {"lint": ["steer_feedback"]}),
            check("Is every absolute encoder reporting cleanly, its cable seated at the SPARK's "
                  "data port?",
                  "The Guide's Sensor health step. A loose cable reads fine some boots and not "
                  "others.",
                  DISABLED,
                  "An absolute encoder drops out or reads garbage.",
                  "Reseat the cable at both ends; replace it if it is pinched or worn.",
                  {"type": "run", "test": "capture", "env": "ANY", "args": {"duration_s": 3}},
                  {"monitor": ["absolute_read_issue"]}),
            check("Was the robot completely still for the first few seconds after power-on, facing "
                  "away from the driver station?",
                  "The navX calibrates while the robot sits still at boot, and the heading starts "
                  "from wherever it faced.",
                  DISABLED,
                  "The gyro calibrated while moving, or zeroed facing the wrong way.",
                  "Power on with the robot still; face it away from the driver station and press "
                  "the zero-gyro button.",
                  {"type": "troubleshoot", "symptom": "field_relative_wrong"}),
            check("Has nobody taken a module apart, or swapped a steering motor or encoder, since "
                  "the offsets were captured?",
                  "A module put back together can be any number of degrees out, often 180.",
                  DISABLED,
                  "The offset no longer describes that module.",
                  "Capture that module's offset again, bevel gear to the LEFT.",
                  {"type": "guide", "step": "offsets"}),
        ],
    },
    {
        "id": "no_comms",
        "title": "The Driver Station shows no communications",
        "looks_like": "The Driver Station's Communications light stays red: it can't reach the robot at all.",
        "checks": [
            check("Is the Driver Station the same year as the robot code?",
                  "Its Diagnostics tab shows its version: 26.x for 2026.", LAPTOP,
                  "A Driver Station from another year can't run this robot.",
                  "Install that year's FRC Game Tools, then its latest update.", NETCHECK, {"net": ["ds-version"]}),
            check("Is the Driver Station set to this robot's team number?",
                  "Setup tab (the gear): Team Number. Test robots have their own (17451, 17452).", LAPTOP,
                  "It looks for the robot at another team's address (10.TE.AM.2).",
                  "Set Team Number to this robot's.", NETCHECK, {"net": ["ds-team"]}),
            check("Is this laptop on the robot's network?",
                  "A cable into the radio's DS port, or Wi-Fi on the team's access point.", LAPTOP,
                  "Nothing reaches the robot from another network.",
                  "Join the robot's network: the radio's DS port, or the team's Wi-Fi.", NETCHECK,
                  {"net": ["robot-adapter", "wifi-other-team"]}),
            check("Does the laptop have a good address for this team?",
                  "Automatic (DHCP) from the radio, or 10.TE.AM.5 with mask 255.0.0.0.", LAPTOP,
                  "A leftover address (another team's, an old event's, 192.168.69.2 from setting up a radio) or "
                  "none at all (169.254.x) can't reach the robot.",
                  "Set the adapter to automatic: Settings, Network, the adapter, IP assignment: Automatic (DHCP).",
                  NETCHECK, {"net": ["ip-config", "ip-none", "ip-setup", "ip-other-team", "ip-factory"]}),
            check("Is the robot radio on and linked: PWR solid, SYS solid?",
                  "SYS blinking once a second: it can't reach the access point (10.TE.AM.4). SYS off with PWR on: "
                  "still booting, about a minute.", DISABLED,
                  "The robot radio isn't linked. After an event it usually still has the kiosk's settings; "
                  "otherwise its team number, suffix or key differs from the access point's.",
                  "Set it again: Ethernet into its DS port, http://radio.local/, Robot Radio Mode, and the team "
                  "number, suffix and keys the access point has.", NETCHECK, {"net": ["radio-link"]}, diagram=SEE_RADIO),
            check("Is the radio set up for this team, with current firmware?",
                  "The address a radio hands out tells its team (10.TE.AM.x); its page shows its firmware.", DISABLED,
                  "A radio on its factory setting (team 1), set for another team, or on old firmware won't "
                  "connect as it should.",
                  "Configure it for your team at http://radio.local/ (Robot Radio Mode on the robot, Access Point "
                  "Mode on the one at home), with firmware 1.3.0 or newer.", NETCHECK,
                  {"net": ["ip-other-team", "ip-factory", "radio-firmware"]}),
            check("Does the robot (10.TE.AM.2) answer?",
                  "The roboRIO takes about 30 seconds to boot.", DISABLED,
                  "The radio is up but the roboRIO isn't reachable: still booting, or the Ethernet cable between "
                  "the radio's RIO port and the roboRIO is loose.",
                  "Give it time to boot; reseat that cable at both ends.", NETCHECK, {"net": ["robot-ping"]},
                  diagram=SEE_RIO_LINK),
            check("Does the firewall let the Driver Station in?",
                  "Windows Firewall needs a rule allowing it on the robot's kind of network; an antivirus firewall "
                  "can block it too.", LAPTOP,
                  "The robot's replies are blocked.",
                  "Windows Security, Firewall, Allow an app through firewall: tick Driver Station for Private and "
                  "Public. Allow it in any antivirus firewall too.", NETCHECK, {"net": ["fw-ds", "fw-other"]}),
        ],
    },
    {
        "id": "no_robot_code",
        "title": "Communications, but no robot code",
        "looks_like": "Communications is green but Robot Code stays red.",
        "checks": [
            check("Is the robot code deployed and running?",
                  "When it runs, its NetworkTables port (5810) answers; a crash at startup shows in the robot's "
                  "messages here and in the console (RioLog).", DISABLED,
                  "There's no code on the roboRIO, or it crashed at startup.",
                  "Deploy again (./gradlew deploy) and read the console for the error.", NETCHECK, {"net": ["nt4"]}),
            check("Is the roboRIO's image the same year as the code?",
                  "Once connected, Check the networks reads the image from the robot.", DISABLED,
                  "Code for one year doesn't run on another year's image.",
                  "Image the roboRIO with the roboRIO Imaging Tool from that year's FRC Game Tools.", NETCHECK,
                  {"net": ["robot-image"]}),
            check("Is the Driver Station the same year as the robot code?",
                  "Its Diagnostics tab shows its version: 26.x for 2026.", LAPTOP,
                  "A Driver Station from another year can't run this robot.",
                  "Install that year's FRC Game Tools, then its latest update.", NETCHECK, {"net": ["ds-version"]}),
            check("Does the firewall let the Driver Station in?",
                  "Sloth Tune connecting fine while the Driver Station shows no code points here.", LAPTOP,
                  "The robot's status replies to the Driver Station are blocked.",
                  "Windows Security, Firewall, Allow an app through firewall: tick Driver Station for Private and "
                  "Public.", NETCHECK, {"net": ["fw-ds", "fw-other"]}),
        ],
    },
    {
        "id": "comms_drops",
        "title": "The robot keeps losing communication",
        "looks_like": "Communications goes red for a moment, the robot stops, then it comes back.",
        "checks": [
            check("Are the radio's power and Ethernet connections tight?",
                  "Wiggle each one with the robot on and watch the radio's lights. The Driver Station's log "
                  "(Check the networks reads it) shows each drop.", DISABLED,
                  "A loose connection drops the link whenever the robot is bumped.",
                  "Reseat and secure them, with strain relief on the cables.", NETCHECK, {"net": ["dslog-drops"]},
                  diagram=SEE_RADIO),
            check("Does the battery stay healthy under load?",
                  "The Live view shows its voltage; the Driver Station's log records each brownout.", FIELD,
                  "A sagging battery browns the robot out.",
                  "Charge or swap it.", NETCHECK, {"net": ["dslog-brownout"]}),
            check("At home, is the laptop on a cable to the access point, not 2.4 GHz Wi-Fi?",
                  "2.4 GHz is for checking things; it is slow in a busy building. The Driver Station's log shows "
                  "packet loss and trip time.", LAPTOP,
                  "Busy 2.4 GHz Wi-Fi drops packets.",
                  "Plug the laptop into the access point radio's network by Ethernet.", NETCHECK,
                  {"net": ["dslog-loss", "dslog-trip"]}),
            check("Is Windows kept from pausing the network adapter?",
                  "Device Manager, the adapter, Power Management: 'Allow the computer to turn off this device' "
                  "unticked; the laptop plugged in.", LAPTOP,
                  "Windows pauses the adapter to save power, and the link drops.",
                  "Untick that box, and use the Best performance power mode while driving.", None),
            check("Is the radio's firmware current?",
                  "Its page shows the version; Check the networks reads it.", DISABLED,
                  "Older firmware has known link problems; events require 1.3.0 or newer.",
                  "Update it from Vivid-Hosting's releases on its page (about 3 minutes; don't cut its power).",
                  NETCHECK, {"net": ["radio-firmware"]}),
        ],
    },
    {
        "id": "after_event",
        "title": "Back from an event, it won't connect at home",
        "looks_like": "It worked at the competition; at the shop the Driver Station can't reach it.",
        "checks": [
            check("Has the robot radio linked to the access point (SYS solid)?",
                  "SYS blinking once a second means it can't reach the access point (10.TE.AM.4).", DISABLED,
                  "The event's kiosk set the robot radio for the event's network, so it can't link to your access "
                  "point.",
                  "Ethernet into the robot radio's DS port, http://radio.local/ (or 192.168.69.1 with the laptop at "
                  "192.168.69.2): Robot Radio Mode, your team number, and the suffix and keys your access point "
                  "uses. Configure.", NETCHECK, {"net": ["radio-link"]}, diagram=SEE_RADIO),
            check("Is the access point radio on its wall adapter, not a battery?",
                  "All its lights blinking fast means it found battery power: its Wi-Fi stays off.", DISABLED,
                  "An access point radio refuses to run its Wi-Fi on a battery.",
                  "Power it from its wall adapter (PoE), then power cycle it.", None),
            check("Is the laptop back on automatic (DHCP), or 10.TE.AM.5?",
                  "Addresses set by hand at the event can stay behind.", LAPTOP,
                  "A leftover address can't reach the robot at home.",
                  "Set the adapter to automatic: Settings, Network, the adapter, IP assignment: Automatic (DHCP).",
                  NETCHECK, {"net": ["ip-config", "ip-setup", "ip-other-team"]}),
            check("Is the Driver Station still set to this robot's team number?",
                  "Setup tab (the gear): Team Number.", LAPTOP,
                  "It looks for another team's robot.",
                  "Set Team Number to this robot's.", NETCHECK, {"net": ["ds-team"]}),
            check("Is the radio's firmware what the event left it on, and current?",
                  "Events update radios; a radio that skipped the kiosk may be older.", DISABLED,
                  "Older firmware than the access point's can fail to link.",
                  "Update both radios to the same current firmware (1.3.0 or newer).", NETCHECK,
                  {"net": ["radio-firmware"]}),
        ],
    },
]


BY_ID = {s["id"]: s for s in SYMPTOMS}


# Troubleshoot finds a problem two ways: by the kind of problem it is, and by the device or system it
# involves. A problem sits in every group it belongs to (a motor that cuts out is a power problem and
# a drive, steering or mechanism one), so whichever way a student looks, it is there.
ISSUES = [            # (key, name, a short name for a card)
    ("connect", "Won't connect, or keeps dropping", "Connection"),
    ("direction", "Goes or points the wrong way", "Wrong way"),
    ("shaky", "Shakes, twitches or oscillates", "Shaky"),
    ("weak", "Slow, weak, or won't move", "Slow or weak"),
    ("power", "Cuts out, browns out or gets hot", "Power or heat"),
    ("accuracy", "Drifts, slips or ends up off", "Drift or accuracy"),
]
DEVICES = [
    ("network", "Radio, network and Driver Station", "Network"),
    ("controller", "roboRIO or SystemCore, and its code", "roboRIO and code"),
    ("power", "Battery, PDH and breakers", "Power"),
    ("can", "CAN bus and wiring", "CAN and wiring"),
    ("drive", "Drive motors and wheels", "Drive"),
    ("steer", "Steering and its absolute encoders", "Steering"),
    ("gyro", "Gyro", "Gyro"),
    ("joysticks", "Joysticks and how driving feels", "Joysticks"),
    ("autos", "Autos, PathPlanner and odometry", "Autos"),
    ("mechanisms", "Mechanisms: arms, elevators, shooters", "Mechanisms"),
    ("settings", "Code settings: gains, limits, YAGSL", "Settings"),
]
# Each problem's groups: (kinds of problem, devices or systems).
GROUPS = {
    "pod_wrong_direction": (["direction"], ["steer"]),
    "wheel_backwards": (["direction"], ["drive", "settings"]),
    "robot_wrong_direction": (["direction"], ["joysticks", "settings"]),
    "field_relative_wrong": (["direction", "accuracy"], ["gyro"]),
    "pod_oscillates": (["shaky"], ["steer", "settings"]),
    "pod_slow": (["weak"], ["steer", "settings"]),
    "pod_not_moving": (["weak"], ["steer", "power", "can"]),
    "wont_drive_straight": (["accuracy"], ["steer", "drive", "gyro"]),
    "skew_when_rotating": (["accuracy"], ["steer", "settings"]),
    "robot_slow": (["weak"], ["drive", "settings", "power"]),
    "wheel_slip": (["accuracy"], ["drive", "settings", "autos"]),
    "brownout": (["power"], ["power", "can", "drive"]),
    "auto_inaccurate": (["accuracy"], ["autos", "drive", "settings"]),
    "auto_first_run": (["accuracy"], ["autos", "controller"]),
    "twitchy": (["shaky"], ["joysticks", "settings"]),
    "pod_jitter": (["shaky"], ["steer", "joysticks"]),
    "gear_ratio": (["accuracy"], ["drive", "steer", "settings"]),
    "motor_hot": (["power"], ["drive", "steer", "mechanisms", "settings"]),
    "motor_dead": (["weak", "power"], ["drive", "steer", "mechanisms", "can", "power"]),
    "pod_drifts": (["accuracy"], ["steer"]),
    "no_comms": (["connect"], ["network", "controller"]),
    "no_robot_code": (["connect"], ["controller"]),
    "comms_drops": (["connect", "power"], ["network", "power"]),
    "after_event": (["connect"], ["network"]),
    "mechanism_off": (["weak", "accuracy"], ["mechanisms", "settings"]),
    "drives_sideways": (["direction", "accuracy"], ["can", "drive", "steer", "settings"]),
    "sim_ok_robot_wrong": (["direction"], ["can", "steer", "drive", "gyro", "settings"]),
    "wrong_after_restart": (["direction", "accuracy"], ["steer", "gyro"]),
}


# ------------------------------------------------------------------- which cause, before which symptom
# Every swerve fault that makes the robot go, point or turn wrong comes down to one of four causes.
# Naming the cause first narrows the search before anyone touches the robot. Adapted for YAGSL on
# REV hardware (SPARK MAX and SPARK Flex, NEO, NEO 550 and Vortex, a Through Bore absolute encoder
# on each steering SPARK's data port) from Industrial Monitor Direct's swerve troubleshooting guide.
CAUSES = [            # (key, name, what it is, where it lives)
    ("ids", "A CAN ID in the wrong module file",
     "A SPARK answers on an ID that the code gives to another corner. Each MAXSwerve corner has two: "
     "its drive SPARK and its steering SPARK. Its absolute encoder has none of its own: it reports "
     "through the steering SPARK, so it moves with that ID.",
     "drive.id and angle.id in each module file; each SPARK's ID in the REV Hardware Client"),
    ("location", "A corner in the wrong place",
     "The module file says the corner is somewhere it isn't: a swapped sign, or the wrong units "
     "(YAGSL takes inches).",
     "location.front and location.left in each module file"),
    ("inversion", "Something counting the wrong way",
     "A motor, an encoder or the gyro counts opposite to what the code expects.",
     "inverted.drive, inverted.angle and absoluteEncoderInverted in each module file; invertedIMU in "
     "swervedrive.json"),
    ("calibration", "A zero or a size that's off",
     "An absolute encoder offset, the gyro's zero, a gear ratio or the wheel size doesn't describe "
     "this robot, or the steering motor's encoder was set from a bad read at boot.",
     "absoluteEncoderOffset in each module file; physicalproperties.json; the gyro's zero"),
]
# The configuration checks (yagslcfg.lint ids) that show each cause in the files, no robot needed.
CAUSE_LINT = {
    "ids": ["can_duplicate"],
    "location": ["location_sign", "location_units"],
    "inversion": ["drive_inversion_mixed", "abs_inversion_mixed", "angle_inversion_mixed"],
    "calibration": ["offsets_duplicate", "offsets_round"],
}


def cause_states(lint_findings):
    """Each cause as the files show it: ``bad`` for an error, ``warn`` for a warning, ``ok`` with
    neither, and the findings' titles. Only the files: a clean file can still hide a swapped cable."""
    by_id = {f["id"]: f for f in lint_findings}
    out = []
    for key, name, _what, _where in CAUSES:
        hits = [by_id[i] for i in CAUSE_LINT[key] if i in by_id]
        state = "bad" if any(h["level"] == "error" for h in hits) else "warn" if hits else "ok"
        out.append({"id": key, "name": name, "state": state, "found": [h["title"] for h in hits]})
    return out


def deployed_state(files, motors):
    """The robot's own CAN IDs against the module files: does the robot run these files?

    ``files`` is {module: {"drive": id, "angle": id}} from the laptop's module files; ``motors``
    is the robot's published motor list (names "<module> drive" and "<module> steer", each with its
    can_id). ``idle`` with no robot, or a robot that doesn't publish its IDs."""
    if not motors:
        return {"state": "idle", "text": "Connect to compare the robot's CAN IDs with these files.", "found": []}
    robot = {r.get("name"): r.get("can_id") for r in motors if r.get("name")}
    found, compared = [], 0
    for module, ids in files.items():
        for part, word in (("drive", "drive"), ("angle", "steer")):
            have = robot.get(f"{module} {word}")
            if have is None or ids.get(part) is None:
                continue
            compared += 1
            if int(have) != int(ids[part]):
                found.append(f"{module} {word}: the robot runs CAN ID {int(have)}, the file says {int(ids[part])}")
    if not compared:
        return {"state": "idle", "text": "The robot doesn't publish its CAN IDs.", "found": []}
    if found:
        return {"state": "bad", "text": "The robot runs other CAN IDs than these files: deploy them.", "found": found}
    return {"state": "ok", "text": f"The robot runs these files' CAN IDs ({compared} motors).", "found": []}


# What it looks like, the likely causes in order, and the problem to open.
TRIAGE = [
    ("Drives straight, but turns the wrong way", ["inversion"], "robot_wrong_direction"),
    ("Drives sideways or diagonally when pushed forward", ["ids", "location"], "drives_sideways"),
    ("Spins in place in an arc instead of on the spot", ["location", "ids"], "drives_sideways"),
    ("Field-relative forward wanders as it turns, or the heading never changes", ["inversion", "calibration"], "field_relative_wrong"),
    ("Modules fight or grind on slow turns, or one runs away", ["inversion"], "pod_oscillates"),
    ("A wheel points the wrong way", ["calibration", "inversion"], "pod_wrong_direction"),
    ("Wheels point right, but one tire rolls backwards", ["inversion", "calibration"], "wheel_backwards"),
    ("Right in the simulator, wrong on the robot", ["ids", "inversion", "calibration"], "sim_ok_robot_wrong"),
    ("Wrong after a restart, a battery change or a repair", ["calibration"], "wrong_after_restart"),
    ("Paths end well off the target", ["calibration", "location"], "auto_inaccurate"),
]
# Starting from nothing: the order to check, stopping at the first that fails. Each is a step of the
# session (session.py), and the problem to open when it fails.
ORDER = [
    ("controllers", "Every SPARK answers on the CAN bus, with no faults and this season's firmware.", "motor_dead"),
    ("can", "The CAN bus has room: load well under its limit.", "brownout"),
    ("hand-wheels", "Rolled forward by hand, every drive encoder counts up; rolled one at a time, only that "
                    "corner's Speed moves in the Live view.", "drives_sideways"),
    ("hand-steer", "Turned counter-clockwise by hand, every absolute encoder and steering motor count up together; "
                   "turned one at a time, only that corner's angle moves.", "pod_wrong_direction"),
    ("hand-gyro", "Turning the robot counter-clockwise by hand turns the heading up.", "field_relative_wrong"),
    ("offsets", "Every wheel set straight reads 0° within a degree.", "pod_wrong_direction"),
    ("directions", "On blocks, every tire's top rolls toward the front.", "wheel_backwards"),
    ("steer-blocks", "Each module steps to its target and settles, no ringing.", "pod_oscillates"),
    ("spin", "On the floor, it spins on the spot, wheels and gyro agreeing.", "drives_sideways"),
    ("straight", "Straight ahead, it holds its heading and ends on the tape.", "wont_drive_straight"),
    ("sticks", "Driven with the sticks: forward is away, left is left, right stick right turns clockwise.", "robot_wrong_direction"),
]


def groups(symptom_id):
    """``{"issues": [...], "devices": [...]}``: the groups a problem shows under."""
    issues, devices = GROUPS[symptom_id]
    return {"issues": list(issues), "devices": list(devices)}


# Questions the configuration files fully answer: when the linter finds nothing, "fine" is offered
# as a suggestion. Every other question a clean config can't settle - copied offsets look like real
# ones, all four modules inverted alike look consistent, a rise time needs a run, a slip current
# needs measuring - so nothing is suggested there, and a person answers.
SETTLED_BY_CONFIG = {
    ("wheel_backwards", "Do all four modules have the same drive inversion"),
    ("pod_oscillates", "Is the steering ramp near"),
    ("pod_oscillates", "Is the drive kP gentle"),
    ("pod_slow", "Is the steering ramp rate no more than"),
    ("robot_slow", "Is the max speed handed to YAGSL"),
    ("brownout", "Is four times the drive current limit sensible"),
    ("auto_inaccurate", "Does PathPlanner's robot config match YAGSL's"),
    ("auto_first_run", "Does the robot code build the auto at startup"),
    ("auto_first_run", "Does the robot code run PathPlanner's warmup"),
    ("auto_first_run", "Does every auto reset odometry"),
    ("twitchy", "Is the max speed handed to YAGSL realistic"),
    ("twitchy", "Is the drive kP gentle"),
}


def evaluate(symptom_id, lint_findings=(), monitor_flags=(), net=None):
    """Pre-answers what the evidence settles.

    Each check may get ``auto_answer = "no"`` when evidence shows the problem (the linter or the
    live monitor found it), and ``suggest = "yes"`` when the configuration fully answers the question
    and the linter found nothing. A suggestion is never an answer: the person still presses Yes or
    No. ``first_failing`` is the index of the first check the evidence says fails.
    """
    sym = BY_ID[symptom_id]
    lint_ids = {f["id"] for f in lint_findings}
    flags = {f["rule"] for f in monitor_flags}
    # The last network check: what failed, by id, with its title as the evidence; and what passed.
    net_checks = (net or {}).get("checks") or []
    net_bad = {}
    for x in net_checks:
        if x.get("level") == "fail":
            net_bad.setdefault(x.get("id"), x.get("title"))
    net_ok = {x.get("id") for x in net_checks if x.get("level") == "ok"} - set(net_bad)
    out = {k: v for k, v in sym.items() if k != "checks"}
    checks, first = [], None
    for i, c in enumerate(sym["checks"]):
        c = dict(c)
        auto = c.get("auto") or {}
        hits = [x for x in auto.get("lint", []) if x in lint_ids]
        hits += [x for x in auto.get("monitor", []) if x in flags]
        hits += [net_bad[x] for x in auto.get("net", []) if x in net_bad]
        if auto:
            if hits:
                c["auto_answer"] = "no"
                c["evidence"] = hits
                if first is None:
                    first = i
            elif "lint" in auto and "monitor" not in auto and any(
                    symptom_id == sid and c["q"].startswith(prefix) for sid, prefix in SETTLED_BY_CONFIG):
                c["suggest"] = "yes"
            elif "net" in auto and any(x in net_ok for x in auto["net"]):
                # The network check found this part fine. A suggestion: the person still answers.
                c["suggest"] = "yes"
                c["suggest_by"] = "net"
        checks.append(c)
    out["checks"] = checks
    out["first_failing"] = first
    return out
