# Robot day: bringing up a live robot

A first session with a real robot, with someone helping from a distance (Claude, over chat, on this
same laptop) while a person stands at the robot. Sloth Tune's `session` command walks the steps in
order, runs the tool's own checks for each, and keeps a record you can send afterwards.

The order is how a robot is brought up: **connect**, **bring-up** (robot disabled, then on blocks),
**tuning**, **testing** on the floor, set-up for **a field or competition**, then **troubleshooting**,
where you cause a known fault on purpose and the tool must spot it. That last part tests Sloth Tune
itself as much as the robot.

## The first day back

Nothing from decision 416 on (December 2026) has run on a real robot. This list closes the most in
the least time, in an order that works: find the CAN break first, because the roboRIO 1 robot's code
could not finish starting with it there. Each line is one thing to do and what should come of it. When
what comes is something else, write down what it said and go on.

The app has this list too, read from this page: Checklist tab, **First day back…**. Say there what came of each line, and
**Copy what was found** gives it all as text, what went differently first. `py -3.12 tools/slothtune firstday` prints the same.

"Link check" is **Check the networks**, in Connect's window and in Troubleshoot. "After the match" is on
the Checklist tab, under Post-flight. "Off the field" is in Troubleshoot.

### Only an hour?

Do these, in this order. The rest of the list can wait for another day, or be worked out at home from the logs.

1. The roboRIO 1 robot: USB stick in, read the five status lights, find the CAN break (A, down to fixing the
   cable). Nothing else on that robot can be trusted until then.
2. Peashooter: pull its code off and compare it **before the first deploy** (B, first line). Deploying first
   replaces what the team tuned there.
3. Deploy to both, and read the files line in Troubleshoot (B, next two lines).
4. Peashooter: one PathPlanner auto on the floor (E).
5. Drive each robot for five minutes, as hard as in a match.
6. Before you leave: After the match, **Pull now**, on each robot. There were no match logs on the build laptop on
   12-28, so every limit After the match uses is still waiting for real ones.

### A. The roboRIO 1 robot, before it drives

| ✓ | Do | What should come of it |
|---|---|---|
| ☐ | Robot off: put a FAT32 USB stick in one of the roboRIO's USB ports. | Match logs and REV's logs go to it. |
| ☐ | Switch it on, disabled. **Before touching a wire,** read the status light of each of the five controllers After the match says went off the CAN bus. | Lit: power is there, so it is the CAN cable. Dark: power. |
| ☐ | In After the match, open the row "Off the CAN bus" and press **Fix the order from this** (decision 507). | The map opens with the five that dropped after the ones that stayed. |
| ☐ | Follow the CAN cable from the roboRIO, put the devices in the order you meet them, and save. | The row then names the two devices the break is between. |
| ☐ | Look at that cable and both its plugs, and fix it. | All five are heard in the Wiring tab, and the power distribution hub too. |
| ☐ | Restart the robot code. | It finishes starting. The link check no longer says the hub went off the CAN bus. |
| ☐ | Run the one-plug check (Wiring tab). | The order is proved, and alerts stop saying it is a guess. |
| ☐ | Read the label on one drive motor. | Vortex or NEO: tell whoever keeps the files (decision 476). |

Why one cable: in its last driven session, 22.9 s in, the bus load fell from about 50% to about 25%, five
controllers went, and the hub's readings stopped changing, all in one instant. The hub had power, because
it feeds the roboRIO and that kept running (decision 492).

### B. Both robots

