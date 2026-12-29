"""Decision 659: a tune that ends short of every goal says which goals no gains it tried met together.

A practice steering tune at the robots' 0.25 s ramp ran all 40 rounds (120 runs) and ended "doesn't meet
every goal. Still missed at its best: large-step rise time ..." with no reason. Its own rounds held one:
the gains quick enough for a 45-90 degree move went past on the flat-out swing, and the gains that held
the swing were too slow. The message now says so, from the rounds the tune ran."""

import threading
import unittest

from slothtune import autotune as A
from slothtune import levels as LV

RISE, SETTLE, OVER = "large-step rise time, 45-90°", "settling time", "overshoot (%)"
SMALL, JITTER = "small-step error (deg)", "jitter when settled (deg)"
STEER = {"Steer/kP": 0.01, "Steer/kI": 0.0, "Steer/kD": 0.0, "Steer/IZone": 0.0, "Steer/RampS": 0.25}
TRADE = " Nothing it tried did both: "
RAMP = (" The 0.25 s steering ramp is part of that trade: a lower one may line up faster. Try it live, watch for "
        "jitter, and keep it only if the wheels stay steady.")


def goals(missed=()):
    return [[n, 0.2, 0.1, n not in missed, True, "s" if n in (RISE, SETTLE) else None] for n in (RISE, OVER, SETTLE, SMALL, JITTER)]


def entry(n, gentle=(), normal=(), flat=(), score=90):
    per = [{"level": lv, "score": 100 if not m else score, "cost": 1.0, "scores": [score], "goals": goals(m), "run": None}
           for lv, m in ((LV.GENTLE, gentle), (LV.NORMAL, normal), (LV.FLAT_OUT, flat))]
    worst = min(per, key=lambda q: q["score"])
    return {"round": n, "gains": {"Steer/kP": 0.01}, "score": score, "cost": 1.0, "goals": worst["goals"], "levels": per}


def one_level(n, missed=()):
    return {"round": n, "gains": {"Steer/kP": 0.01}, "score": 90, "cost": 1.0, "goals": goals(missed)}


def tune(rounds, best, gains=STEER, kind=A.SharedTune, loop="steer"):
    t = kind(A.PracticeRunner(dict(gains), surface="blocks"), loop, check_every=0)
    p = t.pods[0]
    p.rounds, p.best = list(rounds), best
    return t, p


QUICK = dict(flat=(OVER,))                 # quick enough in normal driving, past the flat-out swing
STEADY = dict(normal=(RISE, SETTLE))       # holds the swing, slow in normal driving


