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
