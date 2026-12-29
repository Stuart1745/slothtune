"""Decision 624: a match log that began minutes after power-on.

AdvantageKit stamps its log with the roboRIO's clock, which counts from power-on and goes on through a deploy
and a restart of the robot code. Everything here took a log's last stamp for its length, so a 37 s run half an
hour after power-on read as 1837 s, squeezed into the last 2% of the timeline. Now each log is read on its own
clock. And the clock says something: when it runs on from one log into the next, only the code restarted. When
that happens in the middle of a match the field ran, its two logs are one match."""

import os
import struct
import tempfile
import unittest

from slothtune import activity as A, logsummary as L, ownchecks as OC, postmatch as PM, season as SE

DS = "/DriverStation/"
KINDS = {"boolean": lambda v: bytes([bool(v)]), "double": lambda v: struct.pack("<d", v), "int64": lambda v: struct.pack("<q", v),
         "string": lambda v: v.encode()}


def rec(entry, us, data):
    return bytes([0x7F]) + entry.to_bytes(4, "little") + len(data).to_bytes(4, "little") + int(us).to_bytes(8, "little") + data


def wpilog(rows, clock):
    """``rows``: ``{name: (type, [(seconds, value)])}``, stamped ``clock`` seconds on (metadata as it is)."""
    out, recs = [b"WPILOG" + (0x0100).to_bytes(2, "little") + bytes(4)], []
    for i, (name, (kind, pts)) in enumerate(rows.items(), 1):
        p = b"\0" + i.to_bytes(4, "little")
        for x in (name, kind, ""):
            p += len(x).to_bytes(4, "little") + x.encode()
        out.append(rec(0, 0, p))
        add = 0 if "Metadata" in name else clock
        recs += [((t + add) * 1e6, i, KINDS[kind](v)) for t, v in pts]
    return b"".join(out + [rec(i, us, d) for us, i, d in sorted(recs, key=lambda r: r[0])])


def driven(ends_enabled=False, sag=()):
    ticks = [k * 0.1 for k in range(600)]
    rows = {"/RealMetadata/ProjectName": ("string", [(0, "Robot")]),
            DS + "Enabled": ("boolean", [(0, False), (10, True)] + ([] if ends_enabled else [(50, False)])),
            DS + "Autonomous": ("boolean", [(0, False)]),
            "/SystemStats/BatteryVoltage": ("double", [(t, 6.2 if any(a <= t < a + 0.5 for a in sag) else 12.2) for t in ticks]),
            "/SystemStats/BrownedOut": ("boolean", [(0, False)] + [x for a in sag for x in ((a, True), (a + 0.5, False))]),
            "/RealOutputs/Arm/Current": ("double", [(t, 50.0 if 20 <= t < 22 else 5.0) for t in ticks])}
    return rows


class OwnClock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def put(self, name, rows, clock, ended=1_796_000_000):
        p = os.path.join(self.dir, name)
        with open(p, "wb") as fh:
            fh.write(wpilog(rows, clock))
        os.utime(p, (ended, ended))
        return p

    def test_the_report_and_the_timeline_are_the_same_however_long_the_roborio_was_on(self):
        rows = driven(sag=(30,))
        a, b = self.put("a.wpilog", rows, 0), self.put("b.wpilog", rows, 1800)
        ra, rb = L.read(a), L.read(b)
        self.assertEqual((ra.clock0, rb.clock0), (0.0, 1800.0))
        for k in ra:
            for (t, v), (u, w) in zip(ra[k], rb[k]):
                self.assertAlmostEqual(t, u, places=5, msg=k)
                self.assertEqual(v, w)
        self.assertEqual(rb["/RealMetadata/ProjectName"], [(0.0, "Robot")])
        sa, sb = L.summarize(ra, None), L.summarize(rb, None)
        self.assertAlmostEqual(sb["duration_s"], 59.9, places=3)
        self.assertEqual([(e["when"], e["text"]) for e in sa["events"]], [(e["when"], e["text"]) for e in sb["events"]])
        self.assertTrue(sa["events"])
        ta, tb = A.read(ra, sa, "x"), A.read(rb, sb, "x")
        self.assertEqual(ta["strips"], tb["strips"])
        self.assertEqual([x for x in tb["cant_see"] if x not in ta["cant_see"]],
                         ["The roboRIO's own clock, which read 1800 s as this log began (it counts from power-on). "
                          "AdvantageScope shows that clock: a time here is 1800 s later there."])

    def test_a_teams_own_check_says_the_same_time(self):
        c, errors = OC.clean({"id": "arm", "name": "Arm", "key": "/RealOutputs/Arm/Current", "op": "over", "value": 40, "for_s": 1,
                              "when": "enabled", "level": "warn"})
        self.assertEqual(errors, [])
        got = [OC.run(self.put(f"{k}.wpilog", driven(), k), [c]) for k in (0, 1800)]
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[0]["arm"]["count"], 1)

    def test_a_log_without_the_driver_station_begins_at_its_first_stamp(self):
        s = L.read(self.put("w.wpilog", {"/SystemStats/BatteryVoltage": ("double", [(3, 12.0), (5, 11.0)])}, 100))
        self.assertEqual((s.clock0, s["/SystemStats/BatteryVoltage"]), (103.0, [(0.0, 12.0), (2.0, 11.0)]))
        self.assertEqual(L.own_clock(L.Series()), 0.0)

    def reads(self, *logs):
        """Each ``(name, rows, clock, ended)``, read."""
        return [PM.read_match(self.put(*x), None, os.path.join(self.dir, "kept"), []) for x in logs]

    def test_a_log_that_stops_enabled_and_a_clock_that_runs_on_is_the_code(self):
        a, b = self.reads(("a.wpilog", driven(True), 30, 1000), ("b.wpilog", driven(), 30 + 59.9 + 25, 1085))
        self.assertEqual(a["clock"], [30.0, 89.9])
        got = {x["kind"]: x for x in PM.issues([a, b])}
        self.assertNotIn("log_cut", got)
        self.assertEqual(got["code_crash"]["counts"], [1, 0])
        self.assertIn("the next one began 25 s later with the roboRIO's clock still running", got["code_crash"]["evidence"][0]["items"][0]["text"])

    def test_a_clock_that_began_again_may_be_either_and_a_far_one_says_nothing(self):
        for clock in (22, 30 + 59.9 + 500):
            a, b = self.reads(("a.wpilog", driven(True), 30, 1000), ("b.wpilog", driven(), clock, 1100))
            self.assertEqual({x["kind"] for x in PM.issues([a, b])}, {"log_cut"}, clock)
            for f in ("a.wpilog", "b.wpilog"):
                os.remove(os.path.join(self.dir, f))


