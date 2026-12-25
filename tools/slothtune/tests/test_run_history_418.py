"""Decisions 416 to 418 and 420: a run's history is found however many other runs were saved since, every
finding has a code that outlives its words, and a problem reads new, every session, back again or gone."""
import ast
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from slothtune import advisor, runs, runtrend as RT

HERE = Path(__file__).resolve().parents[1]
TODAY = "20261220"


def write(folder, stamp, test="steer_step", robot="Robo", env="BLOCKS", findings=(), **more):
    """A small saved run. ``findings``: (code, part, level) of what its report found."""
    name = f"{stamp}_{robot.lower()}_{test}_all.json"
    doc = {"test": test, "saved": stamp, "env": env, "outcome": "DONE", "robot": {"name": robot}, "module": "ALL",
           "channels": {"t": [0, 1]}, "gains": {"Steer/kP": 1.0},
           "report": {"summary": "s", "findings": [
               {"level": lv, "title": f"{c} seen", "why": "w", "code": c, **({"part": p} if p else {})}
               for c, p, lv in findings] or [{"level": "ok", "title": "fine", "why": "w", "code": "steer.ok"}]}}
    doc.update(more)
    with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return name


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="runhist-")
        self.p = mock.patch.object(runs, "RUNS", self.dir)
        self.p.start()
        runs._SUMMARIES.clear()
        runs._INDEX.update(loaded_for=None, dirty=False)

    def tearDown(self):
        self.p.stop()
        runs._SUMMARIES.clear()
        runs._INDEX.update(loaded_for=None, dirty=False)
        shutil.rmtree(self.dir, ignore_errors=True)


class TheWindow(Folder):
    """Decision 416."""

    def test_the_limit_counts_the_runs_that_match(self):
        old = write(self.dir, "20261201-090000", test="drive_ff")
        for i in range(30):
            write(self.dir, f"20261205-10{i:02d}00", test="steer_step")
        self.assertEqual([r["file"] for r in runs.list_runs(10) if r["test"] == "drive_ff"], [],
                         "the plain list is still the newest files of any kind")
        self.assertEqual([r["file"] for r in runs.list_runs(10, test="drive_ff")], [old])
        self.assertEqual(len(runs.list_runs(None, test=("drive_ff", "steer_step"))), 31)

    def test_robot_place_and_real(self):
        a = write(self.dir, "20261201-090000", robot="Robo", env="FIELD")
        write(self.dir, "20261201-090100", robot="Other", env="FIELD")
        write(self.dir, "20261201-090200", robot="Robo", env="SIM")
        write(self.dir, "20261201-090300", robot="Robo", env="FIELD", practice=True)
        write(self.dir, "20261201-090400", robot="Robo", env="BLOCKS")
        self.assertEqual([r["file"] for r in runs.list_runs(5, robot="robo", real=True, env="FIELD")], [a])
        self.assertEqual(len(runs.list_runs(5, robot="ROBO", where=lambda r: r["env"] != "SIM")), 3)

    def test_callers_ask_by_test(self):
        """Nothing that needs one test's history takes the newest files of any kind and filters after."""
        for f in ("advisor.py", "autotune.py", "diagnose.py"):
            self.assertNotRegex((HERE / f).read_text(encoding="utf-8"), r"list_runs\(\d+\)", f)
        src = (HERE / "server.py").read_text(encoding="utf-8")
        self.assertNotRegex(src, r"list_runs\((100|300|400)\)")


