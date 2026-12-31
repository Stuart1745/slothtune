"""Decision 762: a connected robot answers the checks that ask what it shows while it sits still.

With a robot connected, 41 Test pages said "Answer from: The robot, live" and 35 of them showed nothing
from it. The robot's own checks speak only when something is wrong, and only three readings could say
"fine": not E-stopped, the battery at rest, the SPARKs' settings. So "Does the Live view's gyro say
connected and ready?" sent a student to another tab to read what Sloth Tune was already holding.

Six checks ask exactly that kind of thing: is every controller heard on CAN, does a SPARK report a fault,
is the gyro connected and ready. Each now gets the reading itself, as a suggestion the student still
answers: "The robot says, right now: All 8 swerve motor controllers answer on CAN. Press Yes if you agree."
A controller that is not heard, or a fault, is named and suggests No.

What is fine now may not have been an hour ago, so a warning from a log on the same check outranks a
reading that is fine. A SPARK that is not heard reports no fault, which is not "no fault". And the
simulator gives none of these: the library counts every simulated controller as heard."""

import unittest
from pathlib import Path
from unittest import mock

from slothtune import diagnose as D, server

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")

NAMES = ["frontleft", "frontright", "backleft", "backright"]
NEW = ("live-can-heard", "live-swerve-heard", "live-swerve-faults", "live-sparks-fine", "live-gyro")
SIX = {
    ("pod_not_moving", "Module's controllers on the bus"): ["live-swerve-heard"],
    ("pod_not_moving", "No faults on that module"): ["live-swerve-faults"],
    ("can_errors", "Every controller heard"): ["live-can-heard"],
    ("sim_ok_robot_wrong", "Every SPARK answers, no faults"): ["live-sparks-fine"],
    ("nothing_moves", "Every SPARK on CAN"): ["live-sparks-fine"],
    ("gyro", "Gyro connected and ready"): ["live-gyro"],
}


def snap(**over):
    """A made-up robot at rest: four modules' eight controllers and two more motors, all heard, no faults."""
    motors = [{"name": f"{n} {p}", "present": 1.0, "flags": ""} for n in NAMES for p in ("drive", "steer")]
    motors += [{"name": "arm", "present": 1.0, "flags": ""}, {"name": "roller", "present": 1.0, "flags": ""}]
    live = {"mode": "DISABLED", "battery": 12.9, "motors": motors, "faults": ["", "", "", ""],
            "sticky": [{"name": m["name"], "faults": [], "sticky_faults": [], "warnings": [], "sticky_warnings": []}
                       for m in motors],
            "gyro": ["navX", "connected", "ready", ""]}
    live.update(over)
    return live


def off(live, *names):
    for m in live["motors"]:
        if m["name"] in names:
            m["present"] = 0.0
    return live


def said(live, names=NAMES, **kw):
    return {x["id"]: x for x in D.live_checks(live, names=names, **kw)}


def check(sid, short, **kw):
    ev = D.evaluate(sid, **kw)
    return next(c for c in ev["checks"] if c["short"] == short)


