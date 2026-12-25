"""REVLib's own SPARK logs (.revlog), read with the standard library.

REVLib 2026's StatusLogger starts by itself when the robot code creates its first REV device, and
writes every SPARK's status frames to ``/home/lvuser/logs/`` (``/u/logs/`` with a USB stick; on a 2027
SystemCore ``/home/systemcore/logs/``, not yet seen with REVLib 2027) as
``REV_<date>_<time>.revlog``; only ``StatusLogger.disableAutoLogging()`` stops it
(docs.revrobotics.com/revlib/logs). So a robot that logs nothing itself, through AdvantageKit or
otherwise, still has each drive motor's applied output, bus voltage and velocity: what passive
feedforward tuning needs and YAGSL's NetworkTables never publish.

The layout follows REV's own converter, @rev-robotics/revlog-converter 2.0.0
(github.com/REVrobotics/node-revlog-converter, BSD-3-Clause, dist/lib/revlogParser.js and
resources/spark.public.dbc):

- Records: one bitfield byte (bits 0-1: entry id length - 1; bits 2-3: payload size length - 1),
  then the entry id and the payload size, little-endian, then the payload.
- Version 1 (no header): record 1 is firmware, ``{u32 message id, 6 bytes}`` each; record 2 is
  periodic frames, ``{u32 time ms, u32 message id, 8 data bytes}`` each.
- Version 2 (the first record is 3, a "REVLOG" header with major and minor): 4 bus names, 5
  firmware, 6 frames ``{u64 base time us, u8 bus, then {u16 time offset us, u32 message id, u8 n,
  n bytes}...}``, 7 robot state, 8 match info, 9 logger events, 10 dropped frames.
- A message id holds the device number (bits 0-5), the frame number (bits 6-9), the manufacturer
  (bits 16-23, REV is 5) and the device type (bits 24-28, a motor controller is 2).

From a SPARK it keeps STATUS_0 (applied output as a fraction of the bus voltage, bus voltage,
current, motor temperature), STATUS_1 (faults and warnings) and STATUS_2 (the primary encoder's
velocity and position, in whatever units the code's conversion factors set: YAGSL's drive motors
report meters per second and meters).
"""

from __future__ import annotations

import math
import struct

REV = 5
MOTOR_CONTROLLER = 2

# STATUS_0 scaling, from spark.public.dbc.
APPLIED = 0.00003082369457075716   # int16 -> fraction of bus voltage, -1..1
BUS_V = 0.0073260073260073         # 12 bits -> volts
AMPS = 0.0366300366300366          # 12 bits -> amps
FAULTS = ("OTHER", "MOTOR_TYPE", "SENSOR", "CAN", "TEMPERATURE", "DRV", "ESC_EEPROM", "FIRMWARE")
WARNINGS = ("BROWNOUT", "OVERCURRENT", "ESC_EEPROM", "EXT_EEPROM", "SENSOR", "STALL", "HAS_RESET")
PERIOD_BLOCK = 50                  # frames a block: a SPARK's expected spacing is found block by block


class RevlogError(ValueError):
    pass


def _bits(data, start, length, signed=False):
    raw = (int.from_bytes(bytes(data[:8]).ljust(8, b"\0"), "little") >> start) & ((1 << length) - 1)
    if signed and raw >> (length - 1):
        raw -= 1 << length
    return raw


class Spark:
    """One SPARK's series. Times are seconds from the log's own clock."""

    def __init__(self, can_id, bus=0):
        self.can_id, self.bus = can_id, bus
        self.firmware = None
        self.t0, self.applied, self.bus_v, self.amps, self.temp_c = [], [], [], [], []
        self.t2, self.velocity, self.position = [], [], []
        self.faults, self.warnings = set(), set()   # every one seen in the log
        self.events, self._on = [], None            # (t, "fault" or "warning", name) as each one starts

    def volts(self):
        """Applied voltage (applied output x bus voltage) at each STATUS_0 time."""
        return [a * v for a, v in zip(self.applied, self.bus_v)]

    def to_json(self):
        return {"can_id": self.can_id, "bus": self.bus, "firmware": self.firmware,
                "status0": len(self.t0), "status2": len(self.t2),
                "faults": sorted(self.faults), "warnings": sorted(self.warnings)}


