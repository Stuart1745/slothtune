"""AdvantageKit-shaped logs for tests, written the way a robot running Sloth Tune's library writes
them (AkLogging.java): the same key names, SwerveStates and Odometry as WPILib structs with their
schemas, a value logged only when it changes, one loop every 20 ms.

``drive_log`` drives four modules with a known drive plant (kS, kV, kA per module) through a
teleop-like mix of pushes both ways, and steers them through a first-order lag, so a fit can be
checked against the numbers that made the data. ``faults`` plants a wheel turning against its
command and a wheel that never reaches its angle.
"""

import math
import random
import struct

from slothtune import akit

NAMES = ("frontleft", "frontright", "backleft", "backright")
SCHEMAS = {"Translation2d": "double x;double y", "Rotation2d": "double value",
           "Pose2d": "Translation2d translation;Rotation2d rotation",
           "SwerveModuleState": "double speed;Rotation2d angle"}
DT = 0.02


def us(t):
    # A DataLog timestamp of 0 means "now": the log's first moment is 1 microsecond.
    return max(1, int(round(t * 1e6)))


class AkLog:
    def __init__(self, path, simulated=False):
        self.w = akit.LogWriter(path)
        self.log = self.w.log
        self.last = {}
        for name, schema in SCHEMAS.items():
            e = self.log.start("/.schema/struct:" + name, "structschema", "", 0)
            self.log.appendRaw(e, schema.encode(), 1)
        meta = self.w.entry("/RealMetadata/LogDestination", "string")
        meta.append("Simulation: logging to logs/" if simulated else "USB stick: /U/logs", 1)
        self.entries = {}

    def put(self, name, kind, value, t):
        """Logs ``value`` if it changed, as AdvantageKit does."""
        if self.last.get(name) == value:
            return
        self.last[name] = value
        if name not in self.entries:
            if kind.startswith("struct:"):
                eid = self.log.start(name, kind, "", 0)
                self.entries[name] = ("raw", eid)
            else:
                self.entries[name] = ("typed", self.w.entry(name, kind))
        how, e = self.entries[name]
        if how == "raw":
            self.log.appendRaw(e, value, us(t))
        else:
            e.append(value, us(t))

    def states(self, name, rows, t):
        """``rows``: [(speed m/s, angle deg)] as struct:SwerveModuleState[]."""
        data = b"".join(struct.pack("<dd", s, math.radians(a)) for s, a in rows)
        self.put(name, "struct:SwerveModuleState[]", data, t)

    def pose(self, x, y, deg, t):
        self.put("/RealOutputs/Odometry/Robot", "struct:Pose2d", struct.pack("<ddd", x, y, math.radians(deg)), t)

    def close(self):
        self.w.close()


def _push_plan(seconds, seed):
    """Teleop-like driver pushes: (start, end, volts), held 0.4-1.6 s, both ways, rests between."""
    rnd, t, out = random.Random(seed), 1.0, []
    while t < seconds:
        hold = rnd.uniform(0.4, 1.6)
        out.append((t, t + hold, rnd.choice((-1, 1)) * rnd.uniform(1.5, 11.0)))
        t += hold + rnd.uniform(0.0, 0.6)
    return out


def drive_log(path, plants, seconds=60.0, noise=0.01, seed=7, volts=True, simulated=False, volts_late=False,
              inverted=()):
    """``plants``: {module: (kS, kV, kA)}. Every module gets the same driver's pushes (a robot drives
    all four together); each answers by its own plant. Each loop logs the wheel as the loop starts
    and the volts it then applies; ``volts_late`` logs the volts a loop late, as a SPARK's status
    frame can; a module in ``inverted`` reports its speed backwards
    (a drive inversion set wrong). Returns the plan used."""
    log = AkLog(path, simulated)
    rnd = random.Random(seed + 1)
    plan = _push_plan(seconds, seed)
    v = {n: 0.0 for n in NAMES}
    ang = {n: 0.0 for n in NAMES}
    x = y = 0.0
    log.put("/DriverStation/Enabled", "boolean", False, 0.0)
    t, sub = 0.0, 10
    k = 0
    prev = 0.0
    while t < seconds + 1.0:
        on = 0.5 <= t <= seconds + 0.5
        log.put("/DriverStation/Enabled", "boolean", on, t)
        log.put("/Timestamp", "int64", us(t), t)
        cmd = next((V for a, b, V in plan if a <= t < b), 0.0) if on else 0.0
        target = 45.0 * math.sin(0.4 * t) if on else 0.0
        meas, sps = [], []
        for n in NAMES:
            kS, kV, kA = plants[n]
            meas.append(((-1 if n in inverted else 1) * v[n] + rnd.gauss(0, noise), ang[n]))
            sps.append((cmd / plants[n][1], target))
            b = f"/RealOutputs/Motors/{n} drive/"
            said = prev if volts_late else cmd
            log.put(b + "AppliedVolts", "double", said if volts else float("nan"), t)
            log.put(b + "Stage", "string", "OK", t)
            log.put(b + "Present", "boolean", True, t)
            for _ in range(sub):   # the plant at 2 ms, through this loop
                h = DT / sub
                if abs(v[n]) < 1e-3 and abs(cmd) <= kS:
                    v[n] = 0.0
                    continue
                s = math.copysign(1.0, v[n]) if abs(v[n]) >= 1e-3 else math.copysign(1.0, cmd)
                v[n] += h * (cmd - kS * s - kV * v[n]) / kA
            ang[n] += (target - ang[n]) * (1 - math.exp(-DT / 0.05))
        prev = cmd
        log.states("/RealOutputs/SwerveStates/Measured", meas, t)
        log.states("/RealOutputs/SwerveStates/Setpoints", sps, t)
        x += v[NAMES[0]] * DT
        log.pose(x, y, 0.0, t)
        log.put("/SystemStats/BatteryVoltage", "double", round(12.3 - 0.05 * abs(cmd), 2), t)
        t = round(t + DT, 6)
        k += 1
    log.close()
    return plan


def faults_log(path):
    """10 s enabled: frontright's wheel turns against its command from 3 s to 5 s; backleft sits 30
    degrees off its angle from 6 s to 8 s; the robot's own check (Shooter OffTarget) starts at 7 s."""
    log = AkLog(path)
    log.put("/DriverStation/Enabled", "boolean", False, 0.0)
    t = 0.0
    while t < 11.0:
        on = 0.5 <= t <= 10.5
        log.put("/DriverStation/Enabled", "boolean", on, t)
        log.put("/Timestamp", "int64", us(t), t)
        meas, sps = [], []
        for n in NAMES:
            sp_v, sp_a = (1.0, 0.0) if on else (0.0, 0.0)
            m_v, m_a = sp_v, sp_a
            if n == "frontright" and 3.0 <= t < 5.0:
                m_v = -1.0
            if n == "backleft" and 6.0 <= t < 8.0:
                sp_a, m_a = 90.0, 60.0
            meas.append((m_v, m_a))
            sps.append((sp_v, sp_a))
        log.states("/RealOutputs/SwerveStates/Measured", meas, t)
        log.states("/RealOutputs/SwerveStates/Setpoints", sps, t)
        log.put("/SystemStats/BatteryVoltage", "double", 12.2, t)
        log.put("/RealOutputs/SlothTune/Watch/Shooter/OffTarget", "int64", 1 if t >= 7.0 else 0, t)
        t = round(t + DT, 6)
    log.close()
