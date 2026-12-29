"""Decision 609: no hold current from a motor that wasn't pushing or a position nothing read."""
import unittest

from slothtune import advisor, piecesense as P

NAN = float("nan")


def run(slip=None, draw=1.0, rot="seats", start=10.0, lowest=2.0):
    """The robot's own sequence at 50 Hz: 4 s seating, 2 A steps of 2.5 s, 5 s holding. ``draw``: of the limit."""
    t, amps, limit, phase, pos, lim = [], [], [], [], [], start
    x = 0.0

    def add(seconds, ph):
        nonlocal x
        for _ in range(int(seconds * 50)):
            t.append(len(t) / 50)
            limit.append(lim)
            phase.append(ph)
            amps.append(draw * lim if draw == draw else NAN)
            if rot == "seats" and len(t) < 100:
                x += 0.002
            pos.append(NAN if rot is None else x)
    add(4, 0)
    while True:
        add(2.5, 1)
        if slip and lim <= slip or lim - 2 < lowest:
            break
        lim -= 2
    if slip:   # it lets go: the current falls as the roller runs
        amps[-20:] = [0.2 * lim] * 20
    hold = min(start, 1.5 * lim)
    lim = hold
    add(5, 2)
    return {"test": "system_hold", "outcome": "DONE", "env": "BLOCKS", "notes": ["hold: Intake roller"],
            "channels": {"t": t, "amps": amps, "limit": limit, "phase": phase, "rot": pos, "temp": [30.0] * len(t)},
            "meta": {"start_a": start, "min_a": lowest, "slip_a": float(slip) if slip else NAN, "hold_a": hold, "duty": 0.3, "warn_c": 45}}


class Pushed(unittest.TestCase):
    def nothing(self, doc, words):
        rep = advisor.analyze(doc)
        self.assertEqual((rep["score"], len(rep["findings"]), rep["save"]), (None, 1, []))
        self.assertIn(words, rep["findings"][0]["title"])

    def test_good_runs_still_give_a_hold(self):
        self.assertEqual(P.hold_report(run())["suggest"]["values"]["currentA"], 3.0)
        self.assertEqual(P.hold_report(run(slip=4))["suggest"]["values"]["currentA"], 6.0)

    def test_a_motor_that_does_not_push(self):
        self.nothing(run(draw=0.0), "only drew 0.0 A with the limit at 2 A")
        self.nothing(run(draw=0.3, slip=4), "only drew 1.2 A with the limit at 4 A")

    def test_no_current_reading(self):
        self.nothing(run(draw=NAN), "sent no current reading")

    def test_a_position_nothing_reads(self):
        self.nothing(run(rot=None), "position wasn't read")
        self.nothing(run(rot="stuck"), "position never changed")


if __name__ == "__main__":
    unittest.main()
