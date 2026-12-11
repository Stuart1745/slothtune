"""Decision 161 (the 11-27 re-score, decision 160's IDS slice): ONE short ID for each of Day's steps,
shown the same everywhere, and Day as the one path.

* Step numbers disagreed between screens: Calibrate's rail and panels were numbered 1 to 10, the
  Guide's Bring-up said 3, 4-6, 7, 8 (places in a stage), Day said "0 of 9" beside a tool that listed
  10 jobs. Now each Day step has ONE ID, its stage's number and its place in that stage ("2.3"), made
  in stages.py and served; Day, the Guide, the tools' rails, each Next and the command line show it,
  and a tool's own job (not one of Day's steps) has no number at all.
* "Which is the path, Day or the Guide?": the Guide says it walks Day's steps with the why, Day keeps
  the record, and the Guide opens on Day's Next, the same step, even one done in a tool.
* Mark done sat one click under Next and recorded a self-reported pass at once: it now sits with the
  step's pass condition, apart from Next, and asks once (Enter confirms).
"""

import argparse
import io
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from slothtune import cli, progress, session, setup, stages
from test_setup import ctx as setup_ctx

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class Rec:
    def __init__(self, states):
        self.states, self.path, self.data = states, "x.json", {"project": "Black team", "started": 0}

    def state(self, sid):
        return self.states.get(sid)


class OneIdPerStep(unittest.TestCase):
    def test_every_step_has_one_id_its_stage_and_its_place(self):
        ids = stages.IDS
        self.assertEqual(set(ids), set(session.BY_ID), "every one of Day's steps, and only those")
        self.assertEqual(len(set(ids.values())), len(ids), "no two steps share an ID")
        for i, (k, _) in enumerate(session.PHASES):
            mine = [s.id for s in session.STEPS if s.phase == k]
            self.assertEqual([ids[s] for s in mine], [f"{i + 1}.{n + 1}" for n in range(len(mine))], k)
        self.assertEqual((ids["network"], ids["controllers"], ids["health"], ids["pdh"], ids["sticks"], ids["diagnose"]),
                         ("1.1", "2.1", "2.3", "2.10", "4.4", "6.6"))

    def test_day_serves_the_id_and_counts_only_its_required_steps(self):
        d = stages.day(None)
        for st in d["stages"]:
            for s in st["steps"]:
                self.assertEqual(s["num"], stages.IDS[s["id"]])
        bring = next(s for s in d["stages"] if s["id"] == "bringup")
        self.assertEqual((bring["of"], len(bring["steps"])), (9, 10), "nine to count, the optional tenth (2.10) listed")
        self.assertEqual(d["next"]["num"], "1.1")

    def test_the_guide_shows_days_ids_and_ranges(self):
        g = stages.guide_steps()
        self.assertEqual({k: v["num"] for k, v in g.items() if v["num"]},
                         {"connect": "1.1–1.6", "health": "2.3", "hand": "2.4–2.6", "offsets": "2.7", "directions": "2.8",
                          "steer-blocks": "3.1", "steer-floor": "3.2", "slip": "3.3", "ff": "3.4", "drive": "3.5",
                          "spin": "4.1", "straight": "4.2", "sticks": "4.4", "heading": "4.5"})
        # The Guide's own steps are not Day's: no number.
        self.assertEqual([k for k, v in g.items() if not v["num"]], ["geometry", "profile", "commit"])
        self.assertEqual([c["num"] for c in g["hand"]["covers"]], ["2.4", "2.5", "2.6"])

    def test_labels_name_a_step_by_its_id(self):
        self.assertEqual(stages.labeled("offsets"), "2.7 Wheel offsets")
        self.assertEqual(stages.id_range(["hand-wheels", "hand-steer", "hand-gyro"]), "2.4–2.6")


