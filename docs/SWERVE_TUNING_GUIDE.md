# Sloth Tune

A browser app on the laptop that tunes and checks our YAGSL swerve drives (Peashooter and Black
team), keeps the motors from cooking themselves, and helps find wiring faults. It teaches as it
goes: hover any underlined word, or press **Lessons**, for the control theory behind it.

Much works without a robot too: most tuners and tools have a **Practice** button with made-up data, so
you can learn it at home.

It talks in the team's units: speed in ft/s, distances in inches, weight in pounds, torque in
foot-pounds, angles in degrees, and you type them the same way. The robot code, `slothtune.json`
and the YAGSL files keep WPILib's meters, kilograms and radians (YAGSL's own wheel size and module
positions are already inches); the app converts both ways. A gain (kP, kV and the rest) is always
in the code's units, so the number on screen is the number in the file.

## Setting up (once per laptop)

1. Install WPILib 2026 (it brings the JDK and VS Code), and Python 3.12 from python.org.
2. Get Sloth Tune's repo, Stuart1745/slothtune (clone it, or pull the latest). Sloth Tune (in
   `tools/`) and the robots' code (copies from the team repo, NTX2027Offseason) are both there, so
   nothing needs setting. To use another checkout's robots instead, set `SLOTHTUNE_ROBOT_REPO` to its
   folder once, with `setx SLOTHTUNE_ROBOT_REPO "C:\path\to\NTX2027Offseason"`, and open a new
   terminal (Sloth Tune's README has the details).
3. In a terminal, from the repository folder, install the Python packages the tools need
   (pyntcore and robotpy-wpiutil, the 2026 versions):

   ```
   py -3.12 -m pip install -r tools/requirements.txt
   ```

## Starting it

From the repository folder:

```
py -3.12 tools/slothtune gui
```

(or `cd tools`, then `py -3.12 -m slothtune gui --project Peashooter`).

Your browser opens at `http://127.0.0.1:1745/`. Pick the **robot code** (Peashooter, Black
team, or Examples, which runs only in the simulator), then who to talk to: the robot (by team number) or the **simulator on this laptop**, and
press **Connect**. The chips across the top show the robot, battery voltage, where the robot
thinks it is, AprilTags and the deadman.

To use the simulator, start it first from VS Code (WPILib: Simulate Robot Code) or with
`./gradlew simulateJava` in the robot's folder.

## The robot and Claude at the same time (two networks)

In the shop the laptop is on two networks at once: its own Wi-Fi on the school network, with the
VPN on it so Claude works, and a USB Wi-Fi adapter on the robot's radio. Only robot traffic
(`10.17.45.x` for Peashooter, `10.99.90.x` for Black team) may use the USB adapter; everything else,
the VPN included, must use the school Wi-Fi.

1. Leave the laptop's own Wi-Fi on the school network, and connect the VPN as usual.
2. Plug in the USB Wi-Fi adapter. In the Wi-Fi menu, pick that adapter from the list at the top
   (it shows as "Wi-Fi 2" or similar) and join the robot's network with it. Not the other way
   round: the school Wi-Fi stays on the laptop's own adapter.
3. In the app, press **Check the networks** (Day's first step, Two networks at once, opens it; so does a failed Connect), or run
   `py -3.12 tools/slothtune netcheck`. It says which network carries the robot, which carries
   Claude, and what to change.
4. **Once per laptop**, as Administrator, run the fix it gives you:

   ```
   powershell -ExecutionPolicy Bypass -File tools\robot_preflight.ps1 -Team 1745 -Fix
   ```

   The robot's radio hands out an internet gateway like any router. If Windows prefers the USB
   adapter, the internet goes there, the VPN follows it to a radio with no internet, and Claude
   drops. The fix sets the USB adapter's metric to 500 so it only ever carries robot traffic. It
   stays set for that adapter; nothing else changes.

If the check says the VPN blocks traffic outside the tunnel, robot packets die even with every
route right: turn off the VPN's kill switch (WireGuard: Edit the tunnel, untick **Block untunneled
traffic (kill-switch)**; other VPNs: allow local network access, or split tunneling). If Windows
drops the robot's Wi-Fi as soon as the school Wi-Fi connects, it is "minimizing simultaneous
connections": a mentor can turn that off in Group Policy (Network, Windows Connection Manager,
**Minimize the number of simultaneous connections to the Internet or a Windows Domain**: Disabled).

At events the robot radio joins the field, so in the pit connect with an Ethernet cable through a
USB Ethernet adapter instead; the same check and the same fix apply to it.

## When the robot won't connect

Press **Check the networks**. Day's first step opens it, and it is after a failed Connect and in Troubleshoot. Or
run `py -3.12 tools/slothtune netcheck --project Peashooter`. It reads these and changes nothing:

- **The Driver Station:**
  - that it's installed;
  - its year against the robot code's: 2026 code needs Driver Station 26.x;
  - the team number set in it (Setup tab, the gear).
- **This laptop's address:**
  - Automatic (DHCP) from the radio is right at home and on the field.
  - Set by hand, the Driver Station is `10.TE.AM.5` with mask `255.0.0.0`, or `255.255.255.0` with
    gateway `10.TE.AM.4`. Never `.1` to `.4`, or `.20` and up.
  - It names the leftovers: no address (`169.254.x`), the radio-setup address `192.168.69.2`, a
    radio still on its factory team 1 (`10.0.1.x`), or another team's network.
- **The firewall:**
  - whether Windows Firewall lets the Driver Station in on the robot's kind of network (Public or
    Private);
  - any other firewall, such as an antivirus suite's.
- **The radios:**
  - whether the robot radio (`10.TE.AM.1`), the access point radio at home (`10.TE.AM.4`) and the
    robot (`10.TE.AM.2`) answer;
  - the robot radio's firmware.
- **The robot's software, once connected:**
  - the roboRIO image's year;
  - whether GradleRIO will deploy to that image.
- **The Driver Station's log:** the newest session on this laptop that reached a robot.
  - The Driver Station records the link 50 times a second.
  - This reads each drop and whether the robot was enabled at the time, each brownout and the
    lowest battery voltage, trip time, packet loss, the roboRIO's CPU, and which links the Driver
    Station's own pings found bad.
  - To read any session's log: `py -3.12 tools/slothtune dslog "C:\Users\Public\Documents\FRC\Log Files\<session>.dslog"`.

A team number becomes an address as `10.TE.AM.x`: 1745 is `10.17.45.x`, and a test robot numbered
17451 is `10.174.51.x`.

**Which robot it looks for:** Connect tries every team the robot could be, best first: the team of
the robot network this laptop is on (its own `10.TE.AM.x` address), the team the Driver Station is
set to, then the robot code's team number (`.wpilib/wpilib_preferences.json`). So a laptop on
Peashooter's radio finds it at `10.17.45.2` even with another robot picked (Black team's code says
9990). Then the USB address `172.22.11.2` and the mDNS names.

**Any team's robot:** the **Team** box beside Connect fills in from the robot code picked; type any
team's number and Connect looks for that robot first (`10.TE.AM.2`, then `roborio-TEAM-frc.local`),
and says the address it found. Its list offers every team this laptop knows of: robot code found on
it, its Driver Station's team, the robot network it is on, and the robots answering on the network
right now (each tried at `10.TE.AM.2` and over USB). **Robot code** lists Sloth Tune's robots and
then any other YAGSL robot code on the laptop (Documents, Desktop, and the FRC, git, GitHub and
source folders), each with its team and folder; robot code that isn't YAGSL gives only its team
number.

**No internet needed.** Sloth Tune and the robot work with the laptop on the robot's network only.
The internet is used only for update checks, shared logs and Claude Code, so the network check lists
what it finds there under **Internet (optional)**, as information, never as a failure.