| ✓ | Do | What should come of it |
|---|---|---|
| ☐ | Peashooter, **before the first deploy**: Utilities, Robot code, **Pull it off the robot**, then **Compare settings**: with what the robot runs, then with the branch `heading-correction-1745-12/7`. | Which code it runs, and what the team tuned there on 12-10 (heading kP 0.7, kD 0, correction on) that our copy lacks. Tick what to keep and take it into our copy before deploying over it (543, 544). |
| ☐ | Deploy the robot library: Utilities, Robot code, **Deploy…** (or `slothtune robot deploy --project <robot>`). | It says what it is doing, then that the robot code is starting (546). It keeps a copy of what was there. If the robot has settings from elsewhere it stops and lists them (545). After it deploys, the page stops saying the robot's library is older. |
| ☐ | After the deploy, connected: open Troubleshoot and read the last chip of the files line. | "Checked: the robot runs these files" (555). If it names a SPARK, restart the robot code; the same one again has a CAN or power fault. |
| ☐ | Apply a gain live and don't save it, then open **Deploy…**. | It names that gain and nothing else, and offers to save it first (548). A gain nobody changed in that list is a fault to note. |
| ☐ | After the second deploy: **Deploy…**, **Put an earlier one back…**, the version before. Then deploy again. | The robot runs the earlier code within a minute, with its settings, and the deploy after it asks before replacing them (547). Try it here first, not at an event. |
| ☐ | No internet at the robot? The page's Deploy tries again by itself with what is on the laptop; for the command, add `--offline`. | It deploys. The build laptop held everything both robots' deploys need on 12-28, the roboRIO's Java too. |
| ☐ | Press Connect within 10 s of the code starting. | Connects read-only, says the code may still be starting, then connects in full by itself (487, 538). |
| ☐ | Switch the robot on and press Connect at once, then **Keep trying**. | It connects by itself when the robot has started (541). |
| ☐ | Connected, restart the robot code. | "Lost the robot · reconnecting", then "The robot is back", with nothing pressed. |
| ☐ | After tuning: Utilities, Robot code, **Compare settings**, the team's branch. | Every value the team's branch doesn't have, and a patch of the ones you tick (542). |
| ☐ | Deployed from the team's own project? Watch the top of the page. | Within a minute it says Read-only: that code doesn't run the library (538). Deploy ours again to test. |
| ☐ | Run the link check on a robot just switched on. | No dropped link; it says how many short gaps it left out (484). |
| ☐ | Peashooter: the one-plug check. | Its CAN order and the hub's ports are proved. |
| ☐ | Clear the hub's remembered faults once in REV Hardware Client. | Only new faults show from here on. |

### C. The roboRIO 1 robot, five minutes enabled

| ✓ | Do | What should come of it |
|---|---|---|
| ☐ | On blocks, enabled: press the space bar once. | "Code runs, but it won't enable" says the robot is E-stopped. Restart Robot Code clears it, and the link check counts one (479, 481). |
| ☐ | Drive five minutes, part of it with the laptop off its charger. | The link check says the laptop ran on battery, with the numbers its icon showed (482). |
| ☐ | Read the link check's overrun line. | It does not say the library's own call took over half the loop (488). If it does, that is Sloth Tune's to fix first. |
| ☐ | Read its late-loops line. | How many came with garbage collection, with Sloth Tune's call, and with the robot's other code (489). |
| ☐ | After those five minutes, change `TelemetryVerbosity.HIGH` to `LOW` in our copy's Drive.java (three places), deploy, and drive five minutes the same way. | The late-loops line says fewer (539). If it doesn't, put HIGH back. On LOW a dashboard's YAGSL swerve widget stops moving; Sloth Tune's Live tab doesn't need it. |
| ☐ | Read its count of lost Driver Station packets. | It matches Comms Faults on the Driver Station's CAN/Power tab (478). |
| ☐ | Disabled: pull one mechanism controller's breaker for a second and push it back. | The motor check says it rebooted, and the link check counts no new freeze (491, 492). |
| ☐ | Switch the robot off with the Driver Station still connected. | The link check still says No brownout (483). |
| ☐ | Robot on blocks, sticks alone. Enable, wait 10 s, then press Restart Robot Code (Driver Station, Diagnostics tab) while it is still enabled. When it is back, run the link check. | It says the robot code stopped with the robot enabled and had to start again, about 28 s without it, and not that the link dropped (623). Forward then has to be zeroed again. |
| ☐ | Then, with a USB stick in, After the match, **Pull now**, and open the timeline of the newest log. | It is about as long as the robot really ran, and says what the roboRIO's clock read as it began: more than a minute, since only the code restarted (624). If it says under 30 s, write that down: the clock starts again with the code. |
| ☐ | Same as the restart, but unplug the radio's power for a second with the robot enabled, and run the link check once the robot is back. | The link to the robot dropped, for about as long as the radio took, and nothing about the code restarting (623). |
| ☐ | If it says under 50 MB is free: After the match, **Pull now**, then Utilities, Robot controller, **Old logs**. | The list matches what is there, the log being written is kept, and the free room goes up (462). |

### D. Tests that must notice a fault

After the library is deployed. Until 12-28 a test could score near 100 with a pod or the gyro gone quiet. The limits for that come
from saved runs, none of them on the floor.