class DaysNextIsTheGuidesStep(unittest.TestCase):
    """Whatever the record says, Day's Next names the Guide step it is walked in, or none (done in a
    tool, and the Guide shows that step itself): the two never point at different steps."""

    def test_for_every_record_from_nothing_to_everything(self):
        g = stages.guide_steps()
        required = [s for s in session.STEPS if not s.optional]
        for i in range(len(required)):
            n = stages.day(Rec({s.id: "pass" for s in required[:i]}))["next"]
            self.assertEqual(n["id"], required[i].id)
            if n["guide"] is None:
                self.assertTrue(n["tool"], f"{n['id']}: done in a tool, the Guide names it")
                self.assertNotIn("guide", stages.STEP_GO.get(n["id"]) or {})
            else:
                self.assertIn(n["guide"], g)
                walks = [c["id"] for c in g[n["guide"]]["covers"]] or [s.id for s in session.STEPS if s.phase == "connect"]
                self.assertIn(n["id"], walks, f"the Guide's {n['guide']} walks Day's {n['id']}")

    def test_the_first_steps_of_bring_up_are_done_in_tools(self):
        n = stages.day(Rec({s.id: "pass" for s in session.STEPS[:6]}))["next"]
        self.assertEqual((n["num"], n["guide"], n["tool"]), ("2.1", None, "Motors"))
        n = stages.day(Rec({s.id: "pass" for s in session.STEPS[:8]}))["next"]
        self.assertEqual((n["num"], n["guide"]), ("2.3", "health"))

    def test_the_guide_opens_on_days_next(self):
        g = read("guide.js")
        self.assertIn("dayNext = d.next || null;", g)
        self.assertIn("active = nextRow() || (list.find(todo) || list[list.length - 1]).id;", g)
        # The old rule (the open stage's first step not done) could disagree with Day's Next.
        self.assertNotIn("mine.includes(s.id) && todo(s)", g)
        # A step done in a tool is shown in its place, with the way to that tool (decision 293).
        self.assertIn('Open ${esc(d.tool || "it")} →', g)
        self.assertIn("HowTo.go(d.go)", g)
        # And the bar opens its stage.
        self.assertIn("Guide.activeStage()", read("app.js"))

    def test_the_checklist_says_it_is_every_step(self):
        # Decision 293: Day and the Guide are one page.
        g = read("guide.js")
        self.assertIn('<h2 data-tip="guide.rail">Checklist</h2>', g)
        self.assertIn("Every step, stage by stage. Pick one for what to do and why. A step done anywhere is ticked here.", g)
        self.assertNotIn("Day's steps", g)
        self.assertNotIn("The path to a tight swerve", g)


class EveryPageShowsTheServedId(unittest.TestCase):
    def test_today(self):
        g = read("guide.js")
        self.assertIn("Next: ${esc(n.num)} ${esc(n.title)} →", g)
        self.assertIn("text: `Step ${s.day.num} of ${s.day.stage_short}`", g)
        self.assertFalse('<span class="sid">${s.n}' in g, "a step's place in its stage is not its ID")

    def test_guide(self):
        g = read("guide.js")
        self.assertIn('<span class="sid">${esc(d.num)}</span>', g)
        self.assertIn("g.num", g)
        # Never worked out in the page: no range built from places.
        self.assertNotIn("${ns[0]}–", g)
        self.assertNotIn("c => c.n)", g)
        self.assertIn("Next: ${nextDay.num ? `${esc(nextDay.num)} ` : \"\"}${esc(next.title)} →", g)

    def test_tool_rails_and_their_next(self):
        h = read("howto.js")
        self.assertIn('${j.num ? `<span class="sid">${esc(j.num)}</span> ` : ""}${esc(j.title)}', h)
        self.assertIn("Next: ${named(p.next)} →", h)
        css = read("style.css")
        self.assertRegex(css, r"\.sid \{[^}]*font-variant-numeric: tabular-nums")


class ToolJobsThatAreNotDaysStepsHaveNoNumber(unittest.TestCase):
    def ctx(self):
        return setup_ctx()

    def test_no_job_or_panel_is_numbered_like_a_step(self):
        for tab, fn in setup.TOOLS.items():
            plan = setup.with_order(tab, self.ctx())
            for j in plan["jobs"]:
                self.assertNotRegex(j["title"], r"^\d", f"{tab}: {j['title']}")
                sid = setup.RAIL_STEPS.get((tab, j["id"])) or (j["id"] if j.get("session") else None)
                self.assertEqual(j.get("num"), stages.IDS[sid] if sid else None, f"{tab}/{j['id']}")
        self.assertNotRegex(read("calibrate.js"), r'<h2 data-tip="cal\.[\w-]+">\d')

    def test_the_ids_on_the_rails(self):
        conf = setup.with_order("config", self.ctx())
        self.assertEqual([j["num"] for j in conf["jobs"] if j.get("session")], ["1.1", "1.2", "1.3", "1.4", "1.5", "1.6"])
        bring = setup.with_order("bringup", self.ctx())
        self.assertEqual([j.get("num") for j in bring["jobs"] if j.get("num")], ["2.1"], "Design check: one of its jobs is Day's")
        self.assertEqual(next(j for j in setup.with_order("wiring", self.ctx())["jobs"] if j["id"] == "pdh")["num"], "2.10")

    def test_a_blocked_job_names_its_step_by_id(self):
        cal = setup.calibrate({"prog": {}, "runs": []})
        labels = {j["id"]: j["unblock"]["label"] for j in cal["jobs"] if j.get("unblock")}
        self.assertEqual(labels["wheels"], "2.7 Wheel offsets")
        self.assertEqual(labels["spin"], "4.1 Spin check")
        self.assertNotIn("Guide step", " ".join(labels.values()))


