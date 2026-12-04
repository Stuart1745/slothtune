"""Sloth Tune's tests, one process per test file, many at once (decision 170).

    py -3.12 tools/run_tests.py            both passes: with the real robots, then as if they were missing
    py -3.12 tools/run_tests.py --one      only the pass with the real robots
    py -3.12 tools/run_tests.py test_leds test_session    just those files (both passes)
    py -3.12 tools/run_tests.py --serial   the plain unittest commands CI runs, one after the other

Each file runs exactly as ``python -m unittest discover -s slothtune/tests -p <file>`` would, so imports
and skips match CI. A file fails when its process exits non-zero; the count comes from unittest's own
"Ran N tests" line. Prints one line per pass, plus the output of any file that failed. The slowest files
start first, using the times kept from the last run (in the temp folder, not the repository).
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import subprocess
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.join(TOOLS, "slothtune", "tests")
TIMES = os.path.join(tempfile.gettempdir(), "slothtune-test-times.json")
NO_ROBOTS = os.path.join(tempfile.gettempdir(), "slothtune-no-robots")
RAN = re.compile(r"^Ran (\d+) tests? in", re.M)
SKIPPED = re.compile(r"skipped=(\d+)")


def modules(names):
    found = sorted(f[:-3] for f in os.listdir(TESTS) if f.startswith("test") and f.endswith(".py"))
    if not names:
        return found
    want = [n[:-3] if n.endswith(".py") else n for n in names]
    missing = [n for n in want if n not in found]
    if missing:
        sys.exit(f"No such test file: {', '.join(missing)}")
    return want


def load_times():
    try:
        with open(TIMES, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def run_one(mod, robots):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if not robots:
        os.makedirs(NO_ROBOTS, exist_ok=True)
        env["SLOTHTUNE_ROBOT_REPO"] = NO_ROBOTS
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "slothtune/tests", "-p", mod + ".py"],
                       cwd=TOOLS, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = p.stdout + p.stderr
    ran = RAN.findall(out)
    skipped = SKIPPED.findall(out.splitlines()[-1] if out.strip() else "")
    # unittest exits 5 when a file holds no tests at all, which is not a failure.
    ok = p.returncode == 0 or (p.returncode == 5 and ran in ([], ["0"]))
    return {"mod": mod, "robots": robots, "ok": ok, "rc": p.returncode, "tests": int(ran[-1]) if ran else 0,
            "skipped": int(skipped[-1]) if skipped else 0, "secs": time.monotonic() - t0, "out": out}


def parallel(mods, passes, workers):
    times = load_times()
    jobs = [(m, r) for r in passes for m in mods]
    jobs.sort(key=lambda j: -times.get(j[0], 60.0))
    t0 = time.monotonic()
    results = []
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(lambda j: run_one(*j), jobs):
            results.append(res)
    # A few files time real NetworkTables servers in other processes; under a full machine one can miss
    # its window. A file that failed is run once more on its own: passing alone is reported by name
    # (never hidden), failing alone is a real failure. CI runs everything serially, so it checks this too.
    flaky = []
    for i, r in enumerate(results):
        if not r["ok"]:
            again = run_one(r["mod"], r["robots"])
            if again["ok"]:
                flaky.append(f"{r['mod']} ({'real robots' if r['robots'] else 'no robots'})")
                results[i] = again
    wall = time.monotonic() - t0
    for r in results:
        if r["robots"]:
            times[r["mod"]] = round(r["secs"], 2)
    try:
        with open(TIMES, "w", encoding="utf-8") as fh:
            json.dump(times, fh, indent=0, sort_keys=True)
    except OSError:
        pass
    bad = 0
    for robots in passes:
        rs = [r for r in results if r["robots"] == robots]
        fails = [r for r in rs if not r["ok"]]
        bad += len(fails)
        label = "real robots" if robots else "no robots  "
        verdict = "OK" if not fails else f"FAILED in {len(fails)} file(s): {', '.join(r['mod'] for r in fails)}"
        print(f"{label}: {sum(r['tests'] for r in rs)} tests, {sum(r['skipped'] for r in rs)} skipped, "
              f"{len(rs)} files - {verdict}")
        for r in fails:
            print(f"\n----- {r['mod']} ({label.strip()}, exit {r['rc']}) -----")
            print(r["out"].rstrip()[-6000:])
    if flaky:
        print("Passed only when rerun alone (timing under load; a real failure fails alone too): " + ", ".join(flaky))
    slow = sorted((r for r in results if r["robots"] == passes[0]), key=lambda r: -r["secs"])[:3]
    print(f"{wall:.0f} s on {workers} workers; slowest: " + ", ".join(f"{r['mod']} {r['secs']:.0f} s" for r in slow))
    return 1 if bad else 0


def serial(passes):
    rc = 0
    for robots in passes:
        env = dict(os.environ)
        if not robots:
            os.makedirs(NO_ROBOTS, exist_ok=True)
            env["SLOTHTUNE_ROBOT_REPO"] = NO_ROBOTS
        t0 = time.monotonic()
        p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "slothtune/tests"], cwd=TOOLS, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = p.stdout + p.stderr
        ran = RAN.findall(out)
        tail = out.strip().splitlines()[-1] if out.strip() else ""
        label = "real robots" if robots else "no robots  "
        print(f"{label}: {ran[-1] if ran else 0} tests - {tail} ({time.monotonic() - t0:.0f} s, serial)")
        if p.returncode:
            print(out.rstrip()[-6000:])
            rc = 1
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="*", help="test files to run (default: all)")
    ap.add_argument("--one", action="store_true", help="only the pass with the real robots")
    ap.add_argument("--serial", action="store_true", help="the plain unittest commands, one after the other")
    ap.add_argument("-j", "--workers", type=int, default=max(2, (os.cpu_count() or 4) - 2))
    a = ap.parse_args(argv)
    # Decision 211: the suite's own pages never write to the UX log a robot session is read from.
    os.environ["SLOTHTUNE_UXLOG"] = "0"
    passes = [True] if a.one else [True, False]
    if a.serial:
        if a.files:
            sys.exit("--serial runs everything; leave out the file names.")
        return serial(passes)
    return parallel(modules(a.files), passes, a.workers)


if __name__ == "__main__":
    sys.exit(main())
