# Review of the tools: troubleshooting, logs and calibration (December 2026)

What was looked at: every check that reads a log, every calibration, Troubleshoot, and what other
teams, WPILib, REV and PhotonVision publish. "Ours" was read from the code; only the bugs in the first
table were reproduced and tested. Decisions 388 to 397 were approved on December 24, 2026 and are built;
each one below says what was proposed, then what it does now.

## Bugs found and fixed

| Where | What was wrong | Now |
|---|---|---|
| Camera positions | One badly placed spot pulled the camera's position with it | A spot that disagrees with the others is left out by name. One spot alone, or spots that all disagree badly, can't be saved |
| New field, mount check | Sweeps from different spots were measured round one shared middle, so a good mount could look feet off | Each spot is measured round its own middle |
| After the match | One brownout in both the robot's log and the Driver Station's counted twice | Counted once |
| After the match | A 2027 FIRST Driver Station log was not matched to its match | Matched by time |

## Ready for 2027 (first, because it breaks things)

WPILib 2027.1-1.0-beta came out December 19, 2026.

- **388. The field's zero point moved.** 2027 puts (0, 0) at the center of the field with +X toward
  *blue*. 2026 has it at the blue corner with +X toward red. Every map, survey, practice field and
  replay here assumes 2026's. Proposal: write which frame each file is in, and convert on reading, so an
  old file can't be used 180 degrees around without a word.
  *Built:* `fieldframe.py` turns every layout, practice field and pose on reading, and writes a layout the
  way the robot's WPILib year reads it.
- **389. Logs we can't open yet.** AdvantageKit's 2027 beta writes compressed `.wpilogxz` files by
  default, with many keys renamed. Our log finder and readers look for `.wpilog` only. REV's version 2
  log format is already read (`revlog.py`). Proposal: read both, and say so when a log's names aren't
  known instead of reporting that nothing is wrong.
  *Built:* `wpilog.py` opens both and gives 2027's keys their 2026 names. Tested on made-up files, not yet on a real 2027 log.

REVLib 2027 also drops conversion factors and replaces the hall sensor's velocity averaging with a
firmware filter, so drive velocity gains need checking again. That is in
[MIGRATION_2027.md](MIGRATION_2027.md).

## Trusting an answer

- **390. A real test of a feedforward fit.** The quality score is how well the *next loop's speed* is
  predicted, and that is near 1 even for a poor fit, because speed hardly changes in one loop. Proposal:
  score the acceleration too, as SysId does (its docs doubt a velocity R² under 0.9 or an acceleration
  R² under 0.2), and show kS, kV and kA with a plus or minus.
  *Built,* for the drive, spin, driving and mechanism fits.
- **391. Every check says what it used.** "Nothing found" and "nothing to look at" can look the same.
  Proposal: each result names the log, how many seconds of it, and what it could not see.
  *Built,* and a match log without the data a check needs no longer counts as clean.
- **392. Auto-tune's noise.** The search assumes 15% noise between runs. In a trial with noise alone it
  picked the luckiest of 10 runs 56% of the time. Proposal: measure the noise by repeating the starting
  gains, and run the winner again against them before calling it better.
  *Built.* The starting gains run up to three times first. At the end: best, start, start, best. Without a
  clear gain (95%) the starting gains stay. It adds up to six rounds; an average of 3 runs needs only the last four.

## Finding faults sooner

- **393. REV's own logs in After the match.** `revlog.py` already reads currents, voltages and faults;
  After the match doesn't use them. The Driver Station log's current for each PDH channel is skipped too.
  Proposal: use both, and line the logs up in time by matching signals they share. Each motor's own
  voltage beside the battery's then separates a bad wire from a weak battery.
  *Built.* Logs that don't clearly line up are left out and said so. REV logs kept inside a 2027 log are not read yet.
- **394. Troubleshoot uses tests already run.** A step that asks for a test should show the last saved
  result and its age, and offer to run it again. *Built.*

## Calibration

- **395. Small calibration gains.** (a) Work out the camera's position from the spin, not only score it.
  (b) Repeat the wheel size and carpet passes, show the spread, and don't change a number by less than
  that spread. (c) Say that the carpet numbers belong to the carpet they were measured on. (d) One limit
  for a feed's resistance: today it is 35 milliohms in one check and 40 in another.
  *Built.* The spin gives x and y for a robot with one camera; height, tilt and turn still need the tag on
  a wall. A wheel size or carpet correction can be saved after two passes. The one limit is 40 milliohms.
- **396. Flag tags in the wrong place from match logs.** A tag that disagrees with the others in match
  after match has moved or is mounted wrong.
  *Built.* The robot library logs the tags its cameras see together, so it needs the current library on the robot.
- **397. Lessons the Texas standards ask for.** *Built:* 24 lessons, from the design process and shop safety to careers.

