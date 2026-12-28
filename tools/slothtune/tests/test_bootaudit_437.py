"""Decision 437, the boot audit: what each motor controller had remembered when the robot code started,
read from the match log and judged across logs. It names a cable only for a run of controllers to the
far end, says nothing when every controller remembers the same thing, and never treats a log without a
boot report as clean."""

import unittest

from slothtune import bootaudit as BA, buildquality as BQ, logsummary as L, postmatch as PM
from slothtune.tests.test_framegaps_427 import links_exist

CHAIN = ["roboRIO", "FL drive", "FL steer", "FR drive", "FR steer", "Shooter", "PDH"]
NAMES = CHAIN[1:-1]


def wmap(confirmed=True):
    return {"buses": [{"name": "roboRIO CAN", "chain": list(CHAIN), "orderConfirmed": confirmed}],
            "pdhPorts": {"FR drive": 3, "Shooter": 7}}


def line(name, faults="", warnings="", present=True, firmware="26.1.5"):
    return "|".join([name, "1" if present else "0", firmware, faults, warnings])


def boot(**per):
    """A boot report as :func:`BA.read` gives it: every controller clean unless ``per`` says otherwise,
    as ``FR_drive={"faults": "can"}``."""
    lines = [line(n, **per.get(n.replace(" ", "_"), {})) for n in NAMES]
    return BA.read({BA.REPORT: [(2.1, lines)]})


def logs(*boots):
    return [{"name": f"m{i}.wpilog", "boot": b} for i, b in enumerate(boots)]


def ids(F):
    return [f["fid"] for f in F]


class OneLogIsRead(unittest.TestCase):
    def test_the_key_is_one_the_summary_reads(self):
        self.assertTrue(any(BA.REPORT.startswith(p) for p in L.PREFIXES))
        self.assertEqual(BA.REPORT, "/RealOutputs/SlothTune/Boot/Report")

    def test_a_report_becomes_one_row_a_controller(self):
        got = BA.read({BA.REPORT: [(2.1, ["Shooter|1|26.1.5|can,sensor|hasReset", "Intake|0|||", "|1|||"])],
                       BA.KEY + "Pdh": [(2.1, ["faults|", "sticky|", "firmware|25.0.1"])]})
        self.assertEqual(got["motors"], [
            {"name": "Shooter", "present": True, "firmware": "26.1.5", "faults": ["can", "sensor"], "warnings": ["hasReset"]},
            {"name": "Intake", "present": False, "firmware": "", "faults": [], "warnings": []}])
        self.assertEqual(got["pdh_firmware"], "25.0.1")

    def test_a_log_from_older_robot_code_has_none(self):
        self.assertIsNone(BA.read({}))
        self.assertIsNone(BA.read({BA.REPORT: [(2.1, [])]}))
        self.assertEqual(BA.judge([{"name": "old.wpilog", "boot": None}, {"name": "older.wpilog"}], wmap()), [])

    def test_build_quality_keeps_it_with_the_log(self):
        s = L.Series()
        s[BA.REPORT] = [(2.1, [line("Shooter", "sensor")])]
        self.assertEqual(BQ.read_log(s, "m.wpilog")["boot"]["motors"][0]["faults"], ["sensor"])
        self.assertIsNone(BQ.read_log(L.Series(), "m.wpilog")["boot"])


SET = "idle=brake;stallA=20;rampS=0.25;kP=0.01;kI=0;kD=0.06;sensor=PrimaryEncoder"


def started_with(**other):
    """A startup whose four steering SPARKs said SET, but for those given."""
    names = ("FL steer", "FR steer", "BL steer", "BR steer")
    return BA.read({BA.REPORT: [(2.1, [line(n) for n in names])], BA.KEY + "Settings": [
        (2.1, [f"{n}|{other.get(n.replace(' ', '_'), SET)}" for n in names] + ["Shooter|kP=1;stallA=80"])]})


