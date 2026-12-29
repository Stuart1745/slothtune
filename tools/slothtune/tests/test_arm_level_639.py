"""Decisions 638 and 639: a mechanism the simulator doesn't model isn't jammed, its wheels' low speed is no fault, and where an
arm is level is told only when it holds enough gravity to tell."""
import unittest

from slothtune import advisor, autotune, modeltune as M, systems

from slothtune.tests.test_modeltune import ARM, sim_held


def arm(kg=None, level=0.0, env="FIELD", **reg):
    """A measuring run of an arm in radians: the gravity it holds, and the angle where that pulls hardest."""
    plant = dict(ARM, level=level)
    if kg is not None:
        plant["kG"] = kg
    t, pos, volts = sim_held(plant, "PIVOT", arpu=1.0)
    doc = {"test": "system_id", "env": env, "notes": ["system: Arm (PIVOT, rad)"], "meta": {},
           "channels": {"t": t, "pos": pos, "cmd": volts, "volts0": volts,
                        "spos": [p / 6.2831853 for p in pos],          # its SPARK counts rotations
                        "svel": [60 * v / 6.2831853 for v in M.velocity_from_position(t, pos)]}}
    gains = {k: {"value": 0.0} for k in ("kP", "kD", "kS", "kV", "kG", "kCos")}
    return systems.id_report(doc, None, dict({"name": "Arm", "kind": "PIVOT", "control": "Position", "gains": gains}, **reg),
                             {"controller": "SPARK MAX"})


def told(rep, *codes):
    return [f for f in rep["findings"] if f.get("code") in codes]


class Level(unittest.TestCase):
    def test_an_arm_zeroed_somewhere_else_is_still_told(self):
        f = told(arm(level=0.5), "sys.level_offset", "sys.no_gravity")
        self.assertEqual([(x["code"], x["level"]) for x in f], [("sys.level_offset", "warn")])
        self.assertIn("28.6 degrees", f[0]["title"])
        self.assertIn("two-jointed", f[0]["why"])

    def test_a_balanced_arm_is_not_told_to_zero(self):
        for env, word in (("FIELD", "spring"), ("SIM", "simulator")):
            f = told(arm(kg=0.004, level=1.4, env=env), "sys.level_offset", "sys.no_gravity")
            self.assertEqual([(x["code"], x["level"]) for x in f], [("sys.no_gravity", "info")])
            self.assertIn(word, f[0]["why"])

    def test_a_balanced_arms_kcos_is_not_held_back_for_its_angle(self):
        light, heavy = arm(kg=0.004, level=1.4)["computed"], arm(level=1.4)["computed"]
        self.assertNotIn("REV would see the wrong angle", str(light))
        self.assertAlmostEqual(light["apply"]["Arm/kCos"], 0.0, delta=0.05)
        self.assertIn("REV would see the wrong angle", str(heavy))
        self.assertNotIn("Arm/kCos", heavy["apply"])

    def test_code_with_its_own_gravity_volts_is_not_told_to_zero(self):
        f = told(arm(level=0.5, own_ff=True), "sys.level_offset")
        self.assertEqual(f[0]["level"], "info")
        self.assertIn("nothing has to be zeroed", f[0]["why"])

    def test_a_level_arm_says_nothing(self):
        self.assertEqual(told(arm(), "sys.level_offset", "sys.no_gravity"), [])


class Unmodeled(unittest.TestCase):
    def tune(self, env):
        still = {"test": "system_id", "env": env, "notes": ["system: Wheel (FLYWHEEL, rpm)"], "meta": {},
                 "channels": {"t": [i * 0.02 for i in range(60)], "pos": [0.0] * 60, "vel": [0.0] * 60, "cmd": [2.5] * 60}}
        r = autotune.PracticeSystemRunner("Wheel", "FLYWHEEL", gains={"kP": 0.001}, spark=True)
        run = r.run
        r.run = lambda test: (still, "ABORTED", "Wheel didn't move with 2.5 V (0 A): jammed, or something holds it. Stopped.") \
            if test == "system_id" else run(test)
        t = autotune.ModelTune(r, "Wheel")
        t.start()
        return autotune.wait(t, 60)

    def test_the_simulator_did_not_jam_it(self):
        j = self.tune("SIM")
        self.assertEqual(j["state"], "stopped")
        self.assertNotIn("jammed", str(j["message"]))
        self.assertIn(systems.SIM_STILL, j["message"])

    def test_on_a_robot_it_is_still_jammed(self):
        self.assertIn("jammed", self.tune("BLOCKS")["message"])


class Spin(unittest.TestCase):
    def spin(self, env):
        n, w = 300, 2.0
        t = [i * 0.01 for i in range(n)]
        cmd = [0.0 if i < 50 else w for i in range(n)]
        turned = [0.8 * 57.2958 * w * max(0.0, x - 0.5) for x in t]
        ch = {"t": t, "cmd_omega": cmd, "heading": turned}
        for i in range(4):
            ch[f"m{i}.v"] = [0.8 * c * 0.424264 for c in cmd]
            ch[f"m{i}.steer"] = [45.0] * n
        return [f["code"] for f in advisor.spin_report({"env": env, "channels": ch, "meta": {}})["findings"]]

    def test_the_simulators_slow_wheels_are_no_reason_to_tune(self):
        self.assertIn("spin.wheels_short", self.spin("FIELD"))
        self.assertIn("spin.sim_wheels_short", self.spin("SIM"))
        self.assertNotIn("spin.wheels_short", self.spin("SIM"))


if __name__ == "__main__":
    unittest.main()
