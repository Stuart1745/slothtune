"""The auto-tuner (autotune.py): each pod tuned on its own gains, against four practice pods that
start differently, and its rules for a person: pausing when the deadman is let go, stopping on
anything else, never touching a gain every pod shares, and ending on each pod's best gains."""

import threading
import unittest

from slothtune import autotune as A

MODS = ["frontleft", "frontright", "backleft", "backright"]
STEER = {"Steer/kP": 0.01, "Steer/kI": 0, "Steer/kD": 0.0, "Steer/IZone": 0, "Steer/RampS": 0}
DRIVE = {"Drive/kP": 0.0020645, "Drive/kD": 0, "Drive/RampS": 0.25, "Drive/kI": 0, "Drive/IZone": 0}


def spread(base, loop, values):
    g = dict(base)
    for m, v in zip(MODS, values):
        g[f"Pod/{m}/{loop}/kP"] = v
    return g


def tune(runner, loop, **kw):
    kw.setdefault("check_every", 0)   # a practice tune to its end: no person to ask (decision 180)
    kw.setdefault("max_rounds", A.MAX_ROUNDS)
    t = A.AutoTune(runner, loop, **kw)
    t.start()
    return t, A.wait(t, 300)


class SteerTest(unittest.TestCase):
    def test_four_pods_from_four_starts(self):
        r = A.PracticeRunner(spread(STEER, "Steer", [0.004, 0.01, 0.03, 0.15]), surface="blocks")
        t, res = tune(r, "steer")
        self.assertEqual(res["state"], "finished")
        self.assertEqual([p["status"] for p in res["pods"]], ["done"] * 4)
        # Each pod changed on its own: they ended on different gains.
        kps = {round(res["best_gains"][f"Pod/{m}/Steer/kP"], 4) for m in MODS}
        self.assertGreater(len(kps), 2)
        # Only this pod's steering gains, so Save never writes another loop's.
        self.assertTrue(all(k.startswith(tuple(f"Pod/{m}/Steer/" for m in MODS)) for k in res["best_gains"]))

    def test_no_step_more_than_doubles_or_halves(self):
        r = A.PracticeRunner(spread(STEER, "Steer", [0.004, 0.01, 0.03, 0.15]), surface="floor")
        _, res = tune(r, "steer")
        for p in res["pods"]:
            kp = [x["gains"][f"Pod/{p['pod']}/Steer/kP"] for x in p["rounds"]]
            for a, b in zip(kp, kp[1:]):
                self.assertLessEqual(max(a, b) / min(a, b), 2.0 + 1e-9, (p["pod"], kp))

    def test_ends_on_each_pods_best_gains(self):
        r = A.PracticeRunner(spread(STEER, "Steer", [0.004, 0.01, 0.03, 0.15]), surface="blocks")
        _, res = tune(r, "steer")
        now = r.gains()
        for k, v in res["best_gains"].items():
            self.assertEqual(now[k], v, k)

    def test_a_round_limit(self):
        r = A.PracticeRunner(spread(STEER, "Steer", [0.002] * 4), surface="floor")
        _, res = tune(r, "steer", max_rounds=2)
        self.assertEqual(res["round"], 2)
        self.assertTrue(all(p["status"] == "stopped" and "2 rounds" in p["reason"] for p in res["pods"]))


class SharedTest(unittest.TestCase):
    def test_a_shared_setting_every_pod_asks_for_is_changed_once(self):
        g = spread(dict(STEER, **{"Steer/RampS": 0.5}), "Steer", [0.01] * 4)
        r = A.PracticeRunner(g, surface="blocks")
        _, res = tune(r, "steer")
        # Made for every pod at once, and never below the 0.25 s our robots run.
        self.assertLess(r.gains()["Steer/RampS"], 0.5)
        self.assertGreaterEqual(r.gains()["Steer/RampS"], 0.25 - 1e-12)
        self.assertTrue(res["notes"])
        self.assertTrue(any("every pod asked for the same shared change" in n for n in res["notes"]))
        # The rest are the search's (decision 182: the advice ran out, so it searched from the best).
        self.assertTrue(all("every pod asked for the same shared change" in n or "Searching from round" in n
                            for n in res["notes"]), res["notes"])
        self.assertTrue(all(p["status"] in ("done", "stopped") for p in res["pods"]))


