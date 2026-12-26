"""The Driver Station's own logs: what the link to the robot did, 50 times a second.

The Driver Station writes two files a session in ``C:\\Users\\Public\\Documents\\FRC\\Log Files``
(newer versions in its ``DSLogs`` folder), named by the local time the session began, e.g.
``2026_10_17 10_05_33 Sat.dslog`` and ``.dsevents``. Read here as AdvantageScope reads them (Littleton
Robotics, BSD license: github.com/Mechanical-Advantage/AdvantageScope, src/hub/dataSources/dslog),
version 4, big-endian:

* Both start with a 20-byte header: the version (int32), then a LabVIEW time (int64 seconds since
  1904 and a uint64 fraction).
* A ``.dslog`` record every 20 ms: trip time (uint8 x 0.5 ms), packet loss (int8 x 4 %), battery
  (uint16 / 256 V), roboRIO CPU (uint8 x 0.5 %), a status byte whose bits are set when *off* (7
  brownout, 6 watchdog, 5 DS teleop, 3 DS disabled, 2 robot teleop, 1 robot auto, 0 robot disabled),
  CAN use (uint8 x 0.5 %), Wi-Fi dB (uint8 x 0.5), Wi-Fi Mb (uint16 / 256); then a 4-byte
  power-distribution header whose last byte is the length of what follows (33 for a REV PDH, 25 for
  a CTRE PDP, else nothing).
* A ``.dsevents`` entry: a LabVIEW time, an int32 length, then that much text, tagged
  (``<message>``, ``<details>``, ``<Code>`` ...). Among them the Driver Station's own "Ping Results",
  which say which link (DS radio .4, robot radio .1, roboRIO .2) answered.

A gap is a run of records where the robot reports no mode at all (not disabled, teleop or auto)
between the first and last time it was heard. That is read from the records, not stated by the
format's sources, and real sessions were the check on it (48 of them, December 2026): most gaps are
not a dropped link. In 850 of 988 the roboRIO's battery, CPU and CAN numbers kept changing, so the
Driver Station was still hearing it; the robot program had stopped reporting, which is a stuck loop.
So a gap is a dropped link only when nothing new arrived in it (:func:`_gap_kind`).

That is NI's Driver Station (2026 and before, a roboRIO). The FIRST Driver Station (2027,
SystemCore) writes ``*FIRST_DS*.wpilog`` files instead: read further down, into the same summary,
with what that format doesn't have said in the checks (see "the FIRST Driver Station" below).
"""

from __future__ import annotations

import glob
import os
import re
import struct
from collections import Counter

from . import battery, wpilog

LOG_DIRS = [os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "FRC", "Log Files"),
            os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "FRC", "Log Files", "DSLogs")]
LV_EPOCH = -2082844800          # 1904-01-01 00:00 UTC, in unix seconds
PERIOD = 0.02
GROUP = "Driver Station log"
MIN_DROP = 3                    # records (60 ms): shorter gaps are a lost packet or two, not a drop
STILL_DROP = 6                  # records (120 ms): nothing new for this long is a drop without a lost packet
RHYTHM_MIN = 5                  # stalls this often the same time apart are a rhythm, not chance
RHYTHM_SHARE = 0.05             # ... and at least this share of the session's stalls
TRACE_NEAR_S = 1.0              # the robot's own overrun report this close to a stall is about that stall
DISK_LOW_MB = 50                # REVLib's status logger deletes its oldest logs under this (its own message)
LOSS_NEAR = 5                   # records (0.1 s) each side of a gap where a lost packet counts toward a drop
LINK_BEFORE = 50                # records (1 s): what the log said just before a drop (decision 436)
# Decision 474: a stall this long before to this long after a Sloth Tune test started, or ended, is the
# test's own (it sets the motor controllers' signal speeds, and the loop waits for each one). Seen in the
# real sessions: 115 of 517 enabled stalls within 0.5 s after a start, 128 between 7 and 8 s after it,
# where a steering step test records for 7.70 s and a drive step test for 6.20 s.
TEST_START_S = (-1.0, 2.0)
TEST_END_S = (-0.5, 3.0)


def _lv_time(data, at):
    secs, frac = struct.unpack_from(">qQ", data, at)
    return LV_EPOCH + secs + frac / 2 ** 64


def read_dslog(data):
    """``{"version", "start", "trip_ms", "loss", "volts", "cpu", "can", "wifi_db", "wifi_mb",
    "brownout", "watchdog", "connected", "enabled", "auto", "pdh_amps"}``: one list each, a value per
    20 ms. ``auto``: enabled in autonomous (enabled and not ``auto`` is teleop).
    ``pdh_amps``: a REV PDH's 24 channel currents in amps, or None (AdvantageScope's DSLogReader.ts)."""
    version = struct.unpack_from(">i", data, 0)[0]
    if version != 4:
        raise ValueError(f"Driver Station log version {version}; this reads version 4")
    out = {k: [] for k in ("trip_ms", "loss", "volts", "cpu", "can", "wifi_db", "wifi_mb", "brownout", "watchdog",
                           "connected", "enabled", "auto", "pdh_amps")}
    out.update(version=version, start=_lv_time(data, 4))
    pos, last_v = 20, 0.0
    while pos + 14 <= len(data):
        trip, loss, volts, cpu, mask, can, db, mb = struct.unpack_from(">BbHBBBBH", data, pos)
        v = volts / 256
        if v > 20:              # a spike at the very end of some logs
            v = last_v
        last_v = v
        off = lambda bit: not (mask >> bit) & 1  # noqa: E731 - a bit set means the flag is off
        teleop, auto, disabled = off(2), off(1), off(0)
        out["trip_ms"].append(trip * 0.5)
        out["loss"].append(min(max(loss * 4 * 0.01, 0.0), 1.0))
        out["volts"].append(v)
        out["cpu"].append(cpu * 0.5 * 0.01)
        out["can"].append(can * 0.5 * 0.01)
        out["wifi_db"].append(db * 0.5)
        out["wifi_mb"].append(mb / 256)
        out["brownout"].append(off(7))
        out["watchdog"].append(off(6))
        out["connected"].append(teleop or auto or disabled)
        out["enabled"].append((teleop or auto) and not disabled)
        out["auto"].append(auto and not disabled)
        n = data[pos + 13]
        out["pdh_amps"].append(_pdh_amps(data[pos + 15:pos + 46]) if n == 33 and pos + 47 <= len(data) else None)
        pos += 14 + (n if n in (25, 33) else 0)
    return out


