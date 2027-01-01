"""Decision 766: what the Wiggle test found comes back to the check that asked for it, and the case keeps it.

Three checks send a person to the Wiring tab's Wiggle test (decision 765). The test named the cable or the
power lead that made a controller drop out, and then the person came back to a check page that knew nothing
of it: they carried the answer in their head, and the Fix step said to reseat "the plug that dropped it"
without saying which. Nothing of the test was in the case's record of what was tried.

The Wiring tab marks a Wiggle test only when every step was walked against a live robot (a practice, a test
that was stopped and the simulator's leave no mark). That mark now speaks to the check for fifteen minutes:
"The Wiggle test just found: Nothing dropped when a plug moved. Press Yes if you agree.", or what it found
and "Press No if you agree." A suggestion: the person still answers. On the Fix step its words stay, so the
plug to reseat is named. A test from before the check's fix suggests nothing: the page says it was made
before the fix and to run it again. The case being worked gets a line: "Ran the Wiggle test." and what it
found."""

import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog, progress, server
from slothtune import diagnose as D

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
WIRING = (WEB / "wiring.js").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")

NOW = 1_800_000_000.0
FINE = {"ok": True, "said": "Nothing dropped when a plug moved", "t": NOW - 60}
BAD = {"ok": False, "said": "Wiggling the CAN cable between frontleft drive and frontleft steer caused trouble, and 1 more finding", "t": NOW - 60}


def ev(sid):
    return {"id": sid, "checks": [{"short": c["short"]} for c in D.BY_ID[sid]["checks"]]}


def at(sid, short="Wiggle test clean"):
    return next(i for i, c in enumerate(D.BY_ID[sid]["checks"]) if c["short"] == short)


class TheAnswer(unittest.TestCase):
    def test_the_three_checks_that_run_the_wiggle_test(self):
        self.assertEqual(D.WIGGLE_CHECKS, {("jerky", "Wiggle test clean"), ("cuts_out", "Wiggle test clean"),
                                           ("can_errors", "Wiggle test finds no blink")})
        for sid, short in D.WIGGLE_CHECKS:
            a = next(c for c in D.BY_ID[sid]["checks"] if c["short"] == short)["action"]
            self.assertEqual((a["tab"], a["panel"]), ("wiring", "w-wiggle"), (sid, short))

    def test_no_other_check_opens_the_wiggle_test(self):
        opens = {(s["id"], c["short"]) for s in D.SYMPTOMS for c in s["checks"] if (c.get("action") or {}).get("panel") == "w-wiggle"}
        self.assertEqual(opens, set(D.WIGGLE_CHECKS))

    def test_nothing_dropped_suggests_yes(self):
        for sid, short in D.WIGGLE_CHECKS:
            got = D.add_wiggle(ev(sid), FINE, {}, NOW)["checks"]
            c = got[at(sid, short)]
            self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]), ("yes", "wiggle", ["Nothing dropped when a plug moved"]), sid)
            self.assertEqual(sum(1 for x in got if "suggest" in x), 1, "only the check that asked for it")

    def test_what_it_found_suggests_no_in_its_own_words(self):
        c = D.add_wiggle(ev("jerky"), BAD, {}, NOW)["checks"][at("jerky")]
        self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]), ("no", "wiggle", [BAD["said"]]))

    def test_it_speaks_for_fifteen_minutes(self):
        self.assertEqual(D.WIGGLE_FRESH_S, 900.0)
        for age, speaks in ((0, True), (899, True), (901, False), (86400 * 3, False), (-30, False)):
            c = D.add_wiggle(ev("jerky"), dict(FINE, t=NOW - age), {}, NOW)["checks"][at("jerky")]
            self.assertEqual("suggest" in c, speaks, age)

    def test_no_test_says_nothing(self):
        for found in (None, {}, dict(FINE, t=0)):
            got = D.add_wiggle(ev("cuts_out"), found, {}, NOW)
            self.assertEqual(got, ev("cuts_out"), found)

    def test_one_from_before_the_fix_suggests_nothing_and_is_said_as_that(self):
        i = at("jerky")
        c = D.add_wiggle(ev("jerky"), BAD, {i: NOW - 30}, NOW)["checks"][i]          # the fix was marked done after the test
        self.assertNotIn("suggest", c)
        self.assertEqual(c["wiggle_before"], BAD["said"])
        c = D.add_wiggle(ev("jerky"), FINE, {i: NOW - 300}, NOW)["checks"][i]        # walked again after the fix
        self.assertEqual(c["suggest"], "yes")
        self.assertNotIn("wiggle_before", c)
        c = D.add_wiggle(ev("jerky"), BAD, {i + 1: NOW - 30}, NOW)["checks"][i]      # another check's fix is not this one's
        self.assertEqual(c["suggest"], "no")

    def test_an_answer_the_tool_already_has_stands(self):
        i = at("jerky")
        for held in ({"auto_answer": "no", "evidence": ["Module frontleft: motor controller reports a fault."]},
                     {"suggest": "no", "suggest_by": "net", "evidence": ["a log's line"]}):
            e = ev("jerky")
            e["checks"][i].update(held)
            c = D.add_wiggle(e, FINE, {}, NOW)["checks"][i]
            self.assertEqual({k: c[k] for k in held}, held)
            self.assertNotEqual(c.get("suggest_by"), "wiggle")

    def test_a_problem_without_such_a_check_is_left_alone(self):
        self.assertEqual(D.add_wiggle(ev("gyro"), BAD, {}, NOW), ev("gyro"))