class WholeDriveTrainTest(unittest.TestCase):
    """Decision 180 (Stuart 12-03): Auto-tune from Whole drive train tunes the gains every pod shares."""

    def test_it_changes_only_the_shared_gains(self):
        r = A.PracticeRunner(dict(STEER, **{"Steer/kP": 0.004}), surface="blocks")
        t = A.SharedTune(r, "steer", check_every=0, max_rounds=A.MAX_ROUNDS)
        t.start()
        res = A.wait(t, 300)
        self.assertTrue(res["shared"])
        self.assertEqual([p["pod"] for p in res["pods"]], ["every pod"])
        self.assertGreater(len(res["pods"][0]["rounds"]), 1, res["pods"][0])
        self.assertTrue(res["best_gains"])
        self.assertTrue(all(k.startswith("Steer/") for k in res["best_gains"]), res["best_gains"])
        # Every change it made was to a shared steering gain, never a pod's own: every pod still runs the
        # shared values, and those moved.
        self.assertEqual(t.own_pods(r.gains()), [])
        self.assertNotEqual(r.gains()["Steer/kP"], 0.004)

    def test_a_pods_own_gains_are_replaced_by_the_shared_ones(self):
        # The robot gives a shared PID change to every pod, so after the tune none has its own.
        g = dict(STEER, **{"Steer/kP": 0.004, "Pod/frontleft/Steer/kD": 0.0065})
        r = A.PracticeRunner(g, surface="blocks")
        t = A.SharedTune(r, "steer", check_every=0, max_rounds=A.MAX_ROUNDS)
        self.assertEqual(t.own_pods(r.gains()), ["frontleft"])
        t.start()
        res = A.wait(t, 300)
        self.assertEqual(t.own_pods(r.gains()), [])
        # Decision 184: before round 1, not by the first round's advice, and said.
        self.assertTrue(res["notes"][0].startswith("Before round 1: frontleft ran steer gains of its own"), res["notes"])
        self.assertNotIn("mixed", res["pods"][0]["rounds"][0])

    def test_a_mixed_round_is_never_the_best(self):
        from unittest import mock

        def analyze(doc, g, **_):
            return {"cost": 0.1, "score": 99, "mixed": {"frontright": "kP 0.004"},
                    "next": {"title": "The pods ran different steering gains", "action": {"type": "gains", "values": {"Steer/kP": 0.01}}}}
        r = A.PracticeRunner(dict(STEER), surface="blocks")
        with mock.patch.object(A.advisor, "analyze", analyze):
            t = A.AutoTune(r, "steer", check_every=0, max_rounds=3)
            t.start()
            res = A.wait(t, 120)
        for p in res["pods"]:
            self.assertTrue(all(x.get("mixed") for x in p["rounds"]))
            self.assertIsNone(p["best"], "a mixed round measures nothing")


