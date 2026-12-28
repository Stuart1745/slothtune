"""YAGSL 2027's swerve files beside 2026's: which year a project is, the same robot read into the same
numbers from either year, the 2027 config check, and every save written in the file's own year.

The fixtures are one robot twice: tests/fixtures/robots/Peashooter (YAGSL 2026.4.1) and
tests/fixtures/yagsl2027, the same modules, gearing, offsets, IDs and gains in YAGSL 2027's names and
units (https://yagsl.yassrobotics.com/upgrading-from-2026-to-2027). Every test works on a copy.
"""

import json
import math
import os
import shutil
import tempfile
import unittest
from unittest import mock

from slothtune import geometry as G, plant, ppcheck as P, wiring as W, yagslcfg as Y

HERE = os.path.dirname(os.path.abspath(__file__))
Y26 = os.path.join(HERE, "fixtures", "robots", "Peashooter")
Y27 = os.path.join(HERE, "fixtures", "yagsl2027")
NAMES = ("frontleft", "frontright", "backleft", "backright")


class Copy:
    """A throwaway copy of a fixture project, with helpers to change and read its swerve files."""

    def __init__(self, src):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, os.path.basename(src))
        shutil.copytree(src, self.path, ignore=shutil.ignore_patterns("build", ".gradle", "bin"))
        self.swerve = os.path.join(self.path, "src", "main", "deploy", "swerve")

    def read(self, rel):
        with open(os.path.join(self.swerve, rel), encoding="utf-8") as fh:
            return json.load(fh)

    def text(self, rel):
        with open(os.path.join(self.swerve, rel), encoding="utf-8") as fh:
            return fh.read()

    def change(self, rel, fn):
        d = self.read(rel)
        fn(d)
        with open(os.path.join(self.swerve, rel), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(d, fh, indent=2)

    def remove(self, rel):
        os.remove(os.path.join(self.path, rel))

    def project(self):
        return Y.Project(self.path)

    def close(self):
        self.tmp.cleanup()


class CopyCase(unittest.TestCase):
    def copy(self, src):
        c = Copy(src)
        self.addCleanup(c.close)
        return c

    def lint(self, project):
        return {f["id"]: f for f in Y.lint(project)}


class WhichYearTest(CopyCase):
    def test_the_vendordep_and_wpilib_say(self):
        a, b = Y.Project(Y26), Y.Project(Y27)
        self.assertEqual((a.yagsl_year, a.lib_year, a.wpilib_year), (2026, 2026, 2026))
        self.assertEqual((b.yagsl_year, b.lib_year, b.wpilib_year), (2027, 2027, 2027))
        self.assertEqual(Y.yagsl_vendordep(b.vendordeps), "2026.12.03", "YAGSL (Commands v2) is YAGSL's")

    def test_the_files_keys_decide_when_nothing_else_says(self):
        for src, year in ((Y27, 2027), (Y26, 2026)):
            c = self.copy(src)
            c.remove(os.path.join(".wpilib", "wpilib_preferences.json"))
            for f in os.listdir(os.path.join(c.path, "vendordeps")):
                c.remove(os.path.join("vendordeps", f))
            # build.gradle's GradleRIO version names the year too (wpiyear.of_project).
            for f in ("settings.gradle", "build.gradle"):
                if os.path.exists(os.path.join(c.path, f)):
                    c.remove(f)
            p = c.project()
            self.assertIsNone(p.lib_year)
            self.assertEqual(p.yagsl_year, year, src)

    def test_settings_gradle_names_the_year_when_preferences_dont(self):
        c = self.copy(Y27)
        c.remove(os.path.join(".wpilib", "wpilib_preferences.json"))
        with open(os.path.join(c.path, "settings.gradle"), "w", encoding="utf-8") as fh:
            fh.write("String wpilibYear = '2027_alpha7'\n")
        self.assertEqual(c.project().wpilib_year, 2027)

    def test_a_2027_project_needs_no_controllerproperties(self):
        p = Y.Project(Y27)
        self.assertNotIn("controllerproperties.json", p.files)
        self.assertFalse(p.writable("controllerproperties.json"))
        self.assertIn("controllerproperties.json", Y.Project(Y26).files, "2026 still loads it")


class SameRobotTest(unittest.TestCase):
    """The same robot in either year's files reads into the same numbers."""

    @classmethod
    def setUpClass(cls):
        cls.a, cls.b = Y.Project(Y26), Y.Project(Y27)

    def test_gearing_and_wheel(self):
        for f in ("drive_gear", "steer_gear", "wheel_d_in", "wheel_d_m", "max_module_speed", "drive_kind", "steer_kind"):
            self.assertEqual(getattr(self.a, f)(), getattr(self.b, f)(), f)
        self.assertAlmostEqual(self.b.wheel_d_m(), 3 * 0.0254, msg="inches in both files, meters on request")

    def test_offsets_inversions_and_ids(self):
        self.assertEqual(self.a.offsets(), self.b.offsets())
        for n in NAMES:
            for k in ("inverted", "absoluteEncoderInverted", "location"):
                self.assertEqual(self.a.module(n)[k], self.b.module(n)[k], (n, k))
            self.assertEqual(self.a.module(n)["drive"]["id"], self.b.module(n)["drive"]["id"])
        self.assertEqual({k: v for k, v in self.a.can_ids().items() if k < 10}, self.b.can_ids())
        self.assertEqual(self.a.gyro()["inverted"], self.b.gyro()["inverted"])
        self.assertEqual(self.a.gyro()["id"], self.b.gyro()["id"])
        self.assertEqual(Y.can_port(self.a.gyro()["canbus"]), Y.can_port(self.b.gyro()["canbus"]), "both on can_s0")

    def test_gains_in_the_tools_units(self):
        for loop in ("drive", "angle"):
            for k in ("p", "i", "d"):
                self.assertAlmostEqual(self.a.pidf[loop][k], self.b.pidf[loop][k], places=12, msg=(loop, k))
            self.assertNotIn("f", self.b.pidf[loop], "2027 has no f")
        self.assertEqual(self.b.data["modules/pidfproperties.json"]["angle"]["p"], 43.2,
                         "the file keeps volts per rotation")

    def test_a_gain_asks_the_motor_for_the_same_thing_in_either_year(self):
        # Decision 554. Worked out from the robot, not from pid_scale: YAGSL 2027 (YAMS) puts out volts for an error
        # in turns of the pod, or turns of the wheel a second; a 2026 SPARK puts out duty for degrees, or m/s.
        a, b = (p.data["modules/pidfproperties.json"] for p in (self.a, self.b))
        self.assertAlmostEqual(a["angle"]["p"] * 10 * 12, b["angle"]["p"] * 10 / 360, places=9, msg="10 degrees off")
        self.assertAlmostEqual(a["drive"]["p"] * 0.5 * 12, b["drive"]["p"] * 0.5 / (math.pi * 3 * 0.0254), places=5, msg="0.5 m/s slow")
        # An error changing at 90 degrees a second changes 0.09 of a degree in a SPARK's 1 ms loop.
        self.assertAlmostEqual(a["angle"]["d"] * 0.09 * 12, b["angle"]["d"] * 90 / 360, places=12)
        # 2 degrees off for half a second adds up 500 loops of 2 degrees.
        self.assertAlmostEqual(1e-6 * 2 * 500 * 12, 1e-6 * Y.pid_scale("angle", "i", 1) * 2 / 360 * 0.5, places=12)

    def test_a_tiny_gain_is_saved_as_it_is(self):
        for src in (Y26, Y27):
            c = Copy(src)
            self.addCleanup(c.close)
            p = c.project()
            p.apply(Y.edits_for_gains(p, {"Drive/kI": 1.5e-6, "Steer/kD": 4e-7}))
            back = c.project().pidf
            self.assertAlmostEqual(back["drive"]["i"], 1.5e-6, delta=1e-11, msg=src)
            self.assertAlmostEqual(back["angle"]["d"], 4e-7, delta=1e-11, msg=src)
        self.assertEqual([Y._fmt(v) for v in (263.0, 0.0506, -0.0, 1e-17)], ["263", "0.0506", "0", "0"])

    def test_no_wheel_diameter_refuses_a_drive_gain(self):
        c = Copy(Y27)
        self.addCleanup(c.close)
        p = c.project()
        p.data["modules/physicalproperties.json"]["gearing"]["drive"]["diameter"] = 0     # a file with 0 isn't opened (589)
        self.assertNotIn("p", p.pidf["drive"], "not a number that would be wrong")
        self.assertEqual(p.pidf["angle"]["p"], 0.01)
        with self.assertRaisesRegex(ValueError, "no wheel diameter"):
            p.year_edits([("modules/pidfproperties.json", ("drive", "p"), 0.1)])

    def test_current_limits_and_summary(self):
        self.assertEqual(self.a.phys["currentLimit"], self.b.phys["currentLimit"])
        sa, sb = Y.summary(self.a), Y.summary(self.b)
        for k in ("drive_gear", "steer_gear", "wheel_diameter_in", "max_module_speed_mps", "offsets",
                  "current_limit", "kv_nominal", "mass_kg"):
            self.assertEqual(sa[k], sb[k], k)
        self.assertEqual((sa["yagsl_year"], sb["yagsl_year"]), (2026, 2027))
        self.assertIsNone(sb["ramp"], "2027 has no ramp rate")

    def test_motor_type_names(self):
        self.assertEqual(Y.motor_kind("sparkflex"), "vortex", "2026's SPARK Flex is a Vortex")
        for old, new in (("neo", "sparkmax_neo"), ("sparkmax", "sparkmax_neo"), ("sparkflex", "sparkflex_vortex"),
                         ("neo550", "sparkmax_neo550")):
            self.assertEqual(Y.TYPE_2027["motor"][old], new)
            self.assertEqual(Y.motor_kind(old), Y.motor_kind(new))
        self.assertEqual(Y.TYPE_2027["gyro"]["canandgyro"], "canandgyro_can")

    def test_pathplanner_sees_the_same_robot(self):
        ra = {r["key"]: r for r in P.check(self.a)["rows"]}
        rb = {r["key"]: r for r in P.check(self.b)["rows"]}
        for k in ("driveGearing", "driveWheelRadius", "driveCurrentLimit", "flModuleX", "brModuleY"):
            self.assertEqual((ra[k]["code"], ra[k]["status"]), (rb[k]["code"], rb[k]["status"]), k)
        self.assertIn("no grip setting", rb["wheelCOF"]["source"])
        self.assertEqual(rb["wheelCOF"]["status"], "unknown", "nothing in 2027's files to compare")


class CanBusTest(unittest.TestCase):
    def test_2027_canbus_strings(self):
        for v, port in ((None, 0), ("", 0), ("0", 0), ("3", 3), ("4", 4), ("CAN_S2", 2), ("can_s4", 4),
                        ("5", 5), ("24", 24), ("CAN_D0", 5)):
            self.assertEqual(Y.can_port(v), port, v)
        self.assertIsNone(Y.can_port("rio"), "a name goes to the vendor")
        with self.assertRaises(ValueError):
            Y.can_port("25")
        self.assertEqual((Y.bus_name(0), Y.bus_name(4), Y.bus_name(5)), ("can_s0", "can_s4", "can_d0"))


class Lint2027Test(CopyCase):
    def test_a_clean_2027_robot(self):
        f = self.lint(Y.Project(Y27))
        self.assertFalse([k for k in f if k.startswith("yagsl2027_") and f[k]["level"] != "info"], f.keys())
        self.assertNotIn("yagsl_mixed_years", f)
        self.assertNotIn("yagsl_schema", f, "2026.12.03 is read now")
        for gone in ("steer_ramp", "steer_ramp_low", "drive_ramp", "steer_feedback", "drive_f_ignored", "canandgyro_canbus"):
            self.assertNotIn(gone, f, gone)
        self.assertIn("SocketCAN", f["canandgyro_sim_windows"]["why"])

    def test_the_canandgyro_bus_counts_in_2027(self):
        c = self.copy(Y27)
        c.change("swervedrive.json", lambda d: d["gyro"].update(canbus="2"))
        self.assertNotIn("canandgyro_canbus", self.lint(c.project()), "2027 honors it")
        c26 = self.copy(Y26)
        c26.change("swervedrive.json", lambda d: d["imu"].update(canbus="2"))
        self.assertIn("canandgyro_canbus", self.lint(c26.project()), "2026 still ignores it")

    def test_a_newer_yagsl_than_the_tools_know(self):
        c = self.copy(Y27)
        c.change(os.path.join("..", "..", "..", "..", "vendordeps", "yagsl_commands2.json"), lambda d: d.update(version="2027.1.0"))
        self.assertIn("yagsl_schema", self.lint(c.project()))

    def test_old_names_in_a_2027_project(self):
        c = self.copy(Y27)

        def old_sd(d):
            d["imu"] = d.pop("gyro")
            d["invertedIMU"] = d.pop("gyroInvert")
        c.change("swervedrive.json", old_sd)
        c.change("modules/frontleft.json", lambda d: d.update(encoder=d.pop("absoluteEncoder")))
        c.change("modules/physicalproperties.json", lambda d: d.update(rampRate={"drive": 0.05, "angle": 0.25}))
        c.change("modules/pidfproperties.json", lambda d: d["drive"].update(f=0, iz=0))
        p = c.project()
        self.assertEqual(p.yagsl_year, 2027, "the vendordep says")
        f = self.lint(p)
        self.assertEqual(f["yagsl_mixed_years"]["level"], "error")
        self.assertIn("imu in swervedrive.json is gyro now", f["yagsl2027_renamed"]["why"])
        self.assertIn("encoder in frontleft.json is absoluteEncoder now", f["yagsl2027_renamed"]["why"])
        self.assertIn("rampRate in physicalproperties.json", f["yagsl2027_removed"]["title"])
        self.assertIn("drive.f in pidfproperties.json", f["yagsl2027_removed"]["title"])
        self.assertIn("removed in YAGSL 2027", f["yagsl2027_removed"]["title"])
        self.assertEqual(f["yagsl2027_no_gyro"]["level"], "error")
        self.assertIn("frontleft", f["yagsl2027_no_absolute_encoder"]["title"])
        self.assertNotIn("steer_ramp", f, "a removed setting is reported once, as removed")
        # The tool still reads the robot's numbers from the old names.
        self.assertEqual(p.encoder("frontleft")["type"], "revthroughbore_attached")

    def test_a_controllerproperties_left_behind(self):
        c = self.copy(Y27)
        shutil.copy(os.path.join(Y26, "src", "main", "deploy", "swerve", "controllerproperties.json"), c.swerve)
        self.assertIn("controllerproperties.json", self.lint(c.project())["yagsl2027_removed"]["title"])

    def test_types_the_schema_doesnt_list(self):
        c = self.copy(Y27)
        c.change("modules/frontright.json", lambda d: d["angle"].update(type="sparkmax_neo55"))
        c.change("modules/backright.json", lambda d: d["absoluteEncoder"].update(type="throughbore_attached"))
        f = self.lint(c.project())
        t = f["yagsl2027_unknown_type"]["title"]
        self.assertIn('frontright steering "sparkmax_neo55"', t)
        self.assertIn('backright encoder "throughbore_attached"', t)
        self.assertIn("config.yagsl.com/beta", f["yagsl2027_unknown_type"]["fix"]["instruction"])
        # A 2026 name is reported once, as renamed, not also as unknown.
        c2 = self.copy(Y27)
        c2.change("modules/backleft.json", lambda d: d["drive"].update(type="neo"))
        self.assertNotIn("yagsl2027_unknown_type", self.lint(c2.project()))

    def test_every_schema_type_is_known(self):
        self.assertEqual(len(Y.TYPES_KNOWN_2027["motor"]), 32)
        self.assertEqual(len(Y.TYPES_KNOWN_2027["encoder"]), 18)
        self.assertEqual(len(Y.TYPES_KNOWN_2027["gyro"]), 6)
        for t in ("sparkmax_neo550", "sparkflex_vortex", "nova_neo2", "splineencoder_can", "systemcore_internal"):
            self.assertTrue(any(t in s for s in Y.TYPES_KNOWN_2027.values()), t)

    def test_an_encoder_its_controller_cant_read(self):
        c = self.copy(Y27)
        c.change("modules/frontleft.json", lambda d: d["absoluteEncoder"].update(type="thrifty_attached"))
        c.change("modules/backleft.json", lambda d: (d["angle"].update(type="nova_neo550"),
                                                     d["absoluteEncoder"].update(type="analog5v_attached")))
        t = self.lint(c.project())["yagsl2027_encoder_controller"]["title"]
        self.assertIn("frontleft (thrifty_attached on sparkmax_neo550)", t)
        self.assertIn("backleft (analog5v_attached on nova_neo550)", t)
        ok = self.copy(Y27)
        ok.change("modules/frontleft.json", lambda d: (d["angle"].update(type="nova_neo550"),
                                                       d["absoluteEncoder"].update(type="thrifty_attached")))
        self.assertNotIn("yagsl2027_encoder_controller", self.lint(ok.project()))

    def test_what_the_schema_requires(self):
        c = self.copy(Y27)
        c.change("modules/frontleft.json", lambda d: (d["absoluteEncoder"].pop("channel", None), d["drive"].pop("canbus", None)))
        c.change("swervedrive.json", lambda d: (d["gyro"].pop("canbus", None), d["gyro"].update(channel=7)))
        f = self.lint(c.project())
        t = f["yagsl2027_schema_required"]["title"]
        for k in ("frontleft absoluteEncoder.channel", "frontleft drive.canbus", "gyro.canbus"):
            self.assertIn(k, t)
        self.assertEqual(f["yagsl2027_schema_required"]["level"], "warn")
        self.assertIn("yagsl2027_gyro_channel", f)

    def test_2026_type_names(self):
        c = self.copy(Y27)
        c.change("modules/backleft.json", lambda d: d["drive"].update(type="neo"))
        c.change("swervedrive.json", lambda d: d["gyro"].update(type="canandgyro"))
        why = self.lint(c.project())["yagsl2027_type_names"]["why"]
        self.assertIn("backleft drive neo is sparkmax_neo now", why)
        self.assertIn("gyro canandgyro is canandgyro_can now", why)

    def test_a_gyro_2027_cant_use(self):
        c = self.copy(Y27)
        c.change("swervedrive.json", lambda d: d["gyro"].update(type="navx_spi"))
        self.assertEqual(self.lint(c.project())["yagsl2027_gyro_gone"]["level"], "error")

    def test_the_new_keys_are_known_and_checked(self):
        c = self.copy(Y27)
        c.change("modules/frontright.json", lambda d: d.update(absoluteEncoderGearRatio=0.5))
        f = self.lint(c.project())
        self.assertNotIn("yagsl2027_encoder_ratio", f, "0.5 is a good ratio")
        c.change("swervedrive.json", lambda d: d.update(gyroAxis="sideways", cosineCompensation="yes"))
        c.change("modules/frontright.json", lambda d: d.update(absoluteEncoderGearRatio=2))
        f = self.lint(c.project())
        self.assertEqual(f["yagsl2027_gyro_axis"]["level"], "error")
        self.assertEqual(f["yagsl2027_cosine"]["level"], "warn")
        self.assertIn("frontright", f["yagsl2027_encoder_ratio"]["title"])

    def test_the_stator_current_limit(self):
        c = self.copy(Y27)
        c.change("modules/physicalproperties.json", lambda d: d["statorCurrentLimit"].update(drive=60.5))
        self.assertIn("drive 60.5", self.lint(c.project())["yagsl2027_stator_whole"]["title"])
        c.change("modules/physicalproperties.json", lambda d: d.pop("statorCurrentLimit"))
        f = self.lint(c.project())
        self.assertIn("40 A drive", f["yagsl2027_stator_default"]["title"])
        c.change("modules/physicalproperties.json", lambda d: d.update(statorCurrentLimit={"drive": 90, "angle": 20}))
        fix = self.lint(c.project())["drive_current_over_policy"]["fix"]
        self.assertEqual(fix["path"], ["statorCurrentLimit", "drive"], "the fix names 2027's key")

    def test_one_can_id_on_two_buses(self):
        c = self.copy(Y27)
        c.change("modules/frontleft.json", lambda d: d["drive"].update(id=7, canbus="1"))
        self.assertNotIn("can_duplicate", self.lint(c.project()), "ID 7 on can_s1 and on can_s0")
        c.change("modules/frontleft.json", lambda d: d["drive"].update(canbus=""))
        self.assertIn("on can_s0", self.lint(c.project())["can_duplicate"]["title"])

    def test_bus_numbers_and_names(self):
        c = self.copy(Y27)
        c.change("modules/frontleft.json", lambda d: d["drive"].update(canbus="31"))
        c.change("modules/backleft.json", lambda d: d["angle"].update(canbus="canivore"))
        f = self.lint(c.project())
        self.assertIn("frontleft drive", f["yagsl2027_canbus_number"]["title"])
        self.assertIn("backleft angle", f["yagsl2027_canbus_name"]["title"])

    def test_modules_with_their_own_gearing(self):
        c = self.copy(Y27)
        c.change("modules/frontleft.json", lambda d: d.update(gearing={"drive": {"gearRatio": 6.0}}))
        p = c.project()
        self.assertIn("5.5", self.lint(p)["yagsl2027_gearing_drive_gearRatio"]["title"])
        self.assertEqual(p.drive_gear(), 5.5, "they disagree: the shared value")
        for n in NAMES:
            c.change(f"modules/{n}.json", lambda d: d.update(gearing={"drive": {"gearRatio": 6.0}}))
        self.assertEqual(c.project().drive_gear(), 6.0, "a module's own gearing wins in 2027")


class Lint2026Test(CopyCase):
    def test_2027_names_in_a_2026_project_are_only_news(self):
        c = self.copy(Y26)
        c.change("swervedrive.json", lambda d: d.update(gyroAxis="yaw", gyroInvert=False))
        f = self.lint(c.project())["yagsl_mixed_years"]
        self.assertEqual(f["level"], "info", "YAGSL 2026 skips them: harmless")
        c.change("swervedrive.json", lambda d: d.update(gyroInvert=True))
        p = c.project()
        self.assertEqual(self.lint(p)["yagsl_mixed_years"]["level"], "warn", "it says the opposite of invertedIMU")
        self.assertFalse(p.gyro()["inverted"], "YAGSL 2026 reads invertedIMU, and only that")

    def test_the_2026_rules_are_unchanged(self):
        f = self.lint(Y.Project(Y26))
        self.assertIn("drive_ramp", f)
        self.assertIn("steer_feedback", f)
        self.assertFalse([k for k in f if k.startswith("yagsl2027_") or k == "yagsl_mixed_years"])


class WritesTest(CopyCase):
    """Every save path writes the key the file's year reads, and only that."""

    def both(self):
        return self.copy(Y26), self.copy(Y27)

    def test_offsets_inversions_and_ids(self):
        for c in self.both():
            p = c.project()
            p.apply([("modules/frontleft.json", ("absoluteEncoderOffset",), 12.5),
                     ("modules/frontleft.json", ("inverted", "drive"), False),
                     ("modules/frontleft.json", ("absoluteEncoderInverted",), False),
                     ("modules/frontleft.json", ("drive", "id"), 21)])
            m = c.read("modules/frontleft.json")
            self.assertEqual((m["absoluteEncoderOffset"], m["inverted"]["drive"], m["absoluteEncoderInverted"],
                              m["drive"]["id"]), (12.5, False, False, 21))
            self.assertEqual(c.project().offsets()["frontleft"], 12.5)

    def test_the_gyro_inversion(self):
        a, b = self.both()
        for c, key, other in ((a, "invertedIMU", "gyroInvert"), (b, "gyroInvert", "invertedIMU")):
            for asked in ("invertedIMU", "gyroInvert"):
                c.project().apply([("swervedrive.json", (asked,), asked == "invertedIMU")])
                sd = c.read("swervedrive.json")
                self.assertEqual(sd[key], asked == "invertedIMU", (key, asked))
                self.assertNotIn(other, sd, "never the other year's key")
            c.project().apply([("swervedrive.json", ("invertedIMU",), True)])
            self.assertTrue(c.project().gyro()["inverted"])

    def test_gains(self):
        a, b = self.both()
        gains = {"Steer/kP": 0.02, "Steer/kD": 0.0002, "Drive/kP": 0.1, "Steer/IZone": 1.0, "Steer/RampS": 0.2}
        for c in (a, b):
            p = c.project()
            p.apply(Y.edits_for_gains(p, gains))
        fa, fb = a.read("modules/pidfproperties.json"), b.read("modules/pidfproperties.json")
        self.assertEqual((fa["angle"]["p"], fa["angle"]["iz"], fa["drive"]["p"]), (0.02, 1.0, 0.1))
        self.assertEqual(a.read("modules/physicalproperties.json")["rampRate"]["angle"], 0.2)
        self.assertAlmostEqual(fb["angle"]["p"], 86.4, msg="0.02 duty a degree is 86.4 V a rotation")
        self.assertAlmostEqual(fb["angle"]["d"], 0.000864, places=9, msg="and a kD is per second, not per 1 ms loop")
        turn = math.pi * 3 * 0.0254   # one turn of the 3 in wheel, meters
        self.assertAlmostEqual(fb["drive"]["p"], 0.1 * 12 * turn, places=6, msg="volts per turn a second, not per m/s")
        self.assertNotIn("iz", fb["angle"], "2027 has no integral zone")
        self.assertNotIn("rampRate", b.read("modules/physicalproperties.json"), "nor a ramp rate")
        pa, pb = a.project(), b.project()
        for loop, k in (("angle", "p"), ("angle", "d"), ("drive", "p")):
            self.assertAlmostEqual(pa.pidf[loop][k], pb.pidf[loop][k], places=9)

    def test_a_pods_gains_go_to_slothtune_json_in_both(self):
        for c in self.both():
            p = c.project()
            e = Y.edits_for_gains(p, {"Steer/kP": 0.01, "Pod/frontleft/Steer/kP": 0.03})
            self.assertIn(("slothtune.json", ("podGains", "frontleft", "steer", "p"), 0.03), e)
            self.assertNotIn(("slothtune.json", ("podGains", "frontright", "steer", "p"), 0.01), e,
                             "the shared gain read in the tool's units in both years")

    def test_current_limit_gearing_and_wheel(self):
        a, b = self.both()
        for c in (a, b):
            c.project().apply([("modules/physicalproperties.json", ("currentLimit", "drive"), 40.0),
                               ("modules/physicalproperties.json", ("conversionFactors", "drive", "gearRatio"), 6.12),
                               ("modules/physicalproperties.json", ("conversionFactors", "drive", "diameter"), 2.95)])
        ra, rb = a.read("modules/physicalproperties.json"), b.read("modules/physicalproperties.json")
        self.assertEqual(ra["currentLimit"]["drive"], 40.0)
        self.assertEqual(ra["conversionFactors"]["drive"]["diameter"], 2.95)
        self.assertEqual(rb["statorCurrentLimit"]["drive"], 40)
        self.assertIn('"drive": 40,', b.text("modules/physicalproperties.json"), "whole amps")
        self.assertEqual((rb["gearing"]["drive"]["gearRatio"], rb["gearing"]["drive"]["diameter"]), (6.12, 2.95))
        self.assertNotIn("currentLimit", rb)
        self.assertNotIn("conversionFactors", rb)
        self.assertEqual((a.project().wheel_d_in(), a.project().drive_gear()), (b.project().wheel_d_in(), b.project().drive_gear()))

    def test_a_module_that_overrides_the_gearing_gets_it_too(self):
        b = self.copy(Y27)
        b.change("modules/frontleft.json", lambda d: d.update(gearing={"drive": {"diameter": 3.0}}))
        b.project().apply([("modules/physicalproperties.json", ("gearing", "drive", "diameter"), 2.9)])
        self.assertEqual(b.read("modules/frontleft.json")["gearing"]["drive"]["diameter"], 2.9,
                         "its own value would win over the shared one on the robot")
        self.assertNotIn("diameter", b.read("modules/frontright.json").get("gearing", {}).get("drive", {}))

    def test_device_types_in_the_years_names(self):
        a, b = self.both()
        b.project().apply([("modules/frontleft.json", ("encoder", "type"), "attached"),
                           ("modules/frontleft.json", ("drive", "type"), "sparkflex"),
                           ("swervedrive.json", ("imu", "type"), "canandgyro")])
        m = b.read("modules/frontleft.json")
        self.assertEqual((m["absoluteEncoder"]["type"], m["drive"]["type"]), ("revthroughbore_attached", "sparkflex_vortex"))
        self.assertNotIn("encoder", m)
        self.assertEqual(b.read("swervedrive.json")["gyro"]["type"], "canandgyro_can")
        a.project().apply([("swervedrive.json", ("gyro", "type"), "canandgyro_can"),
                           ("modules/frontleft.json", ("absoluteEncoder", "type"), "revthroughbore_attached")])
        self.assertEqual(a.read("swervedrive.json")["imu"]["type"], "canandgyro")
        self.assertEqual(a.read("modules/frontleft.json")["encoder"]["type"], "attached")
        self.assertNotIn("gyro", a.read("swervedrive.json"))

    def test_a_setting_the_year_doesnt_have_is_refused(self):
        a, b = self.both()
        for edit in (("modules/physicalproperties.json", ("rampRate", "angle"), 0.1),
                     ("modules/pidfproperties.json", ("drive", "f"), 0.1),
                     ("modules/pidfproperties.json", ("angle", "iz"), 1.0),
                     ("modules/physicalproperties.json", ("wheelGripCoefficientOfFriction",), 1.2),
                     ("modules/physicalproperties.json", ("conversionFactors", "angle", "factor"), 360)):
            with self.assertRaisesRegex(ValueError, "removed in YAGSL 2027"):
                b.project().preview([edit])
        for edit in (("modules/pidfproperties.json", ("drive", "s"), 0.1),
                     ("swervedrive.json", ("gyroAxis",), "yaw"),
                     ("modules/frontleft.json", ("absoluteEncoderGearRatio",), 0.5)):
            with self.assertRaisesRegex(ValueError, "YAGSL 2027 setting"):
                a.project().preview([edit])

    def test_no_save_leaves_a_2026_key_in_a_2027_file(self):
        b = self.copy(Y27)
        p = b.project()
        f = {x["id"]: x for x in Y.lint(p)}
        edits = [(x["fix"]["file"], tuple(x["fix"]["path"]), x["fix"]["value"]) for x in f.values()
                 if (x.get("fix") or {}).get("kind") == "edit" and x["fix"]["file"] != "slothtune.json"]
        edits += Y.edits_for_gains(p, {"Steer/kP": 0.02, "Steer/RampS": 0.25, "Drive/IZone": 1.0})
        edits += [("swervedrive.json", ("invertedIMU",), True),
                  ("modules/physicalproperties.json", ("currentLimit", "angle"), 20)]
        p.apply(edits)
        self.assertEqual(b.project().year_mix(), [], "every file still all 2027")

    def test_the_wheel_size_and_gyro_checks_name_the_years_setting(self):
        doc = {"channels": plant.coast_push(tape_m=3.0, real_in=(2.8, 2.8, 2.8, 2.8), configured_in=3.0)}
        for year, key in ((2026, "conversionFactors"), (2027, "gearing")):
            r = G.wheel_sizes(doc, 3.0, 3.0, list(NAMES), year=year)
            self.assertEqual(r["edits"][0][1][0], key, year)
        self.assertEqual(G.wheel_sizes(doc, 3.0, 3.0, list(NAMES))["edits"][0][1][0], "conversionFactors",
                         "2026 unless told")


class WiringTest(CopyCase):
    def test_devices_and_their_systemcore_port(self):
        c = self.copy(Y27)
        c.change("modules/frontleft.json", lambda d: d["drive"].update(canbus="2"))
        p = c.project()
        found = {d["name"]: d for d in W.discover(p)}
        self.assertEqual(found["frontleft drive"]["port"], 2)
        self.assertEqual(found["gyro"]["model"], "canandgyro_can")
        self.assertNotIn("frontleft encoder", found, "an attached encoder isn't on CAN")
        with open(W.map_path(p), "w", encoding="utf-8") as fh:
            json.dump({"buses": [{"name": "drive", "port": "S0", "chain": ["roboRIO"]},
                                 {"name": "mech", "port": "S2", "chain": ["roboRIO"]}]}, fh)
        m = W.load_map(p)
        self.assertIn("frontleft drive", m["buses"][1]["chain"], "on the bus plugged into S2")
        self.assertIn("frontright drive", m["buses"][0]["chain"])

    def test_2026_discovery_is_unchanged(self):
        found = {d["name"]: d for d in W.discover(Y.Project(Y26))}
        self.assertNotIn("port", found["frontleft drive"])
        self.assertEqual(found["gyro"]["model"], "canandgyro")


class SimulatorTest(unittest.TestCase):
    def test_a_canandgyro_on_windows(self):
        with mock.patch.object(Y.os, "name", "nt"):
            self.assertIn("SocketCAN", " ".join(Y.sim_warnings(Y.Project(Y27))))
            self.assertEqual(Y.sim_warnings(Y.Project(Y26)), [], "2026's ReduxLib runs in the simulator")


if __name__ == "__main__":
    unittest.main()