class TheReadings(unittest.TestCase):
    def test_a_robot_at_rest_with_everything_there(self):
        got = said(snap())
        self.assertEqual({k: (got[k]["level"], got[k]["title"]) for k in NEW}, {
            "live-can-heard": ("ok", "All 10 motor controllers in the Motors tab answer on CAN"),
            "live-swerve-heard": ("ok", "All 8 swerve motor controllers answer on CAN"),
            "live-swerve-faults": ("ok", "No swerve SPARK reports a fault"),
            "live-sparks-fine": ("ok", "All 10 motor controllers in the Motors tab answer on CAN, with no faults"),
            "live-gyro": ("ok", "The gyro is connected and ready"),
        })

    def test_they_are_marked_as_of_this_moment_and_the_older_ones_are_not(self):
        got = said(snap())
        self.assertEqual({k for k, x in got.items() if x.get("moment")}, set(NEW))
        self.assertEqual(set(got) - set(NEW), {"live-estop", "live-battery-rest"})

    def test_a_controller_that_is_not_heard_is_named(self):
        got = said(off(snap(), "frontleft steer"))
        for k in ("live-can-heard", "live-swerve-heard", "live-sparks-fine"):
            self.assertEqual((got[k]["level"], got[k]["title"]), ("warn", "frontleft steer does not answer on CAN"), k)

    def test_a_silent_spark_reports_no_fault_which_is_not_no_fault(self):
        # Decision 492: a controller that is off the bus has no fault frame to read, so its line is empty.
        got = said(off(snap(), "frontleft steer"))
        self.assertNotIn("live-swerve-faults", got)
        self.assertEqual(got["live-sparks-fine"]["level"], "warn")

    def test_a_silent_mechanism_motor_is_not_the_swerve(self):
        got = said(off(snap(), "arm"))
        self.assertEqual(got["live-swerve-heard"]["level"], "ok")
        self.assertEqual(got["live-swerve-faults"]["level"], "ok")
        self.assertEqual(got["live-can-heard"]["title"], "arm does not answer on CAN")

    def test_many_are_counted_not_listed(self):
        got = said(off(snap(), "frontleft drive", "frontleft steer", "backleft drive", "arm", "roller"))
        self.assertEqual(got["live-can-heard"]["title"],
                         "frontleft drive, frontleft steer, backleft drive and 2 more do not answer on CAN")
        self.assertEqual(got["live-swerve-heard"]["title"],
                         "frontleft drive, frontleft steer and backleft drive do not answer on CAN")
        self.assertEqual(said(off(snap(), "arm", "roller"))["live-can-heard"]["title"], "arm and roller do not answer on CAN")

    def test_a_modules_fault_is_told_with_its_module(self):
        got = said(snap(faults=["", "", "steer sensor fault", ""]))
        self.assertEqual((got["live-swerve-faults"]["level"], got["live-swerve-faults"]["title"]),
                         ("warn", "A fault on backleft: steer sensor fault"))
        self.assertEqual(got["live-sparks-fine"]["title"], "A fault on backleft: steer sensor fault")
        self.assertEqual(got["live-can-heard"]["level"], "ok")

    def test_any_watched_sparks_fault_or_failure_counts(self):
        live = snap()
        live["sticky"][8]["faults"] = ["Sensor", "Can"]
        got = said(live)
        self.assertEqual(got["live-sparks-fine"]["title"], "A fault on arm: Sensor, Can")
        self.assertEqual(got["live-swerve-faults"]["level"], "ok")
        live = snap()
        live["motors"][9]["flags"] = "motor unplugged"
        self.assertEqual(said(live)["live-sparks-fine"]["title"], "A fault on roller: motor unplugged")

    def test_both_wrong_are_both_told(self):
        live = off(snap(), "arm")
        live["sticky"][0]["faults"] = ["Sensor"]
        self.assertEqual(said(live)["live-sparks-fine"]["title"],
                         "arm does not answer on CAN; A fault on frontleft drive: Sensor")

    def test_the_gyro(self):
        for words, title in ((["navX", "NOT CONNECTED", "ready", ""], "The gyro says: NOT CONNECTED, ready"),
                             (["navX", "connected", "calibrating", ""], "The gyro says: connected, calibrating"),
                             (["navX", "connected", "ready", "hardware"], "The gyro says: connected, ready, hardware")):
            got = said(snap(gyro=words))["live-gyro"]
            self.assertEqual((got["level"], got["title"]), ("warn", title))

    def test_never_an_answer_only_a_suggestion(self):
        live = off(snap(faults=["x", "", "", ""], gyro=["navX", "NOT CONNECTED", "calibrating", "f"]), "arm", "backright drive")
        levels = {x["level"] for x in said(live).values() if x.get("moment")}
        self.assertEqual(levels, {"warn"})

    def test_a_robot_that_does_not_say_gets_nothing(self):
        self.assertEqual(set(said({"mode": "DISABLED"})), {"live-estop"})
        # An older library: no list of each SPARK's faults, so "no faults" on all of them is not said.
        got = said(snap(sticky=[]))
        self.assertNotIn("live-sparks-fine", got)
        self.assertEqual(got["live-can-heard"]["level"], "ok")
        # One watched motor the list of faults leaves out: the same.
        live = snap()
        del live["sticky"][9]
        self.assertNotIn("live-sparks-fine", said(live))
        # Without the modules' names, nothing is said about the swerve.
        got = said(snap(), names=None)
        self.assertEqual({k for k in NEW if k in got}, {"live-can-heard", "live-gyro"})
        # A gyro line too short to read, a fault list of another length.
        got = said(snap(gyro=["navX"], faults=["", ""]))
        self.assertEqual({k for k in NEW if k in got}, {"live-can-heard", "live-swerve-heard"})

    def test_the_simulator_gives_none_of_them(self):
        got = said(snap(), hardware=False)
        self.assertEqual({k for k in NEW if k in got}, set())
        self.assertIn("live-estop", got)


