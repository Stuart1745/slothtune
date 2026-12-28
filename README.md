# Sloth Tune

<p align="center"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="tools/slothtune/web/img/brand/logo-dark.png">
  <img src="tools/slothtune/web/img/brand/logo-light.png" alt="Sloth Tune: a sloth between two tuning forks" width="320">
</picture></p>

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
| `docs/` | Tuning guide, agent brief, vision, gyro, network and 2027 migration notes, and [a helper sheet for talking to judges](docs/JUDGES_SHEET.md) |
| `tools/robot_preflight.ps1` | Checks the laptop reaches the robot and the internet at the same time |
| `tools/robot_day.ps1` | One command at the robot: team number, network, versions, config, deploy, robot (one line each) |
| `tools/run_tests.py` | Both test passes in parallel, about a minute (`--serial`: the plain commands CI runs) |
| `tools/dev/` | For changing this repo: `status`, `worktree`, `edit`, `gate`, `uicheck`, `api`, `ci`, `sync_team` (see `.claude/skills/slothtune-dev`) |

The paths match the robot repo it came from, so files copy between the two unchanged.

## Setting up

### Where the robots are

The robots (Peashooter, Black team, Examples) are in this repo, beside `tools/` and `common/`, and
every one builds the robot-side library from this `common/`, so nothing needs setting. They are copies
from the team repo,
[richardson-area-wide-robotics/NTX2027Offseason](https://github.com/richardson-area-wide-robotics/NTX2027Offseason),
its `StuartTesting` branch at dd4ce99, so Sloth Tune is tested, simulated and deployed from here without
changing anything there. Black team also has its design file (`src/main/deploy/design/devices.json`),
which the team repo doesn't. A change made to a robot here is not in the team repo: taking it across is
the team's call.

- **Another checkout's robots** (the team repo's, say): point the tool at it. `setx` keeps the setting
  for every terminal opened after it (not the one you typed it in):

  ```
  setx SLOTHTUNE_ROBOT_REPO "C:\path\to\NTX2027Offseason"
  ```

  For one terminal only:

  ```
  set SLOTHTUNE_ROBOT_REPO=C:\path\to\NTX2027Offseason            (cmd)
  $env:SLOTHTUNE_ROBOT_REPO = "C:\path\to\NTX2027Offseason"       (PowerShell)
  ```

  To go back to this repo's robots, clear it (PowerShell), then open a new terminal:

  ```
  [Environment]::SetEnvironmentVariable("SLOTHTUNE_ROBOT_REPO", $null, "User")
  ```

With no robots where it looks, the tool says so and how to fix it, rather than showing an empty list.

### Taking the team's newer robot code

The team's changes since the last copy (dd4ce99), on top of any made here, from this repo's folder:

```
git fetch https://github.com/richardson-area-wide-robotics/NTX2027Offseason.git StuartTesting
git diff --binary dd4ce99 FETCH_HEAD -- "Black team" Peashooter Examples | git apply -3 --index
```

Settle any conflict it reports, run the tests, and commit it as `Robots: from the team repo <sha>`, with
the `FETCH_HEAD` sha, which is the one to diff from next time (and to put in place of dd4ce99 above).

### Install the app (most laptops)

