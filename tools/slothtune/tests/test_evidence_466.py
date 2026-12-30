"""Decisions 466 to 468 and 472: evidence the tool already had now reaches a check, a warning suggests
No, a config finding's own fix and a true/false setting are changed from the check, a test run made for
a case suggests the answer of the check that asked for it, and a person can pass over a check the tool
answered No."""
import copy
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog as CL
from slothtune import diagnose, monitor, server, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

WEB = Path(__file__).resolve().parents[1] / "web"
PEA = os.path.join(ROBOTS, "Peashooter")


def named(ev, short):
    return next(c for c in ev["checks"] if c["short"] == short)


class Wired(unittest.TestCase):
    def test_every_added_piece_of_evidence_is_on_its_check(self):
        for (sid, short), more in diagnose.MORE_EVIDENCE.items():
            auto = named(diagnose.BY_ID[sid], short)["auto"]
            for kind, ids in more.items():
                for x in ids:
                    self.assertIn(x, auto[kind], (sid, short))
                self.assertEqual(len(auto[kind]), len(set(auto[kind])), (sid, short, "listed twice"))

    def test_the_live_flag_no_check_read_has_one(self):
        read = {x for s in diagnose.SYMPTOMS for c in s["checks"] for x in (c.get("auto") or {}).get("monitor", [])}
        self.assertEqual(set(monitor.RULES) - read, set(), "a live flag no check reads")
        ev = diagnose.evaluate("robot_slow", monitor_flags=[{"rule": "drive_lagging", "module": "frontleft",
                                                             "text": "wheel is well short of its commanded speed"}])
        c = named(ev, "Wheels reach the speed told")
        self.assertEqual(c["auto_answer"], "no")
        self.assertEqual(c["evidence"], ["frontleft wheel is well short of its commanded speed"])

    def test_the_new_checks_sit_in_tier_order(self):
        for sid in ("robot_slow", "pod_slow", "gear_ratio", "cuts_out"):
            tiers = [c["tier"] for c in diagnose.BY_ID[sid]["checks"]]
            self.assertEqual(tiers, sorted(tiers), sid)

    def test_a_crash_in_the_log_answers_two_problems(self):
        net = {"checks": [{"id": "dslog-crash", "level": "fail", "title": "The robot code crashed 2 times"}]}
        for sid, short in (("cuts_out", "Robot code kept running"), ("no_robot_code", "Robot code running")):
            c = named(diagnose.evaluate(sid, net=net), short)
            self.assertEqual((c["auto_answer"], c["evidence"]), ("no", ["The robot code crashed 2 times"]), sid)


class Warning(unittest.TestCase):
    """466: the network check's warning used to change nothing on the check that reads it."""

    def one(self, level):
        net = {"checks": [{"id": "dslog-stall", "level": level, "title": "The robot program froze 3 times while enabled"}]}
        return named(diagnose.evaluate("jerky", net=net), "No loop overruns")

    def test_a_warning_suggests_no_and_says_why(self):
        c = self.one("warn")
        self.assertEqual((c["suggest"], c["suggest_by"]), ("no", "net"))
        self.assertEqual(c["evidence"], ["The robot program froze 3 times while enabled"])
        self.assertNotIn("auto_answer", c, "a suggestion is never an answer")

    def test_a_failure_still_answers_and_fine_still_suggests_yes(self):
        self.assertEqual(self.one("fail")["auto_answer"], "no")
        ok = self.one("ok")
        self.assertEqual((ok["suggest"], ok["suggest_by"]), ("yes", "net"))

    def test_a_frozen_robot_program_is_not_a_stalled_motor(self):
        """The Driver Station log's "stall" is the robot loop. It was evidence on two motor checks."""
        for sid, short in (("cuts_out", "Motors cool, no stalls"), ("motor_hot", "No jams, stall time 0")):
            auto = named(diagnose.BY_ID[sid], short).get("auto") or {}
            self.assertNotIn("dslog-stall", auto.get("net", []), (sid, short))
            net = {"checks": [{"id": "dslog-stall", "level": "warn", "title": "The robot program froze 3 times while enabled"}]}
            c = named(diagnose.evaluate(sid, net=net), short)
            self.assertNotIn("suggest", c, (sid, short))
            self.assertFalse(c.get("evidence"), (sid, short))

    def test_the_radio_firmware_warning_reaches_its_check(self):
        net = {"checks": [{"id": "radio-firmware", "level": "warn", "title": "Radio firmware 1.3.2"}]}
        c = named(diagnose.evaluate("comms_drops", net=net), "Radio firmware current")
        self.assertEqual((c["suggest"], c["evidence"]), ("no", ["Radio firmware 1.3.2"]))


