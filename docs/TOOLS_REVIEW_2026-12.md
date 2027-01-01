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
  been measured on a real robot (decision 452: on in Peashooter's file for its first session).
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
laptop's side against made-up logs.

Checked on 2026-12-25 without a robot:

- **The simulated robot, through the real library.** Peashooter's code ran in the simulator through
  auto and teleop and wrote its own log. The timeline showed its commands and the robot's warnings on
  one clock, the boot report listed all eight controllers, the frame periods were read, and Off the
  field read the live robot. The console, joystick and power entries have the names the readers expect.
- **The PDH's fault words.** Read from AdvantageKit 26.0.2's own source, which is where the library gets
  them. Its remembered-fault word is not WPILib's: bit 27 is "it restarted", where WPILib has the
  hardware fault. The library was right; a table in the log reader was wrong (unused) and is fixed. REV
  says a PDH sets "it restarted" every time it is switched on, which is why that one is not reported.
- **How long before a controller counts as gone.** REV's API notes: 500 ms, and never less than 2.1
  times the frame's period, so 525 ms for the fault frame.
- **The SPARK's frame periods.** REV's frame list (2.1.0): 10 ms for status 0, 250 for status 1, 100 for
  status 9 and 20 for the rest, and frames 2 to 9 are sent only once the code reads them. The budget
  (433) uses the same numbers.
- **The radio.** Its status page is on port 80 on the radio FIRST ships (8081 is an older access point),
  and its states are BOOTING, CONFIGURING, ACTIVE and ERROR. AdvantageKit asks the same address.

Still not seen, because they need the hardware: the CAN listener (the simulator has no bus, and its cost
per loop is unmeasured), a real PDH's words, motor volts and amps on the timeline (the simulator's are
blank), whether AdvantageKit 26.0.2 on a roboRIO fills PDH channels 4 and 5 (one path in its source
writes them into channel 3; it looks unused, and a real log settles it), and every "look between A and
B" until each robot's cable order is confirmed.

## What the Driver Station's own logs showed (2026-12-25)

The laptop holds 48 Driver Station sessions from December, 24 with a robot, 4.1 hours connected. Read
with scripts that print counts only, they changed three things.

- **A dropped link and a frozen program are told apart.** The reader called every gap of 60 ms or more
  with no robot mode a dropped link: 988 of them, 553 while enabled. In 850 the battery, CPU and CAN
  numbers kept arriving, so the roboRIO was there and the robot program was not. Now a gap where the
  numbers keep changing is a stall ("The robot program froze for a moment"), a gap with nothing new for
  120 ms, or a shorter one with lost packets beside it, is a drop, and a short gap with nothing new and
  nothing lost is left alone (three identical records in a row happen 7% of the time on a good link).
  The same sessions now read as 96 drops and 850 stalls. The robot's own loop-overrun message is within
  a second of 765 of the 850.
- **A stall says what the session knows about it.** One robot's stalls came 7.70 s apart, 55 times, on
  two different days: a rhythm, not a loose wire. WPILib's own timing at those moments names
  `robotPeriodic()` (about 70 ms) and the command scheduler never reports running long, so the time goes
  in what `robotPeriodic()` runs besides the scheduler. Both are now said with the finding. *Corrected
  2026-12-26: this bullet said the spacing was a timer on the robot and that Sloth Tune's tests did not
  line up with it (762 of 850 stalls with no test near). That count was wrong and is withdrawn. The
  tests do line up, and they are the cause of most of them: decision 474, under Closing gaps below.*
- **The robot library names a frozen loop.** Its five-second average cannot show one 70 ms loop in
  several seconds (it moves the average 0.2 ms). `LoopFreeze` says, at most every 30 s while enabled, how long
  the longest loop took, how much of it was Sloth Tune's own call and which part, and how much was
  Java's garbage collector. The line lands in the Driver Station's messages, so it is there without a
  match log, and the reader turns it into "the time goes in ...".
- **A full roboRIO is a finding.** That robot is a roboRIO 1 with no USB stick. The robot code said so
  at every start ("no match log is kept"), REVLib's status logger wrote to the roboRIO's own storage
  instead (its own message: not recommended), filled it to 7 MB free, deleted its oldest logs under
  50 MB and stopped under 5 MB. That is why 1,227 of the 1,249 REV logs pulled from it are empty, and
  why there is no match log from it at all. "The robot keeps no match log" and "The roboRIO's storage
  is nearly full" now show in After the match and in the link check.

No session has Wi-Fi numbers, so their scale is still unjudged.

Three follow-ups were built from this, none yet run on a robot:

- **458. REV's own logging goes off where it has nowhere to go.** On a roboRIO 1 with no USB stick the
  robot library now turns REVLib's status logger off at startup (REV's `disableAutoLogging`, which has
  to be the first REVLib call, and the library's start is the first line of `Robot`). With a stick,
  and on a roboRIO 2, nothing changes.
- **459. After the match without a match log.** A robot with no match logs on the laptop is read from
  the Driver Station's own sessions instead: its last five, picked by the team's network address in
  the session's messages, so one robot never gets another's. It shows the link, brownouts, the program
  freezing, the missing match log and the roboRIO's storage, and says that motors, currents, CAN and
  commands need the robot's own log.
- **452. The CAN listener's first session.** It is switched on in Peashooter's slothtune.json only.

And five that need no robot:

- **441.** Runs > Summarize no longer adds a simulator's log to the battery history (After the match
  already left it out).
- **445. When the frames went missing.** Under the frame table there is now a strip for the newest
  log: one line for each SPARK, in chain order, with a mark at each gap. A line is frames arriving. Marks
  one above another are one moment on the cable, which a count in a table can't show.
- **446. Where the time went while enabled.** The link check has one more line from the Driver
  Station's log: the share of the enabled time the battery, the roboRIO's CPU and the CAN bus spent in
  each band, and the typical value. In the newest real session the battery was under 10 V for 39% of
  the enabled time, which the lowest voltage alone does not say.
- **447. Averages by time.** AdvantageKit writes a value to the log only when it changes, so a busy
  second has many samples and a steady ten seconds has one. Counting samples then leans toward the busy
  moments. `timeweight.py` holds each sample until the next and counts it for as long as it was held.
  The frame budget's CAN use (a typical and a 95% figure over a whole log) was the clear case and now
  reads that way. The Driver Station's own log has a record every 20 ms, so it was already by time. The
  build-quality checks take a median over a short window around one event and are left as they are.
- **454. Auto-tune's noise from earlier runs.** A smart tune ran the starting gains three times to
  measure how much rounds differ. When this robot's earlier runs repeated the same gains (same place,
  same other settings), their spread is used until the tune's own rounds have measured it, which saves
  two rounds on each start. The winner is still run again against the starting gains.
- **456. Whether the robot loaded a saved table.** A holding table or a limits table saved from Shape
  and limits is in the file; the robot reads the file once, when its code starts. The robot now says
  which tables each mechanism loaded, with their size and their numbers added up, and Shape and limits
  compares that with the file: "the robot has loaded the saved table", or an orange line that says it
  is still using an earlier one (or none) and to deploy the robot code. Without a robot, or with an
  older library on it, the page says nothing.

## The checklist, fewer feedforward runs, and old logs (2026-12-26)

- **438. The Checklist is the Pre-flight and Post-flight forms.** The button at the left of the stage
  bar opens the forms a pit crew fills in: the A Check before the robot goes out, and After the match
  when it comes back (they were called Match checks, under Field calibration). The walk-through that
  had the name is now the Guide: each stage's row has a "Guide steps" button, and its rail still lists
  every step of every stage. Decision 425's entry above keeps the old name, as it was written.
- **453. Fewer feedforward runs when they agree.** *An option, off unless ticked.* A tune measures the
  feedforward 12 times and keeps each wheel's median, as asked for on 12-05. With the box in the
  auto-tune dialog ticked, the stage stops before its 12th run once every wheel has settled: never
  before 4 runs, and only when the standard error of each wheel's median is inside 0.5% of its kV and
  0.02 V of its kS (and, on the floor, 5% of its kA). The spread used is the larger of the robust one
  and the plain standard deviation, so one wild run or a lucky close pair both mean more runs. On
  made-up fits, wheels steady to 0.2% stop at 4 runs with the worst wheel's kV within 0.3% (19 times
  in 20); wheels that scatter 1% take 10 of the 12 on average, and 2% or more take all 12, as now. The
  five saved runs on blocks that fitted every wheel scattered 0.4 to 0.7% of kV and 0.005 to 0.008 V
  of kS: the rule would have stopped at 4, within 0.3% of the median of all five. The tune says when
  it stopped early and when it did not.
- **462. Old logs on the roboRIO.** Utilities, Robot controller, Old logs lists the logs in the
  roboRIO's own storage (`/home/lvuser/logs`) with the room left, and deletes the old ones after a
  second yes. Never deleted: anything that isn't a match log or a REV log, a USB stick's logs, a log
  a running program has open, and the newest log of each kind. Unless the box is ticked, a log this
  laptop has no copy of stays too (After the match's Pull now makes the copies). The page names no
  file to delete: the server reads the folder again and applies those rules. Deleting needs a
  disabled robot. Checked against a real Linux's answers to its two commands; not yet against a real
  roboRIO.

## Troubleshoot: what was tried, and what it showed (2026-12-26, decisions 464 on)

A review of the 37 problems and 217 checks found that a walk-through forgot its answers when the page
was left, that a test or a change made for a check never came back to it, and that the lower half of
the problem page was empty. The decisions below close those, one at a time.

- **464. A case file for every problem worked.** Opening a problem opens its case for this robot. In
  order, with the time, it keeps: each check's answer and who gave it (a person, or the tool from the
  files, the robot or the network check); each test run while the problem is open, in any tab, with
  what it found and a button that opens the saved run; each change made through the tool (a save to
  the robot's files, value by value, and the gains the robot runs, whoever changed them: a slider, an
  auto-tune, or a restart that went back to the saved values); a network check; cleared faults; notes
  a person types; and how it ended (fixed, or not fixed). A tune's many runs are one line with the net
  change in the gains. A file change and a gain change each have a button that puts the old values
  back: the file through the usual preview, the gains by sending them to the robot. The record shows
  beside the question, in a pane that shares its place with the check's picture (a check with a
  picture opens on it; one press shows the record). Leaving a problem no longer loses the answers:
  opened again within two weeks, the case carries on where it stopped, with a person's answers filled
  in and today's evidence asked again. **History**, a new view of Troubleshoot's first page, lists
  every case of the robot, newest first, with what was found; a closed case can be opened again if the
  problem came back. The record collects until the case is closed, the list is opened again, or an
  hour passes with nothing done. It lives beside the runs on this laptop (`runs/data`), is never
  committed, and is not among what Share logs sends: a note is a person's own words. *Checked in a
  browser at both sizes, light and dark, with made-up entries; not yet used on a robot.*
- **465. What the robot is doing, beside the question.** Three more panes share the place beside the
  question with the check's picture and the record. **Live** draws the last minute of four numbers,
  kept by the page as they arrive: battery, steering error, wheel speed error (in ft/s) and motor
  temperature, a line a module. Every line is quiet but the worst one, which is inked and named in
  words with the lowest or highest value of the minute, so nothing rides on color. What the live
  watch flags now is listed above the graphs, and a flag that one of the problem's checks reads is
  marked. If the robot drops, the minute before it stays on the page, with how old it is. A
  disabled robot is told nothing, so the two error graphs say that and how to get a reading.
  **Messages** is the first page's list of what the robot keeps reporting; its count shows on the
  button and is marked while one is still happening. **Match log** is the timeline (decision 440) of
  the newest log this laptop has from the robot: commands, motors, buttons and problems on one
  clock. *Checked in a browser at both sizes, light and dark, with made-up numbers, messages and a
  made-up log, and Live and Messages against the simulated robot, disabled and enabled; not yet
  seen with a real robot connected.*
- **466. Evidence the tool already had reaches the check it belongs to.** Eight checks read a config
  finding or a Driver Station log finding they didn't before: a mechanism in the current budget, a
  stall in the log, an offset out of range, a setpoint a motor can't reach, the gyro findings, a
  crash in the log. Five checks are new, each a question the files or the logs can answer (222 checks
  now): the steering current limit is 15 A or more; the drive limit and ramp let the robot launch;
  the wheels reach the speed they are told; the gear ratios and motors in the files are real ones;
  the robot code kept running. A warning from the network check used to say nothing on a check: it
  now suggests No and shows the warning, and a person still gives the answer. When the robot's files
  have an error that no check of the open problem asks about, the problem's head names it, with a
  button to the Config tab.
- **467. A fix from the check.** When a config finding answers a check No and the finding has its own
  change, "Preview the fix" sits in the box that names the finding. It opens the usual preview and
  nothing is written until Write; then the files are read again and the check is asked again. A
  finding that is fixed by hand shows its instruction in the same place. Eleven checks whose cause is
  a true or false setting (a drive or steering motor inverted, an absolute encoder inverted, the gyro
  inverted) show a small table, a row a setting and a column a module; each button shows what the
  files have now, and pressing one previews flipping that one value. Every change is on the case's
  record with a button that puts it back. The question's buttons now stay in view under its text at
  any window size, and a "More below" word shows while the text runs on under them.
- **468. A test made for a case suggests its check's answer.** A run made while the case is open, for
  the check that asked for it, suggests Yes when it found nothing wrong and No with what it found. A
  run from before the case, or one in doubt, says nothing. Coming back to the Troubleshoot tab asks
  the evidence again: a person's answers stay, and a check only the tool had answered takes what the
  tool says now. *466 to 468 were checked in a browser at both sizes, light and dark, on a scratch
  copy of one robot's settings: a fix previewed and written, a setting flipped, the record of each.
  Not yet used on a robot.*
- **469. The catalog's wording, checked against today's sources.** Every check was read against the
  radio maker's releases page, the 2026 game manual, REV's and PhotonVision's documents, YAGSL's
  source and this tool's own thresholds. What changed:
  - *Radio firmware:* 1.3.0 was 2025's minimum. The 2026 events required 2.0.0 or newer and their
    kiosk 2.0.1; the checks now ask for 2.0.1 or newer.
  - *Frame isolation:* the manual's check (R611 in 2026) is more than 120 ohms, not 3 kilohms, and a
    motor controller with a metal case may sit on the frame. The usual touch is a nicked wire, or a
    camera, light or sensor with a grounded case.
  - *A wheel's speed sign:* asked on blocks it could never fail, because a brushless motor's encoder
    counts with its own motor. Both checks moved to the floor, where a wheel pointed 180 degrees off
    (or with its drive inverted) is dragged backward by the other three.
  - *Heading control:* the question's Yes was the fault. It now asks whether the robot holds its
    heading, so Yes is good, like every other check.
  - *The camera:* a wrong camera name and a version mismatch are not silent. PhotonLib says so in the
    Driver Station's messages, and a mismatch stops the robot code; the checks quote the words.
  - *CAN:* a meter reading about 120 ohms means it sees one end only, which a break in the chain
    gives as well as a missing terminator. A SPARK's light going red then yellow is a CAN fault.
  - *Brownout:* 6.3 V on a roboRIO 1, about 6.75 V on a roboRIO 2. *SPARK firmware:* the code's year
    (26.x for 2026 code, 27.x for 2027). *Sticks:* YAGSL's input stream cubes; it does not square.
  - *2027 names* beside the 2026 ones a fix names (gyroInvert, gyro.type, statorCurrentLimit).
  - *Questions with no measure* got one: under 70 degrees C, under 5% of packets lost and a trip
    under 20 ms, a rise under 120 ms, a paint-pen line across the pinion, calipers on the tread.
  - The breaker check also reads the current budget (decision 338): a start that could sag under the
    floor answers it No, with the budget's own line as the evidence.
- **470. The network check's radio firmware line** warns below 2.0.0 (it was 1.3.0), and says what the
  2026 events required. A radio on 1.3.x, fine until now, shows a warning.
- **471. Steering on the absolute encoder is no longer offered.** With YAGSL 2026 a SPARK refuses the
  switch: YAGSL sends each module's offset in degrees, and a SPARK takes 0 to 1 of a turn. This tool's
  library catches the refusal and goes back to the motor encoder; without the library the robot code
  stops at startup. The config check used to answer a steering factor of 360 by asking for
  steerFeedback "absolute", the very pair that is refused. It now flags any factor of 360 on 2026
  code and its fix sets the factor back to 0. The finding for steering on the motor encoder offers
  encoder auto-sync only, and the lesson says the same. *Tried on scratch copies of both robots'
  settings; nothing here has run on a robot.*
- **472. The tool's No is evidence, not a verdict.** A check the tool answered No could only be fixed
  or left: the walk-through stopped there. A setting can differ on purpose (one drive motor inverted
  because of how it is mounted), and then four problems stopped at the same check. "Not the cause
  here: go on" passes the check as a person's call. The path says "your call", the record says the
  tool flagged it and a person marked it not the cause, and it stays passed when the problem is
  opened again, until the check is asked again.

## Closing gaps (2026-12-26, decisions 473 and 474)

Asked what gaps were left, the answer came in two kinds: what needs a robot (the list below, unchanged)
and what did not. Two of the second kind are closed here, with one correction.

- **473. A robot with no match log still has a timeline.** The timeline and Troubleshoot's Match log
  pane said "No logs to read yet" for a robot whose roboRIO keeps no match log, the robot that needs
  them most. They now draw the Driver Station's own session with that robot: disabled, auto and teleop
  on one clock; the battery, the roboRIO's CPU, CAN bus use, lost packets and trip time as strips; and
  every drop, freeze, brownout, error and warning as a mark that says when it came and where it was
  read. It says what it is (the Driver Station's session, not the robot's log) and what it cannot
  show: commands, motors and buttons. After the match lists the same sessions under Timeline, and its
  other views still say a Driver Station log has none of what they draw. A robot's own match log wins
  whenever there is one. *Checked in a browser at both sizes, light and dark, against the real
  sessions of the roboRIO 1 robot on this laptop.*
- **474. A freeze as one of Sloth Tune's own tests starts or ends is the test's, not the robot's.** The
  7.70 s spacing was not a timer on the robot. It is how long the steering test records (7.70 s, the
  middle of 170 saved runs; the drive speed test records 6.20 s, and a 6.2 s spacing was in the
  sessions too). A wheel test changes how fast the motor controllers report as it starts and puts
  that back as it ends. Each is a blocking call to all eight controllers and the loop waits for it:
  about 70 ms, once before the test's clock starts and once after its motors have stopped. Lined up
  against when each saved run started, 361 of the 520 freezes while enabled (69%) land in those two
  moments: 50 at a start and 311 at an end. Those are now left out of the finding and its count, said
  in one sentence beside it, and drawn on the timeline as a test row with a note at each, not a
  problem. A session whose only freezes are those says so as a note. When the freezes that are left
  still keep a rhythm as long as a test records, the finding says they are most likely tests this
  laptop has no saved run for, in place of "something on a timer". It is expected and it does not
  happen in a match: no test runs in one. 159 freezes while enabled are left (75 of 60 ms, 39 of
  80 ms, 45 of 100 ms or more). Those are the robot's own, and `LoopFreeze` on the robot is what will
  name them. *Measured on the real sessions and the real saved runs with scripts that print counts
  only. The cause is read from the code and the timing, not yet watched on a robot.*
