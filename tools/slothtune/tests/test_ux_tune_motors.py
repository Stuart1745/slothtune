"""Decisions 142-144 on the Tune and Motors tabs: the gain boxes keep the keyboard focus through the
page's repaints (142), a drive gain per m/s also reads per ft/s (143), and the thermal override needs a
motor picked and a confirmation naming it and the seconds (144)."""

import os
import re
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class GainsKeepFocus(unittest.TestCase):
    def test_the_boxes_are_rebuilt_only_when_they_change(self):
        src = read("tune.js")
        body = src[src.index("function paintGains()"):src.index("function perFps(")]
        self.assertIn("box._keys !== keys", body)
        # The one innerHTML that builds the boxes sits inside that guard.
        build = body.index("box.innerHTML = fs.map(")
        self.assertLess(body.index("if (box._keys !== keys)"), build)
        self.assertIn("inp !== document.activeElement", body, "never overwrite the box that has the focus")


class GainsPerFootPerSecond(unittest.TestCase):
    @unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
    def test_a_gain_per_m_s_reads_per_ft_s(self):
        js = read("units.js") + "\nconsole.log(JSON.stringify([U.perFps(2.438), U.perFps(1), U.perFps(0)]));"
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30, check=True).stdout
        kv, one, zero = [float(x) for x in out.strip()[1:-1].split(",")]
        self.assertAlmostEqual(kv, 2.438 * 0.3048, places=12)   # 0.743 V per ft/s
        self.assertAlmostEqual(one, 0.3048, places=12)
        self.assertEqual(zero, 0)

    def test_every_per_m_s_gain_names_its_ft_s_words(self):
        src = read("tune.js")
        # UX 154: each PID line now leads with what the gain does; the units after it are unchanged.
        for mps, fps in (("pulls to the target: output per m/s off", "per ft/s"), ("fixes a miss that stays: per m/s off, each ms", "per ft/s, each ms"),
                         ("brakes the swing: per m/s changed in 1 ms", "per ft/s change in 1 ms"),
                         # Decision 160: the feedforward lines lead with what the gain does too.
                         ("holds a speed: V per m/s", "V per ft/s"), ("speeds it up: V per m/s²", "V per ft/s²")):
            self.assertRegex(src, re.escape(f'"{mps}", "{fps}"]'), mps)
        cfg = read("config.js")
        self.assertIn("U.perFps(s.kv_nominal)", cfg)
        self.assertIn("V per ft/s", cfg)


class OverrideIsDeliberate(unittest.TestCase):
    def test_no_motor_is_picked_and_the_button_waits(self):
        src = read("motors.js")
        self.assertIn('<option value="" selected disabled>Pick a motor</option><option value="ALL">Every motor</option>', src)
        self.assertRegex(src, r'<button id="ovr-go" class="btn danger"[^>]*\bdisabled>')
        self.assertIn('$("#ovr-go", root).disabled = !$("#ovr-name", root).value', src)

    def test_it_asks_by_name_and_seconds_and_cancel_stays_one_click(self):
        src = read("motors.js")
        self.assertIn("if (await confirmOverride(name, secs)) override(secs);  // needs-library: #ovr-go", src)
        self.assertIn("Keep ${esc(who)} running past ${whose} heat shutoff for ${secs} s?", src)
        self.assertIn('$("#ovr-cancel", root).onclick = () => override(0);', src)

    def test_the_danger_style_keeps_its_fill_on_hover(self):
        css = read("style.css")
        self.assertIn(".btn.danger { background: var(--bad); color: var(--on-state);", css)
        self.assertIn('.btn:not(.primary):not(.danger):not(.moves):not([aria-pressed="true"]):hover:not(:disabled)', css)  # decision 154: .moves too


if __name__ == "__main__":
    unittest.main()
