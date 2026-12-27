"""Decision 498: a Driver Station file that is cut off, has no header yet, or is damaged.

Sloth Tune reads the Driver Station's files while the Driver Station may still be writing them (After
the match, with both programs on one laptop), and a laptop that dies mid-session leaves whatever had
been written. Cut off at any byte, both files read up to the cut (a record cut off inside its PDH block
still counts, without its PDH row). Two things did not:

* A file shorter than its 20-byte header raised the unpacking's own error, which the command line and
  the timeline did not expect. A log like that is now a ValueError, as a log of another version is; a
  messages file like that has no messages yet.
* A messages file whose entry length reads negative (a damaged file) was read for ever: a length of
  -20 puts the reader back on the same entry. The read now ends there.

The files here are made up, in the real format.
"""

import struct
import threading
import unittest

from slothtune import dslog as D
from slothtune.tests.test_ds_told_476 import EVERYTHING
from slothtune.tests.test_dslog import dsevents_bytes, dslog_bytes
from slothtune.tests.test_pdh_gone_493 import DRIVING, moving, recs

LOG = dslog_bytes(recs(0.4, moving) + recs(0.4, DRIVING, start=20))
EVENTS = dsevents_bytes(EVERYTHING)
RECORD = 47                 # bytes in one of these records: 10, the 4 before a REV PDH's block, and its 33


class TheLog(unittest.TestCase):
    def test_cut_off_at_any_byte_it_reads_up_to_the_cut(self):
        events = D.read_dsevents(EVENTS)
        for cut in range(D.HEADER, len(LOG) + 1):
            log = D.read_dslog(LOG[:cut])
            whole, rest = divmod(cut - D.HEADER, RECORD)
            part = rest >= 14       # its own 14 bytes are there, its PDH block is not: a record with no PDH row
            self.assertEqual(len(log["volts"]), whole + part, cut)
            self.assertEqual([r is None for r in log["pdh_amps"]], [False] * whole + [True] * part, cut)
            self.assertEqual({len(v) for v in log.values() if isinstance(v, list)}, {len(log["volts"])}, cut)
            if cut % 5 == 0:
                D.checks(D.summary(log, events, "2026_12_07 17_28_25 Mon", tests=[]))

    def test_with_no_header_it_is_not_a_log(self):
        self.assertEqual(D.HEADER, 20)
        for cut in range(D.HEADER):
            with self.assertRaises(ValueError, msg=cut) as got:
                D.read_dslog(LOG[:cut])
            self.assertIn("no header", str(got.exception))

    def test_the_header_alone_is_a_session_with_nothing_in_it(self):
        log = D.read_dslog(LOG[:D.HEADER])
        self.assertEqual(log["volts"], [])
        self.assertEqual(D.summary(log, [], "s", tests=[])["duration_s"], 0)


class TheMessages(unittest.TestCase):
    def test_cut_off_at_any_byte_they_read_up_to_the_cut(self):
        whole = D.read_dsevents(EVENTS)
        log = D.read_dslog(LOG)
        last = 0
        for cut in range(len(EVENTS) + 1):
            got = D.read_dsevents(EVENTS[:cut])
            self.assertGreaterEqual(len(got), last, cut)
            self.assertEqual([t for t, _ in got[:-1]], [t for t, _ in whole[:max(0, len(got) - 1)]], cut)
            last = len(got)
            if cut % 97 == 0:
                D.checks(D.summary(log, got, "s", tests=[]))
        self.assertEqual(last, len(whole))

    def test_with_no_header_there_are_none_yet(self):
        for cut in range(D.HEADER):
            self.assertEqual(D.read_dsevents(EVENTS[:cut]), [], cut)

    def test_a_damaged_length_ends_the_read(self):
        """It read for ever: a length of -20 put it back on the same entry."""
        head = struct.pack(">iqQ", 4, 3_870_000_000, 0)
        good = b"Warning: one line"
        data = (head + struct.pack(">qQi", 3_870_000_001, 0, len(good)) + good
                + struct.pack(">qQi", 3_870_000_002, 0, -20) + b"x" * 60)
        got = []
        reader = threading.Thread(target=lambda: got.append(D.read_dsevents(data)), daemon=True)
        reader.start()
        reader.join(5)
        self.assertFalse(reader.is_alive(), "still reading")
        self.assertEqual([text for _, text in got[0]], ["Warning: one line"])

    def test_another_version_is_still_said(self):
        with self.assertRaises(ValueError):
            D.read_dsevents(struct.pack(">iqQ", 3, 3_870_000_000, 0))
        with self.assertRaises(ValueError):
            D.read_dslog(struct.pack(">iqQ", 3, 3_870_000_000, 0))


if __name__ == "__main__":
    unittest.main()
