"""Decision 483: the brownout flag as the robot is switched off is not a brownout.

The roboRIO raises its brownout flag when its input voltage falls too low. That also happens as its power
is switched off, and the last packets the Driver Station hears can carry the flag. In the real sessions on
this laptop that was every "brownout" there is: two sessions, both with the robot disabled, one last
reading near 9.4 V, and the robot never heard again. The link check called each a failed battery, and
"lowest 9.44 V" was the robot's power going, not the battery's low.

A brownout while driving is still one, whatever follows: a robot that browns out and then dies lost its
power under load.
"""

import unittest

from slothtune import activity as A, diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_dslog import dslog_bytes, record

OFF = dict(volts=9.4, brownout=True)        # what the real ones read


def log_of(*parts):
    """``(seconds, mode, {record's own})`` after each other. ``mode`` None: nothing heard from the robot."""
    recs = []
    for secs, mode, more in parts:
        recs += [record(mode, **more) for _ in range(int(round(secs / D.PERIOD)))]
    return D.read_dslog(dslog_bytes(recs))


def switched_off():
    """Disabled at 12.0 V, the flag for 0.24 s at 9.4 V, then nothing for 2 s and the log ends."""
    return log_of((5, "disabled", dict(volts=12.0)), (0.24, "disabled", OFF), (2, None, dict(volts=9.4)))


def driven_off():
    """Driven for 12 s at 12.0 V, then switched off as above (decision 685: only a driven robot clears its battery)."""
    return log_of((12, "teleop", dict(volts=12.0)), (5, "disabled", dict(volts=12.0)), (0.24, "disabled", OFF), (2, None, dict(volts=9.4)))


def sagged():
    """Driving, the flag for 0.2 s at 6.4 V, driving on."""
    return log_of((5, "teleop", dict(volts=11.8)), (0.2, "teleop", dict(volts=6.4, brownout=True)),
                  (5, "teleop", dict(volts=11.5)))


class WhichIsWhich(unittest.TestCase):
    def test_the_battery_sagging_while_driving_is_a_brownout(self):
        self.assertEqual(D.brownouts(sagged()), ([(250, 10)], []))

    def test_the_flag_as_the_robot_is_switched_off_is_not(self):
        self.assertEqual(D.brownouts(switched_off()), ([], [(250, 12)]))

    def test_a_roborio_that_never_ran_robot_code(self):
        """It answers with a voltage and no mode; one record with the flag, and the log ends 2 s later."""
        log = log_of((5, None, dict(volts=12.3)), (0.02, None, dict(volts=9.5, brownout=True)), (2, None, dict(volts=9.5)))
        self.assertEqual(D.brownouts(log), ([], [(250, 1)]))

    def test_switched_on_again_later_it_was_still_switched_off(self):
        log = log_of((5, "disabled", {}), (0.1, "disabled", OFF), (30, None, {}), (10, "disabled", {}))
        self.assertEqual(D.brownouts(log), ([], [(250, 5)]))

    def test_a_robot_that_stays_was_not_switched_off(self):
        """Disabled, the flag, and the robot goes on answering: its battery is that low at rest."""
        log = log_of((5, "disabled", {}), (0.2, "disabled", dict(volts=6.2, brownout=True)), (10, "disabled", dict(volts=7.0)))
        self.assertEqual(D.brownouts(log), ([(250, 10)], []))

    def test_a_robot_heard_again_within_the_five_seconds_was_not_switched_off(self):
        log = log_of((5, "disabled", {}), (0.2, "disabled", OFF), (3, None, {}), (10, "disabled", {}))
        self.assertEqual(D.brownouts(log), ([(250, 10)], []), "a roboRIO takes far longer than 3 s to start")

    def test_driving_just_before_it_is_a_brownout_even_when_the_robot_dies(self):
        """It lost its power under load: a battery lead, the main breaker."""
        log = log_of((5, "teleop", {}), (1, "disabled", {}), (0.1, "disabled", OFF), (2, None, {}))
        self.assertEqual(D.brownouts(log), ([(300, 5)], []))
        self.assertEqual(D.BROWN_DRIVEN_S, 2.0)

    def test_driven_longer_ago_is_not_driving(self):
        log = log_of((5, "teleop", {}), (3, "disabled", {}), (0.1, "disabled", OFF), (2, None, {}))
        self.assertEqual(D.brownouts(log), ([], [(400, 5)]))

    def test_a_second_dip_right_after_a_real_one_is_real_too(self):
        """A robot browning out reads disabled between its dips. The last one here is 3 s after the driving
        stopped, and 1.5 s after the dip before it."""
        log = log_of((5, "teleop", {}), (1.5, "disabled", {}), (0.1, "disabled", OFF), (1.5, "disabled", {}),
                     (0.1, "disabled", OFF), (2, None, {}))
        self.assertEqual(D.brownouts(log), ([(325, 5), (405, 5)], []))

    def test_a_long_one_at_rest_is_the_battery(self):
        """A roboRIO whose power is going says so for a moment. For 3 s, it still has power."""
        log = log_of((5, "disabled", {}), (3, "disabled", dict(volts=6.0, brownout=True)))
        self.assertEqual(D.brownouts(log), ([(250, 150)], []))
        self.assertEqual(D.BROWN_OFF_MAX_S, 1.0)

    def test_none_is_none(self):
        self.assertEqual(D.brownouts(log_of((5, "teleop", {}))), ([], []))


def link_check(s):
    return next((c for c in D.checks(s) if c["id"] == "dslog-brownout"), None)


