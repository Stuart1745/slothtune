"""Decision 427: where on the CAN bus frames go missing, from REV's own log, on made-up logs with the
gaps planted in them."""

import os
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import buildquality as BQ, framegaps as FG, logsummary as L, otherlogs as O, revlog as RV

NAMES = {1: "frontleft drive", 2: "frontleft steer", 3: "frontright drive", 4: "frontright steer",
         5: "backleft drive", 6: "backleft steer"}
CHAIN = ["roboRIO"] + [NAMES[i] for i in sorted(NAMES)] + ["PDH"]


def wmap(confirmed=True, chain=None):
    return {"buses": [{"name": "roboRIO CAN", "chain": chain or CHAIN, "orderConfirmed": confirmed}],
            "pdhPorts": {"frontright drive": 4}, "canIds": dict(NAMES)}


def links_exist(case, findings):
    """Every lesson and Troubleshoot problem these findings name exists (decisions 427 and 434 to 436)."""
    from slothtune import diagnose

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "web", "learn.js"), encoding="utf-8") as fh:
        learn = fh.read()
    ids = {s["id"] for s in diagnose.SYMPTOMS}
    case.assertTrue(findings)
    for f in findings:
        case.assertTrue(f["title"] and f["seen"] and f["cause"] and f["check"], f["id"])
        for p in f["problems"]:
            case.assertIn(p, ids, f["id"])
        for k in f["learn"]:
            case.assertIn(f"\n    {k}: {{", learn, f"{f['id']}: lesson {k} is missing")


def rev_log(seconds=20.0, cuts=(), periods=None, volts=None, t0=0.0, ids=tuple(NAMES)):
    """Each SPARK sends STATUS_0 on its own period (10 ms unless ``periods`` says), a little out of step
    with the others. ``cuts``: ``[(start, end, [CAN IDs])]``: no frame from those SPARKs in that stretch."""
    frames = []
    for i in ids:
        p = (periods or {}).get(i, 0.01)
        for k in range(int(seconds / p)):
            t = k * p + i * 0.0007
            if any(a <= t < b and i in who for a, b, who in cuts):
                continue
            frames.append((t0 + t, i, 0, RV.status0(0.4, volts(t) if volts else 12.3, 10.0)))
    return RV.read(RV.write_v2(sorted(frames)))


def frames_of(log, hits=(), name="match.wpilog"):
    """A log's missing frames as build quality keeps them, with ``hits`` on the same clock."""
    s = L.Series()
    s.frames = FG.measure(log, 0.0, "REV_made_up.revlog")
    return {"name": name, "frames": FG.read(s, hits, [])}


class OneSpark(unittest.TestCase):
    def test_its_period_its_missing_frames_and_its_longest_gap(self):
        log = rev_log(cuts=[(5.0, 5.06, [3]), (9.0, 9.03, [3])])
        got = log.frame_gaps()[(0, 3)]
        self.assertAlmostEqual(got["period_s"], 0.01, delta=0.0005)
        self.assertEqual(got["missed"], 9)                    # 6 frames, then 3
        self.assertEqual([n for _, _, n in got["gaps"]], [6, 3])
        self.assertAlmostEqual(got["gaps"][0][0], 5.0, delta=0.01)
        self.assertEqual(log.frame_gaps()[(0, 1)]["gaps"], [])
        dev = next(d for d in FG.measure(log)["devices"] if d["id"] == 3)
        self.assertEqual((dev["missed"], dev["gaps"]), (9, 2))
        self.assertAlmostEqual(dev["longest_ms"], 70, delta=3)
        self.assertAlmostEqual(dev["longest_t"], 5.0, delta=0.01)

    def test_a_period_the_code_changes_at_startup_is_not_a_gap(self):
        frames = [(k * 0.1, 3, 0, RV.status0(0.0, 12.3)) for k in range(30)]
        frames += [(3.0 + k * 0.01, 3, 0, RV.status0(0.0, 12.3)) for k in range(1500)]
        log = RV.read(RV.write_v2(frames))
        self.assertEqual(log.frame_gaps()[(0, 3)]["gaps"], [])

    def test_one_late_frame_is_not_a_gap(self):
        log = rev_log(cuts=[(5.0, 5.01, [3])])
        self.assertEqual(log.frame_gaps()[(0, 3)]["missed"], 1)
        self.assertEqual(FG.measure(log)["instants"], [])

    def test_a_spark_that_never_comes_back_is_quiet_to_the_end(self):
        got = FG.measure(rev_log(cuts=[(12.0, 99.0, [6])]))
        self.assertEqual([(x["ids"], x["end"]) for x in got["instants"]], [([6], True)])