class TheCommandLineSaysItToo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for p in (mock.patch.object(progress, "PATH", os.path.join(self.tmp.name, "guide_progress.json")),
                  mock.patch.object(session, "SESSIONS", self.tmp.name)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def run_cli(self, action, *what):
        args = argparse.Namespace(action=action, what=list(what), project=None, sim=False, who=None, note=None,
                                  blocks=False, maneuver=None, out=None, host=None, team=None)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = session.cmd_session(args, cli.Out(False))
        return code, buf.getvalue()

    def test_plan_next_and_mark_by_id(self):
        session.Record.new("Black team", {"sim": False}, "Stuart", folder=self.tmp.name)
        code, text = self.run_cli("plan")
        self.assertEqual(code, 0)
        self.assertRegex(text, r"\] 2\.3\s+health\s+Sensor health")
        self.assertRegex(text, r"\] 2\.10\s+pdh\s+PDH channels  \(optional\)")
        code, text = self.run_cli("next")
        self.assertIn("1.1 network: Two networks at once", text)
        code, text = self.run_cli("show", "2.4")
        self.assertIn("2.4 hand-wheels: Hand check: wheels", text)
        code, text = self.run_cli("mark", "4.4", "pass")
        self.assertEqual(code, 0)
        self.assertIn("4.4 sticks: pass", text)
        self.assertEqual(session.Record.current(folder=self.tmp.name).state("sticks"), "pass")
        self.assertIn("| 4.4 Drive it with the sticks | pass |", session.report_markdown(session.Record.current(folder=self.tmp.name)))

    def test_a_step_by_name_or_id(self):
        self.assertIs(session.find_step("2.3"), session.BY_ID["health"])
        self.assertIs(session.find_step("health"), session.BY_ID["health"])
        self.assertIsNone(session.find_step("2.99"))
        self.assertEqual(session.BY_ID["pdh"].card()["num"], "2.10")


class MarkDoneAsksOnceAwayFromNext(unittest.TestCase):
    def test_not_under_next(self):
        g = read("guide.js")
        today = g[g.index("  function today() {"):g.index("  // A person's mark is their own word")]
        self.assertNotIn("data-cl-mark", today, "Mark done is not one click under Next")
        how = g[g.index("  function dayBody(d) {"):g.index("  function dayMount(box, d) {")]
        self.assertLess(how.index("<b>It passes when:</b>"), how.index('${markB}'),
                        "it sits under the step's pass condition")

    def test_it_asks_once_with_the_id_and_the_pass_condition(self):
        d = read("guide.js")
        ask = d[d.index("  function confirmMark(s) {"):d.index("  // A mark into the robot's one record")]
        self.assertIn("App.modal(`<h2>Mark ${esc(s.num)} ${esc(s.title)} done?</h2>", ask)
        self.assertIn("You checked it yourself.", ask)
        self.assertIn("<b>It passes when:</b> ${esc(s.passes)}", ask)
        self.assertIn('id="m-mark" data-tip="day.mark-yes" autofocus>', ask, "focused: Enter confirms")
        self.assertIn('markStep(s.id, "pass")', ask)
        # Every Mark done asks; Undo does not.
        self.assertIn('m.dataset.clMark ? confirmMark(d) : markStep(d.id, "")', d)
        self.assertEqual(len(re.findall(r">Mark done…</button>", d)), 1)


if __name__ == "__main__":
    unittest.main()