**[Download the latest installer](https://github.com/Stuart1745/slothtune/releases/latest/download/SlothTune-setup.exe)**:
this link always gets the newest release's Windows setup.

Or from the repo's [Releases](https://github.com/Stuart1745/slothtune/releases/latest) page:
`SlothTune-<version>-setup.exe` (the same file as `SlothTune-setup.exe`), for Windows (no Mac build for now). It installs for you only (no
administrator password) in `%LOCALAPPDATA%\Programs\Sloth Tune`, with a Start-menu entry and a
desktop icon (each update puts the icon back).

No Python is needed: the app carries its own. It still needs WPILib 2026 to build and deploy robot
code (its **Installers** button gets it). The first start copies the robots (Peashooter, Black team,
Examples and `common/`) to `Documents/Sloth Tune`; that is where Save writes their gains, and an
update or an uninstall never touches it. Runs and settings are in `%LOCALAPPDATA%\SlothTune`.

Each time `main` passes CI, a numbered release is published (`.github/workflows/release.yml`). The app
checks for a newer one when it starts and the header shows **Update to v<n>**: one click downloads it,
checks it against the release's `SHA256SUMS.txt`, installs it and restarts Sloth Tune. It never updates
during a test, and never on its own. The builds are not code-signed, so the first install shows
Windows SmartScreen's "More info, Run anyway".

To build the installer on this laptop: `py -3.12 installer/build.py` (needs `pyinstaller`, `pillow` and,
for the setup `.exe`, Inno Setup 6), then `py -3.12 installer/smoke.py "dist/Sloth Tune/Sloth Tune.exe"`.

### Install from the repo (once per laptop, to change Sloth Tune)

1. WPILib 2026 (it brings the JDK and VS Code), and Python 3.12 from python.org.
2. The Python packages, from the repository folder (either repo):

   ```
   py -3.12 -m pip install -r tools/requirements.txt
   ```

   That is pyntcore, to talk to the robot, and robotpy-wpiutil, to read `.wpilog` files: the 2026
   versions, matching the robot code. Playwright is only for one test, which skips without it.

### A laptop with no internet

The app's **Installers** button (or `py -3.12 tools/slothtune installers`) makes one zip of the
season's offline installers, each straight from its publisher: NI's FRC Game Tools, WPILib, the REV
Hardware Client, Phoenix and PathPlanner, plus every vendor library the robots here use, laid out
like `C:\Users\Public\wpilib\2026` with an `Install vendor libraries.cmd` that copies them there.
Each is its newest for the robots' year, except a library rewrite under the same name (YAGSL from
2026.8), which stays at the robots' version. It is about 5 GB, saved to Downloads; the downloads are
kept in `%LOCALAPPDATA%\SlothTune\installers`, so the next zip only fetches what changed. The zip's
README says the install order. `--list` only says what it would hold.

### Starting it

```
cd tools
py -3.12 -m slothtune gui --project Peashooter
```

(`py -3.12 tools/slothtune gui` from the repository folder does the same, and so does double-clicking
`Sloth Tune.cmd` there.) The browser opens at `http://127.0.0.1:1745/`; the window that started it
keeps it running, and closing it stops Sloth Tune. It is a local app in the browser: not an editor
extension, and not a driver dashboard. [docs/SWERVE_TUNING_GUIDE.md](docs/SWERVE_TUNING_GUIDE.md) goes on from there.
For students, the app's **Help › User manual** ([tools/slothtune/web/manual.html](tools/slothtune/web/manual.html))
walks through every screen, step by step, beside a drawing of it with its parts numbered.

To deploy a robot from the page: Utilities, Robot code, **Deploy…**. To build, simulate or deploy one from a terminal, with
WPILib's JDK and this repo's robot library:
`py -3.12 tools/slothtune robot deploy --project "Black team"` (or `build`, `test`, `sim --headless`).
A robot from another checkout (`SLOTHTUNE_ROBOT_REPO`) gets this repo's library too, and no file there
changes.

With a live robot, run the bring-up as a session: [docs/ROBOT_DAY.md](docs/ROBOT_DAY.md) (two networks at
once, the steps in order, a record of the day).

When something is wrong, the app's **Troubleshoot** tab starts from what the robot is doing, asks
one question at a time with the easiest checks first, and its **Run diagnostics** suggests what
might be wrong from everything the tool can see (this does the files' part:
`py -3.12 tools/slothtune diagnose --all --project "Black team"`).

At a competition, the **Checklist** (at the left of the stage bar) is the team's A Check: a Pre-flight list
before every match and a Post-flight list after it, with what the robot can show ticking itself.

A robot project builds the Java library from source: its `build.gradle` adds
`../common/slothtune/java` (and `../common/slothtune-photonvision/java`) as source folders.

## Tests

`py -3.12 tools/run_tests.py` runs both passes below in parallel in about a minute, one line each, and
`py -3.12 tools/dev/gate.py` adds the JS, Java-literal, conflict-marker and secret checks. The plain
commands:

```
cd tools
py -3.12 -m unittest discover -s slothtune/tests
```

With the robots beside `tools/` (this repo, or the team repo), all of them run. With
`SLOTHTUNE_ROBOT_REPO` set to a folder without robots, the tests that read real robots skip and say why
(CI runs them both ways):

```
mkdir %TEMP%\no-robots
set SLOTHTUNE_ROBOT_REPO=%TEMP%\no-robots
py -3.12 -m unittest discover -s slothtune/tests
```

The robots' own Java tests build in place: `./gradlew build` in `Black team`, `Peashooter` or
`Examples` (`py -3.12 tools/slothtune robot test --project Peashooter` finds WPILib's JDK).
