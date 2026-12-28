"""Decision 512: Troubleshoot's stick questions are answered from the robot's code (its deadbands) and
from the last saved joystick checks (how far each stick rests from center)."""
import time
import types
import unittest
from pathlib import Path

from slothtune import controllers as C
from slothtune import diagnose as G
from slothtune.robotrepo import needs_robots

NOW = time.mktime(time.strptime("20261227-120000", "%Y%m%d-%H%M%S"))
BAND = "double {n} = MathUtil.applyDeadband({x}, 0.1);\n"


def code(*lines):
    return types.SimpleNamespace(java={"Robot.java": "\n".join(lines)})


def own(*getters):
    return code(*[BAND.format(n=f"v{i}", x=f"driver.get{g}()") for i, g in enumerate(getters)])


def check(label, worst, when="20261226-120000"):
    return {"when": when, "label": label, "worst_offset": worst}


class TheCode(unittest.TestCase):
    def test_every_axis_with_its_own(self):
        got = C.deadband_answer(own("LeftY", "LeftX", "RightX"))
        self.assertEqual(got, {"level": "ok", "said": "Every stick axis it reads has a deadband: 0.1, in Robot.java."})

    def test_one_without_is_named(self):
        p = code(BAND.format(n="a", x="driver.getLeftY()"), "double turn = driver.getRightX();")
        got = C.deadband_answer(p)
        self.assertEqual(got["level"], "warn")
        self.assertIn("It reads Right stick X with no deadband that Sloth Tune can find.", got["said"])

    def test_deadbands_on_variables_cover_as_many_axes(self):
        reads = "drive(() -> driver.getLeftY(), () -> driver.getLeftX(), () -> driver.getRightX());"
        three = [BAND.format(n=f"v{i}", x=x) for i, x in enumerate(("tx.getAsDouble()", "ty.getAsDouble()", "rot.getAsDouble()"))]
        self.assertEqual(C.deadband_answer(code(reads, *three))["level"], "ok")
        self.assertIsNone(C.deadband_answer(code(reads, *three[:2])), "one of the three has none, and which isn't known")

    def test_no_sticks_read_or_no_code_says_nothing(self):
        self.assertIsNone(C.deadband_answer(code("int x = 1;")))
        self.assertIsNone(C.deadband_answer(types.SimpleNamespace(java=None)))

    @needs_robots
    def test_both_robots(self):
        import os
        from slothtune import yagslcfg
        from slothtune.robotrepo import ROBOTS
        for robot in ("Peashooter", "Black team"):
            self.assertEqual(C.deadband_answer(yagslcfg.Project(os.path.join(ROBOTS, robot)))["level"], "ok", robot)


class TheChecks(unittest.TestCase):
    P = own("LeftY", "LeftX", "RightX")

    def test_the_newest_of_each_joystick(self):
        log = [check("Driver", 0.2, "20261220-120000"), check("Driver", 0.03), check("Operator", 0.05)]
        self.assertEqual(C.rest_answer(log, self.P, NOW), {"level": "ok", "said":
                         "Driver (Dec 26) rested within 0.03 of center; Operator (Dec 26) rested within 0.05 of center: inside the "
                         "code's 0.1 deadband, so it can't move the robot"})

    def test_one_past_the_deadband(self):
        got = C.rest_answer([check("Driver", 0.14), check("Operator", 0.05)], self.P, NOW)
        self.assertEqual(got, {"level": "warn", "said": "Driver (Dec 26) rested up to 0.14 from center, past the code's 0.1 deadband"})

    def test_no_deadband_in_the_code(self):
        self.assertEqual(C.rest_answer([check("Driver", 0.05)], code("driver.getLeftY();"), NOW)["level"], "warn")
        self.assertEqual(C.rest_answer([check("Driver", 0.01)], None, NOW), {"level": "ok", "said": "Driver (Dec 26) rested within 0.01 of center"})

    def test_an_old_or_broken_one_says_nothing(self):
        for log in ([], None, [check("Driver", 0.2, "20261101-120000")], [{"label": "x"}], [check("Driver", None)],
                    [check("Driver", float("nan"))], [check("Driver", 0.2, "not a time")]):
            self.assertIsNone(C.rest_answer(log, self.P, NOW))


class TheQuestions(unittest.TestCase):
    OK, BAD = {"level": "ok", "said": "fine"}, {"level": "warn", "said": "not fine"}

    def test_each_is_there_and_takes_its_own(self):
        for (sid, short), by in G.STICK_CHECKS.items():
            ev = G.add_sticks(G.evaluate(sid), code=self.OK, rest=self.BAD)
            c = next(c for c in ev["checks"] if c["short"] == short)
            self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]),
                             ("yes", "code", ["fine"]) if by == "code" else ("no", "sticks", ["not fine"]), short)
            self.assertIsNone(c.get("auto_answer"), "a person still answers")

    def test_nothing_known_changes_nothing(self):
        for sid in ("creeps_when_idle", "cuts_out"):
            self.assertEqual(G.add_sticks(G.evaluate(sid)), G.evaluate(sid))

    def test_the_page_says_whose_words_they_are_and_opens_the_tab_by_its_name(self):
        js = (Path(__file__).resolve().parents[1] / "web" / "trouble.js").read_text(encoding="utf-8")
        for part in ("The robot's code, read just now:", "The last joystick checks:", 'controllers: "Joysticks"'):
            self.assertIn(part, js)


if __name__ == "__main__":
    unittest.main()