class TheCodes(unittest.TestCase):
    """Decision 417."""

    def test_every_finding_names_its_code(self):
        missing, codes = [], []
        for f in ("advisor.py", "systems.py", "bringup.py"):
            for n in ast.walk(ast.parse((HERE / f).read_text(encoding="utf-8"))):
                if not isinstance(n, ast.Call):
                    continue
                fn = n.func
                name = fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else None
                if name != "finding" or len(n.args) < 2:
                    continue
                kw = {k.arg: k.value for k in n.keywords}
                if "code" not in kw:
                    missing.append(f"{f}:{n.lineno}")
                elif isinstance(kw["code"], ast.Constant):
                    codes.append(kw["code"].value)
        self.assertEqual(missing, [], "a finding() call without code=: give it one that never changes")
        self.assertGreater(len(codes), 150)
        for c in codes:
            self.assertRegex(c, r"^[a-z]+(\.[a-z_]+)+$")

    def test_a_code_outlives_its_numbers(self):
        a = advisor.finding("warn", "Overshoots 22%", "w", code="steer.overshoot")
        b = advisor.finding("warn", "Overshoots 9%", "w", code="steer.overshoot")
        self.assertEqual(a["code"], b["code"])
        self.assertEqual(advisor.finding("warn", "t", "w", code="x.y", part={"FL": 1, "BR": 2})["part"], ["FL", "BR"])
        self.assertNotIn("part", advisor.finding("warn", "t", "w", code="x.y"))
        self.assertEqual(advisor.auto_code("FL: kV down 12.5% since 12-03"), advisor.auto_code("FL: kV down 3% since 11-20"))

    def test_a_report_never_leaves_one_without(self):
        rep = advisor.analyze({"test": "steer_step", "channels": {"t": [0.0]}, "outcome": "DONE"})
        self.assertTrue(rep["findings"] and all(f.get("code") for f in rep["findings"]))

    def test_a_summary_keeps_errors_and_warnings_by_part(self):
        rep = {"findings": [advisor.finding("warn", "FL, BR hunt", "w", code="steer.hunts", part=["FL", "BR"]),
                            advisor.finding("info", "note", "w", code="steer.on_blocks"),
                            advisor.finding("error", "FL runs away", "w", code="steer.runaway", part="FL")]}
        self.assertEqual([c[:3] for c in runs.finding_codes(rep)],
                         [["steer.hunts", "FL", "warn"], ["steer.hunts", "BR", "warn"], ["steer.runaway", "FL", "error"]])
        self.assertEqual(runs.finding_codes({"findings": []}), [])
        self.assertIsNone(runs.finding_codes({"findings": [{"level": "warn", "title": "from before codes"}]}))
        self.assertIsNone(runs.finding_codes({}))


def rows_of(*sessions):
    """Run summaries from ``(day, [codes of each run])``: a run's codes are (code, part) pairs."""
    out = []
    for day, runs_ in sessions:
        for i, found in enumerate(runs_):
            out.append({"file": f"{day}-{i}.json", "saved": f"{day}-10{i:02d}00", "module": "ALL",
                        "codes": [[c, p, "warn", f"{c} title"] for c, p in found]})
    return out


RING, HUNT = ("steer.rings", None), ("steer.hunts", "FL")