class TheSettingsItStartedWith(unittest.TestCase):
    """Decision 556."""

    def test_they_are_read_and_a_log_without_them_has_none(self):
        self.assertEqual(started_with()["settings"]["FR steer"]["kD"], 0.06)
        self.assertEqual(started_with()["settings"]["Shooter"], {"kP": 1.0, "stallA": 80.0})
        self.assertEqual(boot()["settings"], {})
        self.assertEqual(BA.odd_settings(boot()), {})
        self.assertEqual(BA.judge(logs(started_with()), wmap()), [])

    def test_a_corner_that_missed_its_settings_is_named(self):
        missed = started_with(BL_steer="idle=brake;stallA=80;kP=0;kI=0;kD=0;sensor=PrimaryEncoder")
        F = BA.judge(logs(started_with(), missed), wmap())
        self.assertEqual([(f["fid"], f["level"], f["logs"]) for f in F], [("boot_settings", "warn", 1)])
        self.assertEqual(F[0]["title"], "BL steer started with other settings than the other corners")
        self.assertIn("P 0, D 0, current limit 80 A, ramp 0 s (the others have P 0.01, D 0.06, current limit 20 A, ramp 0.25 s)",
                      F[0]["seen"])
        self.assertEqual(BA.judge(logs(missed, missed), wmap())[0]["level"], "bad", "twice is no accident")


class WhatItFinds(unittest.TestCase):
    def test_a_clean_start_finds_nothing(self):
        self.assertEqual(BA.judge(logs(boot(), boot()), wmap()), [])

    def test_a_robot_just_switched_on_is_not_six_restarts(self):
        fresh = boot(**{n.replace(" ", "_"): {"warnings": "hasReset"} for n in NAMES})
        self.assertEqual(BA.judge(logs(fresh), wmap()), [])

    def test_a_controller_not_heard_at_startup_is_named(self):
        F = BA.judge(logs(boot(Shooter={"present": False, "firmware": ""})), wmap())
        self.assertEqual(ids(F), ["boot_gone"])
        self.assertEqual(F[0]["title"], "Shooter was not on the CAN bus when the robot code started")
        self.assertEqual((F[0]["level"], F[0]["where"]), ("bad", "Shooter: its CAN plugs and PDH port 7"))
        self.assertIn("in this log", F[0]["seen"])

    def test_a_run_to_the_far_end_names_the_cable_and_counts_the_logs(self):
        run = boot(FR_steer={"faults": "can"}, Shooter={"faults": "can"})
        F = BA.judge(logs(run, boot(), run), wmap())
        self.assertEqual(ids(F), ["boot_can"])
        f = F[0]
        self.assertEqual(f["title"], "Before the run, every controller from FR steer on had latched a CAN fault")
        self.assertEqual((f["level"], f["logs"], f["where"]), ("bad", 2, "CAN cable: FR drive to FR steer"))
        self.assertIn("in 2 of the 3 logs with a startup check", f["seen"])
        self.assertIn("between FR drive and FR steer", f["cause"])
        self.assertNotIn("isn't confirmed", f["cause"])

    def test_an_unconfirmed_chain_is_never_more_than_a_warning(self):
        run = boot(FR_steer={"faults": "can"}, Shooter={"faults": "can"})
        f = BA.judge(logs(run, run), wmap(confirmed=False))[0]
        self.assertEqual(f["level"], "warn")
        self.assertIn("one-plug check", f["cause"])

    def test_scattered_controllers_get_no_cable(self):
        f = BA.judge(logs(boot(FL_drive={"faults": "can"}, Shooter={"faults": "can"})), wmap())[0]
        self.assertEqual(f["title"], "FL drive and Shooter remembered a CAN fault from before the run")
        self.assertEqual((f["level"], f["where"]), ("info", "CAN bus: both ends"))
        self.assertIn("No single cable explains them", f["cause"])

    def test_one_in_the_middle_is_its_own_plugs(self):
        f = BA.judge(logs(boot(FL_steer={"faults": "can"})), wmap())[0]
        self.assertEqual((f["where"], f["cause"]), ("FL steer: its two CAN plugs", "Its own two CAN plugs."))

    def test_every_controller_at_once_is_not_a_place(self):
        every = boot(**{n.replace(" ", "_"): {"faults": "can"} for n in NAMES})
        self.assertEqual(BA.judge(logs(every, every), wmap()), [])

    def test_a_fault_of_its_own_says_where_to_look(self):
        F = BA.judge(logs(boot(FL_steer={"faults": "sensor"}), boot(FL_steer={"faults": "sensor,temperature"})), wmap())
        self.assertEqual(ids(F), ["boot_fault", "boot_fault"])
        sensor, hot = F
        self.assertEqual(sensor["title"], "FL steer remembered a sensor fault from before the run")
        self.assertEqual((sensor["logs"], sensor["problems"]), (2, ["motor_dead"]))
        self.assertIn("encoder", sensor["cause"])
        self.assertEqual((hot["logs"], hot["problems"]), (1, ["motor_hot"]))

    def test_one_that_restarted_while_the_rest_stayed_up_is_its_own_power(self):
        lone = boot(FR_drive={"warnings": "hasReset,stall"})
        F = BA.judge(logs(lone), wmap())
        self.assertEqual(ids(F), ["boot_reset"])
        self.assertEqual((F[0]["level"], F[0]["where"]), ("info", "FR drive: its power wires to PDH port 3"))
        self.assertEqual(BA.judge(logs(lone, lone), wmap())[0]["level"], "warn", "twice is worth a look")

    def test_stall_and_overcurrent_are_part_of_play(self):
        self.assertEqual(BA.judge(logs(boot(Shooter={"warnings": "stall,overcurrent"})), wmap()), [])

    def test_low_voltage_on_most_of_them_is_the_battery_not_one_feed(self):
        most = boot(**{n.replace(" ", "_"): {"warnings": "brownout"} for n in NAMES[:4]})
        self.assertEqual(BA.judge(logs(most), wmap()), [])
        one = BA.judge(logs(boot(Shooter={"warnings": "brownout"})), wmap())
        self.assertEqual(ids(one), ["boot_lowv"])

    def test_firmware_is_compared_by_year_not_by_its_last_place(self):
        self.assertEqual(BA.judge(logs(boot(FL_drive={"firmware": "26.1.6"}, Shooter={"firmware": "v26.0.2"})), wmap()), [])
        F = BA.judge(logs(boot(), boot(FL_steer={"firmware": "25.0.4"})), wmap())
        self.assertEqual(ids(F), ["boot_firmware"])
        self.assertEqual(F[0]["title"], "FL steer runs firmware from a different year than the rest")
        self.assertIn("26.x on 4 controllers; 25.0.4 on FL steer", F[0]["seen"])
        self.assertEqual(BA.judge(logs(boot(FL_steer={"firmware": "25.0.4"}), boot()), wmap()), [],
                         "the newest log is what the robot runs now")

    def test_every_lesson_and_problem_it_names_exists(self):
        F = BA.judge(logs(boot(FL_drive={"present": False}, FL_steer={"faults": "sensor,temperature,gateDriver,escEeprom,firmware,motorType,other"},
                               FR_steer={"faults": "can", "firmware": "25.0.1"}, Shooter={"faults": "can", "warnings": "hasReset,brownout"})), wmap())
        self.assertEqual(sorted(set(ids(F))), ["boot_can", "boot_fault", "boot_firmware", "boot_gone", "boot_lowv", "boot_reset"])
        links_exist(self, [dict(f, id=f["fid"]) for f in F])


