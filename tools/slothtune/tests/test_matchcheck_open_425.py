"""Decision 425: Match checks follow an open item from check to check. A saved check keeps the items
left open by their IDs as well as their words; one left open three checks running, in the same phase,
is named on the page. Checks saved before this (words only) still load and still count."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

from slothtune import matchcheck as MC, server

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
MECHS = [{"name": "Shooter pivot", "kind": "PIVOT"}, {"name": "Lift", "kind": "ELEVATOR"}]
LISTS = MC.lists({}, MECHS)


def leaf(phase, words, under=None):
    """The ID of the item (or the sub-item under ``under``) with these words."""
    for it in LISTS[phase]["items"]:
        for x in (it["sub"] if it["sub"] else [it]):
            if x["text"] == words and (under is None or it["text"] == under):
                return x["id"]
    raise KeyError(words)


WIPE = leaf("post", "Drive wheels")
BUMPERS = leaf("post", "Swap bumpers for the next match")
TAG = leaf("pre", "The camera sees a tag")


def check(phase, match, open_ids=(), **kw):
    """A saved check as the page saves it now: the open items' words and IDs, in step."""
    words = {i: w for i, w, _ in MC._leaves(LISTS[phase]["items"])}
    return {"phase": phase, "match": match, "open": [words.get(i, "An item since removed") for i in open_ids],
            "open_ids": list(open_ids), "total": len(words), **kw}


def newest_first(*records):
    return list(reversed(records))


class LeftOpen(unittest.TestCase):
    def stuck(self, *records, phase="post"):
        return MC.left_open(newest_first(*records), LISTS)[phase]

    def test_open_in_three_checks_running_is_named_with_how_many_and_since_when(self):
        got = self.stuck(check("post", "Q1", [WIPE]), check("post", "Q2", [WIPE, BUMPERS]), check("post", "Q3", [WIPE]))
        self.assertEqual(got, [{"id": WIPE, "text": "Wipe ALL wheels with a rag and isopropyl alcohol: Drive wheels",
                                "checks": 3, "since": "Q1"}])

    def test_two_running_is_not_yet_flagged(self):
        self.assertEqual(self.stuck(check("post", "Q1", [WIPE]), check("post", "Q2", [WIPE])), [])
        self.assertEqual(MC.STUCK, 3)

    def test_done_once_in_the_last_three_breaks_the_run(self):
        self.assertEqual(self.stuck(check("post", "Q1", [WIPE]), check("post", "Q2", [WIPE]), check("post", "Q3", []),
                                    check("post", "Q4", [WIPE]), check("post", "Q5", [WIPE])), [])

    def test_a_longer_run_counts_every_check_in_it(self):
        recs = [check("post", f"Q{k}", [WIPE] if k > 2 else []) for k in range(1, 8)]
        self.assertEqual([(x["checks"], x["since"]) for x in self.stuck(*recs)], [(5, "Q3")])

    def test_the_other_phases_checks_in_between_do_not_break_or_count(self):
        recs = [check("post", "Q1", [WIPE]), check("pre", "Q2", [TAG]), check("post", "Q2", [WIPE]),
                check("pre", "Q3", []), check("post", "Q3", [WIPE]), check("pre", "Q4", [TAG])]
        got = MC.left_open(newest_first(*recs), LISTS)
        self.assertEqual([x["id"] for x in got["post"]], [WIPE])
        self.assertEqual(got["pre"], [], "the tag was seen in Q3's Pre-flight")

    def test_several_come_in_the_lists_order(self):
        got = self.stuck(*[check("post", f"Q{k}", [BUMPERS, WIPE]) for k in range(3)])
        self.assertEqual([x["id"] for x in got], [WIPE, BUMPERS])
        self.assertEqual(got[1]["text"], "Swap bumpers for the next match")

    def test_a_check_saved_in_the_simulator_is_practice(self):
        self.assertEqual(self.stuck(check("post", "Q1", [WIPE]), check("post", "Q2", [WIPE]), check("post", "Q3", [WIPE], sim=True)), [])
        self.assertEqual(len(self.stuck(check("post", "Q1", [WIPE]), check("post", "sim", [], sim=True), check("post", "Q2", [WIPE]),
                                        check("post", "Q3", [WIPE]))), 1, "and does not break a run either")

    def test_an_item_since_taken_off_the_list_keeps_the_words_it_was_saved_with(self):
        old = {"phase": "post", "match": "Q1", "open": ["Tighten the climber hook"], "open_ids": ["post.tighten-the-climber-hook"]}
        got = self.stuck(old, dict(old, match="Q2"), dict(old, match="Q3"))
        self.assertEqual([(x["id"], x["text"]) for x in got], [("post.tighten-the-climber-hook", "Tighten the climber hook")])

    def test_nothing_saved_is_nothing_flagged(self):
        self.assertEqual(MC.left_open([], LISTS), {"pre": [], "post": []})
        self.assertEqual(MC.left_open(None, None), {"pre": [], "post": []})


