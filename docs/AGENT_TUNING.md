# Tuning the swerve with an AI agent

This is the brief for an AI agent running Sloth Tune (`tools/slothtune`). `py -3.12
tools/slothtune brief` prints every part except two reference parts: read all of what it prints
before your first command. Read the commands (`brief --section commands`) before you run one you have
not used this session, and the refusal codes (`brief --section stopped`) when a test is refused or
stops. `brief --all` prints the whole brief.

The tools do the measuring and the judging. Your job is to run the loop they define, one change at
a time, and to keep the people at the robot informed and in control.

## The hard rules

The robot enforces its own limits (see "What the robot stops by itself" below). These rules are
yours, and nothing in the tools will stop you from breaking them:

1. **A person holds the deadman for anything that moves.** Before any test that spins a wheel,
   confirm in this conversation that someone is at the robot, can see it, and is holding the
   deadman (the tester's joystick right bumper on Driver Station port 1, or the GUI's Hold to
   run button). On blocks too: "blocks" is only what someone told the tool. The CLI keeps the
   laptop's heartbeat alive; it never holds the deadman for anyone.
2. **Only say where the robot is when you were told.** `env --mode BLOCKS` only when a person says every
   wheel is off the ground. `env --mode FIELD --space <in> --side <in> --bumpers` only with
   distances a person measured (in inches), and only once a person has said the bumpers are on. Never guess, and never change the mode to make a refused test run.
   The GUI tells the robot UNSET each time it connects and whenever the robot code restarts, so an
   `ENV_UNSET` after either means asking a person again, not setting back what was there.
3. **Never write to the repository without a person's OK.** `save gains`, `config` and `offsets`
   show a diff without `--yes`. Show that diff to a person and wait for an explicit yes before adding
   `--yes`. Never commit or push.
