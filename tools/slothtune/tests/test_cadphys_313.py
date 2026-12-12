"""Decision 313: mechanism physics from the robot's Onshape URDF export (the one cad2ascope reads),
checked against a made-up export whose answers are worked out by hand."""

import io
import os
import tempfile
import unittest
import zipfile

from slothtune import cadphys as C, mechanics

# Onshape's layout: a root link, the grounded drivetrain under fixed_node_to_root_joint, a loose
# game piece under hanging_node_to_root_joint. Floor 0.05 m below the drivetrain's frame.
URDF = """<?xml version="1.0"?>
<robot name="testbot">
  <link name="root"/>
  <link name="drivetrain">
    <visual><geometry><mesh filename="meshes/dt.gltf"/></geometry></visual>
    <inertial><origin xyz="0 0 0.1" rpy="0 0 0"/><mass value="40"/>
      <inertia ixx="1" iyy="1" izz="2" ixy="0" ixz="0" iyz="0"/></inertial>
  </link>
  <link name="ascope_origin"><inertial><mass value="1e-9"/><inertia ixx="0" iyy="0" izz="0" ixy="0" ixz="0" iyz="0"/></inertial></link>
  <link name="arm">
    <visual><geometry><mesh filename="meshes/arm.gltf"/></geometry></visual>
    <inertial><origin xyz="0.4 0 0" rpy="0 0 0"/><mass value="2"/>
      <inertia ixx="0.01" iyy="0.1" izz="0.1" ixy="0" ixz="0" iyz="0"/></inertial>
  </link>
  <link name="stage1">
    <visual><geometry><mesh filename="meshes/s1.gltf"/></geometry></visual>
    <inertial><origin xyz="0 0 0.3" rpy="0 0 0"/><mass value="3"/>
      <inertia ixx="0" iyy="0" izz="0" ixy="0" ixz="0" iyz="0"/></inertial>
  </link>
  <link name="carriage">
    <visual><geometry><mesh filename="meshes/c.gltf"/></geometry></visual>
    <inertial><origin xyz="0 0 0" rpy="0 0 0"/><mass value="1"/>
      <inertia ixx="0" iyy="0" izz="0" ixy="0" ixz="0" iyz="0"/></inertial>
  </link>
  <link name="shooter">
    <visual><geometry><mesh filename="meshes/sh.gltf"/></geometry></visual>
    <inertial><origin xyz="0 0 0" rpy="0 0 0"/><mass value="1"/>
      <inertia ixx="0.002" iyy="0.003" izz="0.002" ixy="0" ixz="0" iyz="0"/></inertial>
  </link>
  <link name="bracket"><visual><geometry><mesh filename="meshes/b.gltf"/></geometry></visual></link>
  <link name="gamepiece">
    <visual><geometry><mesh filename="meshes/gp.gltf"/></geometry></visual>
    <inertial><mass value="0.25"/><inertia ixx="0" iyy="0" izz="0" ixy="0" ixz="0" iyz="0"/></inertial>
  </link>
  <joint name="fixed_node_to_root_joint" type="fixed"><parent link="root"/><child link="drivetrain"/></joint>
  <joint name="hanging_node_to_root_joint" type="fixed"><parent link="root"/><child link="gamepiece"/>
    <origin xyz="3 0 0" rpy="0 0 0"/></joint>
  <joint name="ascope_origin_frame" type="fixed"><parent link="drivetrain"/><child link="ascope_origin"/>
    <origin xyz="0 0 -0.05" rpy="0 0 0"/></joint>
  <joint name="j_arm" type="revolute"><parent link="drivetrain"/><child link="arm"/>
    <origin xyz="0.2 0 0.5" rpy="0 0 0"/><axis xyz="0 1 0"/><limit lower="-0.5" upper="1.5" effort="0" velocity="0"/></joint>
  <joint name="j_stage1" type="prismatic"><parent link="drivetrain"/><child link="stage1"/>
    <origin xyz="-0.2 0 0.1" rpy="0 0 0"/><axis xyz="0 0 1"/><limit lower="0" upper="0.6" effort="0" velocity="0"/></joint>
  <joint name="j_carriage" type="prismatic"><parent link="stage1"/><child link="carriage"/>
    <origin xyz="0 0 0.1" rpy="0 0 0"/><axis xyz="0 0 1"/><limit lower="0" upper="0.6" effort="0" velocity="0"/></joint>
  <joint name="j_shooter" type="continuous"><parent link="drivetrain"/><child link="shooter"/>
    <origin xyz="0 0 0.4" rpy="0 0 0"/><axis xyz="0 1 0"/></joint>
  <joint name="bracket_fastened" type="fixed"><parent link="drivetrain"/><child link="bracket"/></joint>
</robot>
"""

