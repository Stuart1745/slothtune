"""Our copies of the team's robots carry changes the team repo doesn't have (Stuart: "only fix it on our
branch"). A sync from the team's code (tools/dev/sync_team.py) must keep every one: each is pinned here
by the code that does it, so a sync that drops one fails the tests instead of failing on the field."""
import json
import os
import re
import unittest

from slothtune.robotrepo import ROBOTS, needs_robots


def java(robot, name):
    with open(os.path.join(ROBOTS, robot, "src", "main", "java", "frc", "robot", name), encoding="utf-8") as fh:
        return re.sub(r"\s+", " ", fh.read())


def deploy(robot, *path):
    with open(os.path.join(ROBOTS, robot, "src", "main", "deploy", *path), encoding="utf-8") as fh:
        return json.load(fh)


@needs_robots
class PeashooterTest(unittest.TestCase):
    def test_both_robots_log_with_advantagekit_and_load_sloth_tune(self):
        for robot in ("Peashooter", "Black team"):
            src = java(robot, "Robot.java")
            self.assertIn("extends LoggedRobot", src, robot)
            self.assertIn(f'AkLogging.start("{robot}")', src, robot)
            self.assertIn("public SwerveDrive getSwerveDrive()", java(robot, "Drive.java"), robot)

    def test_128_verbosity_before_the_drive_is_built(self):
        src = java("Peashooter", "Drive.java")
        self.assertLess(src.index("SwerveDriveTelemetry.verbosity"), src.index("createSwerveDrive("))

    def test_129_red_flips_field_relative(self):
        self.assertIn("double flip = fieldR && isRed() ? -1 : 1;", java("Peashooter", "Drive.java"))

    def test_130_y_and_boot_face_away_on_red(self):
        src = java("Peashooter", "Drive.java")
        self.assertIn("Rotation2d.k180deg", src)
        self.assertIn("public void faceAwayOnRedOnce()", src)
        self.assertIn("drive.faceAwayOnRedOnce();", java("Peashooter", "Robot.java"))

    def test_12_05_cut_down_to_drive_only_with_sloth_tunes_settings(self):
        # The team's c103462: no feeder, intake or shooter; the autos' commands for them are known gone.
        src = java("Peashooter", "Robot.java")
        for gone in ("new Feeder()", "new Intake()", "new Shooter()", "watchMotors"):
            self.assertNotIn(gone, src)
        tune = deploy("Peashooter", "swerve", "slothtune.json")
        self.assertEqual(tune["testLimits"]["blocksSpeedCapMps"], 4.1)
        self.assertIn("Shoot Hub", tune["pathplanner"]["knownUnregistered"])

    def test_332_both_robots_serve_the_drive_teams_elastic_layout(self):
        # Decision 332: the layout in the deploy folder's root (Elastic's Download From Robot), and the
        # web server left to the Sloth Tune library: started twice, it binds port 5800 twice.
        from slothtune import elastic
        for robot in ("Peashooter", "Black team"):
            self.assertIn(robot, elastic.ROBOTS_SERVING)
            self.assertEqual(deploy(robot, "drive-team-layout.json")["tabs"][0]["name"], "Drive team", robot)
            self.assertIn("SlothTune.install(", java(robot, "Robot.java"), robot)
            src_dir = os.path.join(ROBOTS, robot, "src", "main", "java")
            for root, _dirs, files in os.walk(src_dir):
                for f in files:
                    if f.endswith(".java"):
                        with open(os.path.join(root, f), encoding="utf-8") as fh:
                            self.assertNotIn("WebServer.start", fh.read(), f"{robot}/{f}")

    def test_322_the_match_log_names_the_auto(self):
        # Decision 322: Compare autos groups matches by the auto the log names; the name buildAuto runs.
        src = java("Peashooter", "Robot.java")
        self.assertIn('AkLogging.recordAuto("W auto");', src)
        self.assertIn('AutoBuilder.buildAuto("W auto")', src)

    def test_266_flat_out_on_the_floor_reaches_its_top_speed(self):
        # Decisions 266-267: flat out runs up to min(maxSpeedCapMps, the robot's top speed).
        self.assertEqual(deploy("Peashooter", "swerve", "slothtune.json")["testLimits"]["maxSpeedCapMps"], 4.1)

    def test_131_132_the_left_stick_negated_and_the_turn_negated_once(self):
        src = java("Peashooter", "Robot.java")
        for axis in ("getLeftY", "getLeftX"):
            self.assertIn(f"-controller.{axis}()", src, axis)
        # 12-05: the team's c103462 negates the turn in Drive; negated here too it would turn backwards.
        self.assertIn("applyDeadband(controller.getRightX(), 0.1)", src)
        self.assertNotIn("-controller.getRightX()", src)
        self.assertIn("-rotation.getAsDouble()*3", java("Peashooter", "Drive.java"))


