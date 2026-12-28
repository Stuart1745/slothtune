"""Decisions 582-585 and 587: a robot settings file that can't be read never stops the tool, saves are whole or not
at all, a robot project is read again from its own folder, and a setting that is missing is named."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from slothtune import badfile, deploying, keep, matchcheck, runs, server, wiring, yagslcfg

GOOD = '{\n  "drive": {\n    "p": 0.05,\n    "i": 0\n  },\n  "angle": {\n    "p": 0.01,\n    "i": 0\n  }\n}\n'
SWERVE = {"swervedrive.json": {"modules": ["frontleft.json"], "imu": {"type": "canandgyro", "id": 1}},
          "modules/frontleft.json": {"drive": {"type": "sparkflex_vortex", "id": 1}, "angle": {"type": "sparkmax_neo", "id": 2},
                                      "encoder": {"type": "canandmag", "id": 3}, "location": {"front": 10, "left": 10}},
          "modules/physicalproperties.json": {"currentLimit": {"drive": 40, "angle": 20},
                                              "conversionFactors": {"drive": {"gearRatio": 6.75, "diameter": 4}, "angle": {"gearRatio": 12.8}}}}
PIDF = "modules/pidfproperties.json"


def robot(top, name="Testbot"):
    p = os.path.join(top, name)
    for rel, d in SWERVE.items():
        f = os.path.join(p, *badfile.SWERVE, *rel.split("/"))
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=2)
    put(p, PIDF, GOOD)
    return p


def put(p, rel, text):
    with open(os.path.join(p, *badfile.SWERVE, *rel.split("/")), "wb") as fh:
        fh.write(text if isinstance(text, bytes) else text.encode("utf-8"))


class Words(unittest.TestCase):
    """What is wrong, in plain words, at the line a person would look at."""

    def test_each_fault(self):
        for text, why, line in (
                (GOOD.replace('0.05,', '0.05'), "a comma is missing at the end of line 3", 3),
                (GOOD.replace('"i": 0\n  },', '"i": 0,\n  },'), "line 4 ends its list, so the comma after it has to go", 4),
                (GOOD.replace('0.05,', '0.05, // slow'), "line 3 has a comment", 3),
                (GOOD.replace('"i": 0\n  },', '"i" 0\n  },'), "line 4 has a name with no colon", 4),
                (GOOD.replace('"angle"', 'angle'), 'line 6 has a name that isn\'t in "double quotes"', 6),
                (GOOD.replace('"angle"', '"angle'), 'line 6 has a " that is never closed', 6),
                (GOOD[:40], "the end of the file is missing", 4),
                (GOOD + "}\n", "after the file's last closing bracket, from line 11", 11),
                (GOOD.replace("0.05", "fast"), "line 3 has something that isn't a number", 3),
                ("", "it is empty", None), ("\0" * 90, "loses power during a save", None),
                ("[1, 2]", "it isn't a list of settings", 1), ("\ufeff" + GOOD, "a hidden mark", 1),
                (b'{\n "a": "\xff"}', "line 2 has a character", 2)):
            got = badfile.explain(text if isinstance(text, bytes) else text.encode("utf-8"))
            self.assertIsNotNone(got, text[:60])
            self.assertIn(why, got[0])
            self.assertEqual(got[1], line, got)
        self.assertIsNone(badfile.explain(GOOD.encode()))

    def test_mending_changes_no_value(self):
        broken = GOOD.replace("0.05,", "0.05").replace('0.01,\n    "i": 0\n', '0.01,\n    "i": 0,\n')
        new, said = badfile.mend("\ufeff" + broken)
        self.assertEqual(json.loads(new), json.loads(GOOD))
        self.assertEqual(new, GOOD)
        self.assertEqual(len(said), 3)

    def test_what_a_comma_cant_mend_is_left_alone(self):
        for text in (GOOD[:40], GOOD.replace("0.05", "0,05"), GOOD.replace("0.05", "0. 05"), "", "{" * 3000, GOOD.replace('"angle"', '"angle')):
            self.assertIsNone(badfile.mend(text), text[:50])


class Opens(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.p = robot(self.top)
        was = {k: getattr(server.S, k) for k in ("project", "monitor", "bad_file", "_bad_seen")}
        self.addCleanup(lambda: [setattr(server.S, k, v) for k, v in was.items()])
        server.S.project = server.S.bad_file = None
        for a, v in (("ROBOTS", self.top), ("DATA", os.path.join(self.top, "data"))):
            m = mock.patch.object(runs, a, v)
            m.start()
            self.addCleanup(m.stop)

    def test_every_file_of_it_every_way(self):
        for rel in (*SWERVE, PIDF):
            with open(os.path.join(self.p, *badfile.SWERVE, *rel.split("/")), "rb") as fh:
                good = fh.read()
            for bad in (b"", good[:len(good) // 2], b"\0" * len(good)):
                put(self.p, rel, bad)
                with self.assertRaises(badfile.BadFile) as e:
                    yagslcfg.Project(self.p)
                self.assertEqual(e.exception.rel, rel)
                self.assertTrue(server.S.set_project("Testbot"))     # found, not opened, nothing raised
                self.assertIsNone(server.S.project)
            put(self.p, rel, good)
        os.remove(os.path.join(self.p, *badfile.SWERVE, "modules", "frontleft.json"))
        with self.assertRaisesRegex(badfile.BadFile, "it isn't there"):
            yagslcfg.Project(self.p)

    def test_picked_shown_and_mended(self):
        put(self.p, PIDF, GOOD.replace("0.05,", "0.05"))
        r = server.api_set_project({"name": "Testbot"})
        self.assertEqual((r["ok"], r["code"]), (False, "BAD_FILE"))
        b = server.api_badfile()["bad"]
        self.assertEqual((b["file"], b["line"]), (PIDF, 3))
        self.assertIn("won't drive", b["robot_does"])
        self.assertTrue(any(x["here"] and '"p": 0.05' in x["text"] for x in b["near"]))
        f = b["fixes"][0]
        self.assertEqual(f["id"], "mend")
        self.assertIn("a comma is missing", server._say_bad({"ok": False, "error": "Pick a robot project first."})["error"])
        self.assertFalse(server.api_badfile_fix({"id": "mend", "diff": "another"})["ok"])
        r = server.api_badfile_fix({"id": "mend", "diff": f["diff"]})
        self.assertTrue(r["ok"], r)
        self.assertEqual(server.S.project.name, "Testbot")
        self.assertIsNone(server.S.bad_file)
        self.assertEqual(server.S.project.files[PIDF], GOOD)
        with open(r["kept"], encoding="utf-8") as fh:
            self.assertEqual(fh.read(), GOOD.replace("0.05,", "0.05"))

    def test_git_puts_it_back(self):
        def git(*a):
            subprocess.run(["git", "-C", self.top, "-c", "user.name=t", "-c", "user.email=nobody", "-c", "core.autocrlf=false", *a], check=True, capture_output=True)
        try:
            git("init", "-q")
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("no git here")
        git("add", "-A")
        git("commit", "-qm", "x")
        put(self.p, PIDF, b"\0" * 80)
        server.S.set_project("Testbot")
        f = server.api_badfile()["bad"]["fixes"]
        self.assertEqual([x["id"] for x in f], ["git"])
        self.assertTrue(server.api_badfile_fix({"id": "git", "diff": f[0]["diff"]})["ok"])
        self.assertEqual(server.S.project.data[PIDF], json.loads(GOOD))

    def test_broken_while_open_then_mended_in_an_editor(self):
        server.S.set_project("Testbot")
        put(self.p, PIDF, GOOD.replace("0.05,", "0.05"))
        server.S.reload_project()
        self.assertEqual(server.S.project.data[PIDF], json.loads(GOOD))   # it goes on with what it read
        self.assertEqual(server.api_lint({})["code"], "BAD_FILE")         # but calls nothing clean
        with self.assertRaisesRegex(ValueError, "a comma is missing at the end of line 3"):
            server.S.project.apply([(PIDF, ("drive", "p"), 0.07)])
        self.assertIn("can't be read", deploying.wrong(server.S.project)[0]["title"])
        r = server.api_deploy({})                                         # 587: nor does it go on the robot
        self.assertEqual((r["ok"], r["code"]), (False, "BAD_FILE"))
        self.assertIn("line 3. The robot's code reads this file as it starts, and stops there", r["error"])
        self.assertTrue(server.api_deploy_state()["bad"])
        put(self.p, PIDF, GOOD.replace("0.05", "0.0625"))
        server.S.look_again()
        self.assertIsNone(server.S.bad_file)
        self.assertEqual(server.S.project.data[PIDF]["drive"]["p"], 0.0625)
        self.assertFalse(server.api_deploy_state()["bad"])

    def test_a_missing_or_wrong_setting_is_named(self):
        """585: one gear ratio left out broke the configuration check itself, saying only 'gearRatio'."""
        def change(rel, fn):
            f = os.path.join(self.p, *badfile.SWERVE, *rel.split("/"))
            with open(f, encoding="utf-8") as fh:
                good = fh.read()
            d = json.loads(good)
            fn(d)
            put(self.p, rel, json.dumps(d, indent=2))
            server.S.project = None
            r = server.api_set_project({"name": "Testbot"})
            put(self.p, rel, good)
            return r.get("error", "opened")
        phys, mod = "modules/physicalproperties.json", "modules/frontleft.json"
        for rel, fn, say in (
                (phys, lambda d: d["conversionFactors"]["drive"].pop("gearRatio"), "conversionFactors > drive > gearRatio is missing (it goes in the group on line"),
                (phys, lambda d: d["currentLimit"].update(drive="forty"), "currentLimit > drive has to be a number (line 3)"),
                (phys, lambda d: d.update(currentLimit=None), "currentLimit has to be a group of settings"),
                (mod, lambda d: d.pop("location"), "location > front is missing"),
                (mod, lambda d: d["drive"].update(type=7), 'drive > type has to be a "word"'),
                (PIDF, lambda d: d["angle"].update(p=True and "x"), "angle > p has to be a number"),
                ("swervedrive.json", lambda d: d.update(modules="frontleft.json"), "modules has to be the list of the module files"),
                (phys, lambda d: d["currentLimit"].pop("drive"), "opened"), (PIDF, lambda d: d.pop("drive"), "opened"),
                (phys, lambda d: d["currentLimit"].update(drive="40"), "opened")):
            got = change(rel, fn)
            self.assertIn(say, got)
            self.assertNotIn("can't be read", got)
        self.assertTrue(server.api_set_project({"name": "Testbot"})["ok"])

    def test_a_broken_wiring_map_or_design_stops_nothing(self):
        for rel, kind, body in (("wiring.json", "wiring", {"map": {"buses": []}}), ("design/devices.json", "design", {"design": {"motors": []}})):
            f = os.path.join(self.p, *badfile.DEPLOY, *rel.split("/"))
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w", encoding="utf-8") as fh:
                fh.write('{"buses": [{"name": "rio", "cha')
            self.assertTrue(server.api_set_project({"name": "Testbot"})["ok"])       # open all the same
            self.assertTrue(server.api_lint({})["ok"])
            b = server.api_badfile()["bad"]
            self.assertEqual(b["file"], rel)
            self.assertIn("still drives", b["robot_does"])
            self.assertTrue(wiring.load_map(server.S.project)["buses"])               # from the code
            r = server.api_save_apply(dict(body, kind=kind))
            self.assertFalse(r["ok"])
            self.assertIn("can't be read", r["error"])
            with open(f, encoding="utf-8") as fh:
                self.assertIn('"cha', fh.read(), "not written over")
            self.assertEqual([x["id"] for x in b["fixes"]], ["new"])
            r = server.api_badfile_fix({"id": "new", "diff": ""})
            self.assertTrue(r["ok"] and os.path.exists(r["kept"]) and not os.path.exists(f), r)
            self.assertIsNone(server.S.bad_file)

    def test_another_robot_isnt_left_open(self):
        robot(self.top, "Other")
        server.S.set_project("Other")
        put(self.p, PIDF, "")
        self.assertFalse(server.api_set_project({"name": "Testbot"})["ok"])
        self.assertIsNone(server.S.project)
        self.assertTrue(server.api_set_project({"name": "Other"})["ok"])
        self.assertIsNone(server.S.bad_file)

    def test_read_again_from_its_own_folder(self):
        """584: a robot picked in another folder, with the name of one of Sloth Tune's."""
        far = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, far, True)
        p = robot(far)
        server.S.open_project(p)
        server.S.reload_project()
        self.assertEqual(os.path.normcase(server.S.project.path), os.path.normcase(os.path.abspath(p)))


