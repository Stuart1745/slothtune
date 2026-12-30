"""Decision 700: what a mechanism's step test finds leads into the Troubleshoot walk for it.

The Systems tab's test says "overshoots 31%: less kP, or some kD", and stopped there. The gains are one cause of
a mechanism that shakes; slack, a loose encoder and two motors that fight are others, and the walk asks about
each in turn. A finding the walk covers now carries the problem, and the Systems tab shows a link to it."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose, systems
from slothtune.tests.test_told_setpoint_527 import follow

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "systems.js").read_text(encoding="utf-8").replace("\r\n", "\n")
PY = (Path(__file__).resolve().parent.parent / "systems.py").read_text(encoding="utf-8").replace("\r\n", "\n")
LINK = JS[JS.index("  const walkLink = f =>"):JS.index("  // A mechanism's test runs at half its planned speed")]


class TheFindings(unittest.TestCase):
    def test_each_points_at_a_problem_that_exists(self):
        self.assertEqual(systems.WALK_SHAKY, {"type": "troubleshoot", "symptom": "mechanism_shaky"})
        self.assertEqual(systems.WALK_OFF, {"type": "troubleshoot", "symptom": "mechanism_off"})
        for a in (systems.WALK_SHAKY, systems.WALK_OFF):
            self.assertIn(a["symptom"], diagnose.BY_ID)

    def test_which_finding_leads_where(self):
        self.assertIn('WALK_SHAKY, code="sys.overshoot"))', PY)
        self.assertIn('WALK_SHAKY, code="sys.buzz"))', PY)
        self.assertIn('WALK_OFF, code="sys.settles_off"))', PY)
        self.assertIn('WALK_OFF, code="sys.topped_out"))', PY)
        # Still moving or still short when the next move starts could be either problem: it names neither.
        self.assertIn('watch the graph.", code="sys.not_settled"))', PY)

    def test_a_report_carries_it(self):
        r = systems.step_report(follow(cap=60, kP=0.05))
        (f,) = [f for f in r["findings"] if f.get("code") == "sys.topped_out"]
        self.assertEqual(f["action"], systems.WALK_OFF)

    def test_the_walks_have_the_checks_the_findings_are_about(self):
        shaky = [c["short"] for c in diagnose.BY_ID["mechanism_shaky"]["checks"]]
        self.assertIn("Stops without swinging past", shaky)
        self.assertIn("Holds without buzzing", shaky)
        off = [c["short"] for c in diagnose.BY_ID["mechanism_off"]["checks"]]
        self.assertIn("Gains hold it there", off)
        self.assertIn("Shooter reaches its speed", off)


class ThePage(unittest.TestCase):
    def test_the_link_sits_in_the_finding_and_opens_the_problem(self):
        self.assertIn('<div class="why">${esc(f.why)}${walkLink(f)}</div>${codeLine(f)}</div>`).join("")}\n'
                      '      ${(rep.actions || []).map((a, i) =>', JS)
        self.assertIn('    $$("[data-walk]", out).forEach(b => b.onclick = () => Trouble.open(b.dataset.walk));\n', JS)

    def test_its_tip(self):
        tips = (WEB / "tips.js").read_text(encoding="utf-8")
        self.assertIn('  "sys.walk": ["Opens Troubleshoot on the problem this finding points to.", ', tips)
        self.assertIn('data-tip="sys.walk"', LINK)

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_only_a_finding_with_a_problem_gets_one(self):
        run = ("const esc = s => String(s).replace(/\"/g, '&quot;');\n" + LINK
               + "console.log(JSON.stringify([{ action: { type: 'troubleshoot', symptom: 'mechanism_shaky' } }, {},\n"
                 "  { action: { type: 'system_gains' } }].map(walkLink)));")
        out = subprocess.run(["node", "-e", run], capture_output=True, text=True, encoding="utf-8", timeout=30)
        if out.returncode:
            raise AssertionError(out.stderr)
        with_it, none, other = json.loads(out.stdout)
        self.assertIn('data-walk="mechanism_shaky"', with_it)
        self.assertIn(">Walk through it in Troubleshoot</button>", with_it)
        self.assertEqual((none, other), ("", ""))


if __name__ == "__main__":
    unittest.main()