class TheSession(unittest.TestCase):
    def test_switched_off_is_no_brownout_and_not_the_batterys_lowest(self):
        s = D.summary(switched_off(), (), "s", tests=[])
        self.assertEqual((s["brownouts"], s["switched_off"], s["min_volts"]), (0, 1, 12.0))
        c = link_check(s)
        # Decision 685: it was never enabled, so it clears nothing either; the reason for the flag stays.
        self.assertEqual((c["level"], c["title"]), ("info", "No brownout, but the robot was never enabled (lowest 12 V)"))
        self.assertIn("as the robot was switched off", c["why"])
        self.assertIn("not counted", c["why"])
        s = D.summary(driven_off(), (), "s", tests=[])
        self.assertEqual((s["brownouts"], s["switched_off"], s["min_volts"]), (0, 1, 12.0))
        c = link_check(s)
        self.assertEqual((c["level"], c["title"]), ("ok", "No brownout (lowest 12 V)"))
        self.assertIn("The battery held up.", c["why"])
        self.assertIn("as the robot was switched off", c["why"])
        self.assertIn("not counted", c["why"])

    def test_the_voltage_falling_just_before_the_flag_is_left_out_too(self):
        log = log_of((5, "disabled", dict(volts=12.0)), (0.5, "disabled", dict(volts=10.5)), (0.2, "disabled", OFF),
                     (2, None, dict(volts=9.4)))
        self.assertEqual(D.summary(log, (), "s", tests=[])["min_volts"], 12.0)

    def test_a_low_reading_earlier_in_that_session_is_still_its_lowest(self):
        log = log_of((5, "teleop", dict(volts=8.0)), (5, "disabled", dict(volts=12.0)), (0.2, "disabled", OFF),
                     (2, None, dict(volts=9.4)))
        s = D.summary(log, (), "s", tests=[])
        self.assertEqual((s["brownouts"], s["switched_off"], s["min_volts"]), (0, 1, 8.0))

    def test_a_real_one_is_as_before(self):
        s = D.summary(sagged(), (), "s", tests=[])
        self.assertEqual((s["brownouts"], s["switched_off"], s["min_volts"]), (1, 0, 6.4))
        c = link_check(s)
        self.assertEqual((c["level"], c["title"]), ("fail", "Browned out 1 time (lowest 6.4 V)"))

    def test_with_neither_nothing_is_said_of_it(self):
        c = link_check(D.summary(log_of((12, "teleop", dict(volts=11.8))), (), "s", tests=[]))
        self.assertEqual((c["level"], c["why"]), ("ok", "The battery held up."))

    def test_a_session_that_never_heard_the_robot_says_nothing_of_the_battery(self):
        log = log_of((5, None, dict(volts=12.3)), (0.02, None, dict(volts=9.5, brownout=True)), (2, None, dict(volts=9.5)))
        s = D.summary(log, (), "s", tests=[])
        self.assertEqual((s["brownouts"], s["switched_off"], s["min_volts"]), (0, 1, None))
        self.assertIsNone(link_check(s), 'it was "Browned out 1 time"')


class TheTimeline(unittest.TestCase):
    def marks(self, log):
        return [m for m in A.read_ds(log, (), "a session")["marks"] if m["kind"] in ("brownout", "power_off")]

    def test_switched_off_is_a_note(self):
        m, = self.marks(switched_off())
        self.assertEqual((m["kind"], m["level"], m["t"], m["t1"]), ("power_off", "info", 5.0, 5.24))
        self.assertIn("The robot was switched off", m["text"])
        self.assertIn("Not a brownout", m["text"])

    def test_a_real_one_is_an_error(self):
        m, = self.marks(sagged())
        self.assertEqual((m["kind"], m["level"]), ("brownout", "error"))
        self.assertIn("Brownout for 0.20 s", m["text"])

    def test_a_note_is_not_a_moment_to_look_at(self):
        self.assertEqual(A.read_ds(switched_off(), (), "a session")["moments"], 0)


class Elsewhere(unittest.TestCase):
    def test_after_the_match_lists_no_brownout_for_it(self):
        off = dict(D.summary(switched_off(), (), "a", tests=[]), team=9990)
        real = dict(D.summary(sagged(), (), "b", tests=[]), team=9990)
        got = PM.ds_only(9990, 5, [(2000.0, real), (1000.0, off)])
        row, = [x for x in got["issues"] if x["kind"] == "brownout"]
        self.assertEqual(row["counts"], [0, 1], "the session it was switched off in has none")

    def test_troubleshoot_no_longer_answers_no_for_it(self):
        """Three checks read this line. A robot that was switched off answered each "not fine"."""
        asks = [(s["id"], c["short"]) for s in diagnose.SYMPTOMS for c in s["checks"]
                if "dslog-brownout" in (c.get("auto") or {}).get("net", [])]
        self.assertEqual(len(asks), 3)
        # Decision 685: switched off without ever being enabled says nothing of the battery under load.
        for log, want in ((switched_off(), (None, None)), (driven_off(), (None, "yes")), (sagged(), ("no", None))):
            net = {"checks": D.checks(D.summary(log, (), "s", tests=[]))}
            for sid, short in asks:
                c = next(x for x in diagnose.evaluate(sid, net=net)["checks"] if x["short"] == short)
                self.assertEqual((c.get("auto_answer"), c.get("suggest")), want, (sid, short))


if __name__ == "__main__":
    unittest.main()