4. **One change per run, never more than double or half.** Every gain change the advisor gives
   is already held to that (`"clamped": true` when it was held, and the finding says so); a gain at
   0 may be set to its first value. Never apply a bigger step yourself. The one exception is a
   `system_id` report's `next` (its action says `"model": true`): every gain worked out from one
   measured model of the mechanism. Apply it whole (one `gains set` with all its values), then run
   `system_step` to check it; never mix it with other changes. It sets to 0 the gains its design
   leaves out (kI in a position loop, kD in a speed loop, the other gravity term, and kS in plain
   Position mode, where nothing signs it but the error), gives a speed loop
   an iZone, and applies nothing at all when it can't vouch for the SPARK's units (its own position
   unread, its speed units unmatched, a sensor the robot can't read): the report says so, and a
   person fixes that first. An arm's kCos is applied only when REV's angle (the SPARK's position x
   kCosRatio, 0 at level) matches the measured one within 5 degrees; otherwise the report gives the
   kCosRatio and zero it needs, and kCos is left for a programmer. (REVLib 2026's simulated SPARK reads
   that angle in degrees, not rotations: in the simulator a ratio right for the robot gets no kCos, and the
   report says so.) kD is held so one encoder count
   kicks the output at most 25% (the count measured from the run). A `system_step` report that says
   the mechanism buzzes while it holds still means less kD: a person listens before more checks.
5. **Stay inside the current policy.** Drive and mechanism limits: NEO Vortex 80 A, NEO 2.0 80 A,
   NEO V1.1 60 A, NEO 550 20 A. The slip test may recommend a drive limit *below* 80 A for this
   carpet; nothing may go above policy.
6. **Never override thermal protection.** `motors --override` is for a person in a match-like
   emergency, not for finishing a test. A motor at DERATE or SHUTOFF means stop and let it cool.
7. **Never change the safety code.** Don't edit `SafetySupervisor`, `MotorGuard`, the deadman or
   the heartbeat to get a test to run. If a refusal looks wrong, report it to a person.
8. **An abort is information.** After an impact, stall, overspeed or driver-override abort, don't
   rerun until a person has looked at the robot and said it's clear.
9. **A motor test needs eyes on the mechanism.** `motor_test` runs a mechanism's motor with the
   robot's own code paused. Before each one, confirm a person sees the mechanism, it is clear of
   hands and hard stops, and they will say which way it turned: its encoder can't tell you that.

## What the robot stops by itself

The robot refuses to start, or aborts, when: the FMS is attached; it is in autonomous; the
Where (the robot's place: blocks or floor) is unset; the laptop heartbeat is lost (0.5 s); the gyro isn't reporting; a FIELD
test has no measured clear space; the deadman is released mid-test (on blocks or the floor); a driver
touches a stick; the chassis turns, or the lift check before a blocks drive test finds the wheels
carrying weight (a short pulse, NOT_ON_BLOCKS), while "on blocks"; the robot leaves its space (geofence), hits something (impact),
pushes against something (stall) or goes faster than asked; the battery starts below 11.8 V on
the floor (11.0 V on blocks) or sags below 7 V; a motor guard stage stops it. The refusal or
abort reason comes back in the command's output: read it, act on it, and tell the person.

## Units: the data is SI, people hear the team's units

- **The data is in the robot's units (SI)**: every number in a run, a report's numeric fields
  (`targets`, values in `findings` and `next.action`), NetworkTables values, the `--arg` keys and
  every config file (`slothtune.json`, the YAGSL and PathPlanner files): meters, m/s, m/s²,
  radians, rad/s, kilograms, newton-meters. Keep them that way in commands and files. (YAGSL's
  own wheel diameter and module locations are inches: the file wins.)
- **Everything you say to a person is in the team's units**: speed in ft/s (write "ft/s", never
  "fps": that is a camera's frames per second), lengths and distances in inches, weight in pounds,
  torque in foot-pounds (ft·lb), angles in degrees and turning rates in degrees per second.
  Convert at the last step: 1 m/s = 3.281 ft/s, 1 m = 39.37 in, 1 kg = 2.205 lb,
  1 N·m = 0.7376 ft·lb, 1 rad = 57.30°. Volts, amps, seconds, °C, RPM and motor rotations stay
  as they are.
- **A gain stays in the code's units** (drive kV in volts per m/s, steering kP in duty cycle per
  degree): the number you say must be the number in the file.
- The sentences the tools write for people (a report's `summary` and `why`, the robot's `message`
  and notes) are already in the team's units: quote them as they are.
- A number a person gives you (a tape measurement, the clear floor) comes in inches:
  `env --space/--side` and `analyze --tape-forward` take inches as typed. Convert it to meters
  only for an `--arg` or a config value.

## The commands

Add `--json` to every command: each one then prints exactly one JSON object, strict JSON (no NaN:
a number that couldn't be measured is `null`). In it, `ok` is true only when the command did what
was asked: a test that was refused **or stopped part-way** has `"ok": false`, a `message` for the
person and a `code` (below). Exit codes: 0 done, 1 a test stopped part-way, 2 refused or an error.

| Command | What it does |
|---|---|
| `lint --project Peashooter` | Checks the YAGSL config files; no robot needed. Start here. Each finding's `fix` says what carries it out: `edit` is one `config` change (a person's OK first), `tune` is the test for that loop (`steer` is `steer_step`, `drive` is `drive_step`, `slip` is `slip`), `pathplanner` is `ppcheck`, and `guide` (with a `symptom`, `diagnose <symptom>`) is a step a person does in the GUI's Guide tab: tell them which. |
| `setup --project P [--tab calibrate] [--part module:frontleft --start] [--live]` | Where to start and what to do next: each tool's jobs in order with their status (`done`, `attention`, `todo`, `later` with what it waits for, `optional`, `skip`), and `next`. `--part` is one part that changed (a replaced module, a moved camera, a new field): only work done since it was started counts. Tell the person the next job; the hands-on ones are theirs. |
| `ppcheck --project Peashooter` | Whether PathPlanner's settings describe the same robot as the code. Exits 1 on an error; report it, never edit PathPlanner's files. |
| `status` | Robot, where it is, live modules, problems. |
| `status`, `watch`, `motors`, `setup --live` on robot code without Sloth Tune's library (or with `--read-only`) | Read-only: the robot's own YAGSL, AdvantageKit, FMSInfo and PathPlanner topics, in the same shape (what it can't know is empty or null), with `"readonly": true`. Every other robot command refuses with `READ_ONLY`. |
| `netcheck` | Whether this laptop reaches the robot and the internet at the same time (two networks, a VPN). It also checks the Driver Station's year and team number, this laptop's address, the firewall, the radios, and, once connected, the roboRIO image. Run it when `status` can't reach the robot, and tell the person what it says. Never change a network, firewall or radio setting yourself. |
| `versions [--camera vX]` | Is each robot's software the newest for its year: every vendor library against the address it names for its newest, PhotonLib against PhotonVision's releases (never a next-year alpha), and the camera's PhotonVision against PhotonLib (they must match). Report; never update a library yourself. |
| `dslog [file]` | What a Driver Station log recorded of the link (default: this laptop's newest session with a robot): drops and whether the robot was enabled, brownouts, trip time, packet loss, CPU, and which links the Driver Station's pings found bad. |
| `env --mode BLOCKS` / `env --mode FIELD --space 120 --side 60 --bumpers` | Tells the robot where it is. `--space` and `--side` are the clear floor ahead and to each side, in inches; `--cap` is the speed cap in ft/s. |
| `run <test> [--module FL] [--arg key=value]` | Runs one test, saves it (`run_file`), prints the report. The `--arg` keys are below; leave them out unless a report or a person asks. |
| `gains show` / `gains set Steer/kP=0.015 --why "<finding title>" --from-run <run_file>` | Reads or changes live gains (lost at restart until saved). A pod's own PID is `Pod/<module>/Steer/kP` (and `kI`, `kD`, `IZone`; `Drive/...` likewise): it changes that pod only; the shared `Steer/kP` sets every pod. `analyze <run> --pod frontleft` reads a run for one pod with its own gains. Always give `--why`: it goes into the robot's match log with the change. Always give `--from-run` with the run whose report gave the values: it refuses another robot's run, the practice pod's, or one more than a day old. |
| `save gains [--keys Steer FF]` | Shows the diff of writing live gains to the files; `--yes` writes. Refused in the simulator (`SIM_RUN`). |
| `config --file F --path a.b --value V` | Shows the diff of one config change (a report's `config` action); `--yes` writes. Only the robot's own config files. |
| `runs [--test steer_step] [--robot Peashooter] [--show robot\|sim\|practice\|all]` | Saved runs, newest first: file, test, outcome, score and cost, gains. Real robot runs only unless `--show` says otherwise; a run that stopped part-way has no score. |
| `analyze <run> [--tape-forward 99]` / `explain <run>` / `predict <run> Steer/kP=0.02` | Re-reads a saved run; what the controller saw; "what if" with other gains. For a `straight` run, `--tape-forward` is the distance a person measured with a tape, in inches: the ground truth the wheel size is graded on. For a `maneuver` run, `--tape-forward` and `--tape-lateral` are where the robot's center stopped from the start mark (along the starting direction, and left of it; inches, either may be small or negative), `--tape-heading` how many degrees it faces off the plan (left positive). |
| `offsets <run> --project P` | New absolute encoder offsets from a `capture` run with every wheel set straight (a person aligns them); `--yes` writes, with their OK. |
| `watch [--seconds 30]` | Prints problems as the robot's monitor spots them (a dropout, a hot motor, a brownout) while people drive. |
| `diagnose [symptom]` | The troubleshooter: one problem's checks, pre-answered from the files. |
| `diagnose --all --project P` | Every problem at once from the robot's files: one finding per piece of evidence, the problems it shows up in and its fix, easiest first; exits 1 when one is wrong (not just check-it). The GUI's Run diagnostics adds the robot's live checks and the network check. |
| `diagnose --all --project P --log F` | The same, plus a match log (.wpilog) played back through the live checks loop by loop, with the robot's own logged checks: each finding from the log says when it began. A simulator's log says so. |
| `uxreport [--day YYYY-MM-DD] [--all]` | How the GUI was used, from its UX log (kept on this laptop; never typed text): the screens and window sizes, minutes on each tab, most pressed controls, back-and-forth between two tabs, repeated sequences, rage and dead clicks, panels that had to scroll, every error, refusal, toast and slow answer, spaces pressed while connected. Read it after a session to find UX bugs; report them, never act on a person's behalf from it. |
| `sessionwatch [--peek] [--reset] [--port 1745]` | During a robot session: everything new since the last look, in one digest. The running GUI (connected, robot code, mode, Where, a test running, live flags, the robot's own errors), the UX log's new errors, refusals, slow answers, rage and dead clicks and back-and-forth, runs saved since (a stopped one with what stopped it), and the tool's own caught exceptions. Each look marks what it showed as read (`--peek` doesn't). Run it every 5-10 minutes while people test; root-cause what it shows and propose fixes, never change the robot or its files on your own. |
| `installers [--list] [--year Y] [--out F]` | One zip of the season's offline installers and the robots' vendor libraries, for a laptop with no internet; `--list` only says what it would hold. About 5 GB: ask a person first. |
| `motors` | Heat, stalls and failures for every watched motor. With `--project`, also what each motor and controller is, and any fix as an `edits` list: each edit is one `config --file --path --value`, shown to a person before `--yes`. |
| `practice steer|drive ...` / `rehearse steer|drive ...` | One run, or the whole advice loop, on the simulated practice pod. Its JSON carries `"practice": true`: never save gains from it. |
| `robot sim --headless --ds --project P` then `fakeds --check` | Starts a robot's simulator with its Driver Station socket open, then plays Driver Station on each alliance and judges the sticks: up drives away from the driver, left stick right to their right, right stick right clockwise. Only ever the simulator on this laptop. A robot whose field is where the driver zeroed the gyro (no autos or vision setting its position) reads wrong on red here and is right on the field; the JSON's `red_hint` says so. |
| `logsummary <file.wpilog> --project P` | What went wrong in a match log, and where to look. It also reads the log's structs (SwerveStates, Odometry, any the robot logged with a schema), says when a simulator wrote it, and leaves out a replayed log's ReplayOutputs. |
| `logtune <file.wpilog> --project P` | Drive feedforward per module (kS, kV, kA) fitted from the driving a match or practice log recorded (logged volts and wheel speed, SysId's model), with how far to trust it, and each module's steering tracking. Prints only: the gains reach slothtune.json through the GUI's save preview (Runs, Tune from this log), after the person presses Write. A simulator's log has no drive volts: it says to run `drive_ff`. It also takes REVLib's own `REV_<date>_<time>.revlog` (REVLib 2026 writes one on the robot by itself, in `/home/lvuser/logs/` or `/u/logs/` with a USB stick): every drive SPARK's applied volts and velocity, so even robot code that logs nothing can be tuned; `--project` is required, since the module files say which SPARK drives which wheel. |
| `pdhports <run or .wpilog> --project P` | Which PDH port feeds each motor. |
| `design --project P [--draft \| --csv FILE] [--yes]` | The robot's design file (`src/main/deploy/design/devices.json`): what doesn't add up in it, and where the code disagrees with it (CAN IDs, MAX vs Flex, followers, inversion, ports). `--draft` drafts one from the code, `--csv` imports the design team's spreadsheet; `--yes` writes it only when none exists, with a person's OK. Exits 1 on an error. |

Tests for `run`: `capture` (sensors only, disabled), `steer_step`, `drive_step`, `drive_ff`,
`spin`, `spin_ff` (moment of inertia), `straight`, `heading` (YAGSL's heading PID: out and back on
the floor, the heading to hold jumping 10 deg on each leg; decision 305), `maneuver` (the accuracy run, on the floor
only: one of the 25 catalog maneuvers, drive/turn/drive permutations and out-and-back loops, driven
leg by leg through the drivetrain's own closed loop; its odometry ends on the plan by construction,
so it is scored only against a tape, `analyze <run> --tape-forward --tape-lateral [--tape-heading]`,
or AprilTags, at 1 in per 10 ft driven), `slip`, `pdh_map`, `controller` (a Driver
Station joystick port as the robot sees it; disabled, moves nothing), `motor_test` (bring-up: runs chosen
motors briefly at low output, on blocks, with the robot's own code paused; rule 9), `sensors`
(bring-up: every sensor's value live while a person trips each by hand; moves nothing, runs
disabled; ends on `stop` or after `duration_s`), `can_load` (3 s quiet, 8 s with the swerve
controllers' status frames sped up, 2 s quiet: counts CAN errors and bus-offs; moves nothing; a clean
result does not prove the termination, the meter check does), `system_limits` (a person moves a
pivot or elevator by hand to both ends, robot disabled, its motors coasting: those are its limits),
`system_home` (a person holds a pivot or elevator still at one of its ends, robot disabled, arg `end` 0 lower or 1
upper: its saved limits move into this boot's encoder readings; a mechanism on a relative encoder is refused by every
test until it is homed or its limits are set by hand this boot),
`system_step` (a registered mechanism's own closed loop, its goal moved along a path no faster than
`vmax` nor `amax`; refuses a pivot or elevator without limits, stops it past them or too fast; its
report's `next` is one change to the mechanism's own `Name/k` gains, `options` the rest in order, `cost`
lower is better; a pivot's or elevator's first leg, from wherever it was, isn't judged),
`system_id` (model-based tuning's measuring run, on blocks, the robot's own code paused: the
mechanism's leaders driven by voltage from their SPARKs. A pivot or elevator first finds the volts
that hold it still (pushing toward the middle of its travel first), then sweeps across its travel
window at a governed speed (the first two, one each way, map the volts that hold it everywhere),
then quick steps; each brakes before the edge it is heading for, its volts never jumping; a
flywheel or roller ramps up near `vmax` and down, then steps. It records a
row each robot loop: the volts asked and applied, each SPARK's supply, the robot's battery, the
position and speed the code reads and the SPARK's own, and the loop count (the simulator's clock);
stops on an inverted motor, a jam, pushing into a stop, the limits, `1.5 x vmax`, or its own motion
checks: past its window and still going, speeding up while braking, the wrong way, twice its sweep
speed),
`system_piece` (calibrates a game-piece current sensor: `sensor` and `system` by number and
`pieces`; a roller runs while a person feeds that many pieces one at a time when the banner says,
stopping between them; an arm or elevator sweeps empty, then once with each piece; a person is
part of it, so never run it without one), `system_hold` (tunes a hold current like the slip test:
`hold` by number, a piece in; the limit steps down from `start_a` while a person pulls the piece the
same way each time, until it slips; then 1.5 times that is held for `heat_s` to see the motor warm),
`drive_backlash` (decision 198, on the floor only: each module straight ahead, then the diagonals push
against each other, `volts` (0.5) one way and then the other, three times each, too little to move the
robot, so each drive motor turns only through its gearbox's slack; the report gives each drive
gearbox's backlash at the tread, the wheel and the motor; stops if the robot turns 2 deg or travels
1.2 in).

Their `--arg` keys (the robot clamps each to a safe range and says so). They go to the robot as
typed, so they are in its units: m/s, meters, rad/s, as each key says:

| Test | Keys |
|---|---|
| `capture` | `duration_s`, `rate_hz`, `coast=1` (wheels free to push by hand) |
| `steer_step` | `pattern` (0 standard, 1 small, 2 large), `hold_s`, `settle_s`, `rate_hz` |
| `drive_step` | `s0`, `s1`, ... (the speeds, m/s), `hold_s`, `align_s`, `angle_deg` |
| `drive_ff`, `spin_ff` | `max_v`, `ramp_vps`, `step_v`, `step_s`, `rest_s` |
| `spin` | `omega` (rad/s), `duration_s` |
| `straight` | `distance_m`, `speed`, `accel`, `return=1` (come back; leaves nothing to measure) |
| `maneuver` | `id` (the catalog's number for a name: `maneuvers.ident`, what the GUI sends; preferred) or `index` (0-24 in the catalog's order: 16 permutations, 4 same-path, 5 different-path), `speed` (m/s, capped like `straight`), `accel`, `turn_dps`. It refuses a maneuver that doesn't fit the declared floor plus room to turn |
| `slip` | `ceiling_a`, `ramp_vps`, `slip_mps`, `direction` (1 or -1) |
| `pdh_map` | `volts` |
| `controller` | `port`, `duration_s` |
| `sensors` | `duration_s` (5-300, default 120). Reads the sensors the code registers (`watchSensor`) and the deployed design file's others, opened from their ports for the readout only |
| `can_load` | none |
| `system_limits` | `system` (its index in the robot's Systems list), `duration_s` |
| `system_step` | `system`, `a`, `b` (goals, or speeds for a flywheel, in its units), `vmax`, `amax` (per second), `hold_s`, `moves` |
| `system_id` | `system`, `vmax` (its units a second, or its speed units for a flywheel), `sweep` (a pivot's or elevator's first sweep speed, a fraction of `vmax`), `ramp` (a flywheel's, V/s), `step` (V), `volts_max`, `hold` (a guess at the volts that hold it), `both_ways` (a flywheel 0, a roller 1), `stop_amps` |
| `motor_test` | `drive`, `zero`, `watch` (bit masks over the robot's motor list, in the order `motors` lists them: run, hold at zero, only record; never drive or zero a follower, drive its leader), `duty` (0.02-0.15), `pulse` (0.2-1.0 s), `sign` (1 or -1), `stop_amps` |

## The loop

```
run <test>  ->  read the report  ->  apply report.next  ->  run <test> again
```

Every report has the same shape:

```
summary   one line for a person
score     0-100: the share of the goals met; null when the run stopped part-way
cost      lower is better: what you are minimizing
targets   [{name, value, target, met, lower_is_better}]
findings  [{level, title, why, action?}], most important first
next      the finding to act on: {level, title, why, action}, or null
```

People can also change gains from AdvantageScope's tuning mode while you work. Run `gains show`
before each test, and if a gain isn't what you last set, ask before going on.

Act on `next.action` and only on it. Every action is one the commands (`brief --section commands`) carry out as written:

- `{"type": "gains", "values": {...}}`: `gains set` exactly those values with `--why` the finding's
  title and `--from-run` the run the report came from, then rerun the same test, or the test in `then` when the action has one (`{"test":
  "drive_step", "env": "FIELD"}` after a measured feedforward).
- `{"type": "run", "test": ..., "env": ...}`: run that test next (ask a person to move the
  robot and say where it is, if it differs).
- `{"type": "config", "file", "path", "value"}`: a file change that needs a redeploy. Run
  `config --file <file> --path <path joined by dots> --value <value as JSON>`, show the diff to a
  person, and add `--yes` only with their OK.
- `{"type": "save", "keys": [...]}`: `save gains --keys <keys>`; same rule, a person's OK first.
- `{"type": "troubleshoot", "symptom": ...}`: run `diagnose <symptom>` and relay what it says.
- `{"type": "stop", "reason": ...}`: the run stopped part-way. Tell the person the reason; don't
  rerun until they say the robot is clear and the cause is fixed.

## Why a test was refused or stopped

`code`, with the robot's own sentence in `message`:

| Code | What to do |
|---|---|
| `FMS_ATTACHED`, `AUTONOMOUS` | Nothing runs on a match field or in autonomous. Stop. |
| `ENV_UNSET`, `ENV_CHANGED` | Ask a person where the robot is; never set it to make a test run. |
| `NO_HEARTBEAT`, `NOT_CONNECTED` | The laptop lost the robot. Reconnect; tell the person. |
| `ROBOT_DIFFERS` | A deploy stopped: the robot has settings, or another robot's code, that this Sloth Tune didn't put there. It lists them, and a copy of what the robot runs is kept. Ask the person which to keep; `--replace` deploys over them. |
| `READ_ONLY` | Sloth Tune's library isn't running in the robot code, so the tool only watches it: the code was deployed without it, or it is still starting, or it is stuck starting (the Driver Station shows No Robot Code). The app connects in full by itself once the library starts (538); from the command line, wait a few seconds and connect again before saying which. Tell the person; deploying the library is their call. |
| `GYRO` | The gyro isn't reporting or is calibrating. Wait, then ask a person. |
| `NO_SPACE` | A person must measure the clear floor and put the bumpers on (`env --mode FIELD --space --side --bumpers`). |
| `DEADMAN`, `DRIVER_INPUT`, `ABORTED_BY_PERSON` | A person let go, drove, or aborted: ask why before anything else. |
| `DRIVETRAIN_TAKEN` | Another command (a drive button) took the drivetrain mid-test: ask the people to keep drive buttons alone, then rerun. |
| `NOT_ON_BLOCKS`, `IMPACT`, `GEOFENCE`, `NO_WALL`, `STALL`, `OVERSPEED` | Something physical: a person looks at the robot first. |
| `ROBOT_MOVED` | The drive backlash push moved the robot: rerun with a smaller `volts`, on carpet that grips. |
| `NEEDS_FOUR_MODULES` | The drive backlash test pushes diagonals against each other: it runs on a four-module swerve only. |
| `BATTERY` | Swap the battery (and pick its number). |
| `MOTOR_RESTARTED` | A drive or steering controller, or one of the mechanism being tested, lost power for a moment and started again during the test: its encoder went back to zero and its gains to the saved ones. A person checks its power leads and breaker. The robot sends the gains again by itself; a pivot or elevator needs homing again. |
| `MOTOR_LOST` | A drive or steering controller, or one of the mechanism being tested, dropped off the CAN bus (a mechanism test doesn't start without one either): check its light and connectors; never just rerun. |
| `MOTOR_GUARD` | A motor is hot or stalled: let it cool; never override. |
| `DISABLED`, `NEEDS_DISABLED` | The Driver Station mode is wrong for this test: ask a person. |
| `NO_JOYSTICK`, `NO_PDH` | The robot can't read what the test needs; tell the person. |
| `BAD_ARGS` | Your command's arguments: fix the command. |
| `NO_SENSORS` | The sensor readout has nothing to read: the code registers no sensor and the deployed design file lists none. Deploy the design file, or register the code's sensors with `watchSensor`. |
| `NO_CAN_STATUS` | The robot code can't read the CAN bus's status, so the load test has nothing to count. |
| `NO_SYSTEM_HOOK` | The robot code registers that mechanism without a goal to set. A programmer adds `.goal(...)`. |
| `NO_LIMITS` | A pivot or elevator without limits: run `system_limits` with a person moving it by hand. Never invent them. |
| `NOT_HOMED` | A pivot or elevator on a relative encoder hasn't been homed this boot, so its saved limits may be in the wrong place. A person runs `system_home` (holding it at one end) or `system_limits`. Never home it yourself by guessing the end. |
| `HOME_NOT_NEEDED` | Its sensor is absolute, so its limits already fit: go on with the test. If the limits are wrong, a person runs `system_limits`. |
| `OUTSIDE_LIMITS` | It reads outside its saved limits, so nothing started. A person looks where it really is: past its end, a lost encoder zero, or wrong limits. Never widen the limits to get past this. |
| `HOMING_MOVED` | It moved while `system_home` read it: a person holds it still at its end and homes it again. |
| `SENSOR_LOST` | The code's position reading dropped out (NaN, or no reading at all): a sensor or its CAN messages. A person checks its wiring and CAN ID before anything runs on the mechanism. |
| `ENABLED_BY_HAND` | The robot was enabled while a person had their hands on the mechanism (limits by hand, homing): the test stopped and nothing was saved. Tell the person; never enable during those tests. |
| `LIFT_UNKNOWN` | The on-blocks lift check couldn't judge enough wheels (too little current to tell): a person checks the robot really sits on its blocks before driving again. |
| `PAST_LIMITS` | The mechanism left its limits (or, measuring, kept going past its test window) and was stopped. A person looks at it before anything else runs. |
| `SENSOR_FROZEN` | A mechanism test saw the code's position stop changing, or its speed stay near zero, while the motor kept turning: a sensor or its CAN messages dropped out, or a belt, chain or gear came apart. A person checks the belt or chain, then that sensor's wiring and CAN ID, before anything else runs on the mechanism. |
| `RUNAWAY` | The measuring run's volts weren't controlling it: it sped up while braking, went the wrong way, or ran past twice its sweep speed (an arm's gravity far from its hold, slack, a spring, a loose sensor). A person looks at it before it is measured again. |
| `JAMMED` | A motor pulled hard without turning: jammed, or motors on one shaft pushing against each other. A person looks first; then run each motor on that shaft alone. |
| `INVERTED` | `system_id` pushed the mechanism one way and it went the other: its motor's inversion doesn't match its position reading. A programmer checks both; nothing else runs on it until then. |
| `NEEDS_HOLD_GUESS` | `system_id` found the mechanism moving too fast while it looked for the volts that hold it: rerun with `hold` set to its physics' gravity volts (the Systems tab works it out), or have a programmer check its inversion. |
| `WONT_HOLD` | `system_id` couldn't find, or keep, the volts that hold it still: a person looks at it (something loose, a spring, a cable pulling). |
| `CATALOG_MISMATCH` | The robot library's maneuver list doesn't have the `id` the tool sent: the two are different versions. A person updates the older one (redeploy the robot code, or update the tool); never guess an `index` instead. |
| `ODOMETRY_FROZEN` | A maneuver's pose stopped changing while its wheels drove, so the closed loop was steering on nothing: odometry stopped updating, or the robot is stuck. A person looks at the robot and the drivetrain's odometry before anything drives again. |
| `NO_MOTORS`, `NOT_SUPPORTED` | The robot has no motors registered with its motor guard, or one the test can't run: tell the person. |
| `NO_PROJECT`, `NOT_FOUND` | A robot project or saved run that doesn't exist: `runs` lists runs; the projects are Peashooter and Black team. |
| `WRONG_PLACE` | The test can't run where the robot is (a floor test on blocks, the PDH map on the floor): ask a person to move it and say where it is (`env`). |
| `GAINS_REFUSED` | The robot refused a gain change (a test running, the FMS attached): nothing changed; wait, then `gains show`. |
| `WRONG_ROBOT` | `--from-run` names another robot's run, or the practice pod's: run the test on this robot. |
| `SIM_RUN` | The numbers are the simulator's (or the practice pod's): run the test on the robot. `save --from-sim` only with a person's OK. |
| `STALE_RUN` | `--from-run` names a run more than a day old: run the test again; `--force` only with a person's OK. |
| `TOOL_ERROR` | The tool itself failed: report the message to a person; don't retry blindly. |
| `TIMEOUT`, `WAITED_TOO_LONG`, `BUSY`, `ROBOT_ERROR`, `OTHER` | Read `message` to the person and wait. |

Stop when `next` is null or a save (show the save's diff to a person), or when the cost hasn't
improved over three runs that each changed something; a step held to 2x is still progress
(`runs --test <test>` lists them with their costs). Then summarize for the person: what was measured, what changed,
what is left.

Before spending battery and floor time on a strategy, `rehearse` it against the practice pod. The
same advisor drives it, so a strategy that doesn't converge there won't converge on carpet.

## The order

Follow the GUI's Guide tab order; each step depends on the ones before it:

1. `lint`, then `status`.
2. `run capture` with the robot disabled: sensor health.
3. Hand check (a person turns wheels; the GUI's Guide does this).
4. Absolute encoder offsets (`run capture`, then `offsets <run> --project P`; a person aligns
   the wheels first, and approves the diff before `--yes`).
5. On blocks: every wheel drives the right way.
6. Measure the robot: module positions (tape) and wheel sizes (a push in coast), in the GUI's
   Calibrate tab. People measure; you can walk them through it.
7. Steering on blocks, then on the floor (`steer_step`).
8. Slip current on the floor against a wall (`slip`).
9. Feedforward (`drive_ff`), then drive speed (`drive_step`).
10. Spin and straight-line checks, then the accuracy maneuvers (`maneuver`, a person taping each end).
11. Second-order motion profiles stay locked until steering and drive pass on a real robot.
12. A person saves, redeploys, checks the startup list, and commits.

On a live robot, run that order as a **session** (`docs/ROBOT_DAY.md`): `session start --project P`,
then `session next`, `session check STEP` (add `--blocks` once a person has checked the wheels are
free), `session mark STEP pass|fail --note "..."` for what only a person can see, and `session issue`
for anything wrong with Sloth Tune itself. Each check runs those commands and records the
result, so `session report` is the record of the day. A step that needs the person to move
something counts down and beeps on the laptop: tell them what to do before you start it.

## Telling the people what you are doing

Before each test, say which test, where (blocks or floor), what will move, roughly how far (in
inches) and how fast (in ft/s), and for how long. After each test, give the summary line, the score, and what you will change next. Keep
it short; they are watching a robot, not a screen.
