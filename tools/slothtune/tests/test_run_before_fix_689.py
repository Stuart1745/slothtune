"""Decision 689: a test run from before the fix does not answer for it.

A run made while a problem is being worked suggests the answer of the check that asked for it (decision 468).
After "I did the fix" the Test again step still said "The run just made for this found: ... Press No if you
agree", from the run before the fix. A changed gain already put such a run in doubt; a tightened bolt did
not. Now a run older than the check's fix is in doubt too: "It was made before the fix. Run it again." """

import datetime
import shutil
import subprocess
import json
import unittest
from pathlib import Path

from slothtune import diagnose, server

JS = (Path(__file__).resolve().parent.parent / "web" / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
NOW = 1_800_000_000.0
CHECK = "Rise time met on carpet"
FOUND = "Rise time 210 ms"


def ev(age_s, **run):
    out = diagnose.evaluate("pod_slow")
    i = next(n for n, k in enumerate(out["checks"]) if k["short"] == CHECK)
    out["checks"][i]["last_run"] = dict({"file": "a.json", "missed": [FOUND], "doubts": [], "age_s": age_s}, **run)
    return out, i


def after(age_s, fixed_ago, **run):
    """The check, with its last run ``age_s`` old and (unless None) its fix marked done ``fixed_ago`` seconds ago."""
    out, i = ev(age_s, **run)
    diagnose.runs_before_fix(out, {} if fixed_ago is None else {i: NOW - fixed_ago}, now=NOW)
    return diagnose.fresh_runs(out, {"a.json"})["checks"][i]


class RunBeforeFix(unittest.TestCase):
    def test_with_no_fix_the_run_speaks_as_before(self):
        c = after(300, None)
        self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"], c["last_run"]["doubts"]), ("no", "run", [FOUND], []))

    def test_a_run_made_before_the_fix_is_in_doubt_and_suggests_nothing(self):
        c = after(300, 60)
        self.assertEqual(c["last_run"]["doubts"], [diagnose.BEFORE_FIX])
        self.assertNotIn("suggest", c, "it said 'Press No if you agree' about the robot before the fix")
        self.assertNotIn("evidence", c)

    def test_a_run_made_since_the_fix_speaks(self):
        c = after(30, 60)
        self.assertEqual((c["suggest"], c["evidence"], c["last_run"]["doubts"]), ("no", [FOUND], []))
        fine = after(30, 60, missed=[])
        self.assertEqual((fine["suggest"], fine["suggest_by"]), ("yes", "run"), "and a clean one says the fix worked")

    def test_another_checks_fix_is_not_this_ones(self):
        out, i = ev(300)
        diagnose.runs_before_fix(out, {i + 1: NOW - 60}, now=NOW)
        self.assertEqual(out["checks"][i]["last_run"]["doubts"], [])

    def test_it_is_said_once_and_keeps_the_other_doubts(self):
        out, i = ev(300, doubts=["The robot's gains have changed since (kP)."])
        for _ in range(2):
            diagnose.runs_before_fix(out, {i: NOW - 60}, now=NOW)
        self.assertEqual(out["checks"][i]["last_run"]["doubts"], ["The robot's gains have changed since (kP).", diagnose.BEFORE_FIX])

    def test_a_check_with_no_run_or_a_run_with_no_age_is_left_alone(self):
        out, i = ev(None)
        out["checks"][i - 1].pop("last_run", None)
        diagnose.runs_before_fix(out, {i: NOW - 60, i - 1: NOW - 60}, now=NOW)
        self.assertEqual(out["checks"][i]["last_run"]["doubts"], [])

    def test_a_saved_run_carries_its_age(self):
        """add_runs gives the age that runs_before_fix reads."""
        out = diagnose.evaluate("pod_slow")
        i = next(n for n, k in enumerate(out["checks"]) if k["short"] == CHECK)
        test = out["checks"][i]["action"]["test"]
        when = datetime.datetime(2027, 1, 15, 8, 0, 0)
        run = {"test": test, "outcome": "DONE", "env": "FIELD", "file": "a.json", "saved": "20270115-075500", "robot": "R", "summary": "x"}
        if (out["checks"][i]["action"].get("env") or "ANY") not in ("ANY", "FIELD"):
            run["env"] = out["checks"][i]["action"]["env"]
        diagnose.add_runs(out, [run], "R", now=when)
        self.assertEqual(out["checks"][i]["last_run"]["age_s"], 300)


class Wiring(unittest.TestCase):
    def test_the_case_gives_each_checks_fix_time(self):
        entries = [{"t": 5.0, "kind": "open"}, {"t": 10.0, "kind": "answer", "check": 2, "after": True, "why": "fixed"},
                   {"t": 20.0, "kind": "answer", "check": 2, "after": True, "why": "fixed"}, {"t": 30.0, "kind": "answer", "check": 4, "a": "no"},
                   {"t": 40.0, "kind": "answer", "check": 5, "after": True, "why": "deploy"}, {"t": 50.0, "kind": "run", "file": "a.json"}]
        self.assertEqual(server._fixed_at({"entries": entries}), {2: 20.0}, "the newest fix; a No and a deploy are not fixes")
        self.assertEqual(server._fixed_at(None), {})

    def test_a_case_started_over_forgets_its_fixes(self):
        entries = [{"t": 10.0, "kind": "answer", "check": 2, "after": True, "why": "fixed"}, {"t": 20.0, "kind": "pickup", "how": "carry"}]
        self.assertEqual(server._fixed_at({"entries": entries}), {2: 10.0}, "carried on: the fix stands")
        entries += [{"t": 30.0, "kind": "pickup", "how": "start"}, {"t": 40.0, "kind": "answer", "check": 4, "after": True, "why": "fixed"}]
        self.assertEqual(server._fixed_at({"entries": entries}), {4: 40.0})

    def test_opening_the_problem_marks_them_before_a_run_may_answer(self):
        src = Path(server.__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
        a, b = src.index("        diagnose.runs_before_fix(ev, _fixed_at(c))"), src.index("        diagnose.fresh_runs(ev, {e.get(\"file\")")
        self.assertLess(a, b)
        self.assertLess(b - a, 200, "one after the other")


PAGE = ("const esc = s => String(s), whereWord = s => s;\n"
        + JS[JS.index("  function lastRunHtml(k) {"):JS.index("  // Decision 467: what the tool can change for this cause")]
        + "console.log(JSON.stringify(lastRunHtml(JSON.parse(process.argv[1]))));")


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Page(unittest.TestCase):
    def test_the_page_says_to_run_it_again(self):
        k = {"action": {"type": "run", "env": "FIELD"},
             "last_run": {"file": "a.json", "ago": "5 min ago", "env": "FIELD", "summary": "x", "missed": [FOUND], "doubts": [diagnose.BEFORE_FIX]}}
        out = subprocess.run(["node", "-e", PAGE, json.dumps(k)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('<span class="warn-t">It was made before the fix. Run it again.</span>', json.loads(out.stdout))


if __name__ == "__main__":
    unittest.main()