class TheChecks(unittest.TestCase):
    def test_six_checks_read_them(self):
        self.assertEqual(D.MOMENT_EVIDENCE, SIX)
        for (sid, short), ids in SIX.items():
            self.assertEqual(D._named(sid, short)["auto"]["live"], ids, (sid, short))

    def test_each_is_asked_of_a_robot_that_is_disabled(self):
        for sid, short in SIX:
            self.assertEqual(D._named(sid, short)["where"], "DISABLED", (sid, short))

    def test_sixteen_checks_read_the_robot_itself_now(self):
        ids = [x for s in D.SYMPTOMS for c in s["checks"] for x in (c.get("auto") or {}).get("live") or []]
        self.assertEqual(len(ids), 16)
        self.assertEqual(set(ids), set(NEW) | {"live-estop", "live-battery-rest", "live-spark-settings"})

    def test_every_reading_asked_for_is_one_the_robot_can_give(self):
        got = said(snap())
        for ids in SIX.values():
            for x in ids:
                self.assertIn(x, got)


class TheAnswer(unittest.TestCase):
    def test_fine_now_suggests_yes_with_the_reading(self):
        now = D.live_checks(snap(), names=NAMES)
        for (sid, short), ids in SIX.items():
            c = check(sid, short, live=now)
            self.assertEqual((c.get("auto_answer"), c.get("suggest"), c.get("suggest_by")), (None, "yes", "live"), (sid, short))
            self.assertEqual(c["evidence"], [x["title"] for x in now if x["id"] in ids], (sid, short))

    def test_not_fine_now_suggests_no_and_names_it(self):
        now = D.live_checks(off(snap(gyro=["navX", "NOT CONNECTED", "ready", ""]), "backright steer"), names=NAMES)
        c = check("pod_not_moving", "Module's controllers on the bus", live=now)
        self.assertEqual((c.get("auto_answer"), c["suggest"], c["suggest_by"], c["evidence"]),
                         (None, "no", "live", ["backright steer does not answer on CAN"]))
        c = check("gyro", "Gyro connected and ready", live=now)
        self.assertEqual((c["suggest"], c["evidence"]), ("no", ["The gyro says: NOT CONNECTED, ready"]))
        # The fault reading has nothing to say about a module with a silent SPARK: the page asks, as before.
        c = check("pod_not_moving", "No faults on that module", live=now)
        self.assertNotIn("suggest", c)

    def test_the_robots_own_flag_still_answers(self):
        now = D.live_checks(snap(), names=NAMES)
        flags = [{"rule": "gyro_problem", "module": None, "text": "gyro is not connected, still calibrating, or faulted"}]
        c = check("gyro", "Gyro connected and ready", live=now, monitor_flags=flags)
        self.assertEqual(c["auto_answer"], "no")
        self.assertNotIn("suggest", c)

    def test_a_logs_warning_outranks_fine_right_now(self):
        now = D.live_checks(snap(), names=NAMES)
        net = {"checks": [{"id": "dslog-can-gone", "level": "warn", "title": "A SPARK went quiet twice in the last session"}]}
        for sid, short in (("pod_not_moving", "Module's controllers on the bus"), ("nothing_moves", "Every SPARK on CAN")):
            c = check(sid, short, live=now, net=net)
            self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]),
                             ("no", "net", ["A SPARK went quiet twice in the last session"]), (sid, short))

    def test_but_not_what_the_robot_shows_wrong_now(self):
        now = D.live_checks(off(snap(), "backright steer"), names=NAMES)
        net = {"checks": [{"id": "dslog-can-gone", "level": "warn", "title": "A SPARK went quiet twice in the last session"}]}
        c = check("pod_not_moving", "Module's controllers on the bus", live=now, net=net)
        self.assertEqual((c["suggest"], c["suggest_by"], c["evidence"]), ("no", "live", ["backright steer does not answer on CAN"]))

    def test_a_log_that_found_it_fine_does_not_hide_the_reading(self):
        now = D.live_checks(snap(), names=NAMES)
        net = {"checks": [{"id": "dslog-gyro-config", "level": "ok", "title": "The gyro configured"}]}
        c = check("gyro", "Gyro connected and ready", live=now, net=net)
        self.assertEqual((c["suggest"], c["suggest_by"]), ("yes", "live"))

    def test_the_older_readings_keep_their_rank(self):
        # Decision 480: E-stopped or not is a state, not a moment: it still outranks an older log's warning.
        src = D.evaluate.__doc__
        self.assertIn("What the robot says now outranks a warning from an older log on the same check.", src)
        fine = [{"id": "live-estop", "level": "ok", "title": "The robot says it is not E-stopped"}]
        c = check("wont_enable", "Not E-stopped", live=fine)
        self.assertEqual((c["suggest"], c["suggest_by"]), ("yes", "live"))

    def test_run_diagnostics_is_unchanged(self):
        # A suggestion is not a finding: the sweep of every problem lists only what answers.
        bad = D.live_checks(off(snap(gyro=["navX", "NOT CONNECTED", "ready", ""]), "arm"), names=NAMES)
        self.assertEqual(D.sweep([], [], None, bad), D.sweep([], [], None, []))


