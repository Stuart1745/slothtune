"""Decision 328 (Stuart 12-18): Systems' graph gets the "on target" strip, by the band its report
judges settling with: 2% of the move for a position, 3% of the speed for a speed."""
import json
import os
import re
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


def strip_fn():
    src = read("systems.js")
    m = re.search(r"  function onTargetStrip\(s, t, goal, actual\) \{.*?\n  \}\n", src, re.S)
    return m.group(0)


class OnTargetStripTest(unittest.TestCase):
    def test_the_same_band_as_the_report(self):
        py = open(os.path.join(os.path.dirname(WEB), "systems.py"), encoding="utf-8").read()
        self.assertIn("band = 0.02 * abs(step) if positional else 0.03 * abs(g or step)", py)
        fn = strip_fn()
        self.assertIn("band = pos ? 0.02 * Math.abs(step) : 0.03 * Math.abs(gi || step);", fn)
        self.assertIn("strips: onTargetStrip(s, t, goal, actual)", read("systems.js"))

    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_green_only_inside_the_band(self):
        js = ("const positional = s => s.pos;\n" + strip_fn() + """
const t = [0, 1, 2, 3, 4, 5];
// A position move from 0 to 10: band 0.2. Then a speed of 100: band 3.
const a = onTargetStrip({ name: "Arm", pos: true }, t, [10, 10, 10, 10, 10, 10], [0, 5, 9.7, 9.85, 10.1, 10.3])[0].on;
const b = onTargetStrip({ name: "Shooter", pos: false }, t, [100, 100, 100, 100, 100, 100], [0, 90, 96, 98, 101, 104])[0].on;
const none = onTargetStrip({ name: "X", pos: true }, [], [], []);
console.log(JSON.stringify({ a, b, none }));""")
        out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["a"], [False, False, False, True, True, False])
        self.assertEqual(out["b"], [False, False, False, True, True, False])
        self.assertEqual(out["none"], [])


if __name__ == "__main__":
    unittest.main()