YAML = """robot:
  name: "testbot"
  folder: Robot_testbot
  origin_frame: ascope_origin
signals:
  arm: {units: rad}
  elevator: {units: m}
  shooter: {units: rad}
joints:
  j_arm: {signal: arm}
  j_stage1: {signal: elevator, ratio: 0.5}
  j_carriage: {signal: elevator, ratio: 0.5}
  j_shooter: {signal: shooter}
"""


def mechs(res):
    return {m["key"]: m for m in res["mechanisms"]}


class Robot(unittest.TestCase):
    def setUp(self):
        self.res = C.analyze(URDF, YAML, "testbot.zip")

    def test_the_robot_weight_leaves_out_the_loose_game_piece(self):
        r = self.res["robot"]
        self.assertAlmostEqual(r["mass_kg"], 47.0, places=6)
        self.assertEqual(r["massless"], 1)
        self.assertTrue(any("mated to nothing" in w for w in self.res["warnings"]))
        self.assertTrue(any("weigh nothing" in w for w in self.res["warnings"]))

    def test_heights_are_above_the_floor_at_the_origin_connector(self):
        r = self.res["robot"]
        # drivetrain com 0.15 up; arm 0.55; stage1 0.45; carriage 0.25; shooter 0.45 (all + 0.05).
        want = (40 * 0.15 + 2 * 0.55 + 3 * 0.45 + 1 * 0.25 + 1 * 0.45) / 47
        self.assertEqual(self.res["frame"], "ascope_origin")
        self.assertAlmostEqual(r["cg_height_m"], want, places=6)

    def test_yaw_inertia_adds_every_part_about_the_center(self):
        r = self.res["robot"]
        cx = (2 * 0.6 + 3 * -0.2 + 1 * -0.2) / 47
        parts = [(40, 0.0, 2.0), (2, 0.6, 0.1), (3, -0.2, 0.0), (1, -0.2, 0.0), (1, 0.0, 0.002)]
        want = sum(izz + m * (x - cx) ** 2 for m, x, izz in parts)
        self.assertAlmostEqual(r["yaw_moi_kgm2"], want, places=6)


class Mechanisms(unittest.TestCase):
    def setUp(self):
        self.m = mechs(C.analyze(URDF, YAML))

    def test_an_arm_has_its_inertia_about_the_pivot_and_its_gravity_moment(self):
        a = self.m["arm"]
        self.assertEqual(a["kind"], "pivot")
        self.assertAlmostEqual(a["moi_kgm2"], 0.1 + 2 * 0.4 ** 2, places=6)
        self.assertAlmostEqual(a["com_m"], 0.4, places=6)
        self.assertAlmostEqual(a["mass_kg"], 2.0, places=6)
        self.assertEqual(a["travel"], [-0.5, 1.5])

    def test_a_cascade_counts_its_lower_stage_by_its_speed(self):
        e = self.m["elevator"]
        self.assertEqual(e["kind"], "elevator")
        self.assertAlmostEqual(e["effective_kg"], 3 * 0.25 + 1 * 1.0, places=6)
        self.assertAlmostEqual(e["gravity_kg"], 3 * 0.5 + 1 * 1.0, places=6)
        self.assertAlmostEqual(e["mass_kg"], 4.0, places=6)
        self.assertEqual(e["travel"], [0.0, 1.2])

    def test_a_continuous_mate_is_a_wheel(self):
        s = self.m["shooter"]
        self.assertEqual(s["kind"], "flywheel")
        self.assertAlmostEqual(s["moi_kgm2"], 0.003, places=9)

    def test_without_the_yaml_each_j_mate_is_its_own(self):
        m = mechs(C.analyze(URDF))
        self.assertEqual(sorted(m), ["j_arm", "j_carriage", "j_shooter", "j_stage1"])
        self.assertAlmostEqual(m["j_stage1"]["effective_kg"], 4.0, places=6)
        self.assertEqual(m["j_arm"]["label"], "Arm")

    def test_a_vertical_axis_has_no_gravity(self):
        turret = URDF.replace('<axis xyz="0 1 0"/><limit lower="-0.5"', '<axis xyz="0 0 1"/><limit lower="-0.5"')
        a = mechs(C.analyze(turret, YAML))["arm"]
        self.assertAlmostEqual(a["com_m"], 0.0, places=9)
        ph = C.physics(a, {"motor": "NEO", "count": 1, "ratio": 50})["physics"]
        ff = mechanics.feedforward(ph)
        self.assertEqual(ff["kG"], 0.0)
        self.assertGreater(ff["kA"], 0)

    def test_an_export_with_no_masses_is_refused(self):
        bare = "<robot name='x'><link name='a'/><link name='b'/><joint name='j_b' type='revolute'>" \
               "<parent link='a'/><child link='b'/><axis xyz='0 0 1'/></joint></robot>"
        with self.assertRaises(C.CadError):
            C.analyze(bare)