class TheTrend(unittest.TestCase):
    """Decision 418."""

    def word(self, *sessions, k="steer.rings"):
        h = RT.history(rows_of(*sessions), today=TODAY)
        return (h["items"].get(k) or {}).get("word"), h

    def test_new(self):
        w, h = self.word(("20261201", [[], []]), ("20261205", [[]]), ("20261220", [[RING]]))
        self.assertEqual(w, "new")
        self.assertIn("in none of the 2 sessions before", h["items"]["steer.rings"]["text"])
        self.assertEqual([s["label"] for s in h["sessions"]], ["12-01", "12-05", "today"])

    def test_every_session_is_chronic(self):
        w, h = self.word(("20261201", [[RING]]), ("20261205", [[RING], []]), ("20261220", [[RING]]))
        self.assertEqual(w, "every")
        self.assertIn("in all 3 on record since 12-01", h["items"]["steer.rings"]["text"])

    def test_back_again_and_whether_the_last_session_ended_with_it(self):
        w, h = self.word(("20261201", [[RING]]), ("20261205", [[]]), ("20261210", [[RING], []]), ("20261220", [[RING], [RING]]))
        self.assertEqual(w, "again")
        t = h["items"]["steer.rings"]["text"]
        self.assertIn("in 3 of the last 4 sessions, first on 12-01", t)
        self.assertIn("gone by the end of the session before, and is back", t)
        self.assertIn("in 2 of 2 runs", t)
        _, h = self.word(("20261201", [[]]), ("20261210", [[], [RING]]), ("20261220", [[RING]]))
        self.assertIn("ended with it still there", h["items"]["steer.rings"]["text"])

    def test_gone_is_listed_apart(self):
        _, h = self.word(("20261201", [[RING]]), ("20261205", [[RING]]), ("20261210", [[]]), ("20261220", [[HUNT]]))
        self.assertNotIn("steer.rings", h["items"])
        self.assertEqual([g["code"] for g in h["gone"]], ["steer.rings"])
        self.assertIn("last on 12-05", h["gone"][0]["text"])

    def test_more_often_needs_sessions_long_enough_to_say(self):
        short = (("20261201", [[]]), ("20261205", [[RING], []]), ("20261220", [[RING]]))
        self.assertEqual(self.word(*short)[0], "again", "0, 1 of 2, 1 of 1 is not a trend")
        full = (("20261201", [[RING], [], [], []]), ("20261205", [[RING], [RING], [], []]), ("20261220", [[RING]] * 4))
        w, h = self.word(*full)
        self.assertEqual(w, "worse")
        self.assertIn("25%, 50%, 100%", h["items"]["steer.rings"]["text"])

    def test_one_session_says_nothing(self):
        w, h = self.word(("20261220", [[RING], [RING]]))
        self.assertEqual(w, "once")
        rep = RT.annotate({"findings": [advisor.finding("warn", "Rings", "w", code="steer.rings")]}, h)
        self.assertNotIn("seen", rep["findings"][0])

    def test_each_part_has_its_own_history(self):
        h = RT.history(rows_of(("20261201", [[("steer.hunts", "BR")]]), ("20261220", [[HUNT, ("steer.hunts", "BR")]])), today=TODAY)
        self.assertEqual((h["items"]["steer.hunts|FL"]["word"], h["items"]["steer.hunts|BR"]["word"]), ("new", "every"))
        rep = RT.annotate({"findings": [advisor.finding("warn", "FL, BR hunt", "w", code="steer.hunts", part=["FL", "BR"]),
                                        advisor.finding("warn", "battery", "w", code="battery.sag"),
                                        advisor.finding("info", "note", "w", code="steer.on_blocks")]}, h)
        self.assertEqual(rep["findings"][0]["seen"]["word"], "new", "the more pressing of its parts' histories")
        self.assertNotIn("seen", rep["findings"][1])
        self.assertNotIn("seen", rep["findings"][2])

    def test_a_run_is_not_judged_by_its_future(self):
        rows = rows_of(("20261201", [[]]), ("20261205", [[RING]]), ("20261220", [[RING]]))
        h = RT.history(rows, upto="20261205-235959", today=TODAY)
        self.assertEqual((len(h["sessions"]), h["items"]["steer.rings"]["word"]), (2, "new"))

    def test_older_runs_are_judged_again_a_few_at_a_time(self):
        rows = [{"file": f"{i}.json", "saved": f"202612{i + 1:02d}-100000"} for i in range(5)]
        with mock.patch.object(runs, "set_codes") as keep, mock.patch.object(runs, "flush"):
            self.assertEqual(RT.fill(rows, lambda f: [["steer.rings", None, "warn", "t"]] if f != "1.json" else None, limit=3), 3)
        self.assertEqual([r.get("codes") is not None for r in rows], [True, False, True, False, False])
        self.assertEqual(keep.call_count, 2)


