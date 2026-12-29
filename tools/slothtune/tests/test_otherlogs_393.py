"""REV's own log and the Driver Station's, read beside the match log (decision 393)."""
import os
import random
import struct
import tempfile
import unittest

try:
    import wpiutil  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

from slothtune import dslog, logsummary as L, otherlogs as O, postmatch as PM, powerdips as PD, revlog as RV

END = 60.0
MOTORS = {1: "frontleft drive", 2: "frontright drive", 3: "backleft drive", 4: "backright drive"}


def battery(seed=7):
    """The battery over a minute of driving: a volt or two down at each push, 20 ms apart."""
    r, out, load = random.Random(seed), [], 0.0
    for k in range(int(END / 0.02)):
        if r.random() < 0.02:
            load = r.choice((0.0, 0.4, 1.0, 1.8))
        out.append(12.5 - load + r.gauss(0, 0.01))
    return out


def write_match(path, volts, dip=True):
    from slothtune.tests.aklogs import AkLog

    log = AkLog(path)
    for k, v in enumerate(volts):
        t = 100 + k * 0.02
        log.put("/DriverStation/Enabled", "boolean", 2 <= t - 100 <= END - 1, t)
        log.put("/SystemStats/BatteryVoltage", "double", v, t)
        log.put("/SystemStats/BrownedOut", "boolean", False, t)
        for m in MOTORS.values():
            log.put(f"/RealOutputs/Motors/{m}/Present", "boolean", True, t)
    log.close()


def write_rev(path, volts, bad=3, t0=5.0):
    """Four SPARKs on their own clock; CAN ID ``bad`` loses 1.5 V more than the rest when the battery is low."""
    frames = []
    for k, v in enumerate(volts):
        for i in MOTORS:
            v_i = v - (1.5 if i == bad and v < 11.6 else 0.0)
            frames.append((t0 + k * 0.02 + i * 0.001, i, 0, RV.status0(0.5, v_i, 20.0)))
    word = lambda warn: (warn << 16).to_bytes(8, "little")  # noqa: E731
    frames += [(t0 + 1.0, 2, 1, word(1 << 6)), (t0 + 2.0, 2, 1, word(0)), (t0 + 30.0, 2, 1, word(1 << 6))]
    with open(path, "wb") as fh:
        fh.write(RV.write_v2(sorted(frames), enabled_at=t0 + 2))