- **A correction to 466.** The Driver Station log's "stall" is the robot program freezing, never a
  motor. 466 had made it evidence on two motor checks ("Motors cool, no stalls" and "No jams, stall
  time 0"), so a frozen loop suggested No to a question about a jammed motor. It now reaches the check
  it answers: "No loop overruns", under "Jerky: lurches, hesitates, or stops and goes".

Looked up again on 2026-12-26 and still not published: WPILib's final 2027 date, and how PhotonVision
handles the new zero point. REV's documentation says its status logger starts with the first REVLib device
and writes to the roboRIO when there is no USB stick, which is what filled the roboRIO 1 robot
(decision 458 turns it off there).

## Through the night (2026-12-26 to 2027-01-01, decisions 475 to 771)

Asked to keep looking for gaps through the night, the laptop's real data was swept four ways: every
saved run opened (419), every Troubleshoot problem opened three times (37), every tab and view pressed
in a browser (15 tabs, 74 view changes), and every line the robots said to the Driver Station (48
sessions). Two sweeps came back clean. Two found gaps.

- **475. A run on one module counts for that module.** A steering test on one module is saved with the
  module's short name ("FL") while the files name it in full ("frontleft"). The two were compared
  as written, so 30 one-module runs (23 on a real robot) were left out of that module's own history,
  what they found was not filed under the module, and three runs made the history fail without
  saying so. A module is now matched the way the robot matches it: by its full name or its short
  one, any case, and "all" in any case is the whole robot. What judging a run again found is also
  kept when the summaries' format changes: opening a problem had been judging up to ten old runs
  again on each visit (about a second) until all were done, every time the format moved. *Measured
  on the real runs: 244 keep what was found with nothing judged again, none breaks the history, and
  the 30 now name their module.*
- **476. What the robot said in words is a finding.** With the standard Driver Station's logs, a robot
  code crash was never a finding: only the 2027 Driver Station's log was read for one. And the
  libraries' plainest lines were kept by the Driver Station and read by nothing. They are now read,
  each by the library's own wording (checked against the libraries themselves, not only the logs):
  - the robot code crashed, as it started or while running, with the error and the first line of the
    robot's own code in it (WPILib);
  - a motor controller didn't answer when the code sent its settings, by CAN ID (REVLib, YAGSL);
  - the code makes a SPARK MAX where the controller is another kind, or the other way (REVLib);
  - a motor controller dropped off the CAN bus (Sloth Tune's own motor check on the robot);
  - the Canandgyro didn't take its settings (Redux);
  - the camera computer wasn't found, a camera's name doesn't match, or PhotonLib and PhotonVision
    are different versions (PhotonLib);
  - one of the roboRIO's own power rails faulted; the Driver Station laptop fell behind; the code
    read a button no controller had.

  Each is a line in the link check, evidence on the Troubleshoot check that asks about it (16
  checks; a crash answers No, the rest suggest it), and a trouble in After the match with its causes,
  followed from session to session. None of them ever says "fine": a robot that said nothing has
  proved nothing. What is said once in passing is left out: a camera computer still booting (under
  90 s), a controller plugged in late (under 5 s), the Driver Station falling behind as it starts
  (under 5 times), and one late answer from a controller is a line to read, not a warning. REVLib
  also calls a controller it cannot hear at all "not a SPARK MAX": that one is reported as the
  controller that didn't answer, never as a wrong kind. *Measured on the 48 real sessions with
  messages: a crash in 12, a wrong kind in 7, no answer in 8 (a warning in 2), off the bus in 1, the
  gyro in 3, a missing button in 4, a slow laptop in 2. The camera's name and version lines and a rail
  fault have not been seen in a real session; their wording is from the libraries.*

  What it showed about the roboRIO 1 robot, to check when it is back: REVLib said in seven sessions
  that its four drive controllers are not SPARK MAXes while they answered normally, so they are SPARK
  Flexes; and in its last session five controllers dropped off the CAN bus together and six did not
  answer as the code started.
- **477. The robot's own match log is read for the same words.** The laptop in the pit pulls the
  robot's logs after a match and usually never ran its Driver Station, so none of 476 was there for
  it. A match log keeps what the robot code printed (AdvantageKit's console), and the same reader now
  reads it. After the match takes a match's own console when this laptop has no Driver Station log
  that heard those words. Troubleshoot's checks from the robot's last log were only the radio and a
  restart: they now also say a controller off the CAN bus (from the log's own motor rows, which see
  every drop, before the console), a controller that didn't answer or is another kind, the gyro's
  settings, and the camera, as evidence on the same 12 checks. Three things stay the Driver
  Station's alone: the error behind a crash (the log stops before those words are written), the
  roboRIO's rail faults, and the laptop falling behind. One limit is the log's own: it keeps a value
  only when it changes, so a line printed again word for word is kept once. A count from a match log
  is the least it was said, and a warning that only repeats (no camera computer, a button no
  controller has) seldom reaches the limits above. The page says so beside each. The simulator's
  console is not read. *Not measured: no real match log with console lines is on this laptop. Tested
  on logs written the way AdvantageKit writes them. Whether REVLib's lines are printed to the
  console as well as sent to the Driver Station is not known: the first log off a robot says.*
- **478. The roboRIO's own count of the times it lost the Driver Station.** A roboRIO that stops
  hearing the Driver Station while enabled switches every motor off until it hears it again, and
  counts it. The Driver Station shows the count on its CAN/Power tab (Comms Faults) and writes a line
  in its log when it changes. Nothing read that line: a lost link was only what the log's own
  numbers showed, 60 ms or more with nothing from the robot. The count is now a line in the link
  check, evidence on the three checks that ask whether the link is steady (it outranks "no packets
  lost"), and a trouble in After the match, where the match log's own count (decision 434) is the
  same trouble and is never counted twice. Each timeout says what the log shows beside it: a drop, a
  burst of lost packets too short to be a drop, the Driver Station saying it fell behind, or
  nothing. *Measured on the real sessions: the count went up 28 times in 8 sessions, every time with
  the robot enabled. The log's drop finder saw 5 of those 24 moments. 14 more came with a burst of
  lost packets (16% or more somewhere in the 2 s before: true of 75% of the timeouts and of 13% of
  any other enabled 2 s), and 5 with nothing. The laptop's CPU and the roboRIO's were no higher than
  usual at those moments. So on those days the robot twitched from short bursts of loss on the
  link, not from a busy laptop.*
- **479. Emergency stops are read.** The Driver Station writes a line each time its space bar E-stops
  the robot, and a match log has the Driver Station's own E-stop signal. Nothing read either, so After
  the match never said a robot had been E-stopped. It is now a trouble there ("The robot was
  E-stopped", a CHECK: something to ask about, not a part to repair), a line in the link check, and
  an event in a match log's list, from whichever log has it and never counted twice. Connected, the
  robot also says whether it is E-stopped right now, and that answers the first check of "Code runs,
  but it won't enable": E-stopped is the tool's No with the fix; any other mode is a suggested Yes.
  It is a new kind of evidence, what the robot says right now, and it comes before a warning from an
  older log on the same check. *Measured on the real sessions: 15 presses in 10 of 48 sessions, every
  one the space bar, every one with the robot enabled. An E-stop in an older session is not put on
  that check: it says nothing about the robot now. The 2027 FIRST Driver Station's log is not read
  for this: no real one to check the reading against.*
- **480. The battery at rest, read from the robot.** Four problems ask "Is the battery
  at 12.5 V or more at rest?" and none had evidence. Connected and disabled, the robot's battery
  voltage now suggests the answer, with the reading. A low reading only suggests No: a battery just
  worked reads low for a while. Nothing while enabled, and a simulated battery is not read.
- **481. What clears an E-stop.** The live banner (decision 202) says Restart Robot Code; Troubleshoot's
  check and the status lights said to reboot the roboRIO, and so does WPILib's Driver Station page.
  *The real sessions: after 7 of the 15 E-stops the robot was enabled again in the same session, six
  of them 18 to 55 s after the stop, and the roboRIO was never quiet for more than 0.4 s in between.
  It did not reboot.* The check, the status lights and the new lines now say one thing: restart the
  robot code; if it stays E-stopped, reboot the roboRIO. **Not changed, for Stuart to decide:** the
  Robot modes lesson, its drawing, and whatever of the quiz and the course unit follows it still say
  a reboot is the only way out. They are course material that the team manager shows too.
- **482. The Driver Station's own reading of its laptop.** Every 10 s the Driver Station writes its
  laptop's CPU and battery in its log, and nothing read it. A battery number that falls is a laptop
  off its charger: on battery, Windows can slow the laptop and let its Wi-Fi adapter save power, and
  both make the link worse. The link check now says so. It is a note, and a warning only when the
  battery fell under 30%, or when the same session also shows the roboRIO losing the Driver Station
  while enabled or the Driver Station falling behind: every match at an event is driven on the
  laptop's battery, so on battery alone is no trouble. Plugged in is never called fine: that says
  nothing of the laptop's settings. A laptop whose CPU read 85% or more for half the session is a
  warning too. The battery warning answers Troubleshoot's "Is Windows kept from pausing the network
  adapter?", which had no evidence; the busy laptop answers the link check of a jerky robot; and
  After the match lists "The Driver Station laptop ran on battery".
  *The real sessions: 29 of 48 have a minute or more of readings. The battery fell in five (45% to
  25%, 39% to 29%, 63% to 54%, 53% to 45%, 35% to 32%), and three of those are warnings. The CPU
  read 91% or more for half of one session, the one where the Driver Station said 20 times that it
  was not keeping up. In the two on-battery sessions with the robot enabled (345 s) the roboRIO lost
  the Driver Station 1.39 times per enabled minute, against 0.40 in the eleven where the number rose
  (3036 s). Two sessions: a lead, not proof.*
- **483. The brownout flag as the robot is switched off is not a brownout.** The roboRIO raises its
  brownout flag when its input voltage falls too low, and that also happens as its power is switched
  off: the last packets the Driver Station hears can carry the flag. The link check called that
  "Browned out 1 time", a failed battery, and three Troubleshoot checks answered "not fine" from it.
  A run of the flag is now the robot being switched off when the robot was not enabled in the 2 s
  before it, it lasted a second at most, and the robot is not heard again for 5 s after it (or the
  log ends). It is not counted, the voltage read as the power went is not the battery's lowest, and
  the timeline shows it as a note. A brownout while driving is one whatever follows: a robot that
  browns out and then dies lost its power under load.
  *The real sessions: the flag is in two of 48, and both are this: disabled, one last reading near
  9.4 V (the flag for 0.02 s and 0.24 s), and the robot never heard again. No session has a brownout
  while driving. One session's "lowest 9.44 V" is now 11.48 V.* Not changed: the FIRST Driver
  Station's log (2027) counts its flag as before; there is no real log yet to check the rule against.
- **484. A short gap as the link comes up is not a dropped link.** In the first seconds after the
  Driver Station first hears a robot it misses it for a moment, now and then, and each was counted as
  a dropped link. A gap is now the link coming up when it began within 5 s of the robot first being
  heard (at the start of the log, or after 5 s or more of nothing), the robot was not enabled in the
  second before it, and it was shorter than half a second. It is not counted, the link check says how many it left out, and
  the timeline shows each as a note. A gap with the robot enabled, a long one, or a later one is a
  dropped link as before.
  *The real sessions: 13 of the 96 dropped links are these, in 5 of the 24 sessions that heard a
  robot: 6.5 a minute in those first 5 s against 0.34 a minute in the rest of the time, 19 times as
  often. The newest session read "The link to the robot dropped 5 times": all five in its first
  3.4 s, the robot disabled, none longer than 0.1 s. It now reads "No dropped link", and After the
  match's "The Driver Station lost the robot" goes from "again" to "gone lately" for that robot.*
  Not changed: the FIRST Driver Station's log (2027), for the same reason as 483. **For Stuart to
  decide:** 85 of the 96 are shorter than a quarter second and 68 of those came with the robot
  disabled, yet After the match lists every one under a red "The Driver Station lost the robot". A
  row that is red only when one came with the robot enabled would be truer. *Done in 635.*
- **485. REVLib's "timed out while waiting for Period Status" is a controller off the bus.** REVLib
  prints "timed out while waiting for ..." for two different things. As the code sets a controller
  up ("Set parameter ID", "Persist Parameters", "Unable to retrieve SPARK firmware version") it is
  a setting that wasn't taken. "Period Status" (also "Frame Mgr: Period Status") is a report the
  controller sends by itself: the code read a value and the report that carries it had not come.
  Decision 476 read both as "didn't answer when sent its settings". They are now told apart. When
  Sloth Tune's motor check said a controller dropped within 10 s of REVLib's first line, it is
  that drop: the drop's own line says REVLib said so too, and for how long. For a controller that
  never answered its settings it is that controller, said in that line. Else it is its own finding,
  "stopped reporting on the CAN bus", a warning from 3 different seconds of it, with its own causes
  in After the match (a loose CAN plug, the controller restarting as its power dips, old firmware)
  and the Troubleshoot checks a dropped controller answers. Controllers the motor check said dropped
  within 2 s of each other are now called one cause, with what they share to look at.
  *The real sessions: in one, five controllers dropped mid-drive at 23 s and REVLib printed the
  line for five CAN IDs from 23 s to the end, 60 s later. After the match showed that as a second
  trouble, "Didn't answer when sent its settings", 61 times, with a setting's causes. It is now the
  one row, and its text says they dropped in the same moment and were still gone 60 s later. The
  robot's loop also froze for 540 ms in the half second before the motor check said so. Seven
  other sessions have the line once, for one controller, in the first second: a note, as before.*
- **486. A session where the robot code never finished starting is the one to read.** The link
  check, Troubleshoot and After the match all skipped a session with no robot mode in any record,
  as one that "never heard the robot". But the roboRIO answers before the robot code does, and
  sends its battery reading with or without code. A session where a real roboRIO answered for 30 s
  or more and the code never reported is now read: the link check fails with "The robot code never
  finished starting", and says what the libraries said meanwhile; Troubleshoot's "Communications,
  but no robot code" has its first check answered; After the match has it as a session with a red
  row; the timeline marks the time. A start that took 30 s or more and then reported is a warning.
  A session where the code crashed as it started is read by the link check too (it was skipped
  the same way). A simulator is told apart by its battery reading one number all session.
  *The real sessions: from the roboRIO's first answer to the code's first report took 10 to 17 s
  in 30 starts. In the newest session it never came: 260 s, the code setting up four controllers
  that didn't answer (the ones that had dropped two minutes before), until the robot was switched
  off. The tool showed the session before it. Fourteen sessions of about 15 s on another day are
  one crash loop: the Driver Station began a new log each time the code started. Five sessions are
  the simulator: 12.0 V in every record.* **For Stuart to decide:** those fourteen are read by the
  link check when one is the newest, but are not rows in After the match (fourteen rows would bury
  the rest). A crash loop folded into the session after it would show there.
- **487. The library not answering is not the library not being there.** A robot's NetworkTables
  answer as soon as its program starts; Sloth Tune's library starts when the robot code makes it,
  seconds later, and never in code that is stuck starting. Connecting in between waited 6 s, gave a
  read-only connection, and said "this robot code doesn't have Sloth Tune's library in it ... deploy
  the robot with it", and went on saying so after the code had started. A read-only connection now
  says the library isn't running, and the three things that can be: code still starting, code stuck
  starting (the Driver Station shows No Robot Code), code deployed without it. It says so as it
  connects, not only when a button is refused. It watches for the library, and says when it has
  started and to connect again. A connection that was asked to be read-only says that.
  *The real sessions: in the 260 s session of decision 486 the robot's messages show this tool
  connecting twice, at 48 s and 99 s. Both times it will have said to deploy the library, to a
  robot whose code had the library and could not finish starting.* **For Stuart to decide:** when
  the library starts, the page could connect again by itself. Not done: it changes how the
  connection behaves, and it has only been run against a stand-in robot.
- **488. The library's own word for what it costs each loop is read.** The robot library times its
  own call in every loop and says so in the Driver Station's messages when five seconds of it
  averaged over 10 ms, half of the robot's 20 ms (decision 221). Nothing read that line. The link
  check's overrun line told the team to look in the robot code for a print, a file read or a motor
  set up while enabled. Now the reader takes the line as a finding of its own: how much of the loop
  the library took, how many times it said so, its three biggest parts, and that the time is this
  tool's and not the robot code's. The overrun line points at it first, and gives overruns as so
  many a minute (a count means little without how long the code ran). After the match has a row
  for it, counted by session, so the session after a deploy shows whether it has gone; Troubleshoot's
  loop check takes it as evidence. Two things about the line itself: in every session the library
  also said 21 to 31 ms once, in the first five seconds after the code started, when everything is
  read once with the robot disabled. That is a start, not a running cost, and saying it used up the
  minute in which the next report could have been said. The library no longer says it, and the
  reader leaves it out of what older libraries said.
  *The real sessions: 1,509 overruns in the 24 sessions where code ran for a while, 1 to 22 a
  minute in each. The robot's own timing named `robotPeriodic()` as the slow step in 99% of them
  and the command scheduler in 4, so the time went to what runs beside the scheduler: this
  library's call and the vision update. The library said 10.0 to 12.1 ms a loop, 27 times in 8
  sessions (all on 12-05, the day decision 221 was deployed), most in motor data (about 3 ms), the
  motor guard (2 ms) and AdvantageKit (2 ms). Decision 318 moved those slow reads to ten times a
  second; that library has not run on a robot yet. Sessions from before the line existed overran
  as often, so the library's 10 ms is not the whole of it.* **For Stuart to decide:** every session
  overruns, so the overrun line warns every time. A rate below which it stays quiet should come
  from the first robot day with the newer library, not from these sessions.
- **489. Late loops are counted under whose time they were.** The saved logs cannot say why a loop
  ran late: the robot's own timing stops at `robotPeriodic()`, and what runs in it is the command
  scheduler, this library's call, the vision update, and Java's garbage collector stopping all of
  them. The library already measures, for every loop, how long it took from one of its calls to the
  next, how long its own call took, and how long the garbage collector ran. It spoke only for a
  loop of 60 ms or more (`LoopFreeze`). It now counts every loop of 30 ms or more while enabled
  (`LateLoops`), each under whatever took half or more of its extra time: garbage collection, its
  own call beyond what that call usually takes, or the robot's other code. For each enabled minute
  with three or more it says one line in the Driver Station's messages. The reader takes that line
  as a finding that names the biggest of the three when it has half or more, with what to do for
  that one; the overrun line points at it; After the match has a row for each cause, counted in
  late loops; Troubleshoot's loop check takes it as evidence.
  *Not run on a robot: no saved session has the line. The class has its own Java tests and both
  ends of the line are held together by a test. Its limit is 30 ms and not WPILib's 20: the
  library's call sits in the middle of the loop, so a step before it that takes a few ms more one
  loop than the last moves it without the loop being late. About two thirds of the real overruns
  were 30 ms or more.* **For Stuart to decide:** it adds one line a minute to the Driver Station's
  messages on a robot that has three or more late loops a minute, which the roboRIO 1 robot's
  overruns say it had in most sessions. If that is too much talk, it can say it once every five
  minutes.
- **490. A controller that rebooted is read, and tied to a drop beside it.** Sloth Tune's motor
  check on the robot says three things about a controller's wiring: it dropped off the CAN bus, it
  is back, and it rebooted (REVLib's own flag for a controller that restarted, which it does when
  its power drops out). A session's log was read for the first only. A CAN cable that comes loose
  does not restart a controller, so a controller that rebooted and stayed on the bus while others
  dropped says power was part of it. The reader now takes the line. It is a finding of its own,
  naming the controller and how often. The finding about a drop says to check that controller's
  power first when it rebooted within five seconds before the others dropped. After the match counts it in the
  row a match log makes for a reboot, and not twice when the match log shows it itself.
  Troubleshoot's "cuts out" takes it as evidence for its two power-connection checks. The robot's
  last log now says a reboot from its own motor rows too, as it does a drop.
  *The flag is read ten times a second and a drop is said once its reads time out, so the order of
  the two lines is not proof of which came first: the words say power was part of it, not that it
  began with power. Not checked on a real match log.* **Corrected by 492.** As first written, this
  read the one saved session that has the line (the roboRIO 1 robot's last driven one) as a
  controller losing power half a second before five dropped, and said to start with its power.
  That line was a false reading. No saved session has a real one.
- **491. Nothing is sent to a controller that has just rebooted.** In that same session the robot's
  loop froze for 0.49 s, in the loop where the motor check handled what it took for a reboot (492:
  it was not one, and the controller was already off the bus). Handling it means
  clearing the controller's reset flag and sending its current limit again, because a controller
  comes back with only what its flash holds. REVLib's own documentation says a settings call waits
  for the controller's answer and retries a setting up to five times. Sent to a controller that
  has stopped answering again, that is every one of those waits inside the robot's loop, and a
  loose power lead restarts a controller over and over. The motor check now sends a controller no
  setting until it has stayed on the bus for one second after its last reboot. (REVLib goes on
  handing out a controller's last status frame for half a second after it stops, so by then one
  that dropped again is known to be gone, and a controller that is gone is not sent to.) The cost:
  a limit the motor check had lowered comes back one second after a reboot, not at once.
  *Not proven to be what froze that loop. REVLib prints a line when a settings call times out, and
  that session has none for this controller, so the freeze may have been REVLib's own or the robot
  code's. The change stands on REVLib's documented behavior. Three Java tests: held for a second,
  never sent to one that dropped, left alone while it keeps restarting. Not run on a robot.*
  **For Stuart to decide:** keep it (recommended), or put the send back to at once.
- **492. A reboot said as the controller itself drops is not a reboot.** This corrects 490. In the
  roboRIO 1 robot's last driven session the motor check said a mechanism's controller had rebooted,
  and half a second later that it and four more had dropped off the bus. Two things in the same
  log say the reboot never happened. The Driver Station's own records, every 20 ms, show the CAN
  bus load fall from about 50% to about 25% and the power distribution hub's readings stop
  changing 0.4 s before the line: the devices had already gone. And REVLib said that controller's
  fault report had timed out in the same instant the motor check said it had rebooted, where a
  controller that had just restarted would have just sent one. The library had read the reset
  flag from a report that was no longer there. REVLib goes on handing out a controller's main
  report for half a second after it stops; its fault report comes less often and times out up to
  a quarter second sooner. In between, the controller still counts as there and its flags are not
  its own. The library now reads no fault or warning flag without the fault report in hand: the
  reboot, low supply, the remembered faults, and the drive motors' words. The readers no longer
  count a reboot said within two seconds before the same controller drops, in a Driver Station log
  or a match log: every robot still carrying the older library says it that way. The finding about
  the drop says the line was there and why it is not counted.
  *The five drops of that session read again as what they were. The hub went with them, and its
  readings were still stuck at the same numbers all through the next session: six devices off the
  bus in one instant is one break in the CAN wiring, not a power fault. Not run on a robot: the
  guard is the call the library already uses at startup, and step 4 below checks that a real
  reboot is still seen.*
- **493. The power distribution hub going off the CAN bus, read from the Driver Station's own
  records.** The Driver Station logs the hub's 24 channel currents every 20 ms, and the roboRIO
  gets them from the hub over CAN. While current flows they never read the same for long: in 48
  saved sessions, 0.2 s at most, except the two of decision 492, where one row repeats from
  22.9 s to the end of that session and all through the next. So the same row for two seconds,
  with 2 A or more in a channel and the roboRIO itself still heard (its battery, CPU and CAN
  load readings still moving), is the roboRIO repeating the hub's last report: the hub is off
  the bus. A session that has it gets a finding with when it went, whether it came back, and the
  CAN bus load before and after when that fell too. After the match gets a row, "The PDH went
  off the CAN bus", and Troubleshoot's CAN plug check takes it as evidence. It needs no word
  from the robot code, so it also reads sessions where the code never started and robots with
  no Sloth Tune library. And it settles power against wiring: the hub has power whenever the
  roboRIO does, so controllers the motor check says dropped within five seconds of it get one
  more sentence, that this was one break in the CAN wiring and not their power.
  *Only those two sessions have it, out of 48; the other 46 read as before. A row of zeros, or
  under 2 A, says nothing either way: a robot sitting disabled can't show it. Not read from a
  match log yet.*
- **494. Controllers that dropped together, placed along the CAN cable.** After the match's "Where
  to look" named the plug before the first controller that dropped, but it took the first by
  name, not the first along the cable. It said nothing of controllers past that one which stayed
  on the bus, nor that nobody had confirmed the map's order. And a robot with only Driver
  Station sessions on this laptop got no map at all. It now reads the map's chain the way the
  Wiring tab does: a break silences everything past it and nothing before it. Every controller
  from one point to the far end: the cable before the first of them. One alone, with others past
  it still heard: its own plugs, or its power. Others past the first that stayed: either the
  map's order is wrong or it was not one break. When the hub went off the bus with them (493) it
  was one break, so it is the order that is wrong, and the line says which side of the break
  each device must be on; the power wires are then left off the list. A map nobody has
  confirmed is called a guess, with the one-plug check named as the proof.
  *On the roboRIO 1 robot's session, with no saved map (so the default order, by CAN ID), five
  controllers that order puts among the ones that dropped stayed on the bus: the line reads that
  the order can't be right, and to follow the cable from the roboRIO to the first of those that
  dropped. Not checked against that robot's real cable.*
- **495. Controllers that dropped while the power distribution hub stayed on the bus.** The other
  half of 493. With current flowing the hub's row never repeats for long, and a controller is
  only called gone after half a second of silence. So rows that kept changing all through the
  five seconds each side of a drop say the roboRIO never stopped hearing the hub: the CAN cable
  from the roboRIO to the hub was whole. Controllers on that cable did not drop because of it.
  The finding, and After the match's "Where to look", then say to look at their power (with the
  hub ports that feed them), or, if they hang off a branch of their own, at where the branch
  joins. One alone that is last on the cable reads as its own plugs or its power. It says
  nothing when it can't tell: no current flowing, the link down, the hub gone too, or a drop
  within five seconds of either end of the log.
  *No saved session has it: the only one with controllers said to drop is the one where the hub
  went with them. Proved on made-up logs only. It rests on the hub sitting past those
  controllers on the cable, which is what the map has by default and what most robots do; the
  words say so.*
- **496. A blink, or gone for good.** The motor check says when a controller drops off the bus
  and, since it was written, when it is heard again. Only the first line was read, so a
  session's finding could not tell a contact that opens for half a second from a plug that is
  out: two faults, found in two ways. Each dropped controller now carries how many of its drops
  came back and the longest it took, and the finding says which it was: back each time (a plug
  that isn't latched, a wire broken inside its insulation, a crimp that has lost its grip),
  never said back (a plug that is out, a wire broken through), or back at first and then gone
  to the end. After the match's row shows the longest. The time runs from the one line to the
  other; the check calls a controller gone after half a second of silence, so it was off the
  bus about that much longer.
  *The one saved session with drops reads "never said any of them was back": five controllers,
  none back in the minute the session went on. No saved session has a blink: made-up lines
  only.*
- **497. Controllers that didn't answer at startup, with the hub off the bus too.** In the
  session where the robot code never finished starting, the finding listed what a controller
  that doesn't answer can be: no power, a loose CAN plug, an ID that isn't the one the code
  names, a busy bus. In that same session the hub's readings never changed (493): it was off
  the bus before the session began, and it has power whenever the roboRIO does. So the bus
  itself is broken somewhere, and the likeliest place for those controllers is past the break
  with the hub. Both findings (the controllers that didn't answer, and the code that never
  started) now say so, and to look for that break before the controllers' power or IDs.
  *Only when the hub was already off as the session began: one that went off later may have
  gone after the code had started. Read on that one saved session.*
- **498. A Driver Station file that is cut off, has no header yet, or is damaged.** Sloth Tune
  reads the Driver Station's files while the Driver Station may still be writing them, and a
  laptop that dies mid-session leaves whatever had been written. A made-up session cut off at
  every byte showed two faults. A file shorter than its 20-byte header raised an error the
  command line and the timeline did not expect: such a log is now "not a log", as one of
  another version is, and such a messages file has no messages yet. And a messages file whose
  entry length reads negative (a damaged file) was read for ever: the read now ends there.
  *Both files now read at every cut, checked by a test that cuts them at each byte. The 48
  saved sessions read as before.*
- **499. "Communications, but no robot code" asks about the motor controllers first.** On the
  one saved session where the robot code never finished starting, After the match named the
  cause (controllers that didn't answer as the code set them up hold the start), but the
  Troubleshoot problem it opens never asked about it. Its first check, "Is the robot code
  deployed and running?", was answered No from the log, and its fix said to deploy again. The
  code was there: it was waiting. The problem now opens with "Does every motor controller
  answer as the code starts?", answered from the Driver Station's log, and its fix is to get
  them back on the CAN bus and restart the robot code, not to deploy. In a session where the
  code never finished starting and did not crash, the line for controllers that didn't answer
  is now a failure and not a warning, which is what opens the page on that check. The problem
  also shows under "CAN bus and wiring". *Read on that one saved session.*
- **500. What the 2027 Driver Station's beta logs.** AdvantageScope's 2027 beta 2 came with a new
  layout for the FIRST Driver Station's log, and that Driver Station's own beta now logs its
  pings. Sloth Tune said those logs had no CAN use and no pings, and skipped the laptop's battery
  and CPU and the Driver Station's alerts, which they also carry. It now reads all of them, into
  the checks a 2026 log already gets. A dropped link of 2 s or more also says which side of the
  robot's radio it broke on: the radio stopped answering pings too (its power, or the Wi-Fi), or
  the radio kept answering and the robot controller did not (the Ethernet cable between them, or
  the controller's power). A log from an older Driver Station still says what it lacks. *Made-up
  logs only, from the published key names: there is no real 2027 session yet.*
- **501. The timeline reads the 2027 command scheduler.** The timeline's commands came from Sloth
  Tune's robot library, which hooks the 2026 (v2) command scheduler. WPILib's Commands v3 has a
  different one that logs itself, and AdvantageScope's 2027 beta 2 draws it. The timeline now reads
  the same data: every running command under its parent, what it requires, and the default commands,
  from any log that has it, with no Sloth Tune library needed. It can't say how a command ended.
  *Checked on the example log from AdvantageScope's pull request (a simulator's): 164 commands, four
  levels deep. Not yet on a real robot's.*
- **502. What each command cost.** The 2027 command scheduler also times itself and every command,
  each loop. The timeline has a new row for the scheduler's time and a table of the commands by how
  much of the loop they used, with each one's slowest loop a tap away. A loop the commands alone made
  late (20 ms or more) is a mark on the Problems row that names the command. A group's time leaves
  out its steps'. *Needs a robot on Commands v3. Checked on the same example log.*
- **504. "Hide default commands" hides their steps too.** A default command made of steps left the
  steps on the timeline, and in the search for what the problems bunch up under. (503, a graph
  style with a tick for every logged value, was offered and turned down: AdvantageScope has it.)
- **505. After the match opens the right check.** Most of its problems had no way into Troubleshoot.
  Now each one that has a problem there opens it on the check its evidence points at (a controller
  off the bus: the CAN plugs), with what the logs saw beside the question. It answers nothing by
  itself: a log can't see whether a plug is latched.
- **506. "A motor does nothing" asks about the CAN bus first.** It never did, and a controller with
  no power or no CAN is the commonest cause. The logs' own words about it answer the question.
- **507. "Fix the order from this" on a match log's drop.** When the hub left the bus with some
  controllers and the map has others past them that stayed, the map's order is wrong. The live check
  could already put the order right; now the log's row does too, with no robot. Save still asks
  whether someone followed the cable.
- **509. Peashooter printed every tag it saw, every frame.** Taken out of this repo's copy, as it was
  from the other robot's. (A check for too much printing was looked at and not built: none of the 48
  sessions has it.)
- **510. The link check names the part of the loop that runs late.** WPILib lists each part's time after
  a late loop, and only full freezes read it. In the saved sessions robotPeriodic() was the slowest
  part in about 97 of 100 late loops, 30 to 38 ms typically, and the command scheduler hardly ever
  said it ran long. On that robot robotPeriodic() runs the commands and Sloth Tune's own library and
  nothing else, and the commands took under 20 ms, so a third or more of that time was this tool's (it
  measured itself at 10.6 ms a loop then). Run side by side in the simulator, today's library takes 35%
  less than that day's did (319 against 490 microseconds a loop on a laptop), with all that was added
  since. The simulator leaves out what reading real CAN devices costs: the first drive shows that.
- **511. "Please update Radio firmware" can be a false alarm.** The Driver Station said it in five of the
  saved sessions, to a radio with 2.0.1, the newest on Vivid-Hosting's changelog (2026-02-06). The link
  check now reads the radio's version from the same message and says which it is: old, or nothing to do.
- **512. Troubleshoot's stick questions read the robot's code and the last joystick checks.** Whether
  every stick has a deadband was already read from the code for the Joysticks tab, and how far a stick
  rests from center was already measured there, but the four questions about them asked a person.
- **513. A question about the code shows the lines it asks about.** Nine of Troubleshoot's questions are
  answered by reading a few lines of the robot's code: is the forward stick negated, is the heading zeroed
  every loop, does the code set brake mode. Each now shows those lines with their file, line number and
  method. For a stick, its own line comes first, then the lines where the drive uses it. It gives no
  verdict, because one of our robots negates its sticks in Robot.java and the other in Drive.java. Lines
  that are commented out are left out, here and in the deadband checks.
- **514. Every test is rehearsed in the simulator before robot day.** `tools/dev/rehearse.py` builds each
  robot with today's library, starts its simulator, runs every test with the arguments the app sends, and
  reads each result as the app does. It covers both robots and the examples (a lift, a pivot, a two-jointed
  arm, a two-sided shooter and a feeder). On its first night every test ran, but for the few that need
  a part no simulator has (a joystick, a wired sensor, a game piece). The scored maneuvers were the
  one drive test that refused the simulator, so all 25 had only ever run on a floor; they now run in both.
  It finds a test that is broken, not a robot that is: a simulator has no slip, friction or real current.
- **515. An arm's measuring run starts from the volts that were holding it.** Model tuning first looks for
  the volts that hold a mechanism still. A lift's search started from its physics, but an arm's started
  from 0 V, so a heavy arm fell before the search caught it and the run stopped. The robot now reads what
  the arm's own controller was applying as the test takes over, if the arm was still and clear of its stops.
  On 45 made-up arms (0.6 to 3 V of gravity, three frictions, three angles), 19 finished from 0 V and 39
  finish now: every one that needs 2 V or less. The six that don't all need 3 V, and each stops itself.
  *Shown in the simulator and by calculation, not yet on a real arm.*
- **516. Model tuning works on a mechanism that hasn't moved yet.** Which gains apply depends on how the
  code runs its SPARK, and a shooter or arm at rest has only shown "open loop". The tuner measured first,
  so it ended with "nothing to apply" on five of seven mechanisms in the simulator. It now runs its
  before-tuning step test first in that case, which makes the code show its mode. No extra runs.
- **517. An arm's gravity gain is judged right in the simulator.** REV's documentation says kCosRatio turns
  the sensor's units into rotations. REVLib 2026.0.5's simulated SPARK takes the result as degrees, so
  the ratio that is right for the robot adds the whole kCos at every angle there (measured: the same
  volts at 60, 90 and 180 degrees). Model tuning applied such a kCos to the example pivot, and the check
  runs came out worse than the gains it started on. It now leaves kCos alone in the simulator when the
  ratio is right only for the robot, and says that. The example arms use a simulator ratio, so their
  gravity is right in both. *The real SPARK is taken from REV's documentation, not measured.*
- **518. The drive tuners run whole in the simulator, and nothing of it reaches the robot.** The heading
  tune refused the simulator, and Tune everything could never pass "put the robot on the floor", because a
  simulator can't be set to On the floor. Both now go on. Two leaks between the two are closed. A
  simulated tune that stopped was kept to "carry on from" as if it had been on blocks, so carrying on at the
  robot would have put a simulator's gains on it; now it is never kept. A simulated search also
  started from the real robot's saved runs; now it starts from the simulator's own. When every pod shares
  its gains, the end of a tune says so, not "0 of 1 pods".
- **519. The simulator's numbers don't reach the robot by accident.** Connected to the simulator, Save gains
  wrote what was tuned there into the robot's own files without a word, and wheel offsets read from a simulated
  capture could be saved too. A save of the simulator's gains, or of a change that came from a simulator run,
  now says so and has to be answered ("Write them anyway"). Offsets from the simulator or the practice pod are
  refused. Advice from a simulator run can't be tried on a connected robot, and the tuning page opens the
  robot's own last run first. The command line keeps the same rules (`SIM_RUN`, `save --from-sim`).
- **520. The tuner knows how a mechanism's SPARK is run.** Which gains apply depends on it, and two of the
  ways were never seen. REV's names for MAXMotion end in "Control", and the tuner's don't, so every mechanism
  on MAXMotion was tuned as plain Position: no kS, kV, kA, cruise or acceleration. And REVLib 2026.0.5 only
  remembers the mode from `setSetpoint(value, type)`: code that also gives a slot or a feedforward, as an
  arm that holds itself against gravity does, reads "DutyCycle" for ever, so model tuning ended with nothing
  to apply and the live watch never judged its loop. The laptop now takes the mode from the robot's code
  when it uses only one on that SPARK, and the code can say it: `.control(ControlType.kPosition)`.
- **521. A measuring run keeps what the robot said of the mechanism.** Its saved report was read without the
  motor, the mode, kCosRatio or the gains' ranges, so opened later it applied nothing and asked for a
  redeploy that changed nothing. They are now saved with the run.
- **522. The auto-tuners are rehearsed too.** `tools/dev/rehearse.py --tunes` runs each one in the simulator
  through the app's own code, to its end. Its first night found 516 to 521.
- **523. Gravity isn't held up twice.** Code that works out its own feedforward (WPILib's `ArmFeedforward`, a
  saved holding table) hands those volts to the SPARK, which adds its own kG, kCos and kV on top. The tuners
  set those as well, from the model or as the first advice ("Add kG"). Sloth Tune now reads from the code
  whether a mechanism's setpoints carry volts of their own. If they do, it tunes only the feedback gains
  and gives the measured feedforward as numbers for the code.
- **524. How long a tune takes, before it starts.** Average of 3 on three driving levels is nine runs a round,
  and Tune everything has four tuning stages of up to 12 rounds. The start window now adds that up as the
  choices change, from the pace measured on the robot (a drive round every 8 s, a steering round every 9 s) and
  from a whole tune in the simulator.
- **525. Round by round goes past the code's own feedforward.** On an arm that works out its own feedforward,
  the round-by-round tune stopped at round 1 ("Add kV, in its code") and never tried kP. It now tunes kP and
  says at the end which of the code's numbers to check. A flywheel like that, on its speed, counts as done.
- **526. The example two-joint arm gets its speed volts.** Its code gave each joint the volts that hold it and
  none for moving, so it trailed its profile the whole way. A plain position setpoint carries no speed, so
  these go out with the setpoint.
- **527. Judged against what the SPARK was told.** The step test moves the goal along a profile, and most
  mechanisms' code runs a second one behind it. On the example arm that lateness was 28% of the move at every
  kP from 0.008 to 0.088, and it was read as lag, so every tune kept asking for more kP. The robot now records
  the setpoint its SPARK is following, and the reports, the tuners and the graph use that.
- **528. A limit isn't a gain.** When a mechanism falls further behind while its speed stays flat, though its
  gains asked for at least 1 V more, it has hit its current limit, a weak battery or drag. The report says so
  with both speeds, and the round-by-round tune stops and says it instead of raising kP. (Found on the example
  arm: REVLib's simulated SPARK took its motor for stalled, so in the simulator that arm has a higher limit.)
- **529. The line of code that ends the lag.** In plain Position mode REV applies no kV, so a mechanism following
  its own profile has to fall behind before kP moves it. The measuring run and the step test now write the
  `setSetpoint` line with its speed's volts in it, from the measured kV and kS, using the code's own names.
  Put into the example lift and shooter pivot, it took both to every goal on the model's first check. Volts
  for speed alone no longer count as the code's own gravity, so kG and kCos are still tuned on the SPARK.
- **530. The same mistakes, found by reading the code.** The configuration check now reads every mechanism's
  closed loop, registered or not: a profile followed with no volts for its speed, a kV set in a mode that ignores
  it, gravity sent by the code and by the SPARK, and a mode REVLib can't report. Each comes with the change to
  make. What it can't follow in the code it doesn't judge. It finds none in either robot today; it is for the
  code written for the next one.
- **531. A connection that ended could break the next one.** NetworkTables gives a new connection the old one's
  numbers. If anything still held the old one (a page asking for live values during a reconnect), freeing it
  later ended the new one's readers: everything read zero and the robot refused every test as "sent to an
  earlier run of the robot program". The rehearsal found it, going from one robot to the next, and then called
  those refusals a pass. Both are fixed: a connection now lets go of everything when it closes, and a robot that
  refuses every test fails the rehearsal. No saved session shows it, and the app from before the fix, made to
  reconnect to a simulator 15 times with its page's requests running flat out, didn't either: it lets go of the
  old connection first.
- **532. An arm that needs no homing can't be homed.** A mechanism the code calls `.absolute()` could still be
  homed from the command line, wherever it stood: its limits moved off its real ends, and the next test could
  have driven it into a stop. The robot now refuses. (The page never offered it.) A measuring run in a simulator
  without the mechanism's physics now says so, instead of "jammed".
- **533. A mechanism that reads outside its limits is refused before it starts.** The test used to start, stop at
  once and say it "went past its limits", though nothing had moved. It now gives the reading, the limits and the
  three things to look at, with a lost encoder zero among them.
- **534. The troubleshooter asks about an absolute encoder's zero.** "An arm, elevator or shooter doesn't get
  where it's told" passed any absolute encoder at its first question. The next one now holds it against a stop
  and compares its reading, and says why a zero set only in REV Hardware Client doesn't last.
- **535. Tuning one set of gains for every pod says which goals it missed.** It said "0 of 1 pods met every goal"
  on a robot with four. It now says the shared gains don't meet every goal, and names each one missed with what
  it measured, in the tune's last message and in Tune everything's stages.
- **536. A sensor the code never registers is pointed out.** The robot code holds a sensor's port, so bring-up's
  readout can't open it, and an unplugged beam break shows up nowhere. The configuration check now gives the line
  to add. The example feeder had the same gap: its beam is registered now, so the readout has something to read
  in the simulator too.
- **537. A simulator never gives a hold current to save.** With nothing in the rollers it said "holds at 3 A". It
  says there is no piece, and no number from a game-piece test in a simulator can be saved. The rehearsal now runs
  those two tests as well, so no test is left out of it.

The robot-day list has a row for each of 531, 533 and 534, and its notes on the robots' code match the
code again: it still gave both robots NEO 2.0 drives and Peashooter its old mechanisms.

Looked at and left alone, so nobody chases them again:

- A request that lands in the instant of a disconnect can fail inside the app (about 10 in thousands, under a load
  no page makes). The page asks again a tenth of a second later and shows nothing.
- In the simulator, model tuning gives the example lift softer gains than its code has. That is meant:
  REVLib's simulated loop runs every 20 ms, not every 1 ms, and applies kD far too hard, so there the
  tuner leaves kD out and softens kP. It keeps the lift's own gains, as it should.
- The freezes that are left (decision 474) do not come as the robot is enabled: 5 of 159 within 2 s
  of a real enable. (In a Driver Station log the enabled flag also reads false during a freeze, so
  every freeze looks as if an enable follows it. Count only an enable whose last heard record was
  disabled: 28 in 24 sessions.)
- The same log line gives the roboRIO's free memory, and it reads 2 to 3 MB for most of the roboRIO 1
  robot's enabled time. It is not judged: nothing found documents whether that number leaves out
  memory Linux only uses as a file cache, and the freezes do not come more often when it is low (2.2
  a minute against 4.6). A memory check worth trusting would be the robot code's own Java heap,
  logged by the robot library: a decision for Stuart, not built.
- The battery's resistance from a Driver Station log (its voltage against the PDH's total current,
  with the fit the Battery tab uses): the fits ran from 1.6 to 31 milliohms for one robot in one
  afternoon. The two numbers are not aligned in time in that log, and most sessions never draw
  enough current to tell. A match log's fit stays the one to trust.
- The Driver Station log's current for each PDH channel (46 of 48 sessions have it) is still only
  drawn, not judged: comparing a port with its siblings needs the wiring map's PDH ports, and
  neither robot has a map until the one-plug check has run on it.
- The Driver Station log's watchdog flag is never set in the 48 sessions.
- Loop overruns are not the controllers that dropped off the CAN bus: 4 of the 1,509 overruns came
  within a second of a line about a controller not answering, and the session where five dropped
  overran no more often than the others (9 a minute).
- Loop overruns as the first auto starts (a Troubleshoot check with no evidence): none of the 48
  sessions has an autonomous period, so there is nothing to check a reading against.
- A session's two clocks, its messages and its records every 20 ms, agree: 13 of the 15 E-stop lines
  come 0.0 to 0.4 s before the record where the robot stops. In the other two the link was poor and
  the records went on repeating the last thing heard for 3.8 and 7.0 s. So a message can be set
  beside the numbers at its own time, as the timeline does.

- **538. The connection follows what the robot is running.** (Stuart 12-28: yes.) A robot that drops
  already came back on the same connection by itself; the page now says so while it waits, and says when
  the robot is back. Three other cases didn't follow. A read-only connection stayed read-only after the
  library started: it now connects in full by itself. Code that came back without the library, such as a
  deploy from the team's own project, kept a "full" connection whose test buttons sent to nobody: after
  30 s without the library it turns read-only and says why. The real robots take 10 to 17 s to start
  theirs, so a restart never sets it off. A library that speaks another protocol ends the connection
  with the reason. It never happens during a test or a tune, never starts one, and where the robot is
  gets asked again. *Checked against a stand-in robot, not a real one.*
- **539. YAGSL's telemetry on LOW, to be tried on the roboRIO 1 robot.** (Stuart 12-28: yes, on robot day.) On HIGH,
  YAGSL reads and publishes every pod's numbers each loop. In the simulator, two runs of each in turn, LOW took the
  average loop from 1.25 and 1.46 ms to 0.72 and 1.16, and the slowest twentieth from 2.35 and 3.38 ms to 1.19 and
  2.14; the Live tab read the same and a drive test ran. The steps are in ROBOT_DAY.md. The code still says HIGH.
- **540. The late-loop and crash settings of 486, 488 and 489 stay as they are** until real match logs can set them.
  (Stuart 12-28: yes.)
- **541. Keep trying.** Connect gave a robot six seconds to answer, so one still starting up needed the
  button pressed over and over. When nothing answers, **Keep trying** now tries every few seconds until
  the robot does. The button at the top says Stop trying meanwhile, and closing the page ends it.
- **542. The tuned values reach the team's code.** Values are saved in Sloth Tune's copy of a robot's code,
  and the next deploy from the team's repository put the old ones back with nobody told. Utilities, Robot
  code, **Compare settings** lists every setting that differs from any branch of it on this
  laptop, and saves the ticked ones as a patch the team can apply. It only reads their folder. It doesn't
  say which side is right: tried on the real ones it showed our steering gains missing there, and a heading
  gain the team had changed since our last sync. Where a side's Java sets the pods' gains itself, it says
  so: the files' gains aren't what runs there. The rest of the Java isn't compared.
- **543. Look at what is on Peashooter before deploying over it.** The team's branch
  `heading-correction-1745-12/7` (12-10, not merged) turns heading correction on, sets heading kP 0.7 and
  kD 0, and takes out the Java that set the pods' gains, so its files' drive kP of 1 (ours: 0.05) now runs.
  Our copy was synced before that. Which is better is for the robot to say, so nothing was copied; pulling
  and comparing it is first on the robot-day list.
- **544. The other way round: what the robot runs, into this copy.** Compare settings also lists what was last
  pulled off the robot, when it is this robot's, and takes the ticked values from it or from the team's branch
  into this copy, showing the lines before writing them. Two sides written for different YAGSL years are only
  shown: the same name can be in other units.
- **545. A deploy looks before it writes.** `robot deploy` first copies the robot's code off it and keeps the last
  five. It stops and lists what differs when the robot's settings aren't this copy's and weren't put there by this
  laptop's Sloth Tune, or when the robot runs another robot's code; `--replace` deploys anyway. A robot it can't read
  never stops it. Found on the way: a robot whose name has a space in it had its program looked up wrongly, so a pull
  took whichever program came first. *Checked with a made-up robot; a real roboRIO is on the robot-day list.*
- **546. Deploy from the page.** Many steps end in "redeploy", and the page couldn't: a person left for a terminal, or
  for VS Code, whose deploy skips 545's look. **Deploy...** (Utilities, Robot code; three Guide steps; the message after
  Write files) lists what was saved since the last deploy, runs the same look and the same build, and asks before
  replacing settings from elsewhere, with a way to pick which to keep. It won't start while the robot is enabled or a
  test runs, and stops the build if either begins before it writes. A failure is said in words: a compile error with its
  file and line, no robot, a library not on this laptop (it tries once more without the internet), or cut off half way.
  Troubleshoot's record of what was tried lists each deploy. *Checked with stand-in builds, and a real build with no robot
  on; no real robot yet.*
- **547. Put an earlier version back.** When new code misbehaves in the pit, the Deploy dialog lists what the robot ran before
  (545's copies) and puts one back without a build or the internet. It uploads and checks everything before stopping the
  robot's program, then swaps the two, with the commands WPILib's own deploy uses. A copy built with other WPILib or
  vendor library versions is refused: those libraries aren't in the copy, and the program would crash without them. A look
  that finds the version kept already no longer uses up one of the five. *Checked on a made-up roboRIO only.*
- **548. Gains that would be lost.** A gain applied live lasts until the robot code restarts, and a deploy, a reboot from
  Utilities and 547 all restart it. Each now lists the gains the robot runs that no file has, and offers to save them
  first. It compares with what the robot started with, when Sloth Tune was connected then; else with the files, for the
  gains they set. A file changed since the last deploy isn't taken for a change on the robot.
- **549. The robot-day script says why a deploy stopped.** Since 545 a deploy can stop and ask. `robot_day.ps1 -Deploy`
  showed only "failed" and an empty build log. It now shows the reason and the settings, and takes `-Replace`. The
  messages that said to deploy from a terminal name the page's Deploy too, and "Could not connect" has the button.
- **550. The robot's code on a 2027 SystemCore.** Copying the robot's code, the look before a deploy (545) and Put an earlier
  one back (547) knew only a roboRIO's folders and sign-in, so on a 2027 robot every deploy would have gone ahead with nothing
  compared or kept. *Built,* from what WPILib 2027's own deploy plugin does. The robot's sign-in says which controller it has,
  so a 2026 robot with 2027 code picked is named as that. The SystemCore's password is read from WPILib's plugin on the laptop
  each time and is nowhere in Sloth Tune. A copy whose libraries the robot no longer has is refused before anything is touched.
  Checked on a made-up SystemCore and a real SSH server on the laptop, never on a real SystemCore.
- **551. Logs come off a SystemCore.** Pulling them was refused until where it keeps them was known. WPILib 2027's DataLogManager
  says: `logs` on a USB stick, else `/home/systemcore/logs`. *Built,* with the same limits. Deleting old logs there is
  still refused: WPILib keeps room free itself.
- **552. The robot library builds and runs on WPILib 2027's beta.** `tools/dev/port2027.py` makes a 2027 edition from the same
  source the robots use now, in a real 2027 robot project, and runs the library's tests there: all but YAGSL's pass. Two changes
  would have compiled and been dangerous: the deadman button would have moved from the right bumper to Start, and a dead motor
  controller would have looked alive. Both have a test. The robots' own code isn't moved. Recommendation: keep; run it after each
  WPILib or REVLib beta.
- **553. YAGSL 2027's adapter.** YAGSL was written again: gains are volts per rotation instead of duty per degree. Ours keep their
  meaning on the page and in saved runs, and each is turned into what the SPARK needs, checked against YAGSL's own math on its beta
  branches. No YAGSL is published for the beta yet, so its 6 tests are skipped until then, and no swerve robot can move to
  2027 before that. Recommendation: keep, and wait for YAGSL before moving a robot.
- **554. Gains saved in the right units, and small ones kept.** Writing 553 showed that Save on a YAGSL 2027 robot was wrong since
  December 8: a drive kP about 3 times too strong (4 in wheel), any kD 1,000 times too strong, any kI 1,000 times too weak. No robot
  is on 2027, so none got it. For 2026 too, Save kept six decimals: a kI of 0.0000015 was saved as 0.000002, and one under
  0.0000005 as 0. Both are fixed. Recommendation: keep.
- **555. A SPARK that missed its settings is found.** A setting goes to each SPARK over CAN as the robot code starts, and one
  that isn't taken leaves the old value there: one corner steers with no gains, or a limit nobody chose, while every file reads
  right. The robot has always sent what each SPARK says it has, and nothing compared it. Worse, Troubleshoot said "the robot runs
  these files" after comparing only CAN IDs. Now the eight swerve SPARKs' P, I, D, I zone, current limit, ramp and direction are
  compared with the files, and their idle mode and sensor with each other. One that differs is named. All four alike is a
  "maybe": other files on the robot, or code that sets its own. The new check, "Every SPARK took its settings", is in the five
  problems it can cause, and in Run diagnostics. Gains changed live by Sloth Tune are left out. Checked against the roboRIO 1
  robot's code in the simulator: no difference with its own files, and both made-up ones found. *Not run on a robot. On YAGSL
  2027 the corners are compared only with each other: its files are in other units.* Recommendation: keep.
- **556. The match log keeps the settings each SPARK started with.** 555 needs the robot connected, and by then its code has often
  been restarted. The robot now writes what each SPARK said into the match log once, with the startup report (437). After the
  match names a swerve SPARK that started with other settings than the other corners: a warning once, a fault when it is so in two
  logs. Writing it turned up a trap: REVLib hands back a number even when the SPARK never answered, so a controller off the CAN bus
  reads as zeros. The robot now marks the settings whose read ended in an error, and neither check judges those. Checked in the
  simulator: all ten controllers' settings are in the log, and none is marked. *Not run on a robot, so what REVLib gives for a
  SPARK that isn't there is from reading its code. Needs a deploy.* Recommendation: keep.
- **557. Code that doesn't save a SPARK's settings is pointed out.** A SPARK that restarts in a match (a breaker, a loose power
  wire, a brownout) comes back with what its flash holds. Code that sets it up with kNoPersistParameters never put its limit,
  direction or gains there. REV's page [Configuring a SPARK](https://docs.revrobotics.com/revlib/spark/configuring-a-spark) says
  to save as the program starts, and not while it runs, because saving is slow and blocks. The configuration check now names a
  SPARK whose file never saves it, and one saved in a method that runs every loop. Code it can't read plainly gets no row. Both
  robots and the examples already do it right. Recommendation: keep.
- **558. A SPARK with no current limit in the code is pointed out.** With none, a SPARK allows 80 A. REV's own stall test has a NEO
  550 failing in about 2 seconds at that. The brownout budget already counted such a motor at 80 A, and nothing said so. The
  configuration check now names it, with the limit for each motor. A motor the motor guard watches gets no row (the guard holds it
  to its motor's limit), nor does one whose configuration comes from a method or another file. Recommendation: keep.
- **559. Code that waits is pointed out.** `Thread.sleep` or `Timer.delay` in a command stops the whole robot for as long: driving,
  every mechanism, every limit. The configuration check names the file and says what to use instead. A file that starts a thread of
  its own gets no row, because waiting there is fine. Neither robot nor the examples have either mistake. Recommendation: keep.
- **560. A roboRIO port opened twice is an error.** WPILib stops the robot code at startup when two parts of it open one port, and
  a digital sensor, a duty-cycle encoder and a quadrature encoder all use the same DIO ports. The configuration check now names
  the port and both files. On 2027 it also counts digital, PWM and analog together, because
  [SystemCore](https://docs.wpilib.org/en/2027/docs/software/systemcore-info/systemcore-introduction.html) has six ports for all of
  them, and says when a port isn't one of the six. Recommendation: keep.
- **561. Deploy says what is wrong first.** The configuration check could hold an error that stops the robot code at startup, and
  the Deploy window said nothing about it. It now lists the errors in the files as they are at that moment, with a button to the
  check, and its own button says "Deploy anyway". `slothtune robot deploy` prints the same lines. Neither refuses. Warnings stay
  in the Config tab. Recommendation: keep.
- **562. A named command registered too late.** PathPlannerLib looks a name up at the moment it builds the auto (read from its 2026.1.2
  classes) and puts a command that does nothing in place of one it doesn't have yet. The PathPlanner check now follows the order the code
  starts in (fields, then the constructor, with a method counted where the constructor calls it) and says which names are registered after
  the auto that uses them is built. It speaks only when one file does both and the order can be followed. Two wrong answers went with it: a
  registration that is commented out counted as registered, and a name given by a constant or a map was called never registered.
  Recommendation: keep.
- **563. A problem for "The auto drives, but skips a step".** Troubleshoot had none. It asks, easiest first: does the code know the name,
  does the step's group last long enough, is a marker's command done before its path ends, does the log show the step running, and does
  the same command work from a button. PathPlanner stops a marker's command when its path ends, and a race or deadline group stops what is
  still running. The live watch also blamed a missing file for PathPlanner's "has not been registered" warning; it now says what that
  warning means and opens this problem. Names a team keeps unregistered on purpose are now one row together, not a row each.
  Recommendation: keep.
- **564. The match log shows what is inside a PathPlanner auto.** The command log (440) reads WPILib's groups, and a PathPlanner auto isn't
  one, so its line on the timeline had nothing under it. It now shows the auto's steps by the names they are registered by, each path by
  its own name, and the event markers' commands under the path while they run. A PathPlannerLib it can't read gives one warning and the
  log it gave before. Tested with PathPlannerLib 2026.1.2's own classes and with "W auto"
  in the simulator; needs a deploy, and has not run on a robot. Recommendation: keep.
- **565. What the last auto ran, step by step.** "Does the log show the step running?" was left to a look at the timeline. The check now
  lists the newest log's auto: each step, when it began, how long it ran, and whether it was over at once or stopped as its path, its
  group or the auto period ended. It says what the log shows and judges nothing, because an intake that stops with its path is often meant
  to. Read back from a simulator log of "W auto": four paths, the wait, and the four steps whose names aren't registered.
  Recommendation: keep.
- **566. Autos that end in the wrong place: three causes nobody asked about.** Troubleshoot now starts with whether the robot was set down
  where the auto starts. The configuration check reads what the code hands `AutoBuilder.configure`: field-relative speeds where PathPlanner
  wants the robot's own (right until the robot turns), paths never mirrored for red, or mirrored on blue too. A method of the team's own
  whose name doesn't say is left alone. Both robots and Examples are set up right. Recommendation: keep.
- **567. Did the robot miss the path, or was it lost?** An auto that ends in the wrong place is one of those two, and they are fixed in
  different places. PathPlanner ends a path when its time is up, wherever the robot is, so its own logged position at that moment against
  the path's last point tells them apart. "Autos end in the wrong place" now lists each path of the newest log's auto with how far off its
  end it was: over 6 inches or 5 degrees (Compare autos' numbers) is off. Red is mirrored the way the code does it. A path that something
  stopped is left out. In the simulator every path of "W auto" ended within 3 inches on both alliances. Recommendation: keep.
- **568. After the match says when an auto missed its path.** 567's measurement is now made for every match log, so an auto that ends
  its paths over 6 inches or 5 degrees off is a row with its trend (new, every match, gone), in the season too, and it opens Troubleshoot at
  the right check. A path file saved after a match isn't the path that match drove: it is left out, and the page says it couldn't tell.
  Recommendation: keep.
- **569. Was the robot set down where its auto starts?** Reset Odom tells the robot it is at the start wherever it stands, so nothing in the
  log showed a robot set down wrong. The library now logs where a camera that sees two tags puts the robot, and After the match compares the
  last 5 seconds before auto with the auto's start: "4 in too far left, turned 2 degrees right", over 3 inches or 3 degrees, followed from
  match to match. Checked in the simulator with a stand-in camera. It needs a deploy, and a camera given to Sloth Tune
  (`setVisionSource`): neither robot has one today, so this is for the 2027 robot. Recommendation: keep.
- **570. The team's own checks.** Sloth Tune looked only for the troubles it came with. **Your own checks…** under After the match's To fix
  list makes a new one: pick a number or an on/off value from the newest log (it says how low and high it went), a limit, how long, and
  when; try it on the last logs before saving; and write what to do. It then runs on every log and shows with its trend like the rest. The
  list is in slothtune.json (`logChecks`), so it goes where the robot code goes, and it needs no deploy. Recommendation: keep.
- **571. The season follows them too.** A new check is run on every match kept, a few logs at a time, so a trouble the team only just
  learned to look for shows how long it has been there. Recommendation: keep.
- **572. "Only an hour?" on robot day.** The first day back's list has over forty lines and didn't say which matter most. It now starts with
  the six to do if there is only an hour. Recommendation: keep.
- **573. Saving a check of your own no longer asks for a deploy.** The match checklist and the team's own checks are in slothtune.json, but
  only the laptop reads them. The save now says they work right away, and to commit them for the other laptops. Recommendation: keep.
- **574. After the match, looked at with logs in it.** The page check runs with no logs, so these views had only been measured empty. Times
  above the columns were cut off (570); narrow timeline blocks showed a letter or two of their names and now show their color only; Season
  has the button for the team's own checks; and nine places told the reader a decision number, which means nothing to a student: they now
  say what to do, and a test keeps it so. Recommendation: keep.
- **575. The groups nobody named are left out of what the timeline says.** A PathPlanner auto read "W auto > SequentialCommandGroup >
  ParallelCommandGroup > Path one"; it now reads "W auto > Path one", in Off the field and on the timeline. "Where the problems bunch
  up" also counted every unnamed group in the match as one command, so unrelated ones could be named together as a suspect; it no
  longer counts them. The bars still show each group. Recommendation: keep.
- **576. The simulator's command can be pasted.** With the roboRIO 1 robot picked, the page showed its name without quotes, which a
  terminal reads as two words. Three hints too long for their boxes are shorter. Recommendation: keep.
- **577. A saved run you open stays open.** Every saved run that wasn't a steering test (drive speed, feedforward, slip, spin and the
  rest) showed for a moment, then gave way to the newest steering run, with that run's advice. Tune now switches to the opened run's
  own test and leaves it there. Found by opening one run of each of the 33 kinds saved on this laptop. Recommendation: keep.
- **578. A mechanism's saved run has its graph.** Runs from Systems, the CAN load test, the motor test and the port finder said "No data
  yet" over the drive train's legend. They are drawn from what they recorded, in the mechanism's own units, and a run with nothing to
  draw says so. Recommendation: keep.
- **579. Hold to run shows for the Heading test.** The page's list of tests that move a motor left Heading out, so it never showed Hold
  to run for it: the robot waited for a hold that only a controller could give. The robot itself always asked for the hold, so nothing
  could move without one. A test now compares the page's list with the robot code's.
  Recommendation: keep.
- **580. Every button pressed.** A script pressed every button on every tab, with no robot, on the Peashooter simulator and on one with
  mechanisms, with everything the page sent refused; it then walked all 38 Troubleshoot problems. Every refusal was said on the page.
  Two faults: "Read them all" in Utilities stopped with an error nobody saw when the read was refused, and Troubleshoot's Status lights
  scrolled the page by a few pixels on the smaller laptop screen. Both are fixed, and the page check run after a change to the page now
  opens the pages inside each tab too, not only the first. Recommendation: keep.
- **581. What the robot-day sheet says matches the tool.** Every button, page and step number in ROBOT_DAY.md was looked up in the
  tool, and every command in the docs and on the page was put to the tool's own parser. Two places had moved (Installers is in Help;
  the Day page is now Today) and are corrected; a test keeps the commands and step numbers right. Recommendation: keep.
- **582. One missing comma no longer stops Sloth Tune.** A robot settings file that can't be read used to end the app as it started, with
  Python's own words; the robot's code stops on the same file. Now the app opens, and a strip on every tab names the file, the line and what
  is wrong. "Fix it..." shows the lines, and offers what can be done with the change shown first: the comma put right, or the version Git
  last saved. The file as it was is kept. Fixed in an editor instead, the strip goes away by itself. Deploy and the command line say it
  too. A broken wiring map or design file stops nothing, and is never written over. Recommendation: keep.
- **583. A save is whole or not at all.** Runs, sessions, histories and the robot's settings are written beside the old file, pushed to the
  disk, then swapped in, so a laptop that dies mid-save keeps the old one. A history that can't be read is set aside and said, where the
  battery history used to be read as empty and then written over. Recommendation: keep.
- **584. A robot project is read again from its own folder.** Robot code picked in another folder, with the same name as one of Sloth
  Tune's, was swapped for Sloth Tune's own copy at the first look, with nothing said. Recommendation: keep.
- **585. A missing setting is named.** Each setting in the three robots' files was taken out, emptied and made a word, 1,005 tries in all.
  On Peashooter 78 of 280 broke a page, most often the configuration check itself. Now none does: the strip names the setting and the line
  it goes on. Recommendation: keep.
- **586. A log damaged partway says so.** 420 damaged copies of robot and Driver Station logs were put through every reader: none crashed or
  hung, and a log cut off by the robot being switched off reads up to its end, as before. But one damaged record could lose the whole log,
  and damage in the middle ended the reading with nothing said, so a 30 s log looked like a robot that died at 16 s. Now the record is
  passed over where it can be, and where it can't the page says up to when the log was read and how much of it comes after. Recommendation: keep.
- **587. A file the robot can't start with isn't deployed.** The command line already refused; the page's Deploy offered "Deploy anyway"
  for a settings file with a missing comma, which leaves the robot's code stopped. It offers Fix it... instead. Other errors the
  configuration check finds are still said and still deployable, and an earlier version can still be put back. Recommendation: keep.
- **588. No single wrong setting stops the robot code.** Every setting in slothtune.json was given ten wrong values, one at a time: 1,970
  in all, with the library started on each. The reader stood up to all of them, but two settings then stopped the robot code on every loop
  (a driver or deadman port outside 0 to 5), and a time step of 0 made every chassis speed "not a number". Now those are refused with a line
  in the startup report, and so is a pod gain below 0, which pushes a wheel away from its target. Recommendation: keep.
- **589. The configuration check reads for slips.** Before, a misspelled name, a number in quotes or a port of 7 got no comment on the laptop.
  Worse, a steering kP below 0 was called "soft on carpet", one 100 times too large and a gear ratio below 0 got nothing, and a wheel
  diameter of 0 broke the check. Now each is named with its file, what is wrong with it and, where it can be told, a one-press fix. A gain
  below 0 is an error, so it shows before a deploy too. A gear ratio or wheel diameter that isn't above 0 is handled like a damaged file
  (585). None of it goes off on the three robots here. Recommendation: keep.
- **590. The configuration check looks inside every path and auto.** Each slip was built with PathPlannerLib 2026.1.2 itself to see what the
  robot does. A path that is missing or can't be read turns the whole auto into one that does nothing. A path with a piece missing, or an
  auto that drives two paths at once, throws as it is built, which stops the robot code; with an auto chooser one bad file does that
  whichever auto is picked. A path's speed limit of 0 is no limit, so the robot drives it as fast as it can. Each is now said with what the
  robot would do, along with a step that has no path or command picked, a point off the field, and paths that don't join. A damaged
  settings.json was called missing; it isn't any more. On the robots here it found one auto step with no command picked. Paths with both
  points in one spot are left alone: that is a turn in place, and it works. Recommendation: keep.
- **591. One failing part of the robot library doesn't take the rest with it.** The library's loop caught an error by skipping everything
  after it, so a camera that made vision fail on every loop also stopped live gains, mechanisms, the match log and the health record until
  the next reboot, and sent the Driver Station the same error 50 times a second. Now each of the loop's 20 parts runs on its own. An error
  is said once with where it came from, then every 10 s in one line. If the brownout guard itself fails, its caps come off instead of
  staying on for the match. A setting that throws as the robot starts is said and skipped. A running test still stops at any error.
  Needs a deploy. Recommendation: keep.
- **592. The code check finds what stops a robot program.** Each was run against WPILib 2026 to see it throw: asking for the alliance before
  the Driver Station has connected, using an Optional that may be empty, a default command that doesn't name its subsystem, and one command
  put into two groups. Also a while loop that waits on a sensor, which holds up everything else, and text compared with ==, which is never
  true for a game message or a dashboard's answer. Over 664 files of past robot code it found one real slip (a game message compared with
  ==) and nothing false. Recommendation: keep.
- **593. Two laptops on one robot can't keep each other's test running.** Every laptop wrote the same heartbeat and the same Hold to run. If
  the one that started a test dropped off the network with its button held, the other's heartbeat kept the test going with nobody holding.
  Now a test follows the laptop that started it: it stops half a second after that one is gone, and only that one's Hold to run counts.
  ABORT works from any laptop. Two commands sent at the same moment are refused, not mixed. The header shows when more than one Sloth Tune
  is connected. It takes a deploy, and the older library and laptop still work with the newer. Recommendation: keep.
- **594. A second laptop connecting doesn't stop the first one's test.** Connecting always told the robot "where it is: not set", so that a
  person says it again. With another laptop's page open on the robot that ended the test it was running. Now the second laptop takes the
  answer the first one gave, and says so. With nobody else there it still asks. It needs no deploy. Recommendation: keep.
- **595. A command's test takes the page's Hold to run (a mistake in 593, mended before any robot had it).** The session's steps start a test
  from a command while a person holds the button on the page. To the robot those are two laptops, so 593 left the test waiting for a hold
  that never counted. A command has no button, so its test now takes the hold of any page that is there, and stops if that page goes. It
  takes the same deploy as 593. Recommendation: keep.
- **596. A session step can't pass without testing anything.** Every step of the robot session was run in the simulator, by command with the
  page open. "Unplug the controller" passed after 0.0 s with no controller ever plugged in; the encoder one would have passed on an encoder
  already flagged; and the PDH step passed having found no port. "Every wheel drives the right way" counted as done on an untuned robot
  without asking anyone which way the wheels turned. Each fault step now looks before you unplug, the PDH step doesn't pass on nothing,
  and the wheels always wait for a person's word. Recommendation: keep.
- **597. The match checklist ticks itself only on what it knows.** "All controllers plugged in" went green with the team's own code on the
  robot, which never says. "The auto the robot will run" went green on "None", PathPlanner's own default, and on an auto whose file is
  damaged or whose path is missing. The pit test ticked "every mechanism moves" with mechanisms skipped, or none known. Each now stays
  open and says why, and a person can still tick it. Recommendation: keep.
- **598. "Checked and clean" says of how many logs.** After the match said "The roboRIO restarting mid-run: none" of a robot that was never
  enabled, and "The Driver Station's link: no drops" for five matches when this laptop had the Driver Station's log of one. With only the
  Driver Station's logs, it said nothing froze "while enabled" in a session that never was. Each line now counts the logs that could have
  shown it, says how many could not, and is left out when none could. Recommendation: keep.
- **599. A trouble is "gone" or "new" only by the logs that could show it.** A brownout in a match read as "Gone lately: fixed, or not yet
  seen again" after two pit logs that were never enabled, and a battery that sags read as gone after two matches on another battery. The
  first log from a newer robot library made old troubles look new. The trend now skips a log enabled for under 10 s or without what the
  check reads, says how many it counted, and shows a dash in that log's box. The season view and the robot's alerts count the same way.
  Recommendation: keep.
- **600. A stopped run, or a day on the bench, doesn't make a problem gone.** Of the 419 runs saved on this laptop, 51 were stopped
  partway, by a person or a check, and each counted as a run without whatever it never got to measure: enough to call a problem "Gone",
  and to be picked as "the last clean run" that What changed compares with. Only a run that finished now counts as one without, and a
  stopped one still counts for what it did find. The live flags' record had the same fault with days: a robot connected but never enabled
  made a flag "Gone lately". A day now counts once the robot has been enabled for 10 s. Recommendation: keep.
- **601. Troubleshoot doesn't say "the files look fine" of what the files don't have.** On the roboRIO 1 robot it suggested yes to "is the
  auto built at startup", "does PathPlanner's warmup run", "does every auto reset odometry" and "does the robot config match", and that
  robot's code runs no PathPlanner autos at all. With no robot code open it suggested yes to all fifteen such questions. Each now says what
  was missing and leaves the question to a person. The built-at-startup check also follows the methods autonomousInit calls (WPILib's
  template builds the auto in one), the top speed is read from a constants file, and a live flag from before the robot disconnected no
  longer answers. Recommendation: keep.
- **602. "The design matches the robot" names what it compared.** It said "motor, count, current limit and targets agree with the code" of
  any design it found nothing wrong with, also when it never found the mechanism's code or the design had no limit or target. It now lists
  what agrees and what it could not compare, with the reason, and doesn't call a design with nothing to compare a match. The same for a
  drivetrain design. Recommendation: keep.
- **603. A gyro that never changes is not "Straight and true".** The robot stops a test when its gyro says it is disconnected. One that is
  stuck but says it is fine read as a perfect straight line, and in a spin sent people to measure the module positions. In every real run
  saved here a working gyro gave at least 7 different readings, even on blocks, so one exact number through a whole run is now the error
  itself, and nothing else is judged. The standing-still check no longer says "encoders agree" with no motor angles, or "quiet" when every
  wheel was turning, and asks for a turn by hand when a sensor held one exact number. Recommendation: keep.
- **604. After the match's pages don't go green on empty logs.** "Nothing to fix" was green for logs in which the robot was never enabled, and "No hard hits or jams" for logs without the wheel or motor speeds that show them. The Alerts page
  had it backwards: a robot that raised no alert was told its library was too old, because the library writes its first count with the first
  alert. Each now says which it is. Recommendation: keep.
- **605. No reading is neither a pass nor a flat battery.** With no voltage from the robot, the top bar went red, Match checks said
  "– V: swap it" and the guided session failed the battery. The session also passed a robot that listed no controllers ("0 of 0 answer"),
  an offsets capture with no encoders in it, and settings, PathPlanner, version and network checks that had read nothing. The joystick's
  trigger and button steps said "nothing wrong" with no readings, and the settings compare said "the same" with no file in both. Each now
  says nothing was read. Recommendation: keep.
- **606. The slip test suggests a limit only when every wheel was tested.** A wheel that didn't slip counted as good grip without a look at
  how much current it carried, so a wheel with no power "never slipped up to 60 A" and the run scored 100 and offered the limit to save. A
  wheel now counts when it slipped or carried 90% of the ceiling; otherwise the report names it, says what to check and suggests nothing.
  A run with one unreadable current no longer stops the report from opening. Recommendation: keep.
- **607. A pod that stops reporting during a test is named, and the run isn't scored.** The robot stops a test when the gyro goes quiet, but
  not when a pod does. The steering score takes the middle of its steps, so a pod frozen for half of them still scored 99; a straight line
  or a spin with a dead pod scored 100. A reading that holds one exact number for half a second while the pod should move (0.4 s for
  steering) now says which pod, from when, and to check its light and connectors, and an auto-tune stops there instead of searching on. In
  182 real runs the longest such stretch is 0.085 s.
  Recommendation: keep.
- **608. A gyro that freezes partway through a test is caught too.** 603 named one that never changed at all. One that worked and then held
  its last number made a straight line look perfectly straight: 100, no warnings. A heading that holds one exact number for a second while
  the wheels turn is now an error, with when it happened, and the straight, spin, heading and maneuver tests aren't scored on it. The
  longest such stretch in real runs is 0.46 s, on blocks. Recommendation: keep.
- **609. The hold-current test checks that the motor was pushing.** It called a step held when the roller didn't turn. A motor with no power,
  a duty too low to reach the limit, or an encoder nothing reads looks the same, and it said "held at every current" and offered 3 A to
  save. The report now wants the motor's own current to reach half the limit it is judged at, and its position to have moved at all;
  otherwise it says which is missing and suggests nothing. Never tried on a real mechanism. Recommendation: keep.
- **610. A robot that didn't move doesn't pass.** The straight line was scored only on its heading, so a robot that stood still scored 100:
  "Straight and true". Under 70% of the distance it was asked for, it now says how far it went and isn't scored. A spin on blocks was
  scored only on the gyro staying still; the wheels reaching 80% of the speed asked is now a goal too. Recommendation: keep.
- **611. The robot stops a test when a pod's controller drops off the CAN bus.** 607 finds it afterward; until then the robot kept driving on
  a pod it couldn't hear. A drive or steering controller that answered when the test was asked for and then isn't heard for half a second
  now stops the test and is named. One already missing stops nothing, so the tests that look for a missing motor still run. Needs a deploy;
  never tried on a real robot. Recommendation: keep.
- **612. The same for a mechanism's own controllers.** 611 watched only the drive and steering ones. If one of a shooter's two controllers
  went quiet, the mechanism test went on with the other and its numbers described a shooter with one motor. A mechanism, hold-current or
  piece test now stops and names the controller, and doesn't start while one is missing. The motor test still runs, because finding a missing
  motor is its job. Needs a deploy; never tried on a real robot. Recommendation: keep.
- **613. The piece test stops a pivot for everything the step test does.** It sweeps a pivot with a piece in it, and people reach in between
  sweeps, yet it stopped only past the limits. With the position reading lost it swept on. It now also stops when the reading is lost or
  frozen, when the pivot is too fast, and when it is jammed. A roller still may stall on a piece: that is what the test is for. Needs a
  deploy. Recommendation: keep.
- **614. A reading that was dead from the start is noticed.** The frozen-reading check compares two encoders once both have moved, so a
  sensor already silent taught it nothing and the arm went on to its hard stop. Now a position that doesn't change by one digit for half a
  second while its motor turns over 3 times stops the test. A flywheel that reads near zero while its motor turns over 5 times is stopped too;
  before, its code pushed to full volts, or the model test called it jammed. The message names the sensor and the belt or chain. The simulator
  can't show it, because it has no motor rotations. Needs a deploy. Recommendation: keep.
- **615. Nothing is homed, and no limits are found by hand, while its controller is off the CAN bus.** A silent controller's position reads the
  last value it sent. Homing believed it, so every limit was off by however far the arm had been moved since. Needs a deploy.
  Recommendation: keep.
- **616. A controller that loses power for a moment stops the test, and its mechanism must be homed again.** A loose lead or a breaker can restart
  a controller faster than 611's half second. Its encoder then starts from zero wherever the arm is, while Sloth Tune still counted it as homed:
  the next test could have driven it into its stop. Absolute encoders lose nothing and aren't asked. Needs a deploy. Recommendation: keep.
- **617. The gains being tried are sent again after such a restart.** They are never saved in the controller, so it went back to its old gains while
  Sloth Tune showed the new ones, and every round after measured the wrong thing. They go out a second later, never on a match field or during a
  test, and a test asked for meanwhile is refused for that second. Pod gains and the speed filter in slothtune.json count too. Needs a deploy.
  Recommendation: keep.
- **618. A pod is lined up again when its steering controller restarts.** Both robots steer on the motor's own encoder, set from the absolute one only at
  startup, so a blink of power left that pod pointing the wrong way until the code restarted. It is now set again within about a second, and the
  Driver Station is told if that didn't work. This one acts in matches too. It only sends one position, never a setting. A drive controller's
  restart still makes the robot's position on the field jump: see 620. Needs a deploy; never tried on a real robot.
  Recommendation: keep, after the robot-day check.
- **619. Troubleshoot says what a restarted controller leaves wrong.** The logs already named a controller that rebooted, but only the "cuts out"
  problem read them, and the report said its motor "stopped until it was back". Its encoder starts from zero, so the trouble stays: a crooked
  wheel, an auto that ends in the wrong place, an arm that misses its targets. Each of those problems now has the question, answered from the last
  log, and only by the right kind of controller: an intake's restart is not blamed for a wheel. No deploy needed. Recommendation: keep.
- **620. The robot's place on the field survives a drive controller's restart.** This is what 618 left open. The wheel's distance falls to zero, odometry
  takes that as the wheel rolling all the way back, and the place jumps by about a quarter of everything that wheel had driven. The distance is now
  put back, which undoes the jump. It takes both signs, the fall to zero and the controller saying it restarted, so the place is wrong for
  about a third of a second. If it doesn't take, the Driver Station is told. This one acts in matches too. Needs a deploy; never tried on a real robot.
  Recommendation: keep, after the robot-day check.
- **621. A gyro that lost power for a moment is said.** Both robots read a Canandgyro, and nothing noticed when it restarted: field-relative driving
  and the autos would just point the wrong way. It calibrates by itself only when it powers on, so that is the sign. The Driver Station now says
  to zero it, After the match lists it, and Troubleshoot asks about it for a wrong forward, a wrong auto and a bad gyro. The heading is not put
  back: Redux's pages don't say what it reads after a restart, or what calibrating on a moving robot does to it. The robot-day check answers
  the first. Needs a deploy. Recommendation: keep.
- **622. The first day back is a list in the app.** What needs a real robot had grown to 54 checks in ROBOT_DAY.md, with boxes to tick on paper
  and nowhere to say what happened. Checklist, First day back… reads those same tables. Each check takes one of three answers and a note, for each
  robot. The report puts what went differently first. Notes stay on the laptop. Recommendation: keep.
- **623. A run split across two Driver Station logs is read as one.** The Driver Station begins a new log whenever the robot code starts, and
  whenever it loses the robot for about two seconds: in 48 real sessions no gap inside a log was longer than that. So a crash, a roboRIO
  restarting or a radio going down in the middle of a match ended one log and began another. Network check read only the newest, and After the
  match could say "no drops". Now a log that ends with the robot enabled is read together with the one that follows it, and the break has a
  name: only the link, the robot code, or the whole roboRIO. The first is a dropped link with its real length. The other two are new findings
  that say how long the robot was without its code and what has to be set again (forward, and the auto). All 20 breaks in the real sessions were
  sorted correctly, and none of them was joined, because the robot was disabled each time. No real one with the robot enabled has been seen yet:
  two checks for that are in ROBOT_DAY.md. Recommendation: keep.
- **624. A match log is read on its own clock, and a match in two logs counts once.** AdvantageKit stamps its log with the roboRIO's clock,
  which WPILib's docs say counts from the FPGA's start and not from the robot code's. So a log written after a deploy or a restart begins
  minutes in. Everything here took the last stamp for the length: with the clock 30 minutes on, a 37 s run read as 1837 s and filled the last
  2% of the timeline. Now each log starts at 0, and the timeline says how far AdvantageScope's times are from its own. When that clock runs on
  from a log that stopped with the robot enabled into the next one, only the code stopped, and After the match says so instead of blaming the
  roboRIO. And when the code restarts in a match the field ran, its two logs are one match in every "new", "gone" and "every match", so a
  short clean log after the restart no longer makes the trouble look fixed. Tried on a simulator's log with its clock moved, never on a real
  robot's. Recommendation: keep.
- **625. A long log's timeline is as fine as a short one's, and opens on the driving.** The battery, bus and speed lines had 1500 points
  however long the log was: 0.1 s each in a match, but 0.8 s in a robot left on for 20 minutes around one, where two brownouts half a second
  apart were one dip. A point is now 0.1 s up to 20 minutes, and a wider one still keeps its lowest or highest. When the driving, with 5 s each
  side, is under 60% of the log, the timeline opens on it, a new Driving button comes back to it, and Problems says how many are in view ("2
  of 4"), so one in the wait is not missed. A 39-minute session reads in 0.4 s and draws in about 10 ms. Recommendation: keep.
- **626. Long robot loops are counted while the robot was enabled.** The match log's check speaks when over 1% of the loops ran long, and it
  counted the wait too: a match with 4% of them long, after 20 minutes in the queue, came to 0.4% and nothing was said. The number followed
  from match to match had the opposite fault: the code's slow first loops, and a longer wait, made a match look worse than the one before.
  Both now count enabled loops only. A log that doesn't say when the robot was enabled still counts them all. Recommendation: keep.
- **627. Waiting in the queue no longer makes a good battery look tired.** A battery's resistance is a line through its volts against the
  robot's amps, less the readings far off that line. Twenty minutes at 3 A outnumbered the driving, so the line went through the rested
  battery and the driving was what got left out: in a model, one that reads 18 mOhm from a short log read 23 after the wait, past the 20
  where it stops being a match battery, and that went into its history. The fit now takes the readings from 5 s before the robot is enabled
  to 5 s after. CAN errors a minute, followed from match to match, are counted over the same time. The model is mine; no real log with a
  long wait was at hand. Recommendation: keep.
- **628. The same drive reads the same however long the robot waited.** Two copies of one drive, one with 20 minutes in front of it, were
  read by After the match and every number compared. Two still differed. A motor's power wiring came out 3 mOhm worse after the wait, for
  627's reason, and now takes the same time as the battery. And 52 hard hits became 49: a hit is a fall in speed over the last 0.1 s, exactly
  five loops, and rounding decided if the fifth counted, so one bump read 4.8 or 4.1 ft/s by when it came. The window is now half a loop
  longer. The comparison is a test, so a new number that a wait changes is caught. Recommendation: keep.
- **629. The Driver Station's numbers are judged on the driving too.** Trip time, packet loss, the roboRIO's CPU and the CAN bus were taken
  over the whole session, and most of a session is waiting: a slow link and a full CPU after 20 quiet minutes read as fine. With 10 s or
  more enabled they are now taken from that time alone, and say so, for both Driver Stations' logs. Of 48 real sessions on the laptop 16
  drove that long. What this alone made of their CAN bus was wrong, and 631 mends it. Recommendation: keep.
- **630. After the match says when the CAN bus or the CPU was full while driving.** Both were only on the network check's list, for the newest
  session. After the match, which looks across sessions, listed the CAN bus among what a Driver Station log can't show. Each now has its row,
  with the network check's limits (over 70% of the bus, over 95% of the CPU), its causes and a link to the Troubleshoot check, and is said to
  be clean when it was. A match log's own CAN budget says which SPARKs send the most, so when it speaks the row leaves the report.
  Recommendation: keep, with 631.
- **631. Sloth Tune's own tests are not the robot's driving.** 629 and 630 first blamed the robot for a bus up to 98% full. Set beside the
  saved runs, that was Sloth Tune: a test has the swerve's controllers report every 5 ms, and the bus ran 76% full through the tests and 45%
  outside them. The time of every saved test is now left out of the link, the CPU and the bus, and the bus is called busy by what it typically
  was. Full only in bursts is a note that names an unsaved test as a likely reason. None of the 16 real sessions has a busy bus now; they
  typically ran 29 to 50% full. Three keep a slow link and one of those lost packets. Recommendation: keep.
- **632. Nor are a test's late loops the robot code's.** Every kind of trouble in the real sessions was counted inside and outside the saved
  tests. Freezes were already set apart (474) and link drops are no more common in a test, but 623 of the 1068 loop overruns in the sessions with tests came during one, and
  the network check put them all on the robot code. They are left out of the count, its rate and the slowest part, and said on their own. The
  robot code still overran 445 times without them. Recommendation: keep.
- **633. A record without the robot's mode is not a disabled robot.** Looking at when the loops ran late, nearly every one while enabled was within half a second
  of the robot being "disabled". In one record in six the roboRIO answered (its battery number
  changed as often as in the rest) and the robot program had not reported its mode since the answer before. Sloth Tune read each as "not enabled": 11,146 enabled stretches in one session. The enabled time was a fifth too short, and
  anything that asked "was it enabled just then?" could be wrong one time in six. A gap of a record or two (under what counts as a dropped link) with the same
  mode each side now keeps that mode. Checked against 175 of Sloth Tune's saved tests, where the robot has to be enabled: the log said so for
  81% of their time before and 98.6% after. No drop, freeze or warning changed in the 48 real sessions. Recommendation: keep.
- **634. A loop that runs late while disabled moves nothing.** The network check said late loops make the robot hesitate, whenever they came.
  In the 16 real sessions with enough driving to judge, 691 came outside Sloth Tune's tests and 441 of those while disabled. With 10 s or
  more of driving the count, its rate and the slowest part are now the driving's own, and the rest are said on their own. A session whose late
  loops all came while disabled kept its loop. Recommendation: keep.
- **635. A dropped link is red when the driving felt it (asked in 484).** One gap of 0.06 s was as red as the radio rebooting. Now the network
  check and After the match are red when a gap came with the robot enabled and lasted 0.12 s, or the roboRIO switched the motors off
  within 3 s of it, and orange otherwise: still listed and counted, saying it was too short to feel and that a loose connection often
  begins like this. In the real sessions 18 gaps came while enabled and 7 of them were felt; 5 sessions stay red, from 8. Not changed:
  how a gap is counted. Recommendation: keep.
- **636. The flat-out feedforward test fits the simulated field, and a stopped ramp gives no gains.** Every test was rehearsed on the three
  simulators (174 ran, none failed), and one read oddly: flat out, no wheel's feedforward could be fitted. On a real floor the ramp is sized
  to the space given; in the simulator a 1 V/s ramp to 10 V drove the length of the field into the wall. It now ramps quicker there (up to
  about 1.5 V/s), to the same volts, and ends where it began. And on any robot, a wheel at under half the speed it had reached for 0.2 s, with
  the volts still as high, was stopped by something: one finding says so, in place of one a wheel that blamed the current limit, and no gains come
  from it (one such run had fitted "ok" with a kV 32% too high). None of the 13 saved feedforward runs is caught by it. The simulator has no
  friction, so a kS of -0.1 V is no fault there, and which motor its wheels turn like says nothing of the robot's. Needs the library deployed for the ramp; that part is the simulator's only. Recommendation: keep.
- **637. A steering or drive tune in the simulator is one round, and its runs give no advice about gains.** Every auto-tuner was
  rehearsed on the three simulators: all ended, none threw an error. But the simulator's wheels run on its own controllers: over 202 runs
  with kP moved up to seven times over, nothing changed by more than 2.5%. The tuner searched anyway for up to 4 minutes, and the runs
  still advised a new ramp, a new feedforward measurement or saving the gains. Now a run there says the gains do nothing and points to
  the practice pods, and a tune stops after one round with nothing changed (steering 59 to 20 s, drive 238 to 16 s). A wheel
  that doesn't turn as told is still reported. The steering rise time there was always "never finished": it was timed on the motor's
  encoder, which the simulator never turns. It is now timed on the absolute encoder. Runs on a robot are judged as before. Recommendation: keep.
- **638. Two more things the simulator can't show are no longer called faults.** Tuning a mechanism "from its model" where the simulator has no
  physics for it stopped with "jammed, or something holds it"; it now says the simulator didn't move it, as the run's own report has since 532.
  And the spin test's "wheels fall short of the commanded spin" (tune the drive first) is, in the simulator, its wheels' own low speed (637):
  said so, with nothing to tune. Both are told as before on a robot. Recommendation: keep.
- **639. Where an arm is level is told only when it can be known, and never as a reason to zero a two-jointed arm.** The example two-jointed arm's
  simulated joints hold no gravity (0.002 V), and the measuring run still said they were level at 84 and 112 degrees and to zero the encoder: an
  angle worked out of noise. A real arm balanced by a spring would have been told the same. Under 0.05 V of gravity the run now says the arm holds next
  to none, and kCos is no longer held back for an angle that doesn't matter. An arm whose code adds its own gravity volts isn't told to
  zero for the SPARK, and the advice says that on a two-jointed arm the angle moves with the other joint: use the saved table of volts
  (409). A plain arm zeroed in the wrong place is still told. Recommendation: keep.
- **640. The steering auto-tune can bring in a kD or kI that starts at 0.** The smart search scales gains, and nothing scales 0, so a tune
  started on kP alone stayed on kP alone. On the practice pods' carpet that scored 82 at best where 97 can be had with a little kD and kI; the older
  advice method reached 95. Now the first model step also tries the model with kD (from kP x 5), and with kD and kI (kP / 100, IZone 3
  deg), and brings them in when the model does a tenth better; a search that gets no closer in 4 rounds brings in what its missed goals ask for.
  A kD under its kP looks less than 1 ms ahead and counts as 0 (Peashooter's 0.0001). With 7% of scatter put on every run, 12 carpet
  tunes went from an average score of 69 to 91, none worse; on blocks 97.4 before and 97.5 after. The first model step takes up to 25 s, once,
  and says so. Gains already in use are searched as before (the roboRIO 1 robot's are), and the drive loop never gets a kD or kI. Earlier
  runs with a kI or kD the tune isn't using no longer count as tried. Not yet run on a robot. Recommendation: keep.
- **641. A tune on the practice pods says there is nothing to save.** It ended with "Save gains writes them to the robot's files", which
  is refused for practice gains. Recommendation: keep.
- **642. A mechanism's kV is worked out in its SPARK's units.** The round-by-round tuner offers a kV measured from the run, or from the
  physics. Both are volts for each of the code's units a second; a SPARK's kV is volts for each of its own speed units. Code that reads
  rad/s beside a SPARK that reads RPM would have been given a kV 9.5 times too large, enough to send a wheel to full speed. The step
  test now records the SPARK's own speed, and the kV is converted by what the two readings say. When the run doesn't say (the library
  on the robot is older), no kV is set and it says why. Our own mechanisms read the same units on both sides, so none was hit. A 2027
  SPARK has no conversion factors, so there the units will usually differ. Needs a deploy. Recommendation: keep.
- **643. Settled means it stayed settled.** A move counted as settled when its last reading alone was inside the band, so a wheel whose
  volts swung end to end was told "Meets every goal" with a score of 62. It now has to stay inside for the last 0.2 s. Some moves that
  used to pass will say they never settled. Recommendation: keep.
- **644. A better measurement corrects the first one.** The first run of a weak mechanism barely moves it, so the kV and kG read off it
  are rough (11.4 where the truth was 9.0). Later runs measured 9.06 and the tuner raised kP instead. A run that fits its volts and
  speeds well now corrects a kV that is 10% off or a lift's kG that is 5% off, before kP. A round spent adding a kG or kV no
  longer counts as one that failed. Recommendation: keep.
- **645. A wheel that hunts gets half the kP, before anything else.** Its average speed and its volts were read as a miss and a kV, and
  kP went up. A lift lagging by more than 30% of its move now gets twice the kP a round, not one and a half times.
  Measured for 642 to 645 on the practice mechanisms, from 16 starting gains far too weak to far too strong: 10 ended on "Meets every
  goal" before, one of them wrongly; 15 do now, all scoring 85 or more. The last starts 200 times too weak and is handed to a person.
  Not yet run on a robot. Recommendation: keep.
- **646. A wheel coasting to a stop isn't a move.** A wheel's step test ends by telling it to stop. In the simulator the wheel was
  still turning a second later, which was read as a move that never settled, and the tuner took kP down every round for it. A wheel's
  goal of zero is no longer judged. Found by rehearsing 642 to 645 on the simulator. Recommendation: keep.

Troubleshoot, walked one step at a time (asked for on 12-29: "really walk the students through the symptoms
they are seeing and walking them through testing and fixing the problem with deliberately one step at a time"):

- **647. A problem opens on "Is this what you see?"** Before any check: what the problem looks like, how many checks
  come next and where they are done, and the problems close to it. Yes starts the checks; No goes back to the list.
  It is skipped when the logs sent the person there, or when the case already holds their answers. Recommendation: keep.
- **648. Each check is walked: Test, Fix, Test again, Problem gone?** A strip over the check shows the step. The
  test says how to check before it asks, a sentence a line, and each answer says what it does next. A No shows the
  cause and the fix as numbered steps. "I did the fix" asks the same check again with fresh evidence; a second No
  says to go through the fix once more and then ask a mentor. Recommendation: keep.
- **649. A problem ends.** After a fix tests fine, the page asks whether the problem is gone. Yes closes the case as
  fixed, with what was wrong and what fixed it, and the next time that problem is opened it says what ended it. No
  keeps the fix in the record and goes on to the next check. A closed problem that comes back opens the same case
  again. With every check fine, the page lists what to do next, in order. Recommendation: keep.
- **650. "I can't tell: come back to it."** A check a person can't answer is put off until the others are done,
  instead of guessed. Not answered a second time, it is left for a mentor and named at the end. Recommendation: keep.
- **651. Start here asks two questions, one at a time.** "What is the robot doing wrong?" (the nine groups, each with
  what it looks like), then "Which of these is closest to what you see?" (that group's problems, every one, each
  with what it looks like). The page with every problem on it (decision 281) is one press away, and a laptop that
  chooses it keeps it as its first page. This changes what 281 made the first page. Recommendation: keep the
  questions first; say so if the full page should be first again.
  Checked for 647 to 651 on four problems at 1920x940 and 1536x740, light and dark: no page scroll and no page
  errors. Not yet used by a student.
- **652. "This problem before" is only what came before.** The walk records a cause as soon as a check is answered
  No, and the line over the checks then read it back as an earlier day's finding ("walked through on 1 earlier day,
  the last on today") while the person was still in that walk. The line now counts only what was kept before the
  open case began, and a walk from earlier the same day reads "earlier today". Recommendation: keep.
- **653. The auto-tuner's question says when nothing has got closer.** Every five rounds a pod tune asks whether to go
  on. A tune that had stopped improving asked the same question each time, and with Continue pressed it ran on to its
  40-round ceiling. When no pod still tuning has got closer since the last question, it now says so: "None still tuning
  has got closer in the last 9 rounds: more rounds are unlikely to help." The choice stays the person's.
  Recommendation: keep.
- **654. Drive jitter isn't a wheel still getting to its speed.** Found by tuning the practice pods on the floor
  from 20 starts: flat out, with the true feedforward, every tune ended "doesn't meet every goal" on speed jitter
  1.1 ft/s (goal 0.13) and top speed reached 0.875 (goal 0.9), and used every round on them. Carrying the robot, a
  wheel is still gaining speed when its 0.8 s step ends, and the graded end of the step was that climb. Now a step
  whose wheel is still changing speed at its end is graded for jitter only where it holds a speed (not at all when
  it never does), top speed reached is read at the step's end, and the report says so. The same practice tune now
  meets every goal in 3 rounds. Nothing changes where a wheel holds its speed: all 53 graded drive runs saved from
  the robots (all on blocks) read exactly as before, and a real buzz is still found. Not yet seen on a real floor:
  the robots' flat-out drive runs there start on robot day. Recommendation: keep.
- **655. A smart tune ends once all it still misses is something its gains don't change.** Both robots carry a
  0.25 s drive ramp. With it, the practice floor's drive tune met every goal but flat out's response delay (70 ms,
  goal 50 ms), and spent all 12 rounds on it: on a robot, 36 runs down the floor with a person on the deadman. The
  ramp sets that delay: every step asks for more volts than the ramp lets through that soon, so the output climbs
  at the ramp's rate whatever the PID adds. The report now marks a response delay the ramp alone sets (only where
  that is provable from the run's own voltages: flat out, not a gentle step). When that is all a round still
  misses, the smart tune runs the same gains again to confirm, as it does for a round that meets every goal, then
  ends after 3 rounds and says "All it still misses is something drive gains don't change: response delay (the
  0.25 s ramp sets it ...). The run's report has the advice." It does not change the ramp itself: that stays a
  person's press on the report (the step-by-step tune still makes that shared change, as it has since decision
  180). Recommendation: keep.
- **656. Troubleshoot's steps fit a laptop window more often.** Every one of the 38 problems was walked through
  every check (Test, Fix, Test again, Problem gone?) in a browser: about 1,000 pages at each of the two window
  sizes, no page error, and no page that scrolls. At 1536x740, though, 92 steps (one in ten) made the student scroll
  inside the question card, 15 of them the first page. Now the first page lists the problems close to this one
  right under what it looks like, in a row that wraps, and "What comes next" says one sentence about the checks
  instead of two; and on a short window the card's spacing and headings are a little tighter (the words and the
  buttons are the same). 46 steps still scroll inside at 1536x740, mostly ones that show the robot's own code, and
  7 at 1920x940. Recommendation: keep.
- **657. The last page offers the problems close to the one picked.** When every check comes back fine and the
  problem is still there, the student has often picked a problem that only looks like theirs. "What to do next" now
  says so as its second step, and the page lists the problems in the same group; pressing one opens it on "Is this
  what you see?". Recommendation: keep.
- **658. A lesson on troubleshooting one step at a time.** The walk had hover text but no lesson. "Troubleshooting:
  one step at a time" (in the wiring and build quality chapter, with the other fault-finding lessons) teaches the
  method the page walks: start from what you see and not from a guess, make sure it is the right problem, take the
  checks in order, test, make one change, test again, try the robot, write it down, and what to do when every check
  is fine. The walk's hover texts link to it. It counts toward the Robotics II standard on troubleshooting systems.
  Recommendation: keep.
- **659. A tune that ends short says which goals no gains it tried met together.** A practice steering tune at the
  robots' 0.25 s ramp, over all three driving levels, got as close as it gets by about round 8, ran all 40 rounds
  (120 runs) and ended "doesn't meet every goal. Still missed at its best: large-step rise time 209 ms (goal 158
  ms)" with no reason. Its own rounds held one: the gains quick enough for a 45-90 degree move went past on the
  flat-out swing, and the gains that held the swing were too slow. Wherever a tune says what its best round still
  misses (its end, a pod's reason, and the every-five-rounds question once nothing has got closer), it now adds what
  no round did together, counted from the rounds it ran: "Nothing it tried did both: each of the 4 rounds that met
  large-step rise time, 45-90° and settling time in normal driving missed overshoot flat out." For steering behind
  a ramp it adds the advisor's own words: the ramp is part of that trade, a lower one may line up faster, try it
  live and keep it only if the wheels stay steady. The tune never changes the ramp itself. It says nothing more
  when a round met every goal once, when fewer than three rounds counted, or when the misses are beyond the gains
  anyway (decision 655). The saved real steering runs agree that this is where the robots are: all 127 are normal
  driving on blocks, and of the 89 at the 0.25 s ramp none met every goal as goals are graded now (the quickest
  with 5% overshoot or less took 159 ms against the 158 ms goal). In practice, with the whole 40 rounds, one start
  of three on the floor did meet every goal at all three levels, so the goals are in reach, only narrowly.
  Recommendation: keep.
- **660. The last page of a problem fits a laptop window again.** Decision 657 put the problems close to this one
  on the last page. Walked again with every check fixed on the way (the longest that page gets), it then scrolled
  inside its card for 35 of the 38 problems at 1536x740, where 9 did before, and the new list was the part pushed
  out of view. A spot check of four problems had missed it: it answered Yes to every check, so no fixes were
  listed. Now the fixes made on the way are named while there are three or fewer and counted after that (the
  steps on the left already mark each one "fixed"); the close problems sit right under the step that sends the
  student to them; the capture step says the button below opens it; on a short window the list's rows sit closer;
  and the page says "More below" if it ever runs on, as every other page of the walk does. All 38 last pages now
  fit at 1536x740 in that longest case. Recommendation: keep.
- **661. A problem for "A button or stick does nothing, or does the wrong thing".** Every problem started at the
  robot. A student at the driver station who presses a button and sees nothing happen had only "A motor does
  nothing" to open, which starts at the motor's CAN plug. The cause is more often on the laptop's side of the
  radio: a controller the laptop doesn't list, one that sits on another port than the code reads, a Logitech
  controller with its switch on D, a worn button, or a binding that isn't what the student thinks it is. The new
  problem (the 39th, under "One part doesn't work, or is weak") follows the press along its path, one step to a
  check: the laptop sees the controller; it sits on the port the code reads; it is in X mode; the button itself
  works (the Controllers tab lights it, with no robot); the button is bound as expected; its command runs when
  pressed (the match log's bars beside the walk); and only then the mechanism, where it hands over to "A motor
  does nothing". Nothing has to move for the first five. Two checks show the robot's own code: the lines that
  make each controller, with its port number, and the lines that bind or read a button, one line to a binding
  so the list can be scanned (found in both robots' code, which bind in Robot). What WPILib logged about a button read on a port that had no controller answers
  the port check without the student. The scan and lock steps were read from the WPILib documents for both
  Driver Stations (2026: the scan button or F1; 2027: the left Ctrl key; a drag locks a controller to its
  port in both), not yet tried on a live one. Recommendation: keep.
- **662. A lesson, "From a button to a command".** The same path as a lesson, in the same order: the
  controller, the laptop, the mode, the port the code reads, the binding, the command, then the mechanism, and
  what each step looks like when it is the one that is broken. It sits in the joysticks chapter after the
  lessons on deadband, stick drift and button bounce; the problem's hover text opens it; and the standards map
  lists it as introducing the use of computers to run a robot in both Robotics classes. Recommendation: keep.
- **663. A problem for "The code won't build or deploy".** All Troubleshoot said about a deploy that fails was
  one fix inside another problem: "Deploy again and read the console for the error", which is where a student is
  left alone with red text. The new problem (the 40th, first under "Connects, but won't run") follows a deploy
  through its steps in the order it does them, one step to a check: the code compiles; its libraries are on
  this laptop; the laptop reaches the robot; the team number in the code is this robot's; the image is this
  season's; the deploy runs to its end; and the new code is what runs, where it hands over to "Communications,
  but no robot code". The first four need no robot. Three checks carry a button that opens Deploy on the page
  (it builds first and says in words why it stopped), and the ones about the link open the problem that owns
  it. The old fix now sends a failed deploy here. Recommendation: keep.
- **664. The last deploy from this page answers that problem's checks.** A deploy from the page already knows
  which step it stopped at. Opening the problem afterwards, the check for that step says "The last deploy from
  this page:" with the deploy's own words (the file, the line and the compiler's message for a compile error)
  and suggests No; the steps it got past suggest Yes. Only what is certain is said: a compile error says
  nothing of the robot, a robot that wasn't found says nothing of the code, one that stopped while writing got
  past the build, the robot and the image, and putting an earlier copy back says nothing at all. It is a
  suggestion, never an answer, because the code may have changed since; what the network check finds now
  outranks it; and a deploy of another robot, or one still running, is not asked. Recommendation: keep.
- **665. A lesson, "What a deploy does, step by step".** The same chain as a lesson, in the same order: build,
  libraries, find the robot, check the image, write, start, with what each step says when it is the one that
  stops. It sits beside "Why redeploy" in the calibrating chapter, and the problem's hover text opens it.
  Recommendation: keep.
- **666. A deploy that fails offers the walk.** When a deploy from the page stops on a compile error, a missing
  library, a robot it can't find, or part way through writing, its box now has "Walk through it" beside "Try
  again". It opens that problem in Troubleshoot, where what the deploy just said is already on the check for
  the step it stopped at (decision 664). Recommendation: keep.
- **667. A problem for "A limit switch or beam break reads wrong".** "A sensor reads wrong" had the drive
  encoders, the gyro and the camera, and nothing for the switches and beams on a mechanism: an elevator that
  runs past its end or won't move one way, an intake that doesn't stop with a piece in it. The new problem
  (the 41st) follows the signal, one step to a check: the sensor is lined up and powered; its cable is in the
  port the code reads (with the code's own lines that make each input); its reading changes when worked by
  hand, in the live readout the Design check already has; it reads the way round the code expects; it holds
  steady; and the code acts on it. The first four are with the robot disabled. Its hover text opens the limit
  switch lesson. Neither team robot has such a sensor in its code yet, so this one is for the new robot.
  Recommendation: keep.
- **668. SystemCore's inputs pull up, as the roboRIO's do: four lessons and three figures corrected.** The
  lessons on pull resistors, limit switches, break beams and the move to SystemCore taught that its Smart I/O
  ports have pull-downs, so a switch wires to 3.3 V and reads the other way round. That was true of the alpha
  units. WPILib's pages now say every Smart I/O port has a pull-up, a switch goes between signal and ground,
  and an open input reads high, with a note that alpha units had pull-downs. The lessons, their figures and
  the new switch problem now say that, and say what did change: the power pin beside each input gives 3.3 V
  where the roboRIO's gave 5 V. Found while checking decision 667's wording against the documents.
  Recommendation: keep, and check it on the first production SystemCore the team gets.
- **669. A problem for "Controllers drop off the CAN bus, or it shows CAN errors".** The CAN checks sat inside
  other problems (a dead motor, nothing moves, cuts out), so a student who sees CAN errors, or several motors
  stopping together, had no problem named for what they see. The new one (the 42nd, under "Works, then cuts
  out") follows the chain one step to a check: each silent controller has power; the first one the robot
  doesn't hear, in cable order; each device has its own ID (with the code's lines that make each SPARK); the
  60-ohm reading; the plugs latched and their colors matched; a wiggle test; the bus's own error counts; drops
  in the match log; how busy the bus is. Its buttons open the tools the Wiring tab already has: the chain, the
  Termination check and the Wiggle test. "Enables, but nothing moves" now names a SPARK's CAN-fault light as
  REV and the tool's own light reference do: orange and yellow, blinking slowly. Recommendation: keep.
- **670. The SystemCore lesson's other facts, read against WPILib's 2027 pages.** After 668, the rest of what
  that lesson took from the June 2025 alpha specification was read against today's pages: the processor and
  its I/O chip, the six Smart I/O ports and their modes, the IMU, CANPort, and what is gone (relays, analog
  outputs, counters, interrupts, analog gyros, SPI) all still hold. Two things changed. The lesson's last
  paragraph still told the team to rewire every limit switch; it now says to check that each sensor runs from
  3.3 V. And WPILib 2027 has no Servo class, because SystemCore's ports can't power a servo: the SystemCore
  lesson and the servo lesson now say so, and name a hub that can (REV's Servo Hub, on CAN). The five CAN buses
  and their built-in terminators are still only in the alpha specification, as the lesson says.
  Recommendation: keep.
- **671. The Deploy box says how the last deploy ended.** A deploy that failed showed what stopped it, and
  the button to the walk for it (666), only while the box stayed open. Closed and opened again, the box
  showed its first page as if nothing had happened, so a student who closed it to go and look at the code
  came back to no error and no walk. The server had kept both. The first page now starts with "The last
  deploy from this page stopped at 5:12 PM", the same words and lines from the build, and the same button,
  until the next deploy starts. Recommendation: keep.
- **672. The walk of a deploy follows the deploy.** Two gaps in the problem "The code won't build or
  deploy". A deploy started from one of its checks ended, and the page behind the box still showed what was
  known before it: the page now asks for the evidence again when a deploy ends. And a check a person had
  answered fine stayed answered when a later deploy stopped at exactly that step, so "Walk through it" could
  land three checks further on, or on "Every usual cause checked out". The case knows when each answer was
  given and (since 671) the deploy says when it ended: an answer older than the deploy that contradicts it is
  asked again, with the deploy's words on the check, a line in What we tried and a short message saying why
  the walk went back. An answer given after the deploy stays: the code may have been fixed since.
  Recommendation: keep.
- **673. Every problem's first page fits a laptop window.** At 1536x740, six of the 42 first pages ("Is this
  what you see?") still scrolled inside their card, by 14 to 79 px, with the end of "What comes next" under
  the fold. On a short window the sentence that sums up the checks now gives way (the rail beside the card
  names every check; a taller window still shows it), and two problems' long texts lost a line each and no
  fact: the description and note of the dark LEDs, and the note of "Wrong after a restart". All 42 first
  pages now fit at 1536x740 and at 1920x940, measured in a browser. Recommendation: keep.
- **674. The robot's code a check asks about shows beside the question.** Thirteen checks show the lines of
  the robot's own code they ask about. In the question card those lines pushed the rest of the card out of
  sight on a laptop: ten of them scrolled inside it, by up to 256 px. The lines now take the picture's place
  beside the question (none of these checks has a picture), under "This robot's code", at the pane's width,
  and the card says where they are. A check with a picture, or with no lines to show, keeps them in the
  card. Recommendation: keep.
- **675. The first check opens on its picture.** Since the first page ("Is this what you see?") was added,
  the first check of every problem opened with What we tried beside it instead of its picture: the first
  page counted as the first check's page, so "a check with a picture opens on it" never ran for check 1,
  and the picture was a press away that nobody knew to make. Found while trying 674. Recommendation: keep.
- **676. A problem picked up on a later day says so, and asks before it carries on.** A case left open is
  carried on when its problem is opened again within 14 days (decision 464): the answers come back and the
  walk opens on the next check. It did that without a word: a student opening a problem could land on check
  4 of 9, with three checks skipped on answers somebody gave days before, on a robot that may have been
  rewired since, and nothing offered to ask them again but opening each step by hand. Now a case last
  worked more than 4 hours ago opens on "Carry on where this was left?": when it was last worked, what was
  answered then, and two answers. Carry on keeps the answers. Start over asks every check again from the
  first page; the earlier answers stay in the record. Either is written in the case. A case worked in the
  same meeting, one opened from the match logs, and the walk of a failed deploy open as before.
  Recommendation: keep.
- **677. The network check is offered before the checks it looks at are asked.** 62 of the 276 checks take
  their answer from the network check, which runs with no robot connected. Until it had run, each of them
  said "Connect to the robot to check this automatically", the wrong thing to say to someone whose problem
  is that the robot won't connect, and 21 of them had no button to run it. Now the problem's first page
  offers it in one press; a check it looks at says it has not run yet, with the button when the check has
  none of its own; and once it has run, the first page says what came of it, and a check it had nothing to
  read for says so, because nothing to read is not the same as fine. Tried against a real network check on
  this laptop: the first wording, "it can answer all 5", was followed by no answer at all (no Driver Station
  log here), so it now says "it checks". Every first page still fits a laptop window, before and after a
  run. Recommendation: keep.
- **678. "I did the fix" runs the network check again when the network check found the cause.** The walk
  is: fix it, test it again. For a cause the tool finds, "I did the fix" says "The tool checks it again",
  and it does for the robot's files, its live numbers, a new run and the last deploy. It did not for the
  network check: its answer was kept from its last run, so after a firewall, an address or a team number
  was put right, the tool read the answer from before the fix and said "Checked again, and the tool still
  finds it", however well it had been fixed. Found while reading 677. Now that press runs the network
  check again first (about 15 seconds, its findings shown as always), and the button says so.
  Recommendation: keep.
- **679. A network check from an hour ago does not answer for the robot now.** What the network check
  found was kept until the app closed, and answered checks all day: a check made at 5:00, when the robot
  answered, told a student at 6:30 that "the robot answers" was fine, on the very problem "The Driver
  Station shows no communications", and a Yes on each led to "Every usual cause checked out". Now it
  answers only when it ran no more than 15 minutes before the walk was opened, or during it (so nothing
  changes under a person half way through). An older one counts as not run: the first page offers it again
  and says how old the last run is. Recommendation: keep.
- **680. The Fix step says only what belongs on it.** After a No, the Fix step still showed the
  network check's warning with "Press No if you agree" under it, where there is no No to press: the
  answer was already given. It also kept a blue "Check the networks" button right above "I did the fix",
  which runs that same check (678): press both and the check runs twice, 15 seconds each. Found walking
  678 in a browser. Now the Fix step shows what was found and no hint about answering, and where "I did
  the fix" runs the network check it is the only button for it. The question page and the Test again
  page are unchanged. Recommendation: keep.
- **681. A long code word in a fix wraps.** One fix names a line of code with no space in it for 70
  letters; the card grew 63 px wider than its column to hold it, pushing its edge under the record
  beside it. Found by the full walk at 677. Now a word that long breaks where the column ends.
  Recommendation: keep.
- **682. A Driver Station session from an earlier day says what was wrong then.** The network check reads
  the newest Driver Station session on the laptop that reached a robot, however old. On this laptop that
  session is 22 days old, and today's network check failed two checks from it; Troubleshoot would open a
  problem with "The tool found: not fine" for a robot nobody has seen in three weeks, and "No brownout"
  from then answered "fine" for the battery now. It is worst on the very day it matters: when the robot
  won't connect, today's session never reached it, so the check falls back to the last one that did.
  Found while trying 678 in a browser. Now a session that ended more than 12 hours ago fails nothing and
  passes nothing: what failed then is a warning with its age in the line ("... (22 days ago)"), which the
  person answers, and what was fine then says nothing. In the walk such a check reads "22 days ago, the
  logs showed this. Is it still so?" in place of "Press No if you agree". A log a person names on the
  command line is judged as it is. Recommendation: keep.
- **683. The robot's last match log gets the same rule.** The network check also reads the newest match
  log pulled off the robot (did the radio go quiet, did the roboRIO restart), and it too can be weeks
  old: the same false "The tool found" and the same false "fine". Found reading 682's neighbors. Now a
  match log from more than 12 hours ago is read the same way as an old Driver Station session. A log
  stamped before 2017 comes from a robot whose clock was never set, so its age is unknown and it is
  judged as before. Not tried on a real pulled log: this laptop has none. Recommendation: keep.
- **684. In the walk, the network check answers on the page.** Pressed from a problem's walk (the first
  page's offer, a check's own button, "I did the fix"), the network check opened its window: thirty lines
  on versions, the VPN and the internet under "Fix each one marked FAIL, then check again". That is a
  second guide in the middle of the first, and a student starts working its list in place of the step
  they were on. Found trying 678 in a browser. Now, from the walk, the window closes when the check is
  done and its answer shows where it belongs: on the first page's line and on each check it looks at. A
  short message says it ran, with "See all it checked" on it, and the same button stays on its line in
  What we tried. Everywhere else (Get connected, the Troubleshoot list) the window opens as before, and
  a check that could not run still says so in it. Recommendation: keep.
- **685. A session that could not have shown the fault does not pass the check.** Twelve seconds with the
  robot, never enabled, read as "No brownout" and "No dropped link", and the walk said "The network check
  found this fine" on "Does the battery stay above the brownout voltage while driving?". It matters most
  after a fix: the robot is switched on again, the Driver Station starts a new log, and "I did the fix"
  reads ten quiet seconds as fine now. Found thinking through 678. Now "No brownout" passes only when the
  robot was enabled for 10 s or more in the session, and "No dropped link" only after 60 s with the
  robot. Short of that the line says so, and the walk shows it: "The network check can't say yet. No
  brownout, but the robot was never enabled". Both numbers are my picks, not measured. Recommendation: keep.
- **686. The end of the walk names the checks answered "fine" against the tool.** A Yes pressed on a
  check where the network check had a warning, or "Not the cause here" on one the tool found, and at the
  end the page said "Every usual cause checked out" and sent the student to Chief Delphi. Found walking
  "no communications" with Yes on every check. Now that page says "Not found yet: look again at what the
  tool had" and lists those checks first, each one press from being asked again. With none of them it
  reads as before. Recommendation: keep.
- **687. A fix is not blamed for what the logs said before it.** After "I did the fix" the tool read the
  same Driver Station session again (the robot not back on yet, or never switched off), found the drop
  from before the fix, and said "Checked again, and the tool still finds it" before anything had been
  tested. Now the fix is put on the record first, and a line counts against it only when something was
  added after it: the session is read again as it stood when the fix was marked, and a line that reads
  the same is from before. So is a line from a match log made before the fix, and all of a network check
  that has not run since. The Test again step then says "The logs show nothing new since the fix" with
  what they showed before, and a person tests it. A new drop after the fix still counts. The record's
  line for that network check says "from before the fix" and carries no mark against it. Not cut this
  way: the FIRST Driver Station's logs, and lines that are a share of the whole session (trip time, lost
  packets). Recommendation: keep.
- **688. The network check's note is off the answer buttons.** Since 684 the walk says "Checked the
  networks" in a note at the bottom of the screen for 9 s, which at 1536x740 lay over Yes and No: the
  two buttons a person presses next. In the walk it now sits under the header, and says only that the
  check ran, with its button for all it checked: what it found is on the page. Every other note stays
  at the bottom. Recommendation: keep.
- **689. A test run from before the fix does not answer for it.** The same fault as 687, from a test: a
  run made for the problem suggests the answer of the check that asked for it, and after "I did the fix"
  the Test again step still said "The run just made for this found: ... Press No if you agree" from the
  run before the fix. (A changed gain already put that run in doubt; a tightened bolt did not.) Now a
  run older than the check's fix says "It was made before the fix. Run it again." and suggests
  nothing. Recommendation: keep.
- **690. What is found after a fix is said to be since the fix.** The other half of 687: when the network
  check runs after a fix and fails a line that was not there before it (a second drop, the robot still
  not answering), the page went back to "The tool found: not fine", the same words as the first time.
  It now says "Since the fix, the tool found: not fine", so a person knows the fix did not hold and it
  is not the old log talking. Recommendation: keep.
- **691. The last page fits a laptop again.** 686's block (two lines of lead over a list) pushed the
  last page's steps out of its card on seven problems at 1536x740, by up to 73 px: the walk of every
  problem showed it. The checks to look at again now sit in one row beside a short lead ("Flagged by
  the tool, answered "fine":"), under the heading that already says to look again; more than three
  fixes on the way are counted in one line, and fewer run on from their lead. Recommendation: keep.
- **692. After a fix, the match logs are said to be from before it.** A problem opened from the After
  the match list asks first the check its evidence points at, under an orange "The logs point here".
  After "I did the fix" the Test again step still showed that note, as if the logs had looked again:
  no match has been played since. On a check whose fix was marked after the logs pointed at it, the
  note is now plain and reads "Before the fix, the logs pointed here". A problem opened from the logs
  again after the fix keeps the old words: that log may be a newer match. Recommendation: keep.
- **693. A joystick check from before the fix does not answer for it.** The same fault as 689, from
  the Joysticks tab: "The last joystick checks: ... rested up to 0.14 from center ... Press No if you
  agree" was still shown after the controller was swapped, from the check saved before the swap.
  Checks saved before the fix now suggest nothing: the page says "The last joystick check was made
  before the fix", what it measured, and to run it again. One saved since the fix answers by itself.
  Recommendation: keep.
- **694. A check's button and its robot-moves warning stay in view.** On a laptop, a check the robot
  can answer, with a test to run and the robot on the floor, had two gray boxes over "How to check"
  ("Connect to the robot to check this automatically", "No saved run of this test yet: run it"), and
  they pushed the test's button and "The robot moves here" out of the card. The first is now said in
  the "Answer from" row ("The robot, once connected"), the second beside the button that opens the
  test. With the first box gone, a check both the robot and the network check answer is offered the
  network check without a robot, as the others are. Three more things give the step its room: the
  Test again note is one line; "This problem before" shows on a problem's first and last page, not
  over every check; and "The robot moves here" sits with the answer buttons, which never scroll, so
  no check is long enough to push it out of sight. Recommendation: keep.
- **695. The Fix step fits a laptop too.** After 694 the only pages of the walk that still scrolled
  inside their card were eight Fix steps, each with a table of settings to flip or a long list of
  steps. The cause and a one-sentence fix now run on from "Cause:" and "How to fix it:" in place of
  a line of their own; on a short window the table's rows, the card's parts and the problem's title
  bar sit a little closer. Walked at 1536x740, all 42 problems, every step: no page scrolls inside
  its card. Recommendation: keep.
- **696. What two more walks found.** The steps were walked again by taps, and with every problem
  already walked before (so its header says what it found then) and the simulator connected. By
  finger a button is 44 px tall, which leaves the card about 52 px less room: on four checks the
  button that runs the test was cut off, so on a short window worked by finger the label over the
  answers gives way. On a problem walked before, the problems close to it pushed the last step out
  of the last page and the end of the first page out of three problems: their lead is now the first
  thing in their row, not a line over it. Known limit: by finger at 1536x740 some first pages, Fix
  steps with a table of settings and last pages still scroll inside the card (never the page; the
  answers stay in view). Recommendation: keep.
- **697. The way back to the step.** A check's button opens another tab (a tuner, a Guide step, the
  Joysticks tab), and nothing there said which check had sent you or how to get back. While a
  problem is being walked through, a row under the tabs on every other tab names the problem, the
  step and what it asks, with one button back to that step: Back to the check, Back to the fix,
  Back to answer. It is not shown on a problem's first page or once it is solved. Tried on all 14
  other tabs at both sizes, light and dark, mouse and touch: none scrolls with the row on.
  Recommendation: keep.
- **698. A problem that sends you to another leads back.** 25 checks hand over to another problem
  ("See 'Steering is slow to line up'"), and some of those hand over again. The button said only
  "Open that symptom", and the problem it opened knew nothing of where it came from: Back went to
  the list and solving it ended on Start here, with the first problem left on the check that had
  sent you away. Now the button names the problem it opens; the record of the problem being left
  says where you went; the problem that opens says over its checks which check of which problem
  sent you; and its first page (No), its Solved page and its last page each lead back to that
  check, with its answers as they were. A chain of three goes back one problem at a time. Opening
  a problem from the list starts fresh. Tried by mouse and touch at both sizes: no page scrolls.
  Recommendation: keep.
- **699. A walk for a mechanism that shakes or overshoots.** The one mechanism problem was the one
  that stops short. An arm, elevator or shooter that gets there and buzzes, swings back and forth,
  bounces or slams past had no walk, and it is the usual trouble with a new mechanism. The new
  problem (the 43rd, under "Shaky, sluggish or slipping") has ten checks. First the code, read at
  the laptop: two motors that don't follow each other, gains tuned in other units, kI. Then, robot
  disabled, slack between the motor and the mechanism and a loose encoder, which no gain fixes.
  Then the tests that move it, each with the Systems tab's own step test: a goal that jumps where
  it should move on a profile, a buzz while it holds, swinging past the goal, a move down that is
  worse than the move up (no gravity term), and a shooter's speed that surges. Each fix is one to
  three steps. A problem can now name the problems close to it: the two mechanism problems name
  each other. Growing slack in a mechanism (Build quality) points here first. The REV setting names
  were checked against REVLib 2026.0.5. Walked in the browser: no page scrolls. Not tried on a real
  mechanism: the checks are from control practice, not from a fault on our robots.
  Recommendation: keep.
- **700. The mechanism test leads into the walk.** The Systems tab's step test said "overshoots
  31%: less kP, or some kD" and stopped there, though the gains are only one cause. A finding the
  walks cover now has a link, Walk through it in Troubleshoot: overshoot and a buzz at rest open
  the new problem (699); settling short and a speed it cannot reach open "doesn't get where it's
  told". A move that never settled could be either, so it names neither. The link was tried in
  the Systems tab by mouse and touch with a made-up finding, since no mechanism is registered
  without a robot: not tried on a real test.
  Recommendation: keep.
- **701. The mechanism walk shows the code's own lines.** Four of its checks are answered by
  reading the robot code, and finding the line is the slow part. The page now shows it, as it
  does for the joystick and limit-switch checks: where one SPARK follows another, where an
  encoder's conversion factor is set, where a loop's gains are set, and where a move gets a motion
  profile. It gives no verdict. When no line does the thing it says so, which for a follower or
  a profile is the answer. Lines somebody turned off are never shown.
  Recommendation: keep.
- **702. The first day back has the walk on it.** Everything in the Troubleshoot walk since 647 was
  tried in a browser, some of it with the simulator, none of it by a student at a robot, and the
  first-day list had no line for it. [ROBOT_DAY.md](ROBOT_DAY.md) has a new part F, ten lines: a
  student who has not seen it finds a real fault alone (the CAN break, before its cable is fixed),
  then the way back from another tab, a hand-over and back, a problem picked up the next day, the
  network check on the page and after a fix, a joystick check after a fix, the mechanism test's
  link, the code lines, and the walk by finger. The Checklist tab's First day back reads them from
  the page, as it does the rest.
  Recommendation: keep.
- **703. A walk for an arm or elevator that sags or drops.** The two mechanism problems were the one
  that stops short and the one that shakes. A mechanism that gets there and then sinks, hangs low,
  creeps lower through a match or falls at disable had no walk. The new problem (the 44th, under
  "One part doesn't work, or is weak") has eight checks: the code, read at the laptop, with its own
  lines shown (every motor in brake, and what the end of a move does); robot disabled (a hub that
  slips under the weight, a broken counterbalance spring); then enabled (holding mid travel for ten
  seconds, which is the gravity term; an arm level against upright, which is kCos; the hold
  current against its limit; and whether it still reads its hard stop after ten moves). Its first
  page says a disabled robot holds nothing up, and to keep hands out from under it. The three
  mechanism problems name each other. The REV setting names were checked against REVLib 2026.0.5.
  Its branch now holds seven problems, which did not fit a 1536x740 window in three columns: the
  second question shows up to seven in two columns, and by finger on a short window it drops the
  five-step strip above them. "A button or stick does nothing" got its own list of close problems.
  Not tried on a real mechanism.
  Recommendation: keep.
- **704. By finger, the problems close to this one are one button.** A problem's first page and its
  last list the problems close to it. By finger each link is a 44 px row. With three to seven of
  them, the first page ran out of its card on a 1536x740 window for 17 of the 44 problems once each
  had been walked before, and eight last pages did too. On a touch screen, two or more are now one
  button, "See the N closest problems". It opens them as cards, each with what it looks like, and a
  card opens that problem. With a mouse the links show, as before. On a short window the line of
  what the problem was before keeps to one row, and a tap or a click opens it: at its longest
  wording it ran to three rows and the first page scrolled inside. Walked at 1536x740 with every
  problem walked before: by finger 1,251 pages, no first or last page scrolls inside its card, and
  11 Fix pages do (the ones with a table of settings, by up to 77 px); with a mouse 1,251 pages,
  none. My earlier touch measurements were wrong in two ways. The probes clicked where a finger
  taps, and the full walk pressed Back to the list with the mouse after each problem. Either one
  puts the page in mouse mode, so every touch walk since 696 measured the problems after the first
  in a mix of the two modes that no laptop shows. The probes tap everything now, and report the
  mode on every page.
  Recommendation: keep.
- **705. Start here takes typed words.** Start here asks what kind of trouble it is, then which
  problem. A student who already has words for what they see had to map them onto the nine groups
  first. Beside the first question there is now a box, "Or type what you see". The problems the
  words fit take the nine choices' place, the closest first, each with what it looks like, and the
  student picks one: nothing opens by itself. Clearing the box brings the nine choices back, and
  words that fit nothing say so above them. The search reads each problem's title, what it looks
  like, its group and its checks, plus a list of students' words for the tool's words ("falls" for
  "sags", "joystick" for "stick"). It is pinned on 69 typed phrases that must put the right problem
  first, and every problem is found by its own title. I wrote the phrases: no student has typed
  into it yet, and the first day back has a row for that.
  Recommendation: keep.
- **706. By finger, Start here's first question fits a short window.** Found while measuring 705: on
  a 1536x740 window by finger, the third row of the nine choices ran 30 px out of its panel, so
  the first page a student sees by touch scrolled inside. It had since 651; the touch probes only
  measured the pages after it. By finger on a short window the five steps over the question now
  keep their names and drop the line under each ("How to think it through, step by step" still
  has their words). With a mouse, and on a tall window, nothing changes.
  Recommendation: keep.
- **707. A walk for an intake or roller that won't pick up, or jams.** Found with 705's box: "intake
  won't pick up" led to an autonomous problem and "conveyor jammed" to nothing, because no walk
  was about the part that takes the game piece in. The new problem (the 45th) sits with "One part
  doesn't work, or is weak" and has nine checks. Two read the code: every intake motor's current
  limit against the team policy, and what ends the intake command (a timer, or a sensor that
  sees the piece's front edge, stops it half in). Four are done disabled: nothing wound on the
  rollers, they turn freely, the belts and bands, and the squeeze on a piece pushed in by hand
  (the CAD gap is a starting point). Three run it on blocks: every roller pulls inward, the
  rollers keep turning with a piece in (Motors tab), and the sensor sees the piece every time.
  Its first page says rollers pull in sleeves, hair and fingers. That branch and "Goes, points
  or turns the wrong way" now hold eight problems each, so up to eight sit in two columns. The
  search no longer lists "tip" as a word for wheel slip. The checks are from practice with
  roller intakes: none has been tried on a robot.
  Recommendation: keep.
- **708. A walk for a robot that rocks, lifts its wheels or tips over.** Also found with 705's box:
  "robot tips over" led to a motor that gets hot. The lessons explain why robots tip; no walk
  used it. The new problem (the 46th) sits with "Shaky, sluggish or slipping" and has seven
  checks. Two read the code: the drive is slowed while an arm or elevator is up, and a
  SlewRateLimiter limits how fast the drive sticks change (the page shows the lines). Two are
  done disabled: the battery low and strapped, and all four wheels on a flat floor. Three drive
  on clear floor, in this order: a stop with everything stowed, from half speed and then full;
  a quick change of direction; and last, at a crawl first, with the mechanism raised. Live's
  Pitch and Roll are the reading. Its first page says a robot that tips can land on a person
  and never to catch it. The fix lowers the limiter's rate a step at a time, on both sticks
  (field-relative, either one can push the robot its narrow way). It never asks for a longer
  drive ramp, which the config check wants short because it slows every correction the drive
  makes; in autos it points at the path's max acceleration; it leaves the steering ramp alone.
  Both of our robots have no stick limiter today, only a 0.25 s drive ramp, so on them the code
  check answers no. Its numbers (half speed at full height, a rate of 2) are starting points.
  Not tried on a robot.
  Recommendation: keep.
- **709. A walk for shots that land in a different place each time.** The shooter checks were one
  that never reaches its speed and one whose speed surges. A shooter that gets up to speed and
  still scatters its shots had no walk, and typed into Start here it found nothing. The new
  problem (the 47th) has nine checks. Two read the code, and the page shows the lines: the feed
  waits for a test of the wheel's speed (a fixed wait is not one), and a velocity loop holds the
  speed (a fixed percent falls with the battery). Three are done disabled: the wheels' grip and
  hubs, a hood or plate that flexes, and test pieces that are alike. Four shoot: every piece
  waits at one spot, the wheel is back at its speed before each shot of three, it holds its goal
  on a used battery (a match still starts on a fresh one), and last, where the robot shoots
  from. Its first page says where to stand. Its tip opens the flywheel lesson, and 707's now
  opens the lesson on rollers. Not tried on a shooter.
  Recommendation: keep.
- **710. Start here's choices, regrouped.** Stuart's yes, 12-30. A mechanism's problems were split
  by kind of trouble across two choices, and 709 had no choice with room for it. "An arm,
  elevator, shooter or intake acts up" now holds the five of them. To stay at nine, "Won't
  connect" and "Connects, but won't run" are one choice, "Won't connect, or won't start", its six
  problems in the order a robot comes up. Each of the six names the two or three steps beside
  it on that ladder as the problems close to it, where it would otherwise have shown all five.
  The middle row of the nine is now the three about how the robot drives. No choice holds more
  than eight problems.
  Recommendation: keep.
- **711. One thing at a time, held by a test.** The walk shows a check as one question with Yes
  and No under it, and a fix as one numbered step for each sentence. Five older checks asked two
  questions at once ("Right on blue, wrong on red? Does the code mirror its paths…"), so neither
  answer fit. Each now asks one thing, and what the first question said is kept as the sign to
  look for. Eight fixes held a question of their own ("Still nothing? Swap the sensor."); each is
  now a step that says "if". One how-to-check asked a question of its own; it now says what to
  look at. A test holds it for all 319 checks: one question each, no question inside a fix or a
  how-to-check (but the deploy error it quotes), and no fix longer than four steps.
  Recommendation: keep.
- **712. "I did the fix" shows at once that it was pressed.** The press puts the fix on the record
  and reads the robot and its files again, and for some checks the networks: from a moment to
  fifteen seconds. Until that came back the page looked as if nothing had happened. A second
  press was a second fix on the record, and its answer, landing after the next step, put the
  page back on the check just left. Found by walking every page: on a slow moment the walk
  pressed twice, and a "Problem gone?" page went missing. Now the button says "Checking again"
  (or "Checking the networks") and both buttons wait; a second press does nothing; and an answer
  that lands after the person went on, to another step, another problem or the list, changes
  nothing. Tried in a browser with the answer held back two seconds, by mouse and by touch: one
  check asked, one fix on the record, and the list stayed the list.
  Recommendation: keep.
- **713. A problem being opened says so at once, and problems open one at a time.** A problem
  takes about a third of a second to open, longer on a busy laptop: its checks are read against
  the robot's files and logs first. Until then the list looked as if the press had missed. A
  second press was a second open at the same moment, and the page could end on one problem while
  the tool's open case was the other's. Shown in a browser by holding the first answer back: the
  page showed the motor problem, and the "No" pressed there went into the record of the lights
  problem. Now the card pressed is marked at once and the tab waits; the other cards dim if it
  takes longer than a fifth of a second; and problems open in the order pressed, each after the
  one before it is open. If the server never answers, the tab is live again after eight seconds.
  Tried by mouse and by touch with the first answer held back: the page ended on the problem
  pressed last, and its record took the answer.
  Recommendation: keep.
- **714. By finger, All problems shows every card whole.** By finger every button is at least
  44 px tall. In the pane that scrolls, each row of cards took that floor as its whole height:
  all 47 cards were cut to 44 px (70 px on the big screen), their words running on under the card
  below, and the switch over the groups was squeezed to 30 px with its names cut. By mouse
  nothing was cut, which is why no check had seen it. Found by measuring every button on
  Troubleshoot's first page in each of its eight views. Now a row is as tall as its tallest card
  and the switch keeps its height. Measured again at both screen sizes, by mouse and by touch:
  nothing is cut in any view, and the page still does not scroll.
  Recommendation: keep.
- **715. An answer goes into the record of the problem the page shows.** The tool keeps one open
  case. An answer, a note or "it's fixed" went into that case whichever problem the page that
  sent it was showing. With the tool open in two browser windows, each on its own problem, what
  was pressed in the first went into the second's record. Now what a person did names its
  problem. The tool refuses it when another problem's case is the open one, and the page opens
  its own case again and sends it again. Tried with two windows: the "No" pressed in the first
  landed in the first's record, and the second's record did not change.
  Recommendation: keep.
- **716. A problem for a new noise.** A noise is often the first thing a student notices, and
  no problem asked about one: typed into Start here, "chain skipping" found the auto that skips a
  step, "gearbox grinding" found the gear ratio, and "squeaking" found nothing. The 48th problem,
  "A new noise: grinding, clicking, squealing or rattling", sits under "One part doesn't work, is
  weak, or is noisy". Its first page says to find a noise with eyes and ears, not fingers. Six
  checks are made with the robot off: what is loose, a turn by hand, the gears, chains and belts,
  what slips on its shaft, what rubs. Then it listens on blocks for the one that sounds unlike its
  twins and for a buzz while holding still (that one is the gains, and it sends the student to
  the shaking problem), and last for a click only under load, which is teeth skipping. What each
  sound means and what to do about it are general shop practice, not measured on our robots.
  Recommendation: keep, and have a mentor who builds read its nine checks.
- **717. The search knows "turn on", a tripped breaker and "showing".** Forty phrases a student
  might type were tried against the search. "Robot won't turn on" was read word by word and found
  the motor that won't turn; it now finds no communications, then nothing moves. "Breaker
  tripped" found the limit switch; it now finds the problem for power that cuts out. "Camera not
  showing on dashboard" found the LEDs, whose problem "shows" the wrong thing; it now finds the
  camera. Starting "on red" and speeding "up" are still read as before.
  Recommendation: keep.
- **718. No communications starts with: is the robot on?** The walk for "The Driver Station
  shows no communications" asked about the laptop four times (the Driver Station's year, its team
  number, the network, the address) before it looked at the robot. With the robot off or its main
  breaker tripped every one of those fails, and each sends a student to change a laptop setting
  that was right. Its first check now looks at the robot: the power distribution hub's display
  lit and the radio's PWR light on. Its fix is the battery, the main breaker, then the radio's
  power wires, and it says not to press in a breaker that trips again. A person answers it; the
  network check has no word on it.
  Recommendation: keep.
- **719. A check that asks for the robot off says "Robot off".** Over each check the page names
  where the robot must be. Twenty-two checks ask for the robot off ("Robot off, is every Powerpole
  pair slid together flush"), and the page said "Robot disabled" over them. Disabled, the robot
  still has power, and those are the checks where hands go into wiring, gears and chains. The
  chip over them now says "Robot off", and its tip says what off means. Three of the 22 sat
  between two robot-off checks without saying it (the gears and the chains of the noise problem,
  and the CAN plugs after a hard hit); they say it now, so the chip never reads off, disabled,
  off. A test holds that.
  Recommendation: keep.
- **720. "No, start over" shows that it was pressed.** On a problem picked up again after hours,
  "No, start over" reads the robot and its files again before the first page comes back. Until
  then the page did not change, and a second press wrote a second "started over" in the record
  and read everything twice. The button now says "Starting over" at once, both buttons wait, and
  a second press or the N key does nothing. If the tool can't be reached, both buttons are live
  again. Tried in a browser with the answer held back 1.8 s, by finger and by mouse: one line in
  the record and one read, after three presses.
  Recommendation: keep.
- **721. Typed words about a status light, or about parts coming loose, list the lookup first.**
  Start here's box found problems only. "Spark blinking red" listed the CAN problem and the LED
  strips, and "wheel fell off" listed the robot that tips over. Both have a better answer that is
  not a problem's walk. A light word with a color, a blink or a device ("rio light red", "radio
  light off", "RSL") now lists "Look up a status light" first, and its card opens Status lights
  on the device that was named. "Fell off", "came loose" and "loose" list "Check the build
  quality" first. The problems still follow, six cards in all. Words about the robot's own LED
  strips ("LED strip stuck on red") still find the LEDs problem and no lookup.
  Recommendation: keep.
- **722. Six more things a student types find their problem first.** Forty more phrases were
  tried. "Arm stuck" found the intake that jams, and "the arm doesn't move" found the arm that
  shakes: both now find the arm that doesn't get where it's told, then the motor that does
  nothing. "Robot keeps restarting" found the problem for after a restart: it now finds power
  that cuts out, and "code keeps restarting" finds the code that crashes. "Robot too fast" found
  the robot that tips: it now finds driving that is hard to control. "Arm fell" found the robot
  that tips too: it now finds the arm that sags. "Loose wire" found the robot that drives
  sideways: it now finds power that cuts out and the CAN problem. "Robot won't move" still finds
  "Enables, but nothing moves": a test caught the first attempt taking that away.
  Recommendation: keep.
- **723. Every "How to check" begins with what to do.** A check's page prints the first sentence
  of "How to check" on a line of its own, as the thing to do first. In 218 of the 329 checks that
  sentence was a place ("Config tab."), a part or a fact, and what to do came after it or was
  left out. Each now begins with the action: "Open the Config tab and read the steering ramp
  rate.", "Read the Driver Station's voltage with the robot disabled.", "Run the network check.
  It reads the last log for a controller that rebooted." What came first now follows it. 237
  lines changed. A script compared every old line with its new one: no number, code name or part
  name was dropped. A test holds the rule for checks written after this. The wording was written
  from the lines already there, and no student has read it yet.
  Recommendation: keep, and have a student read a few aloud.
- **724. Every numbered step of a fix is something to do.** A fix of more than one sentence is
  printed as a numbered list, "How to fix it, one step at a time". In 58 fixes one of the numbers
  was not a step: a fact ("It never drives the robot."), a label ("LED off: its power plug, then
  its port on the PDH.") or a bare part ("12 AWG on a 40 A breaker."). A fact now rides on the
  step it explains, a label is an "If" with the thing to do after it ("If its LED is off, check
  its power plug, then its port on the PDH."), and a bare part is a step ("Use 12 AWG wire on a
  40 A breaker."). The same script found nothing dropped, and a test holds the rule. Both changes
  were walked together, all 48 problems by finger and by mouse on a laptop's window: 1,399 pages
  each, no errors, and every Test page fits. Two reworded lines had each added a line to a page,
  and were shortened until the pages were as before.
  Recommendation: keep.
- **725. The hands-on mechanical checks have a drawing.** Of the checks done with the robot still,
  103 had no picture. The electrical ones did: a connector seated, a light's pattern, a chain of
  controllers. The ones done with the hands on a chain, a gear, a roller or an arm had words only
  ("it gives a little and does not hang slack"). Six now show what right and wrong look like,
  beside the check, drawn in once and then held to study: a chain's run pressed in the middle,
  with one that hangs slack and two sprockets out of line; gears with grease, a chipped tooth and
  metal dust; a game piece under an intake roller too loose, squeezed a little and too tight; an
  arm rocked while its motor's sprocket is held; a robot rocking with paper slid under one wheel;
  and the wheel that binds, already drawn, on the noise problem's turn-it-by-hand check. Right
  and wrong are marked by a check mark, an X and words, not by color alone. No drawing gives a
  number: how tight is tight differs by mechanism. Looked at in both themes, and the four
  problems walked by finger and by mouse: 148 pages each, nothing scrolls, no errors. The
  drawings are general shop practice, like the noise problem's checks.
  Recommendation: keep, and have a mentor who builds look at the five new drawings.
- **726. The first line under How to check is never only where the robot is.** The page prints a
  how-to's first sentence on a line of its own, larger than the rest: the thing to do first. In
  six checks that line only set the scene ("Robot off.", "On the floor, slowly.", "Clear floor,
  nobody beside the robot."), and the student had nothing to do yet. Where the robot must be now
  rides on its step, after a colon: "Robot off: press the middle of each run with a finger." What
  right looks like follows on a line of its own. Two more how-tos that ran the place and the step
  together with commas use the same colon, and one fix whose first numbered step was "Robot off."
  now says "Turn the robot off." A test holds it: a first line that begins with where the robot
  must be also says what to do. The checks marked as done with the robot off are the same 22.
  The nine pages were looked at by finger at the small size: nothing scrolls, no errors.
  Recommendation: keep.
- **727. A check that takes several actions numbers them, like a fix.** The Fix page prints a fix
  as numbered steps. The Test page printed How to check as lines, the first larger and the rest
  smaller, whether a line was the next thing to do or what the last thing shows. In 48 of the
  329 checks a second or third thing to do read like a note under the first ("Enable on blocks
  and let the sticks go. Let a mechanism hold its place. Listen for a buzz, a whine or a
  chatter."). Those checks now print "How to check, one step at a time", each thing to do
  numbered, and what a step shows on the smaller line under it. A check with one thing to do
  prints as before. A sentence is a step when it begins with a doing word, alone or after
  "Then"; a test lists all 48 checks, so a reworded check is read again before its numbering
  changes, and holds the split of sentences to the page's own. Six how-tos were reworded so
  that every numbered line is something to do: a fact that began with a doing word ("Drive buzz
  is almost always...") no longer does, a step that began with a place begins with the action,
  and on the tipping problem's raised check, keeping people clear is step 1. All 48 problems
  walked by finger and by mouse at the small size, 1,399 pages each: no errors, every Test page
  fits, and by mouse nothing scrolls anywhere.
  Recommendation: keep.
- **728. No line of a check hides a second sentence.** The page prints a how-to a sentence to a
  line, and splits where a full stop is followed by a capital. Two how-tos had sentences that
  began with code, in lower case ("whileTrue(...) runs it only while the button is held."), so
  the page printed them as one paragraph: the button problem's binding check was a single line
  of 42 words under How to check. Those sentences now begin with a word ("With whileTrue(...)
  it runs only while the button is held."), and each kind of binding prints on a line of its
  own. A test holds it for every how-to and every fix: no printed line holds a full stop and
  then a word in lower case, and no how-to line is longer than 200 characters. The two pages
  were looked at by finger at the small size: nothing scrolls, no errors.
  Recommendation: keep.
- **729. A card that would scroll inside folds what matters least first.** Stuart's yes, 12-30.
  By finger on a short window (1536 by 740), eleven Fix pages were taller than their card: the
  ones with a table of settings to flip, and the ones the tool found. The card scrolled inside,
  by 7 to 77 px, and "More below" covered the table's last row or the button under it. The page
  now measures a card after drawing it and, only while it is too tall, folds a level at a time:
  its rows sit closer; then the line that repeats the check's question goes; then, on a Fix
  page only, the line that counts the checks. Three of the eleven needed only closer rows; the
  rest lose the repeated question, and the tallest the count line too. A Test page never loses
  the line that says where the robot must be. Nothing that says the cause, the fix or the
  answers is ever folded, and a card that fits is left as it was, so with a mouse and on the
  big screen nothing changes. A card that still did not fit would say "More below" as before.
  All 48 problems walked at the small size, 1,399 pages each way: by finger and by mouse no
  page scrolls inside its card, and no errors.
  Recommendation: keep.
- **731. By finger no button loses its words, and the first page's pop-up never scrolls the
  page.** Every tab was swept at both sizes, by finger and by mouse: each view that a rail, a
  row of segments or the lesson list opens, about 325 views a mode, looking for a control
  whose words are bigger than its box or that something hides, and for a page that scrolls.
  At 1920 by 940 there was nothing. At 1536 by 740 there were two. On Troubleshoot's first
  page, "How to think it through, step by step" opens a pop-up that was taller than the room
  under its link, so the whole page scrolled: by 26 px by mouse and 82 by finger. Half of
  that was decision 727's doing: its numbered list took a class name the pop-up already had,
  so the list's two rules restyled the pop-up (a larger font, each source on two lines). The
  list has a name of its own now, and a test keeps a pop-up and a list from sharing one. The
  rest was older: the pop-up took its link to be in the top third of the window. It is now
  only as tall as the room under the link, measured as the link is pressed; past that it
  scrolls inside and fades at its bottom edge while more is below, like every other region
  that scrolls. In Match checks, Post-flight, by finger the "Compare autos" button lost its
  last letter: the six view buttons shared the row equally, and the 44 px floor a finger gets
  had replaced the words' own floor. Each button now starts from its words' width and shares
  what is left.
  Recommendation: keep.
- **732. Pressing a link that unfolds a section no longer opens its tip over it.** A control
  with a job keeps its tip for a hover, a press and hold, or Explain: a tap never both
  presses it and opens its card. The links that unfold a section were not counted as
  controls, so pressing "How to think it through, step by step" opened the pop-up and laid
  the link's own card over its first two steps; by finger the card stayed until its Close
  was pressed. More than a dozen such links across the tool carry a tip. They count as
  controls now: the card comes from a hover or a press and hold, as it does for a button. A
  test runs the page's own rule on a small tree: a press on such a link, on its words or on
  a term inside it opens no card, and a press on a term in a line of text still does.
  Recommendation: keep.
- **733. Run diagnostics' findings read as a list again, and fit their place.** Looking for
  other names shared the way 731's was turned up one more, older and worse. Decision 705's
  box for typed words ("Or type what you see") had been given the class of a finding in Run
  diagnostics' list. Since then each finding was drawn by the box's rules: one muted row,
  with its cause and its fix in columns a word wide. The first of five findings was 293 px
  tall and the list 1,319 px. The box has its own name now, and a finding is stacked lines
  again: what was found, where it was read from, the cause, the fix, the problems it shows
  up as. Under it was a second fault: a finding's headline did not wrap, and held the list
  511 px wide in a 360 px lane, so every line was cut at the right edge on both screen
  sizes. The headline now wraps and the list is as wide as its place: none of its 20 lines
  is cut, by mouse or by finger. Two tests stand guard over every page: no class is laid
  out two ways in the style sheet, and a class used on two kinds of element is on a list
  of ones that were looked at (eighteen are one thing on two tags; a new one fails until
  someone has looked).
  Recommendation: keep.
- **734. The network report opens at its top, with what to fix first.** "Check the
  networks" opens a window with every line the check read: 23 on the laptop it was tried
  on, 14 of them fine. The focus went to its Close button, at the far end, so the window
  opened scrolled to the last line (the internet, which is optional), with anything to fix
  somewhere in the 2,600 px above it. The window now opens at its top and says how many
  lines there are to fix and to look at. Those come first, each with the part of the check
  it came from, and the one-time fix for the adapter sits with them. Every line the check
  read is folded under them, in the order it read them; the walk's "See all it checked"
  opens that fold. Checking again, or opening the window a second time, starts at the top
  too. Tried by finger at the small size and by mouse at the large one: nothing cut,
  nothing wider than the window, no errors. Not tried on a robot's own network: a row for
  the first day back.
  Recommendation: keep.
- **735. A line the network report says to fix or to look at leads into its walk.** The
  report showed such a line with a paragraph on what it means (up to eleven sentences for
  a line from the Driver Station's log) and left a person to guess which problem to open.
  The walk that asks its checks one at a time, and already has the line as evidence on
  the check it belongs to, was a list away. Under each such line the window now says
  "Walk through it in Troubleshoot" and names the problems whose checks read that line:
  three at most, the easiest check first, each problem once. Pressing one closes the
  window and opens that problem. All 63 kinds of line that a check reads name at least
  one problem; a line about one kind of controller names only the checks about that kind.
  A line no check reads (a library a version behind) says nothing more than before, and
  the folded list of every line is unchanged. Tried with the real check and with made-up
  lines, by finger at the small size and by mouse at the large one: each link is a full
  finger target, nothing is cut, the problem opens on its first page with no tip card over
  it. Not tried on a robot's own network, where the lines to fix are the real ones.
  Recommendation: keep.
- **736. In Robot messages, a message the tool knows says what it means and names its
  walk.** The watch at the top of Troubleshoot explains the first six things the robot
  reports and sends people to Robot messages for the rest. That list had each message's
  own words, its count and its times, and so did the Messages pane beside a problem's
  question: a person was left to work out what "timed out while waiting for Periodic
  Status 0" asks of them. A message one of the tool's thirteen patterns knows now says
  what it means, the likely cause and what to try, and names the problems to walk
  through; a second message of the same kind says "as above". Beside a question the
  problem being worked is not named again, and a problem opened from there leads back to
  the check it was opened from. Two faults came out while trying it. The list is drawn
  again every two seconds, which would have replaced a link while it was being pressed:
  a list whose rows have not changed now keeps them and only its times and counts are
  written again (a press held across a refresh opens the problem). And by finger at the
  small size a list longer than the window scrolled the whole page by 76 px, because it
  allowed for a shorter heading than a finger-sized one: the view is now laid out like
  the other first-page views and the list scrolls inside itself. Tried with made-up
  messages by mouse and by finger at both sizes: nothing cut, the page never scrolls.
  Not tried with a robot's own messages: a row for the first day back.
  Recommendation: keep.
- **737. A question asks one thing; what counts as yes is on its own line under it.** A
  check's question is the heading a student answers Yes or No to. Fifty-two of the 301
  different questions carried more than the question in that heading: what a yes looks
  like, after a colon ("Is the robot on: the PDH's display lit and the radio's PWR light
  on?"), or when the check does not apply, in brackets after it ("One motor: yes."). The
  heading now asks only the question ("Is the robot on?"). Under it a line says "Yes
  means: the PDH's display lit and the radio's PWR light on.", and a second, smaller line
  carries the other case, with what to press ("One motor: answer Yes."). The words are
  the question's own, split where it already paused: 38 questions have a "Yes means"
  line and 15 the other case, one both. A colon that follows a condition ("Robot
  disabled: is ...") is left alone. The longest heading went from 157 characters to 145,
  and most of the split ones now fit on one line. The Fix step, the lane, the list of
  problems and the record of what was tried still show the question whole, and a screen
  reader hears the new lines with the Yes and No buttons. Every problem was walked by
  finger at the small size afterwards: 1,399 pages, 102 of them with a split question,
  none cut, none scrolling. Not read by a student yet: a row for the first day back.
  Recommendation: keep.
- **738. A long line of the network report leads with what was found; the rest is a
  fold.** A line read from the Driver Station's log explains itself in up to eleven
  sentences, and the report printed them as one paragraph. On the laptop it was tried
  on, three of the five lines to look at ran five to eleven sentences, and the last of
  the five was about two windows down. A line of more than three sentences now
  shows its first two, which say what was found and where to look first. The way into
  the walk comes next. The other sentences are under "More about this line", one to a
  line, closed until it is pressed. Nothing is left out or reworded, and a line of three
  sentences or fewer is the paragraph it was. The list of every line folds a long one the
  same way. With those five lines the window had 910 px to scroll by finger at the small
  size and now has 634 px; by mouse at the large size 549 px became 213 px. Each fold is
  a full finger target. Tried with the real check (counts only) and with made-up lines,
  by mouse and by finger: nothing cut, nothing wider than
  the window, no errors. Not tried on a robot's own network, where the lines are about
  today's session: the first-day row for the report asks about it.
  Recommendation: keep.
- **739. The box under Start here knows more of the words students type.** A student
  who can't place what they see in the six groups types it instead. 517 ways a student
  might type one of the 48 problems were written down, in five sets. The box as it was
  put the right problem first for 391 of them and among the first three for 468, and
  did not list it at all for 33. "Robot turned off" found the motor that does nothing,
  "not fast enough" found the driving that is twitchy, "robot flipped over" found the
  arm that shakes, "push code" found the robot that drives sideways when pushed
  forward, and "not showing up" found nothing, because each of its words counts for
  nothing alone. Now 472 are first, 514 are among the first three, 1 is not listed, and
  none of the 517 stands lower than it did. Two things were added. Twenty-four phrases
  of two or three words are read as one thing (turned off, not fast enough, flipped
  over, spin out, moves on its own, lost comms, in the middle of a match, takes
  forever, won't hold still). And the words students use for a problem that its own
  title doesn't have went from 242 words for 27 problems to 406 for 43.
  Each set was scored before its own words were added, which is the measure of what
  the list does for a phrasing it has never seen, and it is a plain one. The third set,
  after the first two sets' words, was unchanged: 79 of 105 first before and after. The
  fourth, after three sets, went from 82 to 84 of 107 first and from 101 to 99 among
  the first three. The fifth, after four, went from 81 to 90 of 107 first and from 98
  to 105 among the first three. So the list knows what it has been taught, and it began
  to carry over to new phrasings only once it held some four hundred. A word added for
  one phrasing also cost another its place more than a dozen times on the way ("spin"
  for a wheel that runs backwards took "wheels spin in place" from the wheels that
  slip). Each was caught by the sets and taken back or made a phrase, and the table of
  517 is now a test, so the next word added is weighed against all of them. Ranking
  another way was tried too (rarer words counting for more; the most typed words held
  first): no better on any set, so the ranking is as it was. All 517 phrasings were
  written for this, not typed by students: the first-day row asks for the real ones.
  Recommendation: keep.
- **740. The box reads a slip of the fingers as the word it was meant to be.** A
  student types fast, in a pit, often on a touch screen, and the box matched whole
  words: "ds wont cnonect" found nothing. The phrasings of 739 were typed again with
  one slip in the longest word of each: two neighbors swapped, a letter dropped, a
  letter doubled, or the key beside it. 489 of them have a word long enough. The box
  as it was put the right problem first for 294 of those, against 445 typed right, and
  did not list it at all for 83. Now a typed word that is not a word is read as the
  problems' word one slip away from it, and the line over the question says so: "Read
  cnonect as connect: 3 problems fit, the closest first. Pick one, or type it again."
  With the same slips 430 are first and 6 are not listed; two more sets of slips gave
  438 and 432 first. A phrasing typed right is read exactly as before: none of the 517
  changes. Telling a slip from a word the problems just don't know takes a dictionary,
  and the tool's own lessons, tips and manual stand in for one (5,500 words). Without
  them one ordinary word in 20 was read as another ("strange" as "strong"). With
  them, of the 3,790 ordinary words in this folder's documents, 50 are (one in 76), and
  the line shows each one, so a wrong guess is seen. The first letter has to be right. A
  word of four letters is only mended when two of its letters are swapped ("gryo"),
  and shorter ones are left alone, so "coms" and "whel" are still not read. Tried on
  the page by finger at the small size and by mouse at the large one, with one, two and
  three slips: the line stays one line, nothing is cut, no errors. The slips were made
  by a program, not by students' thumbs: the first-day row asks for the real ones.
  Recommendation: keep.
- **741. The lookups read a slip too.** Words about a status light, or about parts
  coming loose, are answered by a lookup before the problems. The lookups read the
  words as typed, so 740's mending did not reach them: "sprak blinking red" offered no
  status-light lookup, "roboiro status light orange" offered it without its device, and
  "screws came losoe" did not offer Build quality. Their own words (the colors, the
  blinks, the devices) were not among the words a slip could be read as either:
  "magneta" was read as magnets and "staus" as stays. Now the lookups read the mended
  words, their words count as strongly as a problem's own, and of two words as strong
  the likelier slip wins: two letters swapped, then a letter dropped or added, then a
  letter changed. Twelve phrasings about a light or loose parts, each with a slip, all
  offer their lookup, with the device where one is named. The slips of 740 score the
  same (430 of 489 first), nothing typed right changes, and 53 of 3,800 ordinary words
  are misread (one in 72: three more than before, because there are more words to be
  read as). Recommendation: keep.
- **742. A fix names the safe state before a wrench or a plug.** Six problems' walks
  were read as plain text by a reader that had not written them. Its findings were
  claims until each was checked against the checks themselves; these held. The battery
  check (in "Stutters, browns out or reboots" and "Dies or stops after hitting a wall")
  said to grip each lug "at the main breaker and the PDH": the PDH has no lugs, it
  clamps bare wire under a lever. Its fix put a wrench on the lugs with the robot off,
  and with the main breaker off the battery's lead is still live up to the breaker.
  Now the lugs are where a robot has them (the battery's two terminals, the main
  breaker's two studs), and the fix starts by unplugging the battery, then one battery
  terminal at a time with the wrench kept off the other. Three fixes said to tighten a
  PDH port: they seat the wire again (lever up, wire in fully, lever down). The wire
  check asked for "at least the gauge its breaker needs", and gauge numbers run
  backwards: it asks for at least as thick, and says a smaller number is thicker.
  Looking wider than the six: twenty-four more fixes pulled, pushed, crimped or swapped
  something wired, or put hands into a mechanism the check had just run, without
  saying the robot goes off first. Each now starts Robot off (or says it at the step),
  and says when to power up again where the next look needs power. A motor turned by
  hand with its leads unplugged is marked Robot off. A test holds the rule for every
  fix from here on: 32 fixes on something wired, each with its state, and none after a
  run on blocks or the floor that puts hands in unsaid. The wording is mine and no
  mentor who builds has read it: the first-day row asks for that. Recommendation: keep.
- **743. The auto-tuner's pause can't miss Continue or Stop.** Found by a test that
  failed once on a busy build machine: Stop was pressed on a paused tune, and a minute
  later the tune still said paused. At each of its eight pauses the tuner showed
  "paused", then cleared its wake flag, then waited. A Continue or Stop that landed
  between the first two was wiped out by the clear, and the tune waited for ever:
  "paused" after Stop, "running" after Continue, with nothing running. A person is
  rarely that fast, but a key held down or a slow laptop can be. Now the flag is cleared
  after the wait, in one place, so a press is never lost, and a Stop pressed while a
  round still runs also passes the next pause. A test presses Stop, and another
  Continue, at the instant the state turns paused: both hung on the old order and pass
  now. The 33 test files that use the tuner pass. Not tried on a robot: nothing in how
  a tune runs or scores changed. Recommendation: keep.
- **744. A fix that changes the code or a file says to deploy.** A change to the
  code, or to a file the robot reads when it starts, does nothing until the code is
  deployed. Thirty-seven fixes said so; thirty-three did not ("Flip invertedIMU in
  swervedrive.json.", "Negate getLeftY() where it enters the drive command.", "Add a
  deadband"). A student who made the change and pressed I did the fix was asked to
  test a robot that had not changed, and the walk then said the fix had not worked.
  Each of the thirty-three now has the deploy as its own step, before the test that
  needs it, or in the step that makes the change where the fix offers two ways ("in the
  code and deploy, or swap in a new controller"). Three fixes that name code and
  change nothing (a pointer to another problem, a firmware install, a cable to look
  at) are left alone, by name. No fix is longer than four steps. A test holds the rule
  for every fix from here on. It finds a fix by the words it uses for code and files,
  so a fix that changes code in words it does not know would slip past it.
  Recommendation: keep.
- **745. A check can be answered as it is asked.** From the same read, checked
  against the checks: nine could not be answered as written, or gave the wrong answer
  when done as written. The radio check wanted SYS solid, and on a cable into the
  radio with no access point near SYS blinks: a tethered team answered No and was
  sent to set the radio up again. It now says on a cable, with PWR solid, the answer
  is Yes. The path check said what to answer when every path is near only in its
  cause, which shows after a No: that is with the question now, with what near means
  (6 in and 5 degrees, the numbers the list uses). "Is every silent controller
  powered" came before the check that finds which are silent: it asks about every
  controller's light. "Pushed down by hand, does it stay put" asked the wrong thing
  of a disabled mechanism, which gives when leaned on: it asks whether every hub
  stays lined up with its shaft. "Does the pose x go up" holds on Blue only, so both
  checks that ask it set the Driver Station to Blue first. "Is the drive feedforward
  measured" said to run the test, which is the fix: it asks whether the test has been
  run on the floor and saved. "Move the RIGHT module" read as the right-hand side:
  the module you picked. The 60-ohm check names the meter's setting and the two
  wires by color. The five checks that read the newest log ask for a hard drive or a
  match first, and the motor temperatures are read right after one. Not tried on a
  robot: that SYS blinks on a cable, and that x falls on Red, are in the first-day
  rows. Recommendation: keep.
- **746. A check names this robot's own address.** Eight checks wrote an address as
  10.TE.AM.2 and left a student to work the numbers out of the team number: the
  robot's, the laptop's static one, the access point's, the camera's. With the team
  known (the number typed at the top while that robot is wanted, else the project's)
  the page says 10.17.45.2 for team 1745, in the question, how to look, the cause and
  the fix, and in the cause and fix a sweep shows. With no team known the text stays
  as written. The Driver Station team check's cause read "another team's address
  (10.TE.AM.2)", which would have called this robot's address another team's: it now
  ends "this robot's is" and the address. The robot-answers check's short name held
  the address, and an answer is filed under that name, so the name is "Robot answers"
  now: an open case asks that one check again. Three checks ended "After the match
  lists them too", a view on the Checklist tab: they name the From the logs view on
  Troubleshoot's first page, which is the same checker. Not done: the status-light
  lookup's sentence with the access point's address, the tips and the lessons still
  write 10.TE.AM. Not tried on a robot: a first-day row pings the address the page
  names. Recommendation: keep.
- **747. The fix that counts gear teeth says where the count goes.** When the
  measured kV does not match the motor, the fix said to count the pinion and spur
  teeth and measure the wheel, and stopped: nothing about the file, so the rule that
  a fix which changes a file says to deploy (744) never saw it. It now goes on: put
  the ratio and the diameter, in inches, in physicalproperties.json, deploy, and run
  the Feedforward test on the floor again. Both years' files keep the two numbers in
  that file. The straight test's fix for a module that seems geared differently said
  to count a pinion and stopped the same way: it ends with the file and the deploy,
  or the measured wheel scale. Four checks from the same read still give no number for good (a lift
  that feels as light as it used to, a holding current well under its limit, vision
  poses close to odometry, a belt tight enough): the tool has no number of its own
  for them, and one made up here would be a guess. Recommendation: keep, and ask a
  mentor who builds for those four numbers.
- **748. A cause is said in short sentences.** Thirteen causes ran one sentence
  past 30 words, the longest 43, most with a colon or a semicolon where a full stop
  belonged: the cause is what a student reads right after answering No. Each is now
  two to four sentences, what is wrong first, with every fact kept. One ran on only
  because the page starts a sentence at a capital and its next one began with kP.
  The longest sentence of any cause is 30 words now, and a test holds it there. Not
  shortened: one question, five how-tos and nine fixes over 30 words, most of them a
  list in brackets, where a split would change the numbered steps. Recommendation:
  keep.
- **749. A step of a fix does one thing.** The page numbers a fix's sentences, and
  a fix of one sentence gets no numbers. Nineteen fixes held two or three things to
  do in one sentence, joined by a semicolon or commas: "Give it time to boot; reseat
  that cable at both ends" read as one step. Each thing to do is its own sentence
  now, so the page numbers it, and no fix went past four steps. An either-or ("rolling
  backward, flip ...; rolling forward, capture ...") is two steps that each start
  with If. Four of the nineteen changed the code or a file without saying where or
  to deploy, in words the rule of 744 does not look for: measured module locations
  now go, halved and in inches, into each module file's location with its sign, and
  slower status frames are deployed. A test holds two rules: no step joins things to
  do with a semicolon, and none lists three. Not done: a step of two things joined
  by "and" ("Seat it and tug") is still one step, and the fixes that say only to
  lower or raise a current limit do not say where. Recommendation: keep.
- **750. A how-to that opens a tab has a button that opens it.** Twenty-eight checks
  said "Open the Config tab and read its check" (or the Live view, Motors, Systems,
  the Checklist) and left the student to find the tab, while fifty-one other how-tos
  that say the same had a button. Each of the twenty-eight has one now: fifteen open
  the Config tab, six Live, two Motors, four Systems and one the Checklist, which the
  page's buttons could not name before. As the tab opens the page says what to read
  there, and the row under the tabs leads back to the check. A how-to that opens
  another program's window (the Driver Station, Device Manager, PathPlanner,
  PhotonVision) has no button. A test holds the rule. Recommendation: keep.
- **751. A fix that changes a swerve current limit says where it lives.** Five fixes
  said to raise, lower or cap a drive or steering current limit and nothing more.
  The limit is in physicalproperties.json (currentLimit, or statorCurrentLimit on
  2027 code), and a change there needs a deploy: four of the five say both now. The
  fifth, the auto check that the limit is under traction, said "Lower the drive
  current limit" where the Config tab's own line says not to change it from its
  estimate: the fix is to run the slip test and use the limit it recommends. Not
  tried on a robot. Recommendation: keep.
- **752. A problem opens whatever its saved case holds.** Two page walks run at
  once against one copy of the tool, by mistake, showed both halves of a fault. The
  server checked an answer against the open case and then wrote it in "the open
  case", which another request had changed in between: the answer landed in another
  problem's record, under a check number that problem may not have. The page took
  the walk's place from the record's check numbers as they stood, read a check that
  isn't there, and the problem would not open at all for as long as that case was
  the one carried on (up to fourteen days). A record kept by an older version of
  the tool, from before a check was moved or taken out, could do the same after an
  update. Now the server writes an answer, a note or "it's fixed" in the case it
  checked, or refuses it and the page opens its own problem again and sends it
  again; and the page walks only the answers that fit the checks the problem has
  today, by number and by name. A stray answer already in a record still shows in
  What we tried. Recommendation: keep.
- **753. One Fix page was 11 px taller than its card.** "Deploy the code" as a
  third step (744) pushed the Fix page of "A module shakes, buzzes or twitches",
  check 5, past its card on a touch screen at 1536x740: the button that opens the
  Guide's hand check was half under the edge, with "More below" over it. It was the
  only one of 319 Fix pages that scrolled inside. Its first step took two lines to
  name two settings that the second step and the table under it name as well: it
  is "Flip the setting the hand check names, for that module." now, and the page
  fits. Recommendation: keep.
- **754. No sentence of a check runs past 30 words.** After the causes (748), one
  question, five how-tos and eight fixes still had a sentence of 31 to 46 words.
  Thirteen are split or trimmed: each thing to look for or do is its own sentence,
  and no fact went. Two fixes changed past their length. The loop-overrun fix moves
  work out of the loop, which is a change to the code, and now ends "Deploy the
  code". The frame-isolation fix said "insulate it" in the middle of a sentence;
  it is a step of its own, "Put insulation between it and the frame". One sentence
  stays long: the fix that counts gear teeth carries a table of eight MAXSwerve
  ratios in brackets, and outside the brackets it is 13 words. A test holds the
  rule for questions, how-tos and fixes, with that one table named. Not tried with
  a student. Recommendation: keep.
- **755. The deploy is a step of its own.** A fix that changes the code or a file
  says to deploy (744), but nineteen said it at the end of another step: "Fix
  that, and deploy", "Save it, and deploy the code". A student who does the first
  half and presses "I did the fix" tests the old code and is told the fix did not
  work. In each the deploy is its own numbered step now. Where the step gave two
  ways and only one changes the code (a deadband or a new controller), the two
  ways stay one step and the next is "Deploy the code if you changed it". Three fixes
  that are a list of branches ("If it counts down, flip inverted.drive in that
  file and deploy") keep the deploy inside its branch, and a test names them. The
  intake fix said "Deploy and run it again": the next page of the walk is the test
  again, so it says "Deploy the code". No fix has more than four steps.
  Recommendation: keep.
- **756. A fix that says to deploy has the button that opens Deploy.** Of the
  fixes, 84 say to deploy, and three checks had a button for it. The Guide's steps and
  the note after a file is written already carry "Deploy..."; the Fix step of a
  walk did not, so a student left the page to find it. Now the Fix step's row of
  buttons holds Deploy... on 81 checks in 38 problems: wherever a step of the fix
  is the deploy, or a branch ends in it. It opens the same window as everywhere
  else, which builds first, will not start while the robot is enabled or a test
  runs, and asks before it writes. Not on the check of "The code won't build or
  deploy" that sends the student to the folder VS Code has open, where the tool's
  copy may be the wrong one. Not pressed with a robot connected: the first-day
  row asks for it. Recommendation: keep.
- **757. A fix that changes the code in other words says to deploy too.** The
  earlier pass looked for fixes that write a value. These fourteen change code or a
  module's file in other words, so it missed them: "guard that code" after a crash, a limiter rate
  lowered a step at a time, a command that never ends, a zero offset set in the
  code, a module's inverted.drive matched to the rest, and five that send the
  student to capture an offset again. Each now has the deploy as a step, and with
  it the Deploy... button (96 checks in all). A rate lowered a step at a time says
  "Deploy the code after each step". The three fixes about a mixed drive inversion
  name the value (inverted.drive in that module's file) and put it first. "Guard
  that code" became "Fix that line so the code handles the value the hit gave
  it". No fix grew past four steps, and the tipping problem's stay at three. The
  full walk by finger found one page the second step made 27 px too tall for its
  card: the Fix page that also holds the tool's finding and its table of settings
  to flip. A card that is still too tall now folds one level more: the line over
  the steps goes, and the steps, the cause and the table stay.
  Recommendation: keep.
- **758. One more fix says where the drive current limit lives.** The last check of
  "Dies or stops after hitting a wall" said to keep the limit near the slip
  current, without where the limit is or what to do about it. It now says to
  check it in physicalproperties.json, lower it if it is higher than the slip
  test's number, and deploy if it changed. Recommendation: keep.
- **759. The status lights name this robot's access point.** The radio's two SYS
  rows ended "At home that is the access point radio (10.TE.AM.4)", the one
  address in a walk that 746 left as a pattern. With the team known the row says
  10.17.45.4 for team 1745, by the same rule as the checks: the number typed at
  the top while that robot is wanted, else the project's. With no team known it
  stays the pattern. The tips and the lessons still write 10.TE.AM, on purpose:
  they explain the pattern, and each gives a worked team beside it.
  Recommendation: keep.
- **760. A press parses the saved cases once, not five times.** Every answer, note
  and fix on a walk looks its case up in the file of saved cases, four to six
  times a press, and each look parsed the whole file. Found because the page walks
  that test Troubleshoot had written 59,000 lines there, and a full walk had gone
  from 20 minutes to 40: one look took about a second. A season's cases are a few
  thousand lines, about a tenth of a second a look by the same measure, so a
  pause of half a second after every answer by the end of a season. The file is
  now parsed again only when its size or its time has changed, which every entry
  added does. What a look returns is unchanged: the age limit is applied at each
  look, and each look gets copies of its own. On the 59,000-line file a look is
  0.13 to 0.22 s after the first. Each look still builds every case to find one:
  not changed here. Recommendation: keep.
- **761. A fix done without its deploy says so before the robot is tested again.**
  Of the fixes, 82 have a deploy step of their own, and the walk took "I did the
  fix" at its word. Without the deploy the robot was tested as it was: the check
  failed again, or the tool read the corrected file, called it fine, and the
  problem was still there, so the walk moved on with the real cause marked fixed.
  The robot code picks a new number each time it starts, and a deploy restarts
  it. Each No in a case (a person's or the tool's) now carries that number. While
  it has not changed, the Test again page and the page that says to try the robot
  say that no deploy has reached the robot, with Deploy beside it. The note goes
  when the code restarts, without the page being redrawn, so a note being typed
  stays.
  Nothing is said with no robot connected at either moment, for a robot without
  the library, for a fix whose deploy depends on something ("if you changed it"),
  or in the problem about deploys that fail, where the deploy is the test. Tried
  against the simulator: the note showed on both pages, went when the code was
  stopped, and stayed gone when new code connected. A walk of every page by
  finger with the simulator connected, the note on wherever it can be, found three
  Test again pages a few pixels too tall with the first wording: the note is now
  two short sentences with the button beside them. Not covered: the Fix page that
  comes back when the tool checks again and still finds the cause.
  Recommendation: keep.
- **762. A connected robot answers the checks that ask what it shows at rest.**
  With a robot connected, 41 Test pages said the robot answers them and 35 of
  those showed nothing from it: the robot's own checks speak only when something
  is wrong, and three readings could say "fine". Six checks ask what a robot
  shows while it sits still: are a module's controllers on CAN, does the robot
  hear every controller, does a SPARK report a fault, is the gyro connected and
  ready. Each now shows the reading as a suggestion the student still answers:
  all 8 swerve motor controllers answer on CAN, press Yes if you agree. A
  controller that is not heard, or a fault, is named and suggests No.
  A reading that is fine now does not outrank a log's warning on the same check:
  what comes and goes was there when the log saw it. A SPARK that is not heard
  reports no fault, so with one silent the fault reading says nothing. The
  simulator gives none of these: the library counts every simulated controller
  as heard. Run diagnostics is unchanged: a suggestion is not a finding.
  Tried against the simulator before that last rule went in: all six pages showed
  their reading and fit a 1536 by 740 window by finger. The first wording made
  one page 5 pixels too tall, so the two checks that ask "on CAN, with no faults"
  get one line. Not covered: the other 29 pages ask about motion, heat or a hand
  test, where the robot can only speak when it sees the fault; and the motor that
  does nothing, where the tool can't know which motor is meant.
  Recommendation: keep.
- **763. A reading that says "right now" is kept so while its page is open.**
  A Test page's evidence was asked when the problem was opened, when the tab was
  come back to and when a fix was checked. A check reached minutes later showed
  the robot as it was then, under the words "right now": a plug pulled since, an
  E-stop pressed since, a robot that had gone. With 762 that matters more: its
  readings are of things that come and go.
  While the Test page of one of the 16 checks that read the robot is shown, the
  page asks every three seconds what the robot says at this moment (a read of a
  few milliseconds) and compares it with what the page was drawn from. Only on a
  change is the evidence asked again, which redraws the page. Never with a note
  half typed, a field in use, a window open over the page, a fix being checked
  or a test running. A battery's voltage moving within its level changes
  nothing.
  Tried against the simulator: the reading went within 8 seconds of the robot
  leaving and came back when it returned, and with a note half typed the page
  was left alone until the note was emptied. Not covered: the robot's own checks
  (a wheel flagged while it is driven) still reach a page only when its evidence
  is asked again; and while a note is half typed the reading can be old.
  Recommendation: keep.
- **764. What the robot flags while a check is being tested is said on that check's page.**
  Thirty-three checks say the robot can answer them, because its own checks
  flag what they ask about: a wheel turning opposite to its command, a module
  off the CAN bus, a motor at stall. A flag lasts as long as the fault. The
  page asked for evidence when it opened and when the tab was come back to, so
  a wheel that ran backwards while it was driven, or a module that dropped
  while its plug was wiggled, was flagged and gone again before the page
  asked. The robot saw the very thing the check tests for, and the page said
  nothing.
  Every reading of the robot (ten a second) is now looked at, whichever tab is
  open. A flag the check reads, raised while its Test or Test again page is
  the walk's page, is kept until the walk leaves that page and is said on it
  in an orange box: "While this check was open, the robot flagged: Module
  frontleft: wheel is turning opposite to its command. Press No if you agree,
  even if it is fine again now." More than one is counted ("and 2 more
  flags"). The page is not redrawn, so a note being typed stays. While the box
  shows, the line that says who can answer is gone, and so is a "looks fine,
  press Yes" from before the flag; a card still too tall keeps the first
  sentence of each line of its how-to.
  Tried with made-up flags against the simulator, by finger at 1536 by 740:
  the box showed on all 62 pages that can hold it and no card scrolled
  inside. Not covered: never tried with a real flag from a real robot; the
  flag is a suggestion (the student still presses No) and is not written into
  the case's record; and the two wiggle checks read a whole module off CAN or
  a motor controller's fault, not one motor controller that blinks off the
  bus.
  Recommendation: keep.
- **765. A check that asks for a wiggle of the plugs runs the Wiggle test.**
  Two checks (in the jerky problem and in the one that stutters, browns out or
  reboots) said to wiggle the plugs "while someone watches the Live view", and
  had no button. They ask whether every SPARK stays on CAN with no resets, and
  a person watching the Live view cannot see a reset: a SPARK that loses power
  for an instant is back before the eye finds its row. The Wiring tab's Wiggle
  test is made for this. It steps along the CAN cable a link at a time, then
  each controller's power leads, then the main power, and watches every
  controller for a drop-out, a restart and a low supply, so the step where
  something happens names the plug. The CAN problem's own check already sent
  people there.
  Both checks now say to run it and have the button that opens it.
  By finger at 1536 by 740 both problems still fit, with the robot's flag said
  on the page too. Not covered here: what the Wiggle test finds does not come
  back to the check by itself (766 does that).
  Recommendation: keep.
- **766. What the Wiggle test found comes back to the check that asked for it.**
  Three checks send a person to the Wiring tab's Wiggle test. The test named
  the cable or the power lead that made a controller drop out, and the person
  came back to a check page that knew nothing of it. They carried the answer
  in their head, the Fix step said to reseat "the plug that dropped it"
  without saying which, and nothing of the test was in the case's record of
  what was tried.
  The Wiring tab marks a Wiggle test only when every step was walked against a
  live robot (a practice, a test that was stopped and the simulator's leave no
  mark). For fifteen minutes that mark now speaks to the check: "The Wiggle
  test just found: Nothing dropped when a plug moved. Press Yes if you agree.",
  or what it found, how many more findings there were, and "Press No if you
  agree." A suggestion: the person still answers. On the Fix step its words
  stay, so the cable to reseat is named. A test from before the check's fix
  suggests nothing: the page says it was made before the fix and to run it
  again. The case being worked gets a line, "Ran the Wiggle test", with what
  it found.
  Tried on the page with made-up marks and no robot: the suggestion, the Fix
  step, the test from before the fix and the clean test after it each read as
  meant, and by finger at 1536 by 740 the three problems fit. Not covered: no
  real Wiggle test has fed it; only the first finding is named and the rest
  are counted; a test older than fifteen minutes says nothing, not even that
  it is old.
  Recommendation: keep.
- **767. The Termination check's verdict comes back to its check too.**
  The CAN problem's fourth check asks for a meter across CAN High and CAN Low
  with the robot off, and opens the Wiring tab's Termination check, which takes
  the reading with the far terminator in and out and names the end that is
  missing. Its verdict stayed on the Wiring tab, as the Wiggle test's did.
  The newest verdict now speaks to the check for fifteen minutes, in the same
  way as 766: "The Termination check just found: 60 ohms: correctly
  terminated. Press Yes if you agree.", or what it found and "Press No if you
  agree." On the Fix step its words stay. Readings from before the check's fix
  suggest nothing: the page says so and to measure again. With more than one
  CAN bus measured, the words say which bus. The case being worked gets a
  line.
  A long verdict put that check's card 12 px past its place by finger at 1536
  by 740. A Test page still too tall with an answer said on it (what the
  robot, a test or the files say of the check) now keeps the first sentence of
  each line of its how-to: 764's last step, for every such page.
  Tried on the page with made-up verdicts and no robot, by finger at 1536 by
  740: each step read as meant and the problem fits. Not covered: no real
  reading has fed it. Two more tools a check opens mark a result that does not
  come back (the lens calibration and the sensor readout): what they mark is
  about more than the check asks, so they were left.
  Recommendation: keep.
- **768. The hand test beside a check says what it found on the check.** Five
  checks have the hand test on the drawing beside them: the tool names a
  corner, a person rolls or turns it, and the corner that moved is the one that
  file drives. Its verdict showed only beside the drawing. Now the check's page
  says it too ("The hand test just found: ..."), suggests Yes or No for fifteen
  minutes as 766 does, and the case being worked gets a line. Each check hears
  only what it asks: "does only that corner move?" is answered No by a swap,
  not by a wheel that counts backwards, and then the person answers. Yes comes
  only from a whole test with nothing found. A test stopped early counts only
  for a swap or a wrong direction it had already found. One from before the
  check's fix suggests nothing, and the page says to run it again. Nothing is
  kept from the simulator, or from a robot that runs other files than the ones
  open.
  Also: the check that rolls each wheel for "Goes the wrong way for the stick"
  had one fix, flip the inversion, whatever was found. When another corner
  counts, its fix now sends the student to "Drives sideways when pushed
  forward", where the swapped IDs are put right.
  Tried on the page with the real hand test run on made-up wheel movement, by
  finger at 1536 by 740, on all five checks. Not covered: no real wheel has
  been rolled for it. The straight check reads live and has no end, so it
  still shows its verdict only beside the drawing.
  Recommendation: keep.
- **769. In the simulator, the SPARK-settings reading no longer says "fine".**
  Five problems ask whether every drive and steering SPARK has the settings the
  files give it (555), and with the simulator connected the answer suggested was
  Yes. A simulated SPARK keeps every setting it is sent, so that Yes said nothing
  of the robot's SPARKs. 762 had already left the simulator out of its own five
  readings for that reason. A SPARK with other settings there still shows,
  because that means the simulator runs other files than the ones open.
  Recommendation: keep.
- **770. A fix made in one problem clears old findings in the others.** What the
  Wiggle test, the Termination check and the hand test found speaks to their
  checks for fifteen minutes (766 to 768). Only the fix of the very check it
  spoke to made it old: with the swapped IDs put right in one problem, another
  still said that they were swapped. Now a fix marked done for any check, in any
  problem on this robot, makes an earlier result one from before the fix. It
  suggests nothing, and the page names the fix and says to run the tool again:
  "The last hand test was made before the fix for ...". A good result from
  before a fix goes the same way: the robot has changed since. With the longest
  words, three of those pages scrolled inside by up to 33 px by finger at 1536 by
  740: a Test page with such a note now also keeps only the first sentence of
  each how-to line when it is too tall (767's rule). Tried on the page with a
  swap found and fixed in one problem and two others opened after it.
  Recommendation: keep.
- **771. The same for a saved joystick check, after a fix of the sticks.** Two
  problems ask whether the sticks rest at 0 and take the answer from the last
  saved joystick checks (512). Only that check's own fix made them old (693): a
  controller swapped in one problem left the other reading the old one. Now a
  fix that changes the sticks, their deadband or the controller does so wherever
  it was made, and the page names it. Eight checks have such a fix. Another fix
  does not count: a joystick check is good for days, and a CAN plug pushed home
  says nothing of a stick. Test runs were left alone: they already count only in
  the problem they were made for.
  Recommendation: keep.

## When the robots are back, in order

Moved to [ROBOT_DAY.md](ROBOT_DAY.md), "The first day back" (decision 508): one thing to do on each line
and what should come of it. The CAN break on the roboRIO 1 robot now comes before the driving, which
needs it fixed.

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
- REV's SPARK status frames: https://raw.githubusercontent.com/REVrobotics/REV-Specs/main/can-frames/spark-frames-2.1.0
- REVLib's frame timeout: https://codedocs.revrobotics.com/java/com/revrobotics/spark/sparklowlevel
- REV on the PDH's faults: https://docs.revrobotics.com/ion-control/pdh/troubleshooting
- AdvantageKit's PDH reader: https://github.com/Mechanical-Advantage/AdvantageKit/blob/v26.0.2/akit/src/main/native/cc/pdp_reader.cc
- The radio's status page: https://github.com/patfair/frc-radio-api
- REVLib's status logger: https://docs.revrobotics.com/revlib/logs
