"""Decision 625: a long log's timeline is as fine as a short one's, and opens on the driving."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from slothtune import activity as A
from slothtune import dslog as D
from slothtune.tests.test_dslog import dslog_bytes, record

WEB = Path(__file__).resolve().parents[1] / "web"
WAIT = 25000            # records of 20 ms: 500 s


def node(expr):
    src = (WEB / "timeline.js").read_text(encoding="utf-8")
    js = src + f"\nconsole.log(JSON.stringify({expr}));"
    out = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr[-1500:])
    return json.loads(out.stdout)


class Points(unittest.TestCase):
    def test_a_point_is_a_tenth_of_a_second_until_twenty_minutes(self):
        self.assertEqual(A.points(20), 1500)
        self.assertEqual(A.points(150), 1500)
        self.assertEqual(A.points(600), 6000)
        self.assertEqual(A.points(1200), 12000)
        self.assertEqual(A.points(7200), 12000, "a robot left on all evening is not a file of a megabyte")

    def test_two_dips_half_a_second_apart_stay_two(self):
        drive = [record("teleop", volts=6.4 if i in range(500, 510) or i in range(535, 545) else 11.5) for i in range(1500)]
        log = D.read_dslog(dslog_bytes([record("disabled")] * WAIT + drive + [record("disabled")] * WAIT))
        with mock.patch.object(D, "test_windows", return_value=[]):
            d = A.read_ds(log, (), "a session")
        volts = next(s for s in d["strips"] if s["key"] == "battery")["values"]
        self.assertEqual(len(volts), d["buckets"])
        self.assertGreater(d["buckets"], 10000)
        low = [v is not None and v < 7 for v in volts]
        self.assertEqual(sum(b and not a for a, b in zip([False] + low, low)), 2)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Page(unittest.TestCase):
    def test_a_log_that_is_mostly_waiting_opens_on_the_driving(self):
        ph = [[0, 500, "disabled"], [500, 515, "auto"], [515, 518, "disabled"], [518, 650, "teleop"], [650, 1000, "disabled"]]
        self.assertEqual(node(f"Timeline.driving({json.dumps(ph)}, 1000)"), [495, 655])

    def test_any_other_log_opens_whole(self):
        match = [[0, 5, "disabled"], [5, 160, "teleop"], [160, 170, "disabled"]]
        self.assertIsNone(node(f"Timeline.driving({json.dumps(match)}, 170)"))
        self.assertIsNone(node('Timeline.driving([[0, 900, "disabled"]], 900)'), "never enabled")
        self.assertIsNone(node("Timeline.driving([], 900)"))

    def test_the_view_stays_inside_the_log(self):
        self.assertEqual(node('Timeline.driving([[0, 2, "disabled"], [2, 30, "teleop"], [30, 300, "disabled"]], 300)'), [0, 35])

    def test_drawing_a_long_stretch_keeps_a_dip_a_spike_and_a_hole(self):
        got = node("""(() => {
          const v = Array(12000).fill(12); v[7001] = 6; v[3003] = 40;
          for (let i = 9000; i < 9100; i++) v[i] = null;
          const lo = Timeline.thin(v, 0, 12000, true), hi = Timeline.thin(v, 0, 12000, false);
          return [lo.length, Math.min(...lo.map(p => p[1] ?? 99)), Math.max(...hi.map(p => p[1] ?? 0)), lo.some(p => p[1] === null)];
        })()""")
        self.assertEqual(got, [1500, 6, 40, True])

    def test_a_short_stretch_is_drawn_point_for_point(self):
        self.assertEqual(node("Timeline.thin([1, 2, null, 4], 1, 4, true)"), [[1.5, 2], [2.5, None], [3.5, 4]])


if __name__ == "__main__":
    unittest.main()