| ✓ | Do | What should come of it |
|---|---|---|
| ☐ | On blocks, start a steering test. Partway through, a second person unplugs one drive controller's CAN connector. Pick one that can be reached without a hand near a pod: they are turning. | The test stops within a second and names that controller (611). Plug it back in and check it is heard again before anything else. |
| ☐ | The shooter's step test on the roboRIO 1 robot, nothing wrong. | It finishes. If it says the speed reading stayed near zero while the motor turned, and the wheel did spin, write down the message: the limit is wrong (614). |
| ☐ | The shooter's round-by-round tune on the roboRIO 1 robot, on blocks, a hand on the disable key. | Any kV it adds is near 0.002 V for each RPM or below it, and the wheel never races past the speed asked (642). If it says the SPARK's speed unit isn't known, the library on the robot is old: deploy first. |
| ☐ | Unplug one of the shooter's controllers from CAN with the robot disabled, then ask for its step test. | It is refused and names that controller (612). Plug it back in. |
| ☐ | On blocks, robot disabled. Turn one pod by hand to about 90 degrees. Pull that steering controller's power lead for a second and plug it back in. | Recent changes says it restarted and its position was set from the absolute encoder again (618). Enable and drive slowly: that pod points with the others. If it doesn't, stop and write it down before anyone drives on the floor. |
| ☐ | On blocks. Enable and spin the wheels forward until the Live view shows a drive distance of several meters, then disable. When they have stopped, pull one drive controller's power lead for a second and plug it back in. | Recent changes says its wheel's distance was put back (620), and the robot's position on the field is within a few inches of where it was. If the position jumped and stayed, write down both positions. |
| ☐ | Robot disabled and still, heading somewhere away from zero (turn the robot by hand). Pull the gyro's power for a second and plug it back in. | The Driver Station says the gyro restarted (621). About 7 seconds later Recent changes gives its heading before and after: **write down both**. They decide whether the library can put the heading back by itself. |
| ☐ | Run the steering, drive and spin tests on blocks with nothing wrong. | None says a pod or the gyro stopped (603, 607, 608). If one does and everything answers, write down the number it gives: the limit is wrong. |
| ☐ | Peashooter's smart steering tune on the floor, after the branch question above is settled. Write its score down first. | It says it brings in kD, or kD and kI, and ends on a better score than it started with (640). If a pod buzzes at rest, stop it: Save nothing, and write down the kD it had. |
| ☐ | The straight line on the floor. | It is scored. If it says the robot went under 70% of the distance and it didn't, the odometry is off (610). |
| ☐ | The slip test, bumper against a wall. | Every wheel slips or reaches the ceiling, and it suggests a limit. If it says "Not tested", that wheel's power is the thing to check (606). |
| ☐ | The hold-current test on one intake, a piece in it. | A hold current. If it says the motor only drew a little of its limit, raise the hold's duty and run it again (609). |

### E. The first real match logs

| ✓ | Do | What should come of it |
|---|---|---|
| ☐ | Peashooter: ten enabled minutes with the CAN listener on. | Off the field shows what it heard and what it cost each loop. Over half a millisecond, it switches itself off and says so. |
| ☐ | On blocks, enabled: unplug one controller's CAN for a moment. Then pull the log. | After the match names that controller (477), and the log has the hub's current for every port. |
| ☐ | On that row press **Troubleshoot it step by step**. | It opens on "CAN plugs latched", with what the log saw (505). |
| ☐ | After the library is deployed, run one PathPlanner auto on the floor, then pull the log and zoom in on it in After the match. | Under the auto: each path by its name and each step by its registered name, as long as it ran (564). In Troubleshoot, "Autos end in the wrong place" lists how far off its end each path was: compare one with a tape measure (567). |
| ☐ | In After the match's To fix list, look for "Auto paths ended with the robot somewhere else". | It is there only if the robot really ended an auto path over 6 inches or 5 degrees off (568). There when it drove well: write down the numbers, the limit is wrong. |
| ☐ | Under that list, **Your own checks…**: pick one thing you know about this robot, a mechanism's current for one, and try it on the logs just pulled. | It says when it happened in each, and after saving it is a row with its trend (570, 571). |
| ☐ | On blocks, open "A module shakes, buzzes or twitches" and run the test it asks for. | The check shows what the run found, and the record has the run (464 to 472). |
| ☐ | One mechanism's step test and measuring run, after the library is deployed (one mechanism is enough). | The run is judged and nothing is refused. On an arm or lift, "told" is in the run, so its own profile isn't read as lag (527). |
| ☐ | With the page open and connected, Disconnect and Connect three times, then run the Sensor readout or CAN load test. | It runs each time. "Sent to an earlier run of the robot program" must not come back (531). |
| ☐ | Disabled, move one mechanism that has an absolute encoder to each hard stop and read it in the Systems tab. | It reads its saved limits. The same amount off at both ends is its zero (533, 534). |
| ☐ | Before a Tune everything, note the time the start window gives. | It ends inside it, pauses aside (524). If not, write down what it took. |
| ☐ | One drive tune with "Fewer feedforward runs when they agree" ticked, then untick it. | How many runs a real robot's wheels take to settle (453). |
| ☐ | After saving any mechanism table (Systems, Shape and limits), deploy. | The page says the robot has loaded the saved table. |

### F. The Troubleshoot walk, with a student