class WhereItShows(unittest.TestCase):
    def test_build_quality_lists_it_and_skips_simulated_logs(self):
        s = L.Series()
        s[BA.REPORT] = [(2.1, [line(n, "sensor" if n == "FL steer" else "") for n in NAMES])]
        g = BQ.read_log(s, "m.wpilog")
        self.assertEqual([f["id"] for f in BQ.judge_logs([g], wmap())], ["boot_fault"])
        self.assertEqual(BQ.judge_logs([dict(g, simulated=True)], wmap()), [])

    def test_after_the_match_folds_not_heard_into_the_same_dropout(self):
        f = BQ._finding(**BA.judge(logs(boot(Shooter={"present": False})), wmap())[0])
        same = {"kind": "dropout", "key": "dropout:FR steer, Shooter", "evidence": [], "causes": []}
        self.assertEqual(PM.from_build_quality([f], 1, [same]), [])
        self.assertIn("had not heard Shooter", same["evidence"][0]["items"][0]["text"])
        alone = PM.from_build_quality([f], 1, [])
        self.assertEqual((alone[0]["kind"], alone[0]["level"]), ("bq:boot_gone", "bad"))

    def test_old_reads_are_read_again(self):
        self.assertGreaterEqual(PM.READ_VERSION, 8)


if __name__ == "__main__":
    unittest.main()
