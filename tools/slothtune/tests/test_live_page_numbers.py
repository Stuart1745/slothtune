"""The Live tab's numbers: angles wrap like analysis.wrap180 (decision 114: the gap between the
steering motor encoder and the absolute encoder read -360° when they agreed), and the speed arrows
show the monitor's own verdicts rather than thresholds of their own."""

import os
import re
import shutil
import subprocess
import unittest

from slothtune import analysis

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class Wrap180Test(unittest.TestCase):
    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_the_page_wraps_like_python(self):
        line = next(l for l in read("app.js").splitlines() if l.startswith("const wrap180"))
        cases = [10 - 730, 0, 179.5, 180, -180, 181, -181, 540, -540, 725.25, -1000.5, 359.9]
        js = line + "\nconsole.log(JSON.stringify([" + ",".join(f"wrap180({c})" for c in cases) + "]));"
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout
        got = [float(x) for x in out.strip()[1:-1].split(",")]
        for c, g in zip(cases, got):
            self.assertAlmostEqual(g, analysis.wrap180(c), places=9, msg=c)
        self.assertEqual(got[0], 0, "steering at 10° with its motor encoder at 730°: no gap")

    def test_no_angle_is_wrapped_with_a_bare_percent(self):
        for name in os.listdir(WEB):
            if name.endswith(".js") and name != "app.js":
                self.assertNotRegex(read(name), r"\)\s*%\s*360\)\s*-\s*180", name)


class SpeedArrowsTest(unittest.TestCase):
    def test_the_arrows_show_the_monitors_verdicts(self):
        src = read("live.js")
        self.assertIn('rules.has("drive_backwards")', src)
        self.assertIn('rules.has("drive_lagging")', src)
        self.assertIsNone(re.search(r"> 0\.25\)", src), "a lag threshold of the page's own")


if __name__ == "__main__":
    unittest.main()
