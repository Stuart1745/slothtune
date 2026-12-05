"""Runs CI on a branch and waits for it, one line per job (decision 169).

    py -3.12 tools/dev/ci.py               dispatch ci.yml on the current branch, wait, print each job
    py -3.12 tools/dev/ci.py --ref main    on main
    py -3.12 tools/dev/ci.py --run 1234    only wait for (and report) a run already going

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
    ap.add_argument("--timeout", type=int, default=40, help="minutes to wait")
    a = ap.parse_args(argv)
    s = D.Steps()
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
