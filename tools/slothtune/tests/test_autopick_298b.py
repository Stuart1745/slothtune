"""Decision 298b (Stuart 12-10: yes): Match checks reads the auto the robot will run - its chooser's
pick, or the one its code always builds - and says when there is none or its file isn't deployed."""
import os
import shutil
import tempfile
import unittest

from slothtune import autopick as A, contract as C, matchcheck as MC

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Project:
    def __init__(self, java, autos=()):
        self.path = tempfile.mkdtemp()
        self.java = {"src/main/java/frc/robot/Robot.java": java}
        folder = os.path.join(self.path, "src", "main", "deploy", "pathplanner", "autos")
        os.makedirs(folder)
        for a in autos:
            open(os.path.join(folder, a + ".auto"), "w").close()


class Topic:
    def __init__(self, name):
        self.name = name

    def getName(self):
        return self.name


class Inst:
    def __init__(self, values):
        self.values = values

    def getTopics(self, prefix):
        return [Topic(k) for k in self.values if k.startswith(prefix)]


class Link:
    """A robot publishing choosers the way WPILib's SendableChooser does."""

    def __init__(self, values):
        self.inst = Inst(values)
        self.values = values

    def get(self, kind, name, default=None):
        return self.values.get(name, [] if kind == "str[]" else "")


def chooser(name, options, active):
    base = f"/SmartDashboard/{name}/"
    return {base + ".type": "String Chooser", base + "options": options, base + "active": active}


class AutoPick(unittest.TestCase):
    def project(self, java, autos=()):
        p = Project(java, autos)
        self.addCleanup(shutil.rmtree, p.path, True)
        return p

    def test_the_code_always_runs_one_auto(self):
        p = self.project('autonomousCommand = AutoBuilder.buildAuto("W auto");', ["W auto"])
        s = A.state(p, None)
        self.assertEqual((s["ok"], s["auto"], s["from"]), (True, "W auto", "code"))

    def test_an_auto_with_no_file_is_red(self):
        p = self.project('cmd = new PathPlannerAuto("Gone auto");', ["W auto"])
        s = A.state(p, None)
        self.assertFalse(s["ok"])
        self.assertIn("no Gone auto.auto", s["text"])

    def test_no_auto_at_all_is_red(self):
        self.assertFalse(A.state(self.project("public void autonomousInit() {}"), None)["ok"])

    def test_a_commented_out_auto_does_not_count(self):
        p = self.project('// autonomousCommand = AutoBuilder.buildAuto("W auto");', ["W auto"])
        self.assertFalse(A.state(p, None)["ok"])

    def test_the_chooser_pick_wins_and_the_battery_picker_is_not_it(self):
        p = self.project('chooser = AutoBuilder.buildAutoChooser(); SmartDashboard.putData("Auto Chooser", chooser);',
                         ["W auto", "Two piece"])
        values = {**chooser("Auto Chooser", ["None", "W auto", "Two piece"], "Two piece"),
                  C.BATTERY_CHOOSER + ".type": "String Chooser", C.BATTERY_OPTIONS: ["1", "2"], C.BATTERY_ACTIVE: "2"}
        s = A.state(p, Link(values))
        self.assertEqual((s["ok"], s["auto"], s["from"]), (True, "Two piece", "chooser"))
        self.assertEqual([c["name"] for c in A.choosers(Link(values))], ["Auto Chooser"])

    def test_a_pathplanner_pick_with_no_file_or_no_pick_is_red(self):
        p = self.project("chooser = AutoBuilder.buildAutoChooser();", ["W auto"])
        self.assertFalse(A.state(p, Link(chooser("Auto Chooser", ["Old auto"], "Old auto")))["ok"])
        self.assertFalse(A.state(p, Link(chooser("Auto Chooser", ["W auto"], "")))["ok"])

    def test_a_hand_made_chooser_names_commands_not_files(self):
        p = self.project("SendableChooser<Command> c = new SendableChooser<>();", ["W auto"])
        s = A.state(p, Link(chooser("Autos", ["Drive out"], "Drive out")))
        self.assertTrue(s["ok"])

    def test_peashooter_runs_w_auto(self):
        from slothtune import yagslcfg
        p = yagslcfg.Project(os.path.join(HERE, "..", "..", "Peashooter"))
        self.assertEqual(A.state(p, None)["auto"], "W auto")

    def test_the_right_auto_item_is_live(self):
        items = MC.expand(MC.default("pre"), [], "pre")
        auto = next(i for i in items if i["text"] == "Dry-test auto")
        self.assertEqual(auto["sub"][0]["live"], "auto")
        self.assertIn("auto", MC.LIVE)


if __name__ == "__main__":
    unittest.main()
