"""Decision 767: what the Termination check made of the meter's readings comes back to the check that asked.

The CAN problem's fourth check asks for a meter across CAN High and CAN Low, robot off, and opens the Wiring
tab's Termination check, which takes the reading with the far terminator in and out and names the end that
is missing. Its verdict stayed on the Wiring tab: back on the check, the page knew nothing of it, and the
case had no line for it.

The Termination check marks a verdict for each CAN bus, and only when the readings add up to one. For
fifteen minutes the newest now speaks to the check, as the Wiggle test's does (decision 766): "The
Termination check just found: 60 ohms: correctly terminated. Press Yes if you agree.", or what it found and
"Press No if you agree." On the Fix step its words stay. Readings from before the check's fix suggest
nothing: the page says so and to measure again. The case being worked gets a line."""

import unittest
from pathlib import Path
from unittest import mock

from slothtune import caselog, progress, server, wiring
from slothtune import diagnose as D

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
WIRING = (WEB / "wiring.js").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")

NOW = 1_800_000_000.0
SHORT = "CAN reads 60 ohms, robot off"
FINE = {"ok": True, "said": "60 ohms: correctly terminated", "t": NOW - 60}
BAD = {"ok": False, "said": "118 ohms: one terminator missing", "t": NOW - 60}


def ev(sid="can_errors"):
    return {"id": sid, "checks": [{"short": c["short"]} for c in D.BY_ID[sid]["checks"]]}


AT = next(i for i, c in enumerate(D.BY_ID["can_errors"]["checks"]) if c["short"] == SHORT)


class TheAnswer(unittest.TestCase):
    def test_the_check_that_opens_the_termination_check(self):
        self.assertEqual(D.OHMS_CHECKS, {("can_errors", SHORT)})
        opens = {(s["id"], c["short"]) for s in D.SYMPTOMS for c in s["checks"] if (c.get("action") or {}).get("panel") == "w-ohms-panel"}
        self.assertEqual(opens, set(D.OHMS_CHECKS), "every check with that button, and no other")

    def test_sixty_ohms_suggests_yes_and_anything_else_no(self):
        c = D.add_ohms(ev(), FINE, {}, NOW)["checks"][AT]
        self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]), ("yes", "ohms", ["60 ohms: correctly terminated"]))
        got = D.add_ohms(ev(), BAD, {}, NOW)["checks"]
        self.assertEqual((got[AT]["suggest"], got[AT]["suggest_by"], got[AT]["evidence"]), ("no", "ohms", [BAD["said"]]))
        self.assertEqual(sum(1 for x in got if "suggest" in x), 1, "only the check that asked for the reading")

    def test_it_speaks_as_long_as_the_wiggle_test_does(self):
        self.assertEqual(D.TOOL_FRESH_S, 900.0)
        self.assertEqual(D.WIGGLE_FRESH_S, D.TOOL_FRESH_S)
        for age, speaks in ((0, True), (899, True), (901, False), (-30, False)):
            c = D.add_ohms(ev(), dict(FINE, t=NOW - age), {}, NOW)["checks"][AT]
            self.assertEqual("suggest" in c, speaks, age)

    def test_readings_from_before_the_fix_suggest_nothing(self):
        c = D.add_ohms(ev(), BAD, {AT: NOW - 30}, NOW)["checks"][AT]
        self.assertNotIn("suggest", c)
        self.assertEqual(c["ohms_before"], BAD["said"])
        c = D.add_ohms(ev(), FINE, {AT: NOW - 300}, NOW)["checks"][AT]
        self.assertEqual((c["suggest"], "ohms_before" in c), ("yes", False))

    def test_the_two_tools_keep_to_their_own_checks(self):
        got = D.add_wiggle(D.add_ohms(ev(), BAD, {}, NOW), {"ok": True, "said": "Nothing dropped when a plug moved", "t": NOW - 10}, {}, NOW)["checks"]
        by = {c["short"]: c.get("suggest_by") for c in got if c.get("suggest")}
        self.assertEqual(by, {SHORT: "ohms", "Wiggle test finds no blink": "wiggle"})
        self.assertEqual(D.add_ohms(ev("jerky"), BAD, {}, NOW), ev("jerky"))
        self.assertFalse(D.OHMS_CHECKS & D.WIGGLE_CHECKS)

    def test_an_answer_the_tool_already_has_stands(self):
        e = ev()
        e["checks"][AT].update(suggest="no", suggest_by="net", evidence=["a log's line"])
        self.assertEqual(D.add_ohms(e, FINE, {}, NOW)["checks"][AT]["suggest_by"], "net")

    def test_none_is_nothing(self):
        for found in (None, {}, dict(FINE, t=0)):
            self.assertEqual(D.add_ohms(ev(), found, {}, NOW), ev())


class _Project:
    name = "Robot"