class OldRecords(unittest.TestCase):
    """Before decision 425 a saved check kept only the open items' words."""

    def old(self, phase, match, words):
        return {"phase": phase, "match": match, "done": [], "open": list(words), "total": 40}

    def test_words_alone_are_matched_to_todays_list(self):
        recs = [self.old("post", f"Q{k}", ["Drive wheels", "Swap bumpers for the next match"]) for k in (1, 2, 3)]
        got = MC.left_open(newest_first(*recs), LISTS)["post"]
        self.assertEqual([(x["id"], x["checks"], x["since"]) for x in got], [(WIPE, 3, "Q1"), (BUMPERS, 3, "Q1")])

    def test_old_and_new_records_make_one_run(self):
        got = MC.left_open(newest_first(self.old("post", "Q1", ["Drive wheels"]), self.old("post", "Q2", ["Drive wheels"]),
                                        check("post", "Q3", [WIPE])), LISTS)["post"]
        self.assertEqual([(x["id"], x["checks"], x["since"]) for x in got], [(WIPE, 3, "Q1")])

    def test_words_that_fit_two_items_count_only_when_both_were_open(self):
        a = leaf("post", "Home position", "Test Shooter pivot")
        b = leaf("post", "Home position", "Test Lift")
        self.assertNotEqual(a, b)
        one = self.old("post", "Q1", ["Home position"])            # one of the two: which one isn't known
        self.assertEqual(MC.open_items(one, LISTS["post"]["items"]), {})
        both = self.old("post", "Q1", ["Home position", "Home position"])
        self.assertEqual(set(MC.open_items(both, LISTS["post"]["items"])), {a, b})

    def test_words_no_longer_on_the_list_are_dropped_not_guessed(self):
        self.assertEqual(MC.open_items(self.old("post", "Q1", ["Tighten the climber hook"]), LISTS["post"]["items"]), {})

    def test_history_still_reads_a_file_of_old_lines(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "match_checks.jsonl")
            for k in (1, 2, 3):
                MC.save("Robot", self.old("post", f"Q{k}", ["Drive wheels"]), path)
            h = MC.history("Robot", path=path)
            self.assertEqual([r["match"] for r in h], ["Q3", "Q2", "Q1"])
            self.assertEqual([x["id"] for x in MC.left_open(h, LISTS)["post"]], [WIPE])


class Project:
    name = "Robot"

    def __init__(self, tune):
        self.tune = tune
        self.data = {"slothtune.json": tune}


class TheServerAndThePage(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = mock.patch.object(MC, "PATH", os.path.join(d, "match_checks.jsonl"))
        p.start()
        self.addCleanup(p.stop)
        tune = {"systems": {"Shooter pivot": {"kind": "PIVOT"}, "Lift": {"kind": "ELEVATOR"}}}
        for name, val in (("project", Project(tune)), ("link", None), ("target", "robot")):
            q = mock.patch.object(server.S, name, val)
            q.start()
            self.addCleanup(q.stop)
        q = mock.patch.object(server.S, "reload_project", lambda: None, create=True)
        q.start()
        self.addCleanup(q.stop)

    def save(self, match, ids):
        items = server.api_matchcheck()["lists"]["post"]["items"]
        words = {i: w for i, w, _ in MC._leaves(items)}
        return server.api_matchcheck_save({"phase": "post", "match": match, "done": [], "total": len(words),
                                           "open": [words[i] for i in ids], "open_ids": list(ids)})

    def test_a_saved_check_keeps_the_open_items_ids_beside_their_words(self):
        r = self.save("Q1", [WIPE, BUMPERS])
        self.assertEqual(r["saved"]["open_ids"], [WIPE, BUMPERS])
        self.assertEqual(r["saved"]["open"], ["Drive wheels", "Swap bumpers for the next match"])
        self.assertEqual(r["history"][0]["open_ids"], [WIPE, BUMPERS])

    def test_the_third_save_running_answers_with_the_item_named(self):
        self.assertEqual(self.save("Q1", [WIPE])["stuck"]["post"], [])
        self.assertEqual(self.save("Q2", [WIPE])["stuck"]["post"], [])
        r = self.save("Q3", [WIPE])
        self.assertEqual([(x["id"], x["checks"], x["since"]) for x in r["stuck"]["post"]], [(WIPE, 3, "Q1")])
        page = server.api_matchcheck()
        self.assertEqual(page["stuck"], r["stuck"])
        self.assertEqual(page["stuck_n"], 3)

    def test_a_save_from_a_page_still_open_from_before_counts_by_its_words(self):
        for k in (1, 2, 3):
            r = server.api_matchcheck_save({"phase": "post", "match": f"Q{k}", "done": [], "open": ["Drive wheels"], "total": 2})
            self.assertTrue(r["ok"])
            self.assertEqual(r["saved"]["open_ids"], [])
        self.assertEqual([x["id"] for x in r["stuck"]["post"]], [WIPE])

    def test_the_page_saves_ids_and_flags_the_items(self):
        with open(os.path.join(WEB, "match.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("open: left.map(x => x.text), open_ids: left.map(x => x.id)", js)
        self.assertIn('id="mc-stuck"', js)
        self.assertIn("paintStuck()", js)
        self.assertIn('data-tip="match.stuck"', js)
        self.assertIn("data.stuck = r.stuck", js, "the flag is fresh right after a save")


if __name__ == "__main__":
    unittest.main()