class Physics(unittest.TestCase):
    def setUp(self):
        self.m = mechs(C.analyze(URDF, YAML))

    def test_the_arms_gains_follow_from_the_cad(self):
        r = C.physics(self.m["arm"], {"kind": "pivot", "motor": "NEO", "count": 1, "ratio": 50, "calculator": "ReCalc"})
        self.assertTrue(r["ok"], r)
        ph = r["physics"]
        self.assertEqual((ph["load_kg"], ph["arm_length_m"]), (2.0, 0.4))
        self.assertIn("the CAD and ReCalc", ph["calculator"])
        R, kv, kt, _ = mechanics.dc_motor("NEO", 1)
        ff = mechanics.feedforward(ph)
        self.assertAlmostEqual(ff["kA"], R * 0.42 / (50 * kt), places=9)
        self.assertAlmostEqual(ff["kG"], R * mechanics.G_ACCEL * 0.8 / (50 * kt), places=9)

    def test_an_elevator_holds_up_more_than_it_accelerates(self):
        r = C.physics(self.m["elevator"], {"motor": "NEO", "count": 2, "ratio": 10, "spool_diameter_m": 0.04}, "elevator")
        self.assertTrue(r["ok"], r)
        ph = r["physics"]
        ff = mechanics.feedforward(ph)
        R, kv, kt, _ = mechanics.dc_motor("NEO", 2)
        self.assertAlmostEqual(ff["kA"], R * 1.75 * 0.02 / (10 * kt), places=9)
        self.assertAlmostEqual(ff["kG"], R * 2.5 * 0.02 / (10 * kt) * mechanics.G_ACCEL, places=9)

    def test_the_motor_and_ratio_still_come_from_systems(self):
        r = C.physics(self.m["elevator"], {}, "elevator")
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["missing"]), 3)

    def test_a_slider_is_never_an_arm(self):
        r = C.physics(self.m["elevator"], {"motor": "NEO", "ratio": 5}, "pivot")
        self.assertFalse(r["ok"])

    def test_old_point_mass_arms_are_unchanged(self):
        ph = {"kind": "pivot", "motor": "NEO", "count": 1, "ratio": 50, "arm_length_m": 0.5, "load_kg": 3}
        R, kv, kt, _ = mechanics.dc_motor("NEO", 1)
        ff = mechanics.feedforward(ph)
        self.assertAlmostEqual(ff["kA"], R * 3 * 0.25 / (50 * kt), places=9)
        self.assertIsNone(mechanics.feedforward({"kind": "pivot", "motor": "NEO", "ratio": 50, "load_kg": 3})["kA"])