## Tuning: what the saved runs showed (decisions 400 to 407, 414, 415)

Approved on December 24, 2026, from the runs both robots had already saved on blocks.

- **400. Rocking is measured, not read as overshoot.** A settled steering wheel rocks 1 to 3.5 degrees,
  and a swing that happened to follow a small step was scored as overshoot: the same gains read 0%, 12%
  and 18% seconds apart. *Built.* How far a settled wheel swings is its own measurement, a small step's
  overshoot only counts past that, and a real robot with a measured gear slack is graded against it.
- **401. A tired battery scores the same gains unevenly.** *Built.* The tune asks for a charged battery
  once per battery, puts its own gains back if the robot restarted, and each run keeps how warm its
  motors were.
- **402. No drive PID on a feedforward nobody measured.** *Built.* A real robot's drive tune measures the
  feedforward first, and stops if that stage measures nothing.
- **403. A feedforward run stopped part-way keeps what it measured,** when every wheel's fit is complete
  enough. *Built.*
- **404. The motor is read from kV on blocks.** *Built.* Gear ratio and wheel size cancel in that check,
  so a kV 10% off points at the motor. Our copy of the second robot now names its drive motors NEO
  Vortex, as they measured.
- **405. A smart tune starts from this robot's earlier runs** in the same place. *Built.*
- **406. A step with a hole in its samples isn't judged.** *Built.*
- **407. The second robot's REV logs.** Not built: they are pulled the next time it is connected.
- **414. Keep tuning until everything is in tolerance.** *Built,* as an option: no question every 5
  rounds, and a pod that stops getting closer for 15 rounds ends and says which goals it still misses.
- **415. A tune survives a stop.** One session ran 222 minutes, 189 of them lost to nine stops that each
  sent the tune back to its first round. *Built.* A stopped run pauses the tune; Continue runs the same
  round again; a tune that ended short can be carried on for 12 hours from the stage it had reached.

## Arms, four-bars and lifts (decisions 409 to 413)

Approved on December 24, 2026, for the robot that isn't built yet. All of it works without a robot.

- **409. Simple arms, four-bars and two-jointed arms.** *Built:* the **Shape and limits** view on
  Systems. Type what the mechanism is and how big; it draws it, and works out the volts that hold it
  still everywhere in its travel. When one kG or kCos misses by more than 0.15 V, it saves a table the
  robot library looks up.
- **410. Limits and keep-outs.** *Built.* The frame, the floor, the reach and height limits and any box
  you add become each mechanism's limits; two mechanisms that can hit each other get a table of what
  one allows the other. The library warns and gives the code a helper. It never changes a goal itself.
- **411. Deep tuning, optional.** *Built.* A measuring run's slow sweeps give the volts that really hold
  the mechanism at each position, shown beside the shape's. The page says whether a size is off, a
  steady push is missing, or something drags, and the measured table can be saved in place of the
  shape's.
- **412. Second-order tuning tools, optional.** *Built:* the **Response** pane on Tune drive train and
  the **Response** view on Systems. A saved run is read as a damping ratio, a natural frequency and a
  dead time; a mechanism's is compared with its measured model; and the kP and kD for a wanted settling
  time and overshoot are worked out. Nothing is sent to the robot from there.
- **413. Continuous and cascade lifts.** *Built,* in the same view: each section's travel and weight and
  the rigging. A continuous lift's holding volts step where the next section is picked up, and a
  measuring run checks that the step is where the rigging says.

Lessons for these: Damping ratio and natural frequency, Gains from the answer you want, Holding volts
that change with position, and Keep-out zones and limits.

Not checked on a robot: neither of our robots has an arm or a lift, so every number in 409 to 413 was
checked against made-up runs and the simulator only. They are a starting point for the new robot.

## The same problem again, or a new one (decisions 416 to 425)

Approved on December 25, 2026. The question behind all ten: is this trouble new, or has it been there
every session?

- **416. Run history is filtered before it is cut.** *Built.* A test's history used to take the newest
  files of any kind and then filter, so older runs of that test dropped out without a word.
- **417. Every finding has a stable code and part.** *Built.* The run index keeps them, so "the same
  problem again" can be told from a new one.
- **418. One rule for runs: new, getting worse, every session, gone.** *Built.* Runs and Live say which,
  and a finding that has gone away is still listed, as gone.
- **419. A season view.** *Built.* Every kept match, not the newest twelve, with a slow-drift rule for
  numbers that creep.
- **420. What changed.** *Built.* Between the last clean run and the first bad one: gains, battery, motor
  temperatures, a restart, the config and the code version.
- **421. Battery history from match logs.** *Built.* After the match adds each log's battery reading.
- **422. One build-quality source.** *Built.* Build quality and After the match read a match log once,
  the same way, so the two can't disagree.