class TheServer(unittest.TestCase):
    def found(self, prog):
        with mock.patch.object(server.S, "project", _Project()), mock.patch.object(progress, "load", lambda robot: dict(prog)):
            return server._ohms_found()

    def test_the_verdicts_words_are_the_termination_checks_own(self):
        for ohms, ok in ((60, True), (118, False), (41, False), (5, False), (900, False)):
            v = wiring.termination_verdict(float(ohms))
            got = self.found({"wire_ohms:rio": {"result": "pass" if v["level"] == "ok" else "fail", "when": "20261231-181500", "detail": v["title"]}})
            self.assertEqual((got["ok"], got["said"]), (ok, v["title"]), ohms)
            self.assertEqual(ok, v["level"] == "ok")

    def test_the_newest_bus_measured_speaks_and_is_named_when_there_are_two(self):
        prog = {"wire_ohms:rio": {"result": "pass", "when": "20261231-181500", "detail": "60 ohms: correctly terminated"},
                "wire_ohms:arm": {"result": "fail", "when": "20261231-181900", "detail": "118 ohms: one terminator missing"},
                "wire_wiggle": {"result": "pass", "when": "20261231-182500", "detail": "Nothing dropped when a plug moved."}}
        got = self.found(prog)
        self.assertEqual((got["ok"], got["said"]), (False, "On arm: 118 ohms: one terminator missing"))
        self.assertEqual(got["t"], progress.mark_time(prog["wire_ohms:arm"]))
        one = self.found({"wire_ohms:rio": prog["wire_ohms:rio"]})
        self.assertEqual(one["said"], "60 ohms: correctly terminated", "one bus: no need to say which")

    def test_an_older_mark_without_a_bus_still_speaks(self):
        self.assertEqual(self.found({"wire_ohms": {"result": "pass", "when": "20261231-181500", "detail": ""}})["said"],
                         "About 60 ohms: correctly terminated")

    def test_no_reading_is_nothing(self):
        self.assertIsNone(self.found({}))
        self.assertIsNone(self.found({"wire_ohms:rio": {"result": "pass"}}))
        self.assertIsNone(self.found({"wire_wiggle": {"result": "pass", "when": "20261231-181500"}}))
        with mock.patch.object(server.S, "project", None):
            self.assertIsNone(server._ohms_found())

    def mark(self, body):
        seen = []
        with mock.patch.object(server.S, "project", _Project()), mock.patch.object(server, "_in_sim", lambda: False), \
                mock.patch.object(progress, "update", lambda robot, changes: seen.append(("mark", sorted(changes)))), \
                mock.patch.object(server, "_case_add", lambda kind, **f: seen.append((kind, f)) or True):
            server.api_mark(body)
        return seen

    def test_the_case_being_worked_keeps_the_verdict(self):
        seen = self.mark({"key": "wire_ohms:rio", "result": "fail", "detail": BAD["said"]})
        self.assertEqual(seen, [("mark", ["wire_ohms:rio"]), ("ohms", {"ok": False, "said": BAD["said"]})])
        self.assertEqual(self.mark({"key": "wire_ohms", "result": "pass", "detail": FINE["said"]})[1], ("ohms", {"ok": True, "said": FINE["said"]}))
        self.assertEqual([x[0] for x in self.mark({"key": "wire_ohmsmeter", "result": "pass"})], ["mark"], "only that tool's key")
        self.assertIn("ohms", caselog.KINDS)

    def test_it_is_laid_on_the_checks_when_the_problem_is_read(self):
        src = Path(server.__file__).read_text(encoding="utf-8").replace("\r\n", "\n")
        body = src[src.index("def api_diagnose(sid):"):src.index("def _last_runs_seen(ev):")]
        self.assertIn("diagnose.add_ohms(ev, _ohms_found(), _open_fixes(sid), time.time(), _last_fix())", body)


class TheWiringTab(unittest.TestCase):
    def test_a_verdict_is_marked_for_its_bus_and_only_when_the_readings_add_up(self):
        self.assertIn('if (v.level !== "info" && v.kind !== "odd" && b) {\n      await HowTo.mark("wiring", "wire_ohms:" + b.name, v.level === "ok", v.title);', WIRING)


class ThePage(unittest.TestCase):
    def test_it_is_said_as_the_termination_checks_own_finding(self):
        self.assertIn('ohms: "The Termination check just found:"', JS)

    def test_readings_from_before_the_fix_say_to_measure_again(self):
        line = next(x for x in JS.split("\n") if x.lstrip().startswith("if (k.ohms_before) return "))
        for part in ('data-tip="trouble.ohms-before"', "<b>The last Termination check was made before ${theFix}.</b>",
                     "<span>Before the fix: ${esc(k.ohms_before)}.</span>", "<span>Measure again: press Open Wiring: Termination check.</span>"):
            self.assertIn(part, line)
        self.assertLess(JS.index('    if (fixing) return "";\n'), JS.index("if (k.ohms_before) return "))

    def test_the_button_it_names_is_the_checks_own(self):
        a = D.BY_ID["can_errors"]["checks"][AT]["action"]
        self.assertEqual((a["tab"], a["name"]), ("wiring", "Termination check"))

    def test_the_case_shows_the_line(self):
        at_ = JS.index('} else if (e.kind === "ohms") {')
        line = JS[at_:JS.index('} else if (e.kind === "faults")', at_)]
        self.assertIn("text = `Ran the <b>Termination check</b>. ${esc(dot(e.said ||", line)
        self.assertIn('if (!e.ok) { mark = "\\u2715"; tone = "bad"; }', line)

    def test_it_has_its_tip(self):
        self.assertIn('"trouble.ohms-before": ["The last Termination check was made before a fix you marked done since: its readings are of the bus as it was then."', TIPS)


if __name__ == "__main__":
    unittest.main()