class Saved(unittest.TestCase):
    def test_saved_cad_weights_lay_over_typed_physics_and_keep_its_motor(self):
        from slothtune import systems
        arm = mechs(C.analyze(URDF, YAML))["arm"]
        cad = C.physics(arm, {"kind": "pivot", "motor": "NEO", "ratio": 50}, source="testbot.zip")["cad"]
        typed = {"kind": "pivot", "motor": "NEO", "count": 2, "ratio": 60, "arm_length_m": 0.7, "load_kg": 5}
        ph = systems.physics({"physics": typed, "cad": cad}, "PIVOT")
        self.assertEqual((ph["motor"], ph["count"], ph["ratio"]), ("NEO", 2, 60))
        self.assertEqual((ph["load_kg"], ph["arm_length_m"], ph["moi_kgm2"]), (2.0, 0.4, 0.42))
        self.assertTrue(any("testbot.zip" in n for n in ph["notes"]))
        # The CAD's numbers for an elevator are never laid over an arm's.
        self.assertEqual(systems.physics({"physics": typed, "cad": dict(cad, kind="elevator")}, "PIVOT")["load_kg"], 5)
        # No motor and ratio: the CAD alone is no physics.
        self.assertIsNone(systems.physics({"cad": cad}, "PIVOT"))


class Yaml(unittest.TestCase):
    def test_block_style_and_comments_read_as_flow_style_does(self):
        block = """# the robot repo's settings
robot:
  name: "testbot"   # shown in AdvantageScope
  origin_frame: ascope_origin
signals:
  elevator:
    units: m
joints:
  j_stage1:
    signal: elevator
    ratio: 0.5
  j_carriage: {signal: elevator, ratio: 0.5}
cameras:
  frame_prefix: cam_
  fallback: {resolution: [1280, 800], fov_deg: 70}
"""
        y = C._yaml(block)
        self.assertEqual(y["robot"], {"name": "testbot", "origin_frame": "ascope_origin"})
        self.assertEqual(y["joints"]["j_stage1"], {"signal": "elevator", "ratio": 0.5})
        self.assertEqual(y["joints"]["j_carriage"], {"signal": "elevator", "ratio": 0.5})
        self.assertAlmostEqual(mechs(C.analyze(URDF, block))["elevator"]["effective_kg"], 1.75, places=6)


class Matching(unittest.TestCase):
    def test_names_and_kinds_pair_them(self):
        m = C.analyze(URDF, YAML)["mechanisms"]
        got = C.match(m, {"ArmPivot": "PIVOT", "Elevator": "ELEVATOR", "Shooter": "FLYWHEEL", "Intake": "ROLLER"})
        self.assertEqual(got, {"arm": "ArmPivot", "elevator": "Elevator", "shooter": "Shooter"})

    def test_a_slider_never_pairs_with_a_wheel_and_a_saved_choice_stands(self):
        m = C.analyze(URDF, YAML)["mechanisms"]
        got = C.match(m, {"Elevator": "FLYWHEEL", "Wrist": "PIVOT"}, saved={"shooter": None})
        self.assertIsNone(got["elevator"])
        self.assertIsNone(got["shooter"])
        self.assertEqual(got["arm"], "Wrist")


class Reading(unittest.TestCase):
    def zipped(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("testbot/urdf/testbot.urdf", URDF)
            z.writestr("testbot/meshes/dt.gltf", "{}")
        return b.getvalue()

    def test_an_onshape_zip_reads_from_bytes_and_from_a_project(self):
        urdf, y, src = C.read(data=self.zipped(), name="testbot.zip")
        self.assertIn("<robot", urdf)
        self.assertIsNone(y)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cad", "drops"))
            with open(os.path.join(d, "cad", "drops", "testbot.zip"), "wb") as fh:
                fh.write(self.zipped())
            with open(os.path.join(d, "cad", "advantagescope.yaml"), "w", encoding="utf-8") as fh:
                fh.write(YAML)
            found = C.in_project(d)
            self.assertEqual([e["label"] for e in found["exports"]], ["cad/drops/testbot.zip"])
            urdf, y, src = C.load_export(d, found["exports"][0])
            self.assertIn("j_stage1", y)
            self.assertIn("elevator", mechs(C.analyze(urdf, y)))

    def test_a_zip_without_a_urdf_says_so(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("x.txt", "nothing")
        with self.assertRaises(C.CadError):
            C.read(data=b.getvalue())


if __name__ == "__main__":
    unittest.main()