class _Project:
    name = "Robot"


class TheServer(unittest.TestCase):
    def found(self, mark, now=NOW):
        with mock.patch.object(server.S, "project", _Project()), \
                mock.patch.object(progress, "load", lambda robot: {"wire_wiggle": mark} if mark is not None else {}):
            return server._wiggle_found()

    def test_the_mark_is_read_with_its_time_and_its_words(self):
        when = "20261231-181500"
        got = self.found({"result": "fail", "when": when, "detail": "Wiggling the main power caused trouble"})
        self.assertEqual(got, {"ok": False, "said": "Wiggling the main power caused trouble", "t": progress.mark_time({"when": when})})
        self.assertGreater(got["t"], 1_700_000_000)
        got = self.found({"result": "pass", "when": when, "detail": "Nothing dropped when a plug moved."})
        self.assertEqual((got["ok"], got["said"]), (True, "Nothing dropped when a plug moved"), "the page ends the sentence itself")

    def test_a_mark_without_words_still_says_which_way_it_went(self):
        self.assertEqual(self.found({"result": "pass", "when": "20261231-181500"})["said"], "Nothing dropped when a plug moved")
        self.assertEqual(self.found({"result": "fail", "when": "20261231-181500", "detail": ""})["said"], "Something dropped when a plug moved")

    def test_no_mark_no_time_or_no_robot_chosen_is_nothing(self):
        self.assertIsNone(self.found(None))
        self.assertIsNone(self.found({"result": "pass"}))
        self.assertIsNone(self.found({"result": "pass", "when": "yesterday"}))
        with mock.patch.object(server.S, "project", None):
            self.assertIsNone(server._wiggle_found())

    def test_mark_time(self):
        self.assertEqual(progress.mark_time(None), 0.0)
        self.assertEqual(progress.mark_time({"result": "pass"}), 0.0)
        self.assertEqual(progress.mark_time("pass"), 0.0)
        a, b = progress.mark_time({"when": "20261231-181500"}), progress.mark_time({"when": "20261231-181600"})
        self.assertEqual(b - a, 60.0)

    def mark(self, body, sim=False):
        seen = []
        with mock.patch.object(server.S, "project", _Project()), mock.patch.object(server, "_in_sim", lambda: sim), \
                mock.patch.object(progress, "update", lambda robot, changes: seen.append(("mark", robot, sorted(changes)))), \
                mock.patch.object(server, "_case_add", lambda kind, **f: seen.append((kind, f)) or True):
            out = server.api_mark(body)
        return out, seen

    def test_the_case_being_worked_keeps_what_the_wiggle_test_found(self):
        out, seen = self.mark({"key": "wire_wiggle", "result": "fail", "detail": BAD["said"]})
        self.assertTrue(out["ok"])
        self.assertEqual(seen, [("mark", "Robot", ["wire_wiggle"]), ("wiggle", {"ok": False, "said": BAD["said"]})])
        _, seen = self.mark({"key": "wire_wiggle", "result": "pass", "detail": "Nothing dropped when a plug moved."})
        self.assertEqual(seen[1], ("wiggle", {"ok": True, "said": "Nothing dropped when a plug moved."}))

    def test_other_marks_are_not_the_cases_business(self):
        _, seen = self.mark({"key": "wire_plug", "result": "pass", "detail": "The plug agrees."})
        self.assertEqual([x[0] for x in seen], ["mark"])

    def test_the_simulators_result_never_counts(self):
        out, seen = self.mark({"key": "wire_wiggle", "result": "pass"}, sim=True)
        self.assertFalse(out["ok"])
        self.assertEqual(seen, [])

    def test_the_case_log_takes_the_line(self):
        self.assertIn("wiggle", caselog.KINDS)
        self.assertLess(caselog.KINDS.index("netcheck"), caselog.KINDS.index("wiggle"))

    def test_it_is_laid_on_the_checks_when_the_problem_is_read(self):
        src = Path(server.__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
        body = src[src.index("def api_diagnose(sid):"):src.index("def _last_runs_seen(ev):")]
        self.assertIn("diagnose.add_wiggle(ev, _wiggle_found(), _open_fixes(sid), time.time(), _last_fix())", body)
        self.assertLess(body.index("diagnose.add_runs("), body.index("diagnose.add_wiggle("), "after the tool's own answers")


class TheWiringTab(unittest.TestCase):
    def test_only_a_whole_test_on_a_live_robot_is_marked(self):
        fin = WIRING[WIRING.index("  function finishWiggle(completed) {"):]
        fin = fin[:fin.index("\n  }\n")]
        self.assertIn("if (!wig.practice && completed && wig.live) {", fin)
        self.assertEqual(fin.count("HowTo.mark("), 1)

    def test_its_words_say_how_many_more_it_found(self):
        self.assertIn('const bads = extra.filter(f => f.level === "error" || f.level === "warn"), bad = bads[0];', WIRING)
        self.assertIn('HowTo.mark("wiring", "wire_wiggle", !bad, bad ? `${bad.title}${bads.length > 1 ? `, and ${bads.length - 1} more finding${bads.length > 2 ? "s" : ""}` : ""}` '
                      ': "Nothing dropped when a plug moved.");', WIRING)


class ThePage(unittest.TestCase):
    def test_it_is_said_as_the_wiggle_tests_own_finding(self):
        self.assertIn('wiggle: "The Wiggle test just found:"', JS)
        yes = next(x for x in JS.split("\n") if 'k.suggest === "yes" && WHO_SAYS[k.suggest_by]' in x)
        self.assertIn("<span>Press Yes if you agree.</span>", yes)
        no = next(x for x in JS.split("\n") if x.lstrip().startswith('if (k.suggest === "no") return'))
        self.assertIn("WHO_SAYS[k.suggest_by]", no)
        # On the Fix step its words stay and the hint to press No goes: the plug to reseat is named.
        self.assertIn('${fixing ? "" : "<span>Press No if you agree.</span>"}', no)

    def test_one_from_before_the_fix_says_to_run_it_again(self):
        line = next(x for x in JS.split("\n") if x.lstrip().startswith("if (k.wiggle_before) return "))
        for part in ('data-tip="trouble.wiggle-before"', "<b>The last Wiggle test was made before ${theFix}.</b>",
                     "<span>Before the fix: ${esc(k.wiggle_before)}.</span>", "<span>Run it again: press Open Wiring: Wiggle test.</span>"):
            self.assertIn(part, line)
        # Not on the Fix step, where only what was found is shown; and after a finding of the tool's own.
        self.assertLess(JS.index('    if (fixing) return "";\n'), JS.index("if (k.wiggle_before) return "))
        self.assertLess(JS.index('if (k.suggest === "no") return'), JS.index("if (k.wiggle_before) return "))

    def test_the_button_it_names_is_the_checks_own(self):
        # "Open Wiring: Wiggle test" is the label the page makes from the action every such check carries.
        self.assertIn('wiring: "Wiring"', JS)
        self.assertIn("label = a.name ? `Open ${TAB_NAME[a.tab] || a.tab}: ${a.name}`", JS)
        self.assertEqual(D.WIGGLE_TEST["name"], "Wiggle test")

    def test_the_page_asks_again_when_the_tab_is_come_back_to(self):
        on = JS[JS.index('  App.on("tab", t => {'):]
        self.assertIn("refreshEvidence()", on[:on.index("\n  });\n")])

    def test_the_case_shows_the_line(self):
        at_ = JS.index('} else if (e.kind === "wiggle") {')
        line = JS[at_:JS.index('} else if (e.kind === "faults")', at_)]
        self.assertIn("text = `Ran the <b>Wiggle test</b>. ${esc(dot(e.said ||", line)
        self.assertIn('if (!e.ok) { mark = "\\u2715"; tone = "bad"; }', line)

    def test_it_has_its_tip(self):
        self.assertIn('"trouble.wiggle-before": ["The last Wiggle test was walked before a fix you marked done since: it found the plugs as they were then."', TIPS)


if __name__ == "__main__":
    unittest.main()
