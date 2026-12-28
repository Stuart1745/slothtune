"""Decisions 552 and 553: the WPILib 2027 edition of the robot library is made from the 2026 one.

Everywhere, CI included: a 2026 class that has a 2027 version of its own hasn't changed since. Where WPILib 2027 is
installed (its rename list comes with it): every rule still fits, as many times as it says."""
import glob
import importlib.util
import os
import re
import tempfile
import unittest

from slothtune import paths

SCRIPT = os.path.join(paths.TOOL_REPO, "tools", "dev", "port2027.py")
spec = importlib.util.spec_from_file_location("port2027", SCRIPT)
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)
JAVA = os.path.join(P.COMMON, "slothtune", "java", "frc", "lib", "slothtune")


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class TestPort2027(unittest.TestCase):
    def test_the_2027_versions_stand_for_todays_2026_code(self):
        for name, first, new, was in P.BLOCKS:
            text = read(JAVA, name + ".java")
            i, j = P.block(text, first)
            self.assertEqual(P.sha(text[i:j]), was, f"{name}'s 2026 class changed: make the same change in {new}, then update BLOCKS")
            self.assertIn(first, read(P.OWN, "java", new))
        for name, was in P.WHOLE.items():
            self.assertEqual(P.sha(read(JAVA, name + ".java")), was,
                             f"{name} changed: make the same change in common/slothtune-2027/java, then update WHOLE")

    def test_no_file_is_named_that_does_not_exist(self):
        have = {os.path.basename(p)[:-5] for top in ("slothtune/java", "slothtune/test") for p in P.sources(top)}
        self.assertEqual((set(P.RULES) | {b[0] for b in P.BLOCKS} | set(P.WHOLE)) - have, set())

    def test_every_test_of_the_drivetrain_is_answered_on_2027(self):
        # A method added to the 2026 adapter and not to the 2027 one would quietly fall back to "not on this drivetrain".
        def methods(text):
            return set(re.findall(r"@Override\s+public [\w<>\[\].]+ (\w+)\(", text))
        gone = {"headingCorrection", "headingCorrectionDeadband", "clearLeftoverSteerOffsets",  # YAGSL 2027 has neither
                "periodUs", "noSignal"}
        old, new = (methods(t) for t in (read(JAVA, "YagslDrivetrainIO.java"), read(P.OWN, "java", "YagslDrivetrainIO.java")))
        self.assertEqual(old - new - gone, set())

    @unittest.skipUnless(glob.glob(os.path.join(P.WPILIB, "vsCodeExtensions", "vscode-wpilib-*.vsix")), "WPILib 2027 isn't installed")
    def test_every_rule_fits(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertGreater(P.write(d, tests=True), 120)
            out = "\n".join(read(p) for p in glob.glob(os.path.join(d, "src", "main", "**", "*.java"), recursive=True))
        self.assertNotRegex(out, r"import edu\.wpi\.first")
        # A 2027 status frame is never null: "!= null" would call a dead controller alive (12-07's false reboots).
        self.assertNotRegex(out, r"getPeriodicStatus\d\(\) [!=]= null")


if __name__ == "__main__":
    unittest.main()