class WhereOnTheChain(unittest.TestCase):
    """Fourteen instants where everything from frontright drive onward lost 3 to 8 frames, eleven of them
    within a second after a hit."""

    @classmethod
    def setUpClass(cls):
        cls.starts = [1.0 + k * 1.3 for k in range(14)]
        cuts = [(t, t + 0.03 + 0.05 * (k % 2), [3, 4, 5, 6]) for k, t in enumerate(cls.starts)]
        cls.hits = [t - 0.4 for t in cls.starts[:11]]
        cls.log = rev_log(cuts=cuts)
        cls.read = frames_of(cls.log, cls.hits)

    def test_each_instant_names_who_went_quiet(self):
        inst = self.read["frames"]["instants"]
        self.assertEqual(len(inst), 14)
        self.assertTrue(all(x["ids"] == [3, 4, 5, 6] for x in inst))
        self.assertEqual(sum(x["hit"] for x in inst), 11)
        self.assertEqual((min(x["lo"] for x in inst), max(x["hi"] for x in inst)), (3, 8))

    def test_a_confirmed_chain_names_the_cable_before_the_first(self):
        F = FG.judge([self.read], wmap())
        self.assertEqual([f["fid"] for f in F], ["frame_link"])
        f = F[0]
        self.assertEqual(f["where"], "CAN: between frontleft steer and frontright drive")
        self.assertIn("From frontright drive to the end of the chain, 4 SPARKs lost 3 to 8 status frames together "
                      "14 times in 1 log, 11 of them within a second after a hit", f["seen"])
        self.assertIn("never which of its two plugs", f["check"])
        self.assertEqual(f["level"], "bad")

    def test_a_guessed_chain_names_the_sparks_and_no_cable(self):
        F = FG.judge([self.read], wmap(confirmed=False))
        self.assertEqual([f["fid"] for f in F], ["frame_set"])
        f = F[0]
        self.assertIn("frontright drive, frontright steer, backleft drive and backleft steer", f["title"])
        self.assertIn("is a guess", f["cause"])
        self.assertIn("confirm the chain order", f["check"])
        self.assertIsNone(f.get("where"))
        self.assertNotIn("between", f["title"] + f["seen"])

    def test_no_wiring_map_still_names_the_can_ids(self):
        F = FG.judge([self.read], None)
        self.assertEqual([f["fid"] for f in F], ["frame_set"])
        self.assertIn("CAN ID 3 (not in the robot code)", F[0]["title"])

    def test_a_device_revs_log_cannot_hear_between_them_is_said(self):
        chain = CHAIN[:3] + ["gyro"] + CHAIN[3:]
        f = FG.judge([self.read], wmap(chain=chain))[0]
        self.assertEqual(f["where"], "CAN: between frontleft steer and frontright drive")
        self.assertIn("gyro sits between them", f["check"])

    def test_quiet_sparks_with_one_still_heard_after_them_are_not_one_cable(self):
        chain = [CHAIN[0], NAMES[3], NAMES[4], NAMES[5], NAMES[6], NAMES[1], NAMES[2], "PDH"]
        f = FG.judge([self.read], wmap(chain=chain))[0]
        self.assertEqual(f["fid"], "frame_set")
        self.assertIn("frontleft drive, after them in the chain, kept sending", f["cause"])
        self.assertIsNone(f.get("where"))

    def test_the_table_is_in_chain_order_with_each_sparks_numbers(self):
        t = FG.table([self.read], wmap())
        self.assertEqual([r[0] for r in t["rows"]], [NAMES[i] for i in sorted(NAMES)])
        self.assertEqual([r[4] for r in t["rows"]], ["0", "0", "14", "14", "14", "14"])
        self.assertEqual(t["rows"][0][2], "10 ms")
        self.assertIn("ms, ", t["rows"][2][5])
        self.assertIn("In CAN chain order", t["note"])
        self.assertIn("is a guess", FG.table([self.read], wmap(confirmed=False))["note"])
        self.assertIn("PDH", t["note"])
        self.assertIsNone(FG.table([{"name": "x", "frames": None}], wmap()))

    def test_the_map_says_when_each_sparks_frames_went_missing(self):
        # Decision 445: the same gaps as a strip, in the table's order, from the log's first frame.
        t = FG.table([self.read], wmap())
        m = t["map"]
        self.assertEqual([r["name"] for r in m["rows"]], [r[0] for r in t["rows"]])
        self.assertEqual(m["min_frames"], FG.MIN_MISSED)
        fr = self.read["frames"]
        self.assertEqual(m["span_s"], fr["span_s"])
        marked = [r for r in m["rows"] if r["gaps"]]
        self.assertTrue(marked, "the SPARKs with gaps have marks")
        self.assertEqual({len(r["gaps"]) for r in m["rows"] if not r["gaps"]} | {0}, {0})
        for r in marked:
            for at, length in r["gaps"]:
                self.assertTrue(-0.001 <= at <= m["span_s"] and length > 0, (at, length))
        self.assertEqual(sum(len(r["gaps"]) for r in m["rows"]), sum(len(i["ids"]) for i in fr["instants"]))
        # A read kept from before the log's start was recorded has no map, and the table still stands.
        old = dict(self.read, frames={k: v for k, v in fr.items() if k != "t0"})
        self.assertIsNone(FG.table([old], wmap())["map"])
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "logcheck.js"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("x.table.map ? gapMapHtml(x.table.map)", page)
        self.assertIn('class="fg-gap"', page)