**Robot numbers travel with the robot** (decision 308). The robot's physical numbers (its weight,
its turning inertia, and each mechanism's physics, CAD numbers, limits, speed caps and measured model)
are kept twice: in `slothtune.json` with the code, and in a file on the robot itself
(`/home/lvuser/slothtune-robot-numbers.json`) that a code deploy never touches. On connecting, and after
every save, Sloth Tune merges the two: each side gets the numbers it lacks, and where they differ the
better source wins (measured on the robot, then CAD, then a calculator or a typed setting, then drafted
from the code), then the newer. So every laptop that connects to a robot works from the same numbers,
with no internet. Calibrate, **Robot numbers** lists them all, where each came from and when, and
whether the robot's copy agrees. Gains are not robot numbers: they stay in the code and go with a deploy.

Step by step for each robot, what each red line means, and how to send the results to whoever is
helping: [Checking a robot's network](NETWORK_CHECK.md).

Troubleshoot's **Won't connect, or won't start** choice takes its answers
from the same check: no communications, communications but no robot code, losing communication, and
back from an event. **Run diagnostics** runs it afresh with everything else the tool can see.

### The radio (VH-109)

- **After an event:** the event's kiosk programs the robot radio for the event's network. Back
  home, it can't link to your access point radio until it is set again.
  - Its **SYS** light blinks once a second when it can't reach `10.TE.AM.4`.
  - SYS is solid when it's linked.
- **Setting it:**
  1. Run Ethernet from the laptop into the radio's **DS** port.
  2. Open `http://radio.local/`. Or set the laptop to `192.168.69.2`, mask `255.255.255.0`, and
     open `http://192.168.69.1/`.
  3. Pick **Robot Radio Mode**. The access point radio at home is in **Access Point Mode** instead.
  4. Enter the team number, and the same suffix and WPA keys on both radios, then press
     **Configure**.
  5. Set the laptop back to automatic.
- **Factory setting:** a radio out of the box is team 1 (`10.0.1.1`).
- **Firmware:**
  - The radio's page shows its firmware at the bottom; no version shown means firmware before 1.2.0.
  - Events required 1.3.0 or newer in 2025, and 2.0.0 or newer in 2026 (their kiosk: 2.0.1).
- **Power:** an access point radio refuses battery power: SYS, 2.4G and 6G blink fast and its Wi-Fi
  stays off. Power it from its wall adapter.

## Staying safe

- **The deadman.** On blocks and on the floor, nothing that moves a motor runs unless someone
  holds the deadman for the whole test: the tester's joystick right bumper (Driver Station port
  1), or **Hold to run** in the app's test banner, pressed with the mouse or a finger. Let go and it
  stops. No key does it: on the Driver Station laptop, SPACE is the E-STOP. Whoever holds it
  stands where they can see the wheels.
- **Tell it where the robot is.** "On blocks" means every wheel is off the ground. "On the
  floor" needs the bumpers on, the clear distance ahead and to each side, measured, and a person
  ticking each check: bumpers on, people clear of its path, the deadman holder able to see it. Before a blocks test that drives
  the wheels, they get a short kick (a quarter second): a wheel in the air spins up fast for little
  current, one carrying the robot doesn't, and then the test stops before it starts. If the robot
  turns while it's supposed to be on blocks, it stops too. The app asks again, with every box
  unticked, each time it connects and whenever the robot code restarts: what someone said earlier
  never carries over.
- **Stopping.** The red ABORT button or Esc stops everything. The Driver Station's disable is the
  real emergency stop and always works. Touching a joystick also hands the robot straight back.
- It will not run on a match field (FMS attached) or in autonomous, and it stops if the laptop
  disconnects, the battery sags, the robot hits something, or a motor gets too hot.

## The tabs