class Fixes(unittest.TestCase):
    """467: a finding's own change to the files rides on the check it answered."""

    EDIT = {"kind": "edit", "file": "modules/physicalproperties.json", "path": ["currentLimit", "drive"], "value": 40}

    def test_an_edit_and_a_hand_instruction_are_carried(self):
        lint = [{"id": "drive_current_over_policy", "level": "warn", "title": "Drive current limit 60 A", "fix": self.EDIT},
                {"id": "steer_current_over_policy", "level": "warn", "title": "Steering limit 30 A",
                 "fix": {"kind": "manual", "file": "Drive.java", "instruction": "set it to 20"}}]
        c = named(diagnose.evaluate("motor_hot", lint), "Current limits within policy")
        self.assertEqual(c["fixes"][0], dict(self.EDIT, title="Drive current limit 60 A"))
        self.assertEqual(c["fixes"][1]["instruction"], "set it to 20")

    def test_a_fix_that_is_a_place_to_go_is_not_a_file_change(self):
        lint = [{"id": "drive_p_hot", "level": "warn", "title": "Drive kP 2", "fix": {"kind": "tune", "loop": "drive"}}]
        c = named(diagnose.evaluate("jerky", lint), "Drive kP gentle")
        self.assertEqual(c["auto_answer"], "no")
        self.assertNotIn("fixes", c)

    def test_every_flip_names_settings_the_server_knows(self):
        for (sid, short), what in diagnose.FLIPS.items():
            self.assertEqual(named(diagnose.BY_ID[sid], short)["flip"], what)
            self.assertLessEqual(set(what), {"drive", "angle", "absolute", "gyro"})

    @needs_robots
    def test_the_flip_rows_are_the_files_values_and_a_flip_changes_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "robot")
            shutil.copytree(os.path.join(PEA, "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
            p = yagslcfg.Project(dst)
            rows = server._flip_rows(p, "drive")
            self.assertEqual([r["name"] for r in rows], p.module_names())
            self.assertEqual([r["now"] for r in rows], [bool(p.module(n).get("inverted", {}).get("drive")) for n in p.module_names()])
            r = rows[0]
            p.apply([(r["file"], tuple(r["path"]), not r["now"])])
            again = server._flip_rows(yagslcfg.Project(dst), "drive")
            self.assertEqual(again[0]["now"], not r["now"])
            self.assertEqual([x["now"] for x in again[1:]], [x["now"] for x in rows[1:]], "only that module changed")
            gyro = server._flip_rows(p, "gyro")
            self.assertEqual((len(gyro), gyro[0]["file"], gyro[0]["now"]), (1, "swervedrive.json", p.gyro()["inverted"]))
            self.assertEqual(len(server._flip_rows(p, "absolute")), len(rows))

    @needs_robots
    def test_a_problem_comes_with_its_flips_and_the_errors_it_doesnt_ask_about(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, "robot")
            shutil.copytree(os.path.join(PEA, "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
            p = yagslcfg.Project(dst)
            p.apply([("modules/physicalproperties.json", ("conversionFactors", "angle", "factor"), 360)])
            with mock.patch.object(server.S, "project", yagslcfg.Project(dst)), mock.patch.object(server.S, "link", None), \
                    mock.patch.object(server.S, "flags", []), mock.patch.object(server.S, "netcheck_last", None), \
                    mock.patch.object(server.runs, "list_runs", lambda *a, **k: []):
                ev = server.api_diagnose("wheel_backwards")
            self.assertTrue(any("Steering factor is 360" in t for t in ev["unasked"]), ev["unasked"])
            flips = named(ev, "Every tire rolls forward")["flips"]
            self.assertEqual([g["what"] for g in flips], ["drive"])
            self.assertEqual(len(flips[0]["rows"]), 4)


class Unasked(unittest.TestCase):
    def test_only_errors_the_problem_has_no_check_for(self):
        lint = [{"id": "steer_factor_360", "level": "error", "title": "Steering factor is 360"},
                {"id": "max_speed_unreal", "level": "error", "title": "Max speed 40"},
                {"id": "yagsl2027_removed", "level": "warn", "title": "Removed settings"}]
        self.assertEqual(diagnose.unasked("robot_slow", lint), ["Steering factor is 360"])
        self.assertEqual(diagnose.unasked("camera", lint), ["Steering factor is 360", "Max speed 40"])
        self.assertEqual(diagnose.unasked("camera"), [])


class FreshRun(unittest.TestCase):
    """468: the run made for a case speaks to the check that asked for it."""

    def ev(self, **run):
        ev = diagnose.evaluate("pod_slow")
        named(ev, "Rise time met on carpet")["last_run"] = dict({"file": "a.json", "missed": [], "doubts": []}, **run)
        return ev

    def test_nothing_found_suggests_yes(self):
        c = named(diagnose.fresh_runs(self.ev(), {"a.json"}), "Rise time met on carpet")
        self.assertEqual((c["suggest"], c["suggest_by"]), ("yes", "run"))
        self.assertNotIn("evidence", c)

    def test_what_it_found_suggests_no(self):
        c = named(diagnose.fresh_runs(self.ev(missed=["Rise time 210 ms"]), {"a.json"}), "Rise time met on carpet")
        self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]), ("no", "run", ["Rise time 210 ms"]))

    def test_an_older_run_or_one_in_doubt_says_nothing(self):
        for ev, files in ((self.ev(), {"b.json"}), (self.ev(doubts=["The robot's gains have changed since."]), {"a.json"}),
                          (self.ev(), set())):
            self.assertNotIn("suggest", named(diagnose.fresh_runs(ev, files), "Rise time met on carpet"))

    def test_evidence_that_answered_the_check_stands(self):
        ev = self.ev()
        named(ev, "Rise time met on carpet").update(auto_answer="no", evidence=["Steering kP 0.004 is soft"])
        c = named(diagnose.fresh_runs(ev, {"a.json"}), "Rise time met on carpet")
        self.assertEqual((c["auto_answer"], c["evidence"]), ("no", ["Steering kP 0.004 is soft"]))
        self.assertNotIn("suggest_by", c)

    def test_opening_the_problem_reads_the_cases_own_runs(self):
        tmp = tempfile.mkdtemp(prefix="evidence-")
        self.addCleanup(shutil.rmtree, tmp, True)
        proj = mock.Mock()
        proj.name = "Robo"
        ev = self.ev(file="steer-1.json")
        for p in (mock.patch.object(CL, "CASES", os.path.join(tmp, "data", "cases.jsonl")),
                  mock.patch.object(server, "_keeps_cases", lambda: True), mock.patch.object(server.S, "project", proj),
                  mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "case", None),
                  mock.patch.object(server.S, "case_left", None),
                  mock.patch.object(server.S, "flags", []), mock.patch.object(server, "api_diagnose", lambda sid: copy.deepcopy(ev))):
            p.start()
            self.addCleanup(p.stop)
        first = server.api_trouble_case({"action": "open", "symptom": "pod_slow"})
        self.assertNotIn("suggest", named(first["ev"], "Rise time met on carpet"), "that run was before the case")
        CL.add(first["case"]["id"], "run", test="steer_step", file="steer-1.json", outcome="DONE")
        again = server.api_trouble_case({"action": "recheck", "symptom": "pod_slow"})
        c = named(again["ev"], "Rise time met on carpet")
        self.assertEqual((c["suggest"], c["suggest_by"]), ("yes", "run"))


