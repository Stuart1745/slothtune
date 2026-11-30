---
name: swerve-tuning
description: Tune, check or troubleshoot the Peashooter or Black team YAGSL swerve drive with Sloth Tune (tools/slothtune) - running tests on the robot or simulator, reading reports, changing gains, motor health, wiring faults, match logs. Use whenever a request touches swerve tuning, drive or steering gains, offsets, the motor guard, CAN or PDH faults, or a .wpilog from these robots.
---

# Swerve tuning with tools/slothtune

1. **Read the brief first, every session:** `py -3.12 tools/slothtune brief`. It prints the hard
   rules, what the robot stops by itself, units, the report loop and the order (`docs/AGENT_TUNING.md`).
   The rules are not optional. Above all: a person holds the deadman for anything that moves, you only
   say where the robot is when you were told, and nothing is written to the repository without a
   person's OK. The two reference parts load on demand: `brief --section commands` before running a
   command you have not used this session, `brief --section stopped` when a test is refused or stops.
2. Add `--json` to every command and parse the single object it prints. Act only on a report's
   `next`. **Never open a raw run file** (`tools/slothtune/runs/*.json`, up to 600 KB of samples):
   `runs --json` lists them and `analyze --json` reports on one.
3. Start offline: `lint`, then `rehearse` a strategy on the practice pod before spending battery
   and floor time.
4. At the robot, start with one command: `pwsh -File tools/robot_day.ps1 -Robot Peashooter` (or
   `"Black team"`). It switches the Driver Station's team number, checks the network and versions,
   and prints one line per check; add `-Deploy` to build and deploy, then wait for the robot.
   `docs/ROBOT_DAY.md` is the full day.
5. For people at the robot, the GUI (`py -3.12 tools/slothtune gui`) has the same tools with
   lessons; `docs/SWERVE_TUNING_GUIDE.md` is the student guide.
6. **Units.** Run data, a report's numeric fields, NetworkTables values, `--arg` keys and config
   files are SI (meters, m/s, radians, kilograms, newton-meters): keep them that way in commands
   and files. Everything you say to a person is in the team's units: ft/s (never "fps"), inches,
   pounds, foot-pounds, degrees. Gains stay in the code's units.
   `env --space/--side` and `analyze --tape-forward` take inches. The brief's **Units** part has the conversion factors.
7. **Testing a change to Sloth Tune:** `py -3.12 tools/run_tests.py` runs both test passes in about a
   minute and prints one line each; `--serial` is the slow plain command CI runs.

Other references: `docs/REV_HARDWARE.md`, `docs/VISION_LUMA_PHOTONVISION.md`, `docs/MIGRATION_2027.md`.
