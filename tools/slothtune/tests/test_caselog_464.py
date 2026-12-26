"""Decision 464: a case file for every problem worked in Troubleshoot: each answer, test run, change and
note, in order, kept so the work can be checked later and carried on another day."""
import copy
import json
import os
import shutil
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog as CL
from slothtune import contract as C
from slothtune import diagnose, server, yagslcfg

WEB = Path(__file__).resolve().parents[1] / "web"
DAY = 86400.0
T0 = time.mktime(time.strptime("20261201-120000", "%Y%m%d-%H%M%S"))
SYM = "pod_oscillates"


class Kept(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="caselog-")
        self.path = os.path.join(self.dir, "data", "trouble_cases.jsonl")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def open(self, robot="Robo", symptom=SYM, now=T0):
        return CL.open_case(robot, symptom, "A module shakes", {"connected": False}, path=self.path, now=now)

    def add(self, c, kind, now, **fields):
        return CL.add(c["id"], kind, self.path, now, **fields)

    def test_a_problem_opened_again_carries_on_in_its_case(self):
        c, resumed = self.open()
        self.assertFalse(resumed)
        self.assertEqual((c["robot"], c["symptom"], c["status"], [e["kind"] for e in c["entries"]]), ("Robo", SYM, "open", ["open"]))
        again, resumed = self.open(now=T0 + 3 * DAY)
        self.assertEqual((again["id"], resumed), (c["id"], True))
        other, resumed = self.open(robot="Other", now=T0 + 60)
        self.assertNotEqual(other["id"], c["id"], "another robot's problem is another case")
        self.assertFalse(resumed)
        self.assertNotEqual(self.open(symptom="gyro", now=T0 + 61)[0]["id"], c["id"])

    def test_a_closed_or_long_left_case_starts_a_new_one(self):
        c, _ = self.open()
        self.add(c, "close", T0 + 60, result="fixed")
        new, resumed = self.open(now=T0 + 120)
        self.assertEqual((new["id"] != c["id"], resumed), (True, False))
        late, resumed = self.open(now=T0 + 120 + (CL.RESUME_DAYS + 1) * DAY)
        self.assertEqual((late["id"] != new["id"], resumed), (True, False), "left open for weeks: a fresh case")

    def test_two_cases_in_one_second_get_their_own_ids(self):
        a, _ = self.open(symptom="gyro")
        b, _ = self.open(symptom="camera")
        self.assertNotEqual(a["id"], b["id"])

    def test_answers_are_kept_and_asked_again(self):
        c, _ = self.open()
        for i, a in ((0, "yes"), (1, "yes"), (2, "no")):
            self.add(c, "answer", T0 + 10 + i, check=i, short=f"check {i}", a=a, by="you")
        got = CL.case(c["id"], self.path, T0 + 60)
        self.assertEqual({i: a["a"] for i, a in got["answers"].items()}, {0: "yes", 1: "yes", 2: "no"})
        self.assertEqual(CL.summary(got)["cause"], "check 2")
        self.add(c, "answer", T0 + 70, check=1, short="check 1", by="you", after=True)
        got = CL.case(c["id"], self.path, T0 + 80)
        self.assertEqual(sorted(got["answers"]), [0], "that check and every check behind it are asked again")
        self.assertEqual(CL.summary(got)["counts"]["answers"], 3, "the record still shows every answer given")

    def test_an_answer_only_comes_back_to_the_check_it_was_given_to(self):
        c, _ = self.open()
        self.add(c, "answer", T0 + 1, check=0, short="Ramp near 0.25 s", a="yes", by="you")
        self.add(c, "answer", T0 + 2, check=1, short="An old check", a="yes", by="you")
        got = CL.case(c["id"], self.path, T0 + 3)
        checks = [{"short": "Ramp near 0.25 s"}, {"short": "A new check"}, {"q": "A third?"}]
        self.assertEqual(CL.answers_for(got, checks), [{"a": "yes", "by": "you"}, None, None])

    def test_a_tunes_runs_are_one_line_with_the_net_gain_change(self):
        c, _ = self.open()
        t = T0
        self.add(c, "run", t + 10, test="steer_step", file="a.json", outcome="DONE", said="one")
        self.add(c, "gains", t + 20, changes=[{"key": "Steer/kP", "old": 0.01, "new": 0.02}])
        self.add(c, "run", t + 30, test="steer_step", file="b.json", outcome="DONE", said="two")
        self.add(c, "gains", t + 40, changes=[{"key": "Steer/kP", "old": 0.02, "new": 0.015}, {"key": "Steer/kD", "old": 0.0, "new": 0.1}])
        self.add(c, "gains", t + 45, changes=[{"key": "Steer/kD", "old": 0.1, "new": 0.0}])
        self.add(c, "run", t + 50, test="steer_step", file="c.json", outcome="DONE", said="three")
        self.add(c, "run", t + 60, test="drive_step", file="d.json", outcome="DONE", said="other")
        self.add(c, "run", t + 60 + CL.MERGE_S + 5, test="drive_step", file="e.json", outcome="DONE", said="later")
        rows = CL.merged(CL.case(c["id"], self.path, t + 2000)["entries"])
        self.assertEqual([(r["kind"], r.get("file"), r.get("n")) for r in rows],
                         [("open", None, None), ("run", "c.json", 3), ("run", "d.json", None), ("run", "e.json", None)])
        self.assertEqual(rows[1]["changes"], [{"key": "Steer/kP", "old": 0.01, "new": 0.015}], "kD ended where it began")
        self.assertEqual((rows[1]["first"], rows[1]["said"]), (round(t + 10, 1), "three"))

    def test_a_gain_change_alone_stays_its_own_line(self):
        c, _ = self.open()
        self.add(c, "gains", T0 + 5, changes=[{"key": "Drive/kP", "old": 0.1, "new": 0.2}], why="typed by hand")
        self.add(c, "note", T0 + 6, text="felt better")
        self.assertEqual([r["kind"] for r in CL.merged(CL.case(c["id"], self.path, T0 + 9)["entries"])], ["open", "gains", "note"])

    def test_closing_and_opening_again(self):
        c, _ = self.open()
        self.add(c, "close", T0 + 60, result="not_fixed", text="waiting for a part")
        got = CL.case(c["id"], self.path, T0 + 61)
        self.assertEqual((got["status"], got["result"], CL.summary(got)["result_word"]), ("closed", "not_fixed", "Not fixed"))
        self.add(c, "reopen", T0 + 90)
        got = CL.case(c["id"], self.path, T0 + 91)
        self.assertEqual((got["status"], got["result"], CL.summary(got)["result_word"]), ("open", None, "Open"))

    def test_history_is_newest_first_and_by_robot(self):
        a, _ = self.open(symptom="gyro", now=T0)
        b, _ = self.open(symptom="camera", now=T0 + 100)
        self.open(robot="Other", now=T0 + 200)
        self.add(a, "note", T0 + 300, text="touched last")
        self.assertEqual([x["id"] for x in CL.cases("Robo", self.path, T0 + 400)], [a["id"], b["id"]])
        self.assertEqual(len(CL.cases(None, self.path, T0 + 400)), 3)
        self.assertEqual(CL.cases("Robo", self.path, T0 + 400)[0]["counts"], {"answers": 0, "runs": 0, "changes": 0, "notes": 1})

    def test_only_known_kinds_are_written(self):
        c, _ = self.open()
        self.assertFalse(CL.add(c["id"], "secret", self.path, T0 + 1, text="x"))
        self.assertFalse(CL.add("", "note", self.path, T0 + 1, text="x"))
        self.assertEqual(len(CL.case(c["id"], self.path, T0 + 2)["entries"]), 1)

    def test_a_note_is_one_capped_line(self):
        self.assertEqual(CL.clip("  swapped   the\ncable  "), "swapped the cable")
        self.assertEqual(len(CL.clip("x" * 5000)), CL.NOTE_MAX)

    def test_old_cases_age_out(self):
        c, _ = self.open()
        self.assertIsNone(CL.case(c["id"], self.path, T0 + (CL.KEEP_DAYS + 1) * DAY))

    def test_it_lives_with_the_records_that_are_never_shared(self):
        from slothtune import runs, telemetry
        self.assertTrue(CL.CASES.startswith(runs.DATA))
        src = Path(telemetry.__file__).read_text(encoding="utf-8")
        self.assertNotIn("trouble_cases", src)
        self.assertNotIn("runs.DATA", src, "the data folder (a person's notes) is not among what Share logs sends")


