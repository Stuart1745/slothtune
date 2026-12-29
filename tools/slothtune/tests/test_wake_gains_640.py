"""Decision 640: a smart steering tune brings in the kD and kI that start at 0, where scaling never moves them."""
import unittest
from unittest import mock

from slothtune import autotune, optimize


def gains(kP=0.004, kD=0.0, kI=0.0):
    return {"Steer/kP": kP, "Steer/kI": kI, "Steer/kD": kD, "Steer/IZone": 3.0 if kI else 0.0, "Steer/RampS": 0.25,
            "Drive/kP": 0.05, "Drive/kI": 0.0, "Drive/kD": 0.0, "Drive/IZone": 0.0, "Drive/RampS": 0.25}


def tune(g, surface="floor", loop="steer", rounds=8, kind=autotune.SharedTune, **kw):
    r = autotune.PracticeRunner(g, surface=surface)
    t = kind(r, loop, check_every=0, max_rounds=rounds, method="smart", **kw)
    t.state = "running"
    t._safe_run()
    return r, t


class Wakes(unittest.TestCase):
    def test_on_carpet_it_brings_in_what_friction_needs(self):
        r, t = tune(gains())
        self.assertEqual(t.state, "finished", t.message)
        now = r.gains()
        self.assertGreater(now["Steer/kI"], 0)
        self.assertGreater(now["Steer/kD"], 0)
        self.assertEqual(now["Steer/IZone"], 3.0)
        self.assertGreater(t.pods[0].best["score"], 85, "82 at best on kP alone")
        self.assertEqual(sum("started at or near 0" in n for n in t.notes), 1)

    def test_a_kd_that_does_nothing_counts_as_none(self):
        _, t = tune(gains(0.01, 0.0001), rounds=1)
        p = t.pods[0]
        self.assertEqual(t._search_keys(p, gains(0.01, 0.0001)), ["Steer/kP"])
        self.assertEqual(t._search_keys(p, gains(0.01, 0.05)), ["Steer/kP", "Steer/kD"])

    def test_gains_in_use_are_searched_as_before(self):
        _, t = tune(gains(0.01, 0.05, 0.0001), rounds=4)
        self.assertEqual((t.pods[0].floors, t.pods[0].izone), ({}, None))
        self.assertFalse([n for n in t.notes if "started at" in n])

    def test_the_drive_loop_never_gets_a_kd_or_ki(self):
        r, t = tune(gains(), loop="drive", rounds=4)
        self.assertEqual(t._wakes(t.pods[0], r.gains(), ["Drive/kP"]), [])
        self.assertEqual((r.gains()["Drive/kD"], r.gains()["Drive/kI"]), (0.0, 0.0))

    def test_without_a_model_a_stalled_search_brings_it_in(self):
        with mock.patch.object(autotune.AutoTune, "_model_seed", return_value=None):
            r, t = tune(gains(0.01), rounds=14)
        self.assertTrue([n for n in t.notes if "got no closer without" in n], t.notes)
        self.assertTrue(t.pods[0].floors)

    def test_each_pod_brings_in_its_own(self):
        r, t = tune(gains(), rounds=4, kind=autotune.AutoTune)
        self.assertEqual(t.state, "finished", t.message)
        self.assertTrue(all("Pod/%s/Steer/kD" % p.name in p.floors for p in t.pods))
        self.assertTrue(all(k.startswith("Pod/") for p in t.pods for k in p.floors))

    def test_kept_starting_gains_are_the_whole_start(self):
        start = gains()
        r, t = tune(start, rounds=4)
        p = t.pods[0]
        p.keep = dict(p.history[0][0])
        t._put_back_best()
        self.assertEqual({k: r.gains()[k] for k in start}, start)


class Words(unittest.TestCase):
    def test_practice_has_nothing_to_save(self):
        for kind in (autotune.SharedTune, autotune.AutoTune):
            t = tune(gains(0.01), "blocks", rounds=1, kind=kind)[1]
            self.assertIn("nothing to save", t.message)
            self.assertNotIn("robot's files", t.message)
            t.runner = object()
            self.assertIn("Save gains writes them to the robot's files.", t._finished(1, 0))


class Prior(unittest.TestCase):
    def test_a_run_with_a_ki_this_tune_has_none_of_is_not_counted(self):
        r = autotune.PracticeRunner(gains(0.01), surface="floor")
        doc = r.run("steer_step")[0]

        def ran(**g):          # every pod on the shared gains
            return dict(doc, gains=dict(r.gains(), **{f"{pre}Steer/{k}": v for k, v in g.items()
                                                      for pre in [""] + [f"Pod/{m}/" for m in r.modules()]}))
        r.prior_runs = lambda test: [ran(kP=0.008), ran(kP=0.007, kD=0.0001), ran(kP=0.009, kI=0.0001)]
        t = autotune.SharedTune(r, "steer", method="smart", use_prior=True)
        t._load_prior("steer_step")
        self.assertEqual([h[0]["Steer/kP"] for h in t.pods[0].prior], [0.008, 0.007])


class Floors(unittest.TestCase):
    def test_a_gain_at_zero_sits_at_its_floor(self):
        hist = [({"a": 1.0, "b": 0.0}, 5.0), ({"a": 1.0, "b": 5.0}, 2.0), ({"a": 1.2, "b": 6.0}, 1.9)]
        nxt = optimize.next_gains(hist, ["a", "b"], floors={"b": 1.0})
        self.assertTrue(2.0 <= nxt["b"] <= 12.0, nxt)
        self.assertEqual(optimize._log({"a": 1.0}, ["a"]), [0.0])


if __name__ == "__main__":
    unittest.main()
