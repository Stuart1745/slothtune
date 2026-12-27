"""Decision 482: the Driver Station's own reading of the laptop it runs on is read.

Every 10 s the Driver Station writes its laptop's CPU and battery in its log ("... DS Laptop: CPU 26%
Batt 35%."). Nothing read it. A battery number that falls is a laptop off its charger; on battery Windows
can slow the laptop and let its Wi-Fi adapter save power, and both make the link worse. The check that
asks whether Windows is kept from pausing the adapter ("the laptop plugged in") had no evidence at all.

On battery alone is a note, never a warning: at an event every match is driven on the laptop's battery.
It is a warning when the battery got low, or when the same session shows the link suffering. Plugged in
is never "fine": that says nothing of the laptop's settings.
"""

import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_dslog import dsevents_bytes, dslog_bytes, record
from slothtune.tests.test_ds_only_459 import session


def said(readings, every=10):
    """The Driver Station's line, one each ``every`` s, for ``[(cpu, battery), ...]``."""
    return [(5 + every * k, f"Info roboRIO: Disk Free 351 MB, Memory Free 96 MB. DS Laptop: CPU {c}% Batt {b}%.")
            for k, (c, b) in enumerate(readings)]


def battery(*points, cpu=25):
    return said([(cpu, b) for b in points])


def a_summary(events, **told):
    """A session driven from 1 s to 90 s of 100, with those messages. ``told``: what else it said."""
    recs = [record("teleop" if 1.0 <= i * D.PERIOD < 90.0 else "disabled") for i in range(int(100 / D.PERIOD))]
    s = D.summary(D.read_dslog(dslog_bytes(recs)), D.read_dsevents(dsevents_bytes(events)), "s", tests=[])
    if told:
        s["told"] = told
    return s


def laptop_checks(s):
    return {c["id"]: c for c in D.checks(s) if c["id"].startswith("dslog-laptop")}


class Reads(unittest.TestCase):
    def test_the_middle_cpu_and_how_far_the_battery_fell(self):
        got = D._laptop(said([(20, 50), (30, 50), (91, 49), (40, 47), (25, 47), (26, 46), (27, 46)]))
        self.assertEqual(got, {"lines": 7, "cpu_pct": 27, "battery": {"from": 50, "to": 46}})

    def test_on_its_charger_the_number_only_rises(self):
        self.assertIsNone(D._laptop(battery(40, 41, 43, 44, 46, 47))["battery"])

    def test_one_point_down_is_not_a_fall(self):
        self.assertIsNone(D._laptop(battery(50, 49, 50, 49, 50, 50))["battery"], "a number that rounds either way")
        self.assertEqual(D.LAPTOP_FELL, 2)

    def test_charged_then_unplugged_falls_from_the_highest_it_had_been(self):
        self.assertEqual(D._laptop(battery(40, 45, 50, 49, 47, 44))["battery"], {"from": 50, "to": 44})

    def test_plugged_back_in_it_still_ran_on_battery(self):
        self.assertEqual(D._laptop(battery(50, 46, 44, 45, 48, 50))["battery"], {"from": 50, "to": 44})

    def test_the_largest_of_two_falls(self):
        self.assertEqual(D._laptop(battery(50, 47, 60, 61, 55, 52, 51))["battery"], {"from": 61, "to": 51})

    def test_under_a_minute_of_readings_is_nothing(self):
        self.assertIsNone(D._laptop(battery(50, 45, 40, 35, 30)))
        self.assertEqual(D.LAPTOP_MIN_LINES, 6)

    def test_other_lines_are_not_readings(self):
        lines = [(k, "Info roboRIO: Disk Free 351 MB, Memory Free 96 MB.") for k in range(8)] + [(9, None)]
        self.assertIsNone(D._laptop(lines))

    def test_the_session_has_it(self):
        self.assertEqual(a_summary(battery(60, 58, 57, 55, 54, 52))["laptop"],
                         {"lines": 6, "cpu_pct": 25, "battery": {"from": 60, "to": 52}})
        self.assertIsNone(a_summary([])["laptop"])