Any time a student is free. The walk was built for a student finding a fault alone, one step at a time, and
nobody has watched one do it. The CAN break in A is a real fault: if a student is there, let them look for it
with the walk before the cable is fixed. Don't help; what they ask is what to fix next.

| ✓ | Do | What should come of it |
|---|---|---|
| ☐ | With a student who has not used Troubleshoot: tell them only what the robot does wrong (the roboRIO 1 robot before its cable is fixed, or unplug a joystick and say a button does nothing). They start from Troubleshoot's Start here. | They reach the problem by its two questions, and each check goes Test, Fix, Test again, then asks if the problem is gone (647 to 651). Write down every place they stop and ask what to do. |
| ☐ | Ask a second student to type what the robot does wrong into Start here's box, in their own words. | The problem they mean is among the cards it lists (705). Write down the words when it is not: they go into the search's word list. |
| ☐ | In that walk, when a check has a button that opens another tab, press it. | A row under the tabs names the step that was left, and its button goes back to that step (697). |
| ☐ | Open "Code runs, but it won't enable", go to its second check and press its button. On the page that opens, answer No. | The button names the problem it opens. No goes back to the second check, with its answers as they were (698). |
| ☐ | Leave a problem part way through, with one check answered. The next day, open it again. | It says when it was last worked on and what was answered then, and asks Carry on where this was left? before it skips any check (676). |
| ☐ | Connected: open "The robot keeps losing communication" and press Check the networks first on its first page. | The checks the network check answers are marked on the page, with what it read (677, 684). |
| ☐ | On a check the network check answered No (the page says so), do the fix and press I did the fix. | The network check runs again by itself and says what it found since the fix. What the logs said before the fix is not held against it (678, 687, 690). |
| ☐ | Unplug a joystick, open "A button or stick does nothing, or does the wrong thing" and walk to the check that finds it. Plug it back in and press I did the fix. | The check is asked again, and reads the joysticks as they are now (693). |
| ☐ | After a mechanism's step test (D or E): if a finding has the link Walk through it in Troubleshoot, press it. | It opens the mechanism problem the finding is about (700). A test with no such finding is fine too. |
| ☐ | Open "An arm, elevator or shooter shakes or overshoots" and read its first three checks and its sixth. | Under each, the lines shown are that robot's own code, or it says no line was found (699, 701). A line that isn't the one that matters: write down which. |
| ☐ | If the laptop has a touch screen, walk one problem by finger at the robot. | Every button can be pressed, and no page scrolls inside its card (729): write down any page that does, and any button that is cut off. |
| ☐ | Connected: on any Fix page, press I did the fix once and watch the button. | It says Checking again (or Checking the networks) until the next page shows, and a second press does nothing (712). Write down how long it took. |
| ☐ | Connected: on All problems, press a problem and count how long it takes to open. | The card pressed is marked at once, then the problem opens (713). Write down any that takes longer than two seconds. |
| ☐ | By finger: open All problems and try each of its three groupings. | Every card shows whole, and the three names over the groups are not cut (714). |
| ☐ | If anything on either robot makes a noise it should not: with a student, walk "A new noise: grinding, clicking, squealing or rattling". | Write down which check found it, or that none did, and any step a student could not follow (716). |
| ☐ | Robot off: open "The Driver Station shows no communications" and start its checks. | The first check asks if the robot is on. Turn it on, press I did the fix, and it goes on to the laptop's checks (718). |
| ☐ | Connected, with a problem left open the day before: open it again and press No, start over. | The button says Starting over until the first page shows, and a second press does nothing (720). On the way, a check that asks for the robot off says Robot off over it (719). |
| ☐ | When a controller's or the roboRIO's light shows anything but its normal pattern: type what it does into Start here's box, as a student would say it. | Look up a status light is the first card, and it opens on that device (721). Write down the words that did not find it. |
| ☐ | With a student at any problem: have them read the How to check line aloud on three checks, and do what its first sentence says. | Each first sentence is something to do (723). Write down any line they read twice or asked about. |
| ☐ | With a student at a check answered No: have them do the numbered fix, one step at a time, without help. | Every number is something to do (724) and one thing to do (749), and a fix that changes the code or a file has Deploy as a step (744). Write down any step they could not do from its words, any step that was two things, and any change that needed a deploy the fix did not ask for. |
| ☐ | With the laptop on a cable into the robot radio and no access point radio switched on: look at the robot radio's SYS light. Then set the Driver Station to a Red station, drive forward slowly and watch the pose x in the Live view. | SYS blinks about once a second, and the radio check of "The Driver Station shows no communications" says to answer Yes on a cable (745). On Red, x goes down as the robot drives away from you. Write down what the light and x really did. |
| ☐ | With the robot's project picked and the robot connected: open "The Driver Station shows no communications" and read the address its checks give the robot. In a Command Prompt on the laptop, type ping and that address. | The robot answers at it, and no check on the page still says 10.TE.AM (746). Write down the address if nothing answers. |
| ☐ | With the roboRIO 1 robot on, connected and disabled: open "Code runs, but it won't enable", go to its last check and answer No. Press Deploy... under the fix. | Deploy's window opens and names this robot; it builds before it writes, and nothing is written until you say so (756). Write down what the window said if it stopped, and close it without deploying unless a deploy is what the day needs. |
| ☐ | With the roboRIO 1 robot on, connected and disabled: open "One wheel drives backwards or fights the others", answer its first check as the robot is, and answer No at its check of the tires' tops. Press I did the fix without deploying anything. Then restart the robot code from the Driver Station. | The Test again page says no deploy has reached the robot, with Deploy... beside it, and the note goes a few seconds after the code starts again (761). Write down if the note stayed after a restart, or never showed. |
| ☐ | With the roboRIO 1 robot on, connected and disabled: open "The gyro isn't working, or isn't calibrated" and start it. Then open "Controllers drop off the CAN bus, or it shows CAN errors" and go to its second check. | Each page shows what the robot says right now, in a green box, and suggests Yes: the gyro connected and ready, every motor controller answering on CAN (762). Write down a reading that was wrong, or a page that showed none. |
| ☐ | Stay on that second check with its box green. Pull one motor controller's CAN plug and watch the page. Plug it back in; if the page went to its Fix step, press I did the fix. | Within about five seconds the page names what went silent: in an orange box that suggests No, or on the Fix step when a whole module went (763). Plugged back in, the box is green again. Write down how long each took, or if the page never changed. |
| ☐ | With the roboRIO 1 robot on, connected and disabled: open "Jerky: lurches, hesitates, or stops and goes" and go to its fourth check, the wiggle of each plug. Pull one module's CAN plug for two seconds and push it back in. | An orange box on the page says what the robot flagged while the check was open, and it stays after the plug is back (764). Write down what the box said, or that no box came. |
| ☐ | On that fourth check, press its button for the Wiggle test, walk the test to its end on the robot, then come back to Troubleshoot. | The check's page says what the Wiggle test just found and suggests Yes or No, and What we tried holds a line for it (765, 766). Write down what the page said, and whether it matched what the test showed. |
| ☐ | With the robot off and its battery unplugged: open "Controllers drop off the CAN bus, or it shows CAN errors", go to its fourth check, press its button for the Termination check and give it the meter's readings. Then come back to Troubleshoot. | The check's page says what the Termination check made of the readings and suggests Yes or No (767). Write down the readings and what the page said. |
| ☐ | With a robot on blocks, connected and disabled, its wheels straight: open "Drives sideways when pushed forward", go to its third check, press Start the hand test and roll each wheel the tool names. | The page says what the hand test just found and suggests Yes or No, and What we tried holds a line for it (768). To see it catch a swap, roll a different wheel than the one named: it should say those two corners are swapped. |
| ☐ | With a mentor who builds: open "Stutters, browns out or reboots", go to its check of the battery's SB50 and lugs, and answer No. Read its fix together, then the fixes of two more checks that start Robot off. | The lugs are where it says, and no step puts a tool on something live (742). Write down any step the mentor would do another way, and any fix that should say Robot off and does not. |
| ☐ | With a student at a check that has a drawing beside it (a chain, a gear, an intake's grip, an arm's slack, the four wheels): have them do the check from the drawing. | They do what it shows (725). Write down any drawing that did not match the robot's part. |
| ☐ | With a student at a check whose How to check is numbered (most hands-on checks of the noise, intake and shooter problems): have them do the steps in order, aloud. | They do each step in turn (727). Write down any numbered line that was not something to do, and any step they had to guess. |
| ☐ | With a student at a check that has a line starting Yes means under its question (the first check of "The Driver Station shows no communications"): before they answer, have them say what would make it a Yes. | They say what the line says (737). Write down any they answered from the question alone, and any smaller line under it, one that ends in answer Yes, they missed. |
| ☐ | With students who have not used Troubleshoot, whenever a robot does something wrong today: before anyone names it, have one of them type what they saw into the box under Start here, in their own words. | The problem is among the first three listed (739). Write down, word for word, every phrase that listed the wrong problems or nothing: those are the words the box needs next. Leave their typing slips in: the line over the question says which word it read as which (740). Write down any word it read as the wrong one. |
| ☐ | With the laptop on the robot's radio, press Check the networks on Troubleshoot's first page. | The window opens at its top and what to fix is first (734). Press a problem named under a line: it opens the walk that reads that line (735). A long line shows two sentences, then More about this line (738). Write down any line that mattered and was only in the folded list, any line that named the wrong problem, and any line whose fold held the thing you needed first. |
| ☐ | With the robot connected, pull one motor controller's CAN plug for ten seconds, then open Troubleshoot's Robot messages. | The message about it says what it means and names a problem to walk through; pressing the problem opens it (736). Write down any message that came back with no meaning under it. |

