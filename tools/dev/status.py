"""Where Sloth Tune's repo stands, in one call (decision 169).

    py -3.12 tools/dev/status.py           branches, CI, worktrees, leftovers, team sync, decisions, ports
    py -3.12 tools/dev/status.py --no-ci   skip GitHub (offline)

Fetches this repo and the team repo (read-only: fetch only; nothing is written there).
"""
import argparse
import json
import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devlib as D  # noqa: E402

SYNC_FILE = os.path.join(D.DEV, "team_sync.json")


def load_sync():
    with open(SYNC_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def counts(a, b):
    """(ahead, behind) of ``a`` against ``b``."""
    out = D.git("rev-list", "--left-right", "--count", f"{a}...{b}", check=False).split()
    return (int(out[0]), int(out[1])) if len(out) == 2 else (None, None)


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def worktrees():
    """[(path, branch)] from git worktree list --porcelain."""
    out, path = [], None
    for line in D.git("worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = os.path.normpath(line[9:])
        elif line.startswith("branch "):
            out.append((path, line[7:].replace("refs/heads/", "")))
        elif line == "detached":
            out.append((path, "(detached)"))
    return out


def leftovers(registered):
    """Empty or file-less st-* folders beside the repo that are not worktrees any more."""
    found = []
    for name in sorted(os.listdir(D.FRC)):
        full = os.path.normpath(os.path.join(D.FRC, name))
        if name.startswith("st-") and os.path.isdir(full) and full not in registered:
            files = sum(len(f) for _, _, f in os.walk(full))
            found.append(f"{name} ({files} files)")
    return found


def behind_text(tag, target, behind):
    """(level, text) for the newest release: ``behind`` commits of main it does not have (None: unknown)."""
    if behind is None:
        return "warn", f"Release {tag}: built from {target[:7]}, which this clone does not have (git fetch)"
    if behind == 0:
        return "ok", f"Release {tag} is main ({target[:7]})"
    return "warn", (f"Release {tag} is {behind} commit{'' if behind == 1 else 's'} behind main (built from {target[:7]}). "
                    "A release is built only when the run a push to main started passes: tools/dev/ci.py --pushed")


def release_behind():
    r = D.run(["gh", "release", "list", "-R", D.GH_REPO, "--limit", "1", "--json", "tagName"])
    try:
        tag = json.loads(r.stdout or "[]")[0]["tagName"]
        v = D.run(["gh", "release", "view", tag, "-R", D.GH_REPO, "--json", "targetCommitish"])
        target = json.loads(v.stdout)["targetCommitish"]
    except (ValueError, IndexError, KeyError):
        return "warn", f"Release: could not read the newest one ({(r.stderr or '').strip()[:80]})"
    n = D.run(["git", "rev-list", "--count", f"{target}..origin/main"])
    return behind_text(tag, target, int(n.stdout.strip()) if n.returncode == 0 and n.stdout.strip().isdigit() else None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-ci", action="store_true")
    a = ap.parse_args(argv)
    s = D.Steps()
    D.git("fetch", "-q", "origin", check=False)

    here = D.worktree_root() or D.REPO
    branch = D.git("rev-parse", "--abbrev-ref", "HEAD", cwd=here)
    dirty = len([x for x in D.git("status", "--porcelain", cwd=here).splitlines() if x.strip()])
    ahead, behind = counts("HEAD", f"origin/{branch}") if branch != "HEAD" else (None, None)
    where = f"{branch} at {D.git('rev-parse', '--short', 'HEAD', cwd=here)} in {here}"
    sync = f", {ahead} to push" if ahead else ""
    sync += f", {behind} behind origin" if behind else ""
    s.line("warn" if dirty or behind else "ok", f"Here: {where}{sync}" + (f", {dirty} changed file(s)" if dirty else ""))

    m_ahead, n_ahead = counts("origin/main", "origin/next")
    main_sha, next_sha = D.git("rev-parse", "--short", "origin/main"), D.git("rev-parse", "--short", "origin/next")
    if m_ahead == 0 and n_ahead == 0:
        s.line("ok", f"main = next = {main_sha} (decision 163 keeps them equal)")
    else:
        s.line("warn", f"main {main_sha}, next {next_sha}: next is {n_ahead} ahead, main {m_ahead} ahead "
                       "(fast-forward main once next's CI is green)")

    if not a.no_ci:
        for ref in ("main", "next"):
            r = D.run(["gh", "run", "list", "-R", D.GH_REPO, "--workflow", "ci.yml", "--branch", ref, "--limit", "1",
                       "--json", "conclusion,status,headSha,databaseId"])
            try:
                run = (json.loads(r.stdout or "[]") or [None])[0]
            except ValueError:
                run = None
            if not run:
                s.line("warn", f"CI on {ref}: no run found ({(r.stderr or '').strip()[:80]})")
                continue
            c = run.get("conclusion") or run.get("status")
            level = "ok" if c == "success" else "info" if c in ("in_progress", "queued") else "fail"
            tip = D.git("rev-parse", f"origin/{ref}")
            stale = "" if run["headSha"] == tip else f" (for {run['headSha'][:7]}, not the tip {tip[:7]})"
            s.line(level, f"CI on {ref}: {c}{stale}, run {run['databaseId']}")
        level, text = release_behind()
        s.line(level, text)

    trees = worktrees()
    names = [f"{os.path.basename(p)} [{b}]" + (" (here)" if os.path.normpath(p) == os.path.normpath(here) else "")
             for p, b in trees]
    s.line("info", f"Worktrees: " + ", ".join(names))
    left = leftovers({os.path.normpath(p) for p, _ in trees})
    if left:
        s.line("warn", "Leftover folders (not worktrees): " + ", ".join(left) + " - tools/dev/worktree.py clean")

    try:
        cfg = load_sync()
        team = os.path.join(D.FRC, cfg["team_repo"])
        D.run(["git", "-C", team, "fetch", "-q", "origin"])
        new = D.git("rev-list", "--count", f"{cfg['base']}..{cfg['branch']}", cwd=team, check=False)
        tip = D.git("rev-parse", "--short", cfg["branch"], cwd=team, check=False)
        s.line("ok" if new == "0" else "warn",
               f"Team code: {cfg['branch']} at {tip}; last synced {cfg['base'][:7]} on {cfg.get('synced', '?')}"
               + ("" if new == "0" else f"; {new} new commit(s): tools/dev/sync_team.py"))
        # Decision 543: robot code on a branch the sync doesn't follow, newer than what was synced, went unseen.
        at, more = int(D.git("log", "-1", "--format=%ct", cfg["base"], cwd=team)), []
        for row in D.git("for-each-ref", "--sort=-committerdate", "--format=%(committerdate:unix) %(refname:short)", "refs/remotes/origin", cwd=team).splitlines():
            when, ref = row.split(" ", 1)
            if int(when) > at and "/" in ref and not ref.endswith("/HEAD") and ref != cfg["branch"]:
                n = len(D.git("diff", "--name-only", cfg["base"], ref, "--", *cfg["dirs"], cwd=team).splitlines())
                if n:
                    more.append(f"{ref} ({n} files)")
        if more:
            s.line("warn", "Other team branches with newer robot code: " + ", ".join(more[:5]))
    except (OSError, KeyError, ValueError, RuntimeError) as e:
        s.line("warn", f"Team code: not checked ({e})")

    log = D.git("log", "-300", "--format=%s%n%b", "HEAD", "origin/next", cwd=here)
    s.line("info", f"Highest decision named in git: {D.highest_decision([log])} (the next new one may be higher: "
                   "check the memory note)")

    ports = [f"{name} {port}" for name, port in (("Sloth Tune", 1745), ("robot/sim NetworkTables", 5810))
             if listening(port)]
    s.line("info", "Running here: " + (", ".join(ports) if ports else "no Sloth Tune app, no simulator"))
    return s.done("")


if __name__ == "__main__":
    sys.exit(main())