class TheLinkCheck(unittest.TestCase):
    FELL = battery(60, 58, 57, 55, 54, 52)

    def test_on_battery_alone_is_a_note(self):
        """Every match at an event is driven on the laptop's battery: that alone is no trouble."""
        c = laptop_checks(a_summary(self.FELL))["dslog-laptop-battery"]
        self.assertEqual((c["level"], c["title"]), ("info", "The Driver Station laptop ran on battery: 60% down to 52%"))
        self.assertIn("In the session s,", c["why"])
        self.assertIn("plug the laptop in", c["why"])
        self.assertIn("Best performance", c["why"])
        self.assertNotIn("In the same session", c["why"])

    def test_a_low_battery_is_a_warning(self):
        c = laptop_checks(a_summary(battery(35, 34, 32, 31, 29, 28)))["dslog-laptop-battery"]
        self.assertEqual((c["level"], c["title"]), ("warn", "The Driver Station laptop ran on battery: 35% down to 28%"))
        still = laptop_checks(a_summary(battery(40, 38, 36, 34, 32, 30)))["dslog-laptop-battery"]
        self.assertEqual(still["level"], "info", "30% is not under it")
        self.assertEqual(D.LAPTOP_LOW_PCT, 30)

    def test_with_the_robot_cut_off_in_the_same_session_it_is_a_warning_that_says_so(self):
        outs = [{"at_s": 30.0, "n": 2, "enabled": True, "with": None}, {"at_s": 95.0, "n": 1, "enabled": False, "with": None}]
        c = laptop_checks(a_summary(self.FELL, timeouts=outs))["dslog-laptop-battery"]
        self.assertEqual(c["level"], "warn")
        self.assertIn("In the same session, the roboRIO stopped hearing the Driver Station 2 times.", c["why"],
                      "only the ones with the robot enabled")

    def test_a_timeout_with_the_robot_disabled_is_not_the_link_suffering(self):
        outs = [{"at_s": 95.0, "n": 3, "enabled": False, "with": None}]
        self.assertEqual(laptop_checks(a_summary(self.FELL, timeouts=outs))["dslog-laptop-battery"]["level"], "info")

    def test_the_driver_station_falling_behind_counts_from_where_its_own_finding_does(self):
        c = laptop_checks(a_summary(self.FELL, ds_slow=D.DS_SLOW_MIN))["dslog-laptop-battery"]
        self.assertEqual(c["level"], "warn")
        self.assertIn(f"the Driver Station said it fell behind {D.DS_SLOW_MIN} times", c["why"])
        few = laptop_checks(a_summary(self.FELL, ds_slow=D.DS_SLOW_MIN - 1))["dslog-laptop-battery"]
        self.assertEqual(few["level"], "info", "it falls behind once or twice as it starts")

    def test_both_are_said_together(self):
        outs = [{"at_s": 30.0, "n": 1, "enabled": True, "with": None}]
        c = laptop_checks(a_summary(self.FELL, timeouts=outs, ds_slow=7))["dslog-laptop-battery"]
        self.assertIn("the roboRIO stopped hearing the Driver Station 1 time and the Driver Station said it fell "
                      "behind 7 times.", c["why"])

    def test_plugged_in_is_never_called_fine(self):
        self.assertEqual(laptop_checks(a_summary(battery(40, 41, 43, 44, 46, 47))), {})
        self.assertEqual(laptop_checks(a_summary([])), {})

    def test_a_busy_laptop_is_a_warning(self):
        s = a_summary(said([(88, 80)] * 4 + [(91, 80)] * 3 + [(40, 80)] * 2))
        c = laptop_checks(s)["dslog-laptop-cpu"]
        self.assertEqual((c["level"], c["title"]),
                         ("warn", "The Driver Station laptop's CPU was at 88% or more for half the session"))
        self.assertNotIn("not keeping up", c["why"])
        self.assertNotIn("dslog-laptop-battery", laptop_checks(s))

    def test_a_busy_laptop_that_fell_behind_says_so(self):
        c = laptop_checks(a_summary(said([(90, 80)] * 7), ds_slow=3))["dslog-laptop-cpu"]
        self.assertIn("The Driver Station said it was not keeping up 3 times in the same session.", c["why"])

    def test_a_laptop_that_was_busy_now_and_then_is_nothing(self):
        self.assertEqual(laptop_checks(a_summary(said([(30, 80)] * 6 + [(93, 80)] * 4))), {})
        self.assertEqual(D.LAPTOP_BUSY_PCT, 85)


