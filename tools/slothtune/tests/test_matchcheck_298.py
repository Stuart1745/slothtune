"""Decision 298 (Stuart 12-10: "we do a check before we go out and after we come back"): the team's A
Check as Match checks - a Pre-flight and a Post-flight list in the A Check's order, live items that tick
from the robot, the parts to inspect and test from the robot's code, a team's own list in slothtune.json,
and each saved check kept on this laptop."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

from slothtune import matchcheck as MC, server, stages

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


MECHS = [{"name": "Shooter pivot", "kind": "PIVOT"}, {"name": "Intake", "kind": "ROLLER"}]


class TheACheck(unittest.TestCase):
    def texts(self, phase, mechs=MECHS):
        return [it["text"] for it in MC.expand(MC.default(phase), mechs, phase)]

    def test_pre_flight_keeps_the_a_checks_order(self):
        t = self.texts("pre")
        order = ["Battery Beak the robot's battery", "Look and touch", "Every mechanism at its home", "Robot turns on",
                 "Driver Station", "Robot enables", "Test drive", "Test Shooter pivot", "Test Intake", "Dry-test vision",
                 "Dry-test auto", "Turn the robot off", "A fresh battery in", "The used battery on the charger"]
        at = [next(i for i, x in enumerate(t) if x.startswith(o)) for o in order]
        self.assertEqual(at, sorted(at))

    def test_post_flight_keeps_the_a_checks_order(self):
        t = self.texts("post")
        order = ["Driver Station on its charger", "Look and touch", "Wipe ALL wheels", "Reset the robot", "Robot turns on",
                 "Robot enables", "Programmers go over the log", "Test drive", "Battery Beak the old battery", "Swap bumpers"]
        at = [next(i for i, x in enumerate(t) if x.startswith(o)) for o in order]
        self.assertEqual(at, sorted(at))

    def test_the_parts_come_from_the_robots_code(self):
        items = MC.expand(MC.default("pre"), MECHS, "pre")
        look = next(it for it in items if it["text"].startswith("Look and touch"))
        self.assertEqual([s["text"] for s in look["sub"]][:3], ["All four swerve modules", "Shooter pivot", "Intake"])
        pivot = next(it for it in items if it["text"] == "Test Shooter pivot")
        self.assertIn("Moves to each setpoint", [s["text"] for s in pivot["sub"]])
        roller = next(it for it in items if it["text"] == "Test Intake")
        self.assertIn("Spins out", [s["text"] for s in roller["sub"]])
        self.assertIn("Test each mechanism", self.texts("pre", []), "no mechanism known: one line for them all")

    def test_every_id_is_unique_and_stays_put(self):
        a = MC.expand(MC.default("post"), MECHS, "post")
        ids = [x["id"] for it in a for x in [it, *it["sub"]]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, [x["id"] for it in MC.expand(MC.default("post"), MECHS, "post") for x in [it, *it["sub"]]])

    def test_live_items_only_name_checks_the_page_knows(self):
        js = read("match.js")
        for p in MC.PHASES:
            for it in MC.expand(MC.default(p), MECHS, p):
                for x in [it, *it["sub"]]:
                    if x.get("live"):
                        self.assertIn(x["live"], MC.LIVE)
                        self.assertIn(f'k === "{x["live"]}"', js, f"match.js reads {x['live']}")


class TheTeamsOwnList(unittest.TestCase):
    def test_text_round_trips(self):
        for p in MC.PHASES:
            items, errs = MC.from_text(MC.as_text(MC.default(p)))
            self.assertEqual(errs, [])
            self.assertEqual(MC.expand(items, MECHS, p), MC.expand(MC.default(p), MECHS, p))

    def test_bad_lines_are_refused_with_their_line(self):
        _, errs = MC.from_text("- orphan\nCheck it [live: nope]\nFine")
        self.assertEqual(len(errs), 2)
        self.assertTrue(errs[0].startswith("Line 1") and errs[1].startswith("Line 2"))

    def test_slothtune_json_wins_when_it_has_a_list(self):
        tune = {"matchChecks": {"pre": [{"text": "Pins out", "sub": ["Left", "Right"]}]}}
        got = MC.lists(tune, MECHS)
        self.assertEqual(got["pre"]["from"], "slothtune.json")
        self.assertEqual([i["text"] for i in got["pre"]["items"]], ["Pins out"])
        self.assertEqual(got["post"]["from"], "default")


class Project:
    name = "Robot"

    def __init__(self, tune):
        self.tune = tune
        self.data = {"slothtune.json": tune}


class TheServer(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = mock.patch.object(MC, "PATH", os.path.join(d, "match_checks.jsonl"))
        p.start()
        self.addCleanup(p.stop)
        for name, val in (("project", Project({"systems": {"Elevator": {}}})), ("link", None), ("target", "robot")):
            q = mock.patch.object(server.S, name, val)
            q.start()
            self.addCleanup(q.stop)
        q = mock.patch.object(server.S, "reload_project", lambda: None, create=True)
        q.start()
        self.addCleanup(q.stop)

    def test_lists_name_slothtune_jsons_mechanisms_when_not_connected(self):
        r = server.api_matchcheck()
        self.assertTrue(r["ok"])
        self.assertEqual(r["mechanisms"], [{"name": "Elevator", "kind": None}])
        self.assertIn("Test Elevator", [i["text"] for i in r["lists"]["pre"]["items"]])
        self.assertEqual(r["text"], r["default_text"])

    def test_a_saved_check_comes_back_newest_first(self):
        server.api_matchcheck_save({"phase": "pre", "match": "Q12", "done": ["pre.a"], "open": ["Dry-test auto"], "total": 2,
                                    "beak_in": "104", "beak_new": "x", "notes": "pulls left",
                                    "pit": {"env": "BLOCKS", "stopped": None,
                                            "results": [{"name": "Steering", "level": "ok", "text": "done"}, "junk"]}})
        r = server.api_matchcheck_save({"phase": "post", "match": "Q12", "done": [], "open": [], "total": 0})
        h = r["history"]
        self.assertEqual([x["phase"] for x in h], ["post", "pre"])
        self.assertEqual((h[1]["beak_in"], h[1]["beak_new"], h[1]["notes"]), (104.0, None, "pulls left"))
        self.assertEqual(h[1]["pit"], {"env": "BLOCKS", "stopped": None, "results": [{"name": "Steering", "level": "ok", "text": "done", "skipped": False}]})
        self.assertNotIn("pit", h[0])
        self.assertFalse(server.api_matchcheck_save({"phase": "during"})["ok"])

    def test_the_editor_refuses_an_empty_list(self):
        r = server.api_matchcheck_parse({"pre": "Battery", "post": ""})
        self.assertFalse(r["ok"])
        self.assertIn("Post-flight: the list is empty.", r["errors"])


class OnThePage(unittest.TestCase):
    def test_it_is_the_bars_checklist(self):
        # Decision 438: it was the field stage's last tool as "Match checks"; it is the bar's Checklist now.
        self.assertNotIn({"tab": "match"}, [t[1] for t in stages.TOOLS["field"]])
        self.assertIn('<button data-tab="match" class="guide-b" data-tip="tab.match">Checklist</button>', stages.nav_html())
        self.assertIn('<h2 data-tip="match.title">Checklist</h2>', read("match.js"))
        self.assertEqual(stages.TOOLS["field"][0][0], "Field map")   # the stage still opens on the map
        self.assertIn('<section id="tab-match"', read("index.html"))
        self.assertIn('<script src="match.js" defer></script>', read("index.html"))
        self.assertIn('"Match"]', read("loadcheck.js"))

    def test_every_control_has_a_card(self):
        import re
        tips = read("tips.js")
        for k in set(re.findall(r'data-tip="(match\.[a-z-]+|tab\.match)"', read("match.js") + read("../stages.py"))):
            self.assertIn(f'"{k}":', tips, k)

    def test_enabled_is_any_mode_but_disabled_or_estop(self):
        # The simulator check (12-10): the robot reports TELEOP, AUTO or TEST when enabled, never "ENABLED".
        js = read("match.js")
        self.assertIn('live.mode !== "DISABLED" && live.mode !== "ESTOP") cur.enabledSeen = true', js)
        self.assertNotIn("/^ENABLED/", js)

    def test_the_pit_test_runs_only_on_blocks(self):
        # Decision 298a (Stuart 12-10: "always on blocks in pits"): refused on the floor; the simulator for practice.
        js = read("match.js")
        self.assertIn('if (env !== "BLOCKS" && env !== "SIM") {', js)
        self.assertIn('openEnvironment("BLOCKS"', js)
        self.assertNotIn('"FIELD"', js[js.index("async function runPit"):js.index("saving, starting over")])
        for t in ('"steer_step"', '"drive_step"', '"system_step"'):
            self.assertIn(t, js)
        # Practice in the simulator never ticks the real item.
        self.assertIn('ok: p.env === "SIM" || byHand ? null : true', js)

    def test_the_pit_test_is_a_live_item_and_is_saved(self):
        items = MC.expand(MC.default("pre"), MECHS, "pre")
        self.assertIn("pit", [i["live"] for i in items])
        self.assertIn("pit", MC.LIVE)
        self.assertIn("pit: cur.pit || null", read("match.js"))

    def test_the_team_list_saves_after_a_preview(self):
        self.assertIn('App.previewAndSave({ kind: "edit", file: "slothtune.json", path: ["matchChecks"], value: p.value }', read("match.js"))


if __name__ == "__main__":
    unittest.main()
