"""Decision 622: the first day back, read from docs/ROBOT_DAY.md, with what each check said."""

import os
import re
import tempfile
import unittest

from slothtune import firstday as F

DOC = """# Robot day
## The first day back
Some words.
### Only an hour?
Do these.
1. The first robot: read the
   lights (A).
2. Deploy.
### A. The first robot
Words before the table (decision 507).
| ✓ | Do | What should come of it |
|---|---|---|
| ☐ | Press **Save** in `x.json`. | It is saved (491, 492). |
| ☐ | Read [the page](x.md). | It opens. |

Why: words after it.
### B. Both
| ✓ | Do | What should come of it |
|---|---|---|
| ☐ | Drive (464 to 472). | It drives (about 50% of it). |
## Before you go
| ☐ | Not this one. | No. |
"""


class Plan(unittest.TestCase):
    def test_reads_the_tables_without_decision_numbers(self):
        p = F.plan(DOC)
        self.assertEqual(p["hour"], ["The first robot: read the lights (A).", "Deploy."])
        self.assertEqual([(g["key"], g["title"], g["intro"], len(g["rows"])) for g in p["groups"]],
                         [("A", "The first robot", "Words before the table.", 2), ("B", "Both", "", 1)])
        a, b = p["groups"][0]["rows"]
        self.assertEqual((a["do"], a["expect"]), ("Press **Save** in `x.json`.", "It is saved."))
        self.assertEqual(b["do"], "Read the page.")
        self.assertEqual(p["groups"][1]["rows"][0]["expect"], "It drives (about 50% of it).")

    def test_every_box_in_the_real_plan_is_a_check_with_its_own_id(self):
        with open(F.PLAN, encoding="utf-8") as fh:
            text = fh.read()
        rows = [r for g in F.plan()["groups"] for r in g["rows"]]
        self.assertEqual(len(rows), text.count("| ☐ |"), "a cell with a | in it, or a table outside the section")
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        self.assertGreaterEqual(len(F.plan()["hour"]), 4)
        for r in rows:
            self.assertTrue(r["do"] and r["expect"])
            self.assertIsNone(re.search(r"\(\d{3}\)|decision \d{3}\)", r["do"] + r["expect"]), r)


class Answers(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "found.jsonl")
        self.rows = [r for g in F.plan()["groups"] for r in g["rows"]]

    def test_each_robot_has_its_own_and_the_newest_counts(self):
        a = self.rows[0]["id"]
        self.assertEqual(F.add(a, "One", "other", "it  said\nno", self.path, 1e9), "")
        self.assertEqual(F.add(a, "One", "ok", "", self.path, 1e9 + 5), "")
        self.assertEqual(F.add(a, "Two", "other", "it  said\nno", self.path, 1e9 + 6), "")
        r = F.view("One", self.path, 1e9 + 9)["groups"][0]
        self.assertEqual((r["done"], r["odd"], r["rows"][0]["mine"]["result"]), (1, 1, "ok"))
        self.assertEqual([(o["robot"], o["note"]) for o in r["rows"][0]["others"]], [("Two", "it said no")])

    def test_taken_back_is_not_done(self):
        a = self.rows[0]["id"]
        F.add(a, "One", "skip", "no time", self.path, 1e9)
        v = F.view("One", self.path, 1e9 + 1)
        self.assertEqual((v["done"], v["groups"][0]["rows"][0]["mine"]["note"]), (0, "no time"), "said, but not done")
        F.add(a, "One", None, "", self.path, 1e9 + 1)
        self.assertIsNone(F.view("One", self.path, 1e9 + 2)["groups"][0]["rows"][0]["mine"])

    def test_what_is_refused(self):
        self.assertIn("isn't in the plan", F.add("nope", "One", "ok", "", self.path))
        self.assertIn("Pick As it should", F.add(self.rows[0]["id"], "One", "great", "", self.path))
        self.assertIn("robot project", F.add(self.rows[0]["id"], None, "ok", "", self.path))
        self.assertFalse(os.path.exists(self.path))

    def test_the_report_puts_what_went_differently_first(self):
        F.add(self.rows[0]["id"], "One", "ok", "", self.path, 1e9)
        F.add(self.rows[1]["id"], "One", "other", "all five dark", self.path, 1e9)
        F.add(self.rows[2]["id"], "One", "other", "", self.path, 1e9)
        t = F.report(self.path, 1e9 + 1)
        self.assertTrue(t.startswith(f"The first day back: 3 of {len(self.rows)} checks done."))
        self.assertLess(t.index("Something else happened (2)"), t.index("Not done yet"))
        self.assertLess(t.index("Not done yet"), t.index("As it should (1)"))
        self.assertIn("Said: all five dark", t)
        self.assertIn("(nothing written down)", t)
        self.assertNotIn("**", t)


if __name__ == "__main__":
    unittest.main()