def _pdh_amps(b):
    """24 channels from a REV PDH's 31 bytes: three 10-bit eighths of an amp to a 32-bit word for the
    first twenty, then four bytes of sixteenths."""
    words = struct.unpack_from("<7I", b.ljust(31, b"\0"), 0)
    return [((words[i // 3] >> (10 * (i % 3))) & 1023) / 8 for i in range(20)] + [x / 16 for x in b[27:31]]


_TAGS = re.compile(r"<(TagVersion|time|count|flags|Code|location|stack)>[^<]*")


def start_of(path):
    """When a .dslog session started, unix seconds, from its first 20 bytes; None when it can't be read."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(20)
        return _lv_time(head, 4) if len(head) == 20 else None
    except (OSError, struct.error):
        return None


def read_dsevents(data):
    """``[(seconds into the session, text)]``, the tags the Driver Station wraps them in removed."""
    version = struct.unpack_from(">i", data, 0)[0]
    if version != 4:
        raise ValueError(f"Driver Station events version {version}; this reads version 4")
    start = _lv_time(data, 4)
    pos, out = 20, []
    while pos + 20 <= len(data):
        t = _lv_time(data, pos)
        (length,) = struct.unpack_from(">i", data, pos + 16)
        pos += 20
        text = data[pos:pos + length].decode("utf-8", errors="replace")
        pos += length
        text = _TAGS.sub("", text).replace("<message> ", "").replace("<details> ", "").strip()
        out.append((t - start, text))
    return out


def find_logs(dirs=None):
    """This laptop's Driver Station sessions, newest first: ``[(dslog path, dsevents path or None)]``."""
    found = []
    for d in dirs or LOG_DIRS:
        found += glob.glob(os.path.join(d, "*.dslog"))
    found = sorted(set(found), key=os.path.basename, reverse=True)
    return [(f, f[:-6] + ".dsevents" if os.path.exists(f[:-6] + ".dsevents") else None) for f in found]


def _pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def _runs(flags, min_len=1):
    """``[(start, length)]`` of each run of True."""
    out, start = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if i - start >= min_len:
                out.append((start, i - start))
            start = None
    return out


def _spread(vals):
    """A reading through a session: ``{"mid", "low", "high", "first", "last"}`` (``first`` and ``last``:
    the middle of the first and of the last third, so one that fell shows), or None with nothing recorded."""
    if not vals:
        return None
    k = max(1, len(vals) // 3)
    mid = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
    return {"mid": mid(vals), "low": min(vals), "high": max(vals), "first": mid(vals[:k]), "last": mid(vals[-k:])}


def _gap_kind(log, i, n, first, last):
    """What a gap of ``n`` records from ``i`` with no mode reported was: ``"drop"`` (nothing new came
    from the robot: the link), ``"stall"`` (the roboRIO's battery, CPU or CAN numbers went on changing,
    so the Driver Station still heard it and the robot program had stopped reporting: a stuck loop) or
    None (too short to tell).

    With the robot answering normally, three records in a row hold identical numbers 7% of the time (the
    same 48 sessions), so a short gap with nothing new is a drop only when a packet was lost in it or
    within LOSS_NEAR records of it; from STILL_DROP records it is one without that."""
    inside = range(i, i + n)
    if any(len({round(log[k][j], 3) for j in inside}) > 1 for k in ("volts", "cpu", "can")):
        return "stall"
    if n >= STILL_DROP:
        return "drop"
    near = range(max(first, i - LOSS_NEAR), min(last + 1, i + n + LOSS_NEAR))
    return "drop" if any(log["loss"][j] > 0 for j in near) else None


def test_windows():
    """When each test Sloth Tune ran on a robot started and ended, ``[(start, end, test)]`` in unix
    seconds (runs.test_windows); none when the saved runs can't be read."""
    try:
        from . import runs
        return runs.test_windows()
    except Exception:  # noqa: BLE001 - no runs to read is no tests known
        return []


# What the page calls each test that moves a wheel (web/app.js TEST_NAME; a test holds the two together).
TEST_NAMES = {"steer_step": "Steering", "drive_step": "Drive speed", "drive_ff": "Feedforward", "slip": "Slip current",
              "spin": "Spin", "straight": "Straight line", "maneuver": "Accuracy maneuver", "spin_ff": "Spin feedforward",
              "moi": "Moment of inertia", "drive_backlash": "Drive backlash"}


def test_name(test):
    """A test's name as the page says it, or its id in plain words."""
    return TEST_NAMES.get(test) or str(test or "test").replace("_", " ")


def _test_edge(t, tests):
    """``"start"`` or ``"end"`` when a stall ``t`` seconds into the session came as a test began or
    ended (``tests``: ``[(start, end)]`` on the session's clock), else None."""
    for a, b in tests:
        if a + TEST_START_S[0] <= t <= a + TEST_START_S[1]:
            return "start"
        if b + TEST_END_S[0] <= t <= b + TEST_END_S[1]:
            return "end"
    return None


def test_stall_words(stalls):
    """What to say about the stalls that were Sloth Tune's own tests, "" without any (``stalls``: a
    summary's, or :func:`link`'s)."""
    n = sum(1 for x in stalls or [] if x.get("test") and x.get("while_enabled", x.get("enabled")))
    if not n:
        return ""
    return (f"{n} more came as a Sloth Tune test started or ended, and are not counted: a test changes how "
            "fast the motor controllers report, and the loop waits for each one. That is expected, and it "
            "does not happen in a match.")


def link(log, offset=0.0, tests=None):
    """Decision 436: the link as the Driver Station recorded it, on another log's clock (``offset``
    seconds added). ``{"drops": [{"t", "s", "enabled", "volts", "signal", "mbit"}], "stalls": [{"t", "s",
    "enabled"}], "signal", "mbit"}``: each drop (MIN_DROP records or more with nothing from the robot,
    between the first and the last time it was heard) with what the log said in the second before it: the
    battery's lowest voltage, and the middle Wi-Fi signal and bit rate; each stall (the robot program
    stopped reporting while the roboRIO was still heard, :func:`_gap_kind`); then the signal and the bit
    rate through the whole session (:func:`_spread`).

    The Wi-Fi numbers are reported as logged, never judged: no limit for them is documented, nor the
    scale of the signal number, and many sessions record zeros (left out; None when that is all there is).
    The voltage is the last the Driver Station heard, so a dip in the instant the link went is not in it.

    Decision 474: ``tests`` is when Sloth Tune's own tests ran (``[(start, end, ...)]``, unix seconds).
    A stall that came as one started or ended also has ``"test": "start"`` or ``"end"``."""
    conn = log["connected"]
    began = float(log.get("start") or 0.0)
    rel = [(w[0] - began, w[1] - began) for w in tests or () if w[1] - began > -10 and w[0] - began < len(conn) * PERIOD + 10]
    heard = [i for i, c in enumerate(conn) if c]
    if not heard:
        return {"drops": [], "stalls": [], "signal": None, "mbit": None}
    first, last = heard[0], heard[-1]
    on = [i for i in range(first, last + 1) if conn[i]]
    mid = lambda xs: sorted(xs)[len(xs) // 2] if xs else None  # noqa: E731
    drops, stalls = [], []
    for s, n in _runs([not c for c in conn[first:last + 1]], MIN_DROP):
        i = first + s
        kind = _gap_kind(log, i, n, first, last)
        if kind == "stall":
            stalls.append({"t": round(i * PERIOD + offset, 2), "s": round(n * PERIOD, 2),
                           "enabled": bool(i > 0 and log["enabled"][i - 1])})
            edge = _test_edge(i * PERIOD, rel)
            if edge:
                stalls[-1]["test"] = edge
        if kind != "drop":
            continue
        before = [j for j in range(max(first, i - LINK_BEFORE), i) if conn[j]]
        volts = [log["volts"][j] for j in before if log["volts"][j] > 0]
        drops.append({"t": round(i * PERIOD + offset, 2), "s": round(n * PERIOD, 2),
                      "enabled": bool(i > 0 and log["enabled"][i - 1]),
                      "volts": round(min(volts), 2) if volts else None,
                      "signal": mid([log["wifi_db"][j] for j in before if log["wifi_db"][j] > 0]),
                      "mbit": mid([log["wifi_mb"][j] for j in before if log["wifi_mb"][j] > 0])})
    return {"drops": drops, "stalls": stalls,
            "signal": _spread([log["wifi_db"][i] for i in on if log["wifi_db"][i] > 0]),
            "mbit": _spread([log["wifi_mb"][i] for i in on if log["wifi_mb"][i] > 0])}


_PING = re.compile(r"([A-Za-z][\w ]*?)(?:\((\.\d+)\))?-(GOOD|bad)", re.I)
_STEP = re.compile(r"([A-Za-z_][\w.$ ]*\(\)): ([0-9.]+)s")
_LOOP_STEP = re.compile(r"^(\w+(Periodic|Init|Exit)|SmartDashboard\.updateValues|LiveWindow\.updateValues"
                        r"|Shuffleboard\.update)\(\)$")
_DISK = re.compile(r"Disk Free ([0-9.]+) MB")
_ROBOT_NET = re.compile(r"(?<![\d.])10\.(\d{1,3})\.(\d{1,2})\.\d{1,3}(?![\d.])")
# The robot library's own line for a frozen loop (LoopFreeze.java's FORMAT; a test holds the two together).
_FROZE = re.compile(r"The robot loop froze for (\d+) ms \((\d+) times? since the last report\)\. Sloth Tune's "
                    r"part: (\d+) ms, most in ([A-Za-z ]+) \((\d+) ms\)\. Garbage collection: (\d+) ms\.")


def _library_timing(events):
    """What Sloth Tune's robot library said about its frozen loops (LoopFreeze.java), or None: ``reports``,
    and typically ``loop_ms`` (the whole loop), ``own_ms`` (Sloth Tune's own call), ``part`` and ``part_ms``
    (its slowest part) and ``gc_ms`` (Java's garbage collector); ``blame`` is which of the three took the
    loop's extra time: "garbage collection", "Sloth Tune's <part>", or "the robot's other code"."""
    said = {}
    for t, text in events:
        m = _FROZE.search(text or "")
        if m:       # the Driver Station keeps a warning twice, with and without where it came from
            said[(round(t), m.groups())] = m.groups()
    if not said:
        return None
    rows = list(said.values())
    part = Counter(r[3].strip() for r in rows).most_common(1)[0][0]

    def mid(i, only=None):
        return round(_pct([int(r[i]) for r in rows if only is None or r[3].strip() == only], 0.5))
    loop_ms, own_ms, gc_ms = mid(0), mid(2), mid(5)
    extra = max(loop_ms - 1000 * PERIOD, 1.0)
    blame = ("garbage collection" if gc_ms >= extra / 2 else f"Sloth Tune's {part}" if own_ms >= extra / 2
             else "the robot's other code")
    return {"reports": len(rows), "loop_ms": loop_ms, "own_ms": own_ms, "part": part, "part_ms": mid(4, part),
            "gc_ms": gc_ms, "blame": blame}


def _rhythm(stalls):
    """The time apart that a session's stalls while enabled keep coming back at, ``{"period_s", "count"}``,
    or None. RHYTHM_MIN or more of them the same time apart, to a record or two, is a rhythm: something
    on a timer, or the two ends of a test that always records as long.
    Seen in real sessions: stalls 7.70 s apart on two days, which no loose cable does. They turned out to
    be the start and the end of Sloth Tune's own steering step tests (decision 474, :func:`_name_rhythm`)."""
    ts = [x["t"] for x in stalls if x["enabled"]]
    apart = Counter(round((b - a) / PERIOD) for a, b in zip(ts, ts[1:]) if 1.0 <= b - a <= 60.0)
    best, n = None, 0
    for k in apart:
        c = sum(apart[j] for j in range(k - 2, k + 3))
        if c > n:
            best, n = k, c
    if n < RHYTHM_MIN or n < RHYTHM_SHARE * len(ts):
        return None
    return {"period_s": round(sum(j * apart[j] for j in range(best - 2, best + 3)) / n * PERIOD, 2), "count": n}


RHYTHM_TEST_S = 0.2             # a rhythm this close to how long a test records is that test's


def _name_rhythm(clues, tests):
    """Decision 474: when the stalls' rhythm is how long one of Sloth Tune's tests records (the middle
    length of that test's saved runs, three or more), the rhythm also has ``"test"``, its name: a stall as
    a test starts and another as it ends, from tests whose runs were not saved. ``clues`` is returned."""
    r = (clues or {}).get("rhythm")
    if not r:
        return clues
    lengths = {}
    for w in tests or ():
        if len(w) > 2 and w[2]:
            lengths.setdefault(w[2], []).append(w[1] - w[0])
    for name, xs in sorted(lengths.items()):
        if len(xs) >= 3 and abs(sorted(xs)[len(xs) // 2] - r["period_s"]) <= RHYTHM_TEST_S:
            r["test"] = name
            break
    return clues


def _stall_clues(stalls, events):
    """What else a session says about its stalls while enabled, or None without any: ``rhythm``
    (:func:`_rhythm`), and from the robot's own loop-overrun reports within TRACE_NEAR_S of a stall,
    ``traced`` (how many stalls have one), ``step`` (the robot loop's slowest step and its typical time,
    ``{"name", "ms"}``) and ``scheduler`` (the command scheduler's slowest step, when its own report came
    with half of the traced stalls or more; None means the time went in the loop outside the scheduler).
    ``library``: what Sloth Tune's robot library timed (:func:`_library_timing`), which names the cause."""
    on = [x for x in stalls if x["enabled"]]
    if not on:
        return None
    traces = [(t, _STEP.findall(text)) for t, text in events if text and _STEP.search(text)]
    loop, sched, traced = {}, {}, 0
    for x in on:
        steps = {}
        for t, found in traces:
            if abs(t - x["t"]) <= TRACE_NEAR_S:
                for name, sec in found:
                    try:
                        steps[name.strip()] = max(steps.get(name.strip(), 0.0), float(sec))
                    except ValueError:
                        pass
        if not steps:
            continue
        traced += 1
        for into, names in ((loop, [k for k in steps if _LOOP_STEP.match(k)]),
                            (sched, [k for k in steps if not _LOOP_STEP.match(k)])):
            if names:
                slowest = max(names, key=lambda k: steps[k])
                into.setdefault(slowest, []).append(steps[slowest])

    def typical(found):
        if not found:
            return None
        name = max(found, key=lambda k: len(found[k]))
        return {"name": name, "ms": round(1000 * _pct(found[name], 0.5)), "count": len(found[name])}

    step, named = typical(loop), typical(sched)
    return {"rhythm": _rhythm(stalls), "traced": traced, "step": step and {"name": step["name"], "ms": step["ms"]},
            "scheduler": named if named and 2 * sum(len(v) for v in sched.values()) >= traced else None,
            "library": _library_timing(events)}


def stall_words(clues):
    """A session's stall clues (:func:`_stall_clues`) as sentences for a person, "" without any."""
    out = []
    r, step, named = (clues or {}).get("rhythm"), (clues or {}).get("step"), (clues or {}).get("scheduler")
    if r:
        if r.get("test"):
            out.append(f"{r['count']} of them came {r['period_s']:g} s apart, which is how long the "
                       f"{test_name(r['test'])} test records: most likely the start and the end of tests this "
                       "laptop has no saved run for, which is expected.")
        else:
            out.append(f"{r['count']} of them came {r['period_s']:g} s apart: something that runs on a timer, not chance.")
    if step:
        text = f"The robot's own timing at {clues['traced']} of them: {step['name']} took {step['ms']:g} ms typically"
        if named:
            text += f", and the command scheduler named {named['name']} ({named['ms']:g} ms)."
        elif step["name"] == "robotPeriodic()":
            text += "; the command scheduler did not report running long, so look at what robotPeriodic() runs besides it."
        else:
            text += "."
        out.append(text)
    lib = (clues or {}).get("library")
    if lib:
        out.append(f"Sloth Tune's robot library timed the longest ({lib['reports']} "
                   f"report{'s' if lib['reports'] != 1 else ''}): the loop took {lib['loop_ms']:g} ms, Sloth Tune's "
                   f"own part {lib['own_ms']:g} ms (most in {lib['part']}, {lib['part_ms']:g} ms) and Java's garbage "
                   f"collector {lib['gc_ms']:g} ms. So the time goes in {lib['blame']}.")
    return " ".join(out)


def _storage(events):
    """What a session's messages say about the roboRIO's storage, or None when they say nothing:
    ``disk_mb`` (its lowest free space, the Driver Station's own line), ``no_log_kept`` (the robot said at
    startup that it keeps no match log: Sloth Tune's AkLogging), and REVLib's status logger saying it writes
    to the roboRIO's own storage (``rev_internal``) or has stopped for lack of space (``rev_stopped``)."""
    texts = [t for _, t in events if t]
    disk = [float(m.group(1)) for m in map(_DISK.search, texts) if m]
    out = {"disk_mb": min(disk) if disk else None,
           "no_log_kept": any("no match log is kept" in t for t in texts),
           "rev_internal": any("log to RoboRIO internal storage" in t for t in texts),
           "rev_stopped": any("stopped automatically due to low disk space" in t for t in texts)}
    said = out["disk_mb"] is not None or out["no_log_kept"] or out["rev_internal"] or out["rev_stopped"]
    return out if said else None


# Decision 446: where the time went while enabled, as a histogram. From the top band down.
VOLT_BANDS = ((12.0, "12 V or more"), (11.0, "11 to 12 V"), (10.0, "10 to 11 V"), (9.0, "9 to 10 V"),
              (8.0, "8 to 9 V"), (None, "under 8 V"))
CPU_BANDS = ((95.0, "95% or more"), (85.0, "85 to 95%"), (70.0, "70 to 85%"), (50.0, "50 to 70%"), (None, "under 50%"))
CAN_BANDS = ((80.0, "80% or more"), (60.0, "60 to 80%"), (40.0, "40 to 60%"), (None, "under 40%"))


def _bands(vals, bands):
    """``{"typical", "bands": [[label, percent of the time]]}``: every band, so two sessions line up. The
    Driver Station writes a record every 20 ms, so a count of records is a share of the time."""
    counts = [0] * len(bands)
    for v in vals:
        counts[next(k for k, (lo, _) in enumerate(bands) if lo is None or v >= lo)] += 1
    return {"typical": round(_pct(vals, 0.5), 1),
            "bands": [[label, round(100.0 * c / len(vals), 1)] for (_, label), c in zip(bands, counts)]}


def _while_enabled(log, heard):
    """Decision 446: the battery, the roboRIO's CPU and the CAN bus over the enabled time of a session, each
    as a histogram (:func:`_bands`), with ``seconds`` enabled. None when the robot was never enabled."""
    idx = [i for i in heard if log["enabled"][i]]
    if not idx:
        return None
    volts = [log["volts"][i] for i in idx if log["volts"][i] > 0]
    return {"seconds": round(len(idx) * PERIOD, 1), "volts": _bands(volts, VOLT_BANDS) if volts else None,
            "cpu": _bands([100.0 * log["cpu"][i] for i in idx], CPU_BANDS),
            "can": _bands([100.0 * log["can"][i] for i in idx], CAN_BANDS)}


def enabled_words(w):
    """A session's enabled-time histograms in words, one sentence a signal; "" from None."""
    if not w:
        return ""
    out = []
    for name, key, unit in (("The battery", "volts", " V"), ("The roboRIO's CPU", "cpu", "%"), ("CAN use", "can", "%")):
        h = w.get(key)
        if h:
            out.append(f"{name}: " + ", ".join(f"{label} for {pct:g}%" for label, pct in h["bands"] if pct >= 0.05)
                       + f" of the time (typically {h['typical']:g}{unit}).")
    return " ".join(out)


def _team(events):
    """The team number a session's messages name, or None. Every address on a robot's own network is
    10.TE.AM.x (team 1745 is 10.17.45.x), and the robot's messages name each laptop and camera that
    connects to it. A session over a USB cable (172.22.11.x) names none."""
    seen = Counter()
    for _, text in events:
        for te, am in _ROBOT_NET.findall(text or ""):
            if int(te) <= 255 and int(te) * 100 + int(am) > 0:
                seen[int(te) * 100 + int(am)] += 1
    return seen.most_common(1)[0][0] if seen else None


def summary(log, events=(), name="", tests=None):
    """What one session's link did: drops, trip time, packet loss, brownouts, CPU, and which links
    the Driver Station's own ping found bad. Decision 436: each drop also has what the log said in the
    second before it (``volts_before``, ``signal_before``, ``mbit_before``), and ``wifi`` is the Wi-Fi
    signal and bit rate through the session (:func:`link`). ``stalls``: each time the robot program
    stopped reporting while the roboRIO was still heard (``at_s``, ``length_s``, ``while_enabled``);
    ``stall_clues``: their rhythm and the robot's own timing (:func:`_stall_clues`); ``rio``: what the
    messages say about the roboRIO's storage (:func:`_storage`); ``team``: which robot it was, when the
    messages say (:func:`_team`); ``while_enabled``: the battery, CPU and CAN use over the enabled time,
    as histograms (:func:`_while_enabled`).

    Decision 474: ``tests`` is when Sloth Tune's own tests ran (:func:`test_windows` when not given). A
    stall that came as one started or ended has ``"test"``, and is left out of ``stall_clues``."""
    conn = log["connected"]
    heard = [i for i, c in enumerate(conn) if c]
    first, last = (heard[0], heard[-1]) if heard else (0, -1)
    tests = test_windows() if tests is None else tests
    lk = link(log, tests=tests)
    clues = _name_rhythm(_stall_clues([x for x in lk["stalls"] if not x.get("test")], events), tests)
    drops = [{"at_s": x["t"], "length_s": x["s"], "while_enabled": x["enabled"], "volts_before": x["volts"],
              "signal_before": x["signal"], "mbit_before": x["mbit"]} for x in lk["drops"]]
    stalls = [dict({"at_s": x["t"], "length_s": x["s"], "while_enabled": x["enabled"]},
                   **({"test": x["test"]} if x.get("test") else {})) for x in lk["stalls"]]
    on = [i for i in range(first, last + 1) if conn[i]]
    trip = [log["trip_ms"][i] for i in on]
    loss = [log["loss"][i] for i in on]
    volts = [log["volts"][i] for i in on if log["volts"][i] > 0]
    brown = _runs(log["brownout"], 1)
    bad = Counter()
    for _, text in events:
        if "ping results" in text.lower():
            for part, addr, state in _PING.findall(text.split(":", 1)[-1]):
                if state.lower() == "bad":
                    bad[(part.strip() + (f" ({addr})" if addr else "")).strip()] += 1
    msgs = Counter(re.sub(r"\d+(\.\d+)?", "#", t)[:160] for _, t in events if t and "ping results" not in t.lower())
    return {"name": name, "duration_s": round(len(conn) * PERIOD, 1), "heard_s": round(len(on) * PERIOD, 1),
            "enabled_s": round(sum(log["enabled"]) * PERIOD, 1), "drops": drops, "stalls": stalls,
            "trip_ms": {"median": _pct(trip, 0.5), "p95": _pct(trip, 0.95), "max": max(trip) if trip else None},
            "loss_pct": {"mean": round(100 * sum(loss) / len(loss), 1) if loss else None,
                         "p95": round(100 * _pct(loss, 0.95), 1) if loss else None},
            "brownouts": len(brown), "min_volts": round(min(volts), 2) if volts else None,
            "cpu_p95_pct": round(100 * _pct([log["cpu"][i] for i in on], 0.95), 1) if on else None,
            "can_p95_pct": round(100 * _pct([log["can"][i] for i in on], 0.95), 1) if on else None,
            "overruns": sum(1 for _, t in events if t and _OVERRUN.match(t)),
            "stall_clues": clues,
            "rio": _storage(events), "team": _team(events),
            "while_enabled": _while_enabled(log, on),
            "wifi": {"signal": lk["signal"], "mbit": lk["mbit"]},
            "ping_bad": dict(bad.most_common()), "messages": msgs.most_common(8)}


def latest_summary(dirs=None):
    """The newest session's summary on this laptop, or None (no Driver Station logs here). Both
    Driver Stations' logs: NI's .dslog and the FIRST Driver Station's .wpilog, the newest written
    first. ``dirs`` (tests) is searched for both kinds."""
    first = find_first_ds_logs(dirs)
    if first:
        return _latest_of_both(dirs, first)
    return _latest_dslog(find_logs(dirs))


def _latest_of_both(dirs, first):
    ni = find_logs(dirs)
    when = {f: os.path.getmtime(f) for f in first}
    when.update({f: os.path.getmtime(f) for f, _ in ni})
    both = sorted([("first", f, None) for f in first] + [("ni", f, e) for f, e in ni],
                  key=lambda x: when[x[1]], reverse=True)
    for kind, f, e in both:
        if kind == "ni":
            s = _latest_dslog([(f, e)])
        else:
            try:
                s = first_ds_file_summary(f)
            except (OSError, ValueError, ImportError, RuntimeError):
                continue
            if not s["heard_s"]:
                continue    # a session that never reached a robot says nothing about the link
        if s:
            return s
    return None


def _latest_dslog(found):
    for dslog, dsevents in found:
        try:
            with open(dslog, "rb") as fh:
                log = read_dslog(fh.read())
            events = []
            if dsevents:
                with open(dsevents, "rb") as fh:
                    events = read_dsevents(fh.read())
        except (OSError, ValueError, struct.error):
            continue
        if not any(log["connected"]):
            continue    # a session that never reached a robot says nothing about the link
        return summary(log, events, os.path.basename(dslog)[:-6])
    return None


# ------------------------------------------------------------------ the FIRST Driver Station (2027)
# The FIRST Driver Station (SystemCore, 2027) writes no .dslog: it logs to WPILOG files named
# *FIRST_DS*.wpilog. Its docs (github.com/wpilibsuite/FirstDriverStation-Public, docs/Logging.md
# and LoggingKeys.md, read December 2026) say every NetworkTables value it keeps is written with a
# "DS:" prefix: "DS:/Dscomm/Status/Power/Battery". Read here with WPILib's own log reader, as
# logsummary.py reads AdvantageKit logs. What it gives and what it doesn't, against a .dslog:
#
# * The link: /Dscomm/Status/Connection/UdpConnAddr (0 = no robot) and HasTcpConn; a drop is a run
#   with no robot between the first and last time it was heard, as for a .dslog.
# * Battery /Dscomm/Status/Power/Battery; brownout bit 4 of /Dscomm/Status/Robot/StatusWord or the
#   status "BrownedOut" (/Dscomm/Status/DriverStation/RobotState 22); enabled bit 2.
# * Trip time: /Dscomm/Status/Timing/DirectRtt (microseconds, -1 until measured).
# * CPU /Dscomm/Status/Resources/CPU (percent).
# * Console lines, errors and crashes: /Dscomm/Console/ConsoleLine, ErrorInfo, ProgramCrashInfo,
#   protobuf messages, decoded by the schemas the log carries (or, without one, their text).
#
# Not there, or not checked: packet loss as a share of packets (only a count of lost packets),
# the Driver Station's own ping results (.4/.1/.2), CAN use per 20 ms, Wi-Fi signal. None of this
# has been tried on a real FIRST Driver Station log yet (none on this laptop): the key names are
# the docs', the folder too ("Public Documents/firstds" in its logging page,
# Public\Documents\FIRSTDriverStation\Logs in WPILib's), so every folder is searched.

_PUBLIC = os.environ.get("PUBLIC", r"C:\Users\Public")
FIRST_DS_DIRS = [os.path.join(_PUBLIC, "Documents", "FIRSTDriverStation", "Logs"),
                 os.path.join(_PUBLIC, "Documents", "FIRSTDriverStation"),
                 os.path.join(_PUBLIC, "Documents", "firstds"),
                 os.path.join(os.path.expanduser("~"), ".firstds"),
                 os.path.join(os.path.expanduser("~"), ".firstds", "Logs")]
FIRST_DS_GLOB = "*FIRST_DS*.wpilog*"
FIRST_DS = "FIRST Driver Station"
FIRST_DS_LACKS = ["packet loss as a share of packets (it logs only a count)", "its own ping results",
                  "CAN use", "Wi-Fi signal"]
_DSCOMM = "/Dscomm/"
STATUS_ENABLED, STATUS_BROWNOUT, STATUS_ESTOP = 0x004, 0x010, 0x080
STATE_BROWNED_OUT = 22


def find_first_ds_logs(dirs=None):
    """This laptop's FIRST Driver Station logs, newest first (by when each was last written)."""
    found = set()
    for d in dirs or FIRST_DS_DIRS:
        found.update(f for f in glob.glob(os.path.join(d, FIRST_DS_GLOB)) if wpilog.is_log(f))
    return sorted(found, key=lambda f: (os.path.getmtime(f), f), reverse=True)


# --- protobuf, as little as reading these messages needs (the wire format is public: protobuf.dev)
def _varint(b, at):
    out = shift = 0
    while True:
        if at >= len(b):
            raise ValueError("protobuf: cut short")
        x = b[at]
        at += 1
        out |= (x & 0x7F) << shift
        if not x & 0x80:
            return out, at
        shift += 7
        if shift > 63:
            raise ValueError("protobuf: varint too long")


def pb_fields(b):
    """``[(field number, wire type, value)]``: varints as ints, length-delimited as bytes, fixed as bytes."""
    out, at = [], 0
    while at < len(b):
        key, at = _varint(b, at)
        num, wt = key >> 3, key & 7
        if wt == 0:
            v, at = _varint(b, at)
        elif wt == 1:
            v, at = b[at:at + 8], at + 8
        elif wt == 2:
            n, at = _varint(b, at)
            v, at = b[at:at + n], at + n
        elif wt == 5:
            v, at = b[at:at + 4], at + 4
        else:
            raise ValueError(f"protobuf: wire type {wt}")
        out.append((num, wt, v))
    return out


def _text(v):
    try:
        t = bytes(v).decode("utf-8")
    except UnicodeDecodeError:
        return None
    return t if t and all(c.isprintable() or c in "\r\n\t" for c in t) else None


class ProtoSchemas:
    """Message layouts from the ``FileDescriptorProto`` schemas a log carries: by full name, each
    field's number -> (name, type, message type name). Enough to name fields; nothing more."""

    def __init__(self):
        self.messages = {}

    def add(self, data):
        f = pb_fields(data)
        package = next((_text(v) or "" for n, w, v in f if n == 2 and w == 2), "")
        for n, w, v in f:
            if n == 4 and w == 2:
                self._message(v, package)

    def _message(self, data, prefix):
        f = pb_fields(data)
        name = next((_text(v) or "" for n, w, v in f if n == 1 and w == 2), "")
        full = f"{prefix}.{name}" if prefix else name
        fields = {}
        for n, w, v in f:
            if n == 2 and w == 2:
                fd = {k: val for k, _w, val in pb_fields(v)}
                fields[fd.get(3, 0)] = (_text(fd.get(1, b"")) or "", fd.get(5, 0), (_text(fd.get(6, b"")) or "").lstrip("."))
            elif n == 3 and w == 2:
                self._message(v, full)
        self.messages[full] = fields

    def decode(self, type_name, data, depth=0):
        """A message as a dict by field name; without its layout, its text fields as "1", "2"..."""
        layout = self.messages.get(type_name, {})
        out = {}
        for num, wt, v in pb_fields(data):
            name, ftype, sub = layout.get(num, (str(num), 0, ""))
            if wt == 2:
                if ftype == 11 and depth < 6:
                    v = self.decode(sub, v, depth + 1)
                elif ftype in (9, 0):
                    t = _text(v)
                    if t is None and ftype == 0 and depth < 6:
                        try:
                            v = self.decode("", v, depth + 1)   # an unnamed nested message
                        except ValueError:
                            continue
                    else:
                        v = t if t is not None else v
            elif wt == 0 and ftype == 8:
                v = bool(v)
            out[name] = v
        return out


def _strings(d):
    if isinstance(d, str):
        return [d]
    if isinstance(d, dict):
        return [s for v in d.values() for s in _strings(v)]
    return []


def message_text(d):
    """The words of a console line, error or crash: its details or line, else its longest text."""
    for key in ("details", "console_line", "line", "message", "text"):
        for k, v in _walk(d):
            if k == key and isinstance(v, str) and v.strip():
                return v.strip()
    texts = sorted(_strings(d), key=len, reverse=True)
    return texts[0].strip() if texts else ""


def _walk(d):
    if isinstance(d, dict):
        for k, v in d.items():
            yield k, v
            yield from _walk(v)


def _is_error(d):
    for k, v in _walk(d):
        if k in ("is_error", "isError", "error") and isinstance(v, (bool, int)):
            return bool(v)
    return True


def read_first_ds(path):
    """One FIRST Driver Station log: ``{"start", "series": {key: [(seconds, value)]}, "console":
    [(seconds, kind, text)]}`` where kind is "print", "error", "warning" or "crash". Keys lose
    their "DS:" prefix."""
    reader, _cut = wpilog.open_reader(path)
    schemas, starts, series, console = ProtoSchemas(), {}, {}, []
    getters = {"boolean": "getBoolean", "int64": "getInteger", "double": "getDouble", "float": "getFloat",
               "string": "getString", "float[]": "getFloatArray", "double[]": "getDoubleArray"}
    t0 = None
    for rec in reader:
        if rec.isStart():
            d = rec.getStartData()
            name = d.name[3:] if d.name.startswith("DS:") else d.name
            if name.startswith("/.schema/proto:") or d.type == "proto:FileDescriptorProto":
                starts[d.entry] = (name, "schema", "")
            elif name.startswith(_DSCOMM + "Console/"):
                starts[d.entry] = (name, "console", d.type[len("proto:"):] if d.type.startswith("proto:") else "")
            elif name.startswith(_DSCOMM) and d.type in getters:
                starts[d.entry] = (name, getters[d.type], "")
            continue
        if rec.isControl():
            continue
        e = starts.get(rec.getEntry())
        if not e:
            continue
        t = rec.getTimestamp() / 1e6
        t0 = t if t0 is None else min(t0, t)
        try:
            if e[1] == "schema":
                schemas.add(bytes(rec.getRaw()))
            elif e[1] == "console":
                msg = schemas.decode(e[2], bytes(rec.getRaw()))
                kind = ("crash" if e[0].endswith("ProgramCrashInfo") else
                        ("error" if _is_error(msg) else "warning") if e[0].endswith("ErrorInfo") else "print")
                text = message_text(msg)
                if text:
                    console.append((t, kind, text))
            else:
                v = getattr(rec, e[1])()
                series.setdefault(e[0], []).append((t, list(v) if isinstance(v, (list, tuple)) else v))
        except (ValueError, TypeError, UnicodeDecodeError):
            continue  # a record this can't read is skipped, not fatal
    t0 = t0 or 0.0
    rel = {k: [(t - t0, v) for t, v in vs] for k, vs in series.items()}
    return {"start": t0, "series": rel, "console": [(t - t0, k, x) for t, k, x in console]}


def _steps(changes, end):
    """A logged-on-change value as ``[(start, end, value)]``."""
    out = []
    for i, (t, v) in enumerate(changes):
        out.append((t, changes[i + 1][0] if i + 1 < len(changes) else end, v))
    return out


def _at(changes, t):
    v = None
    for ct, cv in changes:
        if ct > t:
            break
        v = cv
    return v


def first_ds_summary(log, name=""):
    """The same summary as :func:`summary` for a FIRST Driver Station log, plus ``errors``,
    ``crashes`` and ``lacks`` (what this log can't say). Values not in the log stay None."""
    s = log["series"]
    S = lambda k: s.get(_DSCOMM + k, [])  # noqa: E731
    times = [t for vs in s.values() for t, _ in vs] + [t for t, _k, _x in log["console"]]
    end = max(times) if times else 0.0
    udp, tcp = S("Status/Connection/UdpConnAddr"), S("Status/Connection/HasTcpConn")
    link = udp or tcp
    lacks = list(FIRST_DS_LACKS)
    conn = [(a, b, bool(v)) for a, b, v in _steps(link, end)]
    word = S("Status/Robot/StatusWord")
    heard = [(a, b) for a, b, c in conn if c]
    drops, enabled_s = [], 0.0
    if heard:
        first, last = heard[0][0], heard[-1][1]
        for a, b, c in conn:
            if not c and a >= first and b <= last and b - a >= MIN_DROP * PERIOD:
                w = _at(word, a - 1e-6)
                drops.append({"at_s": round(a, 2), "length_s": round(b - a, 2),
                              "while_enabled": bool(isinstance(w, int) and w & STATUS_ENABLED)})
    else:
        lacks.insert(0, "the link (no connection entries)" if not link else "a time the robot was heard")
    for a, b, w in _steps(word, end):
        if isinstance(w, int) and w & STATUS_ENABLED:
            enabled_s += b - a
    brown = sum(1 for i, (_t, w) in enumerate(word) if isinstance(w, int) and w & STATUS_BROWNOUT
                and not (i and isinstance(word[i - 1][1], int) and word[i - 1][1] & STATUS_BROWNOUT))
    if not brown:
        state = S("Status/DriverStation/RobotState")
        brown = sum(1 for i, (_t, v) in enumerate(state) if v == STATE_BROWNED_OUT
                    and not (i and state[i - 1][1] == STATE_BROWNED_OUT))
    volts = [v for _t, v in S("Status/Power/Battery") if isinstance(v, (int, float)) and 0 < v < 20]
    trip = [v / 1000 for _t, v in S("Status/Timing/DirectRtt") if isinstance(v, (int, float)) and v >= 0]
    cpu = [v for _t, v in S("Status/Resources/CPU") if isinstance(v, (int, float))]
    lost = [v for _t, v in S("Status/Timing/LostPackets") if isinstance(v, (int, float))]
    if not volts:
        lacks.append("battery voltage")
    if not trip:
        lacks.append("trip time")
    msgs = Counter(re.sub(r"\d+(\.\d+)?", "#", x)[:160] for _t, k, x in log["console"] if k in ("error", "warning"))
    errs = Counter(re.sub(r"\d+(\.\d+)?", "#", x)[:160] for _t, k, x in log["console"] if k == "error")
    crashes = [{"at_s": round(t, 2), "text": x[:400]} for t, k, x in log["console"] if k == "crash"]
    return {"name": name, "format": FIRST_DS, "duration_s": round(end, 1),
            "heard_s": round(sum(b - a for a, b in heard), 1), "enabled_s": round(enabled_s, 1), "drops": drops,
            "trip_ms": {"median": _pct(trip, 0.5), "p95": _pct(trip, 0.95), "max": max(trip) if trip else None},
            "loss_pct": {"mean": None, "p95": None},
            "lost_packets": int(max(lost) - min(lost)) if lost else None,
            "brownouts": brown, "min_volts": round(min(volts), 2) if volts else None,
            "cpu_p95_pct": round(_pct(cpu, 0.95), 1) if cpu else None,
            "ping_bad": {}, "messages": msgs.most_common(8), "errors": errs.most_common(8), "crashes": crashes[:5],
            "console_lines": len(log["console"]), "lacks": lacks}


def first_ds_file_summary(path):
    """:func:`first_ds_summary` of one file, named by the file."""
    return first_ds_summary(read_first_ds(path), wpilog.stem(path))


# WPILib's "Loop time of 0.02s overrun", and the watchdog's own "CommandScheduler loop overrun".
# Only the message itself, not its stack trace or the Tracer's epoch list that quote it.
_OVERRUN = re.compile(r"\s*(loop time of [\d.]+ ?s overrun|commandscheduler loop overrun)", re.I)
CAN_BUSY_PCT = 70     # past this the bus delivers frames late (REV and WPILib both advise staying under it)


def _check(cid, level, title, why):
    return {"id": cid, "group": GROUP, "level": level, "title": title, "why": why}


def checks(s):
    """Checks from one session's summary, the network check's shape."""
    if not s:
        return []
    out = []
    where = f"In the session {s['name']}" if s.get("name") else "In the last session"
    first = s.get("format") == FIRST_DS
    drops = s.get("drops") or []
    if drops:
        mid = [d for d in drops if d["while_enabled"]]
        longest = max(d["length_s"] for d in drops)
        out.append(_check("dslog-drops", "fail" if mid else "warn",
                          f"The link to the robot dropped {len(drops)} time{'s' if len(drops) != 1 else ''} (longest {longest:g} s)"
                          + (f", {len(mid)} while enabled" if mid else ""),
                          f"{where}, the robot went quiet "
                          + ", ".join(f"at {d['at_s']:g} s" for d in drops[:5]) + ("..." if len(drops) > 5 else "")
                          + ". With no brownout at the same time, look for a loose radio power or Ethernet connection, "
                          "or the radio rebooting." + _drop_volts(drops)))
    elif not s.get("heard_s"):
        out.append(_check("dslog-drops", "info", "The Driver Station's log never heard the robot",
                          f"{where} there is no time with the robot connected, so it can't say how the link held."))
    else:
        out.append(_check("dslog-drops", "ok", "No dropped link in the Driver Station's log",
                          f"{where}: {s['heard_s']:g} s with the robot, none of it lost."))
    if s.get("brownouts"):
        out.append(_check("dslog-brownout", "fail", f"Browned out {s['brownouts']} time{'s' if s['brownouts'] != 1 else ''}"
                          + (f" (lowest {s['min_volts']:g} V)" if s.get("min_volts") else ""),
                          "The battery sagged far enough that the roboRIO cut the motors: a tired battery, a loose "
                          "battery lead, or too much current at once."))
    elif s.get("min_volts") is not None:
        out.append(_check("dslog-brownout", "ok", f"No brownout (lowest {s['min_volts']:g} V)", "The battery held up."))
    trip, loss = s.get("trip_ms") or {}, s.get("loss_pct") or {}
    if trip.get("median") is not None:
        slow = trip["median"] > 20 or (trip.get("p95") or 0) > 50
        out.append(_check("dslog-trip", "warn" if slow else "ok",
                          f"Trip time {trip['median']:g} ms typically, {trip.get('p95'):g} ms at worst (95%)",
                          "Long trip times mean a slow or busy link: 2.4 GHz Wi-Fi in a busy building, or a weak "
                          "signal. Use a cable to the access point radio." if slow else "A quick link."))
    if loss.get("mean") is not None:
        lossy = loss["mean"] > 5 or (loss.get("p95") or 0) > 20
        out.append(_check("dslog-loss", "warn" if lossy else "ok",
                          f"Packet loss {loss['mean']:g}% on average, {loss.get('p95'):g}% at worst (95%)",
                          "Lost packets make the robot stutter and can drop the link: a busy or weak wireless link. "
                          "Use a cable to the access point radio." if lossy else "Few packets lost."))
    wifi = _wifi_check(s, where, drops)
    if wifi:
        out.append(wifi)
    if (s.get("cpu_p95_pct") or 0) > 95:
        out.append(_check("dslog-cpu", "warn", f"The {'robot controller' if first else 'roboRIO'}'s CPU ran at {s['cpu_p95_pct']:g}%",
                          "Robot code using all of the CPU misses its loops; the Driver Station can then report "
                          "lost communication even with a good link. Look for loops doing too much work."))
    can = s.get("can_p95_pct")
    if can is not None and not first:
        busy = can > CAN_BUSY_PCT
        out.append(_check("dslog-can", "warn" if busy else "ok",
                          f"The CAN bus was {can:g}% busy at worst (95%)",
                          "A busy CAN bus delivers commands and readings late, so the robot lurches or stutters. "
                          "Slow the status frames the code never reads (REVLib's signals settings), and check "
                          "the bus for a bad joint that makes devices resend." if busy else "Room to spare on the CAN bus."))
    if s.get("overruns") is not None:
        n = s["overruns"]
        out.append(_check("dslog-overrun", "warn" if n else "ok",
                          f"The robot code overran its 20 ms loop {n} time{'s' if n != 1 else ''}" if n
                          else "The robot code kept its 20 ms loop",
                          "A loop that runs late sends the motors their commands late: the robot hesitates, then "
                          "catches up. Look for work that blocks the loop: a print or log line every loop, a "
                          "camera or file read, or setting up a motor or an auto while enabled." if n
                          else "No loop overrun messages in the Driver Station's log."))
    froze = [x for x in s.get("stalls") or [] if x["while_enabled"] and not x.get("test")]
    own = test_stall_words(s.get("stalls"))
    if froze:
        out.append(_check("dslog-stall", "warn",
                          f"The robot program froze {len(froze)} time{'s' if len(froze) != 1 else ''} while enabled "
                          f"(longest {max(x['length_s'] for x in froze):g} s)",
                          (f"{where}, the Driver Station kept hearing the roboRIO while the robot program reported "
                           "nothing: its loop was stuck, which is the code and not the link. "
                           + stall_words(s.get("stall_clues")) + " " + own).strip()))
    elif own:
        out.append(_check("dslog-stall-tests", "info", "The robot loop paused only as Sloth Tune's tests started and ended",
                          "No other freeze while enabled. " + own.replace(" more came", " came", 1)))
    out += _storage_checks(s.get("rio"))
    w = s.get("while_enabled")
    if w:
        sec = w["seconds"]
        out.append(_check("dslog-enabled", "info",
                          f"While enabled ({sec:g} s" + (f", {sec / 60:.1f} min" if sec >= 90 else "") + "): where the time went",
                          enabled_words(w)))
    bad = s.get("ping_bad") or {}
    if bad:
        parts = ", ".join(f"{k} {v}x" for k, v in list(bad.items())[:4])
        out.append(_check("dslog-ping", "info", f"The Driver Station's own pings found bad links: {parts}",
                          "Which link failed: the DS radio (.4) is the access point side, the robot radio (.1) the "
                          "robot's radio, the roboRIO (.2) the robot itself. FMS and field radio lines are bad off the field."))
    if first:
        out += _first_ds_checks(s, where)
    return out


def storage_low(rio):
    """Whether a session's storage summary (:func:`_storage`) says the roboRIO is short of space."""
    disk = (rio or {}).get("disk_mb")
    return bool(rio) and (rio["rev_stopped"] or (disk is not None and disk < DISK_LOW_MB))


def storage_words(rio):
    """What a session said about the roboRIO's storage, in a sentence or two."""
    out = []
    if rio.get("disk_mb") is not None:
        out.append(f"The roboRIO had {rio['disk_mb']:g} MB of storage free at its lowest.")
    if rio.get("rev_stopped"):
        out.append("REV's status logger stopped logging for lack of space.")
    elif rio.get("rev_internal"):
        out.append("REV's status logger was writing its logs to the roboRIO's own storage.")
    return " ".join(out)


def _storage_checks(rio):
    out = []
    if not rio:
        return out
    if rio["no_log_kept"]:
        out.append(_check("dslog-nolog", "warn", "The robot keeps no match log",
                          "When the robot code started it said it has nowhere to keep a match log, so After the "
                          "match has only the Driver Station's log to go on. Put a FAT32 USB stick in one of the "
                          "roboRIO's USB ports and restart the robot code."))
    if storage_low(rio):
        out.append(_check("dslog-storage", "warn", "The roboRIO's storage is nearly full"
                          + (f" ({rio['disk_mb']:g} MB free)" if rio.get("disk_mb") is not None else ""),
                          storage_words(rio) + " Without a USB stick, REVLib's status logger writes a log of every "
                          f"SPARK to the roboRIO's own storage, deletes its oldest under {DISK_LOW_MB} MB free and "
                          "stops under 5 MB. A full roboRIO keeps no logs, and a deploy can fail. Put a USB stick "
                          "in the roboRIO (the logs then go there) and delete the old logs in /home/lvuser/logs: "
                          "Utilities, Robot controller, Old logs lists them and deletes them."))
    return out


def _drop_volts(drops):
    """Decision 436: the drops against the battery's voltage in the second before each, in words: a deep
    dip (under battery.NEAR_MISS_V) points at the robot's power; steady voltage at the cable or the Wi-Fi.
    "" when the log has no voltage before any of them."""
    low = battery.NEAR_MISS_V
    dipped = [d["volts_before"] for d in drops if d.get("volts_before") is not None and d["volts_before"] < low]
    steady = [d["volts_before"] for d in drops if d.get("volts_before") is not None and d["volts_before"] >= low]
    out = ""
    if dipped:
        out += (f" In the second before {len(dipped)} of them the battery had fallen under {low:g} V (to "
                f"{min(dipped):.1f} V): a dip that deep just before points at the robot's power, the radio's feed first.")
    if steady:
        out += (f" Before {'the other ' + str(len(steady)) if dipped else 'each'} the battery held {min(steady):.1f} V or "
                "more: steady voltage points at the Ethernet cable or the Wi-Fi, not the battery.")
    return out


def _wifi_check(s, where, drops):
    """Decision 436: the Wi-Fi signal and bit rate the Driver Station logged, as a check that only
    reports: no limit for them is documented, nor the scale of the signal number. None when the session
    recorded neither (a cable, or a Driver Station that leaves them at zero)."""
    wifi = s.get("wifi") or {}
    sig, mb = wifi.get("signal"), wifi.get("mbit")
    if not sig and not mb:
        return None
    title = " and ".join(([f"Wi-Fi signal {sig['mid']:g}"] if sig else []) + ([f"bit rate {mb['mid']:.0f} Mbit/s"] if mb else []))
    why = [f"{where}, as the Driver Station logged them:"]
    if sig:
        why.append(f"the signal read {sig['low']:g} at its lowest, {sig['first']:g} early in the session and "
                   f"{sig['last']:g} late" + ("." if not mb else ";"))
    if mb:
        why.append(f"the bit rate read {mb['low']:.0f} Mbit/s at its lowest, {mb['first']:.0f} early and {mb['last']:.0f} late.")
    b_sig = [d["signal_before"] for d in drops if d.get("signal_before") is not None]
    b_mb = [d["mbit_before"] for d in drops if d.get("mbit_before") is not None]
    if b_sig or b_mb:
        why.append("In the second before the drops: " + " and ".join(
            ([f"signal {min(b_sig):g} to {max(b_sig):g}"] if b_sig else [])
            + ([f"bit rate {min(b_mb):.0f} to {max(b_mb):.0f} Mbit/s"] if b_mb else [])) + ".")
    why.append("No limit for these is documented here, so they are reported, not judged: compare a session that "
               "had trouble with one that didn't.")
    return _check("dslog-wifi", "info", title[0].upper() + title[1:] + " typically", " ".join(why))


def _first_ds_checks(s, where):
    """What only the FIRST Driver Station's log has (the robot's crashes and errors), and what it
    can't say that a .dslog could."""
    out = []
    crashes = s.get("crashes") or []
    if crashes:
        out.append(_check("dslog-crash", "fail", f"The robot code crashed {len(crashes)} time{'s' if len(crashes) != 1 else ''}",
                          f"{where}, the FIRST Driver Station logged: {crashes[0]['text'][:200]}. Read the whole message "
                          "and its stack in the log (its built-in AdvantageScope, http://localhost:6768/ascope), fix it, "
                          "and deploy again."))
    errs = s.get("errors") or []
    if errs:
        top = "; ".join(f"{t[:80]} ({n}x)" for t, n in errs[:3])
        out.append(_check("dslog-errors", "info", f"The robot reported {sum(n for _, n in errs)} errors", f"{where}: {top}."))
    if s.get("lost_packets"):
        out.append(_check("dslog-lost", "info", f"{s['lost_packets']} packets lost",
                          "The FIRST Driver Station logs a count, not a share of what was sent: compare it with "
                          "another session's."))
    lacks = s.get("lacks") or []
    if lacks:
        out.append(_check("dslog-format", "info", "The FIRST Driver Station's log (2027) doesn't have everything",
                          "Not in it, so not checked: " + ", ".join(lacks) + ". Sloth Tune reads it by its published key "
                          "names; it hasn't been tried on a real one yet."))
    return out
