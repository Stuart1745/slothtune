"""What Black team's first live session (2026-12-03) showed the steering report got wrong, decisions
184-187: a run where the pods ran different gains, grading on the slow absolute encoder, "jitter" that
was a module still creeping in, overshoot from kI blamed on kP, and goals no 0.25 s ramp can reach.
Each run here is made up step by step, so what it should say is known."""

import math
import unittest

from slothtune import advisor, analysis

HZ = 200.0
PATTERN = [10, 0, -10, 0, 45, 0, -45, 0, 90, 0, -90, 0]


def response(t, y0, r, tau=0.03, os=0.0, tp=0.12, creep=0.0):
    """A step from y0 to r: first-order, plus an overshoot bump of ``os`` (fraction of the step)
    peaking at ``tp``, and an optional steady creep (deg/s) left over at the end."""
    d = r - y0
    bump = (t / tp) * math.exp(1 - t / tp) if t > 0 else 0.0
    return y0 + d * (1 - math.exp(-t / tau)) + d * os * bump - math.copysign(creep, d) * max(0.0, 0.6 - t)


def run(modules=1, os_small=0.0, os_large=0.0, creep=0.0, hold=0.6, offset=0.0, lag=0, every=1, wrap=False,
        start=270.0):
    """A steer_step run: each module steps through PATTERN around ``start``. ``offset``/``lag``/``every``
    spoil the absolute encoder (m.steer) the way Black team's did; m.motor is the truth, wrapped to
    -180..180 when ``wrap``."""
    t, sp = [], []
    k = 0
    for target in [0] + PATTERN:
        n = int((0.5 if k == 0 else hold) * HZ)
        for _ in range(n):
            t.append(len(t) / HZ)
            sp.append(start + target)
        k += 1
    truth, y, r0 = [], start, sp[0]
    seg_start, prev = 0, sp[0]
    for i in range(len(t)):
        if sp[i] != prev:
            seg_start, r0, prev = i, y, sp[i]
        dt = (i - seg_start) / HZ
        size = abs(sp[i] - r0)
        os = os_small if size <= 20 else os_large
        y = response(dt, r0, sp[i], os=os, creep=creep) if size > 0 else sp[i]
        truth.append(y)
    ch = {"t": t}
    for m in range(modules):
        ch[f"m{m}.sp"] = list(sp)
        ch[f"m{m}.motor"] = [((v + 180) % 360) - 180 if wrap else v for v in truth]
        absolute, held = [], truth[0]
        for i in range(len(t)):
            if i % every == 0:
                held = truth[max(0, i - lag)] + offset
            absolute.append(held)
        ch[f"m{m}.steer"] = absolute
    names = ["frontleft", "frontright", "backleft", "backright"][:modules]
    return {"test": "steer_step", "env": "BLOCKS", "channels": ch, "robot": {"modules": names}, "meta": {}}


G = {"Steer/kP": 0.0067, "Steer/kI": 0.0, "Steer/kD": 0.078, "Steer/IZone": 0.0, "Steer/RampS": 0.0}


class MixedPodsTest(unittest.TestCase):
    """184: Black team's runs at 18:05-18:06 said kP 0.006693; only front left ran it."""

    def test_a_run_whose_pods_differ_says_so_and_teaches_nothing(self):
        g = dict(G, **{f"Pod/{m}/Steer/{k}": G[f"Steer/{k}"] for m in ("frontleft", "frontright") for k in ("kP", "kI", "kD", "IZone")})
        g["Pod/frontright/Steer/kP"] = 0.004685
        rep = advisor.steer_report(run(modules=2), g)
        self.assertEqual(rep["mixed"], {"frontright": "kP 0.004685"})
        self.assertIsNone(rep["probe"], "never a kP probe for the bracket")
        self.assertEqual(rep["next"]["title"], "The pods ran different steering gains")
        self.assertEqual(rep["next"]["action"]["values"]["Steer/kP"], 0.0067, "puts every pod on the shared gains")

    def test_one_pods_own_view_is_not_mixed(self):
        g = dict(G, **{"Pod/frontleft/Steer/kP": 0.0067, "Pod/frontright/Steer/kP": 0.004685})
        doc = advisor.pod_doc(dict(run(modules=2), gains=g), "frontright")
        rep = advisor.steer_report(doc, doc["gains"])
        self.assertNotIn("mixed", rep)
        self.assertIsNotNone(rep["probe"])
        self.assertAlmostEqual(rep["probe"]["kP"], 0.004685)

    def test_the_same_gains_everywhere_are_not_mixed(self):
        g = dict(G, **{f"Pod/frontleft/Steer/{k}": G[f"Steer/{k}"] for k in ("kP", "kI", "kD", "IZone")})
        self.assertNotIn("mixed", advisor.steer_report(run(), g))


