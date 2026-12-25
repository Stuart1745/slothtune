"""Runs CI on a branch and waits for it, one line per job (decision 169).

    py -3.12 tools/dev/ci.py               dispatch ci.yml on the current branch, wait, print each job
    py -3.12 tools/dev/ci.py --ref main    on main
    py -3.12 tools/dev/ci.py --run 1234    only wait for (and report) a run already going
    py -3.12 tools/dev/ci.py --pushed      after main moved: wait for the run that push started, then
                                           for the release built from it

Only a run started by a push to main builds a release, and only when it passes. On 12-25 three of
them were cancelled at the time limit while the same commit had passed on next, and nobody looked:
the installer stayed three commits behind main. So the last step of a ship is ``--pushed``.

A failed job prints the end of its log. A run that ends with no jobs at all is GitHub's own outage
(seen 11-28: "workflow file issue", even on a commit that had passed): rerun it once GitHub is healthy.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devlib as D  # noqa: E402


def gh(*args, check=True, timeout=None):
    return D.run(["gh", *args, "-R", D.GH_REPO], check=check, timeout=timeout)


def find_dispatched(ref, since):
    """The workflow_dispatch run of ci.yml on ``ref`` created at or after ``since`` (UTC), or None."""
    r = gh("run", "list", "--workflow", "ci.yml", "--branch", ref, "--event", "workflow_dispatch", "--limit", "5",
           "--json", "databaseId,createdAt", check=False)
    try:
        runs = json.loads(r.stdout or "[]")
    except ValueError:
        return None
    for run in runs:
        created = dt.datetime.fromisoformat(run["createdAt"].replace("Z", "+00:00"))
        if created >= since - dt.timedelta(seconds=15):
            return run["databaseId"]
    return None


def find_pushed(sha):
    """The run of ci.yml that the push of ``sha`` to main started, or None."""
    r = gh("run", "list", "--workflow", "ci.yml", "--branch", "main", "--event", "push", "--limit", "5",
           "--json", "databaseId,headSha", check=False)
    try:
        runs = json.loads(r.stdout or "[]")
    except ValueError:
        return None
    return next((run["databaseId"] for run in runs if run.get("headSha") == sha), None)


def release_line(runs, sha, tag=""):
    """(level, text, finished) for the Release run that follows main's CI on ``sha``.

    ``runs`` is ``gh run list --workflow release.yml --json databaseId,headSha,event,status,conclusion``,
    newest first. A release that was skipped is a failure: it means CI on main did not pass.
    """
    run = next((r for r in runs if r.get("headSha") == sha and r.get("event") == "workflow_run"), None)
    if not run:
        return "info", "Release: not started yet", False
    if run.get("status") != "completed":
        return "info", f"Release: {run.get('status')}, run {run['databaseId']}", False
    c = run.get("conclusion")
    if c == "success":
        return "ok", f"Release: published{' ' + tag if tag else ''}, run {run['databaseId']}", True
    if c == "skipped":
        return "fail", "Release: skipped, because CI on main did not pass. Nothing new was published.", True
    return "fail", f"Release: {c}, run {run['databaseId']}", True


def pushed(s, minutes):
    """Waits for the run the last push to main started, then for its release. Returns the exit code."""
    D.git("fetch", "-q", "origin", "main", check=False)
    sha = D.git("rev-parse", "origin/main")
    run_id = None
    for _ in range(45):
        run_id = find_pushed(sha)
        if run_id:
            break
        time.sleep(2)
    if not run_id:
        s.line("fail", f"No run for the push of {sha[:7]} to main showed up in 90 s: "
                       "gh run list --workflow ci.yml --branch main")
        return s.done()
    print(f"       CI run {run_id} on main ({sha[:7]}): https://github.com/{D.GH_REPO}/actions/runs/{run_id}", flush=True)
    gh("run", "watch", str(run_id), "--exit-status", "--interval", "20", check=False, timeout=minutes * 60)
    view = json.loads(gh("run", "view", str(run_id), "--json", "jobs,conclusion,headSha").stdout)
    lines, ok = summarize(view)
    for level, text in lines:
        s.line(level, text)
    if not ok:
        if view.get("jobs"):
            print(D.tail(gh("run", "view", str(run_id), "--log-failed", check=False).stdout, 30))
        s.line("fail", f"No release is built from a run that did not pass. A job cancelled at its time limit "
                       f"is rerun with: gh run rerun {run_id} --failed")
        return s.done()
    deadline = time.time() + minutes * 60
    while True:
        r = gh("run", "list", "--workflow", "release.yml", "--limit", "5",
               "--json", "databaseId,headSha,event,status,conclusion", check=False)
        try:
            runs = json.loads(r.stdout or "[]")
        except ValueError:
            runs = []
        level, text, finished = release_line(runs, sha)
        if finished or time.time() > deadline:
            break
        time.sleep(20)
    if finished and level == "ok":
        t = gh("release", "list", "--limit", "1", "--json", "tagName", check=False)
        try:
            level, text, _ = release_line(runs, sha, json.loads(t.stdout or "[]")[0]["tagName"])
        except (ValueError, IndexError, KeyError):
            pass
    s.line(level if finished else "fail", text if finished else f"{text} after {minutes} minutes")
    return s.done(f"main ({sha[:7]}) passed CI and its release is out.")


def summarize(view):
    """(lines, ok): one (level, text) per job from ``gh run view --json jobs,conclusion,headSha``."""
    jobs = view.get("jobs") or []
    if not jobs:
        return [("fail", f"Run {view.get('conclusion') or 'ended'} with no jobs: GitHub's own outage pattern. "
                         "Rerun when https://www.githubstatus.com/ is green.")], False
    out = []
    for j in jobs:
        c = j.get("conclusion") or j.get("status")
        out.append(("ok" if c == "success" else "warn" if c in ("skipped", "neutral") else "fail", f"{j['name']}: {c}"))
    return out, all(level != "fail" for level, _ in out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ref", help="branch (default: the current one)")
    ap.add_argument("--run", type=int, help="a run already going: only wait for it")
    ap.add_argument("--pushed", action="store_true", help="wait for the run main's last push started, then its release")
    ap.add_argument("--timeout", type=int, default=40, help="minutes to wait")
    a = ap.parse_args(argv)
    s = D.Steps()
    if a.pushed:
        return pushed(s, a.timeout)
    ref = a.ref or D.git("rev-parse", "--abbrev-ref", "HEAD")
    run_id = a.run
    if not run_id and not a.ref:
        # 12-05: CI "passed on next (508f1ac)" while next was two commits ahead, never pushed: GitHub
        # tests what it has. The current branch must be on GitHub as it is here.
        D.git("fetch", "-q", "origin", ref, check=False)
        here, there = D.git("rev-parse", "HEAD"), D.git("rev-parse", f"origin/{ref}", check=False)
        if here != there:
            s.line("fail", f"{ref} here ({here[:7]}) isn't what GitHub has ({(there or 'nothing')[:7]}): "
                           f"git push origin {ref}, then run this again")
            return s.done()
    if not run_id:
        since = dt.datetime.now(dt.timezone.utc)
        gh("workflow", "run", "ci.yml", "--ref", ref)
        for _ in range(30):
            run_id = find_dispatched(ref, since)
            if run_id:
                break
            time.sleep(2)
        if not run_id:
            s.line("fail", f"Dispatched CI on {ref} but no run showed up in a minute: gh run list --workflow ci.yml")
            return s.done()
    sha = D.git("rev-parse", "--short", f"origin/{ref}", check=False) or "?"
    print(f"       CI run {run_id} on {ref} ({sha}): https://github.com/{D.GH_REPO}/actions/runs/{run_id}", flush=True)
    gh("run", "watch", str(run_id), "--exit-status", "--interval", "20", check=False, timeout=a.timeout * 60)
    view = json.loads(gh("run", "view", str(run_id), "--json", "jobs,conclusion,headSha").stdout)
    lines, ok = summarize(view)
    for level, text in lines:
        s.line(level, text)
    if not ok and view.get("jobs"):
        log = gh("run", "view", str(run_id), "--log-failed", check=False).stdout
        print(D.tail(log, 30))
    return s.done(f"CI passed on {ref} ({view.get('headSha', '')[:7]}).")


if __name__ == "__main__":
    sys.exit(main())
