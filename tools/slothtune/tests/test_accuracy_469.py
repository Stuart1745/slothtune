"""Decisions 469 to 471: the Troubleshoot catalog, the network check and the config check say what
today's sources say (the radio maker's releases page, the 2026 game manual, REV's and PhotonVision's
documents, and what a SPARK did on a robot)."""

import os
import shutil
import tempfile
import unittest

from slothtune import diagnose, yagslcfg
from slothtune.robotrepo import ROBOTS, needs_robots

PEA = os.path.join(ROBOTS, "Peashooter")
FACTOR = ("modules/physicalproperties.json", ("conversionFactors", "angle", "factor"))


def every_check():
    for s in diagnose.SYMPTOMS:
        for c in s["checks"]:
            yield s["id"], c


def words(c):
    return " ".join(str(c.get(k) or "") for k in ("q", "how", "if_no", "fix", "short"))


class CatalogTest(unittest.TestCase):
    def test_the_radio_firmware_is_2026s(self):
        text = " ".join(words(c) for _, c in every_check())
        self.assertNotIn("1.3.0", text, "1.3.0 was 2025's minimum")
        self.assertIn("2.0.1 or newer", text)
        self.assertIn("2026 events required 2.0.0", text)

    def test_no_check_sends_anyone_to_steer_on_the_absolute_encoder(self):
        # 12-05: with YAGSL 2026 a SPARK refuses that switch, and without the library the code stops.
        for sid, c in every_check():
            self.assertNotIn("or steer on", words(c), (sid, c["short"]))
        said = [c for _, c in every_check() if "Don't steer on the absolute encoder yet: " in c["fix"]]
        self.assertEqual(len(said), 1, "one check says why")
        self.assertIn("0 to 1 turns", said[0]["fix"])

    def test_frame_isolation_is_the_manuals_number(self):
        c = next(c for _, c in every_check() if c["short"] == "Frame isolated, over 120 ohms")
        self.assertIn("more than 120 ohms", c["q"])
        self.assertIn("R611", c["fix"])
        self.assertNotIn("SPARK screwed", c["fix"], "a metal-cased motor controller may sit on the frame")

    def test_a_speed_sign_is_judged_on_the_floor(self):
        # On blocks a brushless motor's encoder always agrees with its own motor.
        signs = [(sid, c) for sid, c in every_check() if c["short"] == "Speed sign matches the command"]
        self.assertEqual(len(signs), 2)
        for sid, c in signs:
            self.assertEqual(c["where"], diagnose.FIELD, sid)
            self.assertIn("on the floor", c["q"], sid)
            self.assertEqual(c["auto"], {"monitor": ["drive_backwards"]}, sid)
            self.assertIn("On blocks this always reads fine", c["if_no"], sid)

    def test_yes_is_the_good_answer_for_heading_control(self):
        c = next(c for c in diagnose.BY_ID["wont_drive_straight"]["checks"] if c["short"] == "Holds heading under control")
        self.assertTrue(c["q"].endswith("does it hold its heading without spinning out?"), c["q"])

    def test_every_question_the_config_settles_is_a_real_check(self):
        # A reworded question once fell out of this list without a word.
        for sid, prefix in diagnose.SETTLED_BY_CONFIG:
            hits = [c for c in diagnose.BY_ID[sid]["checks"] if c["q"].startswith(prefix)]
            self.assertEqual(len(hits), 1, (sid, prefix))
            self.assertIn("lint", hits[0].get("auto") or {}, (sid, prefix))

    def test_a_question_with_no_measure_has_one_now(self):
        text = " ".join(c["q"] for _, c in every_check())
        for part in ("under 70 \u00b0C", "under 5% of packets lost", "trip time under 20 ms", "under 120 ms",
                     "no bald or glazed patches", "above the brownout voltage", "no more than 30% above"):
            self.assertIn(part, text)
        for vague in ("Is the drive kP gentle?", "stay cool", "stay healthy", "realistic?", "few lost packets"):
            self.assertNotIn(vague, text)

    def test_the_breaker_check_reads_the_current_budget(self):
        c = next(c for c in diagnose.BY_ID["cuts_out"]["checks"] if c["short"] == "Drive limits fit 120 A breaker")
        self.assertEqual(c["auto"]["lint"][:2], ["drive_current_over_traction", "brownout_budget"])
        ev = diagnose.evaluate("cuts_out", [{"id": "brownout_budget", "title": "A full-stick start could sag to 6.1 V"}])
        got = next(x for x in ev["checks"] if x["short"] == c["short"])
        self.assertEqual(got["auto_answer"], "no")
        self.assertEqual(got["evidence"], ["A full-stick start could sag to 6.1 V"])
        clean = next(x for x in diagnose.evaluate("cuts_out")["checks"] if x["short"] == c["short"])
        self.assertEqual(clean.get("suggest"), "yes")


class Factor360Test(unittest.TestCase):
    """Decision 471: the config check takes the 360 out; it used to ask for the setting a SPARK refuses."""

    def project(self, tmp, *edits):
        dst = os.path.join(tmp, "robot")
        if not os.path.isdir(dst):
            shutil.copytree(os.path.join(PEA, "src", "main", "deploy"), os.path.join(dst, "src", "main", "deploy"))
        if edits:
            yagslcfg.Project(dst).apply(list(edits))
        return yagslcfg.Project(dst)

    def found(self, p):
        return {f["id"]: f for f in yagslcfg.lint(p)}

    @needs_robots
    def test_the_fix_sets_the_factor_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertNotIn("steer_factor_360", self.found(self.project(tmp)))
            f = self.found(self.project(tmp, FACTOR + (360,)))["steer_factor_360"]
            self.assertEqual(f["level"], "error")
            self.assertEqual(f["fix"], {"kind": "edit", "file": FACTOR[0], "path": list(FACTOR[1]), "value": 0})
            self.assertNotIn('set it to "motor"', f["why"])
            p = self.project(tmp, (f["fix"]["file"], tuple(f["fix"]["path"]), f["fix"]["value"]))
            self.assertNotIn("steer_factor_360", self.found(p))

    @needs_robots
    def test_with_absolute_feedback_it_is_still_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self.project(tmp, FACTOR + (360,), ("slothtune.json", ("steerFeedback",), "absolute"))
            f = self.found(p)["steer_factor_360"]
            self.assertIn("refuses", f["why"])
            self.assertIn('set it to "motor"', f["why"])
            self.assertEqual(f["fix"]["value"], 0)

    @needs_robots
    def test_the_motor_encoder_finding_offers_auto_sync_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = self.found(self.project(tmp, ("slothtune.json", ("encoderAutoSync", "enabled"), False)))["steer_feedback"]
            self.assertEqual(f["fix"]["path"], ["encoderAutoSync", "enabled"])
            self.assertNotIn("or steer on", f["why"])
            self.assertIn("not an option on YAGSL 2026", f["why"])


if __name__ == "__main__":
    unittest.main()
