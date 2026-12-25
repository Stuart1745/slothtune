"""Decisions 428 and 429: the robot's CAN listener, read on the laptop. Devices that go quiet together
and are every device to the far end name the cable before the first; one alone names its own plugs;
anything else names no cable. A count that went up between two looks is a blink; a device seen for the
first time is not."""

import os
import unittest

from slothtune import canheard as CH

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

CHAIN = ["roboRIO", "FL drive", "FL steer", "gyro", "FR drive", "FR steer", "Shooter", "PDH"]
IDS = {1: "FL drive", 2: "FL steer", 3: "FR drive", 4: "FR steer", 9: "Shooter"}
TOLD = set(IDS.values()) | {"PDH"}


def wmap(confirmed=True):
    return {"buses": [{"name": "roboRIO CAN", "chain": list(CHAIN), "orderConfirmed": confirmed}]}


def st(since=None, quiet=None, extra=()):
    """Every SPARK and the PDH heard a moment ago unless ``since`` ({name: seconds or None}) says
    otherwise; ``quiet``: {name: (spells, longest)}; ``extra``: CAN IDs the code doesn't have."""
    by = {v: k for k, v in IDS.items()}
    by["PDH"] = CH.PDH_KEY + 1
    heard, counts = [], []
    for name, dev in by.items():
        s = (since or {}).get(name, 0.004)
        heard += [dev, -1 if s is None else s]
        if name in (quiet or {}):
            counts += [dev, quiet[name][0], quiet[name][1]]
    for dev in extra:
        heard += [dev, 0.003]
    return CH.state(heard, counts, IDS)


class TheListIsRead(unittest.TestCase):
    def test_pairs_and_triples_become_one_row_a_device(self):
        got = CH.state([1, 0.004, 9, -1, 801, 0.25], [1, 3, 0.082], {"1": "FL drive", 9: "Shooter"})
        self.assertTrue(got["on"])
        self.assertEqual(got["devices"], [
            {"device": 1, "can_id": 1, "name": "FL drive", "pdh": False, "since": 0.004, "count": 3, "longest": 0.082},
            {"device": 9, "can_id": 9, "name": "Shooter", "pdh": False, "since": None, "count": 0, "longest": 0.0},
            {"device": 801, "can_id": 1, "name": "PDH", "pdh": True, "since": 0.25, "count": 0, "longest": 0.0}])

    def test_no_entries_is_the_listener_switched_off(self):
        self.assertEqual(CH.state([], [], IDS), {"on": False, "devices": []})
        self.assertEqual(CH.state(None), {"on": False, "devices": []})
        self.assertEqual(CH.findings(CH.state(None), wmap()), [])
        self.assertEqual(CH.findings(None, wmap()), [])

    def test_a_spark_the_code_does_not_have_has_no_name(self):
        self.assertIsNone(CH.state([14, 0.003], [], IDS)["devices"][0]["name"])