class EncoderTest(unittest.TestCase):
    """191 (Stuart 12-04, correcting 185): where the wheel ends up is the absolute encoder's (on the
    shaft, past the gearing's backlash); how fast it gets there is timed on the motor encoder when the
    robot steers on it (a value every 5 ms, where the absolute arrives every 20-25 ms, 15 ms late)."""

    def test_where_it_ends_up_is_the_absolute_and_how_fast_is_the_motor(self):
        # The wheel really sits 0.8 deg past where the motor side says (backlash); the absolute
        # reports it 15 ms late, a value every 25 ms.
        doc = run(offset=0.8, lag=3, every=5, wrap=True)
        doc["meta"] = {"steer_feedback_absolute": 0.0}
        rep = advisor.steer_report(doc, G)
        self.assertEqual((rep["graded_on"], rep["timed_on"]), ("absolute encoder", "motor encoder"))
        self.assertGreater(rep["worst"]["sse"], 0.7, "the wheel's 0.8 deg is real error")
        ch = doc["channels"]
        motor = advisor._on_target_turn(ch["m0.motor"], ch["m0.steer"])
        timed = analysis.summarize_steps(analysis.analyze_steps(ch["t"], ch["m0.sp"], motor, tol_abs=1.0))
        self.assertAlmostEqual(rep["worst"]["rise"], timed["large"]["rise_time"])
        # The wrapped motor angle (-90 for 270) was put on the setpoint's turn, not read as 360 off.
        self.assertLess(rep["worst"]["rise"], 0.2)

    def test_a_robot_that_steers_on_the_absolute_is_timed_on_it_too(self):
        doc = run(offset=0.8, lag=3, every=5, wrap=True)
        rep = advisor.steer_report(doc, G)   # no steer_feedback key: an older run
        self.assertEqual((rep["graded_on"], rep["timed_on"]), ("absolute encoder", "absolute encoder"))

    def test_without_a_motor_channel_it_keeps_the_absolute(self):
        doc = run()
        doc["meta"] = {"steer_feedback_absolute": 0.0}
        del doc["channels"]["m0.motor"]
        self.assertEqual(advisor.steer_report(doc, G)["timed_on"], "absolute encoder")


class JitterTest(unittest.TestCase):
    """186: a module still creeping in at 16-21 deg/s read as 0.5-0.9 deg of jitter."""

    def test_a_creep_is_not_jitter(self):
        t = [i / HZ for i in range(120)]
        creeping = [10 - 2.0 + k / HZ * 18 for k in range(120)]               # 18 deg/s, still on its way
        m = analysis.step_metrics(t, 10.0, [0.0] + creeping[1:])
        self.assertLess(m["steady_state_noise"], 0.05, m["steady_state_noise"])
        noisy = [10 + (0.3 if k % 2 else -0.3) for k in range(120)]
        m2 = analysis.step_metrics(t, 10.0, [0.0] + noisy[1:])
        self.assertGreater(m2["steady_state_noise"], 0.25, "real scatter still counts")

    def test_jitter_counts_only_settled_steps(self):
        s = analysis.summarize_steps([
            {"size": 45, "rise_time": .1, "dead_time": .02, "overshoot_pct": 0, "settling_time": .2, "settled": True,
             "steady_state_error": 0, "steady_state_noise": 0.05, "oscillations": 0, "saturation": 0},
            {"size": 45, "rise_time": .1, "dead_time": .02, "overshoot_pct": 0, "settling_time": None, "settled": False,
             "steady_state_error": 2, "steady_state_noise": 0.9, "oscillations": 0, "saturation": 0}])
        self.assertAlmostEqual(s["all"]["steady_state_noise"], 0.05)