## The robots' code (synced 12-05; the team had nothing newer on 12-28)

Black team (team **9990**, 10.99.90.x) and Peashooter (team **1745**, 10.17.45.x) are the team's code
from NTX2027Offseason, with Sloth Tune hooked back in: Black team from `Daily` 651749e (11-21), Peashooter
from its cut-down branch (c103462, 12-05: drive only, no intake, feeder or shooter). Only this repo's copies
change; the team repo is never edited. What is new from the team, and what this repo adds:

- **Gyro: Redux Canandgyro** on both (Black team CAN 12, Peashooter CAN 40). Calibrate it with the robot
  still (the code starts its calibration at boot); Bring-up's **hand-gyro** and Calibrate's gyro panel check it.
- **Drive motors:** Peashooter's are NEO 2.0s on SPARK MAXes (`sparkmax_neo`, decision 164). The roboRIO 1
  robot's are NEO Vortexes on SPARK Flexes (`sparkflex_vortex`), from how fast they turned per volt on 12-05:
  read one motor's label to be sure (476). The name under `"motors"` in each robot's `swerve/slothtune.json`
  sets the motor guard's limits.
- **Peashooter** in this copy: sticks drive the right way on both alliances (decisions 129-132, checked
  in the simulator), the auto is built at boot again, and its swerve gains come from
  `modules/pidfproperties.json` (the team's code set them in Drive.java at boot, which would have undone
  every gain Sloth Tune saves; same numbers, now in the file).