- **423. Step history.** *Built.* "Passed 12-03, failing since 12-05."
- **424. A record of live warnings and Troubleshoot outcomes.** *Built,* capped by age.
- **425. Match checks follow open items by id.** *Built.* One left open three checks running is flagged.

Lesson: New, or there every time.

## CAN, power and the radio (decisions 426 to 437)

Approved the same day. What the tool can and can't do, said once: it names the cable **between two
devices**, never which of that cable's two plugs; and errors with no device dropping off (an end
resistor, a short, noise) can't be placed at all.

- **426. A one-plug check that proves the CAN order.** *Built,* on the Wiring tab. Pull one plug: every
  device past it should go silent, and the check says whether the map agrees. *Still to do, at each
  robot:* confirm the chain order and the PDH ports. Until then every "look between A and B" is marked
  as a guess.
- **427. A frame-gap map from REV's own logs.** *Built.* Missed frames and the longest gap for each
  controller, in cable order.
- **428. Last heard, for each device.** *Built, and shipped switched off.* A listener on the robot notes
  each REV device's newest CAN frame and counts its quiet spells; it sends nothing. REVLib calls a
  controller gone after about half a second, so this is the only thing that sees a plug open for a
  twentieth of a second. It is on with `"canHeard": true` in the robot's slothtune.json, and switches
  itself off if it costs the robot loop more than half a millisecond. Turn it on once that cost has
  been measured on a real robot.
- **429. A faster wiggle test.** *Built.* With the listener on, the CAN part is one walk along the cable
  instead of a step for each link, and the list names the cable each time something blinks.
- **430. The PDH as the far end's witness.** *Built.* Its faults now and remembered, live and at startup.
  CAN errors that reach the PDH with no controller dropping off point at the bus, not one plug.
- **431. A sticky CAN-fault map.** *Built.* The controllers that remember a CAN fault, in cable order: a
  run of them to the far end names the cable before the first.
- **432. What was moving when errors rose.** *Built,* in the timeline (440), as a clue and never as proof.
- **433. A bus-load budget.** *Built.* What the SPARKs' frame rates should load the bus with, against
  what the roboRIO measured.
- **434. Rails and comms.** *Built.* The roboRIO's 3.3, 5 and 6 V rail faults and how many times it
  stopped hearing the Driver Station, from match logs and live.
- **435. Main power flicker.** *Built.* A voltage step on every controller at once that the current
  drawn doesn't explain: the battery's lugs, its connector, the main breaker or the PDH's input.
- **436. The radio.** *Built.* Its own status and Wi-Fi signal judged, and its silences lined up with
  battery dips.
- **437. A boot audit.** *Built.* About two seconds after the code starts, the robot logs each motor
  controller: heard or not, its firmware, and what it still remembered from before. A controller on
  firmware from another year than the rest is named. A REV controller the code doesn't have is found
  by the listener (428).

## Just off the field, and a timeline (decisions 439 and 440)

- **439. Off the field.** *Built,* on Troubleshoot. Plug in before the robot is switched off: one list of
  what to fix before the next match, what to look at, and what is worth knowing, from what the robot
  counted since it was switched on, what it shows now, and the match's log. It also lists what was
  checked and clean, and what it can't tell.
- **440. A timeline of what the robot was doing.** *Built.* The commands that were running, down to the
  step of a sequence, lined up with the errors, the warnings and the telemetry, and what the robot code
  printed. It reads Commands v2, which our robots use.

Lessons: After the match (the timeline, and just off the field), and New, or there every time.

Not checked on a robot: none of 416 to 440 has run on a real robot or been read from a real match log
of the new kind. The robot topics were unit-tested against made-up motors and a made-up bus; the
laptop's side against made-up logs. Three things in particular are taken from documentation and not
yet seen: which bit of the PDH's fault words means what, how long REVLib waits before it calls a
controller gone, and the names AdvantageKit gives the console and joystick entries in its log.

## Later, or not

- Later: a map of where in the picture a camera's calibration is weak; slow-drift alarms across
  sessions; correcting the gyro's scale, now only measured; replaying a log with other vision trust; a
  closed-square drive test in both directions; the ceiling camera following the robot.
- Large, and only if the above falls short: solving wheels, modules and cameras in one fit; a field
  survey solved all at once.
- Not recommended: finding gear faults from motor current. It is a lot of work for a result we could not trust.

Not confirmed when this was written: WPILib's final 2027 date, and how PhotonVision handles the new
zero point.

## Sources

- WPILib 2027.1-1.0-beta: https://github.com/wpilibsuite/allwpilib/releases/tag/v2027.1-1.0-beta
- REV's 2027 notes: https://github.com/wpilibsuite/SystemcoreTesting/blob/main/REV.md
