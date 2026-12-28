"""Decision 589: slips in the settings files that read without an error are said before they are deployed."""
import copy
import json
import os
import re
import shutil
import tempfile
import unittest

from slothtune import badfile, settingcheck, yagslcfg

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
PODS = ["frontleft", "frontright", "backleft", "backright"]
ROBOTS = [os.path.join(REPO, r) for r in ("Peashooter", "Black team", "Examples")]
ROBOTS += [os.path.join(HERE, "fixtures", "robots", "Peashooter"), os.path.join(HERE, "fixtures", "yagsl2027")]
PIDF = "modules/pidfproperties.json"


def said(tune=None, year=2026, **files):
    data = {"slothtune.json": tune or {}, **files}
    return settingcheck.check(data, PODS, year)


class Slips(unittest.TestCase):
    def one(self, tune, fid, *words):
        got = said(tune)
        self.assertEqual([f["id"] for f in got], [fid], got)
        for w in words:
            self.assertIn(w, got[0]["title"] + " " + got[0]["why"])
        return got[0]

    def test_a_misspelled_name(self):
        f = self.one({"operator": {"drivrPort": 1}}, "setting_name", "drivrPort", "driverPort")
        self.assertEqual(f["fix"]["kind"], "manual")
        self.one({"testLimts": {}}, "setting_name", "testLimits")
        self.assertIn("there too", self.one({"testLimts": {}, "testLimits": {}}, "setting_name")["fix"]["instruction"])
        self.one({"podGains": {"frontlft": {}}}, "setting_name", "frontleft")
        self.one({"motors": {"gaurd": False}}, "setting_name", "guard")
        self.one({"canandgyro": {"spin": 1}}, "setting_name", "yawFramePeriodMs")      # not near any: the names are listed

    def test_a_word_where_a_number_goes_has_its_fix(self):
        f = self.one({"testLimits": {"minStartVoltsField": "11.8"}}, "setting_kind", "\"11.8\"", "has to be a number")
        self.assertEqual((f["fix"]["path"], f["fix"]["value"]), (["testLimits", "minStartVoltsField"], 11.8))
        self.assertIs(self.one({"motors": {"guard": "false"}}, "setting_kind", "true or false")["fix"]["value"], False)
        self.assertIs(self.one({"canHeard": 1}, "setting_kind")["fix"]["value"], True)
        self.assertNotIn("fix", self.one({"testLimits": {"impactMps2": "hard"}}, "setting_kind"))
        self.one({"operator": []}, "setting_kind", "group")
        self.assertEqual(self.one({"steerFeedback": "absolut"}, "setting_kind", "motor or absolute")["fix"]["value"], "absolute")

    def test_a_number_that_cant_be_right(self):
        self.one({"operator": {"driverPort": 6}}, "setting_range", "0 to 5")
        self.one({"chassisDiscretization": {"dtSeconds": 0}}, "setting_range", "divided by it")
        self.one({"cameras": {"front": {"x": 12, "y": 0, "z": 0.5}}}, "setting_range", "inches")
        self.one({"testLimits": {"minStartVoltsField": float("nan")}}, "setting_range")

    def test_a_gain_that_runs_away_is_an_error(self):
        f = self.one({"podGains": {"frontleft": {"steer": {"p": -0.01}}}}, "setting_range", "runs away")
        self.assertEqual((f["level"], f["fix"]["value"]), ("error", 0.01))
        f = said(**{PIDF: {"angle": {"p": -0.01}}})
        self.assertEqual([(x["level"], x["fix"]["file"]) for x in f], [("error", PIDF)])
        self.assertEqual([x["level"] for x in said(**{PIDF: {"angle": {"p": 1.0}}})], ["warn"])
        self.assertEqual(said({}, 2027, **{PIDF: {"angle": {"p": 43.2}}}), [])        # 2027's are volts a rotation

    def test_not_set_notes_and_names_of_ones_own_are_fine(self):
        self.assertEqual(said({"_readme": 3, "robotMassKg": None, "testLimits": None, "somethingOfOurs": {"a": 1},
                               "motors": {"Shooter": "NEO 2.0", "_why": 1}, "systems": {"Arm": {"min": -5, "notes": "x", "gains": {"kG": -1}}}}), [])


class Robots(unittest.TestCase):
    def test_no_false_alarm_on_a_real_robot(self):
        for r in ROBOTS:
            p = yagslcfg.Project(r)
            self.assertEqual(settingcheck.check(p.data, p.module_names(), p.yagsl_year), [], r)

    def test_every_name_the_robot_reads_is_known(self):
        # A setting added to the robot library without a line here would be called a misspelling.
        with open(os.path.join(REPO, "common", "slothtune", "java", "frc", "lib", "slothtune", "SlothTuneConfig.java"), encoding="utf-8") as fh:
            src = fh.read()
        names = set(re.findall(r'\b[a-z]\w*\.get\("(\w+)"\)', src)) | set(re.findall(r'"(\w+FramePeriodMs)"', src))
        names |= set(re.findall(r'(?:within|ranged)\(c, \w+, (?:"\w+", )?"(\w+)"', src))
        self.assertGreater(len(names), 60)
        known = set()

        def walk(s):
            for k, v in (s.get("keys") or {}).items():
                known.add(k)
                walk(v)
            for k in ("each", "pods"):
                if s.get(k):
                    walk(s[k])
        walk(settingcheck.SLOTHTUNE)
        self.assertEqual(sorted(names - known - {"measured"}), [])

    def test_the_whole_check_says_it_and_a_wheel_of_nothing_is_named(self):
        top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, top, True)
        dst = os.path.join(top, "Peashooter")
        shutil.copytree(ROBOTS[3], dst)
        swerve = os.path.join(dst, *badfile.SWERVE)

        def put(rel, change):
            path = os.path.join(swerve, *rel.split("/"))
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
            was = copy.deepcopy(d)
            change(d)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(d, fh)
            return lambda: put(rel, lambda x: (x.clear(), x.update(was)))
        back = put(PIDF, lambda d: d["angle"].update(p=-0.01))
        ids = {f["id"]: f for f in yagslcfg.lint(yagslcfg.Project(dst))}
        self.assertEqual(ids["setting_range"]["level"], "error")
        self.assertNotIn("steer_p_soft", ids, "a gain that runs away isn't a soft one")
        back()
        for loop, k in (("drive", "diameter"), ("drive", "gearRatio"), ("angle", "gearRatio")):
            for v in (0, -1):
                back = put("modules/physicalproperties.json", lambda d: d["conversionFactors"][loop].update({k: v}))
                with self.assertRaisesRegex(badfile.BadFile, "more than 0"):
                    yagslcfg.Project(dst)
                back()


if __name__ == "__main__":
    unittest.main()