class Saves(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.f = os.path.join(self.top, "a", "x.json")
        self.addCleanup(keep.ASIDE.clear)

    def test_a_save_that_dies_leaves_the_old_file(self):
        keep.write_json(self.f, {"n": 1})
        with mock.patch.object(keep.os, "fsync", side_effect=OSError("the power went")), self.assertRaises(OSError):
            keep.write_json(self.f, {"n": 2})
        with open(self.f, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), {"n": 1})
        self.assertEqual(os.listdir(os.path.dirname(self.f)), ["x.json"])

    def test_a_held_file_is_waited_for_then_written_over(self):
        keep.write_json(self.f, {"n": 1})
        with mock.patch.object(keep, "BUSY_WAIT_S", 0), mock.patch.object(keep.os, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                keep.write_text(self.f, "2")
            keep.write_text(self.f, "3", insist=True)
        with open(self.f, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "3")
        self.assertEqual(os.listdir(os.path.dirname(self.f)), ["x.json"])

    def test_the_battery_history_is_kept_aside(self):
        led = os.path.join(self.top, "batteries.json")
        with mock.patch.object(runs, "LEDGER", led):
            runs.battery_ledger_add("a", "w", "B1", {"r_ohm": 0.02}, "log")
            with open(led, "r+b") as fh:
                fh.truncate(20)
            runs.battery_ledger_add("b", "w", "B2", {"r_ohm": 0.02}, "log")
            self.assertEqual(list(runs.battery_ledger()), ["b"])
        aside = [n for n in os.listdir(self.top) if ".unreadable-" in n]
        self.assertEqual(len(aside), 1)
        self.assertEqual(keep.ASIDE[-1]["file"], aside[0])
        self.assertEqual(keep.ASIDE[-1]["what"], "The battery history")

    def test_a_line_cut_short_costs_only_itself(self):
        f = os.path.join(self.top, "checks.jsonl")
        matchcheck.save("R", {"n": 1}, f)
        with open(f, "ab") as fh:
            fh.write(b'{"t": "2026')
        matchcheck.save("R", {"n": 2}, f)
        self.assertEqual([r["n"] for r in matchcheck.history("R", path=f)], [2, 1])


if __name__ == "__main__":
    unittest.main()
