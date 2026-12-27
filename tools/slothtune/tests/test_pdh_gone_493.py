"""Decision 493: the PDH's readings going stuck in a Driver Station log is the PDH off the CAN bus.

The Driver Station logs the PDH's 24 channel currents every 20 ms; the roboRIO gets them from the PDH
over CAN. In 48 real sessions, rows with current flowing never repeated for more than 0.2 s, except
twice: in one session the row stopped changing at 22.9 s and stayed so to its end (62.7 s), and in the
session after it the same row was in every record (260 s, with the robot disabled and 80 A "flowing").
In that same instant the CAN bus load halved, and half a second later the motor check said five
controllers had dropped off the bus.

That times the event from the Driver Station's own records, with no word from the robot code. And it
settles what it was: the PDH has power whenever the roboRIO does (it feeds it), so six devices leaving
the bus together, the PDH among them, is one break in the CAN wiring and not their power.

The logs here are made up, record by record, in the real format.
"""

import struct
import unittest

from slothtune import diagnose, dslog as D, postmatch as PM
from slothtune.tests.test_ds_only_459 import session
from slothtune.tests.test_ds_told_476 import GONE, REBOOTED
from slothtune.tests.test_dslog import dslog_bytes, record

DRIVING = [0.0] * 24
DRIVING[10], DRIVING[12], DRIVING[14], DRIVING[15] = 24.75, 22.125, 10.375, 21.875      # adds up to 79.125 A