- **Black team**: right on the stick turns right again in this copy (decision 165: the team's 11-19 code
  negated the turn twice, so it turned left). Check it on blocks before driving: right stick right spins
  the wheels clockwise. Its camera poses are switched off for today (placeholder camera position). Its
  code references PathPlanner but has no `deploy/pathplanner/settings.json`: no autos on Black team today.
  With no vision and no autos, its field is wherever the driver pressed Y facing away, which is right on
  both alliances. Turning vision on (`Constants.Vision.VISION_ENABLED`) also turns on Peashooter's red
  handling (decision 174, `Drive.FIELD_IS_ABSOLUTE`): forward flips on red, Y faces 180 on red. An auto
  that sets the pose needs the same: make `FIELD_IS_ABSOLUTE` true when one is added.

## Before you go

1. On the laptop: pull this repo (Stuart1745/slothtune). The robots are in it, beside `tools/`
   (copies of Black team and Peashooter from the team repo's Daily branch at 651749e, synced 11-28 as
   below, Examples, and Black team's design file), so nothing else is needed and no file in the team repo
   changes. If `SLOTHTUNE_ROBOT_REPO` is set from an earlier day, clear it so Sloth Tune uses these
   robots: `[Environment]::SetEnvironmentVariable("SLOTHTUNE_ROBOT_REPO", $null, "User")` in
   PowerShell, then open a new terminal (or double-click `Sloth Tune.cmd` in this repo for the app). Install the packages: `py -3.12 -m pip install -r tools/requirements.txt`.
   The robots build with WPILib 2026.2.1 (GradleRIO): a laptop with an older WPILib needs the
   internet for that build, or WPILib 2026.2.1 installed first. The app's **Installers** button (in
   Help, the ? at the top right) makes one offline zip of the season's installers and the robots' vendor libraries, for a
   laptop with no internet (`py -3.12 tools/slothtune installers` does the same).
2. **Black team's drive gear ratio is 4.71:1** (decision 109, set 10-31 in this repo's copy). Its
   modules are MAXSwerve High (14T pinion), and
   `Black team/src/main/deploy/swerve/modules/physicalproperties.json` said 5.50, so the robot drove
   17% faster than it was told and every speed and distance it reported was short. Check it before
   deploying: `py -3.12 tools/slothtune design --project "Black team"` shows no error (with one, the
   session's `config` step fails, and the app's **Bring-up** tab, *The code against the design*,
   has the button that fixes it).
   Full stick is about 14% slower than before, because the code was driving the wheels faster than
   it thought: `MAX_SPEED` in `Drive.java` stays 4.1 m/s (13.5 ft/s) for this first test; 4.8
   (15.7 ft/s) gives back the speed it had, after it.