class RepeatAndAverageTest(unittest.TestCase):
    """Decision 180, the second method: each round runs the same gains several times."""

    def test_typical_is_the_median_run_and_the_mean_cost(self):
        reps = [{"cost": 1.0, "score": 100}, {"cost": 10.0, "score": 60}, {"cost": 2.0, "score": 90}]
        i, cost, score = A.typical(reps)
        self.assertEqual(i, 2, "the run nearest the median cost, not the lucky one")
        self.assertAlmostEqual(cost, 13.0 / 3)
        self.assertEqual(score, 83)
        # Every run met every goal: 100. One didn't: never 100.
        self.assertEqual(A.typical([{"cost": 1, "score": 100}] * 2)[2], 100)
        self.assertEqual(A.typical([{"cost": 1, "score": 100}, {"cost": 1, "score": 99.6}])[2], 99)
        # One run is itself.
        self.assertEqual(A.typical([{"cost": 4.0, "score": 40}]), (0, 4.0, 40))
        self.assertEqual(A.typical([{"cost": None, "score": None}]), (0, None, None))

    def test_each_round_runs_the_gains_three_times(self):
        r = A.PracticeRunner(spread(STEER, "Steer", [0.004, 0.01, 0.03, 0.15]), surface="blocks")
        t, res = tune(r, "steer", repeats=3)
        self.assertEqual(res["repeats"], 3)
        rounds = max(len(p["rounds"]) for p in res["pods"])
        self.assertEqual(r.runs, 3 * rounds)
        self.assertTrue(all(len(x["costs"]) == 3 for p in res["pods"] for x in p["rounds"]))
        self.assertEqual(res["state"], "finished")

    def test_letting_go_mid_round_reruns_only_that_run(self):
        s = Scripted(["DONE", "Deadman released."])
        t = A.AutoTune(s, "steer", check_every=0, repeats=2, max_rounds=1)
        t.start()
        for _ in range(200):
            if t.state == "paused":
                break
            threading.Event().wait(0.02)
        self.assertEqual(t.state, "paused")
        self.assertIn("run 2 of 2", t.message)
        t.resume()
        res = A.wait(t, 60)
        self.assertEqual(s.calls, 3, "two runs, the let-go one again")
        self.assertEqual(res["round"], 1)


class SearchTest(unittest.TestCase):
    """Decision 182 (Stuart 12-03): when the advice makes it worse, go the other way from the best;
    at least 10 rounds; and a coarse look around first so a better region isn't missed."""

    BEST = {"Steer/kP": 0.02, "Steer/kD": 0.005}

    def fake_analyze(self, advice=True):
        """A report whose cost has one known best point; its advice always says lower kP (wrong here,
        as "still ringing: lower kP" was on Black team)."""
        import math as m

        def analyze(doc, g, **_):
            cost = sum(m.log(g[k] / v) ** 2 for k, v in self.BEST.items()) * 10
            nxt = {"title": "Still ringing: lower kP", "action": {"type": "gains", "values": {"Steer/kP": g["Steer/kP"] * 0.7}}}
            return {"cost": cost, "score": max(0, min(99, round(99 - cost))), "next": nxt if advice else None}
        return analyze

    def run_tune(self, start, advice=True, **kw):
        from unittest import mock
        g = dict(STEER, **start)
        r = A.PracticeRunner(g, surface="blocks")
        with mock.patch.object(A.advisor, "analyze", self.fake_analyze(advice)):
            t = A.AutoTune(r, "steer", check_every=0, max_rounds=40, **kw)
            t.start()
            res = A.wait(t, 300)
        return r, res

    def best(self, res, pod="frontleft"):
        p = next(x for x in res["pods"] if x["pod"] == pod)
        return p, {k.rsplit("/", 2)[-2] + "/" + k.rsplit("/", 1)[1]: v for k, v in p["best"]["gains"].items()}

    def test_wrong_advice_turns_into_a_search_the_other_way(self):
        _, res = self.run_tune({"Steer/kP": 0.01, "Steer/kD": 0.005})
        p, best = self.best(res)
        # The advice lowered kP three times, all worse; the search raised it toward the real best.
        self.assertGreater(best["Steer/kP"], 0.015, p["rounds"])
        self.assertLess(best["Steer/kP"], 0.027)
        self.assertTrue(any("Search" in (x["advice"] or "") for x in p["rounds"]))
        self.assertTrue(any("Searching from round" in n for n in res["notes"]), res["notes"])
        self.assertGreaterEqual(len(p["rounds"]), 10, "at least 10 rounds")

    def test_explore_first_finds_the_better_region(self):
        # The best is at double kP and half kD: two steps away, past a worse middle.
        _, res = self.run_tune({"Steer/kP": 0.01, "Steer/kD": 0.01}, explore=True)
        p, best = self.best(res)
        first = [{k.rsplit("/", 1)[1]: round(v, 6) for k, v in x["gains"].items() if k.endswith(("kP", "kD"))} for x in p["rounds"][:9]]
        self.assertEqual(len({tuple(sorted(f.items())) for f in first}), 9, "the start and its 8 neighbors")
        self.assertTrue(res["explore"])
        self.assertAlmostEqual(best["Steer/kP"], 0.02, places=6)
        self.assertAlmostEqual(best["Steer/kD"], 0.005, places=6)

    def test_the_search_stops_on_the_best_when_nothing_nearby_beats_it(self):
        r, res = self.run_tune(dict(self.BEST), advice=False)
        p, best = self.best(res)
        self.assertEqual(p["status"], "stopped")
        self.assertIn("nothing beats round 1", p["reason"])
        self.assertGreaterEqual(len(p["rounds"]), 10)
        self.assertAlmostEqual(r.gains()["Pod/frontleft/Steer/kP"], 0.02)
        self.assertAlmostEqual(r.gains()["Pod/frontleft/Steer/kD"], 0.005)


