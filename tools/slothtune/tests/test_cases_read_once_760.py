"""Decision 760: the saved cases are parsed again only when the file has changed.

One press on a walk looks its case up four to six times, and each look parsed the whole file of saved cases.
Nobody notices with a week of cases; with a season's it is a pause after every answer. The file is parsed
again only when its size or its time has changed. What a look returns is what it returned before."""

import os
import tempfile
import unittest
from unittest import mock

from slothtune import caselog, flaglog

DAY = 86400.0


class ReadOnce(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "cases.jsonl")
        self.now = 1_800_000_000.0
        self.c, _ = caselog.open_case("Robot A", "no_comms", "No comms", path=self.path, now=self.now)
        caselog.add(self.c["id"], "answer", self.path, self.now + 5, check=0, a="yes", short="Robot answers")
        self.reads = 0
        real = flaglog.read

        def counted(*a, **k):
            self.reads += 1
            return real(*a, **k)

        patch = mock.patch.object(flaglog, "read", counted)
        patch.start()
        self.addCleanup(patch.stop)
        caselog._READ.clear()

    def looks(self, at=None):
        at = at or self.now + 10
        return (caselog.case(self.c["id"], self.path, at), caselog.cases(path=self.path, now=at),
                caselog.open_case("Robot A", "no_comms", None, path=self.path, now=at, create=False))

    def test_many_looks_parse_the_file_once(self):
        for _ in range(5):
            one, every, (found, resumed) = self.looks()
            self.assertEqual(one["answers"][0]["a"], "yes")
            self.assertEqual([c["id"] for c in every], [self.c["id"]])
            self.assertTrue(resumed)
            self.assertEqual(found["id"], self.c["id"])
        self.assertEqual(self.reads, 1)

    def test_an_entry_added_is_seen_at_the_next_look(self):
        self.looks()
        caselog.add(self.c["id"], "note", self.path, self.now + 20, text="swapped the cable")
        one = caselog.case(self.c["id"], self.path, self.now + 30)
        self.assertEqual([e["kind"] for e in one["entries"]], ["open", "answer", "note"])
        self.looks(self.now + 30)
        self.assertEqual(self.reads, 2)

    def test_a_look_can_change_what_it_was_given(self):
        one = caselog.case(self.c["id"], self.path, self.now + 10)
        one["entries"][0]["kind"] = "changed"
        one["entries"].clear()
        one["answers"].clear()
        again = caselog.case(self.c["id"], self.path, self.now + 10)
        self.assertEqual([e["kind"] for e in again["entries"]], ["open", "answer"])
        self.assertEqual(again["answers"][0]["a"], "yes")
        rows = caselog._rows(self.path, self.now + 10)
        rows.clear()
        self.assertEqual(len(caselog._rows(self.path, self.now + 10)), 2)

    def test_the_age_limit_is_applied_at_each_look(self):
        late = self.now + (caselog.KEEP_DAYS + 1) * DAY
        self.assertIsNone(caselog.case(self.c["id"], self.path, late))                 # aged out, looked at a year on
        self.assertIsNotNone(caselog.case(self.c["id"], self.path, self.now + 10))     # and still there, looked at today
        self.assertEqual(self.reads, 1)

    def test_a_file_that_is_gone_reads_as_empty(self):
        self.looks()
        os.remove(self.path)
        self.assertEqual(caselog.cases(path=self.path, now=self.now + 10), [])
        self.assertNotIn(self.path, caselog._READ)

    def test_a_file_written_over_is_parsed_again(self):
        self.looks()
        other = os.path.join(self.dir.name, "other.jsonl")
        caselog.open_case("Robot B", "wont_enable", "Won't enable", path=other, now=self.now)
        os.replace(other, self.path)
        self.assertEqual([c["robot"] for c in caselog.cases(path=self.path, now=self.now + 10)], ["Robot B"])


if __name__ == "__main__":
    unittest.main()
