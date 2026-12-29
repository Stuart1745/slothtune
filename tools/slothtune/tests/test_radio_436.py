"""Decision 436: the radio. What it says of itself (the robot logs its status page every 5.81 s), each
time it went quiet lined up with the battery's voltage just before, and the Wi-Fi numbers the Driver
Station's log records. Made-up logs; the status page's field names are the radio software's own."""

import json
import os
import struct
import tempfile
import time
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import buildquality as BQ, dslog as D, logsummary as L

POLL = 5.81
ON = "/DriverStation/Enabled"
VOLTS = "/SystemStats/BatteryVoltage"


def page(linked=True, signal=-55, snr=40, rx=600.0, tx=580.0, quality="excellent", status="ACTIVE"):
    """One answer from the radio's /status, as its software writes it."""
    off = {"ssid": "", "isLinked": False, "macAddress": "", "signalDbm": 0, "noiseDbm": 0, "signalNoiseRatio": 0,
           "rxRateMbps": 0, "txRateMbps": 0, "bandwidthUsedMbps": 0, "connectionQuality": ""}
    on = {"ssid": "9999", "isLinked": True, "macAddress": "00:00:00:00:00:00", "signalDbm": signal, "noiseDbm": -95,
          "signalNoiseRatio": snr, "rxRateMbps": rx, "txRateMbps": tx, "bandwidthUsedMbps": 1.5,
          "connectionQuality": quality}
    return json.dumps({"teamNumber": 9999, "status": status, "version": "1.0",
                       "networkStatus24": off, "networkStatus6": on if linked else off})


def series(pages, volts=(), silent=(), end=120.0):
    """The robot asks from 3 s on; ``pages``: one body for each answer (a function of its number, or a
    list); ``volts``: [(start, end, volts)] dips from 12.4 V; ``silent``: [(start, end)] with no answer."""
    s = L.Series()
    s[ON] = [(0.0, False), (1.0, True), (end, False)]
    v = [(0.0, 12.4)]
    for a, b, x in volts:
        v += [(a, x), (b, 12.4)]
    s[VOLTS] = v + [(end, 12.39)]
    t, k, conn, body = 3.0, 0, [], []
    while t < end:
        quiet = any(a <= t < b for a, b in silent)
        if not conn or conn[-1][1] == quiet:
            conn.append((t, not quiet))
        text = "" if quiet else pages(k) if callable(pages) else pages[min(k, len(pages) - 1)]
        if not body or body[-1][1] != text:
            body.append((t, text))
        t, k = t + POLL, k + 1
    s[L.RADIO], s[L.RADIO_STATUS] = conn, body
    return s


def when(k):
    return 3.0 + k * POLL


