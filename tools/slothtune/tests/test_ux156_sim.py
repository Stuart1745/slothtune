"""Decision 156 re-score, slice SIM (decision 158): in the simulator every progress view says the same
thing the same way ("Practice: doesn't count", counts from the robot's record, live state said as live
state); Tune opens on the latest run and offers a simulator's gain change as practice; one word for a
run's pass criteria ("goals"); named cross-references that go there; plain labels on Systems; the
room on Day and Troubleshoot used for their own content; and each rail's Next the first job not done."""

import os
import re
import tempfile
import unittest
from unittest import mock

from slothtune import advisor, plant, progress, rehearse, server, session, setup as SP

from test_setup import ctx, jobs

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(HERE, "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def src(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return fh.read()


class OnePracticePhrase(unittest.TestCase):
    """Day said "In the simulator: practice", the Guide "Simulator: practice only", the rails
    "Practice: results won't count": three phrasings of one fact."""

    def test_one_component_says_it(self):
        app = read("app.js")
        self.assertIn('const PRACTICE_WORDS = "Practice: doesn\'t count";', app)
        self.assertIn('practice() { return this.connected() && (this.env() === "SIM" || this.state.target === "sim"); }', app)
        self.assertIn('practiceTag() { return `<span class="chip info practice-tag" data-tip="practice.tag">${PRACTICE_WORDS}</span>`; }', app)
        for page in ("guide.js", "howto.js"):
            self.assertIn("App.practiceTag()", read(page), f"{page} says it with the shared chip")
        # The rails and the Guide ask the one question, never their own copy of it.
        self.assertIn("const practice = App.practice();", read("howto.js"))
        self.assertIn("const sim = () => App.practice();", read("guide.js"))

    def test_the_old_phrasings_are_gone(self):
        web = "".join(read(f) for f in os.listdir(WEB) if f.endswith(".js"))
        for old in ("results won't count", "practice only. Results show", "In the simulator: practice",
                    "nothing counts for the robot", 'connected: "Connected now"'):
            self.assertNotIn(old, web)

    def test_counts_are_labeled_the_robots_record(self):
        self.assertIn('recordWord: "The robot\'s record"', read("app.js"))
        self.assertIn("${esc(App.recordWord)}: ${stageCount}", read("howto.js"))
        self.assertIn("App.recordWord.toLowerCase()", read("guide.js"))

    def test_the_checklist_marks_nothing_in_the_simulator(self):
        g = read("guide.js")
        # Decision 161: a step's Mark done sits in its how-to; none in the simulator (decision 293: one page).
        self.assertIn('const markB = practice() ? "" : mine', g)
        self.assertIn("const practice = () => !!(dayData && dayData.practice) || App.practice();", g)

    def test_the_command_line_says_it_too(self):
        s = src("session.py")
        self.assertEqual(s.count("Practice: doesn't count."), 2)


class DayShowsTheRobotsRecordInTheSimulator(unittest.TestCase):
    """A simulator session's own checks showed on Day as done: sim-earned "done" (decision 158)."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = mock.patch.object(progress, "PATH", os.path.join(self.dir.name, "data", "guide_progress.json"))
        p.start()
        self.addCleanup(p.stop)

    def test_a_simulator_sessions_checks_never_show_as_done(self):
        rec = session.Record.new("Black team", {"sim": True}, "pw", folder=os.path.join(self.dir.name, "s"), clock=lambda: 1.0)
        rec.verdict("mark", "directions", "pass")
        progress.set_step("Black team", "network", "pass", "day")
        with mock.patch.object(server.S, "project", mock.Mock(name="p")) as proj:
            proj.name = "Black team"
            st = server._day_states(rec)
        self.assertNotIn("directions", st, "the simulator's own mark is not the robot's")
        self.assertEqual(st["network"]["verdict"], "pass", "the robot's record shows")

    def test_day_says_whether_it_is_practice(self):
        self.assertIn('d["practice"] = _in_sim()', src("server.py"))


class LiveStateIsNotAStepDone(unittest.TestCase):
    def test_connected_is_now_and_the_simulators_controllers_are_practice(self):
        st = jobs(SP.motors(ctx(connected=True, env="SIM")))
        self.assertEqual((st["connect"], st["live"]), ("now", "practice"), "nothing the simulator shows is done")
        st = jobs(SP.motors(ctx(connected=True, env="FIELD")))
        self.assertEqual((st["connect"], st["live"]), ("now", "done"), "a real robot heard is done; connected is live")

    def test_the_robots_record_still_ticks_it(self):
        prog = {"steps": {"controllers": {"verdict": "pass", "t": 5.0, "by": "check"}}}
        p = SP.with_steps("motors", SP.motors(ctx(connected=True, env="SIM", prog=prog)), prog)
        self.assertEqual(jobs(p)["live"], "done", "a check in a real session is the robot's record")

    def test_the_rail_words_them(self):
        h = read("howto.js")
        self.assertIn('now: "connected now", practice: "seen in practice"', h)
        css = read("style.css")
        self.assertIn(".rail-item.now .n", css)
        self.assertIn(".rail-item.practice .n", css)


class TheGuideOpensWhereDaysNextIs(unittest.TestCase):
    """The Guide jumped to Sensor health ("Connected now") while Day said Get connected, 0 of 6."""

    def test_connect_is_done_only_by_days_record(self):
        g = read("guide.js")
        self.assertIn("return c && c.of > 0 && c.done >= c.of ? \"done\" : \"todo\";", g)
        self.assertIn('const todo = s => !["done", "locked", "optional"].includes(s.status());', g)
        self.assertNotIn('"connected"', g, "a live link is never a step's state")
        self.assertIn("<b>Live now:</b> connected to", g)


class TuneOpensOnTheLatestRun(unittest.TestCase):
    def test_the_latest_run_opens(self):
        t = read("tune.js")
        self.assertIn("if ((!current || (current.test !== test && current !== asked)) && list.length) openLatest(list, test);", t)
        # Decision 215: the newest that finished, for where it would run now; a stopped one only alone.
        self.assertIn("const kind = list.filter(x => (target === \"practice\") === !!x.practice)", t)
        # Decision 519: connected, the newest run from where it is now: the robot's own, or the simulator's.
        self.assertIn("same = kind.filter(x => (x.env === \"SIM\") === sim), here = App.connected() && same.length ? same : kind;", t)
        self.assertIn("const mine = here.find(x => !x.outcome || x.outcome === \"DONE\") || here[0] || list[0];", t)
        # Merged with decision 157's live view, which repaints on the same event.
        self.assertIn('App.on("tab", t => { if (t === "tune") { sync(); redraw(); paintLive(App.live); loadHistory(); } });', t)

    def test_a_simulators_gain_change_is_practice(self):
        t = read("tune.js")
        self.assertIn('const simRun = current.env === "SIM" && !current.practice;', t)
        self.assertIn('<button class="btn${simRun ? "" : " primary"}"', t)
        self.assertIn('${simRun ? "Try it (practice only)" : "Try this"}', t)

    def test_the_strip_is_four_named_decisions(self):
        t = read("tune.js")
        labels = re.findall(r'<span class="tg-l"[^>]*>([^<]+)</span>', t)
        self.assertEqual(labels, ["What", "Which pod", "Run on", "Driving"])   # decision 266: the driving level
        self.assertEqual(t.count('class="tune-group"'), 4)
        # Every option is still there, and the pod keys.
        for x in ('data-stage="pod"', 'data-stage="whole"', "data-loop=", 'data-t="robot"', 'data-t="practice"',
                  'data-s="floor"', 'data-s="blocks"', 'id="level"', 'aria-keyshortcuts="[ ]"'):
            self.assertIn(x, t)
        self.assertIn('if (e.key !== "[" && e.key !== "]") return;', t)


class OneWordForPassCriteria(unittest.TestCase):
    def test_the_summary_says_goals_as_the_card_does(self):
        ch = plant.steer_step(rehearse.STEER_PATTERN, kP=0.01)
        rep = advisor.analyze({"test": "steer_step", "channels": ch, "env": "BLOCKS", "outcome": "DONE",
                               "robot": {"modules": ["frontleft"]}}, {"Steer/kP": 0.01})
        self.assertRegex(rep["summary"], r"^Steering: \d of \d goals met;")
        self.assertIn("of ${T.length} goals met", read("tune.js"))

    def test_no_targets_met_anywhere(self):
        text = src("advisor.py") + src("autotune.py") + src("systems.py") + src("session.py") + "".join(
            read(f) for f in os.listdir(WEB) if f.endswith(".js"))
        for old in ("targets met", "every target", "their targets", "its targets met", "targets above"):
            self.assertNotIn(old, text)


class NamedCrossReferences(unittest.TestCase):
    """ "Calibrate tab, panel 4 (Gyro)" and "Calibrate, step 6 checks the camera": a number to remember."""

    def test_no_numbered_references(self):
        text = "".join(read(f) for f in os.listdir(WEB) if f.endswith(".js")) + src("diagnose.py") + src("session.py") + src("setup.py")
        for pat in (r"panel \d", r"step \d checks", r"Calibrate tab, \d", r"Calibrate, \d", r"Calibrate \d:", r"in step \d\b",
                    r"\(step \d saves"):
            self.assertIsNone(re.search(pat, text), pat)

    def test_they_name_the_place_and_go_there(self):
        h = read("howto.js")
        self.assertIn("data-go-to='${esc(JSON.stringify(g))}'", h)
        self.assertIn('const b = e.target.closest && e.target.closest("[data-go-to]");', h)
        self.assertIn('HowTo.link("Calibrate: Gyro", { tab: "calibrate", panel: "cal-gyro" })', read("guide.js"))
        self.assertIn('HowTo.link("Calibrate: Camera lens", { tab: "calibrate", panel: "cal-lens" })', read("live.js"))
        self.assertIn('HowTo.link("Camera positions", { tab: "calibrate", panel: "cal-camera" })', read("calibrate.js"))
        self.assertIn("${typeof t === \"string\" ? Learn.link(t, 2) : t.html}", read("guide.js"))
        # The troubleshooter's camera checks open the place by its name.
        self.assertIn('"panel": "cal-lens", "name": "Camera lens"', src("diagnose.py"))
        self.assertIn("if (a.panel) HowTo.go({ tab: a.tab, panel: a.panel });", read("trouble.js"))


class SystemsSaysWhatTheLinkIs(unittest.TestCase):
    def test_recalc_is_labeled_and_amb_is_gone(self):
        s = read("systems.js")
        self.assertIn('<label class="small sys-link-l" for="sys-link"><b>ReCalc or AMBcalc link</b> (best)</label><input id="sys-link"', s)
        self.assertNotIn("AMB spreadsheet", s + read("tips.js"))


class TheRoomGoesToContent(unittest.TestCase):
    def test_each_step_shows_its_how_in_place(self):
        # Decision 293: a tool's step shows what to do and when it passes in the Guide, beside its tool.
        g = read("guide.js")
        self.assertIn("todo: d.do || [], need: [],", g)
        self.assertIn('${d.passes ? `<p><b>It passes when:</b> ${esc(d.passes)}</p>` : ""}', g)

    def test_troubleshoot_lists_each_branchs_problems(self):
        t, css = read("trouble.js"), read("style.css")
        # Decision 281: every problem of every branch, as a bulleted list; never "N more".
        self.assertIn('<ul class="ts-group-list">${b.symptoms.map(id =>', t)
        self.assertNotIn("more…", t[t.index("function boardHtml"):t.index("function helpHtml")])
        self.assertIn(".ts-group-list li::marker { color: var(--accent); }", css)


class NextIsTheFirstJobNotDone(unittest.TestCase):
    """Bring-up's rail showed Next on the design file beside a done step 4: the done was the simulator's."""

    def test_in_the_simulator_a_later_step_is_never_done_by_the_simulator(self):
        p = SP.bringup(ctx(connected=True, env="SIM"))
        st = jobs(p)
        self.assertEqual(p["next"]["id"], "design")
        self.assertEqual(st["heard"], "practice")
        firsts = [j["id"] for j in p["jobs"] if j["status"] in SP.WORK]
        self.assertEqual(p["next"]["id"], firsts[0], "Next is the first job still to do")


if __name__ == "__main__":
    unittest.main()
