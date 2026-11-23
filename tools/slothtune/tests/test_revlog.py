"""REVLib's .revlog reader: bytes laid out by hand from REV's converter source and SPARK DBC (not
only through this module's own writer), both format versions, and damaged files."""

import math
import struct
import unittest

from slothtune import revlog


def rec(rid, payload):
    """One record, written out longhand: bitfield, 1-byte id, 2-byte size, payload."""
    return bytes([0b0100]) + bytes([rid]) + struct.pack("<H", len(payload)) + payload


class HandBuilt(unittest.TestCase):
    def test_status0_by_hand(self):
        # SPARK CAN ID 7, STATUS_0 = 0x0205B800 | 7. Applied output 16221 counts (0.5), bus voltage
        # 1679 counts (12.30 V), current 546 counts (20.0 A), 33 degC.
        raw = 16221 | (1679 << 16) | (546 << 28) | (33 << 40)
        frame = struct.pack("<II", 1500, 0x0205B807) + raw.to_bytes(8, "little")
        log = revlog.read(rec(2, frame))
        s = log.spark(7)
        self.assertEqual(log.version, 1)
        self.assertEqual(s.t0, [1.5])
        self.assertAlmostEqual(s.applied[0], 0.5, places=4)
        self.assertAlmostEqual(s.bus_v[0], 12.30, places=2)
        self.assertAlmostEqual(s.amps[0], 20.0, places=1)
        self.assertEqual(s.temp_c, [33])
        self.assertAlmostEqual(s.volts()[0], 6.15, places=2)

    def test_negative_applied_output(self):
        raw = (-32443 & 0xFFFF) | (1638 << 16)
        log = revlog.read(rec(2, struct.pack("<II", 0, 0x0205B801) + raw.to_bytes(8, "little")))
        self.assertAlmostEqual(log.spark(1).applied[0], -1.0, places=3)

    def test_status2_by_hand(self):
        frame = struct.pack("<II", 20, 0x0205B880 | 3) + struct.pack("<ff", -2.5, 104.25)
        s = revlog.read(rec(2, frame)).spark(3)
        self.assertEqual((s.t2, s.velocity, s.position), ([0.02], [-2.5], [104.25]))

    def test_faults_and_warnings(self):
        data = bytes([0b0000_0100, 0, 0b0010_0001, 0, 0, 0, 0, 0])   # SENSOR; BROWNOUT, STALL
        s = revlog.read(rec(2, struct.pack("<II", 0, 0x0205B840 | 9) + data)).spark(9)
        self.assertEqual(s.faults, {"SENSOR"})
        self.assertEqual(s.warnings, {"BROWNOUT", "STALL"})

    def test_firmware(self):
        log = revlog.read(rec(1, struct.pack("<I", 0x0205B804) + bytes([26, 1, 0, 3, 0, 0])))
        self.assertEqual(log.spark(4).firmware, "26.1.3")

    def test_not_a_spark(self):
        # A REV Through Bore Encoder (device type 7) and a non-REV frame: counted, not read as SPARKs.
        frames = struct.pack("<II", 0, (7 << 24) | (5 << 16) | 0xB800 | 2) + bytes(8)
        frames += struct.pack("<II", 0, (2 << 24) | (4 << 16) | 0xB800 | 2) + bytes(8)
        log = revlog.read(rec(2, frames))
        self.assertEqual(log.sparks, {})
        self.assertEqual(log.other_devices, 2)

    def test_v2_by_hand(self):
        out = rec(3, b"REVLOG" + bytes([2, 0]) + struct.pack("<Q", 0))
        out += rec(4, bytes([1, 3]) + b"can")
        out += rec(7, struct.pack("<QQ", 2_000_000, 1 << 58))
        body = struct.pack("<QB", 5_000_000, 1)
        body += struct.pack("<HIB", 250, 0x0205B880 | 12, 8) + struct.pack("<ff", 1.25, 0.5)
        out += rec(6, body)
        out += rec(10, struct.pack("<Q", 0) + bytes([1, 1]) + struct.pack("<I", 17))
        log = revlog.read(out)
        s = log.spark(12)
        self.assertEqual((log.version, log.buses), (2, {1: "can"}))
        self.assertEqual((s.bus, s.t2, s.velocity), (1, [5.00025], [1.25]))
        self.assertEqual(log.enabled, [(2.0, True)])
        self.assertEqual(log.dropped, 17)
        self.assertIsNone(log.spark(12, bus=0))


class Damaged(unittest.TestCase):
    def test_empty(self):
        with self.assertRaises(revlog.RevlogError):
            revlog.read(b"")

    def test_not_a_revlog(self):
        with self.assertRaises(revlog.RevlogError):
            revlog.read(b"WPILOG" + bytes(64))

    def test_newer_version(self):
        with self.assertRaises(revlog.RevlogError):
            revlog.read(rec(3, b"REVLOG" + bytes([3, 0])))

    def test_cut_short_keeps_what_came_before(self):
        frames = [(k * 0.01, 2, 2, revlog.status2(1.0, k)) for k in range(10)]
        blob = revlog.write_v1(frames) + revlog.write_v1(frames)[:-5]
        self.assertEqual(len(revlog.read(blob).spark(2).t2), 10)


class RoundTrip(unittest.TestCase):
    def frames(self):
        out = []
        for k in range(200):
            t = k * 0.01
            for cid in (1, 3):
                out.append((t, cid, 0, revlog.status0(0.7 * math.sin(t + cid), 12.0, 15.0, 30)))
                if k % 2 == 0:
                    out.append((t, cid, 2, revlog.status2(4.0 * math.sin(t + cid), t)))
        return out

    def check(self, log):
        s = log.spark(3)
        self.assertEqual((len(s.t0), len(s.t2)), (200, 100))
        for t, a in zip(s.t0, s.applied):
            self.assertAlmostEqual(a, 0.7 * math.sin(t + 3), places=4)
        for t, v in zip(s.t2, s.velocity):
            self.assertAlmostEqual(v, 4.0 * math.sin(t + 3), places=5)

    def test_v1(self):
        self.check(revlog.read(revlog.write_v1(self.frames())))

    def test_v2(self):
        log = revlog.read(revlog.write_v2(self.frames(), enabled_at=0.5))
        self.assertEqual(log.version, 2)
        self.check(log)
        self.assertEqual(log.summary()["sparks"][0]["status0"], 200)


if __name__ == "__main__":
    unittest.main()