class Server(unittest.TestCase):
    """The endpoints and the hooks, against a made-up robot and a case file in a temp folder."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="caselog-")
        self.path = os.path.join(self.dir, "data", "trouble_cases.jsonl")
        self.gains, self.boot = {"Steer/kP": 0.01, "Drive/kP": 0.1}, 7
        self.link = mock.Mock()
        self.link.is_connected.return_value = True
        self.link.robot_info.return_value = {"name": "Robo"}
        self.link.environment.return_value = {"active": "BLOCKS"}
        self.link.gains.side_effect = lambda: dict(self.gains)
        self.link.get.side_effect = lambda kind, name, default=None: self.boot if name == C.BOOT_ID else 12.5

        def set_gains(values, reason=""):
            self.gains.update(values)
            return "OK", dict(self.gains)
        self.link.set_gains.side_effect = set_gains
        self.proj = mock.Mock()
        self.proj.name = "Robo"
        self.ev = diagnose.evaluate(SYM)
        self.ev["checks"][1].update(auto_answer="no", evidence=["Drive kP is tiny"])
        self.on = True
        for p in (mock.patch.object(CL, "CASES", self.path), mock.patch.object(server, "_keeps_cases", lambda: self.on),
                  mock.patch.object(server.S, "project", self.proj), mock.patch.object(server.S, "link", self.link),
                  mock.patch.object(server.S, "case", None), mock.patch.object(server.S, "case_left", None),
                  mock.patch.object(server.S, "flags", []), mock.patch.object(server.S, "test_state", {"running": False}),
                  mock.patch.object(server, "api_diagnose", lambda sid: copy.deepcopy(self.ev)),
                  mock.patch.object(server.standardnt, "is_readonly", lambda link: False)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def do(self, action, **body):
        return server.api_trouble_case(dict(body, action=action))

    def open(self):
        return self.do("open", symptom=SYM)

    def kinds(self, r):
        return [e["kind"] for e in r["case"]["entries"]]

    def test_opening_starts_a_case_with_what_the_tool_found(self):
        r = self.open()
        self.assertTrue(r["ok"])
        self.assertEqual((r["resumed"], r["case"]["status"], r["case"]["active"], self.kinds(r)), (False, "open", True, ["open", "answer"]))
        self.assertEqual(r["ev"]["id"], SYM)
        snap = r["case"]["entries"][0]["snapshot"]
        self.assertEqual((snap["connected"], snap["env"], snap["battery"]), (True, "BLOCKS", 12.5))
        tool = r["case"]["entries"][1]
        self.assertEqual((tool["check"], tool["a"], tool["by"], tool["said"]), (1, "no", "tool", "Drive kP is tiny"))
        self.assertEqual(r["restored"][1], {"a": "no", "by": "tool"})
        self.assertIsNone(r["restored"][0])

    def test_answers_come_back_when_the_problem_is_opened_again(self):
        self.open()
        self.assertEqual(self.do("answer", check=0, a="yes")["case"]["counts"]["answers"], 2)
        self.do("leave")
        self.assertIsNone(server.S.case)
        r = self.open()
        self.assertEqual((r["resumed"], r["restored"][0]), (True, {"a": "yes", "by": "you"}))
        self.assertEqual(self.kinds(r), ["open", "answer", "answer"], "what the tool found before is not written twice")

    def test_evidence_that_went_away_is_on_the_record(self):
        self.open()
        self.ev["checks"][1].update(auto_answer=None, evidence=[])
        r = self.do("recheck", symptom=SYM)
        last = r["case"]["entries"][-1]
        self.assertEqual((last["kind"], last["check"], last.get("a"), last["by"]), ("answer", 1, None, "tool"))
        self.assertIsNone(r["restored"][1])

    def test_a_check_asked_again_after_a_fix(self):
        self.open()
        self.do("answer", check=2, a="no")
        r = self.do("answer", check=2, after=True, why="fixed")
        last = r["case"]["entries"][-1]
        self.assertEqual((last.get("a"), last["after"], last["why"]), (None, True, "fixed"))
        self.assertFalse(self.do("answer", check=99, a="yes")["ok"])

    def test_a_gain_changed_by_anyone_is_one_entry(self):
        self.open()
        self.gains["Steer/kP"] = 0.02                      # a tune, a slider, another laptop
        r = self.do("note", text="  swapped the\n front left cable ")
        self.assertEqual(self.kinds(r)[-2:], ["gains", "note"])
        g, n = r["case"]["entries"][-2:]
        self.assertEqual(g["changes"], [{"key": "Steer/kP", "old": 0.01, "new": 0.02}])
        self.assertEqual(n["text"], "swapped the front left cable")
        self.assertFalse(self.do("note", text="   ")["ok"])
        self.boot, self.gains["Steer/kP"] = 8, 0.01
        r = self.do("note", text="redeployed")
        self.assertIn("restarted", r["case"]["entries"][-2]["why"])

    def test_gains_sent_from_the_page_carry_their_reason(self):
        self.open()
        out = server.api_gains({"values": {"Drive/kP": 0.2}, "reason": "Tune drive train: typed by hand"})
        self.assertTrue(out["ok"])
        last = CL.case(server.S.case["id"])["entries"][-1]
        self.assertEqual((last["kind"], last["changes"], last["why"]),
                         ("gains", [{"key": "Drive/kP", "old": 0.1, "new": 0.2}], "Tune drive train: typed by hand"))

    def test_a_run_goes_on_the_record_with_what_it_found(self):
        self.open()
        rep = {"summary": "Settled in 0.2 s.", "findings": [{"level": "warn", "title": "Overshoot 12%"}, {"level": "info", "title": "A detail"}]}
        server._case_run("steer_step", "20261201-steer.json", types.SimpleNamespace(outcome="DONE", message="ok"), rep)
        last = CL.case(server.S.case["id"])["entries"][-1]
        self.assertEqual((last["kind"], last["test"], last["file"], last["outcome"], last["said"], last["found"]),
                         ("run", "steer_step", "20261201-steer.json", "DONE", "Settled in 0.2 s.", ["Overshoot 12%"]))

    def test_closing_stops_the_collecting(self):
        cid = self.open()["case"]["id"]
        r = self.do("close", result="fixed", text="the cable")
        self.assertEqual((r["case"]["status"], r["case"]["result_word"], r["case"]["active"]), ("closed", "Fixed", False))
        self.assertIsNone(server.S.case)
        self.assertEqual(self.do("note", text="late")["code"], "NO_CASE")
        server._case_run("steer_step", "x.json", types.SimpleNamespace(outcome="DONE", message=""), {})
        self.assertEqual(CL.case(cid)["entries"][-1]["kind"], "close")
        self.assertNotEqual(self.open()["case"]["id"], cid, "the problem opened after a close is a new case")

    def test_a_case_left_alone_or_another_robot_stops_collecting(self):
        self.open()
        server.S.case["touched"] -= CL.IDLE_S + 5
        self.assertFalse(server._case_add("note", text="an hour later"))
        self.assertIsNone(server.S.case)
        self.open()
        self.proj.name = "Other"
        self.assertFalse(server._case_add("note", text="another robot's files"))

    def test_history_lists_and_reopens(self):
        cid = self.open()["case"]["id"]
        self.do("close", result="not_fixed")
        got = server.api_trouble_cases({})
        self.assertEqual((got["kept"], [c["id"] for c in got["cases"]], got["cases"][0]["result_word"]), (True, [cid], "Not fixed"))
        one = server.api_trouble_case_get({"id": cid})
        self.assertEqual((one["ok"], one["case"]["entries"][-1]["kind"]), (True, "close"))
        self.assertFalse(server.api_trouble_case_get({"id": "nope"})["ok"])
        r = self.do("reopen", id=cid)
        self.assertEqual((r["case"]["status"], r["case"]["entries"][-1]["kind"], server.S.case["id"]), ("open", "reopen", cid))
        self.assertEqual(self.open()["case"]["id"], cid, "and the problem opens on it")
        self.proj.name = "Other"
        self.assertFalse(self.do("reopen", id=cid)["ok"], "another robot's case")

    def test_nothing_is_kept_where_records_are_off(self):
        self.on = False
        r = self.open()
        self.assertEqual((r["ok"], r["case"], r["restored"]), (True, None, []))
        self.assertEqual(r["ev"]["id"], SYM, "the problem still opens")
        self.assertFalse(os.path.exists(self.path))
        self.assertEqual(server.api_trouble_cases({})["cases"], [])

    def test_an_unknown_problem_or_action(self):
        self.assertFalse(self.do("open", symptom="no_such")["ok"])
        self.open()
        self.assertFalse(self.do("dance")["ok"])

    def test_the_routes(self):
        self.assertIs(server.POST["/api/trouble/case"], server.api_trouble_case)
        self.assertIs(server.GET["/api/trouble/cases"], server.api_trouble_cases)
        self.assertIs(server.GET["/api/trouble/case"], server.api_trouble_case_get)


class FileChanges(unittest.TestCase):
    """A save made while a case is open is kept value by value, so the case can put it back."""

    REL = "modules/pidfproperties.json"

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="caselog-")
        self.path = os.path.join(self.dir, "data", "trouble_cases.jsonl")
        self.p = object.__new__(yagslcfg.Project)
        self.p.swerve, self.p.name = os.path.join(self.dir, "swerve"), "Robo"
        os.makedirs(os.path.join(self.p.swerve, "modules"))
        text = '{\n  "drive": {"p": 0.1},\n  "angle": {"p": 0.01}\n}\n'
        with open(os.path.join(self.p.swerve, self.REL), "w", encoding="utf-8") as fh:
            fh.write(text)
        self.p.files, self.p.data = {self.REL: text}, {self.REL: json.loads(text)}
        ev = diagnose.evaluate(SYM)
        for p in (mock.patch.object(CL, "CASES", self.path), mock.patch.object(server, "_keeps_cases", lambda: True),
                  mock.patch.object(server.S, "project", self.p), mock.patch.object(server.S, "link", None),
                  mock.patch.object(server.S, "case", None), mock.patch.object(server.S, "flags", []),
                  mock.patch.object(server, "api_diagnose", lambda sid: copy.deepcopy(ev))):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def value(self):
        with open(os.path.join(self.p.swerve, self.REL), encoding="utf-8") as fh:
            return json.load(fh)["angle"]["p"]

    def test_a_save_is_kept_and_can_be_put_back(self):
        cid = server.api_trouble_case({"action": "open", "symptom": SYM})["case"]["id"]
        self.assertTrue(server.api_save_apply({"kind": "edit", "file": self.REL, "path": ["angle", "p"], "value": 0.02})["ok"])
        self.assertEqual(self.value(), 0.02)
        e = CL.case(cid)["entries"][-1]
        self.assertEqual((e["kind"], e["files"], e["edits"]), ("edit", [self.REL], [{"file": self.REL, "path": ["angle", "p"], "new": 0.02, "old": 0.01}]))
        self.assertIn("-  \"angle\": {\"p\": 0.01}", e["diff"])
        back = [{"file": x["file"], "path": x["path"], "value": x["old"]} for x in e["edits"]]      # what the page sends
        self.assertTrue(server.api_save_apply({"kind": "edits", "edits": back})["ok"])
        self.assertEqual(self.value(), 0.01)
        self.assertEqual(CL.case(cid)["entries"][-1]["edits"][0]["new"], 0.01)

    def test_a_save_with_no_case_open_writes_no_record(self):
        self.assertTrue(server.api_save_apply({"kind": "edit", "file": self.REL, "path": ["angle", "p"], "value": 0.03})["ok"])
        self.assertEqual(self.value(), 0.03)
        self.assertFalse(os.path.exists(self.path))

    def test_what_differs_between_two_files(self):
        old = {"a": 1, "b": {"c": 2, "d": [1, 2]}, "gone": 5}
        new = {"a": 1, "b": {"c": 3, "d": [1, 2, 3]}, "added": 7}
        got = {path: (a, b) for path, a, b in server._leaf_changes(old, new)}
        self.assertEqual(got[("b", "c")], (2, 3))
        self.assertEqual(got[("b", "d")], ([1, 2], [1, 2, 3]))
        self.assertIs(got[("gone",)][1], server._GONE)
        self.assertIs(got[("added",)][0], server._GONE)
        self.assertNotIn(("a",), got)


class Page(unittest.TestCase):
    def setUp(self):
        self.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.css = (WEB / "style.css").read_text(encoding="utf-8")
        self.py = Path(server.__file__).read_text(encoding="utf-8")

    def test_the_problem_opens_with_its_case(self):
        self.assertIn('App.api("/api/trouble/case", { action: "open", symptom: id })', self.js)
        self.assertIn('was[i] && was[i].by === "you" ? was[i].a : null', self.js, "today's evidence first, then a person's own answers")

    def test_every_answer_goes_to_the_case(self):
        for call in ('{ action: "answer", check: i, a: v, over: true } : { action: "answer", check: i, a: v });', 'caseSend({ action: "answer", check: i, after: true });',
                     'caseSend({ action: "answer", check: i, after: true, why: "fixed" }, true);'):
            self.assertIn(call, self.js)

    def test_the_pane_beside_the_question(self):
        for s in ('data-ts-pane="case"', 'id="ts-log"', 'id="ts-note"', 'id="ts-fixed"', 'id="ts-stop"', "data-case-run", "data-case-undo",
                  'data-tip="trouble.side-case"', 'data-tip="trouble.case-note"'):
            self.assertIn(s, self.js)
        self.assertIn("p.hidden = p.dataset.tsPane !== k", self.js, "a pane is hidden, not removed: a hand test keeps its Stop")

    def test_putting_gains_back_is_a_marked_robot_write(self):
        self.assertIn('// needs-library: [data-case-back]', self.js)
        self.assertRegex(self.js, r'data-case-back="\$\{i\}"[^>]*data-needs-library')

    def test_history_is_a_view_of_the_first_page(self):
        for s in ('${on("history")} data-tip="trouble.history"', 'homeView === "history"', 'App.api("/api/trouble/cases")'):
            self.assertIn(s, self.js)

    def test_the_page_is_the_work_area_and_the_record_scrolls_inside(self):
        self.assertIn(".ts-wrap { height: var(--work-h); grid-template-rows: max-content minmax(0, 1fr); }", self.css)
        self.assertIn(".ts-log {", self.css)

    def test_the_other_things_done_are_hooked(self):
        for s in ('_case_add("netcheck"', '_case_add("faults"', "_case_run(test, self.last_run, res, rep)", "was = _case_before(edits)"):
            self.assertIn(s, self.py)


if __name__ == "__main__":
    unittest.main()
