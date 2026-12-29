"""Decision 630: After the match says when the CAN bus or the robot controller's CPU was full while driving, from the
Driver Station's own log."""
import unittest

from slothtune import diagnose
from slothtune import dslog as D
from slothtune import postmatch as PM
from slothtune.tests.test_ds_only_459 import session


def read(*rows):
    """After the match for these sessions, oldest first."""
    return PM.ds_only(9990, 9, [(1000.0 * (i + 1), session(f"s{i}", **r)) for i, r in reversed(list(enumerate(rows)))])


def one(got, kind):
    return next((x for x in got["issues"] if x["kind"] == kind), None)


DROVE = {"judged": "enabled", "can_typical_pct": 40.0, "can_p95_pct": 60.0, "cpu_p95_pct": 60.0}


def full(typical, worst=99.0):
    return dict(DROVE, can_typical_pct=typical, can_p95_pct=worst)


class Busy(unittest.TestCase):
    def test_a_busy_bus_has_its_row(self):
        x = one(read(DROVE, full(76.5), full(88.0)), "can_busy")
        self.assertEqual((x["counts"], x["worst"], x["level"]), ([0, 1, 1], "highest 88%", "warn"))
        said = [i["text"] for e in x["evidence"] for i in e["items"]]
        self.assertIn("The CAN bus was 76.5% busy typically and 99% at worst (95%) while enabled.", said)

    def test_a_bus_full_only_in_bursts_has_none(self):
        self.assertIsNone(one(read(full(45.0), full(49.5, 97.0)), "can_busy"))

    def test_so_has_a_full_cpu(self):
        x = one(read(DROVE, dict(DROVE, cpu_p95_pct=99.5)), "cpu_full")
        self.assertEqual((x["counts"], x["trend"], x["worst"]), ([0, 1], "new", "highest 99.5%"))

    def test_the_limits_are_the_network_checks(self):
        at = dict(full(float(D.CAN_BUSY_PCT), float(D.CAN_BUSY_PCT)), cpu_p95_pct=float(D.CPU_FULL_PCT))
        self.assertEqual(read(at)["issues"], [])
        c = {x["id"]: x["level"] for x in D.checks(dict(session("a"), overruns=0, ping_bad={}, messages=[], **at))}
        self.assertEqual((c["dslog-can"], c.get("dslog-cpu")), ("ok", None))

    def test_a_session_that_hardly_drove_says_nothing_either_way(self):
        got = read({"judged": "all", "can_typical_pct": 90.0, "can_p95_pct": 99.0, "cpu_p95_pct": 99.0, "enabled_s": 3.0})
        self.assertEqual((one(got, "can_busy"), one(got, "cpu_full")), (None, None))
        self.assertFalse([c for c in got["clean"] if "busy while driving" in c or "CPU full" in c])

    def test_a_quiet_one_is_said_to_be_clean(self):
        clean = read(DROVE, DROVE)["clean"]
        self.assertIn("The CAN bus mostly over 70% busy while driving: no in 2 sessions", clean)
        self.assertIn("The roboRIO's CPU full while driving: no in 2 sessions", clean)

    def test_a_systemcore_names_its_bus(self):
        x = one(read(dict(full(82.0), can_bus=1)), "can_busy")
        self.assertTrue(x["evidence"][0]["items"][0]["text"].startswith("CAN bus 1 was 82% busy typically"))

    def test_the_match_logs_own_budget_says_it_instead(self):
        rows = [{"kind": k} for k in ("can_busy", "bq:can_load", "cpu_full")]
        self.assertEqual([x["kind"] for x in PM.one_can_row(rows)], ["bq:can_load", "cpu_full"])
        self.assertEqual(PM.one_can_row(rows[::2]), rows[::2])

    def test_each_opens_the_troubleshoot_check_the_same_reading_answers(self):
        for kind, finding in (("can_busy", "dslog-can"), ("cpu_full", "dslog-cpu")):
            sid, short = PM.LINKS[kind]
            c = next(c for c in diagnose.BY_ID[sid]["checks"] if c["short"] == short)
            self.assertIn(finding, c["auto"]["net"])


if __name__ == "__main__":
    unittest.main()