3. **Deploy the robot with this repo's robot library**, robot connected:
   `py -3.12 tools/slothtune robot deploy --project "Black team"`. It runs the robot's own
   `gradlew deploy` with WPILib's JDK, building this repo's robot library (`common/`). That library
   has homing, the
   deadman's port 1 check and the robot's own module checks. The session's `link` step fails until
   it is deployed. (`robot build`, `robot test` and `robot sim --headless` work the same way.)
4. Charge the batteries: 12.5 V or more at rest (12.8 V is fully charged; a match wants a fresh one: fully
   charged, rested, not used since).
5. Driver Station: the driver's controller at **port 0**, the deadman's controller at **port 1**
   (USB tab; drag to reorder). Its **Team Number** (Setup tab, the gear) is the robot's: **9990**
   for Black team, 1745 for Peashooter.
6. Bring blocks that hold the wheels off the floor, a straight-edge, a tape measure and painter's tape.

## The laptop on two networks

One adapter on the internet (Claude), one on the robot. For the first session, put the robot on
**Ethernet** (a USB Ethernet adapter to the radio): Wi-Fi to a radio on a bench is the first thing to
rule out when a link drops.

```
py -3.12 tools/slothtune netcheck --project "Black team"
```

It finds the adapter on the robot's network, checks robot traffic leaves by it and everything else
by the internet adapter, and says the one fix if not (run as Administrator, with `-Fix`). The
network comes from the robot's team number: **Black team is team 9990, so 10.99.90.x** (radio
10.99.90.1, robot 10.99.90.2), not 10.17.45.x, which is Peashooter's. If nothing answers on
10.99.90.x, check the radio was programmed for 9990 (docs/NETWORK_CHECK.md has the table). If the Driver
Station shows communications but no robot code while Sloth Tune connects fine, Windows calls the
robot's network Public and its firewall is blocking the Driver Station there: allow it.

### Switching between the robots