class WhatTheRadioSays(unittest.TestCase):
    def test_one_answer_is_read_by_the_radios_own_field_names(self):
        a = L._radio_answer(page(signal=-61, snr=34, rx=573.5, tx=412.9, quality="good"))
        self.assertEqual(a["status"], "ACTIVE")
        self.assertEqual(a["nets"]["6 GHz"], {"linked": True, "quality": "good", "signal": -61, "snr": 34, "rx": 573.5, "tx": 412.9})
        self.assertFalse(a["nets"]["2.4 GHz"]["linked"])
        self.assertIsNone(a["nets"]["2.4 GHz"]["signal"], "an unlinked band's zeros are not readings")

    def test_what_is_not_its_status_page_is_not_read(self):
        for body in ("HTTP 404", "", "<html>", '["a"]', page()[:200]):
            self.assertIsNone(L._radio_answer(body), body[:20])
        self.assertIsNone(L._radio_answer(page(signal=-999))["nets"]["6 GHz"]["signal"], "-999 is the radio's 'no reading'")

    def test_the_signal_through_the_log_and_whether_it_fell(self):
        r = L.radio_report(series(lambda k: page(signal=-50 - k, tx=580.0 - 10 * k)))
        net = r["nets"]["6 GHz"]
        self.assertEqual((net["signal"]["high"], net["signal"]["low"]), (-50, -70))
        self.assertLess(net["signal"]["last"], net["signal"]["first"] - 10)
        self.assertEqual(r["nets"]["2.4 GHz"]["linked"], 0)
        words = L.radio_words(r)
        self.assertIn("6 GHz link: signal about -60 dBm (weakest -70; about -53 early in the log and -67 late)", words)
        self.assertNotIn("2.4 GHz", words)
        f = next(f for f in L.summarize(series(lambda k: page(signal=-50 - k)))["findings"] if "radio's own numbers" in f["title"])
        self.assertEqual(f["level"], "info")
        self.assertIn("reported, not judged", f["why"])

    def test_the_link_dropping_with_the_battery_steady_and_after_a_dip(self):
        s = series(lambda k: page(linked=k not in (6, 12), signal=-58), volts=[(when(12) - 3.0, when(12) - 2.8, 7.2)])
        drops = L.radio_report(s)["nets"]["6 GHz"]["drops"]
        self.assertEqual([round(d["t"], 2) for d in drops], [round(when(6), 2), round(when(12), 2)])
        self.assertEqual([(d["dip"], d["low_v"], d["signal"]) for d in drops], [(False, 12.4, -58), (True, 7.2, -58)])
        evs = [e for e in L.summarize(s)["events"] if e.get("kind") == "radio_link"]
        self.assertIn("so not the radio's power: the Wi-Fi itself", evs[0]["text"])
        self.assertIn("fell to 7.2 V just before: that points at the radio's power feed", evs[1]["text"])
        f = next(f for f in BQ.judge_logs([BQ.read_log(s, "m.wpilog")]) if f["id"] == "radio_wifi")
        self.assertEqual(f["title"], "The radio's Wi-Fi link dropped 2 times")
        self.assertIn("Its signal read -58 dBm in the answer before.", f["seen"])
        self.assertIn("1 came just after the battery fell under 8 V.", f["seen"])
        self.assertIn("The battery was steady before the other 1.", f["seen"])
        self.assertIn("reported, not judged", f["cause"])

    def test_the_radios_own_grade_is_the_only_grade(self):
        grade = {5: "caution", 6: "caution", 10: "warning"}
        s = series(lambda k: page(quality=grade.get(k, "good"), tx=150.0 if k in grade else 400.0))
        net = L.radio_report(s)["nets"]["6 GHz"]
        self.assertEqual([(round(x["t"], 2), x["word"]) for x in net["poor"]], [(round(when(5), 2), "caution"), (round(when(10), 2), "warning")])
        self.assertEqual(net["poor_answers"], 3)
        evs = [e for e in L.summarize(s)["events"] if e.get("kind") == "radio_quality"]
        self.assertEqual([e["level"] for e in evs], ["info", "info"])
        self.assertIn('graded its 6 GHz link "caution" (its own grade, from its bit rate): bit rate out 150 Mbit/s', evs[0]["text"])
        f = next(f for f in BQ.judge_logs([BQ.read_log(s, "m.wpilog")]) if f["id"] == "radio_wifi")
        self.assertIn("caution or warning in 3 of its answers", f["title"])
        # Twice in one log is not yet a pattern for build quality.
        two = series(lambda k: page(quality="caution" if k in (5, 6) else "good"))
        self.assertFalse([f for f in BQ.judge_logs([BQ.read_log(two, "m.wpilog")]) if f["id"] == "radio_wifi"])

    def test_a_status_that_is_not_up(self):
        s = series(lambda k: page(status="BOOTING" if k in (8, 9) else "ACTIVE"))
        self.assertEqual([(round(x["t"], 2), x["text"]) for x in L.radio_report(s)["status"]], [(round(when(8), 2), "BOOTING")])
        ev = next(e for e in L.summarize(s)["events"] if e.get("kind") == "radio_status")
        self.assertIn("status was BOOTING, not ACTIVE", ev["text"])
        f = next(f for f in BQ.judge_logs([BQ.read_log(s, "m.wpilog")]) if f["id"] == "radio_status")
        self.assertEqual(f["title"], "The radio said it was not up once: BOOTING")
        self.assertIn("can't say why", f["cause"])

    def test_a_status_word_never_seen_as_up_is_not_judged(self):
        # A radio whose page says something this tool has never seen beside ACTIVE: nothing to compare with.
        for body in ('{"status": "ok"}', page(status="RUNNING")):
            r = L.radio_report(series([body]))
            self.assertEqual(r["status"], [], body[:20])

    def test_a_radio_without_the_status_page(self):
        s = series(["HTTP 404"])
        r = L.radio_report(s)
        self.assertEqual((r["read"], r["nets"]), (0, {}))
        f = next(f for f in L.summarize(s)["findings"] if "not with its status page" in f["title"])
        self.assertEqual(f["level"], "info")
        self.assertFalse([f for f in BQ.judge_logs([BQ.read_log(s, "m.wpilog")]) if f["id"].startswith("radio")])

    def test_no_radio_logged_at_all(self):
        s = L.Series({ON: [(0.0, False), (1.0, True), (50.0, False)], VOLTS: [(0.0, 12.4), (50.0, 12.3)]})
        self.assertIsNone(L.radio_report(s))
        self.assertIn("The radio: these logs don't have the radio's answers", " ".join(BQ.can_not_see([BQ.read_log(s, "m")], {})))


