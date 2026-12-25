"""Decision 439: just off the field. With the robot still on, one list of what to fix or look at before
the next match: what the robot counted since it was switched on, what it shows now, and what the match's
log says, each beside where it came from. It names the device and the count, never a cause it can't see."""

import os
import unittest

from slothtune import offfield as O

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def motor(name, **more):
    return dict({"name": name, "present": 1.0, "dropouts": 0.0, "resets": 0.0, "brownouts": 0.0, "temp": 35.0,
                 "heat_pct": 10.0, "stage": "OK", "flags": "", "history": ""}, **more)


def live(*motors, t=900.0, **more):
    return dict({"t": t, "motors": list(motors), "can": [0.4, 0, 0, 0, 0, 0], "can_buses": {},
                 "battery_rest": 12.6, "battery_id": "7", "battery_fresh": "fresh"}, **more)


def keys(items):
    return [x["key"] for x in items]


def issue(kind="brownout", level="bad", title="The robot browned out", texts=("teleop +31.8 s: Brownout for 0.20 s.",), **more):
    return dict({"key": kind + ":", "kind": kind, "level": level, "title": title, "what": "",
                 "evidence": [{"match": "the match", "file": "m.wpilog", "count": len(texts),
                               "items": [{"text": t, "source": "match log m.wpilog"} for t in texts], "more": 0}],
                 "where": ["The battery's leads."], "symptom": "cuts_out", "learn": ["voltage_sag"],
                 "causes": [{"likely": "common", "cause": "A tired battery", "check": "Its resistance.", "fix": "Swap it."}]},
                **more)


class WhatTheRobotCounted(unittest.TestCase):
    def test_a_robot_with_nothing_wrong_has_no_items(self):
        self.assertEqual(O.since_boot(live(motor("shooter"), motor("intake"))), [])

    def test_one_motor_that_dropped_is_named_with_its_count_and_its_plugs(self):
        x, = O.since_boot(live(motor("shooter", dropouts=3.0), motor("intake")))
        self.assertEqual((x["key"], x["level"], x["source"]), ("drops", "bad", O.BOOT))
        self.assertIn("shooter", x["title"])
        self.assertEqual(x["seen"], ["shooter: 3 times"])
        self.assertIn("CAN plugs", x["where"])
        self.assertEqual(x["symptom"], "cuts_out")

    def test_several_dropping_point_at_what_they_share(self):
        x, = O.since_boot(live(*[motor(n, dropouts=1.0) for n in ("a", "b", "c")]))
        self.assertTrue(x["title"].startswith("3 motor controllers"))
        self.assertIn("What they share", x["where"])
        self.assertEqual(x["seen"], ["a: once", "b: once", "c: once"])

    def test_a_restart_is_power_and_one_low_voltage_alone_is_only_a_look(self):
        got = O.since_boot(live(motor("arm", resets=2.0), motor("intake", brownouts=1.0)))
        by = {x["key"]: x for x in got}
        self.assertEqual(by["restarts"]["level"], "bad")
        self.assertIn("power", by["restarts"]["where"])
        self.assertEqual(by["lowv"]["level"], "warn")

    def test_a_motor_not_answering_now_comes_first_in_the_report(self):
        r = O.report(live(motor("arm", present=0.0), motor("intake", temp=82.0)), connected=True)
        self.assertEqual(keys(r["items"]), ["gone", "hot"])
        self.assertEqual(r["items"][0]["source"], O.NOW)
        self.assertEqual(r["counts"], {"bad": 1, "warn": 1, "info": 0})

    def test_the_bus_shutting_down_is_worse_than_errors_on_its_counters(self):
        off, = O.since_boot(live(can=[0.5, 2, 0, 0, 0, 0]))
        self.assertEqual((off["key"], off["level"]), ("busoff:", "bad"))
        self.assertIn("twice", off["title"])
        err, = O.since_boot(live(can=[0.5, 0, 1, 40, 3, 0]))
        self.assertEqual((err["key"], err["level"]), ("canerr:", "warn"))
        self.assertIn("40 receive errors", err["seen"][0])

    def test_each_bus_is_named_when_there_are_two(self):
        got = O.since_boot(live(can_buses={"0": [0.3, 0, 0, 0, 0, 0], "1": [0.3, 1, 0, 0, 0, 0]}))
        self.assertEqual(keys(got), ["busoff:1"])
        self.assertTrue(got[0]["title"].startswith("CAN bus 1"))

    def test_a_fault_now_is_bad_and_one_latched_earlier_is_a_look(self):
        got = O.since_boot(live(motor("arm", flags="motor unplugged"),
                                motor("intake", history="faults since last cleared: sensor")))
        by = {x["key"]: x for x in got}
        self.assertEqual(by["faults"]["level"], "bad")
        self.assertEqual(by["latched"]["level"], "warn")
        self.assertIn("Clear sticky faults", by["latched"]["do"])
        self.assertEqual(by["latched"]["seen"], ["intake: faults since last cleared: sensor"])

    def test_a_hot_motor_is_a_look_and_one_the_guard_cut_is_bad(self):
        warm, = O.since_boot(live(motor("arm", temp=75.0, heat_pct=40.0)))
        self.assertEqual(warm["level"], "warn")
        cut, = O.since_boot(live(motor("arm", temp=96.0, heat_pct=100.0, stage="SHUTOFF")))
        self.assertEqual(cut["level"], "bad")
        self.assertIn("cut its current", cut["seen"][0])

    def test_empty_and_missing_numbers_are_not_counts(self):
        m = motor("arm", dropouts=None, resets=float("nan"), temp=None, heat_pct=None, present=None)
        self.assertEqual(O.since_boot(live(m)), [])