class LiveTunerTest(unittest.TestCase):
    """Decision 180: the page keeps the test row (and a held Hold to run) up between two rounds."""

    def test_only_a_robot_tune_that_is_running_or_paused(self):
        from types import SimpleNamespace as NS
        from slothtune import server
        was = (server.S.autotune, server.S.sys_autotune)
        try:
            server.S.sys_autotune = None
            server.S.autotune = NS(target="robot", state="running", message="Round 3")
            self.assertEqual(server.live_tuner(), {"state": "running", "message": "Round 3"})
            server.S.autotune = NS(target="practice", state="running", message="")
            self.assertIsNone(server.live_tuner(), "the practice pods move nothing")
            server.S.autotune = NS(target="robot", state="finished", message="")
            self.assertIsNone(server.live_tuner())
            server.S.autotune, server.S.sys_autotune = None, NS(target="robot", state="paused", message="Hold")
            self.assertEqual(server.live_tuner()["state"], "paused")
        finally:
            server.S.autotune, server.S.sys_autotune = was


class DriveTest(unittest.TestCase):
    def test_the_floor_measures_each_pods_feedforward_then_tunes(self):
        r = A.PracticeRunner(DRIVE, surface="floor")
        _, res = tune(r, "drive")
        self.assertEqual([p["status"] for p in res["pods"]], ["done"] * 4)
        self.assertTrue(any("Feedforward measured" in (x["advice"] or "") for x in res["pods"][0]["rounds"]))
        self.assertGreater(res["best_gains"]["FF/frontleft/kS"], 0)

    def test_blocks_leave_the_feedforward_to_the_floor_without_a_wasted_run(self):
        r = A.PracticeRunner(DRIVE, surface="blocks")
        _, res = tune(r, "drive")
        self.assertEqual(r.runs, 1)
        self.assertTrue(all(p["status"] == "stopped" and "floor" in p["reason"] for p in res["pods"]))


class Scripted:
    """A runner whose runs end as told: DONE, or ABORTED with a message."""

    def __init__(self, outcomes, gains=None):
        self.inner = A.PracticeRunner(gains or spread(STEER, "Steer", [0.004] * 4), surface="floor")
        self.outcomes, self.calls, self.applied = list(outcomes), 0, []
        self.ran = threading.Event()

    def modules(self):
        return self.inner.modules()

    def gains(self):
        return self.inner.gains()

    def context(self, loop):
        return {}

    def apply(self, values, reason):
        self.applied.append(dict(values))
        return self.inner.apply(values, reason)

    def run(self, test):
        self.calls += 1
        how = self.outcomes.pop(0) if self.outcomes else "DONE"
        self.ran.set()
        if how == "DONE":
            return self.inner.run(test)
        return None, "ABORTED", how


