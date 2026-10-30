# Sloth Tune

A laptop tool and a robot-side Java library for bringing up, checking, tuning and teaching an FRC swerve
robot (YAGSL, REV SPARK MAX / SPARK Flex, PathPlanner, PhotonVision). It reads the robot code's own
config files, talks to the robot over NetworkTables, runs safe tests, and explains every number with
lessons and animated drawings.

## What is here

| Path | What it is |
|---|---|
| `tools/slothtune/` | The laptop tool (Python 3.12): the browser UI in `web/`, the server and command line, and the tests |
| `common/slothtune/` | The robot-side Java library (`frc.lib.slothtune`) and its tests |
| `common/slothtune-photonvision/` | The optional PhotonVision part of the library |
| `docs/` | Tuning guide, agent brief, vision, gyro, network and 2027 migration notes |
| `tools/robot_preflight.ps1` | Checks the laptop reaches the robot and the internet at the same time |

The paths match the robot repo it came from, so files copy between the two unchanged.

## Setting up

### Where the robots are

The robots (Peashooter, Black team, Examples) and the simulator live in the team repo,
[richardson-area-wide-robotics/NTX2027Offseason](https://github.com/richardson-area-wide-robotics/NTX2027Offseason),
on its `StuartTesting` branch. A copy of Sloth Tune is synced there: its `tools/` and `common/` sit beside
the robots, and every robot builds the robot-side library from that `common/`.

- **The team's laptops** run the tool from the team repo's `StuartTesting` branch. The robots sit beside
  `tools/`, so nothing needs setting.
- **Working from this repo** (changing Sloth Tune itself): this repo has no robots, so point the tool at a
  checkout of the team repo. `setx` keeps the setting for every terminal opened after it (not the one
  you typed it in):

  ```
  setx SLOTHTUNE_ROBOT_REPO "C:\path\to\NTX2027Offseason"
  ```

  For one terminal only:

  ```
  set SLOTHTUNE_ROBOT_REPO=C:\path\to\NTX2027Offseason            (cmd)
  $env:SLOTHTUNE_ROBOT_REPO = "C:\path\to\NTX2027Offseason"       (PowerShell)
  ```

With no robots where it looks, the tool says so and how to fix it, rather than showing an empty list.

### Install (once per laptop)

1. WPILib 2026 (it brings the JDK and VS Code), and Python 3.12 from python.org.
2. The Python packages, from the repository folder (either repo):

   ```
   py -3.12 -m pip install -r tools/requirements.txt
   ```

   That is pyntcore, to talk to the robot, and robotpy-wpiutil, to read `.wpilog` files: the 2026
   versions, matching the robot code. Playwright is only for one test, which skips without it.

### Starting it

```
cd tools
py -3.12 -m slothtune gui --project Peashooter
```

(`py -3.12 tools/slothtune gui` from the repository folder does the same, and so does double-clicking
`Sloth Tune.cmd` there.) The browser opens at `http://127.0.0.1:5806/`; the window that started it
keeps it running, and closing it stops Sloth Tune. It is a local app in the browser: not an editor
extension, and not a driver dashboard. [docs/SWERVE_TUNING_GUIDE.md](docs/SWERVE_TUNING_GUIDE.md) goes on from there.

To build, simulate or deploy a robot from the team repo with this repo's robot library (no file
there changes): `py -3.12 tools/slothtune robot deploy --project "Black team"` (or `build`, `test`,
`sim --headless`).

With a live robot, run the bring-up as a session: [docs/ROBOT_DAY.md](docs/ROBOT_DAY.md) (two networks at
once, the steps in order, a record of the day).

A robot project builds the Java library from source: its `build.gradle` adds
`../common/slothtune/java` (and `../common/slothtune-photonvision/java`) as source folders.

## Tests

```
cd tools
py -3.12 -m unittest discover -s slothtune/tests
```

Without the robots (in this repo, with `SLOTHTUNE_ROBOT_REPO` not set), the tests that read real robots
skip and say why. With it set, or in the team repo, all of them run.