class PodByPod(unittest.TestCase):
    """A test read one pod at a time keeps each pod's own findings, and follows each pod apart."""

    def test_a_whole_robot_run_keeps_what_each_pod_alone_shows(self):
        doc = {"test": "steer_step", "module": "ALL", "robot": {"modules": ["FL", "FR"]},
               "channels": {"t": [0, 1], "m0.sp": [0, 1], "m1.sp": [0, 1]}}

        def judge(d, g=None, **k):
            pods = {c[1] for c in d["channels"] if c.startswith("m")}
            ring = advisor.finding("warn", "Rings", "w", code="steer.rings")
            return {"findings": [ring] if "1" in pods else []}   # the second pod rings; so the whole robot does
        with mock.patch.object(advisor, "analyze", side_effect=judge):
            codes = advisor.run_codes(doc, {})
        self.assertEqual([c[:2] for c in codes], [["steer.rings", None], ["steer.rings", "FR"]])

    def test_a_one_pod_run_is_that_pods(self):
        doc = {"test": "steer_step", "module": "FR", "robot": {"modules": ["FL", "FR"]}, "channels": {"t": [0, 1]}}
        rep = {"findings": [advisor.finding("warn", "Rings", "w", code="steer.rings")]}
        self.assertEqual([c[:2] for c in advisor.run_codes(doc, {}, rep)], [["steer.rings", None], ["steer.rings", "FR"]])

    def test_another_pods_run_says_nothing_of_this_one(self):
        rows = rows_of(("20261201", [[("steer.rings", "FL")]]), ("20261205", [[]]), ("20261220", [[("steer.rings", "FL")]]))
        self.assertEqual(RT.history(rows, today=TODAY)["items"]["steer.rings|FL"]["word"], "again")
        rows[1].update(module="FR", pods=["FL", "FR"])   # the middle session only ran the other pod
        it = RT.history(rows, today=TODAY)["items"]["steer.rings|FL"]
        self.assertEqual((it["word"], it["days"]), ("every", ["20261201", "20261220"]))
        self.assertIn("ended with it still there", it["text"])

    def test_a_pod_nobody_ran_lately_is_not_called_gone(self):
        rows = rows_of(("20261201", [[("steer.rings", "FL")]]), ("20261205", [[]]), ("20261210", [[]]), ("20261220", [[]]))
        self.assertEqual([g["code"] for g in RT.history(rows, today=TODAY)["gone"]], ["steer.rings"])
        for r in rows[1:]:
            r.update(module="FR", pods=["FL", "FR"])
        self.assertEqual(RT.history(rows, today=TODAY)["gone"], [])

    def test_one_pods_view_is_marked_under_its_name(self):
        h = RT.history(rows_of(("20261201", [[("steer.rings", "FR")]]), ("20261220", [[("steer.rings", "FR"), ("steer.rings", None)]])),
                       today=TODAY)
        rep = RT.annotate({"findings": [advisor.finding("warn", "Rings", "w", code="steer.rings")]}, h, pod="FR")
        self.assertEqual(rep["findings"][0]["seen"]["word"], "every")
        rep = RT.annotate({"findings": [advisor.finding("warn", "Rings", "w", code="steer.rings")]}, h, pod="FL")
        self.assertNotIn("seen", rep["findings"][0], "the other pod has no history of it")
        rep = RT.annotate({"findings": [advisor.finding("warn", "Rings", "w", code="steer.rings")]}, h)
        self.assertEqual(rep["findings"][0]["seen"]["word"], "new", "the whole robot's own: not there in the first session's summary")