class WordsTest(unittest.TestCase):
    def test_a_trade_between_two_levels_is_named(self):
        rounds = [entry(k + 1, **(QUICK if k in (1, 3, 5) else STEADY)) for k in range(7)]
        t, p = tune(rounds, rounds[6])
        said = t._collide(p)
        self.assertEqual(said, TRADE + "each of the 3 rounds that met large-step rise time, 45-90° and settling time in "
                         "normal driving missed overshoot flat out." + RAMP)
        # It follows what the best round still misses, wherever that is said.
        self.assertTrue(t._missed(p).startswith(" Still missed at its best: large-step rise time, 45-90° 200 ms (goal 100 ms)"))
        self.assertTrue(t._missed(p).endswith(said))

    def test_it_is_the_best_rounds_misses_that_lead(self):
        rounds = [entry(k + 1, **(QUICK if k in (1, 3, 5) else STEADY)) for k in range(7)]
        t, p = tune(rounds, rounds[1])     # the best is a quick one: it misses the flat-out swing
        self.assertEqual(t._collide(p), TRADE + "each of the 4 rounds that met overshoot flat out missed large-step rise time, "
                         "45-90° and settling time in normal driving." + RAMP)

    def test_the_ramp_is_named_only_where_there_is_one_and_only_for_steering(self):
        rounds = [entry(k + 1, **(QUICK if k % 2 else STEADY)) for k in range(6)]
        t, p = tune(rounds, rounds[0], gains=dict(STEER, **{"Steer/RampS": 0.0}))
        self.assertIn(TRADE, t._collide(p))
        self.assertNotIn("ramp", t._collide(p))
        drive = {"Drive/kP": 0.002, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": 0.25, "Steer/RampS": 0.25}
        t, p = tune(rounds, rounds[0], gains=drive, loop="drive")
        self.assertIn(TRADE, t._collide(p))
        self.assertNotIn("ramp", t._collide(p))

    def test_one_round_is_said_as_one(self):
        rounds = [entry(1, **STEADY), entry(2, **QUICK), entry(3, **STEADY)]
        t, p = tune(rounds, rounds[2])
        self.assertIn("the one round that met large-step rise time, 45-90° and settling time in normal driving missed "
                      "overshoot flat out.", t._collide(p))

    def test_goals_no_round_met(self):
        rounds = [entry(k + 1, **STEADY) for k in range(5)]
        t, p = tune(rounds, rounds[4])
        self.assertEqual(t._collide(p), " None of its 5 rounds met large-step rise time, 45-90° in normal driving.")

    def test_the_first_miss_alone_when_no_round_met_them_all(self):
        # No round met the rise and the settling time together; the ones that met the rise went past flat out.
        rounds = [entry(1, **STEADY), entry(2, normal=(SETTLE,), flat=(OVER,)), entry(3, normal=(SETTLE,), flat=(OVER,)),
                  entry(4, **STEADY)]
        t, p = tune(rounds, rounds[3])
        self.assertIn("each of the 2 rounds that met large-step rise time, 45-90° in normal driving missed settling time in "
                      "normal driving, and overshoot flat out.", t._collide(p))

    def test_rounds_that_missed_different_things(self):
        rounds = [entry(1, **STEADY), entry(2, flat=(OVER,)), entry(3, flat=(OVER,)), entry(4, gentle=(SMALL,)), entry(5, **STEADY)]
        t, p = tune(rounds, rounds[4])
        self.assertIn("each of the 3 rounds that met large-step rise time, 45-90° and settling time in normal driving missed "
                      "another goal, most often overshoot flat out (2 of 3).", t._collide(p))

    def test_a_round_that_met_everything_shows_no_trade(self):
        rounds = [entry(1, **STEADY), entry(2, **QUICK), entry(3), entry(4, **STEADY)]
        t, p = tune(rounds, rounds[3])
        self.assertEqual(t._collide(p), "")

    def test_one_level_names_no_level(self):
        rounds = [one_level(1, (RISE,)), one_level(2, (OVER,)), one_level(3, (OVER,)), one_level(4, (RISE,))]
        t, p = tune(rounds, rounds[3])
        self.assertEqual(t._collide(p), TRADE + "each of the 2 rounds that met large-step rise time, 45-90° missed overshoot." + RAMP)

    def test_nothing_more_where_it_cannot_be_said(self):
        rounds = [entry(k + 1, **(QUICK if k % 2 else STEADY)) for k in range(6)]
        t, p = tune(rounds[:2], rounds[0])                  # too few rounds to call it a pattern
        self.assertEqual(t._collide(p), "")
        t, p = tune(rounds, rounds[0])
        p.beyond = A.CONFIRM_ROUNDS                           # decision 655 already gave the reason
        self.assertEqual(t._collide(p), "")
        t, p = tune(rounds, entry(9))                        # a best that misses nothing
        self.assertEqual(t._collide(p), "")
        skipped = [dict(e, mixed=True) if k % 2 else e for k, e in enumerate(rounds)]
        t, p = tune(skipped, skipped[0])                     # rounds that never counted aren't evidence
        self.assertEqual(t._collide(p), " None of its 3 rounds met large-step rise time, 45-90° in normal driving.")


class TuneTest(unittest.TestCase):
    def test_the_question_says_why_more_rounds_will_not_help(self):
        class Trading(A.SharedTune):
            def _judge(self, p, doc, gains):
                e = entry(self.round + 1, **(QUICK if self.round % 2 else STEADY))
                p.rounds.append(e)
                p.best = p.rounds[0]
                if p.low is None:
                    p.low, p.low_round = 1.0, self.round
                return {"Steer/kP": 0.01 + (self.round + 1) * 1e-4}

        t = Trading(A.PracticeRunner(dict(STEER), surface="blocks"), "steer")
        t.start()

        def until_paused():
            for _ in range(1500):
                if t.state == "paused":
                    return
                threading.Event().wait(0.02)
            self.fail(f"never paused: {t.state} {t.message}")

        until_paused()
        self.assertNotIn("Nothing it tried", t.message)        # five rounds in: nothing is called stuck yet
        t.resume()
        until_paused()
        self.assertIn("more rounds are unlikely to help. Nothing it tried did both: each of the 5 rounds that met large-step "
                      "rise time, 45-90° and settling time in normal driving missed overshoot flat out. The 0.25 s steering "
                      "ramp is part of that trade", t.message)
        t.stop("Stopped.")

    def test_a_practice_steering_tune_behind_the_ramp_ends_with_its_reason(self):
        r = A.PracticeRunner(dict(STEER, **{"Drive/kP": 0.05, "Drive/RampS": 0.25}), surface="blocks")
        t = A.SharedTune(r, "steer", check_every=0, max_rounds=12, method="smart", levels=[0, 1, 2])
        t.start()
        res = A.wait(t, 300)
        self.assertEqual(res["state"], "finished")
        self.assertIn("don't meet every goal. Still missed at its best: ", t.message)
        self.assertTrue(TRADE in t.message or " None of its " in t.message, t.message)
        self.assertIn(RAMP, t.message)
        self.assertEqual(r.gains()["Steer/RampS"], 0.25)       # the tune never changes the ramp itself


if __name__ == "__main__":
    unittest.main()