class WhereItPoints(unittest.TestCase):
    def test_a_run_to_the_far_end_is_the_cable_before_its_first(self):
        p = CH.place({"FR steer", "Shooter", "PDH"}, CHAIN, TOLD)
        self.assertEqual(p, {"kind": "run", "names": ["FR steer", "Shooter", "PDH"], "segment": ["FR drive", "FR steer"]})

    def test_the_cable_is_the_one_into_the_first_even_past_a_device_that_does_not_report(self):
        # The gyro sits between FL steer and FR drive and the listener doesn't hear it: the break is
        # on the gyro's far side as far as anything can tell.
        p = CH.place({"FR drive", "FR steer", "Shooter", "PDH"}, CHAIN, TOLD)
        self.assertEqual(p["segment"], ["gyro", "FR drive"])

    def test_the_pdh_alone_is_the_last_stretch(self):
        self.assertEqual(CH.place({"PDH"}, CHAIN, TOLD), {"kind": "run", "names": ["PDH"], "segment": ["Shooter", "PDH"]})

    def test_everything_at_once_is_the_first_cable(self):
        p = CH.place(TOLD, CHAIN, TOLD)
        self.assertEqual((p["kind"], p["segment"]), ("run", ["roboRIO", "FL drive"]))

    def test_one_in_the_middle_is_its_own_plugs(self):
        p = CH.place({"FL steer"}, CHAIN, TOLD)
        self.assertEqual((p["kind"], p["segment"]), ("one", None))
        self.assertEqual(CH.look(p), "FL steer's own two CAN plugs.")

    def test_a_run_of_controllers_needs_no_blink_from_the_pdh(self):
        # The PDH sends less often than a SPARK, so a short gap may not show on it.
        p = CH.place({"FR steer", "Shooter"}, CHAIN, TOLD)
        self.assertEqual((p["kind"], p["names"], p["segment"]), ("run", ["FR steer", "Shooter"], ["FR drive", "FR steer"]))

    def test_the_last_controller_alone_with_the_pdh_still_heard_is_its_own_plugs(self):
        self.assertEqual(CH.place({"Shooter"}, CHAIN, TOLD)["kind"], "one")
        no_pdh = TOLD - {"PDH"}
        self.assertEqual(CH.place({"Shooter"}, CHAIN, no_pdh)["segment"], ["FR steer", "Shooter"],
                         "with nothing heard past it, the cable into it is as likely")

    def test_the_pdh_and_one_in_the_middle_is_no_single_cable(self):
        self.assertEqual(CH.place({"FL steer", "PDH"}, CHAIN, TOLD)["kind"], "scattered")

    def test_a_gap_in_the_run_is_no_single_cable(self):
        p = CH.place({"FL steer", "Shooter"}, CHAIN, TOLD)
        self.assertEqual((p["kind"], p["segment"]), ("scattered", None))
        self.assertIn("No single cable", CH.look(p))

    def test_nothing_on_this_chain_is_nothing(self):
        self.assertIsNone(CH.place({"Climber"}, CHAIN, TOLD))
        self.assertIsNone(CH.place(set(), CHAIN, TOLD))

    def test_an_unconfirmed_chain_is_called_a_guess(self):
        p = CH.place({"Shooter", "PDH"}, CHAIN, TOLD)
        self.assertNotIn("guess", CH.look(p))
        self.assertIn("a guess until the chain order in the map is confirmed", CH.look(p, confirmed=False))


class TheWiringTab(unittest.TestCase):
    def test_a_quiet_robot_finds_nothing(self):
        self.assertEqual(CH.findings(st(), wmap()), [])

    def test_quiet_right_now_is_told_before_the_controller_is_called_gone(self):
        F = CH.findings(st(since={"Shooter": 0.22, "PDH": None}), wmap())
        self.assertEqual(len(F), 1)
        f = F[0]
        self.assertEqual(f["level"], "error")
        self.assertEqual(f["title"], "CAN: Shooter and PDH quiet on the CAN bus right now, so look between FR steer and Shooter")
        self.assertIn("Shooter last heard 220 ms ago; PDH never heard", f["why"])
        self.assertEqual(f["where"], {"devices": ["Shooter", "PDH"], "bus_name": "roboRIO CAN", "segment": ["FR steer", "Shooter"]})
        self.assertEqual(f["look"], "The CAN cable between FR steer and Shooter, or the plugs at either end of it.")

    def test_what_the_robot_already_calls_gone_is_not_said_twice(self):
        self.assertEqual(CH.findings(st(since={"Shooter": 3.0}), wmap(), silent=["Shooter"]), [])

    def test_a_frame_a_little_late_is_not_quiet(self):
        self.assertEqual(CH.findings(st(since={"Shooter": 0.09}), wmap()), [])

    def test_went_quiet_for_a_moment_names_the_cable_and_the_counts(self):
        F = CH.findings(st(quiet={"FR steer": (3, 0.082), "Shooter": (3, 0.082), "PDH": (2, 0.06)}), wmap())
        self.assertEqual(len(F), 1)
        f = F[0]
        self.assertEqual((f["level"], f["where"]["segment"]), ("warn", ["FR drive", "FR steer"]))
        self.assertIn("FR steer, Shooter and PDH went quiet for a moment, so look between FR drive and FR steer", f["title"])
        self.assertIn("FR steer 3 times (longest 82 ms)", f["why"])
        self.assertIn("every device from FR steer to the far end", f["why"])

    def test_an_unconfirmed_chain_marks_the_cable_as_a_guess(self):
        f = CH.findings(st(quiet={"Shooter": (1, 0.05), "PDH": (1, 0.05)}), wmap(confirmed=False))[0]
        self.assertNotIn("so look between", f["title"])
        self.assertTrue(f["where"]["guess"])
        self.assertIn("a guess until", f["look"])

    def test_scattered_blinks_get_no_cable(self):
        f = CH.findings(st(quiet={"FL drive": (1, 0.05), "Shooter": (2, 0.05)}), wmap())[0]
        self.assertNotIn("segment", f["where"])
        self.assertIn("No single cable", f["look"])

    def test_a_controller_the_code_does_not_have_is_named_by_its_id(self):
        F = CH.findings(st(extra=(14, 0)), wmap())
        self.assertEqual(len(F), 1)
        self.assertEqual(F[0]["title"], "A REV motor controller the code doesn't have is on the CAN bus: CAN ID 0 and 14")
        self.assertIn("a new one is ID 0", F[0]["why"])

    def test_a_device_off_the_map_is_listed_without_a_place(self):
        got = CH.state([1, 0.004, 22, 0.004], [22, 2, 0.07], {**IDS, 22: "Climber"})
        F = CH.findings(got, wmap())
        self.assertEqual((F[0]["title"], F[0]["where"]), ("Climber went quiet for a moment", {"devices": ["Climber"]}))