@needs_robots
class BlackTeamTest(unittest.TestCase):
    def test_165_right_stick_not_negated_twice(self):
        src = java("Black team", "Robot.java")
        self.assertIn("() -> controller.getRightX()", src)
        self.assertNotIn("-controller.getRightX()", src)

    def test_vision_is_off_and_never_fuses_during_a_test(self):
        self.assertIn("public static final boolean VISION_ENABLED = false;", java("Black team", "Constants.java"))
        self.assertIn("Constants.Vision.VISION_ENABLED && !tune.isTestActive()", java("Black team", "Robot.java"))

    def test_237_drive_tests_on_blocks_run_up_to_its_top_speed(self):
        # Stuart 12-05: "only going up to 3.3 is kinda slow"; Drive.java's MAX_SPEED is 4.1 m/s.
        self.assertEqual(deploy("Black team", "swerve", "slothtune.json")["testLimits"]["blocksSpeedCapMps"], 4.1)
        self.assertIn("private static final double MAX_SPEED = 4.1;", java("Black team", "Drive.java"))

    def test_266_flat_out_on_the_floor_reaches_its_top_speed(self):
        # Decisions 266-267: flat out runs up to min(maxSpeedCapMps, the robot's top speed), 4.1 m/s here.
        self.assertEqual(deploy("Black team", "swerve", "slothtune.json")["testLimits"]["maxSpeedCapMps"], 4.1)

    def test_217_the_camera_is_not_read_while_vision_is_off(self):
        src = java("Black team", os.path.join("Subsystems", "Vision.java"))
        self.assertLess(src.index("if (!Constants.Vision.VISION_ENABLED) return;"), src.index("camera.getAllUnreadResults()"))

    def test_174_the_red_flip_comes_on_with_vision(self):
        src = java("Black team", "Drive.java")
        self.assertIn("private static final boolean FIELD_IS_ABSOLUTE = Constants.Vision.VISION_ENABLED;", src)
        self.assertIn("double flip = fieldR && FIELD_IS_ABSOLUTE && isRed() ? -1 : 1;", src)
        self.assertIn("-flip * MathUtil.applyDeadband(translationY.getAsDouble()", src)
        self.assertIn("-flip * MathUtil.applyDeadband(translationX.getAsDouble()", src)
        self.assertIn("if (FIELD_IS_ABSOLUTE && isRed())", src, "Y faces 180 on red")
        self.assertIn("if (FIELD_IS_ABSOLUTE && !headingSet && isRed())", src, "boot heading on red")
        self.assertIn("drive.faceAwayOnRedOnce();", java("Black team", "Robot.java"))

    def test_190_the_drive_motors_are_spark_flex(self):
        # CAN 1/3/5/7 answer as SPARK Flex, and every boot said "not a SPARK MAX" (12-03); steering
        # stays SPARK MAX. Decision 404: the motors on them measured as Vortexes on 12-05 (554 rpm per
        # volt on blocks; a NEO is 473), and Stuart agreed (12-24).
        for m in ("frontleft", "frontright", "backleft", "backright"):
            mod = deploy("Black team", "swerve", "modules", f"{m}.json")
            self.assertEqual(mod["drive"]["type"], "sparkflex_vortex", m)
            self.assertEqual(mod["angle"]["type"], "sparkmax_neo550", m)
        # 187 (Stuart 12-04): its steering motors are held to 10 A, as its code does; the design said 20.
        design = deploy("Black team", "design", "devices.json")
        steer = [d for d in design["motors"] if d["name"].endswith(" steer")]
        self.assertEqual([d["currentLimit"] for d in steer], [10] * 4)
        self.assertEqual(deploy("Black team", "swerve", "modules", "physicalproperties.json")["currentLimit"]["angle"], 10)

    def test_180_its_on_blocks_lines_are_its_own(self):
        # Measured on the robot 12-03: free wheels gain 0.57 m/s per amp-second and hold speed on 5-16 A.
        lim = deploy("Black team", "swerve", "slothtune.json")["testLimits"]
        self.assertEqual(lim["liftMinMpsPerAmpS"], 0.35)
        self.assertEqual(lim["carryAmps"], 30.0)


@needs_robots
class SourceOnTheRobotTest(unittest.TestCase):
    def test_312_the_jar_carries_the_whole_project_and_its_commit(self):
        # Decision 312: Utilities pulls the robot's code; the jar's backup/ folder (the team's src,
        # vendordeps and build.gradle) also carries what a build needs, and git's commit.
        for robot in ("Peashooter", "Black team"):
            with open(os.path.join(ROBOTS, robot, "build.gradle"), encoding="utf-8") as fh:
                g = re.sub(r"\s+", " ", fh.read())
            self.assertIn("def slothtuneSource = tasks.register('slothtuneSource')", g, robot)
            self.assertIn("'rev-parse', 'HEAD'", g, robot)
            self.assertIn(".replaceAll('//[^/@]*@', '//')", g, robot)
            for line in ("from('settings.gradle') { into 'backup' }", "from('gradle') { into 'backup/gradle' }",
                         "from('../common/slothtune') { into 'backup/common/slothtune' }",
                         "from(slothtuneSource) { into 'backup' }", "from('src') { into 'backup/src' }"):
                self.assertIn(line, g, f"{robot}: {line}")


if __name__ == "__main__":
    unittest.main()