class Case(unittest.TestCase):
    """The case endpoint against a made-up robot and a case file in a temp folder."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="evidence-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        proj = mock.Mock()
        proj.name = "Robo"
        self.ev = diagnose.evaluate("pod_slow")
        self.ev["checks"][0].update(auto_answer="no", evidence=["The steering limit is 10 A"])
        for p in (mock.patch.object(CL, "CASES", os.path.join(self.dir, "data", "cases.jsonl")),
                  mock.patch.object(server, "_keeps_cases", lambda: True), mock.patch.object(server.S, "project", proj),
                  mock.patch.object(server.S, "link", None), mock.patch.object(server.S, "case", None),
                  mock.patch.object(server.S, "case_left", None), mock.patch.object(server.S, "flags", []),
                  mock.patch.object(server, "api_diagnose", lambda sid: dict(copy.deepcopy(self.ev), id=sid))):
            p.start()
            self.addCleanup(p.stop)

    def do(self, action, **body):
        return server.api_trouble_case(dict(body, action=action))

    def kinds(self):
        return [[e["kind"] for e in c["entries"]] for c in (CL.case(s["id"]) for s in CL.cases("Robo"))]


class Override(Case):
    """Decision 472: the tool's No is evidence, not a verdict. A person can pass over it, and the case
    keeps that it was their call."""

    def test_a_passed_over_check_comes_back_passed_over(self):
        r = self.do("open", symptom="pod_slow")
        self.assertEqual(r["restored"][0], {"a": "no", "by": "tool"})
        r = self.do("answer", check=0, a="yes", over=True)
        last = r["case"]["entries"][-1]
        self.assertEqual((last["a"], last["by"], last["over"]), ("yes", "you", True))
        self.do("leave")
        r = self.do("open", symptom="pod_slow")
        self.assertEqual(r["restored"][0], {"a": "yes", "by": "you", "over": True})
        self.assertEqual(self.kinds(), [["open", "answer", "answer"]], "the tool's No is not written over the person's call")
        self.assertEqual(self.do("recheck", symptom="pod_slow")["restored"][0]["over"], True)

    def test_only_a_yes_can_be_a_pass_over(self):
        self.do("open", symptom="pod_slow")
        self.assertNotIn("over", self.do("answer", check=1, a="no", over=True)["case"]["entries"][-1])
        self.assertNotIn("over", self.do("answer", check=1, a="yes")["case"]["entries"][-1])

    def test_asked_again_the_tools_no_is_back(self):
        self.do("open", symptom="pod_slow")
        self.do("answer", check=0, a="yes", over=True)
        self.do("answer", check=0, after=True, why="fixed")
        r = self.do("recheck", symptom="pod_slow")
        self.assertEqual(r["restored"][0], {"a": "no", "by": "tool"})

    def test_the_page_offers_it_only_on_a_no_the_tool_found(self):
        js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.assertIn('data-over="${i}" data-tip="trouble.over"', js)
        self.assertIn("Not the cause here: go on", js)
        self.assertIn('answer(+b.dataset.over, "yes", true)', js)
        self.assertIn("your call", js)
        self.assertIn('"trouble.over"', (WEB / "tips.js").read_text(encoding="utf-8"))


class AskedAgain(Case):
    """Coming back to the tab asks the evidence again. That question can land after the page has moved
    on, so it never starts a case and never takes the open one from another problem."""

    def test_a_late_one_for_the_problem_just_left_for_another(self):
        self.do("open", symptom="pod_slow")
        other = self.do("open", symptom="pod_oscillates")["case"]["id"]
        r = self.do("recheck", symptom="pod_slow")
        self.assertEqual((r["ok"], r["stale"], r["case"], r["ev"]["id"]), (True, True, None, "pod_slow"))
        self.assertEqual((server.S.case["id"], server.S.case["symptom"]), (other, "pod_oscillates"))
        self.do("answer", check=1, a="yes")
        self.assertEqual(CL.case(other)["entries"][-1]["kind"], "answer", "the answer went to the problem on the page")

    def test_a_late_one_for_the_problem_just_left_for_the_list(self):
        self.do("open", symptom="pod_slow")
        self.do("leave")
        r = self.do("recheck", symptom="pod_slow")
        self.assertEqual((r["stale"], r["case"]), (True, None))
        self.assertIsNone(server.S.case)
        self.assertTrue(self.do("open", symptom="pod_slow")["resumed"])
        self.assertNotIn("stale", self.do("recheck", symptom="pod_slow"))

    def test_after_the_case_is_closed_it_starts_no_new_one(self):
        self.do("open", symptom="pod_slow")
        self.do("close", result="fixed")
        r = self.do("recheck", symptom="pod_slow")
        self.assertEqual((r["ok"], r["case"], len(r["ev"]["checks"]) > 0), (True, None, True))
        self.assertIsNone(server.S.case)
        self.assertEqual(len(CL.cases("Robo")), 1)

    def test_an_open_case_nobody_holds_is_picked_up(self):
        cid = self.do("open", symptom="pod_slow")["case"]["id"]
        server.S.case = None   # the app was started again; the page still shows the problem
        r = self.do("recheck", symptom="pod_slow")
        self.assertEqual((r["case"]["id"], server.S.case["id"]), (cid, cid))

    def test_the_page_holds_its_own_question_back_while_a_problem_opens(self):
        js = (WEB / "trouble.js").read_text(encoding="utf-8")
        opens = js[js.index("let opening = false;"):js.index("async function openNow(id, log)")]
        self.assertIn("opening = true;", opens)
        self.assertIn("if (!openIds.length) { opening = false;", opens)   # decision 713: when the last one pressed is open
        self.assertIn("if (trShown && current && !opening) refreshEvidence();", js)
        body = js[js.index("async function refreshEvidence()"):js.index("async function openRun")]
        self.assertIn("r.stale || opening", body)


class Page(unittest.TestCase):
    def setUp(self):
        self.js = (WEB / "trouble.js").read_text(encoding="utf-8")

    def test_a_suggested_no_is_shown_with_its_reason(self):
        self.assertIn('k.suggest === "no"', self.js)
        self.assertIn("Press No if you agree.", self.js)
        self.assertIn("The run just made for this found nothing wrong.", self.js)

    def test_a_fix_goes_through_the_preview_and_the_check_is_asked_again(self):
        for part in ('data-fix="${i}:${n}"', 'data-flip="${i}:${n}:${m}"', 'data-tip="trouble.fix"', 'data-tip="trouble.flip"'):
            self.assertIn(part, self.js)
        fix = self.js[self.js.index('$$("[data-fix]", root)'):self.js.index("// A check's own drawing")]
        self.assertEqual(fix.count("App.previewAndSave("), 2)
        self.assertEqual(fix.count("recheck(i)"), 2)
        self.assertIn("value: !r.now", fix)

    def test_a_findings_own_fix_sits_with_the_finding(self):
        found = self.js[self.js.index("function knownHtml(k, i)"):self.js.index('if (k.suggest === "no")')]
        self.assertIn("${findingFixesHtml(k, i)}</div>", found, "in the box that names it: in view at the small window")
        self.assertIn("By hand, in ${esc(f.file)}:", self.js)

    def test_the_flips_are_one_table_a_row_a_setting(self):
        flips = self.js[self.js.index("function flipsHtml(k, i)"):self.js.index("function nodeHtml")]
        for part in ('<table class="t fit-w ts-flips">', '<th scope="col">Inverted?</th>', '<tr class="ts-flip"><th scope="row">${FLIP_ROW[g.what]}</th>',
                     'aria-label="', '${r.now ? "yes" : "no"}</button>'):
            self.assertIn(part, flips)
        self.assertEqual(set(diagnose.FLIPS and {w for ws in diagnose.FLIPS.values() for w in ws}),
                         {"drive", "angle", "absolute", "gyro"}, "each has a row name and a spoken name on the page")
        for name in ("FLIP_WORD", "FLIP_ROW"):
            line = next(x for x in self.js.splitlines() if x.strip().startswith(f"const {name} = "))
            for what in ("drive:", "angle:", "absolute:", "gyro:"):
                self.assertIn(what, line)

    def test_the_questions_buttons_stay_in_view(self):
        foot = self.js[self.js.index('<div class="ts-node-foot">'):self.js.index("function paint()")]
        for part in ("data-redo=", "data-over=", "data-yes=", "data-no=", '<div class="ts-more" aria-hidden="true">More below</div>'):
            self.assertIn(part, foot)
        body = self.js[self.js.index('<div class="ts-node-body">'):self.js.index('<div class="ts-node-foot">')]
        for part in ("evidenceHtml(k, i)", "flipsHtml(k, i)", "<b>Cause:</b>"):
            self.assertIn(part, body)
        css = (WEB / "style.css").read_text(encoding="utf-8")
        self.assertIn(".ts-run > .ts-node { overflow: hidden; grid-template-rows: minmax(0, 1fr) auto;", css)
        self.assertIn(".ts-node-body { scroll-timeline: --ts-node block; }", css)
        self.assertIn("@keyframes ts-more { from, 97% { opacity: 1; } to { opacity: 0; } }", css)

    def test_coming_back_to_the_tab_asks_the_evidence_again(self):
        on_tab = self.js[self.js.index('App.on("tab"'):self.js.index('App.on("saved"')]
        self.assertIn("refreshEvidence()", on_tab)
        body = self.js[self.js.index("async function refreshEvidence()"):self.js.index("async function openRun")]
        self.assertIn('action: "recheck"', body)
        self.assertIn("a === old.checks[k].auto_answer ? null : a", body, "a person's answer stays")

    def test_the_files_other_errors_are_named_on_the_problem(self):
        self.assertIn("(c.unasked || []).length", self.js)
        self.assertIn('data-open-config data-tip="trouble.unasked"', self.js)
        self.assertIn('App.show("config")', self.js)


if __name__ == "__main__":
    unittest.main()