class Revlog:
    def __init__(self):
        self.version = 0
        self.minor = 0
        self.buses = {}
        self.sparks = {}        # (bus, can id) -> Spark
        self.enabled = []       # (t, bool), version 2 only
        self.dropped = 0        # frames the logger couldn't keep up with, version 2 only
        self.other_devices = 0  # frames from REV devices that aren't SPARKs (Servo Hub, encoders)

    def spark(self, can_id, bus=None):
        """The SPARK with this CAN ID (on any bus when ``bus`` is None), or None."""
        for (b, i), s in self.sparks.items():
            if i == can_id and (bus is None or b == bus):
                return s
        return None

    def _frame(self, bus, msg_id, data, t):
        if (msg_id >> 16) & 0xFF != REV or (msg_id >> 24) & 0x1F != MOTOR_CONTROLLER:
            self.other_devices += 1
            return
        key = (bus, msg_id & 0x3F)
        s = self.sparks.get(key) or self.sparks.setdefault(key, Spark(key[1], bus))
        frame = (msg_id >> 6) & 0xF
        if frame == 0:
            s.t0.append(t)
            s.applied.append(_bits(data, 0, 16, True) * APPLIED)
            s.bus_v.append(_bits(data, 16, 12) * BUS_V)
            s.amps.append(_bits(data, 28, 12) * AMPS)
            s.temp_c.append(_bits(data, 40, 8))
        elif frame == 1:
            faults = {n for k, n in enumerate(FAULTS) if _bits(data, k, 1)}
            warnings = {n for k, n in enumerate(WARNINGS) if _bits(data, 16 + k, 1)}
            s.faults |= faults
            s.warnings |= warnings
            on = {("fault", n) for n in faults} | {("warning", n) for n in warnings}
            if s._on is not None:       # what was already up when the log began isn't this log's
                s.events += [(t, kind, n) for kind, n in sorted(on - s._on)]
            s._on = on
        elif frame == 2:
            d = bytes(data[:8]).ljust(8, b"\0")
            v, p = struct.unpack("<ff", d)
            s.t2.append(t)
            s.velocity.append(v)
            s.position.append(p)

    def _firmware(self, bus, msg_id, data):
        if (msg_id >> 16) & 0xFF != REV or (msg_id >> 24) & 0x1F != MOTOR_CONTROLLER or len(data) < 4:
            return
        key = (bus, msg_id & 0x3F)
        s = self.sparks.get(key) or self.sparks.setdefault(key, Spark(key[1], bus))
        s.firmware = f"{data[0]}.{data[1]}.{int.from_bytes(data[2:4], 'big')}"

    def _record(self, rid, p):
        if self.version == 0:
            self.version = 2 if rid == 3 else 1
        if self.version == 1:
            if rid == 1:
                for k in range(0, len(p) - 9, 10):
                    self._firmware(0, int.from_bytes(p[k:k + 4], "little"), p[k + 4:k + 10])
            elif rid == 2:
                for k in range(0, len(p) - 15, 16):
                    ms, mid = struct.unpack_from("<II", p, k)
                    self._frame(0, mid, p[k + 8:k + 16], ms / 1000.0)
            return
        if rid == 3:
            if len(p) < 8 or p[:6] != b"REVLOG":
                raise RevlogError("not a REVLOG file: its header is damaged")
            self.version, self.minor = p[6], p[7]
            if self.version > 2:
                raise RevlogError(f"REVLOG format {self.version}.{self.minor} is newer than this reader (2)")
        elif rid == 4:
            k = 0
            while k + 2 <= len(p):
                n = p[k + 1]
                self.buses[p[k]] = bytes(p[k + 2:k + 2 + n]).decode("utf-8", "replace")
                k += 2 + n
        elif rid == 5:
            k = 0
            while k + 6 <= len(p):
                bus, mid, n = p[k], int.from_bytes(p[k + 1:k + 5], "little"), p[k + 5]
                if k + 6 + n > len(p):
                    break
                self._firmware(bus, mid, p[k + 6:k + 6 + n])
                k += 6 + n
        elif rid == 6 and len(p) >= 9:
            base, bus = struct.unpack_from("<QB", p, 0)
            k = 9
            while k + 7 <= len(p):
                off, mid, n = struct.unpack_from("<HIB", p, k)
                if k + 7 + n > len(p):
                    break
                self._frame(bus, mid, p[k + 7:k + 7 + n], (base + off) / 1e6)
                k += 7 + n
        elif rid == 7 and len(p) >= 16:
            t, word = struct.unpack_from("<QQ", p, 0)
            on = bool((word >> 58) & 1)
            if not self.enabled or self.enabled[-1][1] != on:
                self.enabled.append((t / 1e6, on))
        elif rid == 10 and len(p) >= 8:
            for k in range(8, len(p) - 5, 6):
                if p[k + 1] == 1:   # stream overflow
                    self.dropped += int.from_bytes(p[k + 2:k + 6], "little")

    def clock_problem(self):
        """Why this log's own clock can't be trusted, or None. A SPARK sends STATUS_0 every 10-20 ms
        and the logger writes its frames in order, so a log whose frames sit seconds apart or run
        backwards has a broken clock: REVLib 2027 alpha on Systemcore wrote times about a million
        times too large that wrapped around (wpilibsuite/SystemcoreTesting #398). Timing is all a
        feedforward fit has, so nothing is fitted from such a log."""
        gaps, back = [], 0
        for s in self.sparks.values():
            d = [b - a for a, b in zip(s.t0, s.t0[1:])]
            gaps += [x for x in d if x > 0]
            back += sum(1 for x in d if x < -0.001)
        if not gaps:
            return None
        gaps.sort()
        typical = gaps[len(gaps) // 2]
        if typical > 1.0 or back:
            return (f"This log's clock is broken: its SPARKs' frames are {typical:,.0f} s apart (they are sent "
                    f"every 10-20 ms)" + (f" and its times run backwards {back} times" if back else "")
                    + ". REVLib 2027's preview logger on Systemcore writes such times; a fit needs real timing, "
                    "so nothing is fitted from it. Use a log from REVLib 2026 on the roboRIO.")
        return None

    def frame_gaps(self):
        """Decision 427: each SPARK's missing STATUS_0 frames, ``{(bus, CAN ID): {"period_s", "frames",
        "first", "last", "missed", "gaps": [(start, end, frames missing)]}}``, times on this log's clock.

        A SPARK sends STATUS_0 on its own timer whether or not anything asks, and the log gives each
        frame a time (to a millisecond in format 1, a microsecond in format 2; taken here as when the
        roboRIO received it, which REV does not document). So a stretch with none is a stretch the
        roboRIO did not hear that controller: REVLib itself only calls a controller gone after about
        half a second of it.
        The expected spacing is the SPARK's own: the middle spacing of the frames around the gap (blocks
        of PERIOD_BLOCK, and the slowest of a block and its two neighbors, so robot code that changes a
        frame period at startup is not read as gaps). A spacing counts as ``n`` frames missing when it is
        ``n + 1`` periods long, give or take a quarter of one.

        What this cannot tell: why the frame did not arrive (the wire, the controller's power, a full
        bus, or the roboRIO or the logger pausing: :mod:`framegaps` compares the SPARKs to narrow that
        down); and anything about devices that are not SPARKs. A SPARK with too few frames to know its
        period, or frames stamped in bursts (under 1 ms apart), is left out."""
        out = {}
        for key, s in sorted(self.sparks.items()):
            t = s.t0
            if len(t) < 2 * PERIOD_BLOCK:
                continue
            d = [b - a for a, b in zip(t, t[1:])]
            ordered = sorted(x for x in d if x > 0)
            if not ordered:
                continue
            period = ordered[len(ordered) // 2]
            if not 0.001 <= period <= 1.0:
                continue
            blocks = []
            for k in range(0, len(d), PERIOD_BLOCK):
                part = sorted(d[k:k + PERIOD_BLOCK])
                if len(part) < PERIOD_BLOCK // 2 and blocks:
                    break       # a short tail takes the block before it
                blocks.append(part[len(part) // 2])
            missed, gaps = 0, []
            for i, x in enumerate(d):
                j = min(i // PERIOD_BLOCK, len(blocks) - 1)
                if x < 1.75 * blocks[j]:
                    continue
                expected = max(blocks[max(0, j - 1):j + 2])
                n = int(x / expected + 0.25) - 1 if expected > 0 else 0
                if n >= 1:
                    missed += n
                    gaps.append((t[i], t[i + 1], n))
            out[key] = {"period_s": period, "frames": len(t), "first": t[0], "last": t[-1], "missed": missed,
                        "gaps": gaps}
        return out

    def summary(self):
        return {"version": self.version, "buses": self.buses, "dropped_frames": self.dropped,
                "clock_problem": self.clock_problem(),
                "sparks": [s.to_json() for _, s in sorted(self.sparks.items())]}


def read(path_or_bytes):
    """Reads a .revlog (a path or its bytes). Raises RevlogError when it isn't one."""
    if isinstance(path_or_bytes, (bytes, bytearray, memoryview)):
        data = bytes(path_or_bytes)
    else:
        with open(path_or_bytes, "rb") as fh:
            data = fh.read()
    log, k, records = Revlog(), 0, 0
    while k < len(data):
        bf = data[k]
        il, sl = (bf & 3) + 1, ((bf >> 2) & 3) + 1
        if k + 1 + il + sl > len(data):
            break   # a record cut short at the end: the robot lost power mid-write
        rid = int.from_bytes(data[k + 1:k + 1 + il], "little")
        size = int.from_bytes(data[k + 1 + il:k + 1 + il + sl], "little")
        start = k + 1 + il + sl
        if size > 5 * 1024 * 1024:
            raise RevlogError(f"not a REVLOG file: a record says it is {size} bytes")
        if start + size > len(data):
            break
        log._record(rid, data[start:start + size])
        records += 1
        k = start + size
    if not records:
        raise RevlogError("no records: not a REVLOG file, or empty")
    return log


# ---------------------------------------------------------------- writing, for tests and fixtures

def _rec(rid, payload):
    il = max(1, (rid.bit_length() + 7) // 8)
    sl = max(1, (len(payload).bit_length() + 7) // 8)
    return bytes([(il - 1) | ((sl - 1) << 2)]) + rid.to_bytes(il, "little") + len(payload).to_bytes(sl, "little") + payload


def message_id(can_id, frame):
    """A SPARK status frame's CAN message id (STATUS_0 for CAN ID 3 is 0x0205B803)."""
    return (MOTOR_CONTROLLER << 24) | (REV << 16) | (46 << 10) | (frame << 6) | can_id


def status0(applied, bus_v, amps=0.0, temp_c=25):
    a = max(-32768, min(32767, round(applied / APPLIED))) & 0xFFFF
    raw = a | (min(4095, round(bus_v / BUS_V)) << 16) | (min(4095, round(amps / AMPS)) << 28) | (int(temp_c) << 40)
    return raw.to_bytes(8, "little")


def status2(velocity, position):
    return struct.pack("<ff", velocity, position)


def write_v1(frames, firmware=()):
    """``frames``: (t seconds, can id, frame number, 8 bytes); ``firmware``: (can id, 6 bytes)."""
    out = b""
    if firmware:
        out += _rec(1, b"".join(struct.pack("<I", message_id(i, 0)) + bytes(fw) for i, fw in firmware))
    for k in range(0, len(frames), 200):
        out += _rec(2, b"".join(struct.pack("<II", round(t * 1000), message_id(i, f)) + bytes(d)
                                for t, i, f, d in frames[k:k + 200]))
    return out


def write_v2(frames, bus=0, bus_name="rio", enabled_at=None):
    """Version 2: one frames record per 50 ms, offsets from its base time in microseconds."""
    out = _rec(3, b"REVLOG" + bytes([2, 0]) + struct.pack("<Q", 0))
    out += _rec(4, bytes([bus, len(bus_name)]) + bus_name.encode())
    if enabled_at is not None:
        out += _rec(7, struct.pack("<QQ", round(enabled_at * 1e6), 1 << 58))
    groups = {}
    for t, i, f, d in frames:
        groups.setdefault(int(t * 20), []).append((t, i, f, d))
    for g in sorted(groups):
        base = g * 50000
        body = struct.pack("<QB", base, bus)
        for t, i, f, d in groups[g]:
            body += struct.pack("<HIB", round(t * 1e6) - base, message_id(i, f), len(d)) + bytes(d)
        out += _rec(6, body)
    return out


# ---------------------------------------------------------------- for tuning from logged driving

RPM_IF_OVER = 2.5   # a drive "speed" this many times the module's top speed is motor rpm, not m/s


def drive_ids(project):
    """``{CAN ID: module name}`` for the drive motors, from the robot's YAGSL module files."""
    out = {}
    for cid, users in project.can_ids().items():
        for u in users:
            if u.endswith(" drive"):
                out[cid] = u[:-len(" drive")]
    return out


def _volts_between(s):
    """The volts that drove the wheel from each velocity frame to the next, keyed at the first.

    A SPARK sends its frames on its own clock, out of step with the robot's loop: the volts last
    reported at a velocity frame can be a loop old for much of the stretch that follows (kA came
    out 11% high that way). The mean of the volts it reported over the stretch is what the wheel saw."""
    import bisect
    volts, out = s.volts(), []
    for k, t in enumerate(s.t2):
        end = s.t2[k + 1] if k + 1 < len(s.t2) else None
        lo = bisect.bisect_right(s.t0, t)
        hi = bisect.bisect_right(s.t0, end) if end is not None else lo
        if hi > lo:
            out.append((t, sum(volts[lo:hi]) / (hi - lo)))
        elif lo:
            out.append((t, volts[lo - 1]))
    return out


def to_series(log, project=None, drives=None):
    """The log as the ``{key: [(seconds, value)]}`` series :mod:`passivetune` reads, under
    AdvantageKit's names: each drive motor's ``AppliedVolts`` and its wheel speed (``Mps``), the
    loops at the drive SPARKs' velocity frames, and enabled (format 1 has no robot state, so the
    whole log counts and the volts say when it drove). ``drives`` (``{CAN ID: module}``) comes from
    the project's module files when not given.

    Velocity is in whatever units the code's conversion factor set: YAGSL's drive is meters per
    second. A robot whose drive SPARK reports rpm (speeds far past the module's top speed) is
    converted through the project's gear ratio and wheel."""
    from . import logsummary as L
    if drives is None:
        if project is None:
            raise RevlogError("pick the robot first: its module files say which SPARK drives which wheel")
        drives = drive_ids(project)
    out = L.Series()
    out.source = "revlog"
    out.revlog = log.summary()
    out.clock_problem = out.revlog["clock_problem"]
    found = {}
    for cid, name in drives.items():
        s = log.spark(cid)
        if s is not None and s.t0:
            found[name] = s
    out.missing = sorted(set(drives.values()) - set(found))
    out.drive_ids = {name: cid for cid, name in drives.items()}
    out.log_ids = sorted({i for _, i in log.sparks})
    if not found:
        return out
    top = per_rpm = None
    if project is not None:
        try:
            top = project.max_module_speed()
            per_rpm = math.pi * project.wheel_d_in() * 0.0254 / 60.0 / project.drive_gear()
        except (AttributeError, KeyError, TypeError, ValueError, ZeroDivisionError):
            pass
    fastest = max((abs(v) for s in found.values() for v in s.velocity), default=0.0)
    scale = 1.0
    if top and per_rpm and fastest > RPM_IF_OVER * top:
        scale = per_rpm
        out.velocity_units = "rpm"
    for name, s in found.items():
        out[f"/RealOutputs/Motors/{name} drive/AppliedVolts"] = _volts_between(s)
        out[f"/RealOutputs/Motors/{name} drive/Mps"] = [(t, v * scale) for t, v in zip(s.t2, s.velocity)]
    first = min(found.values(), key=lambda s: -len(s.t2))
    out["/Timestamp"] = [(t, t) for t in first.t2]
    t_start = min(s.t0[0] for s in found.values())
    out["/DriverStation/Enabled"] = ([(t, on) for t, on in log.enabled] if log.enabled
                                     else [(t_start, True)])
    return out