class Troubleshoot(unittest.TestCase):
    def test_the_check_about_the_adapter_and_the_charger_has_evidence_now(self):
        self.assertEqual(diagnose._named("comms_drops", "Adapter never paused")["auto"], {"net": ["dslog-laptop-battery"]})

    def test_a_busy_laptop_answers_the_link_check_of_a_jerky_robot(self):
        self.assertIn("dslog-laptop-cpu", diagnose._named("jerky", "Link steady in the log")["auto"]["net"])

    def the_check(self, level, sid="comms_drops", short="Adapter never paused", cid="dslog-laptop-battery",
                  title="The Driver Station laptop ran on battery: 45% down to 25%"):
        net = {"checks": [{"id": cid, "level": level, "title": title}]}
        return next(c for c in diagnose.evaluate(sid, net=net)["checks"] if c["short"] == short)

    def test_a_warning_suggests_no_with_the_reading(self):
        c = self.the_check("warn")
        self.assertEqual((c.get("suggest"), c.get("suggest_by"), c["evidence"]),
                         ("no", "net", ["The Driver Station laptop ran on battery: 45% down to 25%"]))

    def test_a_note_suggests_nothing(self):
        c = self.the_check("info")
        self.assertIsNone(c.get("suggest"), "on battery alone does not say the adapter was paused")
        self.assertIsNone(c.get("auto_answer"))

    def test_a_busy_laptop_suggests_the_link_was_not_steady(self):
        c = self.the_check("warn", "jerky", "Link steady in the log", "dslog-laptop-cpu",
                           "The Driver Station laptop's CPU was at 91% or more for half the session")
        self.assertEqual((c.get("suggest"), c.get("suggest_by")), ("no", "net"))
        self.assertIn("The Driver Station laptop's CPU was at 91% or more for half the session", c["evidence"])


def on_battery(a, b, **more):
    return dict({"laptop": {"lines": 30, "cpu_pct": 30, "battery": {"from": a, "to": b}}}, **more)


class AfterTheMatch(unittest.TestCase):
    def rows(self, *sessions):
        got = PM.ds_only(9990, 5, [(1000.0 * (len(sessions) - k), s) for k, s in enumerate(sessions)])
        return [x for x in got["issues"] if x["kind"] == "ds_battery"]

    def test_a_low_battery_is_a_trouble_followed_from_session_to_session(self):
        row, = self.rows(session("b", **on_battery(45, 25)), session("a", **on_battery(60, 52)))
        self.assertEqual((row["level"], row["counts"], row["symptom"]), ("warn", [0, 1], "comms_drops"))
        self.assertEqual(row["title"], "The Driver Station laptop ran on battery")
        self.assertEqual(len(row["causes"]), 3)
        self.assertEqual([i["text"] for e in row["evidence"] for i in e["items"]],
                         ["The Driver Station laptop ran on battery: 45% down to 25%."])

    def test_with_the_robot_cut_off_in_the_same_session_it_is_listed(self):
        told = {"timeouts": [{"at_s": 30.0, "n": 1, "enabled": True, "with": None}]}
        row, = self.rows(session("a", told=told, **on_battery(63, 54)))
        self.assertEqual(row["counts"], [1])

    def test_on_battery_alone_is_not_a_trouble(self):
        self.assertEqual(self.rows(session("a", **on_battery(60, 52))), [])

    def test_plugged_in_or_never_said_is_not_one(self):
        self.assertEqual(self.rows(session("a", laptop={"lines": 30, "cpu_pct": 30, "battery": None}), session("b")), [])

    def test_the_catalog_sends_it_to_a_real_problem(self):
        self.assertIn(PM.CATALOG["ds_battery"]["symptom"], diagnose.BY_ID)
        self.assertEqual(PM.CATALOG["ds_battery"]["level"], "warn")


if __name__ == "__main__":
    unittest.main()
