# Moving Sloth Tune to 2027 (WPILib 2027, SystemCore, REVLib 2027)

Written October 2026 against WPILib 2027 alpha 7; brought up to **WPILib 2027.1-1.0-beta** on December
28. The library is ported and tested on it (below). The robots stay on 2026: **YAGSL has no build for the
beta yet**, so no swerve robot can move until it does. This note is for whoever moves them then, and for
keeping new code from making it harder.

## The library on 2027: done (decisions 552 and 553)

`common/slothtune` stays the one source, for 2026. This makes the 2027 edition from it, in a real 2027
robot project, and builds it with the WPILib 2027 on this laptop:

    py -3.12 tools/dev/port2027.py --test

It takes WPILib's own rename list from the installed VS Code extension, then applies the rules in
`port2027.py`, each with how many times it must fit, then three parts written again for 2027 in
`common/slothtune-2027`. It stops, naming the file, when the 2026 side changes in a way no rule covers, and
`test_port2027.py` says so at once. On December 28 all 523 of the library's tests ran on 2027: 517 pass with
the published libraries, and the other 6 (YAGSL's) pass against YAGSL's own beta branches and are
skipped until those are published. Nothing here has run on a SystemCore.

To move a robot: import it with WPILib's importer, run the script, and copy `build/port2027/src/main/java/frc/lib`
over its library folder (or point its `srcDir` there). Then the robot code list below.

**These compile either way and mean something else**, so an import alone gets them wrong:

| On 2027 | What would go wrong | Where it is handled |
|---|---|---|
| A SPARK's status frame is never null; `.isValid()` says whether it was heard | `!= null` calls a dead controller alive, and every silence a reboot | `NOT_NULL` in `port2027.py` |
| A gamepad's buttons count from 0 in a new order, and the right stick is axes 2 and 3 | The deadman (button 6, the right bumper) becomes Start, and a driver taking over with the right stick isn't seen | `RobotSignals.Wpilib`: `slothtune.json` keeps its 2026 numbers, and `Gamepad2027Test` presses the real buttons |
| SPARKs count motor turns, with no conversion factor, and YAGSL's gains are volts per rotation | A steering kP copied over is 4,320 times too small | `YagslDrivetrainIO.Gains`: the page, saved runs and `slothtune.json` keep duty per degree and per m/s |
| (0, 0) is the middle of the field | Every typed position is half a field off | `FieldFrame` is written `center`; the robot code's own positions are still to do |

**What 2027 doesn't have**, and the library says so instead of failing: YAGSL's heading correction and
its encoder auto-sync; separate teleop and auto settings for skew compensation; a SPARK MAX's velocity
filter; the SystemCore's input current, 5 V and 6 V rails and brownout voltage.

**The laptop's side** already reads and saves YAGSL 2027's files (`yagslcfg.py`), in the same units. Until
decision 554 it saved a drive gain as volts per m/s; it is volts per turn of the wheel a second, and kI and kD are
per second. A SPARK's own gains, as the Wiring tab lists them, are in the SPARK's units: duty per turn of the
sensor its loop runs on (or per RPM), not the page's.

## How the code is already set up for it

Each thing 2027 changes sits behind a small piece where it could be kept there, but not every one
is in a single file. These are the files that change, counted from what each one imports (October
2026); the robot projects' own code is listed separately, because it is most of the work:

| What changes in 2027 | Library files that change | Robot code that changes |
|---|---|---|
| `DriverStation` splits into `MatchState` and `RobotState` | `RobotSignals.Wpilib` for every read; `reportWarning`/`reportError` calls in `SlothTune`, `AkLogging`, `FieldLayouts` and `PhotonVisionSetup` if those move | Any subsystem reading the match state |
| Commands v3 (can't be installed alongside v2) | `DriveOwnership` / `CommandsV2`, and `SlothTune.install`, which builds it; `HoldCurrent`, and `TunableSystem.subsystem` (a v2 `Subsystem`) | All of it: both `Robot.java`, every subsystem, the controller bindings, PathPlanner's `NamedCommands` |
| REVLib's 2027 API | `SparkChannel`, `YagslDrivetrainIO`, `MotorWatcher`, `SlothTune`'s `watchMotor` overloads, and `TunableSystem.sparkGains` | Every subsystem that builds a `SparkMax` or `SparkFlex` (Peashooter's Shooter, Intake and Feeder; Black team's Shooter and Intake) |
| YAGSL, the module hardware | `DrivetrainIO` / `YagslDrivetrainIO`, and `SlothTune.install`, which takes a `SwerveDrive` | Each `Drive.java`, and the JSON files (see YAGSL below) |
| Gyros: no SPI on SystemCore | `YagslDrivetrainIO` (it reads the navX and the Canandgyro directly) | `swervedrive.json`'s IMU; the navX comes off, and the Canandgyro (Boron) goes on: [GYRO_CANANDGYRO.md](GYRO_CANANDGYRO.md). ReduxLib 2027 moves it to `com.reduxrobotics.canandgyro` with a `CANPort`; YAGSL 2027 calls it `canandgyro_can` |
| Alerts | `DashboardAlerts` | None |
| WPILib's JSON library (Jackson to Avaje Jsonb) | None: `MiniJson` reads `slothtune.json` with neither | None |
| Camera libraries (PhotonLib's estimator API) | `PhotonVisionSource` and `PhotonVisionSetup` only; `VisionSource` keeps PhotonLib out of the rest | `vendordeps/photonlib.json` in each robot |
| AdvantageKit | `AkLogging` only | `extends LoggedRobot` in each `Robot` |
| pyntcore's method names (camelCase to snake_case) | `link.py`'s `_call` tries both | None |
| SystemCore's addresses (hostname `robot`, USB and Wi-Fi addresses) | `link.py`'s `candidate_hosts` already tries them | None |

`Sampler`, `SafetySupervisor`, `MotorGuard`'s logic, `VisionGate` and `VisionTrust` touch no WPILib
API at all. In the library about 14 files of 57 change (55 in `slothtune`, 2 in its PhotonVision
adapter; recounted October 30, 2026), and 33 import no WPILib or vendor API at all; in the robot
projects, nearly every file.

Three more, outside that table:

- **Vendordeps the library always needs.** `YagslDrivetrainIO` imports the navX (Studica) and
  Canandgyro (ReduxLib) libraries directly, so every robot keeps both vendordeps until it is split,
  even after the navX comes off.
- **PathPlannerLib 2027**, and the `settings.json` fields `ppcheck` reads (`robotMass`,
  `robotMOI`, `wheelCOF`, `driveCurrentLimit`, `maxDriveSpeed`, the module offsets): check them
  against the 2027 file before trusting the PathPlanner check.
- **REVLib deprecations already in the code**: Black team's `Intake.java` uses
  `SparkBase.PersistMode` and `ResetMode`, which REVLib 2026 marks for removal.

## The porting checklist

### WPILib

1. **Import each robot project** with the 2027 VS Code importer. It moves `edu.wpi.first` to
   `org.wpilib` (and subpackages) and fixes the robot construction. Java 25 is required.
2. **Constants are ALL_CAPS** (alpha 7), enum values included. `AkLogging.chooseFolder` compares
   against `RuntimeType.kRoboRIO2`; update it, and decide where SystemCore keeps logs (it has no
   roboRIO 1 / roboRIO 2 split).
3. **`DriverStation` split**: rewrite `RobotSignals.Wpilib` only. Test mode becomes Utility mode:
   the tools run tests in Teleop or Test, so check the mode names there.
4. **CAN devices take a `CANPort`** instead of an integer bus. SystemCore has several CAN buses
   (ports S0 to S4):
   - each robot's subsystems need their bus;
   - **per-bus health is already done (decision 274, December 2026).** `RobotSignals.PerBus` calls
     2027's `org.wpilib.system.RobotController.getCANStatus(CANPort)` by name, so it builds on 2026
     and reads each bus once the code runs on 2027. `SlothTune` reads every port the deployed
     `wiring.json` lists (each bus's `"port"`, from the design file's `canBuses`), publishes them on
     `Wiring/CanBuses` and logs them, and `DashboardAlerts` and the Wiring tab judge each bus on its
     own counters. The one edit left: the importer turns `RobotSignals.Wpilib.canStatus()`'s
     no-argument `getCANStatus()` into a compile error, since 2027 only has the per-port call.
     Make it return `canStatus(0)`.
5. **`Alert` moved to wpiutil** (`DashboardAlerts`).
   **Sensor ports:** bring-up's live sensor readout opens the design file's sensors with
   `DigitalInput`, `AnalogInput`, `DutyCycleEncoder` and `Encoder` (`Sensors.Wpilib`). SystemCore's
   ports are configured differently: rewrite that one class, and the port ranges the design check
   uses (`design.RIO_PORTS` covers only the roboRIO).
6. **The AprilTag library is now a vendordep**, and `AprilTagFields` became part of `Fields`
   (`PhotonVisionSetup`, which picks the welded or AndyMark layout; `FieldLayouts` and
   `PhotonVisionSource` take a layout object and don't name the enum).
   **The field's zero moved (decision 388).** From 2027's first beta, (0, 0) is the middle of the field
   and +x points at the blue wall; in 2026 it is the blue corner and +x points at red. The tool keeps
   2026's way inside and turns what it reads and writes by the project's year
   (`tools/slothtune/fieldframe.py`): layout files, pictures, practice field files, the live pose and the
   carpet correction. In the robot code: change `FieldFrame` in `AkLogging.start` to `"center"`; check
   every typed field position, `VisionGate`'s on-the-field test (it takes 0 to the field's length) and
   the PathPlanner files; and measure the carpet correction again.
7. **SmartDashboard is gone** (it used NetworkTables 3). The robots call it 10 times (December 2026
   count, not just Peashooter's two numbers); move each to the Telemetry API or to AdvantageKit's
   `Logger.recordOutput`. The tools
   already use NetworkTables 4 only. The dashboard's **Battery** drop-down (`BatteryPicker`) is
   published as raw NT4 topics in the "String Chooser" shape under `/SmartDashboard/Battery`,
   without the SmartDashboard class, so it keeps working. Elastic 2027 reads a chooser from
   `selected/tune` and `selected/value` instead of `selected` and `active` (2026); since decision
   337 (12-18) `BatteryPicker` publishes both, so Elastic 2026.1.2 and 2027.0.0-beta1 each work.
   When the team is on 2027 only, the 2026 topics can go. Elastic 2027.0.0-beta1 still loads the
   layout's "ComboBox Chooser" (now an alias of "Dropdown Chooser"); regenerate the drive team's
   layout with `tools/slothtune/elastic.py` if that changes (it writes each robot's deploy copy). With YAGSL's WPILib 2027
   release (v2026.11.24 or later, through YAMS) the swerve drive publishes the telemetry Elastic
   2027's SwerveDrive widget reads, under `/Mechanisms/<drive name>`: add that widget to the layout
   then (decision 334).
8. **`Command.schedule()` is deprecated** (Peashooter's `Robot.java` uses it for autonomous).
9. **Raw integer timestamps become nanoseconds** (`RobotController.getTime`, `getFPGATime`,
   `nt::Now`). DataLog files and NetworkTables still use microseconds, so the log tools
   (`logsummary`, `akit`, `pdhports`) are unaffected; check any new code that does arithmetic on
   raw timestamps.

### REVLib

- **Conversion factors are being dropped.** On 2026 SPARKs with YAGSL's factors, steering gains
  are duty cycle per degree and drive gains are duty cycle per (m/s). Without the factors they
  will be per motor rotation. Then the gain ranges in `LiveGains`, the advisor's suggestions and
  the saved gains in each robot's JSON all need converting, by the gear ratio and wheel size.
- The SPARK derivative term is per 1 ms controller step (REV kD = 1000 x WPILib's per-second kD);
  check it stays that way.
- MAXMotion is trapezoid-only; the S-curve option exists in the API but does nothing yet. The
  locked "second-order" Guide step assumes trapezoids.
- `SparkChannel` reads `getPeriodicStatus0()` for CAN presence and the sticky `hasReset` warning
  for reboots: check both still exist.
- From REV's 2027 alpha release notes (checked 2026-10-12, latest 2027.0.0-alpha-8):
  - alpha-2 wraps every reading in a `Signal`: call `.get()`, and `.isValid()` says whether it is
    fresh. Every `SparkChannel` and `YagslDrivetrainIO` read changes.
  - alpha-7 constructors take a `CANPort`, and `getBusId()` became `getCanPort()`.
  - alpha-7 removes the hall-sensor velocity averaging settings for a new firmware filter
    (defaults: depth 8, sample delta 20). `applyDriveVelocityFilter` and the `Drive/VelPeriodMs`,
    `Drive/VelDepth` live gains need redoing; so does `revspecs.drive_speed_sensor`.
  - The 2027 API keeps the SPARK model enum `protected` with no public getter. `SparkChannel`
    reaches it by reflection, and `MotorGuardTest` fails the build the day that method is gone,
    rather than letting model detection go quiet.
- Firmware: REV Hardware Client 2 is the only updater for 2026 and later firmware; it also
  supports SystemCore.

### YAGSL

**Not for the beta yet (December 28).** The published 2026.12.18 is built for alpha 7. GradleRIO's beta
refuses its vendor file ("still uses legacy 'wpilibYear'"), and by hand it still breaks: its simulation and its
SPARK absolute encoder settings call things the beta and REVLib's beta moved. The work is in its open pull
requests: YAMS 350 (WPILib 2027.1 beta) and 348 (REVLib 2027.0.0-beta-1). When they are published, put the
new version in `YAGSL` in `port2027.py`, run it with `--test`, and the 6 skipped tests should run and pass.

YAGSL 2026.8 and later move to a new JSON schema (built on YAMS) with renamed fields, and old files
load without an error while silently dropping what was renamed. The config lint refuses to judge
a newer YAGSL than it knows (`YAGSL_SCHEMA_MAX` in `yagslcfg.py`); update the reader and the lint
before trusting either.

### AdvantageKit and PhotonLib

- `AkLogging.pdhCurrents()` reads the PDH through AdvantageKit's `ConduitApi`. Check it survives
  and still reports every channel; the PDH port finder depends on it.
- PhotonLib 2027 drops the constructor-chosen estimator strategy and `update()`.
  `PhotonVisionSource` already uses the per-call 2026 API.

### The laptop tools

- Python 3.12 and `pyntcore`; on 2027 pyntcore the snake_case names are handled. Re-run the
  Python tests (`py -3.12 -m unittest discover -s slothtune/tests` from `tools/`) against the
  2027 package.
- The CI "tools" job pins `robotpy-wpiutil<2027`; move the pin when the 2027 packages are
  released.

#### Laptop tool: done (December 2026)

Each of these keeps 2026 exactly as it was and adds 2027 beside it, chosen by what is there: the
robot project's year (`tools/slothtune/wpiyear.py` reads `projectYear` "2027_alpha7", `wpilibYear`
or `frcYear`, and either GradleRIO id), what is installed, or which logs exist.

- **No crash on a 2027 year.** The network check (`station.py`), the installers zip
  (`installers.py`) and the version check (`versions.py`) read "2027_alpha7"; vendordeps'
  `wpilibYear`; `org.wpilib.GradleRIO` and its Gradle cache folder; WPILib's
  `C:\Users\Public\wpilib\2027_alpha7` folder; SystemCore's `linuxsystemcore` library parts.
- **The FIRST Driver Station.** The network script finds its settings file
  (`Public\Documents\FIRSTDriverStation\DriverStationSettings.json`, documented) and looks for its
  program in the usual folders (not documented: unverified); for 2027 code the checks want it,
  read its team number, skip the firewall rule it doesn't need, and note SystemCore's image tool
  (Limelight Hardware Manager). `robot_switch.ps1` sets its team number too. The installers zip
  carries its installer instead of NI's Game Tools, and links SystemCore's image tool.
- **Its logs.** `dslog.py` reads `*FIRST_DS*.wpilog` (from `Public\Documents\FIRSTDriverStation\Logs`,
  `Public\Documents\firstds` or `~/.firstds`) into the same summary as a `.dslog`: drops, battery,
  brownouts, trip time, CPU, console errors and crashes. It has no packet-loss share and no ping
  results, and the check says so. Written from its published key names, not yet tried on a real log.
- **AdvantageKit's logs.** Its 2027 beta writes `.wpilogxz` (compressed) with many keys renamed.
  `wpilog.py` opens both kinds and gives the new keys their 2026 names, so every check reads them.
  Written from its published source, not yet tried on a real log. Logs are pulled off a SystemCore as off
  a roboRIO (decision 551), not yet tried on a real one.
- **Field frame.** `AkLogging.start` writes `FieldFrame` = `corner` in each log: change it to `center`
  with the 2027 port. `fieldframe.py` does the turning.
- **Robot mode.** `standardnt.py` reads `/DriverStation/ControlWord` beside `/FMSInfo/FMSControlData`;
  robot mode 3 is `UTILITY` (2026's `TEST`).
- **Words.** Troubleshoot, the deadman check, the console watch, the e-stop banner and the Guide
  name both Driver Stations (USB tab or Gamepad tab, Setup or Settings tab, Diagnostics or
  Reporting tab, Test or Utility) and say only the project's year when the page knows it
  (`/api/state` gives `year`). Troubleshoot shows the new status pane (`img/ts/ds-status-2027.svg`)
  for a 2027 project, and a 2026/2027 switch when the year isn't known.
- **Not done here:** `web/blinks.js`'s TEST/UTILITY light rows (another change), and
  `tools/space_guard.ps1`, which needs a test on a real FIRST Driver Station (it reads keys a
  different way).

## Robot code: still to do when we port

Nothing here is started: the robots stay on 2026 until YAGSL has a build for the beta. The renames (the
importer does many of them; the rules in `tools/dev/port2027.py` show each of the others in use):

- **`DriverStation` is split**: the robot's state moves to `RobotState`, controllers to
  `getGenericHID(port)`, and `reportWarning` / `reportError` to `DriverStationErrors`.
- **`Alert`** moves to `org.wpilib.util.Alert`, with `Level.HIGH`, `MEDIUM` and `LOW` and a new id
  argument.
- **Hardware**: `ModuleType.REV`; `PowerDistribution(CANPort, ...)`; `new CAN(CANPort, ...)`;
  `RuntimeType.SYSTEMCORE`.
- **Time and the simulator**: `Timer.getMonotonicTimestamp`; `DriverStationSim.setRobotMode`.
- **Motors**: `PWMMotorController` moves to `org.wpilib.hardware.motor`, `Spark` to
  `org.wpilib.drivers.motor`.
- **Kinematics**: `SwerveModuleVelocity` and `ChassisVelocities`.
- **The robot class**: `robotInit` is removed; `MatchState.getAlliance()`, with `RED` (ALL_CAPS).
- **SmartDashboard is removed**: 10 calls in the robots (item 7 above).
- **The build**: GradleRIO `org.wpilib.GradleRIO` `2027.1-1.0-beta`, Java 25, Gradle 9.4.1,
  `wpilibYear` in `settings.gradle`; CI's `ci.yml` still sets up Java 17.

### Vendor libraries for 2027 (December 2026)

Checked December 28. "Beta" is a build for WPILib 2027.1-1.0-beta, from WPILib's own list
(vendor-json-repo, `2027.1-1`); the others are still for `2027_alpha7`, which the beta's GradleRIO refuses.

| Library | 2026 (now) | 2027 | Where | What changes |
|---|---|---|---|---|
| REVLib | 2026.0.5 | **Beta:** 2027.0.0-beta-1 | software-metadata.revrobotics.com/REVLib-2027.json | Conversion factors removed (alpha-7); `SparkMax(CANPort, ...)`; `getCanPort`; `Signal.get` / `isValid`; `getPeriodicStatus0` and `hasReset` still exist |
| YAGSL | 2026.4.1 | 2026.12.18, alpha 7 only | cdn.yassrobotics.com/yagsl_commands2.json (and yams_commands2.json) | The new JSON schema (YAGSL above) |
| PathPlannerLib | 2026.1.2 | branch only, plus PathplannerLibSystemCoreAlpha.json 2027.0.0-alpha-4.1 | 3015rangerrobotics.github.io/pathplannerlib/PathplannerLibSystemCoreAlpha.json | Commands v2 only; `settings.json` keys unchanged |
| AdvantageKit | 2026 | **Beta:** 27.0.0-beta-1 | WPILib's vendor list | `.wpilogxz` logs |
| ReduxLib | 2026.1.2 | **Beta:** 2027.0.0-beta-1 | frcsdk.reduxrobotics.com/ReduxLib_2027.json | `Canandgyro` takes a `CANPort` |
| Studica | 2026.0.0 | **Beta:** StudicaLib 2027.1.1-beta-1 | dev.studica.com/maven/release/2027/json/StudicaLib.json | No `AHRS` class (navX3 `Navx` only) |
| ThriftyLib | 2026 | 2027.0.0-alpha-6 | software.thethriftybot.com/frcvendor/ThriftyLib-2027.json | Unused in the code |
| WPILibNewCommands | 2026 | CommandsV2.json or CommandsV3.json (not both) | built in | |

`revspecs.py` still lists only the 2026 versions.

## What waits for the 2027 beta on a robot (decision 449)

Written down so nothing is forgotten. None of it goes further until a robot runs the beta.

| What | Where it stands | What it needs |
|---|---|---|
| The timeline's commands (decision 440) | `CommandLog` hooks the Commands v2 scheduler's own callbacks. Commands v3 has a different scheduler, which logs itself: the timeline reads that (`commandsv3.py`, decision 501), checked on a simulator's log | One real robot's log. Its data says what is running, not how a command ended or what kind of group it is; those still need a v3 hook in `CommandLog` |
| The Driver Station's logs | `dslog.py` reads the FIRST Driver Station's `.wpilog` from its published key names, with the CAN use, laptop, pings and alerts its first beta logs (decision 500) | One real session: check the key names and units, and that a pulled radio plug reads as the radio's ping failing |
| Field coordinates | `fieldframe.py` turns everything on reading, and the 2027 edition writes `FieldFrame` = `center` (decision 552) | Check one pose on a real field |
| Where SystemCore keeps logs | WPILib 2027 writes to `/u/logs` on a USB stick, else `/home/systemcore/logs`, and Sloth Tune pulls from both (decision 551). The 2027 edition's `AkLogging` uses those two folders and leaves REVLib's logging on (decision 552) | One pull from a real SystemCore, and whether REVLib logs there by itself |
| The robot's code (decision 550) | Copying it, the look before a deploy and Put an earlier one back follow WPILib 2027's deploy plugin (`robotcontroller.py`), checked on a made-up SystemCore | On a real one: copy the code, deploy, then put the earlier version back. Try it again after each WPILib beta: the folders and commands are the plugin's |
| The CAN listener (decision 428) | The 2027 edition listens on all five of a SystemCore's buses (decision 552), built but never heard a real one | One real robot: do the devices it hears match the design? |
| The frozen-loop report (`LoopFreeze`) | Reads Java's garbage collector counters: nothing in it is 2026-only | Check that its line still lands in the Driver Station's messages after `reportWarning` moves |
| The late-loop count (`LateLoops`, decision 489) | The same counters, and a 20 ms loop | The same check; and its 20 ms and 30 ms if the 2027 loop is not 20 ms |

## Before calling it done

- Both robots build, and all Java tests pass (`./gradlew build`).
- Every Python test passes.
- In the simulator: connect, run `steer_step` and `drive_ff`, check the Motors, Wiring and Live
  tabs, and that AdvantageKit's PDH and CAN topics appear.
- On a robot: the Guide's first five steps, and one match log through the post-match summary.