class QuietAgainstTheBattery(unittest.TestCase):
    def test_a_gap_after_a_deep_dip_and_one_with_the_battery_steady(self):
        s = series([page()], silent=[(40.0, 52.0), (80.0, 92.0)], volts=[(38.0, 38.3, 7.0)])
        got = L.radio_power(s)
        self.assertEqual([(g["dip"], g["low_v"]) for g in got], [(True, 7.0), (False, 12.4)])
        evs = [e for e in L.summarize(s)["events"] if e.get("kind") == "radio_lost"]
        self.assertEqual(len(evs), 2)
        self.assertIn("The battery fell to 7.0 V in the 8 s or so before the roboRIO noticed", evs[0]["text"])
        self.assertIn("points at the radio's power feed", evs[0]["text"])
        self.assertIn("The battery held 12.4 V or more", evs[1]["text"])
        self.assertIn("at the radio's own power plug or the Ethernet cable", evs[1]["text"])
        f = next(f for f in L.summarize(s)["findings"] if "deep battery dip" in f["title"])
        self.assertIn("1 of the 2 times", f["why"])
        one = series([page()], silent=[(40.0, 52.0)], volts=[(38.0, 38.3, 7.0)])
        f = next(f for f in L.summarize(one)["findings"] if "deep battery dip" in f["title"])
        self.assertTrue(f["why"].startswith("When the radio stopped answering, the battery had just fallen under 8 V."))

    def test_one_missed_answer_is_not_a_gap(self):
        self.assertEqual(L.radio_power(series([page()], silent=[(40.0, 46.0)])), [])

    def test_a_dip_long_before_the_gap_is_not_lined_up_with_it(self):
        s = series([page()], silent=[(40.0, 52.0)], volts=[(20.0, 20.3, 7.0)])
        self.assertEqual([g["dip"] for g in L.radio_power(s)], [False])

    def test_build_quality_says_where_to_look_not_what_failed(self):
        s = series([page()], silent=[(40.0, 52.0), (80.0, 92.0)], volts=[(38.0, 38.3, 7.0)])
        f = next(f for f in BQ.judge_logs([BQ.read_log(s, "m.wpilog")]) if f["id"] == "radio_power")
        self.assertEqual(f["title"], "The radio went quiet just after a deep battery dip once")
        self.assertIn("stopped answering the roboRIO 2 times in 1 log; before 1 of them the battery had fallen under 8 V (to 7.0 V)", f["seen"])
        self.assertIn("where to look, not what failed", f["cause"])
        self.assertIn("The other 1 came with the battery steady", f["cause"])
        self.assertEqual(f["where"], "Radio power feed")

    def test_steady_every_time_points_at_the_plug_or_the_cable(self):
        s = series([page()], silent=[(40.0, 52.0), (80.0, 92.0)])
        f = next(f for f in BQ.judge_logs([BQ.read_log(s, "m.wpilog")]) if f["id"] == "radio_steady")
        self.assertEqual(f["title"], "The radio went quiet 2 times with the battery steady")
        self.assertIn("the battery held 12.4 V or more", f["seen"])
        self.assertIn("radio's own power plug or that cable", f["cause"])
        one = series([page()], silent=[(40.0, 52.0)])
        self.assertFalse([f for f in BQ.judge_logs([BQ.read_log(one, "m.wpilog")]) if f["id"].startswith("radio")],
                         "once, with nothing to line it up with, is in the summary only")

    def test_without_a_logged_voltage_only_the_gap_is_said(self):
        s = series([page()], silent=[(40.0, 52.0)])
        del s[VOLTS]
        self.assertEqual([(g["low_v"], g["dip"]) for g in L.radio_power(s)], [(None, False)])
        ev = next(e for e in L.summarize(s)["events"] if e.get("kind") == "radio_lost")
        self.assertNotIn("battery", ev["text"].lower())