def match(num, mtime, long=60.0, **more):
    return dict({"name": f"q{num}_{mtime}.wpilog", "label": f"Qual {num}", "mtime": mtime, "duration_s": long, "enabled_s": 50.0, "fms": True,
                 "info": {"EventName": "TXHOU", "MatchType": 2, "MatchNumber": num}, "events": []}, **more)


DROP = {"when": "teleop +10 s", "level": "error", "text": "Arm dropped off the CAN bus", "kind": "dropout", "parts": ["Arm"], "motor": "Arm"}


class OneMatch(unittest.TestCase):
    def test_which_logs_are_one_match(self):
        a = match(12, 1000.0)
        for b, want in ((match(12, 1090.0), True), (match(13, 1090.0), False), (match(12, 3000.0), False),      # a replay
                        (match(12, 1090.0, fms=False), False), (match(12, 9000.0, clock=[140.0, 200.0]), True),  # a laptop's file times are its own
                        (match(12, 1090.0, info={"EventName": "OKTU", "MatchType": 2, "MatchNumber": 12}), False)):
            self.assertEqual(PM.carries_on(dict(a, clock=[30.0, 100.0]), b), want, b)
        self.assertFalse(PM.carries_on({"mtime": 1.0}, {"mtime": 2.0}), "a Driver Station session has none of this")

    def test_a_clean_half_after_the_restart_does_not_make_it_gone(self):
        logs = [match(10, 0.0), match(11, 1000.0, events=[DROP]), match(12, 2000.0, events=[DROP]), match(12, 2090.0)]
        self.assertEqual(PM.runs(logs), [[0], [1], [2, 3]])
        x = PM.issues(logs)[0]
        self.assertEqual((x["counts"], x["trend"]), ([0, 1, 1, 0], "again"))
        self.assertIn("In 2 of 3 matches", x["trend_text"])
        new = PM.issues([match(10, 0.0), match(11, 1000.0), match(12, 2000.0, events=[DROP]), match(12, 2090.0)])[0]
        self.assertEqual(new["trend"], "new")

    def test_the_second_half_has_its_own_name(self):
        logs = [match(12, 2000.0), match(12, 2090.0)]
        self.assertEqual([m["label"] for m in PM.told_apart(logs)], ["Qual 12", "Qual 12, after a restart"])
        self.assertEqual(logs[1]["label"], "Qual 12", "the kept read is not changed")

    def test_the_season_counts_it_once(self):
        rep = SE.build([match(10, 0.0), match(11, 1000.0, events=[DROP]), match(12, 2000.0, events=[DROP]), match(12, 2090.0)])
        x = rep["issues"][0]
        self.assertEqual((x["seen"], x["of"], x["times"]), (2, 3, 2))
        self.assertIn("In 2 of 3 matches", x["trend_text"])
        self.assertEqual(rep["matches"][-1]["label"], "Qual 12, after a restart")


if __name__ == "__main__":
    unittest.main()
