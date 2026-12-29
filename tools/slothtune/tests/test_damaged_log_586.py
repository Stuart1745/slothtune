"""Decision 586: a log damaged partway is read around the damage, or up to it, and the page says which."""
import os
import shutil
import tempfile
import unittest

from slothtune import logsummary, ownchecks, postmatch, wpilog

VOLTS = "/SystemStats/BatteryVoltage"


def num(n):
    return n.to_bytes(max(1, (n.bit_length() + 7) // 8), "little")


def rec(entry, us, data):
    e, s, t = num(entry), num(len(data)), num(us)
    return bytes([(len(e) - 1) | (len(s) - 1) << 2 | (len(t) - 1) << 4]) + e + s + t + data


def start(entry, name, kind):
    p = b"\0" + entry.to_bytes(4, "little")
    for x in (name, kind, ""):
        p += len(x).to_bytes(4, "little") + x.encode()
    return rec(0, 0, p)


def log(seconds=60):
    import struct
    parts = [b"WPILOG" + (0x0100).to_bytes(2, "little") + bytes(4), start(1, VOLTS, "double"), start(2, "/RealOutputs/Arm/Current", "double")]
    for k in range(seconds * 50):
        parts += [rec(e, 1_000_000 + k * 20_000, struct.pack("<d", v)) for e, v in ((1, 12.5), (2, 10.0))]
    return parts


class DamagedLog(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)

    def write(self, data, name="akit_x.wpilog"):
        f = os.path.join(self.top, name)
        with open(f, "wb") as fh:
            fh.write(data)
        return f

    def test_whole_and_switched_off_logs_say_nothing(self):
        whole = b"".join(log())
        for data in (whole, whole[:-7], whole[:len(whole) // 2 + 3]):
            r = logsummary.read(self.write(data))
            self.assertEqual((r.unread, r.damaged), (0.0, 0))
        self.assertEqual(sum(wpilog.length(x) for x in wpilog.open_reader(self.write(whole))[0]), len(whole) - 12)

    def test_a_damaged_start_record_costs_only_itself(self):
        parts = log()
        bad = bytearray(parts[2])
        bad[4 + 5:4 + 9] = b"\xff\xff\xff\x7f"      # its name says it is 2 GB long
        parts[2] = bytes(bad)
        f = self.write(b"".join(parts))
        r = logsummary.read(f)
        self.assertEqual((r.damaged, len(r[VOLTS])), (1, 3000))
        self.assertEqual([x["key"] for x in ownchecks.names(f)], [VOLTS])

    def test_damage_that_stops_the_reader_is_said(self):
        parts = log()
        parts[len(parts) // 2] = b"\xff" * 60
        f = self.write(b"".join(parts))
        r = logsummary.read(f)
        self.assertAlmostEqual(r.unread, 0.5, delta=0.02)
        # 30 s into the log, which began when its clock read 1 s (decision 624).
        said = [x for x in logsummary.summarize(r)["findings"] if "is damaged after 30 s" in x["title"]]
        self.assertEqual(len(said), 1)
        self.assertIn("The robot didn't stop there", said[0]["why"])
        rep = postmatch.report([f], cache=os.path.join(self.top, "reads"), ds_sessions=[])
        self.assertEqual(len(rep["unreadable"]), 1)
        self.assertRegex(rep["unreadable"][0], r"akit_x\.wpilog after 30 s \(the file is damaged there; (49|50|51)% of it comes after\)")


if __name__ == "__main__":
    unittest.main()