class TheWiggleTest(unittest.TestCase):
    def test_a_count_that_went_up_is_a_blink_with_its_cable(self):
        before = CH.counts(st())
        self.assertEqual(before["Shooter"], 0)
        got = CH.blinks(before, st(quiet={"Shooter": (1, 0.06), "PDH": (1, 0.04)}), wmap())
        self.assertEqual(len(got), 1)
        b = got[0]
        self.assertEqual((b["kind"], b["names"], b["segment"], b["longest"], b["guess"]),
                         ("run", ["Shooter", "PDH"], ["FR steer", "Shooter"], 0.06, False))
        self.assertEqual(b["text"], "Shooter and PDH went quiet for a moment. The CAN cable between FR steer and Shooter, "
                                    "or the plugs at either end of it.")

    def test_the_same_place_says_the_same_words_each_time(self):
        a = CH.blinks({"Shooter": 0, "PDH": 0}, st(quiet={"Shooter": (1, 0.06), "PDH": (1, 0.04)}), wmap())[0]["text"]
        b = CH.blinks({"Shooter": 1, "PDH": 1}, st(quiet={"Shooter": (2, 0.11), "PDH": (2, 0.09)}), wmap())[0]["text"]
        self.assertEqual(a, b)

    def test_only_what_rose_since_the_last_look_counts(self):
        seen = st(quiet={"FL steer": (4, 0.05), "Shooter": (1, 0.06)})
        got = CH.blinks({"FL steer": 4, "Shooter": 0}, seen, wmap())
        self.assertEqual([b["names"] for b in got], [["Shooter"]])
        self.assertEqual(CH.blinks(CH.counts(seen), seen, wmap()), [])

    def test_the_first_look_and_a_new_device_are_not_blinks(self):
        seen = st(quiet={"Shooter": (2, 0.06)})
        self.assertEqual(CH.blinks(None, seen, wmap()), [])
        self.assertEqual(CH.blinks({"FL drive": 0}, seen, wmap()), [])

    def test_the_listener_going_off_is_not_a_blink(self):
        self.assertEqual(CH.blinks({"Shooter": 0}, CH.state([]), wmap()), [])

    def test_an_unconfirmed_chain_is_marked(self):
        b = CH.blinks({"Shooter": 0, "PDH": 0}, st(quiet={"Shooter": (1, 0.06), "PDH": (1, 0.04)}), wmap(False))[0]
        self.assertTrue(b["guess"])
        self.assertIn("a guess until", b["text"])


