"""Decision 599: a trouble is "gone" or "new" only by the logs that could have shown it."""
import os
import unittest

from slothtune import postmatch as PM, season as S

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")


def match(i, events=(), on=120.0, lacks=(), **more):
    return dict({"name": f"m{i}.wpilog", "label": f"Qual {i}", "mtime": 1000.0 * i, "enabled_s": on, "events": list(events),
                 "looked": {k: "it" for k in lacks}, "power": [], "battery": None}, **more)


BROWN = {"kind": "brownout", "when": "teleop +5.0 s", "text": "Brownout.", "level": "error", "value": 6.4}


def only(ms, kind="brownout", ds=None):
    return next(x for x in PM.issues(ms, ds) if x["kind"] == kind)


class Trends(unittest.TestCase):
    def test_all_could_reads_as_it_did(self):
        self.assertEqual(PM.trend([1, 0, 0], could=[True] * 3), PM.trend([1, 0, 0]))

    def test_two_pit_logs_do_not_fix_a_brownout(self):
        x = only([match(1), match(2, [BROWN]), match(3, on=0), match(4, on=4.0)])
        self.assertEqual((x["trend"], x["could"]), ("new", [True, True, False, False]))
        self.assertEqual(x["trend_text"], "2 of the 4 matches could show it. Of those, new: only in the last match, not in "
                                          "the 1 before it.")

    def test_two_matches_that_played_do(self):
        self.assertEqual(only([match(1, [BROWN]), match(2), match(3)])["trend"], "gone")

    def test_the_first_log_that_records_it_is_not_new(self):
        x = only([match(1, lacks=["brownout"]), match(2, lacks=["brownout"]), match(3, [BROWN])])
        self.assertEqual((x["trend"], x["could"]), ("once", [False, False, True]))
        self.assertEqual(x["trend_text"], "1 of the 3 matches could show it. Of those, once, in 1 of 1 match.")

    def test_one_seen_while_hardly_enabled_still_counts(self):
        self.assertEqual(only([match(1, [BROWN], on=2.0), match(2, [BROWN])])["trend"], "every")

    def test_a_link_drop_needs_the_driver_stations_log(self):
        d = {"name": "s", "drops": [{"at_s": 5, "length_s": 1.0, "while_enabled": True}]}
        clean = {"name": "s", "drops": []}
        ms = [match(1), match(2), match(3)]
        self.assertEqual(only(ms, "ds_drop", [d, None, None])["trend"], "once")
        self.assertEqual(only(ms, "ds_drop", [d, clean, clean])["trend"], "gone")

    def test_alerts_too(self):
        row = PM.fault_rows([match(1, faults={"can/gone": {"count": 1, "when": ["auto"]}}, faults_logged=True),
                             match(2, on=0), match(3, lacks=["watch"])])[0]
        self.assertEqual((row["trend"], row["could"]), ("once", [True, False, False]))


class Season(unittest.TestCase):
    def test_the_season_counts_the_same_way(self):
        ms = [match(1, [BROWN]), match(2), match(3, [BROWN]), match(4, on=0), match(5, on=0)]
        x = next(r for r in S.troubles(ms, S.groups(ms)) if r["kind"] == "brownout")
        self.assertEqual((x["trend"], x["seen"], x["of"]), ("again", 2, 3))
        self.assertIn("In 2 of 3 matches that could show it", x["trend_text"])
        self.assertEqual(sum(d[1] for d in x["days"]), 3)


class Page(unittest.TestCase):
    def test_a_log_that_could_not_show_it_has_a_dash(self):
        with open(os.path.join(WEB, "logcheck.js"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn("x.could && !x.could[i]", page)
        self.assertIn("couldn't show it", page)


if __name__ == "__main__":
    unittest.main()
