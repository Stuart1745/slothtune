"""Decision 500: what the FIRST Driver Station's beta (2027) logs that Sloth Tune did not read.

CAN use of each bus, the laptop's CPU and battery, its pings and its alerts. The keys and their types are
its published ones (LoggingKeys.md, its v2027.1.0-beta notes) and AdvantageScope 27.0.0-beta-2's layout;
there is no real log of one yet.
"""

import os
import tempfile
import unittest

from slothtune import dslog as D

PING = "Status/DriverStation/Ping/"
ROBOT = 0x0A112D02
TYPES = {bool: ("boolean", "appendBoolean"), int: ("int64", "appendInteger"), float: ("double", "appendDouble"),
         str: ("string", "appendString"), list: ("float[]", "appendFloatArray")}


def summary(series, name="FIRST_DS_20270109_160000_FMS_TXDAL_Q_12"):
    """``{key under /Dscomm/: [(seconds, value)]}`` written as a real log file, and read back."""
    from wpiutil import DataLogWriter

    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, name + ".wpilog")
        log = DataLogWriter(path)
        for key, vs in series.items():
            kind, put = TYPES[type(vs[0][1])]
            e = log.start("DS:/Dscomm/" + key, kind, "", 1)
            for t, v in vs:
                getattr(log, put)(e, v, int(t * 1e6) + 1)
        log.flush()
        log.stop()
        assert D.find_first_ds_logs([d]) == [path]
        return D.first_ds_file_summary(path)


def session(**more):
    """Heard from 1 s to 100 s, with a 10 s drop from 40 s."""
    return dict({"Status/Connection/UdpConnAddr": [(0, 0), (1, ROBOT), (40, 0), (50, ROBOT), (100, 0)],
                 "Status/Robot/StatusWord": [(0, 0), (10, 6)]}, **more)


def by(series):
    s = summary(series)
    return s, {c["id"]: c for c in D.checks(s)}


class Can(unittest.TestCase):
    def test_the_busiest_bus_is_named(self):
        s, c = by(session(**{"Status/Resources/CanBusUtilizations": [(t, [20.0, 82.0, 0.0]) for t in range(2, 39)]}))
        self.assertEqual((s["can_p95_pct"], s["can_bus"]), (82.0, 1))
        self.assertEqual((c["dslog-can"]["level"], c["dslog-can"]["title"]),
                         ("warn", "CAN bus 1, the busiest, was 82% busy typically, 82% at worst (95%) while enabled"))
        self.assertNotIn("CAN use", s["lacks"])

    def test_only_while_the_robot_was_heard(self):
        s, c = by(session(**{"Status/Resources/CanBusUtilizations": [(5, [30.0]), (45, [99.0])]}))
        self.assertEqual((s["can_p95_pct"], c["dslog-can"]["level"]), (30.0, "ok"))

    def test_none_is_said_to_be_missing(self):
        s, c = by(session())
        self.assertIsNone(s["can_p95_pct"])
        self.assertNotIn("dslog-can", c)
        self.assertIn("CAN use", c["dslog-format"]["why"])
        self.assertIn("its own ping results", c["dslog-format"]["why"])


class Laptop(unittest.TestCase):
    def test_battery_and_cpu(self):
        s, c = by(session(**{"Status/DriverStation/DsBattery": [(0, 40), (50, 33), (90, 25)],
                             "Status/DriverStation/DsCpuUtilization": [(t, 90.0) for t in range(0, 90, 5)]}))
        self.assertEqual((s["laptop"]["battery"], s["laptop"]["cpu_pct"]), ({"from": 40, "to": 25}, 90))
        self.assertEqual(c["dslog-laptop-battery"]["level"], "warn")
        self.assertIn("dslog-laptop-cpu", c)
        self.assertNotIn("every 10 s", c["dslog-laptop-cpu"]["why"])

    def test_no_battery_or_on_its_charger(self):
        for vs in ([(0, -1), (50, -1)], [(0, 80), (50, 95)]):
            s, c = by(session(**{"Status/DriverStation/DsBattery": vs}))
            self.assertNotIn("dslog-laptop-battery", c)