class WhatElseItShows(unittest.TestCase):
    def test_a_live_check_is_listed_unless_the_counts_already_name_its_motor(self):
        flags = [{"rule": "motor_hot", "module": "arm", "symptom": "motor_hot", "text": "arm motor is hot.", "detail": "82 C"},
                 {"rule": "gyro_problem", "module": None, "symptom": "gyro", "text": "The robot: the gyro has a problem.", "detail": ""}]
        got = O.since_boot(live(motor("arm", temp=82.0)), flags)
        self.assertEqual(keys(got), ["hot", "flag:gyro_problem:"])
        self.assertEqual(got[1]["symptom"], "gyro")

    def test_the_robots_alerts_are_listed_as_they_are_worded(self):
        got = O.since_boot(live(), alerts=[("error", "Arm encoder unplugged"), ("warning", "Low on memory")])
        self.assertEqual([(x["level"], x["title"]) for x in got], [("bad", "Arm encoder unplugged"), ("warn", "Low on memory")])

    def test_a_radio_that_is_not_answering_is_a_look_and_no_radio_data_is_nothing(self):
        self.assertEqual(keys(O.since_boot(live(), radio={"connected": False, "status": ""})), ["radio"])
        self.assertEqual(O.since_boot(live(), radio={"connected": True, "status": "ACTIVE"}), [])
        self.assertEqual(O.since_boot(live(), radio=None), [])

    def test_the_brownout_guard_stepping_in_is_worth_knowing(self):
        x, = O.since_boot(live(), guard={"brownout": {"last": "Brownout guard trimmed the drive for 0.4 s."}})
        self.assertEqual((x["key"], x["level"]), ("trim", "info"))
        self.assertEqual(O.since_boot(live(), guard={"brownout": {"last": ""}}), [])
        self.assertEqual(O.since_boot(live(), guard={"brownout": None}), [])

    def test_a_used_battery_is_swapped_and_a_low_one_is_charged(self):
        used, = O.since_boot(live(battery_fresh="rests at 12.3 V"))
        self.assertEqual((used["key"], used["level"]), ("battery", "info"))
        self.assertIn("swap it before the next match", used["title"])
        low, = O.since_boot(live(battery_rest=11.7, battery_fresh="rests at 11.7 V"))
        self.assertEqual(low["level"], "warn")
        self.assertIn("11.7 V", low["title"])
        self.assertEqual(O.since_boot(live(battery_fresh=None)), [])


class WhatTheLogAdds(unittest.TestCase):
    def test_an_issue_becomes_an_item_with_its_evidence_and_its_first_check(self):
        got, left = O.from_log([issue()])
        x, = got
        self.assertEqual((x["key"], x["level"], x["source"], left), ("log:brownout:", "bad", O.LOG, 0))
        self.assertEqual(x["seen"], ["teleop +31.8 s: Brownout for 0.20 s."])
        self.assertEqual((x["where"], x["do"], x["learn"], x["symptom"]),
                         ("The battery's leads.", "Its resistance.", ["voltage_sag"], "cuts_out"))

    def test_the_timeline_says_what_the_robot_was_doing_at_the_first_one(self):
        act = {"phases": [[0.0, 5.0, "disabled"], [5.0, 20.0, "auto"], [20.0, 155.0, "teleop"]],
               "marks": [{"t": 9.0, "when": "auto +4.0 s", "text": "Something else.", "near": {"commands": ["An auto"]}},
                         # The timeline's mark for the same brownout: worded another way, a moment later.
                         {"t": 52.1, "when": "teleop +32.1 s", "text": "Brownout for 0.20 s (battery down to 6.8 V).",
                          "near": {"commands": ["Shoot > Spin up"], "began": [["Shoot", 0.1]], "motors": ["shooter (88 A)"],
                                   "buttons": []}}]}
        (x,), _ = O.from_log([issue()], act)
        self.assertEqual(x["t"], 51.8)
        self.assertEqual(x["seen"][-1], "At the first one the robot was running Shoot > Spin up; "
                                        "Shoot had started 0.1 s before; working: shooter (88 A).")

    def test_a_moment_with_no_mark_near_it_says_nothing_about_what_ran(self):
        act = {"phases": [[20.0, 155.0, "teleop"]], "marks": [{"t": 90.0, "when": "teleop +70.0 s", "text": "x",
                                                               "near": {"commands": ["Climb"]}}]}
        (x,), _ = O.from_log([issue()], act)
        self.assertEqual(x["seen"], ["teleop +31.8 s: Brownout for 0.20 s."])

    def test_an_evidence_lines_time_is_read_from_its_first_words(self):
        ph = [[0.0, 5.0, "disabled"], [5.0, 20.0, "auto"], [20.0, 155.0, "teleop"]]
        self.assertEqual(O.when_t("teleop +31.8 s: Brownout.", ph), 51.8)
        self.assertEqual(O.when_t("auto +2.5 s: A drop.", ph), 7.5)
        self.assertEqual(O.when_t("disabled, 3.0 s: A drop.", ph), 3.0)
        self.assertEqual(O.when_t("160.2 s: After the end.", ph), 160.2)
        self.assertIsNone(O.when_t("4 loops ran longer than 25 ms.", ph))
        self.assertIsNone(O.when_t("teleop +3.0 s: No such phase.", [[0.0, 5.0, "disabled"]]))

    def test_many_of_one_kind_are_counted_not_all_listed(self):
        texts = [f"teleop +{i}.0 s: Brownout for 0.20 s." for i in range(5)]
        (x,), _ = O.from_log([issue(texts=texts)])
        self.assertEqual(x["seen"][3], "and 2 more like it")

    def test_only_the_worst_few_are_taken_and_the_rest_counted(self):
        got, left = O.from_log([issue(kind=f"k{i}") for i in range(14)])
        self.assertEqual((len(got), left), (O.LOG_ITEMS, 4))