class OneInstant(unittest.TestCase):
    def test_one_frame_getting_through_does_not_make_it_two(self):
        # The cable opens for 80 ms; one of the four SPARKs past it gets two frames through in the middle.
        log = rev_log(cuts=[(5.0, 5.08, [4, 5, 6]), (5.0, 5.03, [3]), (5.045, 5.08, [3])])
        inst = FG.measure(log)["instants"]
        self.assertEqual([x["ids"] for x in inst], [[3, 4, 5, 6]])
        self.assertEqual(next(d for d in FG.measure(log)["devices"] if d["id"] == 3)["gaps"], 2)


class Links(unittest.TestCase):
    def test_every_lesson_and_problem_a_finding_names_exists(self):
        cuts = lambda who: [(k * 1.5 + 1.0, k * 1.5 + 1.05, who) for k in range(4)]  # noqa: E731
        F = []
        for who, m in (([3, 4, 5, 6], wmap()), ([3, 4, 5, 6], wmap(confirmed=False)), ([3], wmap()), ([3, 4], wmap()),
                       (list(NAMES), wmap())):
            F += FG.judge([frames_of(rev_log(cuts=cuts(who)))], m)
        two = {"buses": [{"name": "a", "chain": ["roboRIO"] + [NAMES[i] for i in (1, 2, 3)], "orderConfirmed": True},
                         {"name": "b", "chain": ["roboRIO"] + [NAMES[i] for i in (4, 5, 6)], "orderConfirmed": True}],
               "canIds": dict(NAMES)}
        F += FG.judge([frames_of(rev_log(cuts=cuts([4, 5, 6])))], two)
        self.assertEqual({f["fid"] for f in F}, {"frame_link", "frame_set", "frame_alone", "frame_module", "frame_all", "frame_bus"})
        links_exist(self, [BQ._finding(**f) for f in F])