Double-click **Switch to Black team.cmd** or **Switch to Peashooter.cmd** (in this repo) after moving the Ethernet
cable to that robot's radio. It sets the Driver Station's team number (9990 or 1745; with the Driver Station
closed, or it says to change it on the Setup tab), checks both networks for that robot (robot on Ethernet,
internet and the VPN on Wi-Fi, so Claude keeps working) and opens Sloth Tune on it. The same script:
`powershell -ExecutionPolicy Bypass -File tools\robot_switch.ps1 -Robot "Peashooter"` (add `-Fix`, as
Administrator, once per adapter if the check says the robot adapter's metric is too low).

### One command at the robot

`powershell -ExecutionPolicy Bypass -File tools\robot_day.ps1 -Robot "Peashooter" -Deploy` does the switch
above and then prints one line per check: network, software versions, the swerve config, the deploy (Gradle's
output goes to a log file it names), then waits for the robot code and reads its battery, mode and motor
guard, and opens Sloth Tune. Leave out `-Deploy` to only check the laptop, or use `-Wait` when the code
is already on the robot. Nothing in it moves the robot. It ends `Ready.`, or says how many checks failed.
A failure the team has seen and will fix later is listed in the robot's `slothtune.json` under
`knownFailures` (decision 175: Peashooter's 9999 rpm shooter): it still prints as `[FAIL]`, marked known,
and the run ends "Ready, with 1 known failure to fix later".

### Checking the sticks in the simulator

`py -3.12 tools/slothtune robot sim --headless --ds --project "Black team"` starts a robot's simulator with
its Driver Station socket open (`-PsimDS`, simulator only), and `py -3.12 tools/slothtune fakeds --check`
then plays Driver Station on each alliance: stick up must drive away from the driver, left stick right to
the driver's right, right stick right clockwise. Black team reads wrong on red there and is still right on
the field: it has no autos or vision setting its position, so its field is wherever the driver zeroed the
gyro (Y) facing away. With vision on it reads right on both (checked 11-30 with vision switched on for the
run only).

## Running the session

From this repo's root folder (`~/FRC/slothtune`):

```
py -3.12 tools/slothtune session start --project "Black team" --who "Stuart"
py -3.12 tools/slothtune session next                 # the step to do now: where, what, what passes
py -3.12 tools/slothtune session check hand-wheels    # the tool's checks for one step
py -3.12 tools/slothtune session check directions --blocks
py -3.12 tools/slothtune session mark directions pass --note "all four rolled forward"
py -3.12 tools/slothtune session issue "the Motors tab showed ..."   # something wrong with Sloth Tune
py -3.12 tools/slothtune session plan                 # every step and where it stands
py -3.12 tools/slothtune session report               # the write-up, beside the record
```

- A step where you move something (the hand checks, the deadman, the faults) **counts down and
  beeps**: start when you hear GO, stop at the double beep.
- A step on blocks needs `--blocks`: it means a person looked and the wheels are free.
- A floor step needs Where (the robot's place) said first, with the clear floor measured:
  `py -3.12 tools/slothtune env --mode FIELD --space 120 --side 60 --bumpers --project "Black team"`.
- Some things only a person can see (which way a wheel turned on blocks, the sticks). The tool does
  its part, then says what to watch and how to mark it.
- A check that crashes is recorded as an error and the session goes on. That is a Sloth Tune defect:
  add a line with `session issue`.

The record and report are in `tools/slothtune/runs/sessions/` (a JSON record and a Markdown report),
and every run is in `tools/slothtune/runs/`. Neither is committed.

## The steps

Each step has ONE ID, its stage's number and its place in that stage (decision 161): `2.4` is
hand-wheels. The app's Today panel and Guide (Get connected), every tool's list and `session plan` all show it, and
the commands take either: `session check 2.4` is `session check hand-wheels`.

| Phase | Steps | Where the robot is |
|---|---|---|
| 1. Connect | 1.1 network, 1.2 link, 1.3 config, 1.4 versions, 1.5 battery, 1.6 deadman | On, disabled |
| 2. Bring-up | 2.1 controllers, 2.2 can, 2.3 health, 2.4 hand-wheels, 2.5 hand-steer, 2.6 hand-gyro, 2.7 offsets, 2.8 directions, 2.9 joysticks, 2.10 pdh (optional) | Disabled; directions and pdh on blocks |
| 3. Tuning | 3.1 steer-blocks, 3.2 steer-floor, 3.3 slip, 3.4 ff, 3.5 drive, 3.6 systems | Blocks, then the floor |
| 4. Testing | 4.1 spin, 4.2 straight, 4.3 maneuver, 4.4 sticks, 4.5 heading | The floor, room to drive |
| 5. A field or competition | 5.1 weight, 5.2 pathplanner, 5.3 vision (optional), 5.4 venue (optional) | The field |
| 6. Troubleshooting | 6.1 watch, 6.2 fault-encoder, 6.3 fault-controller, 6.4 fault-deadman, 6.5 fault-link, 6.6 diagnose | Disabled; fault-deadman on blocks |

When something is wrong, the app's **Troubleshoot** tab starts from what the robot is doing, easiest
checks first, and its **Run diagnostics** checks everything the tool can see at once (the network,
the robot's files, the robot's own live checks) and suggests what might be wrong; the `diagnose`
step runs the same sweep.

What has never run on a real robot, and the order to close it in, is at the top of this page: "The
first day back".

## Black team's wheels: measured by the team, checked here

The team's code from 11-21 (Daily 651749e, synced into this repo 11-28) has measured offsets
(frontleft 90.5, frontright 175.5, backleft 3.1, backright 86.7 degrees) and the frontright inversion
is gone; **backright** is now the only module with its drive inverted, so lint still says *Drive
inversion differs on backright*. That can be right (a motor mounted the other way) or a module set up
180 degrees out: the checks tell which.

Live's **Hand test** does these hand checks one corner at a time, which also catches two module
files with swapped CAN IDs; its **Straight check** reads each wheel set straight.

1. **hand-wheels**: if it says `backright INVERTED`, set `"drive": false` under `"inverted"` in
   `Black team/src/main/deploy/swerve/modules/backright.json`, redeploy, and run the step again. If it
   says nothing, the inversion is right. If a different module is the odd one out, flip that one.
2. **offsets**: if it says an offset would change by more than 1 degree, with every wheel straight
   ahead against the straight-edge, bevel gears to the robot's left, write them
   (`py -3.12 tools/slothtune offsets <the run it names> --yes`), redeploy, and run the step again. The
   tool writes only the offsets, never the inversion, which is why step 1 comes first.

Then **directions**, on blocks, shows every wheel's top rolling toward the front. This library
tells a Through Bore V1 from a V2 and reads each right (decision 101), so offsets taken with it hold.
Offsets taken with an older library that read a V2 as a V1 (up to about 1.4 degrees off) move once
under this one: take them again, and the offsets step says why they moved.

## Safety

- Nothing in the session enables the robot. A person enables it in the Driver Station, and a
  person holds the deadman. The robot refuses a test in the wrong place, and stops one the moment
  the deadman is let go.
- In the Driver Station, **Enter disables** the robot and the **space bar is the emergency stop**.
  Keep a hand near the keyboard whenever it is enabled.
- On blocks, check the wheels are clear of the blocks and of hands before enabling.
- On the floor: bumpers on, the clear floor measured and told to the robot, people out of the space.
- **On your own**, one person enables, holds the deadman and watches. Set the laptop where you can
  reach Enter and the space bar with the deadman controller in your hand; letting go of the deadman
  stops a test. Disable before you touch the robot, and never reach into it while it is enabled.
