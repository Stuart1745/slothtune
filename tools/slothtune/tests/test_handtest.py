"""The hand test and the straight check (web/handtest.js, decision 116), run in Node on recorded
frames: one corner at a time, the corner whose numbers moved is the corner that file drives."""

import json
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
NAMES = ["frontleft", "frontright", "backleft", "backright"]


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def run_js(body):
    """handtest.js with app.js's fmt, wrap180 and signed, then ``body``; returns what it prints."""
    app = read("app.js").splitlines()
    helpers = "\n".join(l for l in app if l.startswith(("const fmt", "const wrap180", "const signed")))
    js = helpers + "\n" + read("handtest.js") + "\n" + body
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class HandTestTest(unittest.TestCase):
    def frames(self, kinds, script, settle=True):
        """``script``: [(t, pos[4], steer[4])]; returns the results, the last prompt and done. With
        ``settle``, half a second of the first frame comes first: the test waits for still wheels."""
        if settle:
            t0, pos0, steer0 = script[0]
            script = [(t0 - 1, pos0, steer0), (t0 - 0.5, pos0, steer0)] + list(script)
        body = (f"const s = HandTest.create({json.dumps(NAMES)}, {json.dumps(kinds)});\n"
                f"for (const [t, pos, steer] of {json.dumps(script)}) HandTest.step(s, {{pos, steer}}, t);\n"
                "console.log(JSON.stringify({results: s.results, done: s.done, at: s.at, prompt: HandTest.prompt(s),"
                " summary: HandTest.summary(s), marks: HandTest.marks(s, 'wheel')}));")
        return run_js(body)

    def test_the_corner_rolled_moves_alone_and_the_right_way(self):
        z = [0, 0, 0, 0]
        r = self.frames(["wheel"], [(0, z, z), (1, [0.03, 0, 0, 0], z), (2, [0.06, 0, 0, 0], z)])
        self.assertEqual([(x["name"], x["state"], x["badge"]) for x in r["results"]], [("frontleft", "ok", "+2.4 in")])
        self.assertIn("rolled +2.4 in, the right way", r["results"][0]["text"])

    def test_another_corner_moving_is_a_swap_named_by_both_files(self):
        z = [0, 0, 0, 0]
        r = self.frames(["wheel"], [(0, z, z), (1, [0, 0.07, 0, 0], z)])
        x = r["results"][0]
        self.assertEqual((x["state"], x["mover"], x["badge"]), ("bad", "frontright", "FR moved"))
        self.assertIn("the drive IDs in frontleft.json and frontright.json are swapped", x["text"])

    def test_backwards_names_the_setting_to_flip(self):
        z = [0, 0, 0, 0]
        r = self.frames(["wheel"], [(0, z, z), (1, [-0.06, 0, 0, 0], z)])
        self.assertEqual(r["results"][0]["state"], "bad")
        self.assertIn("flip inverted.drive in frontleft.json", r["results"][0]["text"])

    def test_steering_counts_across_180(self):
        # 170° to -170° is +20° counter-clockwise, not -340°.
        a = [170, 0, 0, 0]
        r = self.frames(["steer"], [(0, [0] * 4, a), (1, [0] * 4, [-170, 0, 0, 0])])
        x = r["results"][0]
        self.assertEqual((x["state"], x["badge"]), ("ok", "+20°"))

    def test_nothing_moving_times_out_as_a_warning_then_moves_on(self):
        z = [0, 0, 0, 0]
        r = self.frames(["wheel"], [(0, z, z), (21, z, z), (23, z, z), (23.1, z, z), (23.6, z, z)])
        self.assertEqual(r["results"][0]["state"], "warn")
        self.assertIn("nothing moved in 20 s", r["results"][0]["text"])
        self.assertEqual(r["at"], 1, "after showing it, on to FR")
        self.assertIn("Roll FR", r["prompt"])

    def test_a_wheel_still_rolling_is_not_blamed_for_the_next_corner(self):
        # FL rolled, judged, and still rolling when FR's turn comes: the test waits for it to stop.
        r = self.frames(["wheel"], [(0, [0, 0, 0, 0], [0] * 4), (0.1, [0.06, 0, 0, 0], [0] * 4),
                                    (1.7, [0.12, 0, 0, 0], [0] * 4), (1.8, [0.14, 0, 0, 0], [0] * 4),
                                    (1.9, [0.16, 0, 0, 0], [0] * 4)])
        self.assertEqual(r["at"], 1)
        self.assertEqual(r["prompt"], "Let go: waiting for every wheel to stop.")
        self.assertEqual(len(r["results"]), 1, "nothing judged for FR while FL still rolls")

    def test_the_whole_run(self):
        z, script, t = [0.0] * 4, [], 0.0
        pos = [0.0] * 4
        for i in range(4):
            script += [(t, pos[:], z), (t + 0.5, pos[:], z)]   # still: the test takes its base
            t += 0.6
            pos[i] += 0.06
            script.append((t, pos[:], z))                     # that corner rolled: judged
            t += 1.6                                          # its verdict shows, then the next corner
        script.append((t, pos[:], z))
        r = self.frames(["wheel"], script, settle=False)
        self.assertTrue(r["done"])
        self.assertEqual([m["state"] for m in r["marks"]], ["ok"] * 4)
        self.assertEqual(r["summary"]["state"], "ok")

    def test_straight(self):
        r = run_js("console.log(JSON.stringify(HandTest.straight([0.4, -2.5, 179, NaN], "
                   + json.dumps(NAMES) + ")))")
        self.assertEqual([(m["state"], m["text"]) for m in r], [("ok", "+0.4°"), ("bad", "-2.5°"), ("bad", "+179°"), ("idle", "–")])
        self.assertIn("capture its offset again", r[1]["note"])
        self.assertIn("half a turn out", r[2]["note"])

    def test_thresholds_are_the_hand_checks(self):
        r = run_js("console.log(JSON.stringify([HandTest.WHEEL_M, HandTest.STEER_DEG, HandTest.STRAIGHT_DEG]))")
        self.assertEqual(r, [0.05, 20, 1])
        with open(os.path.join(os.path.dirname(WEB), "advisor.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn("min_travel=0.05", src)
        self.assertIn("min_travel=20", src)


class PageTest(unittest.TestCase):
    def test_scripts_load_before_live(self):
        page = read("index.html")
        self.assertLess(page.index('src="handtest.js"'), page.index('src="robotview.js"'))
        self.assertLess(page.index('src="robotview.js"'), page.index('src="live.js"'))


if __name__ == "__main__":
    unittest.main()