class TheServerAndThePage(unittest.TestCase):
    def ask(self, query, snap=None):
        import json
        from unittest import mock

        from slothtune import server

        kinds = {n: {"kind": "sensor" if n == "gyro" else "controller"} for n in CHAIN}
        with mock.patch.object(server.S, "project", mock.Mock(), create=True), \
                mock.patch.object(server.wiring, "devices_by_name", lambda project, m: kinds), \
                mock.patch.object(server.S, "wiring_map", wmap, create=True), \
                mock.patch.object(server, "_wiring_snapshot", lambda: snap or {}):
            if isinstance(query.get("prev"), dict):
                query = dict(query, prev=json.dumps(query["prev"]))
            return server.api_wiring_heard(query)

    def test_the_route_exists_and_the_topics_are_the_robots(self):
        from slothtune import contract as C, server

        self.assertIs(server.GET["/api/wiring/heard"], server.api_wiring_heard)
        self.assertEqual((C.CAN_HEARD, C.CAN_QUIET), ("/SlothTune/Can/Heard", "/SlothTune/Can/Quiet"))

    def test_a_robot_without_the_listener_says_it_is_off(self):
        r = self.ask({}, {"motors": [], "can": [0.3, 0, 0, 0, 0, 0], "heard": CH.state([])})
        self.assertEqual((r["ok"], r["on"], r["blinks"], r["counts"]), (True, False, [], {}))

    def test_a_robot_with_it_names_what_blinked_since_the_last_look(self):
        seen = st(quiet={"Shooter": (1, 0.06), "PDH": (1, 0.05)})
        first = self.ask({}, {"motors": [], "heard": seen})
        self.assertEqual((first["on"], first["blinks"]), (True, []), "the first look has nothing to compare with")
        again = self.ask({"prev": dict(first["counts"], Shooter=0, PDH=0)}, {"motors": [], "heard": seen})
        self.assertEqual([b["segment"] for b in again["blinks"]], [["FR steer", "Shooter"]])
        self.assertEqual(self.ask({"prev": "not json"}, {"motors": [], "heard": seen})["blinks"], [])

    def test_practice_has_one_loose_plug_and_never_lists_the_gyro(self):
        r = self.ask({"practice": "1", "reset": "1"})
        self.assertTrue(r["on"] and r["practice"] and r["connected"])
        self.assertNotIn("gyro", r["counts"])
        self.assertIn("PDH", r["counts"])
        prev, places = r["counts"], set()
        for _ in range(60):
            r = self.ask({"practice": "1", "prev": prev})
            places.update(tuple(b["segment"]) for b in r["blinks"])
            prev = r["counts"]
        self.assertEqual(len(places), 1, "the same cable every time")
        self.assertTrue(r["snapshot"]["motors"])

    def test_the_page_walks_the_cable_and_asks_the_server(self):
        with open(os.path.join(WEB, "wiring.js"), encoding="utf-8") as fh:
            js = fh.read()
        for words in ('kind: "sweep"', "/api/wiring/heard?prev=", 'id="ww-fast"', 'data-tip="wiring.wiggle-fast"'):
            self.assertIn(words, js)