def pdh_block(amps):
    """A REV PDH's 33 bytes of a record: ten bits of eighths of an amp for twenty channels, then four bytes
    of sixteenths (dslog._pdh_amps reads it back)."""
    words = [0] * 7
    for i, a in enumerate(amps[:20]):
        words[i // 3] |= (int(round(a * 8)) & 1023) << (10 * (i % 3))
    b = bytearray(struct.pack("<7I", *words))
    b[27:31] = bytes(int(round(a * 16)) & 255 for a in amps[20:24])
    return bytes([0]) + bytes(b) + bytes([0])


def recs(seconds, amps, mode="teleop", heard=True, can=0.5, start=0):
    """Records for ``seconds``. ``amps``: a row, or a function of the record's number. ``heard``: the roboRIO's
    own numbers move a little, as a real one's do; not heard, the Driver Station repeats one record."""
    out = []
    for i in range(start, start + int(round(seconds / D.PERIOD))):
        row = amps(i) if callable(amps) else amps
        volts, cpu = (12.2 + (i % 7) * 0.02, 0.6 + (i % 5) * 0.01) if heard else (12.3, 0.6)
        out.append(record(mode, volts=volts, cpu=cpu, can=can)[:-33] + pdh_block(row))
    return out


def moving(i):
    """Current flowing: a channel reads a little differently in every record."""
    row = list(DRIVING)
    row[10] = 6.0 + (i % 40) * 0.125
    return row


def log_of(*parts):
    return D.read_dslog(dslog_bytes([r for p in parts for r in p]))


def went(at=10.0, then=5.0):
    """Driving, then the PDH's row stuck while the roboRIO goes on reporting, and the bus load halves."""
    return log_of(recs(at, moving), recs(then, DRIVING, can=0.25, start=int(at / D.PERIOD)))


class Reads(unittest.TestCase):
    def test_the_made_up_rows_read_back(self):
        got = log_of(recs(0.1, DRIVING))["pdh_amps"][0]
        self.assertEqual(got, DRIVING)

    def test_readings_that_keep_changing_are_a_pdh_on_the_bus(self):
        self.assertIsNone(D.pdh_gone(log_of(recs(60, moving))))

    def test_stuck_with_current_flowing(self):
        self.assertEqual(D.pdh_gone(went()), {"at_s": 10.0, "length_s": 5.0, "to_end": True, "from_start": False,
                                              "amps": 79, "times": 1, "can_before": 50, "can_after": 25})

    def test_it_takes_two_seconds(self):
        self.assertEqual(D.PDH_STUCK_S, 2.0)
        short = log_of(recs(10, moving), recs(1.9, DRIVING, start=500), recs(5, moving, start=600))
        self.assertIsNone(D.pdh_gone(short))
        just = D.pdh_gone(log_of(recs(10, moving), recs(2.0, DRIVING, start=500), recs(5, moving, start=600)))
        self.assertEqual((just["at_s"], just["length_s"], just["to_end"]), (10.0, 2.0, False))

    def test_a_row_of_zeros_says_nothing(self):
        """A disabled robot draws nothing through its motor channels: the same zeros, record after record."""
        self.assertIsNone(D.pdh_gone(log_of(recs(60, [0.0] * 24, mode="disabled"))))

    def test_small_currents_say_nothing(self):
        idle = [0.0] * 24
        idle[20], idle[21] = 1.5, 0.75
        self.assertIsNone(D.pdh_gone(log_of(recs(60, idle, mode="disabled"))))

    def test_a_dead_link_is_not_a_stuck_pdh(self):
        """With the robot not heard, the Driver Station repeats everything, the roboRIO's own numbers too."""
        self.assertIsNone(D.pdh_gone(log_of(recs(10, moving), recs(30, DRIVING, heard=False, start=500))))

    def test_stuck_before_the_session_began(self):
        got = D.pdh_gone(log_of(recs(60, DRIVING, mode=None, can=0.17)))
        self.assertEqual(got, {"at_s": 0.0, "length_s": 60.0, "to_end": True, "from_start": True, "amps": 79,
                               "times": 1, "can_before": None, "can_after": None})

    def test_it_came_back_and_went_again(self):
        got = D.pdh_gone(log_of(recs(10, moving), recs(3, DRIVING, start=500), recs(5, moving, start=650),
                                recs(4, DRIVING, start=900)))
        self.assertEqual((got["at_s"], got["length_s"], got["to_end"], got["times"]), (10.0, 3.0, False, 2))

    def test_a_log_with_no_pdh_rows(self):
        self.assertIsNone(D.pdh_gone(D.read_dslog(dslog_bytes([record("teleop", pd=25) for _ in range(500)]))))
        self.assertIsNone(D.pdh_gone({"pdh_amps": []}))


class Checks(unittest.TestCase):
    def checks(self, log, events=()):
        return {c["id"]: c for c in D.checks(D.summary(log, list(events), "2026_12_07 17_28_25 Mon", tests=[]))}

    def test_the_summary_has_it(self):
        self.assertEqual(D.summary(went(), [], "s", tests=[])["pdh_gone"]["at_s"], 10.0)
        self.assertIsNone(D.summary(log_of(recs(20, moving)), [], "s", tests=[])["pdh_gone"])

    def test_it_went_and_stayed_off(self):
        c = self.checks(went())["dslog-pdh-gone"]
        self.assertEqual((c["level"], c["title"]), ("warn", "The PDH went off the CAN bus at 10 s and stayed off"))
        for words in ("the PDH's 24 channel currents, which the Driver Station logs every 20 ms, read the same from 10 s "
                      "to the end of the session (5 s), adding up to 79 A.",
                      "the roboRIO was repeating the last report it got.",
                      "The PDH has power whenever the roboRIO does (it feeds it), so this is the CAN wiring: the PDH's "
                      "own CAN plug, or a break in the chain between the roboRIO and it.",
                      "The CAN bus load fell from 50% to 25% in the same second: other devices went with it."):
            self.assertIn(words, c["why"])

    def test_it_came_back(self):
        log = log_of(recs(10, moving), recs(3, DRIVING, start=500), recs(5, moving, start=650))
        c = self.checks(log)["dslog-pdh-gone"]
        self.assertEqual(c["title"], "The PDH went off the CAN bus at 10 s for 3 s")
        self.assertNotIn("CAN bus load fell", c["why"], "the load stayed where it was: nothing else went")

    def test_off_before_the_session_began(self):
        c = self.checks(log_of(recs(60, DRIVING, mode=None, can=0.17)))["dslog-pdh-gone"]
        self.assertEqual(c["title"], "The PDH was off the CAN bus all session")
        self.assertIn("read the same in every record from the start (60 s), adding up to 79 A: the last report the "
                      "roboRIO got from the PDH, before this session began.", c["why"])

    def test_a_pdh_on_the_bus_gets_no_line(self):
        """Not an 'ok' either: with nothing flowing the log could not have told."""
        self.assertNotIn("dslog-pdh-gone", self.checks(log_of(recs(20, moving))))

    def test_controllers_that_dropped_with_it_were_not_their_power(self):
        events = [(10.5, GONE.format(n="backright drive")), (10.5, GONE.format(n="Intake"))]
        gone = self.checks(went(), events)["dslog-can-gone"]["why"]
        self.assertTrue(gone.endswith(" The PDH went off the bus with them, at 10 s (its own line here). The PDH has power "
                                      "whenever the roboRIO does, so this was not the power to these controllers: it is one "
                                      "break in the CAN wiring, between the devices that stayed on the bus and the ones "
                                      "that left it."), gone)

    def test_then_a_reboot_said_as_one_dropped_gets_no_maybe(self):
        """Decision 492's line says a newer library would mean it did lose power. Not with the PDH gone too."""
        events = [(10.2, REBOOTED.format(n="Intake")), (10.5, GONE.format(n="Intake"))]
        gone = self.checks(went(), events)["dslog-can-gone"]["why"]
        self.assertIn("That is not counted as a reboot", gone)
        self.assertNotIn("it did lose power", gone)
        alone = self.checks(log_of(recs(20, moving)), events)["dslog-can-gone"]["why"]
        self.assertIn("it did lose power", alone)

    def test_controllers_that_dropped_at_another_time_are_their_own_story(self):
        for t in (40.0, 2.0):
            log = log_of(recs(10, moving), recs(50, DRIVING, start=500))
            self.assertNotIn("The PDH went off the bus with them", self.checks(log, [(t, GONE.format(n="Intake"))])["dslog-can-gone"]["why"])


class AfterTheMatch(unittest.TestCase):
    def test_it_is_a_row(self):
        went_at = {"at_s": 22.9, "length_s": 62.7, "to_end": True, "from_start": False, "amps": 80, "times": 1,
                   "can_before": 52, "can_after": 25}
        before = dict(went_at, at_s=0.0, length_s=260.1, from_start=True, can_before=None, can_after=None)
        got = PM.ds_only(9990, 5, [(3000.0, session("c", pdh_gone=before)), (2000.0, session("b", pdh_gone=went_at)),
                                   (1000.0, session("a"))])
        row = next(x for x in got["issues"] if x["kind"] == "pdh_gone")
        self.assertEqual((row["title"], row["level"], row["counts"]), ("The PDH went off the CAN bus", "bad", [0, 1, 1]))
        self.assertEqual([e["items"][0]["text"] for e in row["evidence"]],
                         ["The PDH's readings never changed in this session (260.1 s, stuck at 80 A in all): it was off "
                          "the CAN bus before the session began.",
                          "The PDH's readings stopped changing at 22.9 s and stayed stuck to the end of the session "
                          "(62.7 s): it was off the CAN bus."])

    def test_its_words_and_causes(self):
        cat = PM.CATALOG["pdh_gone"]
        self.assertEqual([c["likely"] for c in cat["causes"]], ["common", "common", "rare"])
        self.assertIn("never a power fault", cat["what"])
        self.assertEqual(cat["learn"], ["can_bus", "pdh"])

    def test_it_came_back_says_how_often(self):
        self.assertTrue(D.pdh_gone_words({"at_s": 10.0, "length_s": 3.0, "to_end": False, "from_start": False, "amps": 79,
                                          "times": 2}).endswith("(3 s): it was off the CAN bus. It happened 2 times."))


class Troubleshoot(unittest.TestCase):
    def test_it_answers_the_can_plug_checks(self):
        c = {c["id"]: c for c in D.checks(D.summary(went(), [], "s", tests=[]))}["dslog-pdh-gone"]
        net = {"checks": [{"id": c["id"], "level": c["level"], "title": c["title"]}]}
        for sid in ("cuts_out", "hit_wall"):
            got = next(x for x in diagnose.evaluate(sid, net=net)["checks"] if x["short"] == "CAN plugs latched")
            self.assertEqual((got.get("suggest"), got.get("suggest_by"), got["evidence"]),
                             ("no", "net", ["The PDH went off the CAN bus at 10 s and stayed off"]), sid)


if __name__ == "__main__":
    unittest.main()