class PersonTest(unittest.TestCase):
    def test_letting_go_pauses_and_continue_runs_the_same_round(self):
        s = Scripted(["DONE", "Deadman released."])
        t = A.AutoTune(s, "steer", check_every=0)
        t.start()
        for _ in range(200):
            if t.state == "paused":
                break
            threading.Event().wait(0.02)
        self.assertEqual(t.state, "paused")
        self.assertIn("deadman", t.message)
        paused_round = t.round
        t.resume()
        res = A.wait(t, 300)
        self.assertEqual(res["state"], "finished")
        self.assertEqual(paused_round, 1, "the let-go round is not counted")

    def test_abort_stops_for_good_on_the_best_gains(self):
        s = Scripted(["DONE", "Stopped by the safety supervisor: impact."])
        t, res = tune(s, "steer")
        self.assertEqual(res["state"], "stopped")
        self.assertIn("impact", res["message"])
        self.assertEqual(s.calls, 2)

    def test_the_question_says_when_nothing_has_got_closer(self):
        # Decision 653: the low came in round 1 and never again; the second question says so, the first can't yet.
        class Flat(A.AutoTune):
            def _judge(self, p, doc, gains):
                entry = {"round": self.round + 1, "gains": {f"Pod/{p.name}/Steer/kP": 0.01 + self.round * 1e-4},
                         "score": 50, "cost": 5.0, "advice": "more", "run": None}
                p.rounds.append(entry)
                p.best = entry
                if p.low is None:
                    p.low, p.low_round = 5.0, self.round
                return {f"Pod/{p.name}/Steer/kP": 0.01 + (self.round + 1) * 1e-4}

        def until_paused(t):
            for _ in range(500):
                if t.state == "paused":
                    return
                threading.Event().wait(0.02)
            self.fail(f"never paused: {t.state} {t.message}")

        t = Flat(Scripted([]), "steer")
        t.start()
        until_paused(t)
        self.assertIn("5 rounds done: 0 of 4 pods meet every goal. Continue for", t.message)
        t.resume()
        until_paused(t)
        self.assertIn("10 rounds done: 0 of 4 pods meet every goal. None still tuning has got closer in the last 9 rounds: "
                      "more rounds are unlikely to help. Continue for", t.message)
        t.pods[0].low_round = 12         # one pod finds a new low in the next five rounds: nothing is said
        t.resume()
        until_paused(t)
        self.assertIn("15 rounds done: 0 of 4 pods meet every goal. Continue for", t.message)
        t.stop("Stopped.")

    def test_asks_every_five_rounds_and_goes_on_only_when_told(self):
        # Decision 180 (Stuart 12-03): keep tuning until the goals are met, asking every 5 rounds.
        class Endless(A.AutoTune):
            """Every pod always has one more change and never stalls: only a person ends it."""
            def _judge(self, p, doc, gains):
                cost = 10.0 - self.round
                entry = {"round": self.round + 1, "gains": {f"Pod/{p.name}/Steer/kP": 0.01 + self.round * 1e-4},
                         "score": 50, "cost": cost, "advice": "more", "run": None}
                p.rounds.append(entry)
                p.best = entry
                return {f"Pod/{p.name}/Steer/kP": 0.01 + (self.round + 1) * 1e-4}

        def until_paused(t):
            for _ in range(500):
                if t.state == "paused":
                    return
                threading.Event().wait(0.02)
            self.fail(f"never paused: {t.state} {t.message}")

        s = Scripted([])
        t = Endless(s, "steer")
        self.assertEqual(t.max_rounds, A.POD_MAX_ROUNDS)
        t.start()
        until_paused(t)
        self.assertEqual((t.round, s.calls), (5, 5), "it asks after round 5, before running a sixth")
        self.assertIn("5 rounds done: 0 of 4 pods", t.message)
        threading.Event().wait(0.2)
        self.assertEqual(s.calls, 5, "nothing runs while it waits for an answer")
        t.resume()
        until_paused(t)
        self.assertEqual((t.round, s.calls), (10, 10))
        t.stop("Stopped.")
        res = A.wait(t, 60)
        self.assertEqual(res["state"], "stopped")
        self.assertEqual(s.calls, 10)
        # Ends on each pod's best round's gains, as any stop does.
        for p in res["pods"]:
            k = f"Pod/{p['pod']}/Steer/kP"
            self.assertAlmostEqual(s.gains()[k], p["best"]["gains"][k])

    def test_stop_while_paused(self):
        s = Scripted(["Deadman released."])
        t = A.AutoTune(s, "steer", check_every=0)
        t.start()
        for _ in range(200):
            if t.state == "paused":
                break
            threading.Event().wait(0.02)
        t.stop("Stopped.")
        res = A.wait(t, 60)
        self.assertEqual(res["state"], "stopped")
        self.assertEqual(s.calls, 1)

    def pressed_at_once(self, press):
        """A tune whose first pause is answered the instant its state turns "paused": before it waits."""
        class AtOnce(A.AutoTune):
            answered = False

            @property
            def state(self):
                return self._shown

            @state.setter
            def state(self, value):
                self._shown = value
                if value == "paused" and not self.answered:
                    self.answered = True
                    press(self)

        s = Scripted(["Deadman released."])
        t = AtOnce(s, "steer", check_every=0, max_rounds=2)
        t.start()
        return s, t, A.wait(t, 20)

    def test_a_stop_pressed_as_it_pauses_still_stops_it(self):
        # Decision 743: the state turned "paused", then the flag was cleared, then it waited. A Stop between the
        # first two was wiped out by the clear (CI, 12-31: 'paused' != 'stopped' after 60 s).
        s, t, res = self.pressed_at_once(lambda tune: tune.stop("Stopped."))
        self.assertFalse(t.thread.is_alive(), "the tune waits for ever")
        self.assertEqual(res["state"], "stopped")
        self.assertEqual(s.calls, 1)

    def test_a_continue_pressed_as_it_pauses_still_runs_the_round_again(self):
        s, t, res = self.pressed_at_once(lambda tune: tune.resume())
        self.assertFalse(t.thread.is_alive(), "the tune waits for ever")
        self.assertGreaterEqual(s.calls, 2, "the round the deadman cut short ran again")
        self.assertIn(res["state"], ("finished", "stopped"))

    def test_no_pause_clears_the_flag_before_it_waits(self):
        import inspect
        src = inspect.getsource(A)
        self.assertEqual(src.count("self._go.clear()"), 1, "only _hold clears it, after the wait")
        self.assertEqual(src.count("self._go.wait()"), 1)
        self.assertLess(src.index("self._go.wait()"), src.index("self._go.clear()"))
        self.assertEqual(src.count("self._hold()"), 8)