class TheMatchLog(unittest.TestCase):
    BY = {v: k for k, v in IDS.items()}

    def series(self, *samples):
        """``samples``: (t, {name: (count, longest)}); every device is listed in every sample."""
        from slothtune import logsummary as L

        s = L.Series()
        rows = []
        for t, counts in samples:
            v = []
            for name, dev in list(self.BY.items()) + [("PDH", CH.PDH_KEY + 1)]:
                n, longest = counts.get(name, (0, 0.0))
                v += [dev, n, longest]
            rows.append((t, v))
        s[CH.LOG_KEY] = rows
        return s

    def log(self, *samples, jolts=(), name="m.wpilog"):
        return {"name": name, "quiet": CH.read_log(self.series(*samples), jolts, [(0.0, 200.0, "teleop")])}

    def lmap(self, confirmed=True):
        return dict(wmap(confirmed), canIds=dict(IDS))

    def test_the_key_is_one_the_summary_reads(self):
        from slothtune import logsummary as L

        self.assertTrue(any(CH.LOG_KEY.startswith(p) for p in L.PREFIXES))

    def test_a_log_without_the_listener_has_none_and_finds_nothing(self):
        from slothtune import logsummary as L

        self.assertIsNone(CH.read_log(L.Series()))
        self.assertEqual(CH.judge([{"name": "old.wpilog", "quiet": None}, {"name": "older.wpilog"}], self.lmap()), [])

    def test_each_rise_is_one_spell_with_who_and_when(self):
        got = CH.read_log(self.series((1.0, {}), (31.8, {"Shooter": (1, 0.06), "PDH": (1, 0.04)}),
                                      (40.0, {"Shooter": (1, 0.06), "PDH": (1, 0.04)}),
                                      (52.5, {"Shooter": (2, 0.08), "PDH": (1, 0.04)})), jolts=[52.0], ph=[(0.0, 200.0, "teleop")])
        self.assertEqual(len(got["told"]), 6)
        self.assertEqual([(x["t"], x["devices"], x["longest"], x["hit"], x["when"]) for x in got["spells"]],
                         [(31.8, [9, CH.PDH_KEY + 1], 0.06, False, "teleop +31.8 s"), (52.5, [9], 0.08, True, "teleop +52.5 s")])

    def test_a_quiet_match_finds_nothing(self):
        self.assertEqual(CH.judge([self.log((1.0, {}))], self.lmap()), [])

    def test_a_run_names_the_cable_and_counts_the_logs_and_the_hits(self):
        one = self.log((1.0, {}), (31.8, {"FR steer": (1, 0.06), "Shooter": (1, 0.06)}),
                       (52.5, {"FR steer": (2, 0.09), "Shooter": (2, 0.09)}), jolts=[52.0], name="q11.wpilog")
        two = self.log((1.0, {}), (12.0, {"FR steer": (1, 0.05), "Shooter": (1, 0.05)}), name="q14.wpilog")
        F = CH.judge([one, two, {"name": "old.wpilog", "quiet": None}], self.lmap())
        self.assertEqual(len(F), 1)
        f = F[0]
        self.assertEqual((f["fid"], f["level"], f["logs"], f["where"]), ("quiet", "bad", 2, "CAN cable: FR drive to FR steer"))
        self.assertEqual(f["title"], "The CAN bus goes quiet for a moment past FR drive: 3 times")
        self.assertIn("FR steer and Shooter went quiet together 3 times in 2 of the 2 logs", f["seen"])
        self.assertIn("for up to 90 ms, 1 of them within a second after a hit", f["seen"])
        self.assertIn("teleop +31.8 s in q11.wpilog", f["seen"])
        self.assertIn("between FR drive and FR steer", f["cause"])

    def test_once_or_an_unconfirmed_chain_is_a_warning(self):
        once = self.log((1.0, {}), (31.8, {"Shooter": (1, 0.06), "PDH": (1, 0.05)}))
        self.assertEqual(CH.judge([once], self.lmap())[0]["level"], "warn")
        thrice = self.log((1.0, {}), *[(10.0 * i, {"Shooter": (i, 0.06), "PDH": (i, 0.05)}) for i in (1, 2, 3)])
        self.assertEqual(CH.judge([thrice], self.lmap())[0]["level"], "bad")
        f = CH.judge([thrice], self.lmap(confirmed=False))[0]
        self.assertEqual(f["level"], "warn")
        self.assertIn("a guess until", f["cause"])

    def test_one_in_the_middle_and_scattered_are_told_apart(self):
        F = CH.judge([self.log((1.0, {}), (5.0, {"FL steer": (1, 0.05)}), (9.0, {"FL steer": (1, 0.05), "FL drive": (1, 0.05), "Shooter": (1, 0.05)}))],
                     self.lmap())
        self.assertEqual([f["title"] for f in F], ["FL steer goes quiet on the CAN bus for a moment: once",
                                                   "Several devices go quiet on the CAN bus for a moment, not in one run: once"])
        self.assertEqual(F[1]["level"], "warn")

    def test_a_controller_the_code_does_not_have_is_named_by_its_id(self):
        from slothtune import logsummary as L

        s = L.Series()
        s[CH.LOG_KEY] = [(1.0, [14, 0, 0.0]), (8.0, [14, 1, 0.07])]
        F = CH.judge([{"name": "m.wpilog", "quiet": CH.read_log(s)}], self.lmap())
        self.assertEqual(F[0]["title"], "CAN ID 14 goes quiet on the CAN bus for a moment: once")

    def test_build_quality_keeps_it_and_every_lesson_it_names_exists(self):
        from slothtune import buildquality as BQ
        from slothtune.tests.test_framegaps_427 import links_exist

        g = BQ.read_log(self.series((1.0, {}), (31.8, {"Shooter": (1, 0.06), "PDH": (1, 0.05)})), "m.wpilog")
        self.assertEqual(len(g["quiet"]["spells"]), 1)
        F = [f for f in BQ.judge_logs([g], self.lmap()) if f["id"] == "quiet"]
        links_exist(self, F)


if __name__ == "__main__":
    unittest.main()
