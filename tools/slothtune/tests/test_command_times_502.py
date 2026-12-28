"""Decision 502: how much of the loop each command used, by the Commands v3 (2027) scheduler's own timing.

A command's time is its own work, but in the loop a child starts in the child runs inside its parent
(WPILib's Scheduler.java), so that first time is in both and is taken out of the parent's.
"""

import math
import struct
import unittest

from slothtune import activity as A, commandsv3 as V, logsummary as L
from slothtune.tests.test_y2027 import pb, pb_varint


def dbl(num, v):
    return pb_varint(num << 3 | 1) + struct.pack("<d", v)


def cmd(i, name, ms, parent=None):
    return pb(2, pb(1, i) + (pb(2, parent) if parent is not None else b"") + pb(3, name) + dbl(6, ms))


def snap(ms, *cmds):
    return b"".join(cmds) + dbl(3, ms)


START = [(0.00, snap(0.1)),
         (0.02, snap(6.0, cmd(1, "Score", 5.0), cmd(2, "Raise", 4.0, 1), cmd(3, "Plan", 3.0, 2))),
         (0.04, snap(3.5, cmd(1, "Score", 0.5), cmd(2, "Raise", 1.0, 1), cmd(3, "Plan", 1.5, 2)))]


def rows(t):
    return {r["label"]: (r["loops"], r["mean_ms"], r["max_ms"], r["max_at"]) for r in t["rows"]}


class Times(unittest.TestCase):
    def test_a_childs_first_loop_is_not_its_parents(self):
        t = V.times(V.read(START)[1])
        self.assertEqual(rows(t), {"Score > Raise > Plan": (2, 2.25, 3.0, 0.02), "Score": (2, 0.75, 1.0, 0.02),
                                   "Score > Raise": (2, 1.0, 1.0, 0.02)})
        self.assertEqual(t["rows"][0]["label"], "Score > Raise > Plan", "the slowest loop comes first")
        self.assertEqual((t["max_ms"], t["slow"]), (6.0, []))

    def test_the_lists_are_as_before(self):
        self.assertEqual(V.read(START)[0], V.active(START))

    def test_one_already_running_as_the_log_begins_keeps_its_time(self):
        self.assertEqual(rows(V.times(V.read(START[1:2])[1]))["Score"][2], 5.0)

    def test_a_loop_the_commands_made_late(self):
        t = V.times(V.read([(1, snap(34.0, cmd(1, "Auto", 28.0), cmd(2, "Drive", 0.2)))])[1])
        self.assertEqual(t["slow"], [{"t": 1, "ms": 34.0, "top": [["Auto", 28.0]], "rest_ms": 5.8}])

    def test_times_it_never_took(self):
        """-1 before a first run, and numbers that are not times."""
        for bad in (-1.0, math.nan, math.inf):
            self.assertIsNone(V.times(V.read([(0, snap(bad, cmd(1, "A", bad)))])[1]))
        whole = START[1][1]
        for n in range(len(whole)):
            V.times(V.read([(0, whole[:n])])[1])

    def test_no_times_in_the_log(self):
        self.assertIsNone(V.times(V.read([(0, pb(2, pb(1, 1) + pb(3, "A")))])[1]))


def series(snaps, enabled=True):
    lists, loops = V.read(snaps)
    s = L.Series({A.ACTIVE: lists, V.TIME: [(t, ms) for t, ms, _ in loops], "/DriverStation/Enabled": [(0, enabled)]})
    s.commands_v3, s.command_times = True, V.times(loops)
    return s


class Defaults(unittest.TestCase):
    def test_a_default_commands_steps_are_the_default_too(self):
        """Decision 504: they stayed on the timeline with "Hide default commands" ticked."""
        s = L.Series({A.ACTIVE: [(0, ["Idle|Arm|default", "Idle/Stop|Wrist|", "Idle/Stop/Hold||", "Score||", "Score/Up||"])],
                      "/DriverStation/Enabled": [(0, True), (9, False)]})
        d = A.read(s)
        self.assertEqual({b["label"]: b["idle"] for b in d["commands"]["blocks"]},
                         {"Idle": True, "Idle > Stop": True, "Idle > Stop > Hold": True, "Score": False, "Score > Up": False})
        near = A.near(1, A.command_blocks(s, 9)[0], [])
        self.assertEqual((near["commands"], near["defaults"]), (["Score > Up"], ["Idle > Stop > Hold"]))


class Timeline(unittest.TestCase):
    SLOW = [(1.0, snap(34.0, cmd(1, "Auto", 28.0))), (1.5, snap(41.0, cmd(1, "Auto", 39.0))), (9.0, snap(25.0))]

    def test_marks_name_the_command(self):
        got = A.slow_marks(series(self.SLOW), [(0, 5, "teleop"), (5, 10, "disabled")])
        self.assertEqual([(m["t"], m["n"], m["level"], m["text"]) for m in got], [
            (1.0, 2, "warn", "The commands took 41 ms of a 20 ms loop: 39 ms in Auto"),
            (9.0, 1, "info", "The commands took 25 ms of a 20 ms loop: 25 ms outside any command (triggers and what runs beside them)")])
        self.assertNotIn("ms", got[0])

    def test_the_read_has_the_row_the_table_and_the_marks(self):
        d = A.read(series(self.SLOW))
        self.assertEqual([s["key"] for s in d["strips"]], ["cmdms"])
        self.assertEqual(d["commands"]["times"]["rows"][0]["label"], "Auto")
        self.assertTrue(any(m["kind"] == "slow_command" for m in d["marks"]))

    def test_a_2026_log_has_none_of_it(self):
        d = A.read(L.Series({A.ACTIVE: [(0, ["Auto||"])], "/DriverStation/Enabled": [(0, True)]}))
        self.assertIsNone(d["commands"]["times"])
        self.assertEqual(d["strips"], [])
        self.assertFalse(any(m["kind"] == "slow_command" for m in d["marks"]))

    def test_the_scheduler_key_is_the_strips(self):
        self.assertIn((V.TIME,), [s[3] for s in A.STRIPS])


if __name__ == "__main__":
    unittest.main()
