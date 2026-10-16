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

## Robots

The tool works on robot projects (folders with `src/main/deploy/swerve`). In a robot repo it finds them
beside `tools/`. Here there are none, so point it at a checkout of a robot repo:

```
set SLOTHTUNE_ROBOT_REPO=C:\path\to\robot-repo        (PowerShell: $env:SLOTHTUNE_ROBOT_REPO = "...")
cd tools
py -3.12 -m slothtune gui --project Peashooter
```

A robot project builds the Java library from source: its `build.gradle` adds
`../common/slothtune/java` (and `../common/slothtune-photonvision/java`) as source folders.

## Tests

```
cd tools
py -3.12 -m unittest discover -s slothtune/tests
```

Without a robot repo, the tests that read real robots skip and say why. With `SLOTHTUNE_ROBOT_REPO` set,
all of them run.