class EncoderWarnTest(unittest.TestCase):
    """195 (Stuart 12-04): how far apart the two steering encoders may be is the robot's setting."""

    def test_the_robots_line_decides(self):
        doc = run(offset=0.8)   # settled 0.8 deg apart
        self.assertFalse(any("differ by" in f["title"] for f in advisor.steer_report(doc, G)["findings"]))
        tight = advisor.steer_report(doc, G, encoder_warn_deg=0.5)
        self.assertTrue(any(f["title"].startswith("Motor encoder and absolute encoder differ by 0.8") for f in tight["findings"]))
        self.assertEqual(tight["encoder_warn_deg"], 0.5)

    def test_it_comes_from_slothtune_json(self):
        class P:
            data = {"slothtune.json": {"steerEncoderWarnDeg": 0.6}, "swervedrive.json": {}}
            mass = moi = lambda self: (None, "")
            drive_gear = wheel_d_in = drive_kind = max_module_speed = create_swerve_max_speed = lambda self: None
        from unittest import mock
        with mock.patch.object(advisor, "_design", lambda p: None):
            self.assertEqual(advisor.robot_context(P())["encoder_warn_deg"], 0.6)
            P.data = {"slothtune.json": {}, "swervedrive.json": {}}
            self.assertEqual(advisor.robot_context(P())["encoder_warn_deg"], advisor.ENCODER_WARN_DEG)


class BacklashTest(unittest.TestCase):
    """197 (Stuart 12-04): the steering gearing's backlash, measured as part of tuning."""

    def slack_run(self, slack, drift=0.0):
        """Settled where told; the wheel side sits half the slack past the motor side, toward where it
        came from (as gearing slack does), and the two have drifted ``drift`` apart."""
        t, sp, motor, absolute = [], [], [], []
        prev = 270.0
        for target in [0] + PATTERN:
            r = 270.0 + target
            way = 1 if r > prev else -1 if r < prev else 0
            for _ in range(int(0.6 * HZ)):
                t.append(len(t) / HZ)
                sp.append(r)
                motor.append(r)
                absolute.append(r + drift - way * slack / 2)
            prev = r
        return t, sp, absolute, motor

    def test_it_measures_the_slack_and_drift_cancels(self):
        for drift in (0.0, 0.9, -0.7):
            self.assertAlmostEqual(advisor.steer_backlash(*self.slack_run(0.5, drift)), 0.5, places=3)

    def test_no_slack_reads_none_and_too_few_steps_say_nothing(self):
        self.assertAlmostEqual(advisor.steer_backlash(*self.slack_run(0.0)), 0.0, places=6)
        t, sp, ab, mo = self.slack_run(0.5)
        n = int(0.6 * HZ) * 3
        self.assertIsNone(advisor.steer_backlash(t[:n], sp[:n], ab[:n], mo[:n]))

    def test_the_lines_it_suggests(self):
        s = advisor.backlash_suggestions({"frontleft": 0.53, "frontright": 0.33, "backleft": 0.6, "backright": 0.54})
        self.assertEqual(s, {"encoder_warn_deg": 1.1, "sync_deadband_deg": 0.75})
        self.assertIsNone(advisor.backlash_suggestions({}))

    def test_a_steering_report_says_it(self):
        t, sp, ab, mo = self.slack_run(0.5)
        doc = {"test": "steer_step", "env": "BLOCKS", "robot": {"modules": ["frontleft"]}, "meta": {},
               "channels": {"t": t, "m0.sp": sp, "m0.steer": ab, "m0.motor": mo}}
        rep = advisor.steer_report(doc, G)
        self.assertAlmostEqual(rep["backlash"]["frontleft"], 0.5, places=3)
        self.assertTrue(any(f["title"].startswith("Steering backlash: frontleft 0.50") for f in rep["findings"]))


