# Talking to judges about Sloth Tune

A two-page helper for the student who explains Sloth Tune in a pit interview. Read it the night
before, fill in the blanks with your robot's own numbers, and bring the laptop.

## The 30-second version

> "Sloth Tune is our team's tool for bringing up, checking and tuning our swerve robot. It reads
> our robot code's own config files, talks to the robot live, and runs tests that can't hurt
> anyone: a person holds a deadman the whole time, and it refuses to run on a match field. It
> shows what each controller saw and did on a graph, explains every number with a lesson, and can
> tune the steering and drive of each wheel by itself. When something breaks, its Troubleshoot
> tab starts from what the robot looks like it's doing wrong and asks one yes-or-no question at a
> time, easiest causes first."

Then stop and let the judge pick what to ask about.

## Which award it supports, and what to say

Judges give machine awards for the robot, so always tie the tool back to **what it did for our
robot on the field**. A tool on its own wins nothing.

| Award | What the judges look for | What to show and say |
|---|---|---|
| **Innovation in Control** | A new or clever control system, traced from the idea to the robot, that works under competition stress | The control loops are the team's own code; Sloth Tune tunes them where they run. Show **Tune drive train**: the graph of what the controller asked for against what happened, and the auto-tune changing one pod's gains at a time, each change at most double or half. Say how the gains got better: from ___ to ___. |
| **Autonomous** | Reliable autonomous: how the robot senses, finds where it is, and what could go wrong | Calibrate measures the robot itself: module positions, wheel sizes, the gyro, mass, each camera's lens and where it sits, and where the field's tags really are. Say what got more accurate: the robot now ends its auto within ___ in of its target. |
| **Excellence in Engineering** | An engineering process, problem to solution, that helps on the field without making new problems | Tell the loop: we measured, changed one thing, measured again. Show **Runs**: every saved test, so a change is judged against the last one, not a feeling. |
| **Quality** | A plan that keeps the robot working all event long; redundancy and risk planning | Show **Wiring** (the CAN chain and power on FIRST's own control-system drawing, finding loose plugs), **Motors** (warns before a motor overheats), **Runs, Match logs** (brownouts, dropouts and tripped breakers by time in the match), and the battery grades from measured sag. |
| **Creativity** | A feature engineered on purpose that improves the strategy, and how its risks were handled | Pick one and tell its story, e.g. sensing a game piece through the motor's own current, with no extra sensor, calibrated with real pieces. |
| **Judges' Award** | Something good that no other award covers | Teaching: every number has a lesson with a drawing, and the Guide walks a new member through bringing up a robot step by step. |
| **Engineering Inspiration** | Spreading engineering in the school and community, with results | Sloth Tune is public on GitHub for any team to use. Say what we have done with that: ___ teams tried it, ___ new members learned on it. |

The award texts change each season. Check them on FIRST's awards pages before the event.

## The story judges want: idea, design, test, result

1. **The problem.** Tuning a swerve robot by guessing was slow, and a wrong number could break
   something. New members couldn't tell what a number meant.
2. **What we built.** A laptop app and a small robot library. The robot keeps its own control
   loops; the app only reads them and sets goals, so what we tune is what runs in a match.
3. **How we kept it safe.** A deadman held for the whole test. On blocks, a quarter-second kick
   first proves the wheels are in the air. It stops if the laptop disconnects, the battery sags,
   the robot hits something or a motor gets too hot, and it won't run on a match field or in
   autonomous.
4. **How we test the tool itself.** More than 1,900 automated tests run before every change is
   kept, plus a robot simulator and a check that every screen fits a laptop with no scrolling.
5. **The result on our robot.** Fill in: ______________________________________________

## Show, don't tell: a two-minute demo

1. **Troubleshoot, Start here.** Pick a symptom ("it drives crooked"). Show that it asks the
   easiest question first and says where each answer comes from: the files, the live robot, the
   network check, a match log, or a person's check. Answer one No: it shows the cause and the fix,
   asks the same check again, then asks whether the problem is gone.
2. **Tune drive train.** One saved run's graph: what the controller saw, what it did, and what a
   change would do.
3. **Wiring.** The live CAN map on FIRST's drawing, with one device outlined.
4. **A lesson.** Hover a number, open its lesson, show the drawing.

With no robot nearby, the demo still works from saved runs.

## Questions judges often ask, and honest answers

- **"Who built it, and what did you do?"** Say exactly what *you* did, and only that: tests you
  ran, numbers you tuned, problems you found with it. Judges ask this to hear how students
  worked, and an honest small part beats a big claim.
- **"How do you know it works?"** Before and after numbers from Runs, and the automated tests.
- **"What happens if it goes wrong?"** The deadman, ABORT and Esc, and the Driver Station's
  disable, which always works. Nothing in it can run during a match.
- **"What would you do next?"** A real next step: ______________________________
- **"Why not tune by hand?"** You still can, and the graphs help. The auto-tune never changes a gain
  by more than double or half, and nothing is saved until a person has seen the change.

## Pit tips

- One student talks at a time. Let the one who did the work explain it.
- Point at the robot, not just the screen.
- Bring numbers: before and after, with dates.
- If you don't know, say so and say how you would find out.
