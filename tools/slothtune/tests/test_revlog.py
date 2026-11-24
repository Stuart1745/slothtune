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


def rev_record(rid, payload):
    """REV's test helper ``record``: the size takes as few bytes as it fits in (one, here)."""
    n = len(payload)
    width = 1 if n <= 0xFF else 2 if n <= 0xFFFF else 3 if n <= 0xFFFFFF else 4
    return bytes([((width - 1) & 3) << 2, rid]) + n.to_bytes(width, "little") + bytes(payload)


class AgreesWithRevsConverter(unittest.TestCase):
    """REV's own converter tests (github.com/REVrobotics/node-revlog-converter, BSD-3-Clause) build a
    v1 file "like a 2026 robot writes" in test/fixtures.ts and keep what the released converter read
    from it in test/fixtures/v1-baseline.json. These are the same bytes, and the numbers below are
    REV's baseline for SPARK 3, so this reader has to agree with REV's converter, not just itself."""

    SPARK_STATUS0, SPARK_STATUS1, SPARK_STATUS2, SPARK_FIRMWARE = 0x205B800, 0x205B840, 0x205B880, 0x2052600

    def fixture(self):
        def persistent(entries):
            return rev_record(1, b"".join(struct.pack("<I", i) + bytes(d[:6]) for i, d in entries))

        def periodic(entries):
            return rev_record(2, b"".join(struct.pack("<II", ms, i) + bytes(d + [0] * 8)[:8] for ms, i, d in entries))

        firmware = persistent([(self.SPARK_FIRMWARE | 3, [25, 0, 0, 4, 0, 0x45]),
                               (0xC052600 | 1, [2, 1, 25, 0, 1, 0]),       # a Servo Hub
                               (0x7053840 | 9, [0, 1, 2, 3, 1, 26])])      # an encoder
        out = b""
        for loop in range(4):
            ms = 1000 + loop * 25
            out += firmware * 3
            out += periodic([(ms, self.SPARK_STATUS0 | 3, [0x10, 0x27, 0xC8, 0x00, 0x96, 0x11, 0x2C, 0x01]),
                             (ms + 1, self.SPARK_STATUS2 | 3, [0x00, 0x00, 0x80, 0x3F, 0x00, 0x00, 0x20, 0x41]),
                             (ms + 2, 0xC05B800 | 1, [0x30, 0x11, 0x05, 0x00, 0x00]),
                             (ms + 3, 0x705B880 | 9, [0, 0, 0x80, 0x3F, 0, 0, 0, 0x40])])
            if loop == 2:
                out += periodic([(ms + 4, self.SPARK_STATUS1 | 3, [1, 0, 0, 0, 0, 0, 0, 0])])
        return out

    def test_spark_3_matches_revs_baseline(self):
        log = revlog.read(self.fixture())
        self.assertEqual(log.version, 1)
        self.assertEqual(len(log.sparks), 1, "the Servo Hub and the encoder are not SPARKs")
        s = log.spark(3)
        self.assertEqual(s.firmware, "25.0.4")
        # REV/Spark-3/... at 1.000, 1.025, 1.050 and 1.075 s (STATUS_0) and 1 ms later (STATUS_2).
        self.assertEqual(s.t0, [1.0, 1.025, 1.05, 1.075])
        self.assertEqual(s.t2, [1.001, 1.026, 1.051, 1.076])
        for got, want in ((s.applied, 0.3082369457075716), (s.bus_v, 1.46520146520146),
                          (s.amps, 87.91208791208783), (s.temp_c, 17), (s.velocity, 1), (s.position, 10)):
            for g in got:
                self.assertAlmostEqual(g, want, places=12)
        # REV/Spark-3/FAULT/OTHER_FAULT true at 1.054 s; every other fault and warning false.
        self.assertEqual(s.faults, {"OTHER"})
        self.assertEqual(s.warnings, set())