class Links(unittest.TestCase):
    def test_every_lesson_and_problem_a_finding_names_exists(self):
        from slothtune.tests.test_framegaps_427 import links_exist

        dip = series(lambda k: page(linked=k != 6, status="BOOTING" if k == 15 else "ACTIVE"),
                     silent=[(40.0, 52.0)], volts=[(38.0, 38.3, 7.0)])
        steady = series([page()], silent=[(40.0, 52.0), (80.0, 92.0)])
        F = BQ.judge_logs([BQ.read_log(dip, "a.wpilog")]) + BQ.judge_logs([BQ.read_log(steady, "b.wpilog")])
        F = [f for f in F if f["id"].startswith("radio")]
        self.assertEqual({f["id"] for f in F}, {"radio_power", "radio_steady", "radio_wifi", "radio_status"})
        links_exist(self, F)


def record(mode="teleop", volts=12.4, signal=0.0, mbit=0.0):
    mask = 0xFF if mode is None else 0xFF & ~(1 << {"teleop": 2, "auto": 1, "disabled": 0}[mode])
    return struct.pack(">BbHBBBBH", 8, 0, int(volts * 256), 60, mask, 20, int(signal * 2), int(mbit * 256)) + bytes(4)


def ds_bytes(records):
    return struct.pack(">iqQ", 4, 3_870_000_000, 0) + b"".join(records)


def session(wifi=True):
    """40 s driving. The signal falls from 60 to 40 through it. Two drops of 0.4 s: at 10 s, with the
    battery at 7.1 V for the half second before; at 25 s with the battery steady."""
    recs = []
    for k in range(2000):
        t = k * 0.02
        if 10.0 <= t < 10.4 or 25.0 <= t < 25.4:
            recs.append(record(None, volts=0.0))
            continue
        recs.append(record(volts=7.1 if 9.5 <= t < 10.0 else 12.4, signal=60.0 - t / 2 if wifi else 0.0,
                           mbit=(6.0 if 24.0 <= t < 25.0 else 48.0) if wifi else 0.0))
    return recs


class TheDriverStationsLog(unittest.TestCase):
    def test_each_drop_with_what_the_log_said_the_second_before(self):
        lk = D.link(D.read_dslog(ds_bytes(session())), offset=90.0)
        self.assertEqual([(d["t"], d["s"], d["enabled"]) for d in lk["drops"]], [(100.0, 0.4, True), (115.0, 0.4, True)])
        self.assertAlmostEqual(lk["drops"][0]["volts"], 7.1, delta=0.01)
        self.assertAlmostEqual(lk["drops"][1]["volts"], 12.4, delta=0.01)
        self.assertEqual([d["mbit"] for d in lk["drops"]], [48.0, 6.0])
        self.assertAlmostEqual(lk["drops"][1]["signal"], 47.5, delta=0.5)
        self.assertGreater(lk["signal"]["first"], lk["signal"]["last"] + 10, "a signal that fell shows")
        self.assertEqual((lk["mbit"]["mid"], lk["mbit"]["low"]), (48.0, 6.0))

    def test_the_checks_report_the_numbers_and_the_line_up_only(self):
        s = D.summary(D.read_dslog(ds_bytes(session())), (), "made up")
        self.assertAlmostEqual(s["drops"][0]["volts_before"], 7.1, delta=0.01)
        by = {c["id"]: c for c in D.checks(s)}
        why = by["dslog-drops"]["why"]
        self.assertIn("In the second before 1 of them the battery had fallen under 8 V (to 7.1 V)", why)
        self.assertIn("points at the robot's power, the radio's feed first", why)
        self.assertIn("Before the other 1 the battery held 12.4 V or more: steady voltage points at the Ethernet cable or the Wi-Fi", why)
        wifi = by["dslog-wifi"]
        self.assertEqual(wifi["level"], "info", "reported, never judged")
        self.assertEqual(wifi["title"], "Wi-Fi signal 50 and bit rate 48 Mbit/s typically")
        self.assertIn("the bit rate read 6 Mbit/s at its lowest", wifi["why"])
        self.assertIn("In the second before the drops: signal 47.5 to 55 and bit rate 6 to 48 Mbit/s.", wifi["why"])
        self.assertIn("reported, not judged", wifi["why"])

    def test_a_session_that_recorded_no_wifi_numbers_says_nothing_of_them(self):
        s = D.summary(D.read_dslog(ds_bytes(session(wifi=False))), (), "made up")
        self.assertEqual(s["wifi"], {"signal": None, "mbit": None})
        self.assertNotIn("dslog-wifi", [c["id"] for c in D.checks(s)])
        self.assertEqual([d["signal_before"] for d in s["drops"]], [None, None])

    def test_a_session_that_never_heard_the_robot(self):
        lk = D.link(D.read_dslog(ds_bytes([record(None) for _ in range(50)])))
        self.assertEqual(lk, {"drops": [], "stalls": [], "signal": None, "mbit": None})