class RulesTest(unittest.TestCase):
    def test_only_its_own_gains(self):
        self.assertEqual(A.own_change({"Steer/kP": 0.02, "Steer/kD": 0.1}, "frontleft"),
                         {"Pod/frontleft/Steer/kP": 0.02, "Pod/frontleft/Steer/kD": 0.1})
        self.assertIsNone(A.own_change({"Steer/RampS": 0}, "frontleft"), "a ramp rate is shared by every pod")
        self.assertEqual(A.own_change({"FF/frontleft/kV": 2.4}, "frontleft"), {"FF/frontleft/kV": 2.4})
        self.assertIsNone(A.own_change({"FF/backleft/kV": 2.4}, "frontleft"))

    def test_a_pods_gains_read_as_the_shared_names(self):
        g = A.pod_gains({"Steer/kP": 0.01, "Pod/frontleft/Steer/kP": 0.03}, "frontleft")
        self.assertEqual(g["Steer/kP"], 0.03)

    def test_it_tunes_steer_or_drive(self):
        with self.assertRaises(ValueError):
            A.AutoTune(A.PracticeRunner(STEER), "spin")


if __name__ == "__main__":
    unittest.main()


class DisconnectedTest(unittest.TestCase):
    def test_no_robot_no_live_gains(self):
        """12-14: the page asked how a finished auto-tune went after the robot disconnected."""
        from types import SimpleNamespace
        from slothtune import autotune as AT
        self.assertEqual(AT.RobotRunner(SimpleNamespace(link=None)).gains(), {})

