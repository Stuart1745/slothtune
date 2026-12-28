---
name: slothtune-dev
description: Change Sloth Tune itself (tools/slothtune, its web UI, docs) or this repo's copies of the robots (Black team, Peashooter, Examples, common/) - status, worktrees, edits, the gate, UI fit, simulator checks, CI, shipping to main, and syncing the team's robot code. Use for any code or doc change in Stuart1745/slothtune; for tuning a robot use swerve-tuning instead.
---

# Changing Sloth Tune

Every script in `tools/dev/` prints one line per step (`[ OK ]`/`[WARN]`/`[FAIL]`) and exits non-zero on a
failure: read its lines, not raw tool output. Run them with `py -3.12`.

1. **Start:** `tools/dev/status.py` - branch, main vs next, CI on both, worktrees, leftover folders, new
   team commits, the highest decision number in git (the memory note has the next one), what's running.
2. **Work in a worktree off next** (the main checkout `~/FRC/slothtune` stays on main):
   `tools/dev/worktree.py new NAME` (on next) or `new NAME --branch` (parallel work). Finish with
   `worktree.py done NAME`; `worktree.py clean` removes empty leftovers.
3. **Edits:** the Edit and Write tools. For many exact replacements, write a JSON spec with the Write
   tool and run `tools/dev/edit.py SPEC.json` (all or nothing, keeps CRLF). Never pass backslashes or
   `\n` through a shell heredoc: they get eaten (`tools\robot` became `toolsobot`, 11-30).
4. **Check before every commit:** `tools/dev/gate.py` - both test passes in parallel (~1 min), JS syntax,
   Java string literals ASCII (javac reads cp1252), conflict markers, secrets. `--one` for one pass.
   After any change to an auto-tuner: `tools/dev/rehearse.py --tunes` (about an hour; `--only shoulder` for one).
   After any change to the robot library or a test: `tools/dev/rehearse.py` runs every test on both robots'
   simulators (~15 min; `--only steer_step,spin`, `--robot NAME`).
   After any web change: `tools/dev/uicheck.py` (every tab, and every page inside one, at 1920x940 and 1536x740, mouse and touch,
   light and dark: no page or sideways scroll).
5. **Simulator:** `py -3.12 tools/slothtune robot sim --headless --ds --offline --project P` (run it in
   the background), then `py -3.12 tools/slothtune fakeds --check` for the sticks on both alliances, and
   `tools/dev/api.py GET /api/state --pick test.state` / `api.py POST /api/sim '{"on": true}'` against a
   running app (`--port`); the page token stays in memory. `App.runTest` awaits the whole test: start
   it unawaited to watch it run. Stop a simulator by the process on port 5810.
6. **Ship:** commit (end with the `Co-Authored-By` trailer), `git push origin HEAD:next`,
   `tools/dev/ci.py` (dispatches, waits, one line per job; a run with no jobs is a GitHub outage, a
   Studica 403 is a flake: rerun). When CI is green, fast-forward main to next and push it (decision
   163 keeps them equal), then `tools/dev/ci.py --pushed`: it waits for the run that push started and
   for the release built from it. Only that run builds the installer, and only when it passes (12-25:
   three were cancelled at the time limit unseen, and the release fell three commits behind main).
   Then `worktree.py done NAME`.
7. **Team code:** `tools/dev/sync_team.py --dry-run`, then in a worktree on next `sync_team.py`. The
   team repo (NTX2027Offseason) is only fetched and read, never edited, committed or pushed. A conflict
   is left unstaged with markers: keep our side's changes - `test_our_robot_changes` pins every one
   (decisions 128-132, 165, 174, AdvantageKit, the vision gate) - then gate, build both robots
   (`py -3.12 tools/slothtune robot build --project P`), commit.

## Rules

- Robot changes go only in this repo's copies ("only fix it on our branch"); never push them to the team.
- REV only (no CTRE content). US spelling. People hear ft/s, in, lb, deg; data and files stay SI.
- Number decisions for Stuart with a recommendation; Central time first, then UTC.
- No secret is ever written down: the page token is read into memory per call.
- No student's name in the repo (decision 265: it is public). `test_names_265` fails on any capitalized
  word never seen in lowercase that `tools/slothtune/tests/words_reviewed.txt` lacks, file names
  included; `py -3.12 -m slothtune.names` (from tools/) lists them. A name: take it out (a team sync
  too: rename our copy's auto). A product or term: add it to the list. No email address either.
- Token thrift: never open `tools/slothtune/runs/*.json` (up to 600 KB); `brief` prints the rules, and
  `brief --section commands|stopped` the rest; read only the doc section you need (docs/ is ~150 KB).

## Traps

- Windows folders ignore case: `slothtune robot` deletes a stale-case `build/classes` folder, which
  otherwise ships a jar that throws ClassNotFoundException at boot.
- `git checkout` in the main checkout is blocked: use a worktree. `git worktree remove` can leave an
  empty folder while a shell sits in it: `worktree.py clean` later.
- Black team's simulator turns its heading opposite to its measured turn rate (an inverted drive and
  offsets the sim ignores): judge turns by YAGSL's desired omega, as `fakeds --check` does.