| Tab | What it's for |
|---|---|
| **Bring-up** | A newly built robot against its design file: the code, the robot off, the first power-on, each motor and shared shaft, then a signed report. Start here with a new robot. |
| **Guide** | The path to a tight swerve, step by step. Start here once the robot is brought up. |
| **Live** | Every module's angle and speed, what was asked against what happened. **Steering sensors** shows how far each steering motor's encoder is from its absolute encoder and, once the module has turned, motor turn per module turn (×1.00); the gyro's **Gyro check** reads heading UP or DOWN as it is turned by hand, its drift sitting still and its turn against the wheels when spinning. **Hand test** names one corner at a time to roll or turn and shows which corner's numbers moved, which way and how far, so swapped module files show; **Straight check** reads each wheel set straight. |
| **Motors** | Each motor's heat, current and health. Warns before a motor overheats, and stops one that's stalled or failing. |
| **Wiring** | The CAN chain and power feeds as a map, live. Finds loose plugs and bad power leads, finds which PDH port feeds each motor, and walks you through a wiggle test. Every device, the PDH's ports and each finding are shown on FIRST's own control-system drawing (WPILib's REV layout, CC BY 4.0), with the part in question outlined and the parts our robots don't use, such as pneumatics, faded. Troubleshoot's power and CAN checks use the same drawing. Each CAN bus is drawn in its cable color with its name (Drive train, Intake); the termination check takes two meter readings per bus to tell a missing terminator from one that isn't working or a broken cable; and each controller's faults, now and since the code started, are in Where to look. |
| **Tune drive train** | The test-and-adjust loop for each controller, with annotated graphs: what the controller saw, what it did, and what a change would do. **Each pod** first: one pod's steer motor, then its drive motor, each with that pod's own gains (saved to slothtune.json's `podGains` only where they differ from pidfproperties.json); **Use on every pod** when they all want the same. Then **Whole drive train**: all pods together on the shared gains, feedforward, slip current, spin and straight line. Faults on the motors being tuned show above it. |
| **Systems** | The robot's other mechanisms, grouped by subsystem (from the code and the design file) with their motors and sensors. Each one the code registers, such as a shooter's flywheel or an intake's pivot, is set up and tested through its own control loop: its physics, its limits found by hand, the team's top speed, then a test that stays inside the limits and under that speed. See [Tuning a mechanism](#tuning-a-mechanism-the-systems-tab). |
| **Calibrate** | Measuring the robot itself: module positions, wheel sizes, the gyro, mass and moment of inertia, each camera's lens (PhotonVision, with the team's 9 x 11 in 8 x 8 ChArUco board, drawn), where the cameras sit, and where the field's AprilTags really are. Faults on the motors and gyro a measurement depends on show with it. |
| **Joysticks** | Checks the drive team's joysticks, no robot needed: stick drift against the code's deadband, reach, triggers, and buttons that bounce. |
| **Gyro** (Calibrate, Gyro) | Drift standing still and the scale over full turns, for any gyro. For a Canandgyro (next year's gyro, the Boron) it also shows what the gyro reports about itself (temperature, firmware, faults now and earlier), and can **Calibrate it** (robot disabled, about 7 s still), **Blink its light**, **Clear its sticky faults**, and set its **report rates**. Setting one up with Alchemist: [GYRO_CANANDGYRO.md](GYRO_CANANDGYRO.md). |
| **Camera** (Calibrate, Camera lens and New field) | Connects to the camera's PhotonVision from the laptop: its version against PhotonLib, a guided lens calibration that tells the person holding the board where to put it, and at a new field, the camera tuned to its light, a slow spin at each spot to sweep the tags, and a check of the camera's mount. [VISION_LUMA_PHOTONVISION.md](VISION_LUMA_PHOTONVISION.md). |
| **Game pieces** (Systems, a mechanism, Game pieces) | A game piece sensed through a motor's own current (the motor controller reports it; no extra hardware), and held by a current limit, as in 2024. In the subsystem: `tune.currentSensor("Intake has piece", "Intake roller")`, whose `hasPiece()` the code reads (and `clear()`s once the piece is gone); and `tune.holdCurrent("Intake roller", motor::set).subsystem(this)`, with `on()` and `off()`. **Calibrate with pieces** runs it with a set number of pieces fed one at a time when the banner says (an arm sweeps empty, then once with each) and sets the threshold halfway between empty and a piece, how long it must last, and how long to ignore each start's spin-up; for an arm, the current it draws empty at each position too. **Tune the hold current** works like the slip test: with a piece in, the limit steps down while a person pulls the piece the same way each time; where it slips, times 1.5, is the hold, and it checks how fast the motor warms there. The motor guard treats a hold as a stall on purpose but still protects it from heat. Both save to `slothtune.json` after a preview. A ground intake is calibrated on the carpet too. Examples' feeder shows both. |
| **LEDs** (Live, LEDs) | Each LED controller the code registers, drawn the way it lights: a REV Blinkin's pattern by its name in REV's table, and an addressable strip's LEDs by color. A Blinkin can't report what it shows, so this is what the code asks for. **Try a pattern** shows a Blinkin pattern, or a color, a rainbow or a **walk** (one LED moving along, to check the strip's length and direction) for up to 15 s, then the robot hands the LEDs back to the team's code; nothing moves, so no deadman, and it is refused during a match. On a real robot a Blinkin shows patterns only while the robot is enabled (the roboRIO keeps PWM outputs off while disabled); a strip works disabled too. In the robot code: `tune.led("Underglow", new Spark(9))` for a Blinkin, `tune.led("Strip", led, buffer)` for an AddressableLED and the buffer the code sends, `tune.led("Under-glow", pdh)` for a REV PDH's switchable channel (on or off, and the PDH reports which), `tune.led("Camera", LedDevice.limelight("limelight"))` for a Limelight's LEDs; a Lumyn ConnectorX goes through the adapter in [LEDS.md](LEDS.md). A device that can say something back shows it on its own line ("It reports: on", "camera answering", "connected"). Examples' `Lights` shows a Blinkin, a strip and the PDH switch; Troubleshoot's **The LEDs are dark** walks through the rest. |
| **Auto-tune** (Tune drive train, Each pod) | Tunes every pod's own steering, or drive speed, by itself: it runs the test on all four pods, reads each pod's result on its own, changes only that pod's gains, and goes again, up to 8 rounds. A person holds the deadman the whole time; letting go pauses it (**Continue** runs that round again), and ABORT stops it. Each change at most doubles or halves a gain. A pod that meets every goal stops changing; when every pod asks for the same change to a shared setting (a ramp rate), it is made once for all. Drive speed on the floor first measures each pod's feedforward; on blocks it can't (the wheels carry no weight) and says so. At the end every pod is back on its best gains, and **Save these gains** writes them, after the usual preview. It shows what to check before it starts. |
| **Checklist** (at the left of the stage bar) | The team's A Check: a **Pre-flight** list before each match and a **Post-flight** list after it. Items Sloth Tune can see tick themselves from the robot (on, enables, battery at rest, every motor OK, the robot's own checks, a controller on port 1, a tag in view, the newest match log read); the rest are a person's. The parts to inspect and test come from the robot's code, a **Battery Beak** box says whether a battery is fit for a match, and **Save this check** keeps the match, the batteries and the driver's notes on this laptop. A team's own list goes in slothtune.json (`matchChecks`) through **Edit the list**. **Run the pit test…** (on blocks only, refused on the floor) runs the steering, a gentle drive spin and each mechanism's step test one after another; **The right auto is selected** shows the robot's auto chooser pick, or the auto its code always builds, and whether its file is deployed. |
| **Troubleshoot** | **Start here** asks two questions, one at a time: what the robot is doing wrong, then which problem is closest to what you see (every problem on one page is one press away). Or type what you see in your own words ("arm falls", "keeps disconnecting"): the problems that fit are listed, the closest first, and you pick. Words about a status light ("spark blinking red") or about parts coming loose list that lookup first. The problem opens on **Is this what you see?**, then asks one yes/no check at a time, easiest first (tier 1: power, firmware, network, plugged in; 2: electrical, then mechanical; 3: under load, intermittent, settings), with a drawing of what to look for, and what the tool already knows in words. Each check is walked **Test, Fix, Test again, Problem gone?**: a No shows the cause and the fix as steps, the same check is asked again after the fix, and the problem is closed as fixed only when it no longer happens. **I can't tell** puts a check off instead of guessing. **Run diagnostics** checks everything the tool can see at once and lists what might be wrong, each finding opening the problems it shows up in. **Group by: cause** lists the problems by the four causes, for mentors. **Robot messages** lists every error and warning the robot has reported since you connected (its console on a real robot, its alerts on any), each once with how often and how recently, so what keeps coming back stands out. Its **Won't connect** problems (no communications, no robot code, dropping out, back from an event) take their answers from **Check the networks**. **Status lights** shows every color and pattern of each device's light (SPARK MAX and Flex, roboRIO, the robot signal light, the VH-109 radio, the PDH, the Canandgyro), from the makers' pages, with what to do; connected, it marks what the robot should be showing now. A check whose drawing shows a light opens it, and the Wiring tab's device cards and the Motors table show the same on hover. |
| **Config** | Checks the swerve config files for mistakes, with one-click fixes. |
| **Runs** | Every saved test, and **Match logs**: what went wrong in a match and where to look. |

## Bringing up a new robot (the Bring-up tab)

When the mechanical and electrical teams hand over a newly built robot, start in **Bring-up**,
before the Guide. It checks the robot against its **design file**
(`src/main/deploy/design/devices.json`): every motor in YAGSL's style (`"type"`, `"id"`,
`"canbus"`), with its PDH port and breaker, inversion, brake or coast, current limit, gear ratio,
which way is positive, and which motors share a shaft; every sensor on its port; each CAN bus by
its cable color (CTRE's cable: a color with green, green is CAN-L), so a SystemCore robot's buses
are told apart. The team's four, in the order buses take them: yellow, white, light blue and
purple, each with green.

1. **The design file.** *Draft from the code*, or *Import a spreadsheet (CSV)* from the design
   team, then go through it with the mechanical and electrical leads and fill in what the code
   can't know (breakers, PDH ports, gear ratios, which way is positive) with **Edit motors**. Two
   motors on one shaft each need a gear ratio. The command line does the same:
   `py -3.12 tools/slothtune design --project Peashooter`.
2. **The code against the design.** CAN IDs, a SPARK MAX created for a SPARK Flex, a follower set
   the wrong way, a port: fix whichever one is wrong.
3. **Robot off:** breakers, terminators (about 60 ohm across CAN-H and CAN-L), battery, radio.
4. **First power-on:** every controller heard (Motors), the CAN cable in order (Wiring), then
   every sensor: **Start the live readout** shows each sensor's value as the robot reads it, and
   ticks each one the moment it changes, while someone trips them by hand (block the beam, press
   the switch, turn the encoder). The robot reads the sensors the code registers
   (`tune.watchSensor("Intake beam", beam::get)`) and opens the design file's others from their
   ports for the readout only; a port the code already uses needs registering to be seen.
5. **Each mechanism motor alone**, on blocks with the deadman held: it runs at 8% for 0.6 s with
   the robot's own code paused, and you say which way it went. Its encoder always agrees with
   the code, so only a person can tell if that is the right way. With no positive direction in
   the design yet, press the way it went (**Up**, **In**, **To the shooter**, or **Other**), then
   say whether that is the way the code should move it forward: the design file keeps the answer
   (and the PDH port the run found, if it had none).
6. **Motors that share a shaft:** first one alone with the others held at zero, so the shaft
   turns them; each must turn the way its own setting expects. Then all together: if two push
   against each other the robot stops it at once.
7. **The drivetrain:** the Guide's path, below.
8. **Sign off:** each lead types their name; the report is written, dated, into the robot's
   `bringup` folder. Commit it with the code.

## The path (the Guide tab)

The Guide walks Day's steps in Day's order, one at a time, with why each matters; Day keeps the
record. Every one of Day's steps has ONE ID, its stage's number and its place in that stage on Day
("2.3" is Bring-up's Sensor health), and Day, the Guide, every tool's list, each Next and the command
line (`session plan`, `session check 2.3`) all show that same ID. A Guide step that walks several of
Day's steps shows their range ("2.4–2.6"); a step of the Guide's own, and a tool's job that is not
one of Day's steps, has no number. Counts ("0 of 9") count only Day's steps. The Guide opens on Day's
Next; when that step is done in a tool (2.1 in Motors), the Guide shows it in its place and opens that
tool. The Guide has one button of its own on the top bar, after Day, because its steps run through
four stages.

**1. Get connected**
- 1.1–1.6: Connect and check the configuration: the whole stage on Day.

**2. Bring-up**
- 2.1 and 2.2 (every controller heard, CAN bus load) are done in Motors and Wiring.
- 2.3: Sensor health (robot disabled).
- 2.4–2.6: Hand check: every module straight with its bevel gear to the robot's left, then turn
  each wheel and module by hand, then the whole robot counter-clockwise; the app checks every
  sensor, the gyro included, counts the right way.
- 2.7: Wheel offsets (wheels straight, bevel gears to the left, a straight-edge squared to the
  frame).
- 2.8: On blocks, every wheel drives the right way. The first step with the robot enabled.
- Not one of Day's steps: measure the robot, module positions with a tape measure, wheel sizes
  with a push (Calibrate).
- 2.9 (the driver's controller) is done in Joysticks; 2.10 (PDH channels, optional) in Wiring.

**3. Tuning**
- 3.1: Steering, on blocks.
- 3.2: Steering, on the floor.
- 3.3: Where the wheels slip, so the drive current limit sits just under it.
- 3.4: Drive feedforward.
- 3.5: Drive speed.
- 3.6 (mechanisms) is done in Systems.

**4. Testing**
- 4.1: Spin check.
- 4.2: Straight line (graded on a tape, or AprilTags at both ends).
- 4.3 (a maneuver, scored) is done in Calibrate, Accuracy.
- 4.4: Drive it with the sticks: forward, sideways and turning each go the right way.
- 4.5: Heading hold: tunes YAGSL's heading PID (see Heading correction below).
- Not one of Day's steps: motion profiles. Optional, and locked until steering and drive pass on
  the floor.
- Not one of Day's steps: save and commit.

Each step says where the robot must be (and checks it), why it matters, what you need, and what
to do. A step ticks itself off when a test on the real robot passes; simulator and practice runs
never tick a step.

## Where to start, and what to do next, in each tool

Calibrate, Config, Motors, Wiring and Joysticks each open with a card: what the tool is for,
what to bring, and its jobs in order, each marked **done**, **needs a fix**, **to do**,
**later** (with a button to what it waits for), **optional** or **not needed**. The highlighted
job is the one to do next; **Start here** or **Next** goes to it. The marks come from evidence:
the robot's files, the runs saved on this laptop, what each tool measured, and the live robot.
When a panel's job checks out, the panel says so and offers the next one; when a tool is done, its
card points to the next tool or back to the Guide.

Every panel's instructions sit in a **How to do it** block. The **How-to instructions** switch on
any card shows or folds all of them; leave it on while learning. The `setup` command gives an AI
agent the same cards (`slothtune setup --project Peashooter`).

## Redo one part

Already set up, and one thing changed? The Guide's **Already set up? Redo one part** checks only
that part, and leaves the rest of the robot's settings and results alone:

| Part | Its checklist |
|---|---|
| A swerve module (replaced, rebuilt, acting up) | Both controllers heard, sensor health, hand check of that module, its offset only, its direction on blocks, steering on blocks on that module, feedforward against the other three |
| A motor or controller | Heard with its CAN ID, its type, its PDH port; then its module, if it's a swerve motor |
| The gyro | Health, turned by hand (counter-clockwise reads positive), a minute standing still, full turns, a spin check |
| A camera (moved, bumped, replaced) | Listed for the robot, its position measured again |
| A new field or event | Welded or AndyMark, the tag survey, the survey uploaded to each camera |
| Wheels or tread | Wheel sizes, then a straight line on a tape |
| A mechanism (its first time on the real robot, or rebuilt) | Registered and heard, its physics, its limits by hand and which way it reads, its limits and top speed saved, a half-speed run, its planned speed, the gains in the code |

Starting a part stamps the time: only what is done from then on counts for it, because the part
changed. Its steps run on that part alone (the tuner opens on that module; its offset is the only
one written).

## Tuning from AdvantageScope

The same live gains are in AdvantageScope too. Connect it with the **NetworkTables 4
(AdvantageKit)** live source, turn on tuning mode (the slider icon), and open the **Tuning,
SlothTune** table: type a new value and press Enter. The robot checks it against the same limits
as the app, and puts the field back to what is really running if it refuses (`Status`, in the same
table, says why). Edits wait while a test is running and are refused with the FMS attached. The
app and AdvantageScope always show the same values, and every change goes into the match log.
For 2 seconds after AdvantageScope (or any laptop) connects, its values are put back rather than
used: on connecting it sends its last values again, and after a robot restart those would bring back
a gain you tried and never saved. If an edit says "sent again", type it again.
`"advantageScopeTuning": true` in `slothtune.json` turns this on; both robots have it on.

## Keeping PathPlanner in step

PathPlanner keeps its own copy of the robot (`deploy/pathplanner/settings.json`) and plans every
auto from it. The Config tab's **PathPlanner against the code** panel compares every setting with
where the truth lives (the YAGSL files, `MAX_SPEED` in `Drive.java`, and the mass and moment of
inertia measured in the Calibrate tab), checks each path's speed and acceleration limits against
what the robot can do, and checks every named command an auto uses is registered in the code.
**Make PathPlanner match the code** writes the settings with a diff preview; close the PathPlanner
app first, or it writes its old values back. The same check runs as `py -3.12 tools/slothtune
ppcheck`, and on every pull request as the suggested "PathPlanner matches the code" check.

## Mechanism designs from ReCalc and AMBcalc

If a mechanism was designed in [ReCalc](https://www.reca.lc/) or [AMBcalc](https://ambcalc.com/),
paste its share link into the Config tab's **Mechanism designs** panel. The link holds the whole
design (motor, count, gearing, arm or spool or wheel, load, current limit), so nothing is fetched.
The tool names the mechanism from the calculator (a flywheel is "Shooter" until you rename it),
attaches the motors whose names start with that name, and checks the design against the robot:

- the motor really fitted and how many, and the team's current policy for it;
- velocity setpoints in that subsystem's code that the motor can never reach (Peashooter's
  `shootX()` asks its Vortexes for 9999 rpm; their free speed is 6784);
- for an arm, whether the motors can hold the load out level at the design's current limit;
- for a drivetrain link, the YAGSL gearing, wheel and mass, and PathPlanner's wheel grip;
- with **Check against the newest match log**, what the robot measured: each motor's speed per volt
  (which tells a NEO from a Vortex whatever the files say) and how long it sat at its current limit.

It fills in only what a design should decide: a drivetrain's gearing when it is one REV sells, the
robot's mass until it is weighed, and the motor type of a mechanism motor nobody has named yet.
Never the drive current limit: the slip test measures that. Saved designs keep only the link, in
`slothtune.json` under `"designs"`.

## Tuning a mechanism (the Systems tab)

The Systems tab lists every subsystem with its motors and sensors. A subsystem comes from the code
(each class that extends `SubsystemBase`, with the motors it gives the motor guard) and from the
design file's `subsystem` field, joined by name: Intake shows its rollers from the code and its
beam break from the design file. The drive train is tuned on **Tune drive train**.

A mechanism can be tuned once its subsystem registers it. The subsystem keeps its own control loop
and only tells the tool how to read the mechanism and how to set its goal, so what gets tuned is
what runs in a match. Register it after `SlothTune.install`, as Peashooter's `Intake.tuneWith`
does:

```java
tune.system("Intake pivot", TunableSystem.Kind.PIVOT)
    .units("motor rotations")
    .position(moveEncoder::getPosition)
    .velocity(() -> moveEncoder.getVelocity() / 60.0)
    .goal(p -> targetPosition = p)
    .stop(() -> targetPosition = moveEncoder.getPosition())
    .subsystem(this)
    .motors("Intake pivot")
    .sparkGains(intakeMoveMotor);
```

- **Kinds:**
  - `PIVOT` and `ELEVATOR` are positions. They need `position(...)` and limits. One the code reads
    in meters (or radians) shows in inches (or degrees) in the app and the robot's messages; the
    code, its goals and the limits saved in `slothtune.json` stay in its own units.
  - `FLYWHEEL` and `ROLLER` are speeds. Their `velocity(...)` and `goal(...)` are in the speed units,
    such as RPM.
- **What each call does:**
  - `goal` sets the subsystem's target.
  - `stop` says what stopping means: a pivot holds where it is, a flywheel coasts down.
  - `subsystem` is held while a test runs, so its default command stops. Its `periodic()` keeps
    running.
  - `motors` names the motors whose current and volts are recorded.
- **Live gains:**
  - `sparkGains` lets the tab change the SPARK's closed-loop gains live: kP, kI, kD, kS, kV, kA
    and kG.
  - `control(ControlType.kPosition)` says how the code runs that SPARK. Add it when `setSetpoint` is
    also given a slot or a feedforward: REVLib 2026 then never says the mode, and the mode decides
    which gains apply. When the code uses one mode on that SPARK, Sloth Tune reads it by itself.
  - A mechanism whose code gives `setSetpoint` its own feedforward volts (WPILib's `ArmFeedforward`, a
    saved holding table) is tuned on kP, kI and kD only. The SPARK's kS, kV, kA, kG and kCos stay as
    they are, because both would act at once, and the report gives the measured ones for the code.
  - A mechanism whose code moves its goal along a profile of its own (a `TrapezoidProfile`, MAXMotion) is
    judged against what its SPARK was told, not against the test's goal: the profile's own lateness isn't
    the gains' doing, and no kP would remove it. The report says how much later that profile ends.
  - "Its setpoint carries no speed" comes with a line of code: in plain Position mode REV applies no kV, so
    the volts for its profile's speed go out with the setpoint. Copy it over the `setSetpoint` it names.
  - "Stops at ... a second while its goal moves at ...: a limit, not its gains" means its speed stayed flat
    while it fell further behind. Look at the motor's current limit and the battery, then for something
    rubbing, then the gearing; or ask for less speed.
  - `gain(...)` adds any other gain.
  - Live gains are never saved to the controller. After an auto-tune, **Save to slothtune.json…**
    writes the gains it changed under the mechanism (`systems.<name>.gains`); the robot sets them
    every time it starts, after the code's own values, and its startup report says so. One outside
    the gain's range is skipped, and the report says that too.
- **Model constants** (decision 296):
  - Auto-tune's **Measure, then compute** finds the mechanism's model: friction kS, kV, kA,
    gravity kG, where a pivot is level, and how late its speed reads. **Save the model to
    slothtune.json…** writes it under the mechanism (`systems.<name>.model`), in the code's units,
    after a preview, the same way as its gains. A simulator run's model is never offered.
  - The robot loads it at startup and its startup report says so. The code reads it with
    `model(...)`, which falls back to the code's own number until one is saved:
    `double kG = sys.model("kG", 0.3);`.
  - **Calibrate, Model constants** shows each mechanism's model in `slothtune.json`, as the robot
    loaded it, and as its last measuring run found it, with the robot's weight, moment of inertia
    and wheel size and where each came from. It says when the robot runs an older model (redeploy)
    and offers to save a newer measurement.

Set each mechanism up from top to bottom:

1. **Its physics.**
   - Paste its ReCalc or AMBcalc share link, which holds the whole design (nothing is fetched).
     ReCalc's arm, linear, flywheel and intake pages each fit one kind. AMBcalc's mechanism and
     startup pages are a motor turning a radius against a load, which is an arm or an elevator's
     spool, depending on how the code registers it. A note says when the link leaves AMBcalc's own
     1 in radius or 50 lbf load in place.
   - Or type the numbers from the AMB spreadsheet: motor, count and ratio, then the arm length and
     load, the spool diameter and load, or the flywheel's moment of inertia. Only a ReCalc link
     carries a flywheel's target speed.
   - From these it works out the free speed and the feedforward (kS, kV, kA and kG), using
     WPILib's motor models.
   - If the units don't say how they relate to the mechanism, fill in **One radian of it is**. The
     units it understands without help are motor rotations, RPM, degrees, radians, rotations and
     meters. For a flywheel or roller the field reads **One radian of it per second is**.
2. **Its limits** (a pivot or elevator). **Set limits by hand…** runs with the robot disabled and
   the mechanism's motors coasting. A person slowly moves it to each hard stop, and those two
   positions become its minimum and maximum. No test runs without them.
3. **Its top speed.** Set the team's maximum speed and acceleration for testing it.
   **Save to slothtune.json…** writes the physics, limits and maximums, showing the diff first.
   Redeploy so the robot enforces them from startup.
4. **Test it.**
   - **Before you run:** the robot is enabled, the deadman is held, and someone is watching with
     hands clear.
   - **Half speed first.** The test starts at **Half speed**: half its planned top speed (a
     flywheel's goals are halved too). Pick **Full speed** after a clean half-speed run on the
     real robot.
   - **A pivot or elevator** moves between 30% and 70% of its travel. Its top speed is a quarter of
     its free speed. Its acceleration is a quarter of what full voltage gives, less what holding it
     up takes.
   - **A flywheel** spins up to half its target speed, then to its target speed, then down. That
     speed is capped at 90% of its free speed. With no target speed, it goes to 60% of its free
     speed.
   - **Limits:** the team's maximum caps both kinds. The goal moves along a profile, holds at each
     end, and stays at least 5% inside the limits.
   - **Stops:** the robot stops the test at once if the mechanism goes 3% past a limit, or faster
     than 1.5 times the test's top speed.
   - **The report:** how it followed each move, its overshoot, how long it took to settle, and the
     volts that held it. If a flywheel settles short of its goal, the report suggests a kV from the
     physics, and its **Try kV** button applies it live.
   - **In the simulator,** the mechanism's physics aren't modeled, so only the sequence is checked.
5. **Auto-tune it.** **Auto-tune…** beside **Run** tunes the mechanism's own gains while a person
   holds the deadman, one of two ways. Tick the checks (it moves freely, its limits are right,
   someone holds the deadman, the robot is enabled) and press **Start**.

   **Live graphs:** while any test of the mechanism runs (a Run, the measuring run, every check),
   the graphs above grow as it moves: the target and where it is, and below, the error between
   them (the target less where it is: above zero it is behind, below it has gone past). During the
   measuring run there is no target: the graph below shows the volts it asks for and the volts the
   SPARK applies. The robot sends its newest rows about ten times a second; afterwards the graphs
   keep the last run.

   **Measure, then compute** (recommended; on blocks or in the simulator):
   - **The measuring run** (about half a minute, `system_id`): the robot's code pauses and the
     mechanism's SPARK is run by voltage. A pivot or elevator finds the volts that hold it, sweeps
     its travel at a governed speed (the first two sweeps map the hold everywhere, so an arm past
     vertical is held too), then makes quick steps, braking before each end; a flywheel ramps and
     steps. It stops itself on an inverted motor, a jam, its limits or too much speed.
   - **The model:** friction, back-EMF, inertia and gravity fitted from that run, its speed
     reading's delay (and a filter to try when it is long), and the battery it held. Every gain
     follows: LQR for a position loop, SIMC for a speed loop, MAXMotion's limits and voltage
     compensation, only the gains the mode its code runs the SPARK in uses.
   - **Check runs:** the step test with the gains it had first (the baseline), then the model's, up
     to four times, softer or harder (a flywheel or roller tries kP alone first, then the PI gains
     only if kP alone falls short, and trims the better of the two). It keeps the best, and puts back every gain it started with if
     the model's can't beat the baseline or still ring. **Save to slothtune.json…** writes what it
     changed. Every part of it has a lesson (Lessons, unit 13).
   - **In the simulator** REVLib's SPARK runs its loop once a robot loop and applies kD far harder
     than a real one, so the simulator's gains are kP alone: practice there, tune on the robot.

   **Round by round:**
   - **Each round** runs the same test as **Run**, then changes **one gain**: gravity (kG) or speed
     (kV) first, from the physics or, with none entered, from the run's own volts and speeds; then
     kP, down for overshoot or ringing, up for lag or settling short. No change more than doubles or
     halves a gain, and every change stays inside the range the code allows.
   - **A change that makes it much worse** (twice the best round's cost) is undone at once and not
     tried again; the next idea is. A kV on code that holds a position in the SPARK's own loop is
     the usual one: that loop is given no speed, so a kV only pushes the mechanism off.
   - **It stops** when it meets every goal, when the next step is a person's (a gain the code
     doesn't register, a kP of 0), when two rounds don't beat its best, or after 8 rounds. It always
     ends on its best round's gains.
   - **Let go of the deadman** and the round stops and waits; hold it again and press **Continue**.
     **ABORT** stops it for good.
   - **Save to slothtune.json…** keeps what it changed (see Live gains above). Nothing is written
     until then. **Try on a made-up elevator** (or flywheel) runs it on this laptop with nothing
     moving, to see how it works.

**Practice first.** The [Examples](../Examples/README.md) project is a simulated robot with an
elevator, a shooter pivot, a two-joint arm, a two-wheel shooter and a feeder from past seasons.
Each moves under WPILib's physics, so a test there shows real tracking and overshoot to learn from.

**First time on the real robot? Walk me through it** opens the mechanism's checklist, which works
like the Guide's **Redo one part**. Each step ticks itself off from what the robot shows, counting
only what was done since you started it. The simulator never counts. The steps:

1. The real robot is connected and its code registers the mechanism.
2. Its motors are heard, with no faults.
3. Optional: its test in the simulator.
4. Its physics.
5. For a pivot or elevator:
   - its limits, moved by hand;
   - toward its top end, its reading goes up. A person watches the live reading and says so; if it
     goes down, the encoder is inverted in the code.
6. Its limits and top speed are saved, and redeployed.
7. The robot is on blocks and the mechanism's path is clear.
8. A clean half-speed run.
9. A run at its planned speed that scores well.
10. The gains that worked are in the code.

Faults on the mechanism's motors show at the top of the tab. The settings live in `slothtune.json`
under `"systems"`, one entry per mechanism:

```json
"systems": {
  "Intake pivot": {"min": 0.0, "max": 17.8, "maxVelocity": 20, "maxAccel": 60,
                   "link": "https://www.reca.lc/arm?..."}
}
```

The robot reads `min`, `max`, `maxVelocity` and `maxAccel`, and enforces them. The laptop also reads
`link` (the ReCalc or AMBcalc link), or `physics` for the typed-in numbers, and `unitsPerRadian`.
A mechanism with a shape also has `shape`, `gravity` and `keepout` (below).
`maxVelocity` is the team's ceiling, the fastest anyone may test it. The half-speed first runs come
from the test itself, so going faster never needs a redeploy.

### Its shape, the volts that hold it, and its keep-outs (Shape and limits)

A pivot or an elevator has a third view beside **Test it** and **Game pieces**: **Shape and
limits**. Say what the mechanism is and how big, and the page draws it from the robot's side,
works out the volts that hold it still everywhere in its travel, and turns the robot's keep-out
zones into limits. It needs no robot, so it can be done while the mechanism is still in CAD:
**Plan a mechanism that isn't built yet** (under the list) adds one by name before any code
registers it. Nothing in this view moves the robot.

1. **What it is.** Lengths are typed in inches, weights in pounds and angles in degrees.
   - **A simple arm:** where its pivot is, how long it is, its reading when it is level, and
     whether a larger reading lifts it.
   - **A four-bar:** the crank, coupler and rocker lengths and where the rocker's pivot sits from
     the crank's. A four-bar changes its leverage as it moves, so one kG never fits it.
   - **A lift:** its sliding sections from the lowest up to the carriage, each one's travel and
     weight, and its rigging. On a **cascade** lift every section rises at once and one voltage
     holds it at any height. On a **continuous** lift one rope lifts the lightest section first,
     so the load steps up part way and the plot shows each step.
   - **It rides on** another mechanism: an elbow on a shoulder, an arm on a lift, a telescoping
     section on an arm. Up to three in a row. What rides on a mechanism is part of what its motor
     holds up, so the carrier's numbers change when the rider's weight does.
   - **What it carries:** each weight and how far along it sits. With none typed, the physics'
     load at its arm length is used (a lift: on its carriage).
2. **The volts that hold it still.** The plot is the feedforward that cancels gravity across the
   travel, with the other mechanisms held where the sliders have them. The dashed line is what one
   number gives (kCos for an arm, kG for a lift), and the words under it say how far that misses.
   Within 0.15 V everywhere, one number is enough. Past that, use the table the save writes. The
   numbers come from the weights and lengths typed here, so they are a starting point: the
   measuring run on the robot is the check.
3. **Keep-outs and limits.**
   - Type the frame once: how far its front and back are from the middle, how high it is solid,
     the bumper's thickness, how far past the frame anything may reach and how tall the robot may
     be. That makes the usual zones: the floor, the frame, and the space past the reach and height
     limits. Check the game manual for the last two.
   - Add your own zones (a box each) for anything else to stay out of: a camera, the intake's
     path, the other mechanism's motor.
   - **One mechanism:** the page gives the range that is clear around where it is now, and what
     stops it at each end. **Use these as its limits…** saves them as its minimum and maximum.
   - **Two mechanisms:** a map shows every pair of positions, clear or blocked and by which zone.
     The box drawn on it is the largest range of each that is safe in any combination. Past the
     box, how far one may go depends on where the other is, and the save writes that as a table.
4. **Save shape…** shows the diff first, like every save. It writes each shape that changed, the
   frame and the zones, and the tables the robot code looks up. Each table remembers which numbers
   it was made from. Change a mechanism's physics or limits later and the same save rewrites the
   tables that follow; if a table is ever behind its numbers, the list says **saved table out of
   date** beside the mechanism until its shape is saved again. Redeploy afterwards.
5. **Measured on the robot (optional).** After a measuring run of the mechanism (**Test it**,
   **Measure it**), the plot gains dots: the volts that really hold it, read off the run's slow
   sweeps. Going one way the motor's volts are the hold plus what moving costs; coming back, the
   hold less the same. The average of the two is the hold, and half their difference is the cost
   of moving. Under the plot the page says how the dots sit beside the shape:
   - **Within 0.15 V everywhere:** the shape is right.
   - **One factor** (1.18 times, the same all the way): the form is right and a size is off. More
     weight or a longer reach than typed, or less gearing.
   - **The same volts more or less everywhere:** a steady push the shape doesn't have (a spring, a
     cable), or on a lift more weight riding the whole way than typed.
   - **Neither:** something shapes the hold that the shape doesn't describe, or its level reading
     is off.
   - **It drags** between two readings: moving cost more there than elsewhere at the same speed.
     Something rubs or binds. Fix it before tuning; no gain makes up for friction that isn't even.
   - **A lift's handoff:** where the volts step, beside where the rigging says the load is handed
     over. A step in the wrong place means a section's travel or weight is typed wrong.

   **Save the measured table…** writes what was measured as the table the robot looks up. Where
   the run swept, the table is the measurement. Past that, and in the rows for another
   mechanism's other positions, it is the shape corrected by what the run learned. A measured
   table is kept through later saves of the shape; **Go back to the shape's table…** undoes it.
   Measure again after the mechanism changes (weight, gearing, a spring). A run keeps where the
   other mechanisms stood, because what an arm holds up depends on where the arm it carries is.

In `slothtune.json`:

```json
"frame": {"front_m": 0.38, "back_m": 0.38, "top_m": 0.15, "reach_m": 0.45, "height_m": 1.9},
"keepouts": [{"name": "camera", "kind": "box", "x": [0.2, 0.3], "z": [0.4, 0.5]}],
"systems": {
  "Wrist": {
    "shape": {"type": "arm", "on": "Lift", "length_m": 0.36, "level_at": 0, "sign": 1, "units": "deg"},
    "gravity": {"unit": "V", "from": -90, "to": 90, "with": "Lift", "volts": [[...], ...]},
    "keepout": {"with": "Lift", "from": 0, "to": 1.2, "min": [...], "max": [...]}
  }
}
```

The robot loads `gravity` and `keepout` at startup and its startup report says so. The library
only looks numbers up, and the code asks for them where it sets its goal:

```java
// The volts that hold it where it is, in place of one kG or kCos. 0 until a table is saved.
double hold = wrist.hasGravityTable() ? wrist.gravityVolts(angle) : kG * Math.cos(angle);
// A goal held inside what the keep-out zones allow, with the lift where it is now.
double goal = wrist.clampAllowed(wanted);
```

- `gravityVolts(reading)` reads the other mechanism's position from its own registration, so both
  must be registered under the names the table uses. `gravityVolts(reading, otherReading)` takes
  it as a number, for a pose being planned.
- `allowed(reading, otherReading)`, `allowedMin(otherReading)`, `allowedMax(otherReading)` and
  `clampAllowed(goal, otherReading, fallback)` answer from the limits table.
- **The library never changes a goal by itself.** It raises **inside a keep-out zone** on the
  dashboard and in the tool when a mechanism is outside its table, the tool's own tests won't
  start from there, and they keep their moves inside what is allowed. What a goal does about a
  zone is the code's decision, with `clampAllowed`.
- With a table saved, leave the SPARK's own kG and kCos at 0: the table replaces them.

### Why it moves the way it does (Response, optional)

The goals and the advice judge a run. **Response** is the deeper look for when they have run out:
it reads a saved run as a *second-order answer*, a weight on a spring with a damper, which is how
a position loop on a motor behaves. It is optional, and it is only worked out when you open it
(fitting the steps takes the laptop a moment). Nothing in it moves the robot or sends a gain.

- **Tune drive train**, the **Response** pane beside *Goals and advice*, for a steering step test:
  the biggest steps of each pod.
- **Systems**, the **Response** view of a pivot or an elevator: its newest step test, read against
  its moving goal, or what the gains worked out from its measured model do.

| It says | Meaning |
|---|---|
| Damping ratio | How quickly a swing dies out. Under 1 it goes past its target and comes back; about 0.7 is the usual aim (a few percent of overshoot). kD and the motor's own back-EMF raise it. |
| Natural frequency | How fast the loop answers. kP sets it: twice the frequency settles in half the time and takes four times the kP. |
| Dead time | How long after the setpoint changes before the reading moves: the 20 ms robot loop, CAN, the ramp rate and the log's own timing. No gain shortens it. |
| Runs behind | A mechanism following a motion profile: how far behind its moving goal it runs, as time. In plain Position mode drag and back-EMF against kP set it, not how heavy it is. |
| Phase margin | How far the loop is from ringing (45 degrees or more is steady), and how many more milliseconds of delay inside the loop it could take. |
| Fit | How much of the recording the description explains. Under 90% something else shapes the run (slack, a limit on the output) and the numbers are rough. |

What it will not say: a run shows the dead time from outside, and can't tell how much of it sits
inside the control loop. So the dead time is never turned into a stability margin. The margin
shown is the one the answer itself shows.

A mechanism's step test is compared with its measured model: how far behind the model says those
gains should run, against how far behind it did run. When they agree the model can be trusted for
the next change. When it runs further behind, the mechanism has more drag than the model (measure
it again if it has changed). A SPARK in MAXMotion is not compared this way: there the speed
feedforward carries it along the profile.

**Gains for the answer you want.** Type how long a step may take to settle and how far past it may
go, and **Work out kP and kD**. For steering the gains come from that run's own reading, and kP
stays within twice or half what the run used: one run can't vouch for more, so apply it, run the
step test again, and ask again from the new run. For a mechanism they come from its measured
model, inside the ranges the robot allows, with the model's own run of the step test beside them
(the current limit and the profile are in it). **Put these in the gains box** only fills the gains
box: its own button sends them, and the next run judges them. It is a starting point, like every
number worked out ahead of a run.

## Heading correction (YAGSL's heading hold)

YAGSL can hold the robot's heading while it drives with the turn stick centered: with
`setHeadingCorrection(true)`, whenever the turn asked for is under 0.01 rad/s and the robot is asked
to move, `SwerveDrive.drive()` replaces the turn with its heading PID's answer (the `heading` p, i, d in
`controllerproperties.json`, times the robot's top turn speed). It is off by default, it is not in
`setChassisSpeeds` (PathPlanner autos), and the same PID turns the robot in drive-by-angle control.

- **Tune it after the straight line passes.** It hides a drivetrain fault instead of fixing it, so the
  Straight line test turns it off for its run and puts it back after.
- **The Heading test** (Tune tab, Heading; Guide step 4.5; on the floor) drives out about 10 ft and
  back. A second into each leg the heading to hold jumps 10 degrees and the heading PID turns the robot
  to it. Goals: 10-90% in 0.5 s, overshoot under 10%, inside 1 degree within 1 s, under 0.75 degrees
  after. Practice runs use a model.
- **Auto-tune** (Heading, or its stage in Tune everything) runs that test round by round: kP up when slow
  or off, kD up and then kP down when it swings past.
- **Tune everything turns it on** (decision 306) at the very end, when the straight line met every goal
  with correction off and the heading PID met every goal; its Save then writes the switch with the
  gains. If either missed, it says which and leaves the switch as it was. Practice pods never turn it on.
- **Turning it on:** the Tune tab's Heading correction gain switches it live; Save writes
  `"headingCorrection": {"enabled": true}` to `slothtune.json` (a `deadband` key sets YAGSL's deadband)
  and Sloth Tune turns it on at boot. The kP, kI and kD save to `controllerproperties.json`.

## Saving what you find

Gains changed live (in the app or in AdvantageScope) are lost when the robot code restarts. **Save to the robot files** shows
exactly which lines change (a diff) before it writes anything. Then:

1. Redeploy, reconnect, and check the startup list on the Live tab shows your new values.
2. Commit on your own branch and open a pull request (see `CONTRIBUTING.md`).

## Batteries

The team's batteries are MK ES17-12s: "12 V" on the label, about 12.7 to 13 V charged and at rest,
and less under load. How far a battery's voltage drops per amp (its **sag**, in milliohms) is what
tells a good one from a tired one. A tired battery makes the robot slow at full stick, and if it
drops below about 6.75 V the controller (SystemCore, or a roboRIO 2) browns out and cuts the motors.

**Number every battery** (a big number in paint marker on the case). Then, after every swap:

1. Turn the robot on and connect. The dashboard shows a yellow alert, *Which battery is in?*,
   and this app opens the battery picker by itself.
2. Tap the number on the battery: the **Battery** drop-down on the Driver Station dashboard, or the
   big buttons here (the **Battery** chip in the top bar opens them any time).
3. Each button shows how that battery did last time: **good**, **practice** (fine for practice,
   keep it out of matches if better ones are charged) or **retire**.

**On the Driver Station laptop**, load the drive team's Elastic layout from the robot: with the
robot connected, Elastic's **File > Download From Robot** (Ctrl+D), pick **drive-team-layout**,
mode **Overwrite** (it replaces the Drive team tab and keeps your other tabs). Do it again after a
deploy that changes the layout. The robot serves it from its deploy folder on port 5800 (the
Sloth Tune library starts that); without a robot, File > Open Layout reads the same file,
`tools/slothtune/elastic/drive-team-layout.json`. One tab with the Battery drop-down, a
**Battery check** line ("Battery 7: 12.84 V at rest, FRESH") and the robot's health alerts. See
[At the cart](#at-the-cart-the-drive-teams-checklist) below.

Picking takes two seconds and is the whole job. Every wheel test and every match log you open
then measures that battery, and **How each battery is doing** in the picker shows each one over
the season. A loose Anderson connector or main-breaker bolt looks exactly like a tired battery, so
check those before retiring one. The list of numbers lives in `slothtune.json` (`"batteries"`);
**Edit the battery list** changes it.

## At the cart: the drive team's checklist

Everything the drive team does at the cart is on the one Elastic tab, and none of it needs this
laptop. The battery grades on it come from the laptop: after the batteries have been measured,
open the Battery tab, press **Send the grades to the robot**, and redeploy. Do it before an event.

1. **Pick the battery** after every swap, then read the **Battery check** line. *FRESH* is ready for
   a match: fully charged and rested (12.8 V or more at rest) and not used since (decision 340). *NOT
   FRESH* says why - *not fully charged*, *CHARGE IT*, *in a match since charged*, *used 3 min since
   charged* - and *swap for 3* names the battery to put in instead. The robot keeps each battery's use
   across power-ons, so a battery put back in uncharged after a match is NOT FRESH even if it reads
   well. *Practice only* or *RETIRE it* after that is the battery's grade from its measured sag;
   *next: 3* is the battery to put in next (graded best, then one not used since charged, then the
   one picked longest ago). "Resting
   voltage read once the robot is disabled" means it was picked while enabled: it fills in by itself
   a couple of seconds after the robot is disabled.
2. **Read Robot Health.** The colors mean one thing each:
   - **Red: broken now.** A motor off the CAN bus, a motor cut off for heat, an active controller
     fault. Fix it before queuing. A red line that newly comes on also pops up on Elastic for a few
     seconds (once per line every 30 s, so a flickering one can't cover the screen): read the list.
   - **Yellow: it happened, or watch it.** A dropout, a reboot, low voltage, a motor that got hot
     and cooled, a fault that has already cleared. Each keeps its count until the robot code
     restarts, so after a match the list says what went wrong during it. Check it in the pit.
   - **Info: tell a programmer.** Nothing the drive team can fix at the cart.

   When most motors report the same thing at once (low voltage, CAN dropouts) it shows as one line
   naming the shared cause, the battery or the CAN chain, not a line per motor.
   The robot also runs the laptop's live checks itself, every loop, so they watch a match with no
   laptop connected: a module more than 10 degrees off its angle or swinging around it, its two
   steering sensors apart, its absolute encoder not read, a wheel turning against its command, a
   module reporting a different distance from the others, one swerve motor much hotter than its
   siblings, the battery under 8 V while enabled, the gyro dropping out. Each is a yellow line with
   its count. "A wheel short of its speed" and "a stalled drive motor" are left off, since pushing
   does both all match; they are in the match log with the rest, and on the laptop's Live tab.
   Each mechanism registered for the Systems tab is watched too, against its own SPARK's setpoint:
   an arm or elevator stopped for a second more than 5% of its range off its target (never inside
   the allowed closed-loop error the code set on its SPARK), a shooter or roller that has stopped
   getting faster for two seconds more than 10% under its set speed (so a heavy flywheel's long
   spin-up never counts), a mechanism more than 3% of its range past its saved limits once homed.
   An arm's check waits until the arm has moved a fifth of its range, which is how it learns its
   SPARK's units. All of them rest while a test runs, and Troubleshoot's "An arm, elevator or
   shooter doesn't get where it's told" explains each.
   Once the Wiring tab's map is saved and deployed, each line also says where to look: a power
   fault names the motor's PDH port, a CAN fault the devices either side of it on the cable (only
   after the cable order has been checked on the robot).
3. **The heat override.** In the last seconds of a match, when losing a motor costs more than the
   motor, the driver presses **Back**: a short buzz, and Robot Health shows **Heat override ON**
   with the seconds left. Motors cut off for heat run at half power for 20 seconds; stalls still
   cut out, and a motor already past saving stays off. A **long buzz** means one of those is still
   off, and the override line names it. Each press restarts the 20 seconds.

## The drive team's joysticks

Plug a joystick into the laptop with USB, open **Joysticks**, press any button on it, and name
it (Driver, Operator, Spare 1). Then run the five steps; it takes about a minute:

1. **Hands off**: where each stick rests when nobody touches it.
2. **Circle the sticks**: whether each reaches full deflection in every direction.
3. **Flick and let go**: whether the spring brings it back to center every time.
4. **Squeeze the triggers**: 0 at rest, 1 squeezed.
5. **Press every button**: each press seen once. A worn button "bounces", and the robot sees a
   double-tap.

The report says whether the joystick is fit for a match and what deadband it needs. Peashooter's
code ignores stick values under 0.1, Black team's under 0.08; a stick that drifts past that makes
the robot creep by itself. The driving stick's deadband is round (its distance from center), so
the check judges that stick by how far from center it rests; the turning stick, by its one axis. Check every joystick at the start of an event and after one is
dropped, and save each check: **Every joystick checked** shows which ones are wearing out.
Xbox joysticks have no gyro (and the Driver Station can't read a PlayStation joystick's), so
drift here means the sticks.

To check a joystick exactly as the robot receives it, plug it into the Driver Station laptop,
connect this app to the robot, keep the robot disabled, and set **Read from** to the robot's
port 0 (driver) or 1. The robot records each step and the same checks judge it; a button that
bounces there is one the robot code will act on.

## After a match

AdvantageKit logs every match: to the USB stick in the roboRIO, or on a roboRIO 2 without a stick,
to its SD card (`/home/lvuser/logs`). A roboRIO 1 without a stick keeps no logs, so keep a FAT32
stick in it. Download them with AdvantageScope, then open **Runs, Match logs** and point it at
the folder: type it, or press **Browse…** to pick it from the laptop's folders (it starts at the
Driver Station's logs, Downloads, the desktop and any USB stick, and shows the logs in each folder). It lists brownouts, CAN dropouts, controllers that rebooted, breakers that tripped and
motors that overheated, each with the time in the match, and the place on the wiring map to check.
It also measures the battery that was picked, so a match counts toward that battery's history.

AdvantageScope layouts for both robots are in `tools/slothtune/advantagescope/`.

## On the robot

The robot code already has everything the tools need:

- `AkLogging.start(...)` first in `Robot`'s constructor (AdvantageKit logging).
- Each subsystem registers its motors with the motor guard, which enforces the current policy:
  NEO Vortex 80 A, NEO 2.0 80 A, NEO V1.1 60 A, NEO 550 20 A.
- The driver's joystick **Back** button lets motors cut off for heat run at half power for 20
  seconds, with a short buzz and a "Heat override ON" alert, for when losing a motor costs more
  than the motor. It never lifts a stall cutout; a long buzz says a motor stayed off.

## Going deeper: every SPARK's CAN traffic (optional)

The Wiring tab works from what the robot code reads. For a fault it can't pin down, URCL (from
Team 6328) logs every status frame each SPARK sends, into the same AdvantageKit log. It isn't
installed; to add it:

1. Vendor libraries, install online:
   `https://raw.githubusercontent.com/Mechanical-Advantage/URCL/main/URCL.json`
2. In `AkLogging.start`, just before `Logger.start()`:

   ```java
   Logger.registerURCL(URCL.startExternal(Map.of(5, "frontleft drive", 6, "frontleft steer")));
   ```

   The map names devices by CAN ID (the Wiring tab's map lists them); unnamed ones keep a default.

It runs in its own thread (under 0.1 ms a loop). A SPARK only sends the frames something has
asked for, so it logs what the robot code reads. Its data doesn't replay in AdvantageKit's replay
mode.

## For AI agents

`py -3.12 tools/slothtune --help` lists the command line, and `py -3.12 tools/slothtune brief`
prints the rules an agent follows (`docs/AGENT_TUNING.md`; its command reference with `brief --section commands`).

## When the tools themselves misbehave

- **"pyntcore is not installed"**: run the pip command above with `py -3.12`.
- **Can't connect**: is the laptop on the robot's network (or is the simulator running)? Is the
  team number right? The robot code must be deployed from the same Sloth Tune as the tool
  (`robot deploy`): the tools check they match. With two
  networks or a VPN, press **Check the networks**.
- **A Python change doesn't show up**: stop the app (Ctrl+C) and start it again. Browser-only
  changes just need a page reload.