class _Link:
    def __init__(self, live, info=True):
        self._live = live
        if info:
            self.robot_info = lambda: {"modules": list(NAMES)}

    def is_connected(self):
        return True

    def live(self):
        return self._live


class TheServer(unittest.TestCase):
    def evidence(self, link, target="robot"):
        with mock.patch.object(server.S, "link", link), mock.patch.object(server.S, "target", target), \
                mock.patch.object(server, "_spark_settings", lambda motors: None), \
                mock.patch.object(server, "_trace", lambda *a, **k: None):
            return {x["id"]: x["level"] for x in server._live_evidence()}

    def test_a_real_robot_is_read(self):
        got = self.evidence(_Link(snap()))
        self.assertEqual({k: got.get(k) for k in NEW}, dict.fromkeys(NEW, "ok"))

    def test_the_simulator_is_not(self):
        got = self.evidence(_Link(snap()), target="sim")
        self.assertEqual(set(got), {"live-estop"})

    def test_a_link_without_the_modules_names_still_gives_the_rest(self):
        got = self.evidence(_Link(snap(), info=False))
        self.assertEqual({k for k in NEW if k in got}, {"live-can-heard", "live-gyro"})
        self.assertIn("live-battery-rest", got)


class ThePage(unittest.TestCase):
    def test_it_is_shown_as_what_the_robot_says_right_now(self):
        self.assertIn('live: "The robot says, right now:"', JS)
        yes = next(x for x in JS.split("\n") if 'k.suggest === "yes" && WHO_SAYS[k.suggest_by]' in x)
        self.assertIn('(k.evidence || []).join("; ")', yes)
        self.assertIn("<span>Press Yes if you agree.</span>", yes)
        no = next(x for x in JS.split("\n") if x.lstrip().startswith('if (k.suggest === "no") return'))
        self.assertIn("WHO_SAYS[k.suggest_by]", no)
        self.assertIn("Press No if you agree.", no)

    def test_those_checks_say_the_robot_answers(self):
        # The "Answer from" row names the robot for a check with a live reading.
        self.assertIn('(au.monitor || au.live) && "robot"', JS)


if __name__ == "__main__":
    unittest.main()