def pdh(amps):
    words = [0] * 7
    for i, a in enumerate(amps[:20]):
        words[i // 3] |= int(a * 8) << (10 * (i % 3))
    return struct.pack("<7I", *words)[:27] + bytes(int(a * 16) for a in amps[20:])


def write_ds(path, volts, before=10.0):
    amps = [float(i) for i in range(20)] + [0.5, 1.0, 2.0, 3.0]
    out = struct.pack(">iqQ", 4, 0, 0)
    pad = [12.5] * int(before / 0.02)
    for v in pad + list(volts):
        out += struct.pack(">BbHBBBBH", 10, 0, int(v * 256), 40, 0xFF & ~0b100, 60, 0, 0) + bytes(3) + bytes([33])
        out += bytes(1) + pdh(amps) + bytes(1)
    with open(path, "wb") as fh:
        fh.write(out)
    return amps


class Align(unittest.TestCase):
    def test_found_to_a_loop_whatever_the_clocks(self):
        v = battery()
        a = [(100 + k * 0.02, x) for k, x in enumerate(v)]
        for off in (0.0, 87.3, -412.06):
            b = [(t - off, x) for t, x in a]
            got = O.line_up(a, b[200:2500])
            self.assertAlmostEqual(got["offset"], off, delta=0.021)

    def test_another_runs_log_is_refused(self):
        a, b = ([(k * 0.02, x) for k, x in enumerate(battery(s))] for s in (1, 2))
        self.assertIn("why", O.line_up(a, b))

    def test_a_resting_battery_proves_nothing(self):
        flat = [(k * 0.02, 12.6) for k in range(3000)]
        self.assertIn("why", O.line_up(flat, flat))


class Channels(unittest.TestCase):
    def test_a_driver_station_records_every_channel(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.dslog")
            amps = write_ds(p, [12.0] * 5, before=0)
            with open(p, "rb") as fh:
                log = dslog.read_dslog(fh.read())
            self.assertEqual(len(log["pdh_amps"]), 5)
            self.assertEqual(log["pdh_amps"][0], amps)


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil")
class Match(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.volts = battery()
        # One deep dip, a near miss, with CAN ID 3's own supply falling further.
        for k in range(1500, 1520):
            self.volts[k] = 7.6
        self.path = os.path.join(d.name, "akit_1.wpilog")
        write_match(self.path, self.volts)
        self.map = {"buses": [], "pdhPorts": {"backleft drive": 5}, "canIds": MOTORS}

    def report(self, ds=()):
        return PM.report([self.path], self.map, ds_sessions=[(f, None) for f in ds], cache=os.path.join(self.dir, "reads"))

    def test_revs_log_names_the_motor_with_the_bad_wire(self):
        write_rev(os.path.join(self.dir, "REV_1.revlog"), self.volts)
        r = self.report()
        self.assertTrue(any("REV's own log" in x and "4 motors" in x for x in r["used"]), (r["used"], r["cant_see"]))
        near = next(x for x in r["issues"] if x["kind"] == "near_miss")
        text = near["evidence"][0]["items"][0]["text"]
        self.assertIn("Backleft drive fell to 6.1 V while the other motors held 7.6 V", text)

    def test_a_spark_that_rebooted_after_the_start_counts_once(self):
        write_rev(os.path.join(self.dir, "REV_1.revlog"), self.volts)
        s = L.read(self.path)
        for k in [k for k in s if k.endswith("/Present")]:
            del s[k]            # a robot without Sloth Tune's library
        O.add_all(s, self.path, MOTORS)
        self.assertEqual(sum(n for _, n in L._increments(s["/RealOutputs/Motors/frontright drive/Resets"])), 1)

    def test_all_falling_together_is_the_battery(self):
        write_rev(os.path.join(self.dir, "REV_1.revlog"), self.volts, bad=None)
        text = next(x for x in self.report()["issues"] if x["kind"] == "near_miss")["evidence"][0]["items"][0]["text"]
        self.assertIn("fell together", text)

    def test_the_wrong_log_is_not_used_and_said(self):
        write_rev(os.path.join(self.dir, "REV_1.revlog"), battery(99))
        r = self.report()
        self.assertEqual(r["used"], [])
        self.assertTrue(any("REV's own log" in x and "not used" in x for x in r["cant_see"]))

    def test_the_driver_stations_channels_fill_in(self):
        import time
        t = time.localtime(os.path.getmtime(self.path) - 70)
        p = os.path.join(self.dir, time.strftime("%Y_%m_%d %H_%M_%S", t) + " Sat.dslog")
        amps = write_ds(p, self.volts)
        s = L.read(self.path)
        got = O.add_all(s, self.path, MOTORS, [p])
        self.assertTrue(any("every PDH channel" in x for x in got["used"]), got)
        self.assertEqual(s[O.CHANNELS], [(0.0, amps)], "held since before the robot code started: it is what the log began with")
        self.assertTrue(any("Driver Station's log" in x for x in self.report([p])["used"]))

    def test_the_robots_own_numbers_win(self):
        write_rev(os.path.join(self.dir, "REV_1.revlog"), self.volts)
        s = L.read(self.path)
        mine = [(100.0, 1.0)]
        s["/RealOutputs/Motors/frontleft drive/Amps"] = mine
        O.add_all(s, self.path, MOTORS)
        self.assertIs(s["/RealOutputs/Motors/frontleft drive/Amps"], mine)
        self.assertNotIn("/RealOutputs/Motors/frontleft drive/AppliedVolts", s)

    def test_too_few_motors_says_nothing_about_wires(self):
        self.assertIsNone(PD.supply(L.Series(), 0, 1))


if __name__ == "__main__":
    unittest.main()
