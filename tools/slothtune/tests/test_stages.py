"""Decision 89: one order for the whole app. The stage bar, the Day page, the Guide's groups and each
tool's "Next" come from stages.py, built on the session's PHASES, and nothing is left out."""

import glob
import os
import re
import unittest

from slothtune import session, setup as SP, stages

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


INDEX = read("index.html")
SECTIONS = re.findall(r'<section id="tab-([a-z]+)"', INDEX)
IDS = set(re.findall(r'id="([\w-]+)"', "".join(read(os.path.basename(p)) for p in glob.glob(os.path.join(WEB, "*.js")))))
GUIDE_STEPS = re.findall(r'^    \{ id: "([\w-]+)"', read("guide.js"), re.M)


class Rec:
    def __init__(self, states):
        self.states, self.path, self.data = states, "x.json", {"project": "Black team", "started": 0}

    def state(self, sid):
        return self.states.get(sid)


class OrderTest(unittest.TestCase):
    def test_the_stages_are_the_sessions(self):
        self.assertEqual([s["id"] for s in stages.stages()], [k for k, _ in session.PHASES])
        self.assertEqual(set(stages.TOOLS), {k for k, _ in session.PHASES})

    def test_every_screen_is_on_the_bar(self):
        opened = {go.get("tab") for _, _, go in stages.flat()} | {go["tab"] for _, go, _ in stages.UTILITIES}
        opened |= {"guide"} if any("guide" in go for _, _, go in stages.flat()) else set()
        self.assertEqual(set(SECTIONS) - {"day"}, opened - {None})

    def test_every_go_points_at_something_real(self):
        gos = [go for _, _, go in stages.flat()] + [g for g in stages.STEP_GO.values() if g]
        for go in gos:
            if "tab" in go:
                self.assertIn(go["tab"], SECTIONS, go)
            if "panel" in go:
                self.assertIn(go["panel"], IDS, go)
            if "guide" in go:
                self.assertIn(go["guide"], GUIDE_STEPS, go)

    def test_every_session_step_has_a_place(self):
        self.assertEqual(set(stages.STEP_GO), {s.id for s in session.STEPS})

    def test_the_guide_runs_in_stage_order(self):
        self.assertEqual(set(stages.GUIDE), set(GUIDE_STEPS))
        order = [k for k, _ in session.PHASES]
        seen = [order.index(stages.GUIDE[g]) for g in GUIDE_STEPS]
        self.assertEqual(seen, sorted(seen), GUIDE_STEPS)
        # Measuring the robot is bring-up work, before steering on blocks.
        self.assertLess(GUIDE_STEPS.index("geometry"), GUIDE_STEPS.index("steer-blocks"))

    def test_the_tools_checklist_order_is_the_stages(self):
        self.assertEqual(SP.CHAIN, ["config", "bringup", "motors", "wiring", "controllers", "calibrate"])
        self.assertEqual(stages.after("config")["label"], "Next stage: Bring-up (Design check)")
        self.assertEqual(stages.after("bringup")["go"], {"tab": "motors"})
        self.assertEqual(stages.after("calibrate")["go"], {"guide": "steer-blocks"})
        self.assertEqual(stages.stage_of_tool("wiring")["n"], 2)

    def test_the_bar(self):
        nav = stages.nav_html()
        self.assertEqual(INDEX.count("<!--STAGES-->"), 1)
        self.assertTrue(nav.startswith('<button data-tab="day"'))
        self.assertEqual(re.findall(r'data-stage="(\w+)"', nav), [k for k, _ in session.PHASES])
        self.assertIn('data-guide="health hand offsets directions geometry"', nav)
        self.assertLess(nav.index('data-stage="trouble"'), nav.index('class="nav-util"'))
        self.assertIn('data-go="{&quot;tab&quot;:&quot;calibrate&quot;,&quot;panel&quot;:&quot;cal-moi&quot;}"', nav)


class DayTest(unittest.TestCase):
    def test_no_session_yet(self):
        d = stages.day(None)
        self.assertIsNone(d["session"])
        self.assertEqual(d["next"]["id"], session.STEPS[0].id)
        self.assertEqual([s["id"] for s in d["stages"]], [k for k, _ in session.PHASES])

    def test_next_is_the_first_required_step_not_done(self):
        done = {s.id: "pass" for s in session.STEPS[:4]}
        done[session.STEPS[1].id] = "fail"
        d = stages.day(Rec(done))
        self.assertEqual(d["next"]["id"], session.STEPS[1].id, "a failed step is still to do")
        connect = d["stages"][0]
        self.assertEqual(connect["done"], 3)
        self.assertEqual(d["session"]["project"], "Black team")

    def test_optional_steps_never_hold_the_day_up(self):
        all_but_optional = {s.id: "pass" for s in session.STEPS if not s.optional}
        d = stages.day(Rec(all_but_optional))
        self.assertIsNone(d["next"])
        self.assertTrue(all(s["done"] == s["of"] for s in d["stages"]))

    def test_each_step_says_how_the_session_checks_it(self):
        d = stages.day(None)
        steps = {s["id"]: s for st in d["stages"] for s in st["steps"]}
        self.assertTrue(steps["battery"]["command"].endswith("session check battery"))
        person = next(s for s in session.STEPS if s.check is None)
        self.assertTrue(steps[person.id]["command"].endswith(f"session mark {person.id} pass"))


if __name__ == "__main__":
    unittest.main()