class AgreesWithRevsV2Tests(unittest.TestCase):
    """The same inputs as REV's converter tests for format 2 (test/v2.test.ts and test/helpers.ts in
    github.com/REVrobotics/node-revlog-converter), and what those tests expect, in this reader's terms."""

    STATUS0 = [0x10, 0x27, 0xC8, 0x00, 0x96, 0x11, 0x2C, 0x01]
    SPARK_STATUS0, SPARK_FIRMWARE, A301_STATUS0 = 0x205B800, 0x2052600, 0x203B800

    @staticmethod
    def short(text):
        b = text.encode()
        return bytes([len(b)]) + b

    def header(self, major=2, minor=0, start_us=0):
        return rev_record(3, b"REVLOG" + bytes([major, minor]) + struct.pack("<QQ", start_us, 0)
                          + self.short("REVLib test"))

    def buses(self):
        return rev_record(4, bytes([0]) + self.short("CAN_S0") + bytes([1]) + self.short("CAN_S1"))

    @staticmethod
    def frames(bus, base_us, entries):
        body = struct.pack("<QB", base_us, bus)
        for off, mid, data in entries:
            body += struct.pack("<HIB", off, mid, len(data)) + bytes(data)
        return rev_record(6, body)

    @staticmethod
    def firmware(entries):
        return rev_record(5, b"".join(bytes([bus]) + struct.pack("<I", mid) + bytes([len(d)]) + bytes(d)
                                      for bus, mid, d in entries))

    @staticmethod
    def state(t_us, enabled, mode):
        return rev_record(7, struct.pack("<QQ", t_us, (mode << 56) | (int(enabled) << 58) | (1 << 61)))

    def test_newer_major_version_is_refused(self):
        with self.assertRaisesRegex(revlog.RevlogError, r"3\.1"):
            revlog.read(self.header(major=3, minor=1))

    def test_microsecond_times_and_buses(self):
        log = revlog.read(self.header() + self.buses()
                          + self.frames(0, 1_000_000, [(0, self.SPARK_STATUS0 | 3, self.STATUS0),
                                                       (1_234, self.SPARK_STATUS0 | 3, self.STATUS0)])
                          + self.frames(1, 1_000_500, [(0, self.SPARK_STATUS0 | 3, self.STATUS0)]))
        self.assertEqual(log.buses, {0: "CAN_S0", 1: "CAN_S1"})
        self.assertEqual(log.spark(3, bus=0).t0, [1.0, 1.001234])
        self.assertEqual(log.spark(3, bus=1).t0, [1.0005])

    def test_can_fd_frames_decode_like_8_byte_ones(self):
        def applied(data):
            s = revlog.read(self.header() + self.frames(0, 10, [(0, self.SPARK_STATUS0 | 1, data)])).spark(1)
            return s.applied, s.bus_v, s.amps, s.temp_c
        self.assertEqual(applied(self.STATUS0 + [0xEE] * 56), applied(self.STATUS0))

    def test_a301_frames_are_not_a_spark(self):
        log = revlog.read(self.header() + self.frames(0, 10, [(0, self.A301_STATUS0 | 3, self.STATUS0)]))
        self.assertEqual(log.sparks, {})
        self.assertEqual(log.other_devices, 1)

    def test_firmware_is_the_latest(self):
        fw = lambda minor: self.firmware([(0, self.SPARK_FIRMWARE | 2, [25, minor, 0, 4, 0, 0, 0, 0])])
        log = revlog.read(self.header(start_us=100) + self.buses() + fw(0)
                          + self.frames(0, 5_000, [(0, self.SPARK_STATUS0 | 2, self.STATUS0)]) + fw(0) + fw(0) + fw(1))
        self.assertEqual(log.spark(2).firmware, "25.1.4")

    def test_robot_state_enabled_changes(self):
        log = revlog.read(self.header() + self.buses() + self.state(10, False, 0) + self.state(20, True, 1)
                          + self.state(30, True, 1) + self.state(40, False, 0) + self.state(50, True, 2))
        self.assertEqual(log.enabled, [(10e-6, False), (20e-6, True), (40e-6, False), (50e-6, True)])

    def test_dropped_frames_are_running_totals(self):
        diag = lambda t, entries: rev_record(10, struct.pack("<Q", t) + b"".join(
            bytes([bus, kind]) + struct.pack("<I", n) for bus, kind, n in entries))
        log = revlog.read(self.header() + self.buses() + diag(10, [(0, 1, 3)]) + diag(20, [(0, 1, 2), (1, 1, 4)]))
        self.assertEqual(log.dropped, 9, "REV: CAN_S0 reaches 5 and CAN_S1 4; this reader keeps the total")

    def test_unknown_records_are_skipped(self):
        log = revlog.read(self.header() + rev_record(42, [1, 2, 3])
                          + self.frames(0, 10, [(0, self.SPARK_STATUS0 | 1, self.STATUS0)]))
        self.assertEqual(len(log.spark(1).t0), 1)


if __name__ == "__main__":
    unittest.main()