class DriveBacklashTest(unittest.TestCase):
    """198 (Stuart 12-04): each drive gearbox's slack, from the floor test's pushes."""

    def run_doc(self, slack_m, stuck=()):
        t, phase = [], []
        ch = {f"m{i}.pos": [] for i in range(4)}
        for k in range(7):   # alignment, then six pushes, alternating
            p = 0 if k == 0 else k * (1 if k % 2 else -1)
            for _ in range(50):
                t.append(len(t) / 100.0)
                phase.append(p)
                for i in range(4):
                    way = 0 if p == 0 else (1 if p > 0 else -1) * (1 if i in (0, 3) else -1)
                    ch[f"m{i}.pos"].append(1.0 + (0 if i in stuck else way * slack_m / 2))
        ch.update(t=t, phase=phase)
        return {"test": "drive_backlash", "env": "FIELD", "channels": ch,
                "robot": {"modules": ["frontleft", "frontright", "backleft", "backright"]},
                "meta": {"push_volts": 0.5, "drive_gear_ratio": 4.71}}

    def test_it_measures_each_gearbox(self):
        rep = advisor.analyze(self.run_doc(0.0012), {}, wheel_d_in=3.0)
        fl = rep["modules"]["frontleft"]
        self.assertAlmostEqual(fl["slack_mm"], 1.2, places=3)
        wheel = 0.0012 / (math.pi * 3 * 0.0254) * 360
        self.assertAlmostEqual(fl["wheel_deg"], round(wheel, 3), places=3)
        self.assertAlmostEqual(fl["motor_deg"], round(wheel * 4.71, 2), places=2)
        self.assertTrue(rep["summary"].startswith("Drive backlash at the wheel: frontleft 1.80°"), rep["summary"])

    def test_a_motor_that_never_turned_says_push_harder(self):
        rep = advisor.analyze(self.run_doc(0.0012, stuck=(2,)), {}, wheel_d_in=3.0)
        self.assertTrue(any(f["title"] == "backleft: the motor didn't turn" for f in rep["findings"]), rep["findings"])

    def test_turning_far_more_than_slack_is_the_wheel(self):
        rep = advisor.analyze(self.run_doc(0.03), {}, wheel_d_in=3.0)
        self.assertTrue(any("turned far more than gear slack" in f["title"] for f in rep["findings"]))


