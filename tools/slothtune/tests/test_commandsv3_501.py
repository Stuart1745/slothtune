"""Decision 501: the timeline reads the Commands v3 (2027) scheduler, which logs itself.

Made-up snapshots with the message's published field numbers. The reader was also checked by hand on the
example log its authors put on AdvantageScope's pull request 565 (164 commands, four levels deep), which is
not kept here: it is theirs, and 2 MB.
"""

import os
import tempfile
import unittest

from slothtune import activity as A, commandsv3 as V, logsummary as L
from slothtune.tests.test_y2027 import pb


def cmd(i, name, parent=None, needs=(), default=False):
    return pb(2, pb(1, i) + (pb(2, parent) if parent is not None else b"") + pb(3, name)
              + b"".join(pb(5, pb(1, n)) for n in needs) + (pb(8, 1) if default else b""))


IDLE = cmd(1, "Drive.Idle", needs=("Drive",), default=True)
SCORE = [cmd(2, "Score", needs=("Drive", "Arm")), cmd(3, "Raise", 2, ("Arm",)), cmd(4, "Wait", 2)]
SNAPS = [(0.0, b""), (1.0, IDLE), (1.02, IDLE), (3.0, b"".join(SCORE)), (4.0, SCORE[0] + SCORE[2]), (5.0, IDLE), (6.0, IDLE)]


class Lists(unittest.TestCase):
    def test_parents_first_only_when_it_changes(self):
        self.assertEqual(V.active(SNAPS), [
            (0.0, []), (1.0, ["Drive.Idle|Drive|default"]),
            (3.0, ["Score|Drive,Arm|", "Score/Raise|Arm|", "Score/Wait||"]),
            (4.0, ["Score|Drive,Arm|", "Score/Wait||"]), (5.0, ["Drive.Idle|Drive|default"])])

    def test_a_child_listed_before_its_parent(self):
        got = V.active([(0, SCORE[1] + SCORE[0])])
        self.assertEqual(got, [(0, ["Score|Drive,Arm|", "Score/Raise|Arm|"])])

    def test_one_that_started_again_is_a_new_one(self):
        blocks, _ = A.command_blocks({A.ACTIVE: V.active([(0, cmd(5, "Shoot")), (2, cmd(6, "Shoot")), (3, b"")])}, 4)
        self.assertEqual([(b["label"], b["t0"], b["t1"]) for b in blocks], [("Shoot", 0, 2), ("Shoot", 2, 3)])

    def test_two_with_one_name_are_two(self):
        self.assertEqual(V.active([(0, cmd(5, "Wait") + cmd(6, "Wait"))]), [(0, ["Wait||", "Wait#2||"])])

    def test_names_that_would_break_the_path(self):
        self.assertEqual(V.active([(0, cmd(5, "A/B|C", needs=("x,y",)) + cmd(6, " "))]), [(0, ["A-B-C|x-y|", "Command||"])])

    def test_a_parent_that_is_gone_or_goes_round_is_a_top_level_command(self):
        self.assertEqual(V.active([(0, cmd(5, "Kid", 99))]), [(0, ["Kid||"])])
        self.assertEqual(len(V.active([(0, cmd(5, "A", 6) + cmd(6, "B", 5) + cmd(7, "C", 7))])[0][1]), 3)

    def test_a_damaged_snapshot_is_skipped(self):
        whole = b"".join(SCORE)
        for n in range(len(whole)):
            V.active([(0, whole[:n])])
        self.assertEqual(V.active([(0, whole[:-1]), (1, IDLE)])[-1], (1, ["Drive.Idle|Drive|default"]))

    def test_the_copy_with_the_commands_in_it(self):
        """In the example log the logged copy is all empty snapshots and NetworkTables' has the commands."""
        empty = [(t / 50, pb(4, 1)) for t in range(3)]
        self.assertEqual(V.pick({"/Robot/scheduler": empty, "NT:/Robot/scheduler": SNAPS}), SNAPS)
        self.assertEqual(V.pick({}), [])


class Log(unittest.TestCase):
    def read(self, own=None, snaps=SNAPS, plain=False):
        from wpiutil import DataLogWriter
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.wpilog")
            log = DataLogWriter(path)
            e = log.start("NT:/Robot/scheduler", V.TYPE, "", 1)
            if not plain:
                log.appendBoolean(log.start("/DriverStation/Enabled", "boolean", "", 1), True, 1)
            for t, b in snaps:
                log.appendRaw(e, b, int(t * 1e6) + 1)
            if own:
                log.appendStringArray(log.start(A.ACTIVE, "string[]", "", 1), own, 1)
            log.flush()
            log.stop()
            s = L.read(path)
            return s, A.read(s)

    def test_the_timeline_draws_them(self):
        s, d = self.read()
        self.assertTrue(s.commands_v3)
        self.assertTrue(d["commands"]["logged"])
        self.assertEqual([(b["label"], b["depth"], b["kinds"], b["needs"]) for b in d["commands"]["blocks"]],
                         [("Drive.Idle", 0, ["default"], ["Drive"]), ("Score", 0, [], ["Drive", "Arm"]),
                          ("Score > Raise", 1, [], ["Arm"]), ("Score > Wait", 1, [], []),
                          ("Drive.Idle", 0, ["default"], ["Drive"])])
        self.assertTrue(any(c.startswith("How each command ended") for c in d["cant_see"]))
        self.assertFalse(any(c.startswith("Which commands were running") for c in d["cant_see"]))

    def test_sloth_tunes_own_list_comes_first(self):
        s, d = self.read(own=["Mine||"])
        self.assertFalse(s.commands_v3)
        self.assertEqual([b["label"] for b in d["commands"]["blocks"]], ["Mine"])

    def test_a_scheduler_that_never_ran_anything_is_no_list(self):
        s, d = self.read(snaps=[(0, b""), (1, b"")])
        self.assertNotIn(A.ACTIVE, s)
        self.assertTrue(any(c.startswith("Which commands were running") for c in d["cant_see"]))

    def test_wpilibs_own_log_starts_at_its_first_snapshot(self):
        s, d = self.read(snaps=[(t + 76000, b) for t, b in SNAPS], plain=True)
        self.assertEqual((s[A.ACTIVE][0][0], d["end"]), (0.0, 5.0))
        self.assertIn("When the robot was enabled: this log doesn't say.", d["cant_see"])

    def test_the_two_modules_name_one_key(self):
        self.assertEqual(V.ACTIVE, A.ACTIVE)


if __name__ == "__main__":
    unittest.main()