class OtherShapes(unittest.TestCase):
    def test_one_spark_alone_is_itself_or_its_power(self):
        cuts = [(2.0 + 3 * k, 2.05 + 3 * k, [3]) for k in range(4)]
        f = FG.judge([frames_of(rev_log(cuts=cuts))], wmap())[0]
        self.assertEqual((f["fid"], f["where"]), ("frame_alone", "PDH port 4"))
        self.assertIn("not a CAN plug", f["cause"])
        self.assertNotIn("last SPARK", f["cause"])
        self.assertNotIn("between", f["title"] + f["seen"] + f["check"])

    def test_the_last_spark_alone_cannot_rule_out_its_cable(self):
        cuts = [(2.0 + 3 * k, 2.05 + 3 * k, [6]) for k in range(4)]
        f = FG.judge([frames_of(rev_log(cuts=cuts))], wmap())[0]
        self.assertEqual(f["fid"], "frame_alone")
        self.assertIn("last SPARK on the chain", f["cause"])
        g = FG.judge([frames_of(rev_log(cuts=cuts))], wmap(confirmed=False))[0]
        self.assertIn("is a guess", g["cause"])

    def test_every_spark_at_once_names_no_cable(self):
        cuts = [(2.0 + 3 * k, 2.06 + 3 * k, list(NAMES)) for k in range(5)]
        F = FG.judge([frames_of(rev_log(cuts=cuts))], wmap())
        self.assertEqual([f["fid"] for f in F], ["frame_all"])
        self.assertIn("can't tell a paused roboRIO", F[0]["cause"])
        self.assertIsNone(F[0].get("where"))
        self.assertNotIn("between", F[0]["title"] + F[0]["seen"] + F[0]["cause"])

    def test_a_whole_module_is_what_its_controllers_share(self):
        cuts = [(2.0 + 3 * k, 2.05 + 3 * k, [3, 4]) for k in range(4)]
        f = FG.judge([frames_of(rev_log(cuts=cuts))], wmap())[0]
        self.assertEqual(f["fid"], "frame_module")
        self.assertIn("frontright", f["title"])

    def test_a_slow_sender_past_the_cut_does_not_hide_it(self):
        # backleft steer sends every 100 ms: a 50 ms cut can fall between two of its frames.
        cuts = [(2.0 + 3 * k, 2.05 + 3 * k, [3, 4, 5]) for k in range(4)]
        read = frames_of(rev_log(cuts=cuts, periods={6: 0.1}))
        self.assertTrue(all(6 in x["quiet"] or 6 in x["ids"] for x in read["frames"]["instants"]))
        self.assertEqual(FG.judge([read], wmap())[0]["fid"], "frame_link")

    def test_once_with_no_hit_is_not_a_finding_and_twice_in_two_logs_is(self):
        one = frames_of(rev_log(cuts=[(5.0, 5.05, [5, 6])]))
        self.assertEqual(FG.judge([one], wmap()), [])
        two = frames_of(rev_log(cuts=[(7.0, 7.05, [5, 6])]), name="second.wpilog")
        F = FG.judge([one, two], wmap())
        self.assertEqual([(f["fid"], f["logs"], f["level"]) for f in F], [("frame_link", 2, "bad")])

    def test_a_spark_already_quiet_counts_as_past_the_cut(self):
        # backleft steer is rebooting (2 s quiet, alone) while the cable before backleft drive opens.
        cuts = [(4.0, 6.0, [6])] + [(4.5 + 0.4 * k, 4.55 + 0.4 * k, [5]) for k in range(3)]
        kinds = {}
        read = frames_of(rev_log(cuts=cuts))
        for x in read["frames"]["instants"]:
            kind, _ = FG.place(set(x["ids"]), set(NAMES) - set(x["ids"]) - set(x["quiet"]), NAMES, wmap()["buses"])
            kinds[kind] = kinds.get(kind, 0) + 1
        self.assertEqual(kinds, {"alone": 1, "link": 3})


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class ThroughTheReaders(unittest.TestCase):
    """A match log and REV's log beside it, on different clocks: lined up by the battery, the gaps land
    on the match's clock next to its hit, and build quality reports the cable."""

    @classmethod
    def setUpClass(cls):
        from slothtune.tests.aklogs import AkLog
        from slothtune.tests.test_otherlogs_393 import battery

        cls.tmp = tempfile.mkdtemp()
        cls.path = os.path.join(cls.tmp, "match.wpilog")
        volts = battery()
        hits = (20.0, 30.0, 40.0)
        log = AkLog(cls.path)
        for k, v in enumerate(volts):
            t = 100 + k * 0.02
            m = t - 100
            log.put("/DriverStation/Enabled", "boolean", 2 <= m <= 59, t)
            log.put("/SystemStats/BatteryVoltage", "double", v, t)
            ask = 2.5 if 2 <= m <= 59 else 0.0
            speed = 0.2 if any(h <= m < h + 0.3 for h in hits) else ask
            log.states(L.SETPOINTS, [(ask, 0.0)] * 4, t)
            log.states(L.MEASURED, [(speed + 0.001 * (k % 3), 0.0)] * 4, t)
        log.close()
        # REV's log started 95 s earlier on its own clock; the cable opens 0.5 s after each hit.
        cuts = [(h + 0.5, h + 0.56, [3, 4, 5, 6]) for h in hits]
        rev = os.path.join(cls.tmp, "REV_20261212_101500.revlog")
        frames = []
        for i in NAMES:
            for k in range(6000):
                t = k * 0.01 + i * 0.0007
                if not any(a <= t < b and i in who for a, b, who in cuts):
                    frames.append((5.0 + t, i, 0, RV.status0(0.4, volts[min(len(volts) - 1, int(t / 0.02))], 10.0)))
        with open(rev, "wb") as fh:
            fh.write(RV.write_v2(sorted(frames)))
        cls.series = L.read(cls.path)
        cls.others = O.add_all(cls.series, cls.path, NAMES)
        cls.read = BQ.read_log(cls.series, "match.wpilog", {})

    def test_the_gaps_land_on_the_matchs_clock_after_its_hits(self):
        self.assertTrue(any("REV's own log" in u for u in self.others["used"]), self.others)
        inst = self.read["frames"]["instants"]
        self.assertEqual(len(inst), 3)
        self.assertAlmostEqual(inst[0]["t"], 20.5, delta=0.1)       # the log's own clock (decision 624): it began at 100
        self.assertTrue(all(x["hit"] for x in inst))
        self.assertTrue(inst[0]["when"].startswith("teleop +"))

    def test_build_quality_reports_the_cable(self):
        F = BQ.judge_logs([self.read], wmap())
        f = next(f for f in F if f["id"] == "frame_link")
        self.assertEqual(f["where"], "CAN: between frontleft steer and frontright drive")
        self.assertIn("3 of them within a second after a hit", f["seen"])
        self.assertTrue(f["cause"] and f["check"] and f["learn"])

    def test_a_folder_read_measures_the_frames_and_adds_nothing_else(self):
        series = L.read(self.path)
        before = set(series)
        O.add_all(series, self.path, fill=False)
        self.assertEqual(set(series), before)
        self.assertEqual(len(series.frames["instants"]), 3)
        reads, bad = BQ.read_folder(self.tmp)
        self.assertEqual(bad, [])
        self.assertEqual(len(reads[0]["frames"]["instants"]), 3)

    def test_the_log_check_screen_gets_the_table_with_the_issue(self):
        """After the match's issue for the cable, and the table the server hangs on it (server._frame_table)."""
        from unittest import mock

        from slothtune import postmatch as PM, server

        cache = os.path.join(self.tmp, "reads")
        read = lambda p: PM.read_match(p, wmap(), cache, [])  # noqa: E731
        with mock.patch.object(server, "_log_map", lambda: wmap()):
            rep = PM.report([self.path], wmap(), ds_sessions=[], cache=cache)
            issue = next(x for x in rep["issues"] if x["kind"] == "bq:frame_link")
            self.assertEqual(issue["where"], ["CAN: between frontleft steer and frontright drive"])
            server._frame_table(rep, [self.path], read)
        t = issue["table"]
        self.assertEqual(t["head"][0], "SPARK")
        self.assertEqual([r[0] for r in t["rows"]], [NAMES[i] for i in sorted(NAMES)], "in chain order")
        self.assertEqual([r[3] for r in t["rows"]], ["0", "0", "18", "18", "18", "18"])
        self.assertIn("PDH", t["note"])
        other = {"issues": [{"kind": "dropout"}]}
        server._frame_table(other, [self.path], read)
        self.assertNotIn("table", other["issues"][0])

    def test_what_it_cannot_see_is_said(self):
        none = BQ.report([dict(self.read, frames=None)], [], ([], {"steer": {}, "drive": {}, "mech": {}, "units": {}}), wmap())
        self.assertTrue(any("REV's own log" in s for s in none["cant_see"]))
        got = BQ.report([self.read], [], ([], {"steer": {}, "drive": {}, "mech": {}, "units": {}}), wmap())
        self.assertTrue(any("PDH" in s and "gyro" in s for s in got["cant_see"]))


if __name__ == "__main__":
    unittest.main()
