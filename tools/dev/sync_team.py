"""Brings the team's newest robot code into our copies, keeping every change only we have (decision 169).

    py -3.12 tools/dev/sync_team.py --dry-run    what would change, nothing written
    py -3.12 tools/dev/sync_team.py              merge into this worktree's files and stage them

A 3-way merge per file: base = the team commit we last synced (tools/dev/team_sync.json), ours = this
worktree, theirs = the team's branch (origin/Daily). Only theirs changed: take theirs. Only we changed: keep
ours. Both: git merge-file, and a conflict keeps its markers and is listed. Files are staged by blob, so a
case-only rename (Subsystems -> subsystems) lands with the exact new spelling on this case-blind disk.

The team repo is only fetched and read (never checked out, committed or pushed). Run it in a worktree on
`next` (tools/dev/worktree.py new sync), never on main. After a clean merge it runs the tests that pin our
changes (test_our_robot_changes) and records the new base in team_sync.json; review, gate, commit yourself.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devlib as D  # noqa: E402

SYNC_FILE = os.path.join(D.DEV, "team_sync.json")


def git_bytes(repo, *args, data=None):
    return subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True, check=True).stdout


def listing(repo, rev, dirs):
    out = git_bytes(repo, "ls-tree", "-r", "-z", "--name-only", rev, "--", *dirs)
    return {p for p in out.decode("utf-8").split("\0") if p}


def decide(base, ours, theirs):
    """What a 3-way sync does with one file, from its three versions (bytes or None when missing):
    'same' (nothing to do), 'theirs' (take theirs), 'ours' (keep ours), 'merge' (both changed), or
    'conflict' (added or deleted on one side while the other changed it)."""
    if ours == theirs:
        return "same"
    if ours == base:
        return "theirs"
    if theirs == base:
        return "ours"
    if ours is None or theirs is None or base is None:
        return "conflict"
    return "merge"


def merge3(ours, base, theirs, labels):
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for name, data in (("o", ours), ("b", base), ("t", theirs)):
            p = os.path.join(d, name)
            with open(p, "wb") as fh:
                fh.write(data)
            paths.append(p)
        r = subprocess.run(["git", "merge-file", "-p", "-L", labels[0], "-L", labels[1], "-L", labels[2], *paths],
                           capture_output=True)
        return r.stdout, r.returncode


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--theirs", help="the team commit or branch to bring in (default: team_sync.json's branch)")
    ap.add_argument("--force", action="store_true", help="also a branch that doesn't come after the last sync")
    ap.add_argument("--base", help="the team commit our copies were last synced from (default: team_sync.json's)")
    a = ap.parse_args(argv)
    s = D.Steps()
    ours_repo = D.worktree_root() or D.REPO
    # The worktree being synced keeps its own record; one from before tools/dev existed uses this script's.
    sync_file = os.path.join(ours_repo, "tools", "dev", "team_sync.json")
    if not os.path.exists(sync_file):
        sync_file = SYNC_FILE
    with open(sync_file, encoding="utf-8") as fh:
        cfg = json.load(fh)
    team = os.path.join(D.FRC, cfg["team_repo"])
    branch = D.git("rev-parse", "--abbrev-ref", "HEAD", cwd=ours_repo)
    if branch == "main" and not a.dry_run:
        s.line("fail", "This is main: sync in a worktree on next (tools/dev/worktree.py new sync).")
        return s.done()
    if D.git("status", "--porcelain", "--", *cfg["dirs"], cwd=ours_repo) and not a.dry_run:
        s.line("fail", "The robots' folders have uncommitted changes here: commit them first.")
        return s.done()

    D.run(["git", "-C", team, "fetch", "-q", "origin"])          # read-only: nothing in the team repo changes
    base_rev = a.base or cfg["base"]
    theirs_rev = D.git("rev-parse", a.theirs or cfg["branch"], cwd=team)
    if theirs_rev == D.git("rev-parse", base_rev, cwd=team):
        s.line("ok", f"Nothing new: {cfg['branch']} is still {theirs_rev[:7]}, synced {cfg.get('synced', '?')}.")
        return s.done()
    if D.run(["git", "merge-base", "--is-ancestor", base_rev, theirs_rev], cwd=team).returncode and not a.force:
        s.line("fail", f"{a.theirs or cfg['branch']} ({theirs_rev[:7]}) doesn't come after the last sync "
                       f"({base_rev[:7]}): taking its files could put older ones back. Add --force to see it anyway.")
        return s.done()
    new = D.git("log", "--oneline", f"{base_rev}..{theirs_rev}", cwd=team).splitlines()
    s.line("info", f"Team: {len(new)} new commit(s) {base_rev[:7]}..{theirs_rev[:7]}: " + " | ".join(new[:5])
           + (" | ..." if len(new) > 5 else ""))

    dirs = cfg["dirs"]
    base, theirs, ours = listing(team, base_rev, dirs), listing(team, theirs_rev, dirs), listing(ours_repo, "HEAD", dirs)
    counts, conflicts = {}, []
    labels = ("ours (Sloth Tune)", f"base {base_rev[:7]}", f"team {theirs_rev[:7]}")
    for path in sorted(base | theirs | ours, key=str.lower):
        b = git_bytes(team, "show", f"{base_rev}:{path}") if path in base else None
        t = git_bytes(team, "show", f"{theirs_rev}:{path}") if path in theirs else None
        o = git_bytes(ours_repo, "show", f"HEAD:{path}") if path in ours else None
        how = decide(b, o, t)
        if how in ("same", "ours"):
            counts[how] = counts.get(how, 0) + 1
            continue
        result = t
        if how == "merge":
            result, rc = merge3(o, b, t, labels)
            if rc:
                how = "conflict"
        if how == "conflict":
            conflicts.append(path)
            if result is None or (o is None or t is None):
                print(f"       conflict (added or deleted on one side): {path}")
                counts[how] = counts.get(how, 0) + 1
                continue
        counts[how] = counts.get(how, 0) + 1
        print(f"       {how:8s} {path}")
        if a.dry_run:
            continue
        full = os.path.join(ours_repo, path)
        if result is None:
            D.run(["git", "rm", "-q", "--cached", "--", path], cwd=ours_repo)
            if os.path.exists(full) and path not in theirs:
                os.remove(full)
            continue
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(result)
        if how == "conflict":
            continue  # written with its markers, NOT staged: resolve it, then git add it
        sha = git_bytes(ours_repo, "hash-object", "-w", "--stdin", data=result).decode().strip()
        mode = "100755" if path.endswith("gradlew") else "100644"
        D.git("update-index", "--add", "--cacheinfo", f"{mode},{sha},{path}", cwd=ours_repo)

    summary = ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
    s.line("fail" if conflicts else "ok", f"{'Would change' if a.dry_run else 'Merged'}: {summary or 'nothing'}"
           + (f"; CONFLICTS in {len(conflicts)}: " + ", ".join(conflicts[:6]) if conflicts else ""))
    if a.dry_run:
        return s.done("Dry run: nothing written.")
    if conflicts:
        s.line("info", "The conflicted files are written with <<<<<<< markers and left unstaged: resolve each so our "
                       "changes stay (test_our_robot_changes lists them), git add it, then run tools/dev/gate.py. "
                       f"team_sync.json is not moved; set its base to {theirs_rev[:7]} when you commit.")
        return s.done("")

    r = D.run([D.py(), os.path.join(ours_repo, "tools", "run_tests.py"), "--one", "test_our_robot_changes",
               "test_robot_repo"], cwd=os.path.join(ours_repo, "tools"))
    s.line("ok" if r.returncode == 0 else "fail",
           "Our changes survive (test_our_robot_changes)" if r.returncode == 0
           else "A change only we had was lost:\n" + D.tail(r.stdout, 25))
    cfg.update(base=theirs_rev, synced=dt.date.today().isoformat())
    with open(sync_file, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(cfg, fh, indent=2)
        fh.write("\n")
    s.line("info", f"team_sync.json: base is now {theirs_rev[:7]}. Next: gate.py, build both robots, commit.")
    return s.done("")


if __name__ == "__main__":
    sys.exit(main())
