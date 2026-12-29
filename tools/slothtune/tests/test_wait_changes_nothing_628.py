"""Decision 628: After the match reads a drive the same however long the robot waited before it. One made-up drive is
read twice, the second time with a wait in front of it, and every number of the two reads is compared."""
import os
import random
import tempfile
import unittest
from unittest import mock

from slothtune import buildquality as BQ
from slothtune import logsummary as L
from slothtune import postmatch as PM
from slothtune.tests import aklogs as AK

try:
    from slothtune import akit
    HAVE = akit.LogWriter is not None
except (ImportError, AttributeError):
    HAVE = False

BEFORE_S, DRIVE_S, WAIT_S = 6.0, 40, 402.0
BY_NATURE = ("still_min", "still_errors", "samples", "duration_s", "clock", "read_to")     # these do say how long it stood


def drive(path):
    """The log's own modules, and the readings a match has that it lacks: currents, volts with a sag that lasts,
    heat, a bus that miscounts, loops that run long. frontleft's power wiring loses more than the others'."""
    s, rnd = L.Series({k: list(v) for k, v in READ(path).items()}), random.Random(3)
    for k in s:
        s[k] = [(t + BEFORE_S if t > 0 else 0.0, v) for t, v in s[k]]
    s["/DriverStation/Autonomous"] = [(0.0, False)]
    grid = [k * 0.02 for k in range(int(max(v[-1][0] for v in s.values()) / 0.02))]
    total, motors = [2.0] * len(grid), {}
    for n in AK.NAMES:
        b = f"/RealOutputs/Motors/{n} drive/"
        said, i, v, amps = [(0.0, 0.0)] + s[b + "AppliedVolts"], 0, 0.0, []
        for j, t in enumerate(grid):
            while i < len(said) and said[i][0] <= t:
                v = said[i][1]
                i += 1
            amps.append(max(0.0, 0.3 + 4.5 * abs(v) + rnd.gauss(0, 0.15)))
            total[j] += amps[-1]
        motors[b] = amps
        s.update({b + "AppliedVolts": said, b + "Amps": list(zip(grid, amps)), b + "Dropouts": [(0.0, 0)], b + "Resets": [(0.0, 0)],
                  b + "TempC": [(t, 30 + int(t / 10)) for t in grid], b + "Rpm": [(t, 90 * a) for t, a in zip(grid, amps)]})
    slow, volts = 0.0, []
    for a in total:
        slow += (a * 0.006 - slow) * 0.02 / 8
        volts.append(12.7 - slow - 0.018 * a + rnd.gauss(0, 0.02))
    for b, amps in motors.items():
        ohm = 0.02 if "frontleft" in b else 0.006
        s[b + "BusVolts"] = [(t, v - ohm * a + rnd.gauss(0, 0.02)) for t, v, a in zip(grid, volts, amps)]
    errors, count = [], 0
    for t in grid:
        count += t > 7 and rnd.random() < 0.01
        errors.append((t, count))
    s.update({"/PowerDistribution/TotalCurrent": list(zip(grid, total)), "/PowerDistribution/Voltage": list(zip(grid, volts)),
              "/SystemStats/BatteryVoltage": [(t, v - 0.1) for t, v in zip(grid, volts)], "/SystemStats/CANBus/ReceiveErrorCount": errors,
              "/RealOutputs/LoggedRobot/FullCycleMS": [(t, 20 + rnd.gauss(0, 0.5) + 15 * (t > 7 and rnd.random() < 0.03)) for t in grid]})
    return s


def waited(s, seconds):
    """What the log held before the robot was enabled, over and over for ``seconds``, then the drive."""
    first = next(t for t, v in s["/DriverStation/Enabled"] if v)
    out = L.Series()
    for k, seq in s.items():
        idle = [(t, v) for t, v in seq if t < first - 0.01]
        times = int(seconds / first) if len(idle) > 20 else 0
        out[k] = idle + [(t + (n + 1) * first, v) for n in range(times) for t, v in idle] + \
            [(t + int(seconds / first) * first, v) for t, v in seq if t >= first - 0.01]
    return out, int(seconds / first) * first


def differ(a, b, late, at=""):
    """Every place two reads differ by more than 3%, a moment that is only ``late`` later aside."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b), key=str) if k not in BY_NATURE for x in differ(a.get(k), b.get(k), late, f"{at}.{k}")]
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return ([(at, len(a), len(b))] if len(a) != len(b) else []) + [x for i, (p, q) in enumerate(zip(a, b)) for x in differ(p, q, late, f"{at}[{i}]")]
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return [(at, a, b)] if abs(a - b) > max(0.002, 0.03 * abs(a)) and abs(b - a - late) > 0.05 else []
    return [(at, str(a)[:90], str(b)[:90])] if a != b else []


READ = L.read


@unittest.skipUnless(HAVE, "needs robotpy-wpiutil")
class Same(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "akit_1.wpilog")
            AK.drive_log(p, {n: (0.2, 2.3, 0.35) for n in AK.NAMES}, seconds=DRIVE_S)
            cls.short = drive(p)
            cls.long, cls.late = waited(cls.short, WAIT_S)
            cls.reads = []
            for i, s in enumerate((cls.short, cls.long)):
                with mock.patch.object(L, "read", return_value=s):
                    cls.reads.append(PM.read_match(p, None, os.path.join(d, f"reads{i}"), []))

    def test_the_drive_has_something_to_read(self):
        m = self.reads[0]
        self.assertTrue(m["battery_fit"])
        self.assertGreater(m["measures"]["hits"], 5)
        self.assertGreater(m["measures"]["can_per_min"], 10)
        self.assertGreater(m["loop_overruns"], 20)
        self.assertGreater(m["bq"]["feeds"]["frontleft drive"]["feed_r"], 0.015)
        self.assertGreater(self.reads[1]["duration_s"], WAIT_S)

    def test_every_number_is_the_same_after_the_wait(self):
        got = differ(*self.reads, self.late)
        # A sentence can carry a rounded number or the log's own seconds: the numbers themselves are compared.
        self.assertEqual([x for x in got if not isinstance(x[1], str)], [])

    def test_a_hit_does_not_depend_on_when_it_came(self):
        first = BQ.hits(self.short)
        for late in (0.0, 0.013, 100.0, 777.77, 1200.0):
            moved = {k: [(t + late, v) for t, v in seq] for k, seq in self.short.items()}
            self.assertEqual([round(t - late, 3) for t in BQ.hits(moved)], [round(t, 3) for t in first], late)


if __name__ == "__main__":
    unittest.main()
