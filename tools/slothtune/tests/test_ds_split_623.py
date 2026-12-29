"""Decision 623: one run of the robot across two of the Driver Station's logs (dsjoin.py).

The Driver Station begins a new log each time it loses the robot for about two seconds, or the robot code
starts. In 48 real sessions no gap inside a log was longer than 2 s, and each of the 20 breaks between two of
them was one of three things: the robot code starting again (the roboRIO answering for 10 to 16 s with no
code, then the next log starting with the program), the link alone (2 s of silence, then the code already
running), or the roboRIO off and on. So a crash, a reboot or a lost link in the middle of a match was in the
log before the one everything read, and After the match said "no drops"."""

import os
import struct
import tempfile
import time
import unittest
from unittest import mock

from slothtune import activity as A, diagnose, dsjoin as J, dslog as D, postmatch as PM
from slothtune.tests.test_dslog import record
from slothtune.tests.test_ds_told_476 import RUNNING

T0 = 1_796_000_000
STARTING = "********** Robot program starting **********"


def recs(*parts):
    """``(seconds, mode)`` after each other, the battery moving a little as a real one does."""
    out = []
    for secs, mode in parts:
        still = mode == "still"
        out += [record(None if still else mode, volts=12.3 if still else (12.30, 12.34)[(i // 25) % 2])
                for i in range(int(round(secs / D.PERIOD)))]
    return out


def put(folder, at, parts, said=(), sim=False):
    """A session that began ``at`` seconds after T0. Returns its path."""
    lv = int(T0 + at - D.LV_EPOCH)
    name = os.path.join(folder, time.strftime("%Y_%m_%d %H_%M_%S %a", time.localtime(T0 + at)))
    rows = [record(m, volts=12.0) for s, m in parts for _ in range(int(s / D.PERIOD))] if sim else recs(*parts)
    with open(name + ".dslog", "wb") as fh:
        fh.write(struct.pack(">iqQ", 4, lv, 0) + b"".join(rows))
    out = struct.pack(">iqQ", 4, lv, 0)
    for t, text in said:
        raw = text.encode("utf-8")
        out += struct.pack(">qQi", lv + int(t), 0, len(raw)) + raw
    with open(name + ".dsevents", "wb") as fh:
        fh.write(out)
    return name + ".dslog"


class Split(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def code(self, said=(), mode="teleop"):
        """Driving, the code stops, the roboRIO answers for 13 s; the next log starts with the program."""
        a = put(self.dir, 0, [(5, "disabled"), (60, mode), (13, None)], said)
        b = put(self.dir, 78, [(15, None), (40, "teleop")], [(1, STARTING)])
        return a, b

    def rio(self):
        a = put(self.dir, 0, [(5, "disabled"), (60, "teleop"), (2, "still")])
        b = put(self.dir, 100, [(12, None), (40, "teleop")], [(1, STARTING)])
        return a, b

    def link(self, gap=40):
        a = put(self.dir, 0, [(5, "disabled"), (60, "teleop"), (2, "still")])
        b = put(self.dir, 67 + gap, [(40, "teleop")])
        return a, b


class Joins(Split):
    def kinds(self, dsl):
        return [(b["kind"], None if b["to"] is None else round((b["to"] - b["at"]) * D.PERIOD)) for b in J.read(dsl)[0]["breaks"]]

    def test_the_three_things_a_break_can_be(self):
        for make, want in ((self.code, ("code", 28)), (self.rio, ("rio", 47)), (self.link, ("link", 42))):
            with self.subTest(want[0]):
                a, b = make()
                self.assertEqual((J.before(b), J.before(a), J.head(b), J.chain(a)), (a, None, a, [a, b]))
                self.assertEqual(self.kinds(a), [want])
                for f in (a, b):
                    os.remove(f)

    def test_the_second_log_is_on_the_firsts_clock(self):
        a, _ = self.code()
        log, events = J.read(a)
        self.assertEqual(len({len(v) for k, v in log.items() if isinstance(v, list) and k != "breaks"}), 1)
        self.assertAlmostEqual(len(log["connected"]) * D.PERIOD, 78 + 55, delta=0.1)
        self.assertEqual([round(t) for t, x in events if D._PROGRAM_START in x], [79])
        self.assertFalse(any(log["connected"][int(66 / D.PERIOD):int(92 / D.PERIOD)]))
        self.assertTrue(all(log["enabled"][int(94 / D.PERIOD):]))

    def test_a_robot_that_was_not_being_driven_is_left_alone(self):
        """A deploy, a restart of the code and switching off between runs: every one of the real ones."""
        a, b = self.code(mode="disabled")
        self.assertEqual((J.before(b), J.chain(a), J.read(a)[0]["breaks"]), (None, [a], []))

    def test_not_a_battery_swap_a_while_later_nor_another_robot_nor_the_simulator(self):
        a, b = self.link(gap=J.JOIN_MAX_S + 5)
        self.assertIsNone(J.before(b))
        os.remove(b)
        b = put(self.dir, 90, [(40, "teleop")], sim=True)
        self.assertIsNone(J.before(b), "a simulator's battery reads one number")
        os.remove(b)
        b = put(self.dir, 90, [(40, "teleop")])
        with mock.patch.object(D, "_team", side_effect=[1745, 9990]):
            self.assertIsNone(J.before(b))
        with mock.patch.object(D, "_team", side_effect=[1745, None]):
            self.assertEqual(J.before(b), a)

    def test_code_that_crashes_again_as_it_starts_is_the_same_break(self):
        a = put(self.dir, 0, [(60, "teleop"), (13, None)])
        for i in range(3):
            put(self.dir, 73 + 15 * i, [(15, None)], [(1, STARTING)])
        self.assertEqual(self.kinds(a), [("code", None)])
        last = put(self.dir, 118, [(15, None), (20, "disabled")], [(1, STARTING)])
        self.assertEqual(self.kinds(a), [("code", 73)])
        self.assertEqual((J.head(last), len(J.chain(a))), (a, 5))

    def test_the_end_is_found_as_the_whole_read_finds_it(self):
        a, _ = self.rio()
        with open(a, "rb") as fh:
            log = D.read_dslog(fh.read())
        e = J._end(a)
        self.assertAlmostEqual(e["end"] - e["start"], len(log["connected"]) * D.PERIOD, places=6)
        self.assertTrue(e["driven"] and e["heard"] and e["real"])
        with open(a, "wb") as fh:
            fh.write(b"cut")
        self.assertIsNone(J._end(a))

    def test_a_match_log_is_laid_beside_only_its_own_part(self):
        a, b = self.code()
        log, _ = J.read(a, whole=False)
        self.assertEqual(sum(log["connected"][int(66 / D.PERIOD):]), 1, "up to the code being heard again")
        self.assertEqual(J.restarts(log), [{"at_s": 65.0, "kind": "code", "length_s": 28.0}])
        self.assertEqual(J.head(b, links_only=True), b, "the code started again: another match log")
        for f in (a, b):
            os.remove(f)
        a, b = self.link()
        self.assertEqual(J.head(b, links_only=True), a, "the match log ran on through it")
        self.assertGreater(sum(J.read(a, whole=False)[0]["connected"]), 90 / D.PERIOD)


class Said(Split):
    def last(self):
        with mock.patch.object(D, "find_first_ds_logs", return_value=[]):
            s = D.latest_summary([self.dir])
        return s, {c["id"]: c for c in D.checks(s)}

    def test_a_lost_link_is_a_drop_as_long_as_it_was(self):
        a, _ = self.link()
        s, by = self.last()
        self.assertEqual(s["name"], os.path.basename(a)[:-6])
        self.assertEqual([(d["at_s"], round(d["length_s"]), d["while_enabled"]) for d in s["drops"]], [(65.0, 42, True)])
        self.assertEqual(by["dslog-drops"]["level"], "fail")
        self.assertIn("about as long as a radio takes to restart", by["dslog-drops"]["why"])
        self.assertNotIn("dslog-rio-restart", by)
        self.assertNotIn("dslog-code-restart", by)

    def test_a_short_one_is_not_called_the_radio(self):
        self.link(gap=2)
        self.assertNotIn("takes to restart", self.last()[1]["dslog-drops"]["why"])

    def test_the_code_stopping_without_an_error(self):
        self.code()
        s, by = self.last()
        c = by["dslog-code-restart"]
        self.assertEqual(c["level"], "fail")
        for words in ("65 s in", "28 s before it reported again", "zero-gyro button", "default pick", "hs_err_pid"):
            self.assertIn(words, c["why"])
        self.assertEqual((s["drops"], [x for x in s["stalls"] if x["length_s"] > 1]), ([], []), "not a drop, nor a frozen loop")
        self.assertNotIn("dslog-crash", by)

    def test_a_printed_crash_is_the_one_line_and_says_what_it_cost(self):
        self.code([(65, RUNNING)])
        _, by = self.last()
        self.assertNotIn("dslog-code-restart", by)
        self.assertIn("The robot was enabled when the code stopped, 65 s into the session, and it was 28 s", by["dslog-crash"]["why"])
        self.assertIn("zero-gyro button", by["dslog-crash"]["why"])

    def test_a_crash_long_before_is_not_that_stop(self):
        self.code([(20, RUNNING)])
        self.assertLessEqual({"dslog-crash", "dslog-code-restart"}, set(self.last()[1]))

    def test_the_roborio_restarting(self):
        self.rio()
        c = self.last()[1]["dslog-rio-restart"]
        self.assertEqual(c["level"], "fail")
        self.assertIn("lost its power or rebooted", c["why"])
        self.assertIn("47 s before it reported again", c["why"])

    def test_troubleshoot_takes_each_to_the_checks_it_answers(self):
        for cid, wants in (("dslog-code-restart", [("field_relative_wrong", "Robot code never restarted"), ("cuts_out", "Robot code kept running")]),
                           ("dslog-rio-restart", [("field_relative_wrong", "Robot code never restarted"), ("cuts_out", "SB50 latched, lugs tight"),
                                                  ("hit_wall", "roboRIO, radio power held")])):
            net = {"checks": [{"id": cid, "level": "fail", "title": "It restarted"}]}
            for sid, short in wants:
                c = next(x for x in diagnose.evaluate(sid, net=net)["checks"] if x["short"] == short)
                self.assertEqual((c["evidence"], c.get("auto_answer")), (["It restarted"], "no"), (cid, sid))

    def test_the_timeline_has_it_and_the_rest_of_the_run(self):
        a, _ = self.code()
        out = A.read_ds_file(a, None, None)
        self.assertGreater(out["end"], 130)
        m = [x for x in out["marks"] if x["kind"] == "restart"]
        self.assertEqual([(x["t"], x["level"]) for x in m], [(65.0, "error")])
        self.assertIn("28 s without its code", m[0]["text"])
        self.assertFalse([x for x in out["marks"] if x["kind"] in ("stall", "drop")])


class AfterTheMatch(Split):
    def only(self):
        found = D.find_logs([self.dir])
        with mock.patch.object(PM.dslog, "find_logs", return_value=found):
            return PM.ds_only(None, 5), PM.ds_paths(None, 5)

    def test_one_run_is_one_row(self):
        a, _ = self.code()
        rep, paths = self.only()
        self.assertEqual([m["name"] for m in rep["matches"]], [os.path.basename(a)[:-6]])
        self.assertEqual([p[2] for p in paths], [a])
        by = {x["kind"]: x for x in rep["issues"]}
        self.assertEqual(by["code_crash"]["counts"], [1])
        self.assertIn("no error was printed", by["code_crash"]["evidence"][0]["items"][0]["text"])
        self.assertFalse(any("crashing" in c for c in rep["clean"]))

    def test_the_roborio_and_a_lost_link(self):
        self.rio()
        self.assertEqual({x["kind"] for x in self.only()[0]["issues"]}, {"log_cut"})

    def test_a_read_kept_before_the_second_log_began_is_not_the_answer(self):
        a = put(self.dir, 0, [(5, "disabled"), (60, "teleop"), (2, "still")])
        self.assertEqual(self.only()[0]["issues"], [])
        put(self.dir, 107, [(40, "teleop")])
        by = {x["kind"]: x for x in self.only()[0]["issues"]}
        self.assertEqual(by["ds_drop"]["worst"], "longest 42.00 s")
        self.assertTrue(os.path.exists(a))

    def session(self, end, seconds):
        return PM.ds_session_for({"mtime": T0 + end, "duration_s": seconds}, D.find_logs([self.dir]))

    def test_each_match_log_gets_its_own_part(self):
        a, b = self.code()
        first, second = self.session(65, 70), self.session(130, 45)
        self.assertEqual((first["name"], second["name"]), (os.path.basename(a)[:-6], os.path.basename(b)[:-6]))
        self.assertEqual([r["kind"] for r in first["told"]["restarts"]], ["code"])
        self.assertNotIn("restarts", second["told"] or {})
        self.assertEqual(round(first["enabled_s"]), 60)

    def test_a_match_log_that_ran_through_a_lost_link_gets_both_sides(self):
        a, _ = self.link()
        got = self.session(150, 160)
        self.assertEqual((got["name"], len(got["drops"])), (os.path.basename(a)[:-6], 1))

    def test_the_driver_station_says_whether_it_was_the_roborio_or_the_code(self):
        cut = {"when": "teleop 1:00", "level": "error", "text": "The log stops while the robot was enabled", "kind": "log_cut"}
        m = {"name": "m.wpilog", "label": "Qual 1", "mtime": 1.0, "events": [cut]}
        kinds = lambda d: {x["kind"]: x["counts"] for x in PM.issues([m], [d])}  # noqa: E731
        self.assertEqual(kinds(None), {"log_cut": [1]})
        self.code()
        self.assertEqual(kinds(self.session(65, 70)), {"code_crash": [1]}, "the roboRIO went on answering")
        for f in os.listdir(self.dir):
            os.remove(os.path.join(self.dir, f))
        self.rio()
        self.assertEqual(kinds(self.session(65, 70)), {"log_cut": [1]}, "one restart, not two")


if __name__ == "__main__":
    unittest.main()