class WhatChanged(unittest.TestCase):
    """Decision 420."""

    def doc(self, **kw):
        d = {"_file": "a.json", "saved": "20261205-140200", "gains": {"Steer/kP": 0.9, "Drive/kP": 0.1}, "battery": "2025-3",
             "report": {"battery": {"fit": {"v_rest": 12.9, "r_ohm": 0.015}}}, "temps_c": {"steer": [30.0, 34.0], "drive": [28.0]},
             "state": {"boot": 11, "files": {"swervedrive.json": "aa", "modules/pidfproperties.json": "bb"}, "tool": "abc"},
             "args": {"size": 90}}
        d.update(kw)
        return d

    def test_it_lists_what_differs(self):
        bad = self.doc(_file="b.json", saved="20261220-184000", gains={"Steer/kP": 1.4, "Drive/kP": 0.5}, battery="2025-7",
                       report={"battery": {"fit": {"v_rest": 12.3, "r_ohm": 0.024}}}, temps_c={"steer": [58.0]},
                       state={"boot": 12, "files": {"swervedrive.json": "aa", "modules/pidfproperties.json": "cc"}, "tool": "abd"},
                       flags=[{"rule": "dropout", "module": "FL", "text": "Module FL: dropped off the CAN bus."}])
        c = RT.changed(self.doc(), bad, ("Steer/",), today=TODAY)
        text = " ".join(c["items"])
        for want in ("Steer/kP 0.9 → 1.4", "2025-3 then, 2025-7 now", "12.9 V then, 12.3 V now", "15 mΩ then, 24 mΩ now",
                     "34 °C then, 58 °C now", "restarted", "modules/pidfproperties.json", "Sloth Tune was updated",
                     "Module FL: dropped off the CAN bus."):
            self.assertIn(want, text)
        self.assertNotIn("Drive/kP", text, "only the gains that test uses")
        self.assertEqual((c["clean"]["when"], c["bad"]["when"]), ("12-05 at 2:02 PM", "today at 6:40 PM"))
        self.assertEqual(c["unknown"], [])

    def test_nothing_differs_and_what_was_not_recorded(self):
        c = RT.changed(self.doc(), self.doc(), ("Steer/",))
        self.assertEqual(c["items"], [])
        old = self.doc(state=None, temps_c=None, battery=None, report={})
        c = RT.changed(old, self.doc(), ("Steer/",))
        self.assertEqual(c["unknown"], ["the battery", "how warm the motors were", "whether the robot was restarted",
                                        "the configuration files"])

    def test_the_last_clean_run_and_the_first_bad_one(self):
        rows = rows_of(("20261201", [[RING], []]), ("20261205", [[], [RING], [RING]]), ("20261220", [[RING]]))
        a, b = RT.clean_then_bad(rows, "steer.rings")
        self.assertEqual((a["file"], b["file"]), ("20261205-0.json", "20261205-1.json"), "the start of the streak it is in")
        self.assertIsNone(RT.clean_then_bad(rows_of(("20261201", [[RING]]), ("20261220", [[RING]])), "steer.rings"))
        # A run of another pod alone never tested this part: it isn't the clean run.
        rows = rows_of(("20261201", [[]]), ("20261205", [[]]), ("20261220", [[HUNT]]))
        rows[1]["module"] = "BR"
        self.assertEqual(RT.clean_then_bad(rows, "steer.hunts", "FL")[0]["file"], "20261201-0.json")


class InTheServer(Folder):
    def test_opening_a_run_marks_its_problems_and_keeps_older_runs_codes(self):
        from slothtune import server
        write(self.dir, "20261201-100000", findings=[])
        write(self.dir, "20261205-100000", findings=[("steer.rings", None, "warn")], gains={"Steer/kP": 2.0})
        last = write(self.dir, "20261220-100000", findings=[("steer.rings", None, "warn")], gains={"Steer/kP": 2.0})
        doc = runs.load(last)
        with mock.patch.object(server.advisor, "analyze", side_effect=lambda d, g=None, **k: d["report"]):
            server._run_history(doc, last)
        f = doc["report"]["findings"][0]
        self.assertEqual(f["seen"]["word"], "again")
        self.assertEqual((f["seen"]["changed"]["clean"]["when"][:5], f["seen"]["changed"]["bad"]["when"][:5]), ("12-01", "12-05"),
                         "the last run without it, and the first run of the streak it is in")
        self.assertIn("Steer/kP 1 → 2", " ".join(f["seen"]["changed"]["items"]))
        self.assertEqual([s["runs"] for s in doc["report"]["history"]["sessions"]], [1, 1, 1])
        with open(os.path.join(self.dir, last), encoding="utf-8") as fh:
            self.assertNotIn('"seen":', fh.read(), "a run's file is never rewritten with its history")

    def test_a_practice_run_has_no_history(self):
        from slothtune import server
        doc = {"test": "steer_step", "practice": True, "report": {"findings": []}}
        server._run_history(doc, "x.json")
        self.assertNotIn("history", doc["report"])


if __name__ == "__main__":
    unittest.main()