class Pings(unittest.TestCase):
    def pings(self, radio, robot, **more):
        return session(**dict({PING + "Radio": radio, PING + "Robot": robot}, **more))

    def test_the_radio_went_too(self):
        s, c = by(self.pings([(0, False), (1, True), (41, False), (49, True)], [(0, False), (1, True), (41, False), (50, True)]))
        self.assertEqual(s["drops"][0]["side"], "radio")
        self.assertIn("In 1 of them the robot's radio stopped answering", c["dslog-drops"]["why"])
        self.assertEqual(s["ping_bad"], {"the robot's radio": 1, "the robot controller": 1})
        self.assertIn("dslog-ping", c)
        self.assertNotIn("its own ping results", s["lacks"])

    def test_the_radio_answered_all_through_it(self):
        s, c = by(self.pings([(0, False), (1, True)], [(0, False), (1, True), (41, False), (50, True)]))
        self.assertEqual(s["drops"][0]["side"], "robot")
        self.assertIn("the radio kept answering and the robot controller did not", c["dslog-drops"]["why"])

    def test_pings_that_cannot_say(self):
        for radio, robot in (([(0, False)], [(0, False), (1, True), (41, False)]),      # never worked
                             ([(0, True)], [(0, True)])):                                # both answered
            s, c = by(self.pings(radio, robot))
            self.assertNotIn("side", s["drops"][0])
            self.assertNotIn("of them the", c["dslog-drops"]["why"])

    def test_a_short_drop_says_nothing(self):
        x = self.pings([(0, True), (40.1, False), (41, True)], [(0, True)])
        x["Status/Connection/UdpConnAddr"] = [(0, 0), (1, ROBOT), (40, 0), (41, ROBOT), (100, 0)]
        self.assertNotIn("side", by(x)[0]["drops"][0])

    def test_switched_off_and_no_field_are_not_failures(self):
        s, c = by(self.pings([(0, False), (1, True), (99.5, False)], [(0, False), (1, True), (101, False)],
                             **{PING + "Fms": [(0, False)]}))
        self.assertEqual(s["ping_bad"], {})
        self.assertNotIn("dslog-ping", c)


class Alerts(unittest.TestCase):
    def alert(self, level, key, text, active):
        base = f"Alerts/Robot/{level}/{key}/"
        return {base + "text": [(0, text)], base + "active": active}

    def test_errors_first_with_how_long(self):
        x = session(**self.alert(1, "slow", "Robot code is slow", [(0, 0), (10, 111), (30, 0), (60, 222), (70, 0)]))
        x.update(self.alert(0, "protocol", "Versions do not match", [(0, 5)]))
        x.update(self.alert(2, "hint", "A new version is out", [(0, 5)]))
        s, c = by(x)
        self.assertEqual([(a["level"], a["text"], a["times"], a["seconds"]) for a in s["alerts"]],
                         [("error", "Versions do not match", 1, 89.0), ("warning", "Robot code is slow", 2, 30.0)])
        self.assertEqual((c["dslog-ds-alerts"]["level"], c["dslog-ds-alerts"]["title"]),
                         ("warn", "The Driver Station raised 2 alerts: Versions do not match"))
        self.assertIn("Robot code is slow (warning, 30 s, 2 times)", c["dslog-ds-alerts"]["why"])

    def test_only_a_warning_is_a_note_and_one_before_the_robot_is_nothing(self):
        self.assertEqual(by(session(**self.alert(1, "a", "Late", [(10, 1), (12, 0)])))[1]["dslog-ds-alerts"]["level"], "info")
        self.assertNotIn("dslog-ds-alerts", by(session(**self.alert(0, "a", "No robot", [(0, 1), (0.9, 0)])))[1])

    def test_a_session_that_never_heard_the_robot_keeps_them(self):
        s, c = by(dict({"Status/Connection/UdpConnAddr": [(0, 0), (30, 0)]}, **self.alert(0, "a", "No robot", [(0, 1)])))
        self.assertEqual(c["dslog-ds-alerts"]["level"], "warn")
        self.assertNotIn("while the robot was connected", c["dslog-ds-alerts"]["why"])

    def test_one_with_no_text_is_named_by_its_id(self):
        s, _ = by(session(**{"Alerts/Robot/0/some/id/active": [(10, 7)]}))
        self.assertEqual(s["alerts"][0]["text"], "some/id")


class Names(unittest.TestCase):
    def test_every_filename_it_writes_is_found(self):
        """The new form (the time first) and the older match form (the time last)."""
        for name in ("FIRST_DS_20270109_160000", "FIRST_DS_20270109_160000.123456_TIMED_Shop_P_3(2)",
                     "FIRST_DS_FMS_TXDAL_Q_12_20270109_160000"):
            self.assertEqual(summary(session(), name)["name"], name)


if __name__ == "__main__":
    unittest.main()
