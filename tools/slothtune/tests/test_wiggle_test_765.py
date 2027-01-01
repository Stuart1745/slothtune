"""Decision 765: a check that asks for a wiggle of the plugs runs the Wiring tab's Wiggle test.

Two checks said "Wiggle the Powerpoles and CAN plugs while someone watches the Live view" and had no button.
They ask whether every SPARK stays on CAN "with no resets", and a person watching the Live view cannot see a
reset: a SPARK that loses power for an instant is back before the eye finds its row. The Wiring tab has a tool
made for this. Its Wiggle test steps along the CAN cable a link at a time, then each controller's power
leads, then the main power, and watches every controller for a drop-out, a restart and a low supply, so the
step where something happens names the plug. The CAN problem's own check already sent people there.

Both checks now say to run it and have the button that opens it, as that one does."""

import unittest
from pathlib import Path

from slothtune import diagnose as D

WEB = Path(__file__).resolve().parent.parent / "web"
WIRING = (WEB / "wiring.js").read_text(encoding="utf-8").replace("\r\n", "\n")
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
TWO = (("jerky", "Wiggle test clean"), ("cuts_out", "Wiggle test clean"))


def named(sid, short):
    return next(c for c in D.BY_ID[sid]["checks"] if c.get("short") == short)


class TheChecks(unittest.TestCase):
    def test_both_say_to_run_the_wiggle_test(self):
        for sid, short in TWO:
            c = named(sid, short)
            self.assertEqual(c["how"], D.WIGGLE_HOW, sid)
            self.assertTrue(c["how"].startswith("Run the Wiring tab's Wiggle test. "), sid)
            self.assertEqual(c["where"], D.DISABLED, "hands are in the robot: it is on and disabled")

    def test_both_have_the_button_that_opens_it(self):
        for sid, short in TWO:
            a = named(sid, short)["action"]
            self.assertEqual((a["type"], a["tab"], a["panel"], a["name"]), ("tab", "wiring", "w-wiggle", "Wiggle test"), sid)
            self.assertIsNot(a, D.WIGGLE_TEST, "its own copy: a change to one check's button is not a change to the other's")
        self.assertIsNot(named(*TWO[0])["action"], named(*TWO[1])["action"])

    def test_they_still_read_the_flags_the_robot_raises(self):
        self.assertEqual(named("jerky", "Wiggle test clean")["auto"], {"monitor": ["faults", "module_off_can"]})
        self.assertEqual(named("cuts_out", "Wiggle test clean")["auto"], {"monitor": ["faults"]})

    def test_the_can_problems_check_opens_the_same_place(self):
        a = named("can_errors", "Wiggle test finds no blink")["action"]
        self.assertEqual((a["tab"], a["panel"], a["name"]), ("wiring", "w-wiggle", "Wiggle test"))

    def test_no_check_asks_a_person_to_wiggle_and_watch_the_live_view(self):
        for s in D.SYMPTOMS:
            for c in s["checks"]:
                how = c["how"]
                self.assertFalse("iggle" in how and "watches the Live view" in how, (s["id"], c.get("short")))

    def test_the_words_fit_the_rules_for_a_how_to(self):
        first, second = D.WIGGLE_HOW.split(". ", 1)
        self.assertIn(first.split()[0].lower(), D.HOW_VERBS)
        self.assertLessEqual(len(second.split()), 30)


class TheTool(unittest.TestCase):
    """What the how-to promises is what the Wiggle test does."""

    def test_the_button_goes_to_the_wiggle_test_itself(self):
        self.assertIn('<div class="panel" id="w-wiggle">', WIRING)
        self.assertIn("if (a.panel) HowTo.go({ tab: a.tab, panel: a.panel }); else App.show(a.tab);", JS)
        self.assertIn("if (a.type === \"tab\") label = a.name ? `Open ${TAB_NAME[a.tab] || a.tab}: ${a.name}`", JS)

    def test_it_walks_a_cable_and_a_power_lead_at_a_time(self):
        steps = WIRING[WIRING.index("  function wiggleSteps(sweep) {"):WIRING.index("    return steps;\n")]
        for part in ('kind: "can", seg: [chain[i], chain[i + 1]]', 'kind: "power", dev: n', 'kind: "main"',
                     "wiggle the cable and both plugs between", "'s power leads, from ", "Main power: wiggle the battery leads"):
            self.assertIn(part, steps)

    def test_it_watches_every_controller_for_a_drop_and_a_restart(self):
        for part in ("if (b.present && !r.present) out.push(`${r.name} went off the CAN bus`);",
                     "if ((r.dropouts || 0) > (b.dropouts || 0)) out.push(`${r.name} dropped out`);",
                     "if ((r.resets || 0) > (b.resets || 0)) out.push(`${r.name} lost power and rebooted`);",
                     "if ((r.brownouts || 0) > (b.brownouts || 0)) out.push(`${r.name} saw low supply voltage`);"):
            self.assertIn(part, WIRING)

    def test_its_hands_are_in_a_disabled_robot(self):
        self.assertIn("Hands in the robot only while it is disabled.", (WEB / "tips.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