class TheDriverStationsDropsInBuildQuality(unittest.TestCase):
    def read(self, volts=()):
        s = L.Series({ON: [(0.0, False), (1.0, True), (150.0, False)]})
        v = [(0.0, 12.4)]
        for a, b, x in volts:
            v += [(a, x), (b, 12.4)]
        s[VOLTS] = v + [(150.0, 12.39)]
        s.link = D.link(D.read_dslog(ds_bytes(session())), offset=90.0)
        return BQ.read_log(s, "m.wpilog")

    def test_the_robots_own_voltage_is_what_each_drop_is_lined_up_with(self):
        g = self.read(volts=[(114.6, 114.9, 6.9)])
        drops = g["electrical"]["link"]["drops"]
        self.assertEqual([(d["dip"], d["low_v"]) for d in drops], [(False, 12.4), (True, 6.9)],
                         "the robot's log, not the Driver Station's last reading")
        f = next(f for f in BQ.judge_logs([g]) if f["id"] == "radio_power")
        self.assertEqual(f["title"], "The Driver Station lost the robot just after a deep battery dip once")
        self.assertIn("1 came within about a second after the battery fell under 8 V (to 6.9 V)", f["seen"])
        self.assertIn("a bit rate of 6 to 48 Mbit/s (typically 48)", f["seen"])
        self.assertIn("no limit for these is documented here", f["seen"])

    def test_steady_before_each_points_at_the_cable_or_the_wifi_and_cannot_say_which(self):
        f = next(f for f in BQ.judge_logs([self.read()]) if f["id"] == "radio_steady")
        self.assertEqual(f["title"], "The Driver Station lost the robot 2 times with the battery steady")
        self.assertIn("the logs can't say which", f["cause"])
        self.assertIn("Wi-Fi", f["cause"])


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil (pip install pyntcore)")
class LinedUpBesideTheMatchLog(unittest.TestCase):
    def test_the_driver_stations_drops_land_on_the_match_logs_clock(self):
        from slothtune import otherlogs as O
        from slothtune.tests import test_otherlogs_393 as T

        volts = T.battery()
        with tempfile.TemporaryDirectory() as d:
            match = os.path.join(d, "akit_1.wpilog")
            T.write_match(match, volts)
            # The Driver Station names its log by when the session began: a minute before the match log's end.
            ds = os.path.join(d, time.strftime("%Y_%m_%d %H_%M_%S", time.localtime(os.path.getmtime(match) - 70)) + " Sat.dslog")
            recs = [record("disabled", 12.5) for _ in range(500)]          # 10 s before the robot code's log
            recs += [record(None, 0.0) if 1000 <= k < 1020 else record("teleop", v, signal=44.0, mbit=24.0)
                     for k, v in enumerate(volts)]
            with open(ds, "wb") as fh:
                fh.write(ds_bytes(recs))
            series = L.read(match)
            used = O.add_all(series, match, None, [ds])
            self.assertTrue(any("Driver Station's log" in u for u in used["used"]), used)
            self.assertEqual(len(series.link["drops"]), 1)
            self.assertAlmostEqual(series.link["drops"][0]["t"], 1000 * 0.02, delta=0.05)     # its own clock (decision 624): it began at 100
            g = BQ.read_log(series, "akit_1.wpilog")
            drop = g["electrical"]["link"]["drops"][0]
            self.assertFalse(drop["dip"])
            self.assertGreater(drop["low_v"], 10.0)
            self.assertEqual(drop["signal"], 44.0)


if __name__ == "__main__":
    unittest.main()