class SlackInTheAdviceTest(unittest.TestCase):
    """200 (Stuart 12-04: "all three now"): the measured slack used in the tuning advice."""

    def steer_doc(self, slack, feedback=None, hunt=0.0):
        t, sp, ab, mo = BacklashTest().slack_run(slack)
        if hunt:   # settled, the wheel rocks +/- hunt across the slack, a swing every 60 ms
            seg_start = 0
            for k in range(1, len(t)):
                if sp[k] != sp[k - 1]:
                    seg_start = k
                if k - seg_start > 60:
                    ab[k] += hunt if ((k - seg_start) // 12) % 2 else -hunt
        meta = {} if feedback is None else {"steer_feedback_absolute": 1.0 if feedback == "absolute" else 0.0}
        return {"test": "steer_step", "env": "BLOCKS", "robot": {"modules": ["frontleft"]}, "meta": meta,
                "channels": {"t": t, "m0.sp": sp, "m0.steer": ab, "m0.motor": mo}}

    def test_a_goal_no_gain_can_reach_is_raised_to_what_the_slack_allows(self):
        rep = advisor.steer_report(self.steer_doc(1.6), G)
        goal = next(x for x in rep["targets"] if x["name"].startswith("small-step"))
        self.assertAlmostEqual(goal["target"], 1.0)   # 1.6 / 2 + 0.2
        self.assertTrue(any(f["title"].startswith("Small-step goal 1.00") for f in rep["findings"]))
        # The robot's own measured slack is used before this run's.
        rep2 = advisor.steer_report(self.steer_doc(1.6), G, known_slack={"frontleft": 0.4})
        goal2 = next(x for x in rep2["targets"] if x["name"].startswith("small-step"))
        self.assertAlmostEqual(goal2["target"], 0.75, msg="0.4 / 2 + 0.2 is under the usual goal")

    def test_a_loop_on_the_absolute_encoder_that_hunts_is_told_so(self):
        g = dict(G, **{"Steer/kI": 0.0001, "Steer/IZone": 3.0})
        rep = advisor.steer_report(self.steer_doc(0.6, "absolute", hunt=0.4), g)
        self.assertIn("frontleft", rep["hunting"])
        self.assertTrue(rep["next"]["title"].startswith("Hunts across the gear slack"), rep["next"]["title"])
        self.assertEqual(rep["next"]["action"]["values"], {"Steer/kI": 0.00005})
        self.assertFalse(any(f["title"].startswith("Jitters") for f in rep["findings"]), "not halve kD")
        no_ki = advisor.steer_report(self.steer_doc(0.6, "absolute", hunt=0.4), G)
        self.assertAlmostEqual(no_ki["next"]["action"]["values"]["Steer/kP"], 0.0067 * 0.8)

    def test_on_the_motor_encoder_the_slack_is_outside_the_loop(self):
        rep = advisor.steer_report(self.steer_doc(0.6, "motor", hunt=0.4), G)
        self.assertNotIn("hunting", rep)

    def drive_doc(self, chatter=False):
        t = [i / 100.0 for i in range(500)]
        sp = [0.0 if x < 0.5 else 0.5 if x < 1.5 else 1.0 if x < 2.5 else 0.5 if x < 3.5 else 0.0 for x in t]
        ch = {"t": t, "sp": sp}
        for i in range(4):
            v, y = [], 0.0
            for k, s in enumerate(sp):
                y += (s - y) * 0.2
                jiggle = (0.06 if (k // 3) % 2 else -0.06) if chatter and t[k] > 3.8 else 0.0
                v.append(y + jiggle)
            ch[f"m{i}.v"] = v
        return {"test": "drive_step", "env": "FIELD", "channels": ch,
                "robot": {"modules": ["frontleft", "frontright", "backleft", "backright"]}, "meta": {}}

    def test_steps_that_cross_the_drive_slack_are_not_graded(self):
        slack = {"frontleft": 6.0, "frontright": 6.0, "backleft": 6.0, "backright": 6.0}
        rep = advisor.drive_report(self.drive_doc(), {"Drive/kP": 0.1}, drive_backlash=slack)
        self.assertTrue(all(m.get("slack_steps_skipped") for m in rep["modules"].values()))
        self.assertTrue(any(f["title"].startswith("Steps that cross the gear slack") for f in rep["findings"]))
        plain = advisor.drive_report(self.drive_doc(), {"Drive/kP": 0.1})
        self.assertFalse(any(m.get("slack_steps_skipped") for m in plain["modules"].values()), "not without a measured slack")

    def test_chatter_around_a_stop_is_found_and_kD_goes(self):
        rep = advisor.drive_report(self.drive_doc(chatter=True), {"Drive/kP": 0.1, "Drive/kD": 0.01},
                                   drive_backlash={"frontleft": 6.0})
        self.assertIn("frontleft", rep["chatter"])
        f = next(x for x in rep["findings"] if x["title"].startswith("Chatters around a stop"))
        self.assertEqual(f["action"]["values"], {"Drive/kD": 0.0})
        self.assertIn("6° at the motor", f["why"])
        self.assertNotIn("chatter", advisor.drive_report(self.drive_doc(), {"Drive/kP": 0.1}))


class IntegralOvershootTest(unittest.TestCase):
    """186: overshoot only on the 10 deg steps, with kI on, is kI's, not kP's."""

    def test_small_steps_only_with_ki_blames_ki(self):
        rep = advisor.steer_report(run(os_small=0.18, os_large=0.02), dict(G, **{"Steer/kI": 0.0001, "Steer/IZone": 3.0}))
        self.assertIn("small steps only: the integral term", rep["next"]["title"])
        self.assertEqual(rep["next"]["action"]["values"], {"Steer/kI": 0.00005})

    def test_a_small_steps_overshoot_under_a_degree_doesnt_count(self):
        rep = advisor.steer_report(run(os_small=0.08, os_large=0.02), G)   # 0.8 deg on a 10 deg step
        self.assertLess(rep["worst"]["os"], 5)

    def test_big_steps_overshooting_still_blames_the_loop(self):
        rep = advisor.steer_report(run(os_small=0.0, os_large=0.25), dict(G, **{"Steer/kI": 0.0001}))
        self.assertNotIn("integral term", rep["next"]["title"])


class TurnedAroundTest(unittest.TestCase):
    """188: a module YAGSL turned around (at 180 deg for a 0 deg command) drives backward on purpose."""

    def drive_run(self, angles):
        t = [i / 100.0 for i in range(300)]
        sp = [0.0 if x < 0.5 else 0.25 if x < 1.5 else 0.5 for x in t]
        ch = {"t": t, "sp": sp}
        for i, a in enumerate(angles):
            sign = -1.0 if abs(((a + 180) % 360) - 180) > 90 else 1.0
            ch[f"m{i}.v"] = [sign * (s * (1 - math.exp(-((x - 0.5) % 1.0) / 0.05)) if x >= 0.5 else 0.0) for s, x in zip(sp, t)]
            ch[f"m{i}.steer"] = [float(a)] * len(t)
        names = ["frontleft", "frontright", "backleft", "backright"]
        return {"test": "drive_step", "env": "BLOCKS", "channels": ch, "robot": {"modules": names},
                "meta": {"angle_deg": 0.0}}

    def test_turned_around_wheels_are_not_backwards(self):
        rep = advisor.drive_report(self.drive_run([0, 179, 180.5, 2]), {"Drive/kP": 0.1})
        self.assertEqual(rep["flipped"], ["frontright", "backleft"])
        self.assertFalse(any(m["backwards"] for m in rep["modules"].values()))
        self.assertTrue(any(f["title"].startswith("Turned around 180") for f in rep["findings"]))
        self.assertNotIn("backwards", rep["summary"])

    def test_a_wheel_really_backwards_still_is(self):
        doc = self.drive_run([0, 0, 0, 0])
        doc["channels"]["m1.v"] = [-x for x in doc["channels"]["m1.v"]]   # pointing ahead, driving back
        rep = advisor.drive_report(doc, {"Drive/kP": 0.1})
        self.assertNotIn("flipped", rep)
        self.assertTrue(rep["modules"]["frontright"]["backwards"])


class RampGoalsTest(unittest.TestCase):
    """187: goals a 0.25 s ramp can reach (Black team: 0.145-0.154 s rise, 0.395 s settle at best)."""

    def test_the_goals_follow_the_ramp(self):
        self.assertEqual(advisor.steer_targets(0.0), advisor.STEER_TARGETS)
        t = advisor.steer_targets(0.25)
        self.assertGreater(t["large_rise_s"], 0.154)
        self.assertGreater(t["settle_s"], 0.395)
        self.assertLess(t["large_rise_s"], 0.2)

    def test_the_tuning_page_is_told_them(self):
        # Stuart 12-04: "make sure we can see that on the tuning page".
        from unittest import mock
        from slothtune import server
        s = server.Session()
        s.limits = lambda: {"steer": 10.0, "drive": 80.0}
        s.link = mock.Mock(gains=lambda: {"Steer/RampS": 0.25}, robot_info=lambda: {}, environment=lambda: {},
                           status=lambda: {}, is_connected=lambda: True)
        with mock.patch.object(server, "S", s), mock.patch.object(server.standardnt, "is_readonly", lambda _: False):
            st = server.api_state(None)
        self.assertEqual(st["limits"], {"steer": 10.0, "drive": 80.0})
        self.assertEqual(st["steer_goals"], advisor.steer_targets(0.25))

    def test_the_report_grades_against_them(self):
        rep = advisor.steer_report(run(), dict(G, **{"Steer/RampS": 0.25}))
        rise = next(x for x in rep["targets"] if x["name"].startswith("large-step rise"))
        self.assertEqual(rise["target"], advisor.steer_targets(0.25)["large_rise_s"])


if __name__ == "__main__":
    unittest.main()