class TheWholeList(unittest.TestCase):
    def test_not_connected_says_what_it_cant_tell_and_still_reads_the_log(self):
        r = O.report(connected=False, log={"name": "m.wpilog", "label": "Qual 12", "age_s": 200.0, "issues": [issue()]})
        self.assertEqual(keys(r["items"]), ["log:brownout:"])
        self.assertIn("not connected", r["cant"][0])
        self.assertEqual((r["connected"], r["uptime_s"], r["log"]["label"]), (False, None, "Qual 12"))

    def test_the_robots_count_and_the_logs_issue_about_the_same_trouble_sit_together(self):
        r = O.report(live(motor("arm", dropouts=2.0), motor("intake", flags="motor unplugged")), connected=True,
                     log={"name": "m.wpilog", "label": "the match", "age_s": 60.0,
                          "issues": [issue(), issue(kind="dropout", title="Dropped off the CAN bus: arm")]})
        self.assertEqual(keys(r["items"]), ["drops", "log:dropout:", "faults", "log:brownout:"])

    def test_a_robot_restarted_since_the_match_says_its_counts_start_from_then(self):
        r = O.report(live(motor("arm"), t=45.0), connected=True)
        self.assertTrue(r["restarted"])
        self.assertTrue(any("only been up for 45 s" in c for c in r["cant"]))
        self.assertEqual(r["clean"], [])

    def test_a_robot_up_since_before_the_match_lists_what_was_checked_and_clean(self):
        r = O.report(live(motor("arm", dropouts=1.0), t=1500.0), connected=True)
        self.assertFalse(r["restarted"])
        self.assertIn("No motor controller restarted", r["clean"])
        self.assertNotIn("No motor controller dropped off the CAN bus", r["clean"])

    def test_no_log_and_an_old_log_are_both_said(self):
        r = O.report(live(), connected=True)
        self.assertTrue(any("no log from this robot" in c for c in r["cant"]))
        self.assertIsNone(r["log"])
        r = O.report(live(), connected=True, log={"name": "m.wpilog", "label": "Practice 3", "age_s": 7200.0, "issues": []})
        self.assertTrue(any("Practice 3" in c and "2 h ago" in c for c in r["cant"]))

    def test_a_log_that_could_not_be_read_is_said_not_raised(self):
        r = O.report(live(), connected=True, log={"error": "m.wpilog: not a log"})
        self.assertTrue(any("m.wpilog: not a log" in c for c in r["cant"]))
        self.assertIsNone(r["log"])

    def test_a_robot_without_the_library_says_its_counts_are_not_published(self):
        r = O.report({"t": 900.0}, connected=True, library=False)
        self.assertEqual(r["items"], [])
        self.assertTrue(any("doesn't run Sloth Tune's library" in c for c in r["cant"]))

    def test_the_logs_clean_checks_are_marked_as_the_logs(self):
        r = O.report(connected=False, log={"name": "m", "label": "the match", "age_s": 5.0, "issues": [],
                                           "clean": ["Brownouts: none in 1 match"]})
        self.assertEqual(r["clean"], ["In the log: brownouts: none in 1 match"])

    def test_how_long_reads_at_a_glance(self):
        self.assertEqual([O.how_long(s) for s in (45, 600, 7200, None, -1)], ["45 s", "10 min", "2 h", "", ""])


class OnThePage(unittest.TestCase):
    def test_troubleshoot_has_the_view_and_its_check_reads_the_server(self):
        with open(os.path.join(WEB, "trouble.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn('on("field")', js)
        self.assertIn("/api/offfield", js)
        self.assertIn("Fix before the next match", js)

    def test_the_server_serves_it(self):
        from slothtune import server
        self.assertIs(server.GET["/api/offfield"], server.api_offfield)


if __name__ == "__main__":
    unittest.main()
