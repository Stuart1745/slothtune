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
import time
from collections import Counter

from . import battery, wpilog

LOG_DIRS = [os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "FRC", "Log Files"),
            os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "FRC", "Log Files", "DSLogs")]
LV_EPOCH = -2082844800          # 1904-01-01 00:00 UTC, in unix seconds
PERIOD = 0.02
GROUP = "Driver Station log"
MIN_DROP = 3                    # records (60 ms): shorter gaps are a lost packet or two, not a drop
STILL_DROP = 6                  # records (120 ms): nothing new for this long is a drop without a lost packet
# Decision 484: as the link comes up the Driver Station misses the robot for a moment, now and then. In the
# real sessions such gaps came 19 times as often in the first 5 s as in the rest of the time.
LINK_UP_S = 5.0                 # this long after the robot is first heard (after LINK_AWAY_S of nothing) ...
LINK_AWAY_S = 5.0
LINK_UP_MAX_S = 0.5             # ... a gap shorter than this, with the robot not enabled, is the link coming up
RHYTHM_MIN = 5                  # stalls this often the same time apart are a rhythm, not chance
RHYTHM_SHARE = 0.05             # ... and at least this share of the session's stalls
TRACE_NEAR_S = 1.0              # the robot's own overrun report this close to a stall is about that stall
DISK_LOW_MB = 50                # REVLib's status logger deletes its oldest logs under this (its own message)
LOSS_NEAR = 5                   # records (0.1 s) each side of a gap where a lost packet counts toward a drop
# Decision 682: the newest session on this laptop that reached a robot can be weeks old (the robot was away, or
# another laptop drove it). One that ended longer ago than this is from an earlier day: it says what was
# wrong then, not what is wrong now.
OLD_SESSION_S = 12 * 3600.0
# Decision 685: a session that could not have shown a fault does not clear it. A battery sags when the motors
# pull on it: enabled for less than this, a session has not loaded it. A loose connection drops now and then,
# not at once: with the robot for less than this, a session is too short to say the link holds. After a fix
# the robot is switched on again and the Driver Station starts a new log: ten quiet seconds of it must not
# read as "fine now".
SHOWS_LOAD_S = 10.0
SHOWS_LINK_S = 60.0
RADIO_BACK_S = 20.0             # a lost link this long is a radio restarting (about a minute) sooner than a loose cable
LINK_BEFORE = 50                # records (1 s): what the log said just before a drop (decision 436)
# Decision 474: a stall this long before to this long after a Sloth Tune test started, or ended, is the
# test's own (it sets the motor controllers' signal speeds, and the loop waits for each one). Seen in the
# real sessions: 115 of 517 enabled stalls within 0.5 s after a start, 128 between 7 and 8 s after it,
# where a steering step test records for 7.70 s and a drive step test for 6.20 s.
TEST_START_S = (-1.0, 2.0)
TEST_END_S = (-0.5, 3.0)


HEADER = 20                     # bytes before the first record: the version, then when the session started


def _lv_time(data, at):
    secs, frac = struct.unpack_from(">qQ", data, at)
    return LV_EPOCH + secs + frac / 2 ** 64


def read_dslog(data):
    """``{"version", "start", "trip_ms", "loss", "volts", "cpu", "can", "wifi_db", "wifi_mb",
    "brownout", "watchdog", "connected", "enabled", "auto", "pdh_amps"}``: one list each, a value per
    20 ms. ``auto``: enabled in autonomous (enabled and not ``auto`` is teleop).
    ``pdh_amps``: a REV PDH's 24 channel currents in amps, or None (AdvantageScope's DSLogReader.ts).

    Decision 498: a file cut off anywhere reads up to the cut (the Driver Station is still writing it); a
    record cut off inside its PDH block counts, with no PDH row. One without its 20-byte header (only just
    made, or the laptop died) is a ValueError."""
    if len(data) < HEADER:
        raise ValueError("a Driver Station log with no header: only just started, or never written to")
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
    _hold(out)
    return out


def _hold(log):
    """Decision 633: a record or two with no mode (under MIN_DROP) between two of the same mode is that mode.

    The roboRIO answered in those records (its battery number changed in 74% of them, and in 73% of the rest): the
    robot program had not reported its mode since the answer before. The real sessions have thousands each, about
    one record in six. Read as "not enabled", they made the enabled time a fifth too short, and the robot
    disabled one moment in six of its driving."""
    conn, on, auto = log["connected"], log["enabled"], log["auto"]
    for i, n in _runs([not c for c in conn]):
        z = i + n
        if n < MIN_DROP and 0 < i and z < len(conn) and (on[i - 1], auto[i - 1]) == (on[z], auto[z]):
            conn[i:z], on[i:z], auto[i:z] = [True] * n, [on[z]] * n, [auto[z]] * n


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
    """``[(seconds into the session, text)]``, the tags the Driver Station wraps them in removed. A file
    with no header yet has no messages yet (decision 498); one cut off mid-message reads up to it."""
    if len(data) < HEADER:
        return []
    version = struct.unpack_from(">i", data, 0)[0]
    if version != 4:
        raise ValueError(f"Driver Station events version {version}; this reads version 4")
    start = _lv_time(data, 4)
    pos, out = 20, []
    while pos + 20 <= len(data):
        t = _lv_time(data, pos)
        (length,) = struct.unpack_from(">i", data, pos + 16)
        if length < 0:          # decision 498: damaged. A length of -20 would read this entry for ever.
            break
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


# Decision 483: the roboRIO raises its brownout flag as its power is switched off, and the last packets the
# Driver Station hears can carry it. The battery did not sag: nobody was driving, and the robot is gone.
BROWN_DRIVEN_S = 2.0            # enabled this close before it (or a real brownout was): the battery sagged
BROWN_OFF_MAX_S = 1.0           # a roboRIO losing its power says so for a moment; longer, it still has power
BROWN_GONE_S = 1.0              # the robot is heard no more from this soon after it ...
BROWN_STAYS_GONE_S = 5.0        # ... for this long, or to the end of the log


def brownouts(log):
    """``(real, switched_off)``: each run of the brownout flag, ``(first record, records)``.

    Decision 483: a run is the robot being switched off, and not the battery sagging, when all of these
    hold: the robot was not enabled in the BROWN_DRIVEN_S before it, and no real brownout ended that
    close before it; it lasted BROWN_OFF_MAX_S at most; and from BROWN_GONE_S after it the robot is not
    heard for BROWN_STAYS_GONE_S, or to the end of the log. A robot that browns out while driving and
    then dies is a real one: it lost power under load."""
    en, conn = log["enabled"], log["connected"]
    near, gone, stays = (int(round(x / PERIOD)) for x in (BROWN_DRIVEN_S, BROWN_GONE_S, BROWN_STAYS_GONE_S))
    real, off = [], []
    for a, n in _runs(log["brownout"], 1):
        z = a + n               # the first record after it
        driven = any(en[max(0, a - near):z]) or any(0 <= a - (b + m) <= near for b, m in real)
        stayed = n * PERIOD > BROWN_OFF_MAX_S or any(conn[z + gone:z + gone + stays])
        (real if driven or stayed else off).append((a, n))
    return real, off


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
    within LOSS_NEAR records of it; from STILL_DROP records it is one without that.

    Decision 623: a gap across two of the Driver Station's logs (``log["breaks"]``, dsjoin.py) is a drop when
    only the link was lost, and ``"restart"`` when the robot code had to start again."""
    for b in log.get("breaks") or ():
        if i <= b["at"] < i + n:
            return "drop" if b["kind"] == "link" else "restart"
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
    A stall that came as one started or ended also has ``"test": "start"`` or ``"end"``.

    Decision 484: a drop also has ``"up": True`` when it is the link coming up and not a dropped link:
    it began within LINK_UP_S of the robot first being heard (at the start of the log, or after
    LINK_AWAY_S or more of nothing), the robot was not enabled in the second before it, and it was shorter
    than LINK_UP_MAX_S."""
    conn = log["connected"]
    began = float(log.get("start") or 0.0)
    rel = [(w[0] - began, w[1] - began) for w in tests or () if w[1] - began > -10 and w[0] - began < len(conn) * PERIOD + 10]
    heard = [i for i, c in enumerate(conn) if c]
    if not heard:
        return {"drops": [], "stalls": [], "signal": None, "mbit": None}
    first, last = heard[0], heard[-1]
    on = [i for i in range(first, last + 1) if conn[i]]
    mid = lambda xs: sorted(xs)[len(xs) // 2] if xs else None  # noqa: E731
    away, quiet, ups = int(round(LINK_AWAY_S / PERIOD)), None, []
    for j in range(first, last + 1):        # each time the link came up
        if conn[j]:
            if quiet is None or quiet >= away:
                ups.append(j)
            quiet = 0
        else:
            quiet += 1
    up_n = int(round(LINK_UP_S / PERIOD))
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
        # Not enabled in the second before it: a record or two alone can read "not enabled" (see _hold).
        if (not any(log["enabled"][max(first, i - LINK_BEFORE):i]) and n * PERIOD < LINK_UP_MAX_S
                and any(u <= i < u + up_n for u in ups)):
            drops[-1]["up"] = True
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
# Decision 488: the robot library's own line for what its call costs each loop (SlothTune.java's loopReport;
# a test holds the two together). It times its call, and says so at most once a minute when the last five
# seconds averaged over its limit.
_LOOP_COST = re.compile(r"Sloth Tune's loop: ([\d.]+) ms a loop on average \(warns over ([\d.]+)\):((?: [A-Za-z ]+ [\d.]+;)+)")
_LOOP_PART = re.compile(r" ([A-Za-z ]+) ([\d.]+);")
LIBRARY_START_S = 30.0          # a report this soon after the robot program starts is the start, not the running cost
LIBRARY_SAME_S = 5.0            # the Driver Station keeps a warning twice: the same words this close are one report
LIBRARY_PARTS = 3               # how many of the library's parts a finding names
LOOP_MS = 20.0                  # the robot's loop
STEPS_MIN = 5                   # decision 510: this many of WPILib's lists before one part is named
# Decision 489: the robot library's count of late loops and whose time they were (LateLoops.java's FORMAT; a
# test holds the two together). It counts while enabled and says so for each minute with three or more.
_LATE_LOOPS = re.compile(r"(\d+) robot loops ran late in (\d+) s enabled \(over (\d+) ms, the longest (\d+) ms\): "
                         r"(\d+) with garbage collection, (\d+) in Sloth Tune's own call, (\d+) in the robot's other code\.")
LATE_MOST = 0.5                 # this share of a session's late loops under one cause names it
LATE_BLAME = {"gc": "garbage collection", "own": "Sloth Tune's own call", "other": "the robot's own code"}
LATE_ADVICE = {
    "gc": "Java stops the whole program while it clears away objects the code no longer uses, and the loop waits. "
          "Code that makes new objects every loop fills memory sooner, so the stops come more often: text put together "
          "for a dashboard or a log, new lists, new poses and rotations. Make them once and use them again, and send "
          "the dashboard less each loop. The collector clears the whole program's objects, Sloth Tune's library's "
          "too, so this does not say whose they were.",
    "own": "That is this tool's time, not the robot code's: don't look for it there. Deploy the robot with this "
           "version of Sloth Tune (Utilities, Robot code, Deploy; or py -3.12 tools/slothtune robot deploy --project <robot>) and read this again. If "
           "it still says so then, it is Sloth Tune's to fix.",
    "other": "Not garbage collection and not Sloth Tune's call: the time went to the robot's own code or a library it "
             "calls. WPILib prints which step after each 'Loop time of 0.02s overrun' in the Driver Station's "
             "messages (robotPeriodic(), and the command scheduler's own list when that was the late one): read "
             "those for the slow step.",
    None: "No one cause took half of them, so read the three counts, the biggest first. Garbage collection: make "
          "fewer new objects every loop. Sloth Tune's own call: deploy the robot with this version of Sloth Tune. The "
          "robot's other code: WPILib's list after each 'Loop time of 0.02s overrun' names the slow step.",
}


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


_RADIO_FW = re.compile(r"Radio Version:\s*VH-\d+_(\d+)\.(\d+)\.(\d+)")


def _radio_fw(events):
    """Decision 511: ``{"version": [2, 0, 1], "asked": bool}``, the radio's firmware as the Driver Station
    read it and whether it asked for newer, or None when it never said."""
    v, asked = None, False
    for _, text in events:
        m = _RADIO_FW.search(text or "")
        v = [int(x) for x in m.groups()] if m else v
        asked = asked or "Please update Radio firmware" in (text or "")
    return {"version": v, "asked": asked} if v else None


def _radio_fw_check(fw, where):
    """The finding for :func:`_radio_fw`. The Driver Station asks for an update on the newest firmware too."""
    from . import station
    have, v = tuple(fw["version"]), ".".join(map(str, fw["version"]))
    newest = ".".join(map(str, station.NEWEST_FIRMWARE))
    asked = "The Driver Station's \"Please update Radio firmware\"" if fw["asked"] else ""
    if have < station.MIN_FIRMWARE:
        return _check("dslog-radio-firmware", "warn", f"The robot radio had old firmware: {v}",
                      f"{where}, the Driver Station read it from the radio. {station.FIRMWARE_RULE}. Update it from "
                      "Vivid-Hosting's releases on its page (about 3 minutes; don't cut its power).")
    if have < station.NEWEST_FIRMWARE:
        return _check("dslog-radio-firmware", "info", f"The robot radio had firmware {v}; {newest} is newer",
                      f"{where}, the Driver Station read it from the radio. It is new enough for the 2026 events. Update it "
                      "when there is time, never just before a match.")
    return _check("dslog-radio-firmware", "ok", f"The robot radio's firmware was current: {v}",
                  f"{where}, the Driver Station read it from the radio. "
                  + (f"{asked} is a false alarm: {newest} was the newest there was when this version of Sloth Tune was "
                     "made. Leave the radio as it is, unless its releases page now has a newer one." if asked else
                     "It is the newest this version of Sloth Tune knows of."))


def _overrun_steps(events):
    """Decision 510: what WPILib's own timing says of the late loops, or None with too little of it. After
    "Loop time of 0.02s overrun" it lists how long each part of the loop took. ``{"lists", "step", "count",
    "ms"``: of that many lists, the part that was slowest most often, in how many, and its typical time;
    ``"sched"``: how many lists the command scheduler printed (it does when it alone runs over the loop), and
    ``"sched_step"``, ``"sched_ms"``: the slowest part there most often}``."""
    loop, sched, lists, sched_lists = {}, {}, 0, 0
    for _, text in events:
        steps = {}
        for name, sec in _STEP.findall(text or ""):
            try:
                steps[name.strip()] = max(steps.get(name.strip(), 0.0), float(sec))
            except ValueError:
                pass
        mine = {k: v for k, v in steps.items() if _LOOP_STEP.match(k) and v > 0}
        rest = {k: v for k, v in steps.items() if not _LOOP_STEP.match(k) and v > 0}
        if mine:
            lists += 1
            k = max(mine, key=mine.get)
            loop.setdefault(k, []).append(mine[k])
        if rest:
            sched_lists += 1
            k = max(rest, key=rest.get)
            sched.setdefault(k, []).append(rest[k])
    if lists < STEPS_MIN:
        return None
    step = max(loop, key=lambda k: len(loop[k]))
    if 2 * len(loop[step]) < lists:
        return None
    named = max(sched, key=lambda k: len(sched[k])) if sched else None
    return {"lists": lists, "step": step, "count": len(loop[step]), "ms": round(1000 * _pct(loop[step], 0.5)),
            "sched": sched_lists, "sched_step": named, "sched_ms": round(1000 * _pct(sched[named], 0.5)) if named else None}


def overrun_step_words(st):
    """:func:`_overrun_steps` as sentences for a person, "" without any."""
    if not st:
        return ""
    out = (f"WPILib timed the parts of {st['lists']} late loops: {st['step']} was the slowest in {st['count']}, "
           f"{st['ms']} ms typically. ")
    if st["step"] == "robotPeriodic()":
        if 2 * st["sched"] >= st["count"]:
            return out + (f"The command scheduler ran long too, most often in {st['sched_step']} ({st['sched_ms']} ms): "
                          "look there first.")
        said = "never did" if not st["sched"] else f"did {_n_times(st['sched'])}"
        # A quiet scheduler proves only that the commands stayed under the loop's 20 ms: what is over that is the rest's.
        rest = st["ms"] - LOOP_MS
        out += f"The command scheduler says so when the commands alone take over 20 ms, and it {said}"
        return out + (f": so {rest:.0f} ms or more of it is what robotPeriodic() runs besides the commands (Sloth Tune's own "
                      "library is there too). Look there, then at the commands." if rest >= 1 else
                      ". Look at the commands and at what else robotPeriodic() runs.")
    if st["step"] in ("SmartDashboard.updateValues()", "Shuffleboard.update()"):
        return out + "That is sending the dashboard its data: send fewer things, or send them less often."
    if st["step"] == "LiveWindow.updateValues()":
        return out + "That is LiveWindow sending every sensor's value: LiveWindow.disableAllTelemetry() stops it."
    return out + f"Look at what the robot code does in {st['step']}."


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


# Decision 482: the Driver Station's own reading of the laptop it runs on, in a line it logs every 10 s
# ("... DS Laptop: CPU 26% Batt 35%."). Nothing read it.
_LAPTOP = re.compile(r"DS Laptop: CPU (\d+)% Batt (\d+)%")
LAPTOP_MIN_LINES = 6            # a minute of readings before anything is said
LAPTOP_FELL = 2                 # battery points under where it had been: on battery (on its charger it only rises)
LAPTOP_LOW_PCT = 30             # on battery and under this: close to where Windows starts saving power hard
LAPTOP_BUSY_PCT = 85            # half its readings at this or more: busy enough to send late (the reading tops out near 91)


def _laptop(events):
    """Decision 482: what the Driver Station said about its own laptop, or None with under LAPTOP_MIN_LINES
    readings: ``cpu_pct`` (its middle CPU reading), ``battery`` (``{"from", "to"}``: the largest fall of
    its battery number, from the highest it had been to the lowest after; None when it never fell
    LAPTOP_FELL points) and ``lines``."""
    pts = [(int(m.group(1)), int(m.group(2))) for m in (_LAPTOP.search(t) for _, t in events if t) if m]
    if len(pts) < LAPTOP_MIN_LINES:
        return None
    cpu = sorted(c for c, _ in pts)
    return {"lines": len(pts), "cpu_pct": cpu[len(cpu) // 2], "battery": _battery_fell([b for _, b in pts])}


def _battery_fell(readings):
    """The largest fall of a laptop's battery number, ``{"from", "to"}``, or None under LAPTOP_FELL points."""
    high, fall = -1, None
    for b in readings:
        high = max(high, b)
        if high - b >= LAPTOP_FELL and (fall is None or high - b > fall[0] - fall[1]):
            fall = (high, b)
    return {"from": fall[0], "to": fall[1]} if fall else None


def laptop_battery(s, where="In the last session"):
    """Decision 482: the laptop running on battery as a finding, ``{"level", "title", "why"}``, or None when
    its battery number never fell. "warn" when it fell under LAPTOP_LOW_PCT, or when the same session shows
    the link suffering (the roboRIO lost the Driver Station while enabled, or the Driver Station said it fell
    behind); else "info": at an event every match is driven on the laptop's battery, and that alone is no
    trouble."""
    b = ((s or {}).get("laptop") or {}).get("battery")
    if not b:
        return None
    told = s.get("told") or {}
    outs = sum(x["n"] for x in told.get("timeouts") or [] if x.get("enabled") is not False)
    slow = told.get("ds_slow") or 0
    also = ([f"the roboRIO stopped hearing the Driver Station {_n_times(outs)}"] if outs else []) \
        + ([f"the Driver Station said it fell behind {_n_times(slow)}"] if slow >= DS_SLOW_MIN else [])
    low = b["to"] < LAPTOP_LOW_PCT
    return {"level": "warn" if low or also else "info",
            "title": f"The Driver Station laptop ran on battery: {b['from']}% down to {b['to']}%",
            "why": f"{where}, the Driver Station's own reading of its laptop's battery fell from {b['from']}% to {b['to']}%: "
                   "it was not on its charger, or the charger was not keeping up. On battery, Windows can slow the "
                   "laptop and let its Wi-Fi adapter save power, and both make the link to the robot worse. "
                   + (f"In the same session, {_and(also)}. " if also else "")
                   + "At home, plug the laptop in whenever the robot is driven. For a match, which is driven on the "
                     "battery, go out charged, with Windows on Best performance and 'Allow the computer to turn off "
                     "this device' unticked on the network adapter (Device Manager, the adapter, Power Management)."}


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


# ------------------------------------------------------------------------ what the robot said in words
# Decision 476. The robot code and its libraries say what went wrong, and the Driver Station keeps
# every line. Each pattern is the library's own wording: WPILib's RobotBase and DriverStation, REVLib,
# YAGSL, PhotonLib, Redux's Canandgyro, the Driver Station itself, and Sloth Tune's own motor check
# (MotorGuard.java; a test holds the two together).
CRASH_GROUP_S = 5.0             # WPILib prints one crash as several lines: this close together is one crash
CAMERA_BOOT_S = 90.0            # a camera computer still booting is not a missing one: said for longer than this
JOYSTICK_MIN_S = 5              # a controller plugged in a moment late is nothing: missing for this long is
DS_SLOW_MIN = 5                 # the Driver Station falls behind once or twice as it starts: this often is a finding
SPARK_CONFIG_MIN = 3            # one late answer as the code starts is a busy bus: this many is a controller not there
# Decision 485: REVLib has two kinds of "timed out". As the code sets a controller up ("Set parameter ID",
# "Persist Parameters", "Unable to retrieve SPARK firmware version") it is a setting that wasn't taken.
# "Period Status" (also "Frame Mgr: Period Status") is a report the controller sends by itself, which the
# code read and which had not come: a controller that went off the bus while the code ran. In the real
# session where five controllers dropped mid-drive, these lines began within 4 s of Sloth Tune's motor
# check saying so, and ran on to the end of the session.
SPARK_QUIET = "Period Status"
SPARK_QUIET_MIN = 3             # one late report as the code starts is nothing: said in this many seconds is a controller gone quiet
SPARK_QUIET_NEAR_S = 10.0       # REVLib's first line this close to the motor check's is the same controller dropping off
CAN_GONE_TOGETHER_S = 2.0       # controllers that dropped this close together went for one reason
_CRASH = re.compile(r"Unhandled exception instantiating robot|Could not instantiate robot"
                    r"|The robot program quit unexpectedly|Unhandled exception: ")
_CRASH_SAID = re.compile(r"Unhandled exception(?: instantiating robot \S+|:)\s+(\S.*)", re.S)
_FRAME = re.compile(r"([\w.$<>]*)\((\w+\.java):(\d+)\)")
_JOYSTICK = re.compile(r"Joystick (Button|Axis|POV) (\d+) on port (\d+) not available")
_DS_SLOW = "Driver Station not keeping up with protocol rates"
_SPARK_KIND = re.compile(r"object created for CAN ID (\d+), which is not a (SPARK MAX|SPARK Flex)")
_SPARK_SAID = re.compile(r"((?:\[Spark (?:Max|Flex)\] IDs: \d+(?:, ?\d+)*, )+)"
                         r"(timed out while waiting for [^\n]{1,60}?(?=: HAL|\n|$)|Unable to retrieve SPARK firmware version)")
_SPARK_IDS = re.compile(r"\[Spark (Max|Flex)\] IDs: (\d+(?:, ?\d+)*)")
_YAGSL_CONFIG = re.compile(r"Failure configuring motor (\d+)")
_CAN_GONE = re.compile(r"\[motors\] ([^\[\]:.]{1,40}?) dropped off the CAN bus")
# Decision 496: the same check saying it is heard again. Every library that says the one says the other.
_CAN_BACK = re.compile(r"\[motors\] ([^\[\]:.]{1,40}?) is back on the CAN bus")
# Decision 490: the same check saying a controller restarted because its power dropped out (MotorGuard.java).
_GYRO_REBOOT = "[motors] The gyro lost power for a moment and restarted"      # decision 621
_REBOOTED = re.compile(r"\[motors\] ([^\[\]:.]{1,40}?) rebooted: it lost power")
REBOOT_NEAR_S = 5.0             # a reboot this soon before controllers dropped off the bus is the same trouble
# Decision 492: a library from before 2026-12-27 read the reset flag from a fault report that had already timed
# out as a controller dropped (REVLib said so in the same instant, in the one saved session with the line). So
# a reboot said this soon before the same controller is said to drop is not counted as a reboot.
REBOOT_DOUBT_S = 2.0
_NEWER_LIBRARY = " If the library on the robot is newer, it did lose power: check its power leads too."
_GYRO_SET = re.compile(r"(\d+) settings could not be applied to Canandgyro\[device_id=(\d+)\]")
_CAMERA = (("none", re.compile(r"Could not find \*\*any\*\* PhotonVision coprocessors")),
           ("name", re.compile(r"PhotonVision coprocessor at path (\S+) not found on NetworkTables")),
           ("started", re.compile(r"PhotonVision coprocessor at path (\S+) has not reported a message interface UUID")),
           ("clock", re.compile(r"PhotonVision coprocessor at path (\S+) is not connected to the TimeSyncServer")),
           ("version", re.compile(r"Photon version (\S+) \(message definition version [^)]*\) does not match "
                                  r"coprocessor version (\S+)")))
_RAILS = re.compile(r"Rail Faults: ((?:[\d.]+V - \d+(?:, )?)+)")
# Decision 478: the roboRIO's own count of the times it stopped hearing the Driver Station and switched its
# outputs off (the Driver Station's CAN/Power tab: Comms Faults). The Driver Station logs the line when
# the count changes, and as a session starts.
_TIMEOUTS = re.compile(r"Communications Timeout: (\d+) Input Voltage Brownouts: (\d+)")
TIMEOUT_START_S = 2.0           # a count logged this early is where the session started, not a timeout in it
TIMEOUT_ENABLED_S = 5.0         # enabled within this long before one: it stopped a robot being driven
FELT_DROP_S = 0.12              # decision 635: a drop this long while enabled is a robot that hesitates
TIMEOUT_NEAR_S = 3.0            # what else the log shows this close to one is about the same moment
# Measured on the real sessions (24 timeouts): this share of packets lost somewhere in the 2 s before one
# in 75% of them, against 13% of any other enabled 2 s. Laptop and roboRIO CPU were as usual.
TIMEOUT_LOSS, TIMEOUT_LOSS_S = 0.16, 2.0
# Decision 479: the Driver Station's own line for an emergency stop ("DS Spacebar EStop": its space bar,
# from any keyboard and any window on that laptop). The only wording the real sessions have.
_ESTOP = re.compile(r"\bDS (\w+) EStop\b")
ESTOP_GROUP_S = 2.0             # one press can be logged more than once
ESTOP_ENABLED_S = 5.0           # enabled within this long before one: it stopped a robot being driven
# The messages and the records are on one clock: in 13 of the 15 real presses the line comes 0.0 to 0.4 s
# before the record where the robot stops. In the other two the link was poor, and the records went on
# repeating the last thing heard (enabled) for 3.8 and 7.0 s. So the stop is looked for around the line,
# as the robot staying disabled.
ESTOP_EARLY_S, ESTOP_LATE_S = 3.0, 15.0
ESTOP_OFF_S = 3.0               # disabled this long is the stop (a robot it stopped stays off far longer)
_RAIL = re.compile(r"([\d.]+V) - (\d+)")


def _crash_words(text):
    """The exception a crash line names (``java.lang.IllegalStateException: ...``), without its stack and
    said once (the Driver Station keeps the line twice)."""
    m = _CRASH_SAID.search(text)
    if not m:
        return ""
    said = m.group(1)
    ends = [x.start() for x in (_CRASH.search(said), _FRAME.search(said), re.search(r"\s+at\s+[\w.$<>]+\(", said)) if x]
    return " ".join(said[:min(ends)].split() if ends else said.split())[:200].rstrip(" :,")


def _crash_where(text):
    """The first line of the robot's own code in a crash's stack (``Robot.java:42``), or None. The Driver
    Station's tags cut a constructor's frame down to ``<init>(Robot.java:42)``: it counts when the frame
    after it is the same file in the robot's code."""
    frames = _FRAME.findall(text)
    for i, (cls, fname, line) in enumerate(frames):
        if cls.startswith("frc.") and not cls.endswith(".Main.main"):      # Main.main starts every robot
            if i and frames[i - 1][0] == "<init>" and frames[i - 1][1] == fname:
                fname, line = frames[i - 1][1:]
            return f"{fname}:{line}"
    return None


def _told(events):
    """Decision 476: what the robot code and its libraries told the Driver Station in words, or None when
    they said none of it.

    ``crashes`` ``[{"at_s", "text", "where", "starting"}]``: the exception, the first line of the robot's
    own code in its stack, and whether the code was still starting. ``joystick`` ``[{"what", "port",
    "times"}]``: a button or axis the code read that no controller had. ``ds_slow``: the times the Driver
    Station said it fell behind. ``spark_kind`` ``[{"id", "made_as"}]``: a controller that is not the kind
    the code makes it. ``spark_config`` ``[{"id", "kind", "said", "times"}]``: a SPARK that didn't answer
    as the code set it up. ``spark_quiet`` ``[{"id", "kind", "said", "times", "from_s", "to_s"}]`` (decision
    485): a SPARK whose own reports stopped coming, with the first and last second REVLib said so.
    ``can_gone`` ``[{"name", "times", "at_s"}]``: Sloth Tune's motor check, off the CAN bus, with the second
    it first said so, and ``said_reboot_s`` when the check said that controller had rebooted this long before
    (within :data:`REBOOT_DOUBT_S`: not a reboot, decision 492). ``rebooted`` ``[{"name", "times", "at_s",
    "then_gone_s"}]`` (decision 490): the same check saying a controller restarted because it lost power, when it
    first said so, and how long after it another controller dropped off the bus (only when one did within
    :data:`REBOOT_NEAR_S`); never one said as the controller itself dropped. ``gyro_config`` ``[{"id", "settings"}]``. ``gyro_reboot`` ``{"times", "at_s"}`` (decision 621). ``camera`` ``[{"kind", "name", "times", "span_s"}]``:
    PhotonLib's "none" (no camera computer), "name", "started", "clock" or "version" (with ``lib`` and
    ``coprocessor``). ``rails`` ``{"5V": 2}``: the roboRIO's own rails that faulted. ``timeouts`` ``[{"at_s", "n"}]`` (decision
    478): each time the roboRIO's count of communication timeouts went up, and by how many;
    :func:`summary` adds ``enabled`` and ``with`` to each (:func:`_timeouts_seen`). ``estops``
    ``[{"at_s", "by"}]`` (decision 479): each emergency stop the Driver Station logged, ``by`` "space" for
    its space bar, else its own word; :func:`summary` adds ``enabled``, ``stopped`` and ``again_s``
    (:func:`_estops_seen`).

    ``library_loop`` ``{"times", "ms", "max_ms", "over_ms", "parts": [{"name", "ms"}]}`` (decision 488): Sloth
    Tune's robot library saying what its own call cost each loop while the robot ran: how many times it said
    so, the middle and the worst of its five-second averages, the limit it says it over, and its biggest
    parts. What it says as the code starts (:data:`LIBRARY_START_S`) is the start, and is left out.
    ``late_loops`` ``{"times", "late", "s", "over_ms", "worst_ms", "gc", "own", "other"}`` (decision 489): the
    library's count of the loops that ran late while enabled, in how many seconds enabled, the longest, and
    how many it put under garbage collection, its own call and the robot's other code.

    ``times`` is the number of different seconds a thing was said in: the Driver Station keeps each
    warning twice, with and without where it came from."""
    crashes, last = [], None
    joy, slow, kinds, cfg, gone, gyro, cams, rails = {}, set(), {}, {}, {}, {}, {}, {}
    timeouts, counted, estops, quiet = [], None, [], {}
    loops, loop_said, began, late = [], {}, None, []
    reboots, gone_at, back_at, gyro_at = {}, {}, {}, []
    for t, text in events:
        if not text:
            continue
        sec = int(t)
        if _CRASH.search(text):
            if last is None or t - last > CRASH_GROUP_S:
                crashes.append({"at_s": round(t, 1), "text": "", "where": None, "starting": False})
            last, c = t, crashes[-1]
            c["text"] = c["text"] or _crash_words(text)
            c["where"] = c["where"] or _crash_where(text)
            c["starting"] = c["starting"] or "instantiat" in text
        for kind, num, port in _JOYSTICK.findall(text):
            joy.setdefault((f"{kind} {num}", int(port)), set()).add(sec)
        if _DS_SLOW in text:
            slow.add(sec)
        if began is None or _PROGRAM_START in text:
            began = t           # a match log's console has no such line: its first line stands for the start
        for m in _LOOP_COST.finditer(text):
            if t - began >= LIBRARY_START_S and t - loop_said.get(m.group(0), -1e9) > LIBRARY_SAME_S:
                loops.append((float(m.group(1)), float(m.group(2)), _LOOP_PART.findall(m.group(3))))
            loop_said[m.group(0)] = t
        for m in _LATE_LOOPS.finditer(text):
            if t - loop_said.get(m.group(0), -1e9) > LIBRARY_SAME_S:
                late.append([int(x) for x in m.groups()])
            loop_said[m.group(0)] = t
        for cid, made in _SPARK_KIND.findall(text):
            kinds[int(cid)] = made
        for m in _SPARK_SAID.finditer(text):
            said = " ".join(m.group(2).split())
            into = quiet if SPARK_QUIET in said else cfg        # decision 485
            for model, ids in _SPARK_IDS.findall(m.group(1)):
                for cid in re.findall(r"\d+", ids):
                    d = into.setdefault(int(cid), {"kind": None, "said": Counter(), "secs": set()})
                    d["kind"] = "SPARK MAX" if model == "Max" else "SPARK Flex"
                    d["said"][said] += 1
                    d["secs"].add(sec)
        for cid in _YAGSL_CONFIG.findall(text):
            d = cfg.setdefault(int(cid), {"kind": None, "said": Counter(), "secs": set()})
            d["said"][f"Failure configuring motor {cid}"] += 1
            d["secs"].add(sec)
        for name in _CAN_GONE.findall(text):
            gone.setdefault(name.strip(), set()).add(sec)
            gone_at.setdefault(name.strip(), []).append(t)
        for name in _CAN_BACK.findall(text):
            back_at.setdefault(name.strip(), []).append(t)
        for name in _REBOOTED.findall(text):
            reboots.setdefault(name.strip(), []).append(t)
        if _GYRO_REBOOT in text and (not gyro_at or t - gyro_at[-1] > LIBRARY_SAME_S):
            gyro_at.append(t)
        for n, cid in _GYRO_SET.findall(text):
            gyro[int(cid)] = max(gyro.get(int(cid), 0), int(n))
        for kind, pat in _CAMERA:
            for m in pat.finditer(text):
                name = None if kind in ("none", "version") else m.group(1).rstrip("/").rsplit("/", 1)[-1]
                d = cams.setdefault((kind, name), {"kind": kind, "name": name, "secs": set(), "first": t, "last": t})
                d["secs"].add(sec)
                d["last"] = max(d["last"], t)
                if kind == "version":
                    d["lib"], d["coprocessor"] = m.group(1), m.group(2).rstrip(".!,")
        for m in _RAILS.finditer(text):
            for rail, n in _RAIL.findall(m.group(1)):
                rails[rail] = max(rails.get(rail, 0), int(n))
        for n, _ in _TIMEOUTS.findall(text):
            n = int(n)
            if counted is None and t <= TIMEOUT_START_S:
                counted = n
            elif n > (counted or 0):
                timeouts.append({"at_s": round(t, 1), "n": n - (counted or 0)})
            counted = n
        for by in _ESTOP.findall(text):
            if not estops or t - estops[-1]["t"] > ESTOP_GROUP_S:
                estops.append({"t": t, "at_s": round(t, 1), "by": "space" if by == "Spacebar" else by})
    out = {}
    if crashes:
        out["crashes"] = crashes
    if joy:
        out["joystick"] = [{"what": what, "port": port, "times": len(secs)}
                           for (what, port), secs in sorted(joy.items(), key=lambda kv: (-len(kv[1]), kv[0][1], kv[0][0]))]
    if slow:
        out["ds_slow"] = len(slow)
    if loops:
        parts = {}
        for _, _, found in loops:
            for name, ms in found:
                parts.setdefault(name.strip(), []).append(float(ms))
        # A part the library left out of a report took less than the five it named: counted as nothing.
        top = sorted(parts.items(), key=lambda kv: (-sum(kv[1]), kv[0]))[:LIBRARY_PARTS]
        out["library_loop"] = {"times": len(loops), "ms": round(_pct([x[0] for x in loops], 0.5), 1),
                               "max_ms": round(max(x[0] for x in loops), 1), "over_ms": loops[0][1],
                               "parts": [{"name": n, "ms": round(sum(v) / len(loops), 1)} for n, v in top]}
    if late:
        out["late_loops"] = {"times": len(late), "late": sum(x[0] for x in late), "s": sum(x[1] for x in late),
                             "over_ms": late[0][2], "worst_ms": max(x[3] for x in late), "gc": sum(x[4] for x in late),
                             "own": sum(x[5] for x in late), "other": sum(x[6] for x in late)}
    if kinds:
        out["spark_kind"] = [{"id": i, "made_as": kinds[i]} for i in sorted(kinds)]
    if cfg:
        out["spark_config"] = [{"id": i, "kind": d["kind"], "said": d["said"].most_common(1)[0][0], "times": len(d["secs"])}
                               for i, d in sorted(cfg.items())]
    if quiet:
        out["spark_quiet"] = [{"id": i, "kind": d["kind"], "said": d["said"].most_common(1)[0][0], "times": len(d["secs"]),
                               "from_s": min(d["secs"]), "to_s": max(d["secs"])} for i, d in sorted(quiet.items())]
    if gone:        # in the order they dropped
        out["can_gone"] = [{"name": n, "times": len(secs), "at_s": min(secs)} for n, secs in gone.items()]
        # Decision 496: how long each was gone, where the check said it was back. ``backs``: how many of its
        # drops came back; ``back_s``: the longest it took; ``still``: the last one never did.
        for g in out["can_gone"]:
            went, backs = sorted(gone_at.get(g["name"]) or []), sorted(back_at.get(g["name"]) or [])
            if not backs:
                continue
            away = [b - a for a, nxt in zip(went, went[1:] + [float("inf")])
                    for b in [next((b for b in backs if a <= b <= nxt), None)] if b is not None]
            g["backs"] = len(away)
            if away:
                g["back_s"] = round(max(away), 1)
            if backs[-1] < went[-1]:
                g["still"] = True
    if reboots:     # in the order they rebooted
        real = []
        for n, ts in sorted(reboots.items(), key=lambda kv: min(kv[1])):
            # Decision 492: said as the controller itself dropped off the bus, it is not a reboot.
            own = gone_at.get(n) or []
            doubt = [g - x for x in ts for g in own if 0 <= g - x <= REBOOT_DOUBT_S]
            if doubt:
                next(g for g in out["can_gone"] if g["name"] == n)["said_reboot_s"] = round(min(doubt), 1)
            ts = [x for x in ts if not any(0 <= g - x <= REBOOT_DOUBT_S for g in own)]
            if not ts:
                continue
            d = {"name": n, "times": len({int(x) for x in ts}), "at_s": round(min(ts), 1)}
            ahead = [g - x for x in ts for m, gs in gone_at.items() if m != n for g in gs if 0 <= g - x <= REBOOT_NEAR_S]
            if ahead:
                d["then_gone_s"] = round(min(ahead), 1)
            real.append(d)
        if real:
            out["rebooted"] = real
    if gyro_at:
        out["gyro_reboot"] = {"times": len(gyro_at), "at_s": round(gyro_at[0], 1)}
    if gyro:
        out["gyro_config"] = [{"id": i, "settings": gyro[i]} for i in sorted(gyro)]
    if cams:
        out["camera"] = [dict({k: v for k, v in d.items() if k not in ("secs", "first", "last")},
                              times=len(d["secs"]), span_s=round(d["last"] - d["first"], 1))
                         for _, d in sorted(cams.items(), key=lambda kv: (kv[0][0], kv[0][1] or ""))]
    rails = {k: v for k, v in rails.items() if v}
    if rails:
        out["rails"] = rails
    if timeouts:
        out["timeouts"] = timeouts
    if estops:
        out["estops"] = [{"at_s": x["at_s"], "by": x["by"]} for x in estops]
    return out or None


def felt(drop):
    """Decision 635: whether a dropped link (one of a summary's ``drops``) reached the driving: the robot was
    enabled, and it lasted FELT_DROP_S or the roboRIO switched the motors off beside it (``"cut"``). In the real
    sessions 11 of the 18 that came while enabled were neither: nearly all 0.06 s, with the motors left on."""
    return bool(drop.get("while_enabled") and (drop["length_s"] >= FELT_DROP_S or drop.get("cut")))


def _drops_cut(drops, told):
    """``"cut": True`` on each drop the roboRIO switched the motors off beside (TIMEOUT_NEAR_S)."""
    for x in (told or {}).get("timeouts") or []:
        for d in drops:
            if x.get("enabled") and d["at_s"] - TIMEOUT_NEAR_S <= x["at_s"] <= d["at_s"] + d["length_s"] + TIMEOUT_NEAR_S:
                d["cut"] = True


def _timeouts_seen(told, log, lk, events):
    """Decision 478: for each time the roboRIO's count of communication timeouts went up, ``enabled``
    (the robot was enabled within TIMEOUT_ENABLED_S before it) and ``with``, what else the session
    shows beside it: ``"drop"`` (a drop within TIMEOUT_NEAR_S: the Driver Station heard nothing from
    the robot either), ``"loss"`` (TIMEOUT_LOSS of its packets or more lost somewhere in the
    TIMEOUT_LOSS_S before: a burst too short to be a drop), ``"slow"`` (the Driver Station said within
    TIMEOUT_NEAR_S that it was not keeping up) or None. Changes ``told`` in place and returns it.

    A freeze of the robot program is not one of them: in the real sessions Sloth Tune's own tests froze
    the loop every few seconds (decision 474), so one was near almost any moment."""
    if not (told or {}).get("timeouts"):
        return told
    near = lambda t, spans: any(a - TIMEOUT_NEAR_S <= t <= a + s + TIMEOUT_NEAR_S for a, s in spans)  # noqa: E731
    drops = [(x["t"], x["s"]) for x in lk["drops"]]
    slow = [(t, 0.0) for t, text in events if text and _DS_SLOW in text]
    en, loss = log["enabled"], log["loss"]
    for x in told["timeouts"]:
        i = min(int(x["at_s"] / PERIOD), len(en) - 1)
        x["enabled"] = any(en[max(0, i - int(TIMEOUT_ENABLED_S / PERIOD)):i + 1])
        lost = max(loss[max(0, i - int(TIMEOUT_LOSS_S / PERIOD)):i + 1], default=0.0)
        x["with"] = ("drop" if near(x["at_s"], drops) else "loss" if lost >= TIMEOUT_LOSS
                     else "slow" if near(x["at_s"], slow) else None)
    return told


def _estops_seen(told, log):
    """Decision 479: for each emergency stop, ``enabled`` (the robot was enabled within ESTOP_ENABLED_S
    before it), ``stopped`` (the log shows the robot go disabled and stay so, around the line) and
    ``again_s``: how long after that stop the robot was enabled again in this session, None when it
    never was. Changes ``told`` in place and returns it.

    In the real sessions (15 presses, all the space bar, all with the robot enabled) the robot was
    enabled again in the same session after seven: six of them 18 to 55 s after the stop, one after 12
    minutes. The roboRIO never went quiet for more than 0.4 s in between, so it did not reboot:
    restarting the robot code cleared it. WPILib's Driver Station page says the roboRIO must be
    rebooted, so every place that says how to clear one gives both: restart the code; if it stays,
    reboot (decision 481)."""
    en = log.get("enabled") or []
    if not (told or {}).get("estops") or not en:
        return told
    for x in told["estops"]:
        i = min(int(x["at_s"] / PERIOD), len(en) - 1)
        x["enabled"] = any(en[max(0, i - int(ESTOP_ENABLED_S / PERIOD)):i + 1])
        # The stop: the first stretch of ESTOP_OFF_S with the robot not enabled. One record that reads so
        # is only a packet the Driver Station missed.
        need, quiet, off = int(ESTOP_OFF_S / PERIOD), 0, None
        for j in range(max(0, i - int(ESTOP_EARLY_S / PERIOD)), min(len(en), i + int((ESTOP_LATE_S + ESTOP_OFF_S) / PERIOD))):
            quiet = 0 if en[j] else quiet + 1
            if quiet >= need:
                off = j - need + 1
                break
        x["stopped"] = off is not None
        back = None if off is None else next((j for j in range(off + need, len(en)) if en[j]), None)
        x["again_s"] = None if back is None else round((back - off) * PERIOD)
    return told


# Decision 477: what a robot's own match log can hold of that. Not a crash: the log stops before those
# words are written. Not the rails or falling behind: those are the Driver Station's own lines.
CONSOLE_TOLD = ("joystick", "spark_kind", "spark_config", "spark_quiet", "can_gone", "gyro_config", "camera",
                "library_loop", "late_loops", "rebooted", "gyro_reboot")


def told_from_console(lines):
    """Decision 477: the same reading (:func:`_told`) of what the robot code printed, from its own match
    log (AdvantageKit's ``Console`` output, ``[(seconds, text)]``; one record can hold several lines).
    For the laptop that pulled the robot's logs and never ran its Driver Station. None with none of it.

    A match log keeps a value only when it changes, so a line printed again word for word with nothing
    else between is kept once: ``times`` is the least it was said, and a warning that only repeats (no
    camera computer, a button no controller has) seldom passes the limits made for the Driver Station's
    log. Missing one of those is the safe way to be wrong."""
    told = _told([(t, str(text or "")) for t, text in lines or []]) or {}
    return {k: told[k] for k in CONSOLE_TOLD if k in told} or None


def _and(xs, most=4):
    """``a``, ``a and b``, ``a, b and c``; past ``most``, the first ``most`` and how many more."""
    xs = [str(x) for x in xs]
    if len(xs) > most:
        return ", ".join(xs[:most]) + f" and {len(xs) - most} more"
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def _n_times(n):
    return f"{n} time{'s' if n != 1 else ''}"


def _before(s):
    """``0.5 s before``; under a tenth of a second, ``in the same moment``."""
    return f"{s:g} s before" if s >= 0.1 else "in the same moment"


def _after(s):
    return f"{s:g} s later" if s >= 0.1 else "in the same moment"


def spark_name(d):
    """``SPARK MAX 2``, or ``motor 2`` when only YAGSL named it."""
    return f"{d['kind']} {d['id']}" if d.get("kind") else f"motor {d['id']}"


def _revlib_line(d):
    """REVLib's own line for one controller, as it prints it."""
    return f"[{'Spark Max' if d['kind'] == 'SPARK MAX' else 'Spark Flex'}] IDs: {d['id']}, {d['said']}"


def library_loop_words(lib):
    """Decision 488: what Sloth Tune's robot library said of its own cost (``_told``'s ``library_loop``), as
    a sentence."""
    named = _and([f"{p['name']} ({p['ms']:g} ms)" for p in lib["parts"]])
    return (f"its own call averaged {lib['ms']:g} ms a loop over five seconds"
            + (f" ({lib['max_ms']:g} ms at worst)" if lib["max_ms"] > lib["ms"] else "")
            + f", most in {named}. It says so when that is over {lib['over_ms']:g} ms, at most once a minute.")


def late_loops_blame(late):
    """Decision 489: which of the three took a session's late loops, when one took :data:`LATE_MOST` of them
    or more: "gc", "own" or "other" (:data:`LATE_BLAME`); else None."""
    key = max(("gc", "own", "other"), key=lambda k: late[k])
    return key if late["late"] and late[key] >= LATE_MOST * late["late"] else None


def late_loops_words(late):
    """Decision 489: the library's count of late loops (``_told``'s ``late_loops``), as a sentence."""
    return (f"{late['late']} robot loops ran late in {late['s']} s enabled (over {late['over_ms']} ms from one of "
            f"its calls to the next, the longest {late['worst_ms']} ms): {late['gc']} with garbage collection, "
            f"{late['own']} in Sloth Tune's own call, {late['other']} in the robot's other code.")


def reboot_kinds(names):
    """Which kinds of controller are named: a set of "steer", "drive" and "mechanism" (decision 619)."""
    return {"steer" if re.search(r"\bsteer\b", n) else "drive" if re.search(r"\bdrive\b", n) else "mechanism" for n in names}


def after_reboot(names):
    """What a controller that rebooted leaves wrong once it is back, in a sentence for each kind named: its
    own encoder starts again from zero (decision 619)."""
    kinds = reboot_kinds(names)
    return " Its own encoder starts again from zero." + "".join(text for kind, text in (
        ("steer", " A steering one leaves its pod pointing the wrong way until the robot code restarts (a Sloth Tune library "
                  "from 2026-12-28 on sets it again)."),
        ("drive", " A drive one makes the robot's place on the field jump, so an auto ends in the wrong place (a Sloth Tune library "
                  "from 2026-12-29 on puts it back)."),
        ("mechanism", " An arm or elevator that reads that encoder has its targets and limits in the wrong place until it is "
                      "homed again.")) if kind in kinds)


# Decision 623: what a restart of the robot code takes with it (both robots' code: YAGSL's heading starts at 0
# where the robot faces, PathPlanner's chooser at its default, a gain tried live at the saved one).
AFTER_RESTART = (" Once the code is back, field-relative forward is whichever way the robot faced as it started: turn the "
                 "robot to face straight away from the driver station and press the zero-gyro button. The auto chooser is back "
                 "on its default pick.")


def _out_for(r):
    """How long a restart left the robot without its code, in words."""
    return ("and it had not come back when the log ended" if r["length_s"] is None
            else f"and it was {r['length_s']:.0f} s before it reported again")


def _restart_findings(told, where, add):
    """Decision 623: the robot code starting again with the robot being driven, when no crash was printed. One
    that was printed is the crash's own line, which then says this too (:func:`told_findings`)."""
    left = [r for r in told.get("restarts") or [] if not any(_same_stop(c, r) for c in told.get("crashes") or [])]
    code, rio = [r for r in left if r["kind"] == "code"], [r for r in left if r["kind"] == "rio"]
    if code:
        r = code[0]
        add("code_restart", "dslog-code-restart", "fail",
            f"The robot code stopped with the robot enabled, and had to start again{'' if len(code) == 1 else ', ' + _n_times(len(code))}",
            f"{where}, {r['at_s']:g} s in, the robot code stopped reporting while the roboRIO went on answering, {_out_for(r)}. "
            "The robot was enabled at that moment, and every motor stopped. No error was printed. A deploy, or Restart Robot Code, "
            "with the robot enabled does this: ask first. If nobody did either, the program was ended from outside or crashed "
            "below Java: the roboRIO out of memory, or a vendor library's own fault. Look on the roboRIO for a file named "
            "hs_err_pid with that time, and at the last messages before it stopped." + AFTER_RESTART,
            [{"sub": None, "count": 1, "text": f"{x['at_s']:g} s into the session, enabled: the robot code stopped, {_out_for(x)}. "
              "The roboRIO went on answering, and no error was printed."} for x in code])
    if rio:
        r = rio[0]
        add("rio_restart", "dslog-rio-restart", "fail",
            f"The roboRIO restarted with the robot enabled{'' if len(rio) == 1 else ', ' + _n_times(len(rio))}",
            f"{where}, {r['at_s']:g} s in, everything from the robot stopped at once with the robot enabled, and then the robot code "
            f"started from the beginning, {_out_for(r)}. The roboRIO lost its power or rebooted. Robot off, tug its power plug and "
            "that lead at the PDH, then the SB50, each battery lug and the main breaker. Switching the robot off while it is enabled "
            "looks the same: ask first." + AFTER_RESTART,
            [{"sub": None, "count": 1, "text": f"{x['at_s']:g} s into the session, enabled: everything from the robot stopped at once, "
              f"then the robot code started from the beginning, {_out_for(x)}."} for x in rio])


def _same_stop(crash, restart):
    """Whether a printed crash is what a restart began with, or came while the code was still trying to start."""
    return restart["at_s"] - CRASH_GROUP_S <= crash["at_s"] <= restart["at_s"] + (restart["length_s"] or float("inf"))


def told_findings(told, where="In the last session"):
    """Decision 476: what the robot said (:func:`_told`) as findings a person reads, the worst first:
    ``[{"kind", "id", "level", "title", "why", "parts"}]``. ``id`` is the check's id; ``parts``
    ``[{"sub", "text", "count"}]`` is each thing by itself, for following it from session to session
    (``sub``: which device, None when there is only the one; controllers that went together share one
    ``sub``, so they are one trouble with a line each).

    What a session says once in passing is not a finding: a camera computer still booting
    (:data:`CAMERA_BOOT_S`), a controller plugged in a moment late (:data:`JOYSTICK_MIN_S`), the Driver
    Station falling behind as it starts (:data:`DS_SLOW_MIN`). An emergency stop (decision 479) is a
    person's act, not a fault: a "warn" to ask about. A communication timeout while disabled
    (decision 478) is an "info" line with no parts. A SPARK that answered late only once or
    twice (:data:`SPARK_CONFIG_MIN`) is an "info" line with no parts. Decision 485: REVLib saying a
    controller's own reports stopped coming is a controller off the bus, not a setting that wasn't taken.
    When Sloth Tune's motor check said a controller dropped at that moment it is that drop, told in its
    line; for a controller that never answered its settings it is told in that line; else it is its own
    finding, a warning from :data:`SPARK_QUIET_MIN` seconds of it. REVLib calls a SPARK that
    doesn't answer at all "not a SPARK MAX" too: that one is only the controller that didn't answer,
    not a wrong kind."""
    told = told or {}
    out = []

    def add(kind, cid, level, title, why, parts):
        out.append({"kind": kind, "id": cid, "level": level, "title": title, "why": why, "parts": parts})

    crashes = told.get("crashes") or []
    if crashes:
        first = next((c for c in crashes if c["text"]), crashes[0])
        starting = all(c["starting"] for c in crashes)
        why = f"{where}, the robot code stopped with " + (f"this error: {first['text']}." if first["text"] else "an error.")
        if first.get("where"):
            why += f" The first line of this robot's code in it is {first['where']}."
        why += (" It crashed while starting, so it never ran: nothing on the robot works until that is fixed."
                if starting else " While the code restarts, nothing on the robot runs.")
        drove = next((r for r in told.get("restarts") or [] if any(_same_stop(c, r) for c in crashes)), None)
        if drove:       # decision 623
            why += (f" The robot was enabled when the code stopped, {drove['at_s']:g} s into the session, {_out_for(drove)}."
                    + AFTER_RESTART)
        why += (" The whole error and its stack are in the Driver Station's console, and in its log viewer for "
                "that session. Fix it and deploy again.")
        add("crash", "dslog-crash", "fail", f"The robot code crashed {_n_times(len(crashes))}" + (" as it started" if starting else ""),
            why, [{"sub": None, "count": 1, "text": f"{c['at_s']:g} s into the session: the robot code crashed"
                   + (" as it started" if c["starting"] else "") + (f": {c['text']}" if c["text"] else "")
                   + (f" ({c['where']})." if c.get("where") else ".")} for c in crashes])
    _restart_findings(told, where, add)
    outs = told.get("timeouts") or []
    if outs:
        # Without the log beside the messages (``enabled`` not known), each counts as stopping the robot.
        on = [x for x in outs if x.get("enabled") is not False]
        n, n_on = sum(x["n"] for x in outs), sum(x["n"] for x in on)
        whens = ", ".join(f"at {x['at_s']:g} s" for x in (on or outs)[:5]) + ("..." if len(on or outs) > 5 else "")
        said = (f"{where}, the roboRIO counted {n_on or n} communication timeout{'s' if (n_on or n) != 1 else ''} ({whens}). "
                "The Driver Station's CAN/Power tab shows the same count as Comms Faults. ")
        if on:
            by = Counter(x.get("with") for x in on)
            seen = ([f"{by['drop']} came with a drop this log shows"] if by["drop"] else []) \
                + ([f"{by['loss']} with a burst of lost packets too short to be a drop ({TIMEOUT_LOSS * 100:.0f}% or more in "
                    f"the {TIMEOUT_LOSS_S:g} s before)"] if by["loss"] else []) \
                + ([f"{by['slow']} as the Driver Station said it was not keeping up"] if by["slow"] else []) \
                + ([f"{by[None]} with nothing else in the log"] if by[None] and "with" in on[0] else [])
            link = by["drop"] + by["loss"]
            add("comms_timeout", "dslog-comms-timeout", "warn",
                f"The roboRIO switched the motors off {_n_times(n_on)}: it had stopped hearing the Driver Station",
                said + "Each time, the robot was enabled and the roboRIO heard nothing from the Driver Station for long "
                "enough that it switched every motor off until it heard it again: on the floor, a twitch or a short "
                "stop. " + (f"Of those moments, {_and(seen, 9)}. " if seen else "")
                + ("Packets lost at the same moment point at the link: the radio's power and its Ethernet cable first, "
                   "then the Wi-Fi (distance, metal in the way, a busy channel). With none lost, look at the laptop: "
                   "busy, on battery, or its Wi-Fi adapter saving power." if link or not seen else
                   "With no packets lost at those moments, look at the laptop first (busy, on battery, or its Wi-Fi "
                   "adapter saving power), then the radio's power and its Ethernet cable."),
                [{"sub": None, "count": n_on,
                  "text": f"The roboRIO stopped hearing the Driver Station and switched the motors off {_n_times(n_on)} "
                          f"({whens})."}])
        else:
            add("comms_timeout", "dslog-comms-timeout", "info",
                f"The roboRIO stopped hearing the Driver Station {_n_times(n)} while disabled",
                said + "The robot was disabled each time, so nothing that was moving stopped. It still says the link "
                "was not steady.", [])
    stops = told.get("estops") or []
    if stops:
        n, space = len(stops), all(x.get("by") == "space" for x in stops)
        whens = ", ".join(f"at {x['at_s']:g} s" for x in stops[:5]) + ("..." if n > 5 else "")
        on = sum(1 for x in stops if x.get("enabled"))
        back = [x["again_s"] for x in stops if x.get("again_s") is not None]
        never = sum(1 for x in stops if x.get("stopped") and x.get("again_s") is None)
        who = "The Driver Station's space bar E-stopped the robot" if space else "The robot was E-stopped"
        why = (f"{where}, " + ("the space bar on the Driver Station laptop E-stopped the robot" if space
                              else "the Driver Station E-stopped the robot")
               + f" {_n_times(n)} ({whens})"
               + (", each time with the robot enabled" if on == n else f", {on} of them with the robot enabled" if on else "")
               + ". An emergency stop switches every motor off at once and holds until the robot code restarts "
               "(Driver Station, Diagnostics tab, Restart Robot Code, about 20 s; if it stays, Reboot roboRIO). ")
        if back:
            span = f"{min(back)} s" if min(back) == max(back) else f"{min(back)} to {max(back)} s"
            why += (f"The robot was enabled again {span} later" + ("" if len(back) == n else f" after {len(back)} of them")
                    + ((f"; after the other{'s' if never != 1 else ''}" if never == n - len(back) else f"; after {never} of them")
                       + " it was not enabled again in that session" if never else "") + ". ")
        elif never:
            why += "It was not enabled again in that session. "
        why += ("The Driver Station takes the space bar from any keyboard and any window: a space typed into a chat, a "
                "search box or a prompt on that laptop does it. While the robot is connected, type on another device. "
                "If it was pressed on purpose, find what the robot was doing: that is the thing to fix." if space else
                "The Driver Station's messages for that session say what did it. If it was pressed on purpose, find "
                "what the robot was doing: that is the thing to fix.")
        add("estop", "dslog-estop", "warn", f"{who} {_n_times(n)}", why,
            [{"sub": None, "count": n,
              "text": ("The Driver Station laptop's space bar E-stopped the robot" if space else "The robot was E-stopped")
                      + f" {_n_times(n)} ({whens})."}])
    gone = told.get("can_gone") or []
    cfg = told.get("spark_config") or []
    # Decision 485: where REVLib's "its reports stopped coming" belongs.
    silent = told.get("spark_quiet") or []
    at = [g["at_s"] for g in gone if g.get("at_s") is not None]
    same = [q for q in silent if any(abs(q["from_s"] - a) <= SPARK_QUIET_NEAR_S for a in at)]
    never = [q for q in silent if q not in same and q["id"] in {d["id"] for d in cfg}]
    alone = [q for q in silent if q not in same and q not in never]
    if gone:
        one = len(gone) == 1
        why = (f"{where}, Sloth Tune's motor check on the robot said so: '[motors] {gone[0]['name']} dropped off the CAN bus. "
               "Check its CAN plugs and the cable before it.' While a controller is gone, its motor does nothing the code "
               "asks. With the robot on, wiggle its CAN plugs and its power wires and watch for it to drop again.")
        if len(at) == len(gone) > 1 and max(at) - min(at) <= CAN_GONE_TOGETHER_S:
            why += (f" All {len(gone)} dropped in the same moment (at {min(at):g} s): one cause, not {len(gone)}. Look at what "
                    "they share: the CAN plug and cable before the first of them in the chain, and the power that feeds them.")
        # Decision 496: whether it came back. A contact that comes and goes and a plug that is out are two faults.
        came = [g for g in gone if g.get("backs") and not g.get("still")]
        left = [g for g in gone if g not in came]
        blink = ("a contact that opened for a moment and closed again. That is a plug that isn't latched, a wire broken "
                 "inside its insulation or a crimp that has lost its grip, and it will do it again.")
        if came:
            longest = max(g.get("back_s") or 0 for g in came)
            who = (("Each time it was" if came[0]["backs"] > 1 else "It was") if one else
                   "They were all" if not left else
                   f"{_and([g['name'] for g in came])} {'was' if len(came) == 1 else 'were'}")
            why += (f" {who} back on the bus, {longest:g} s later"
                    + (" at the longest" if len(came) > 1 or came[0]["backs"] > 1 else "") + f": {blink}")
        if one and left and left[0].get("backs"):
            g = left[0]
            why += (f" It came back {_n_times(g['backs'])}, {g['back_s']:g} s later at the longest, but the motor check never "
                    "said it was back after its last drop: gone to the end. A contact that opened and closed, and then "
                    "stayed open: a plug working its way out, or a wire breaking through.")
        elif left:
            who = ("it was" if one else "any of them was" if not came else
                   f"{_and([g['name'] for g in left])} {'was' if len(left) == 1 else 'were'}")
            why += (f" The motor check never said {who} back: gone to the end. A contact that comes and goes would have "
                    "come back, so look for a plug that is out or a wire broken through.")
        # Decision 490: a controller that lost power just before says which of the two to start with.
        ahead = [r for r in told.get("rebooted") or [] if r.get("then_gone_s") is not None]
        if ahead:
            r = min(ahead, key=lambda d: d["then_gone_s"])
            why += (f" {r['name']} had rebooted {_before(r['then_gone_s'])} (it lost power for a moment) and stayed on "
                    "the bus. A CAN cable that comes loose doesn't restart a controller, so power was part of it: check "
                    f"the power to {r['name']} first (its PDH port, breaker, power leads and connectors), then to the "
                    "ones that dropped, then the CAN cable.")
        # Decision 492: a reboot said as the controller itself dropped is not counted.
        said = [g for g in gone if g.get("said_reboot_s") is not None]
        if said:
            why += (f" The motor check also said {_and([g['name'] for g in said])} had rebooted, "
                    f"{_before(min(g['said_reboot_s'] for g in said))} dropping. That is not counted as a reboot: a "
                    "Sloth Tune library from before 2026-12-27 could read that flag from a report that had already "
                    "timed out as the controller dropped." + _NEWER_LIBRARY)
        if same:
            last = max(q["to_s"] for q in same)
            why += (f" REVLib said so too, of {_and([spark_name(q) for q in same])}: "
                    f"'{_revlib_line(max(same, key=lambda d: d['times']))}' (a report the controller sends by itself didn't come)"
                    + (f", until {last:g} s: still gone {last - min(at):g} s after dropping, so this was not a blink."
                       if last - min(at) >= SPARK_QUIET_NEAR_S else "."))
        add("can_gone", "dslog-can-gone", "warn",
            f"{_and([g['name'] for g in gone])} dropped off the CAN bus" + (f" {_n_times(gone[0]['times'])}" if one else ""), why,
            [dict({"sub": ", ".join(x["name"] for x in gone), "count": g["times"],
                   "text": f"Sloth Tune's motor check on the robot: {g['name']} dropped off the CAN bus {_n_times(g['times'])}."
                           + (f" Back {g['back_s']:g} s later" + (" at the longest." if g["backs"] > 1 else ".")
                              if g in came and g.get("back_s") is not None else "")},
                  **({"value": g["back_s"]} if g in came and g.get("back_s") is not None else {})) for g in gone])
    reb = told.get("rebooted") or []
    if reb:
        one = len(reb) == 1
        why = (f"{where}, Sloth Tune's motor check on the robot said so: '[motors] {reb[0]['name']} rebooted: it lost power "
               "for a moment. Check its power leads, the PDH port and its breaker.' A controller restarts when its power "
               "drops out: a loose power lead or connector, a PDH terminal that isn't clamped, or the battery sagging "
               "under a heavy load. Its motor stops until it is back, and it comes back with only the settings saved "
"in it." + after_reboot([r["name"] for r in reb]))
        ahead = [r for r in reb if r.get("then_gone_s") is not None]
        if ahead and gone:
            r = min(ahead, key=lambda d: d["then_gone_s"])
            why += (f" {_and([g['name'] for g in gone if g['name'] != r['name']])} dropped off the CAN bus "
                    f"{_after(r['then_gone_s'])} (that line): the same trouble, and power was part of it (a CAN cable "
                    "that comes loose doesn't restart a controller).")
        add("rebooted", "dslog-rebooted", "warn",
            f"{_and([r['name'] for r in reb])} rebooted: {'it' if one else 'they'} lost power for a moment"
            + (f", {_n_times(reb[0]['times'])}" if one and reb[0]["times"] > 1 else ""), why,
            [{"sub": r["name"], "count": r["times"],
              "text": f"Sloth Tune's motor check on the robot: {r['name']} rebooted (it lost power for a moment), "
                      f"{_n_times(r['times'])}, first at {r['at_s']:g} s."
                      + (f" A controller dropped off the CAN bus {_after(r['then_gone_s'])}." if r.get("then_gone_s") is not None else "")}
             for r in reb])
        out[-1]["devices"] = [r["name"] for r in reb]
    if alone:
        often = [q for q in alone if q["times"] >= SPARK_QUIET_MIN]
        shown = often or alone
        top = max(shown, key=lambda d: d["times"])
        names = _and([spark_name(d) for d in shown])
        if often:
            add("spark_quiet", "dslog-spark-quiet", "warn", f"{names} stopped reporting on the CAN bus",
                f"{where}, REVLib said so: '{_revlib_line(top)}', {_n_times(top['times'])} from {top['from_s']:g} s to "
                f"{top['to_s']:g} s. The code read a value, and the controller's own report that carries it had not come. "
                "The controller went off the CAN bus (a loose CAN plug, or its power), or it restarted because its power "
                "dipped. While it doesn't report, the code works from old readings and its motor may do nothing the code "
                "asks. With the robot on, look at its status light, wiggle its CAN plugs and its power wires, and look in "
                "the REV Hardware Client for a 'has reset' sticky fault.",
                [{"sub": names, "count": d["times"],
                  "text": f"{spark_name(d)} stopped reporting on the CAN bus, {_n_times(d['times'])} "
                          f"({d['from_s']:g} to {d['to_s']:g} s): {d['said']}."} for d in often])
        else:
            add("spark_quiet", "dslog-spark-quiet", "info",
                f"{names} {'was' if len(shown) == 1 else 'were'} late with a report, {_n_times(top['times'])}",
                f"{where}, REVLib said so: '{_revlib_line(top)}'. Once or twice as the code starts is a controller that "
                "hadn't sent its first report yet: nothing to fix. If it goes on, the controller is dropping off the CAN "
                "bus.", [])
    quiet = {d["id"] for d in cfg}
    if cfg:
        often = [d for d in cfg if d["times"] >= SPARK_CONFIG_MIN]
        shown = cfg
        unknown = sorted(quiet & {k["id"] for k in told.get("spark_kind") or []})
        top = max(shown, key=lambda d: d["times"])
        said = (f"[{'Spark Max' if top['kind'] == 'SPARK MAX' else 'Spark Flex'}] IDs: {top['id']}, {top['said']}"
                if top.get("kind") and not top["said"].startswith("Failure") else top["said"])
        add("spark_config", "dslog-spark-config", "warn" if often else "info",
            f"{_and([spark_name(d) for d in shown])} didn't answer as the code set {'it' if len(shown) == 1 else 'them'} up"
            + (f", {_n_times(top['times'])}" if len(shown) == 1 else ""),
            f"{where}, the robot's libraries said so: '{said}'. The controller didn't answer on the CAN bus in time: it "
            "has no power, a CAN plug is loose, its ID isn't the one the code names, or the bus was too busy. A setting "
            "that wasn't taken keeps its old value, so that motor may run with the wrong limit, ramp or gains. Check its "
            "status light and its ID (REV Hardware Client), restart the robot code, and look for the same line."
            + (f" REVLib also couldn't tell what kind of controller is at CAN ID {_and(unknown)}, which is what it "
               "says of one that doesn't answer at all." if unknown else "")
            + (f" REVLib also said {_and([spark_name(q) for q in never])} sent none of "
               f"{'its' if len(never) == 1 else 'their'} own reports after that, until {max(q['to_s'] for q in never):g} s: "
               "not on the CAN bus all that time." if never else ""),
            [{"sub": _and([spark_name(x) for x in often]), "count": d["times"],
              "text": f"{spark_name(d)} didn't answer as the code set it up, {_n_times(d['times'])}: {d['said']}."} for d in often])
    kinds = [k for k in told.get("spark_kind") or [] if k["id"] not in quiet]
    if kinds:
        by = {}
        for k in kinds:
            by.setdefault(k["made_as"], []).append(k["id"])
        made = max(by, key=lambda m: len(by[m]))
        add("spark_kind", "dslog-spark-kind", "warn",
            "; ".join(f"CAN ID {_and(ids)}: the code says {m}, the controller is another kind" for m, ids in sorted(by.items())),
            f"{where}, REVLib said so as the code started: '{'CANSparkMax' if made == 'SPARK MAX' else 'CANSparkFlex'} object "
            f"created for CAN ID {by[made][0]}, which is not a {made}. Some functionalities may not work.' A SPARK Flex "
            "mounts on a NEO Vortex; a SPARK MAX is wired to a NEO or a NEO 550. In a YAGSL robot the kind is the motor's \"type\" in "
            "that module's json (sparkmax_... or sparkflex_...); in other code it is the class the motor is made with. Or "
            "two controllers have each other's IDs: check each ID in the REV Hardware Client.",
            [{"sub": f"CAN ID {_and([x['id'] for x in kinds])}", "count": 1,
              "text": f"REVLib: the code makes a {k['made_as']} for CAN ID {k['id']}, and the controller there is another kind."}
             for k in kinds])
    gyro = told.get("gyro_config") or []
    if gyro:
        g = gyro[0]
        add("gyro_config", "dslog-gyro-config", "warn",
            f"The Canandgyro (CAN ID {g['id']}) didn't take {g['settings']} of its settings",
            f"{where}, Redux's library said so as the code started: '{g['settings']} settings could not be applied to "
            f"Canandgyro[device_id={g['id']}]'. The gyro didn't confirm a setting in time: it wasn't on the CAN bus yet, its "
            "ID isn't the one the code names, or the bus was busy. It then runs on its old settings. Check its light and "
            "its CAN plugs, then restart the robot code.",
            [{"sub": f"CAN ID {x['id']}", "count": 1,
              "text": f"Redux's library: {x['settings']} settings could not be applied to the Canandgyro, CAN ID {x['id']}."}
             for x in gyro])
    gone = told.get("gyro_reboot")
    if gone:
        add("gyro_reboot", "dslog-gyro-reboot", "warn",
            "The gyro restarted: it lost power for a moment",
            f"{where}, Sloth Tune's library on the robot said so, {_n_times(gone['times'])}: the gyro was ready, then began to "
            "calibrate by itself, as it does when it powers on. Its heading can start over, and it calibrated on a robot that may "
            "have been moving: field-relative driving and the autos point the wrong way until the gyro is zeroed. Robot off: tug "
            "its power and CAN wires at both ends.",
            [{"sub": None, "count": gone["times"], "text": "Sloth Tune's library on the robot: the gyro lost power for a moment and "
                                                           "restarted."}])
    lib = told.get("library_loop")
    if lib:
        add("library_loop", "dslog-library-loop", "warn",
            f"Sloth Tune's own library took {lib['ms']:g} ms of the robot's {LOOP_MS:g} ms loop",
            f"{where}, Sloth Tune's robot library said so itself, {_n_times(lib['times'])}: {library_loop_words(lib)} "
            f"That leaves the robot's own code the rest of its {LOOP_MS:g} ms, so the loop runs late sooner. It is "
            "this tool's time, not the robot code's: don't look for it there. Newer versions of the library read "
            "the slow motor data (temperatures, faults, bus voltage) ten times a second, not every loop: deploy the "
            "robot with this version of Sloth Tune (Utilities, Robot code, Deploy; or py -3.12 tools/slothtune robot deploy --project <robot>), then "
            "read this again. If it still says so then, it is Sloth Tune's to fix.",
            [{"sub": None, "count": lib["times"], "text": "Sloth Tune's library: " + library_loop_words(lib)}])
    late = told.get("late_loops")
    if late:
        blame, n = late_loops_blame(late), late["late"]
        add("late_loops", "dslog-late-loops", "warn",
            {"gc": f"{late['gc']} of {n} late robot loops came with Java's garbage collection",
             "own": f"{late['own']} of {n} late robot loops were Sloth Tune's own call",
             "other": f"{late['other']} of {n} late robot loops were the robot's own code",
             None: f"{n} late robot loops: {late['gc']} with garbage collection, {late['own']} in Sloth Tune's own "
                   f"call, {late['other']} in the robot's own code"}[blame],
            f"{where}, Sloth Tune's robot library counted them: {late_loops_words(late)} Each is counted under "
            f"whatever took half or more of its extra time. {LATE_ADVICE[blame]}",
            [{"sub": LATE_BLAME.get(blame), "count": n, "text": "Sloth Tune's library: " + late_loops_words(late)}])
    cams = told.get("camera") or []
    there = [c for c in cams if c["kind"] in ("none", "started", "clock") and c["span_s"] >= CAMERA_BOOT_S]
    if there:
        c = next((x for x in there if x["kind"] == "none"), there[0])
        title, said = {
            "none": ("The robot code found no PhotonVision camera computer",
                     "Could not find **any** PhotonVision coprocessors on NetworkTables. Double check that PhotonVision "
                     "is running, and that your camera is connected!"),
            "started": (f"PhotonVision's camera {c['name']} didn't start",
                        f"PhotonVision coprocessor at path /photonvision/{c['name']} has not reported a message interface "
                        "UUID - is your coprocessor's camera started?"),
            "clock": (f"The camera computer for {c['name']} wasn't answering the robot",
                      f"PhotonVision coprocessor at path /photonvision/{c['name']} is not connected to the TimeSyncServer?"),
        }[c["kind"]]
        add("camera_gone", "dslog-camera-gone", "warn", f"{title}, for {c['span_s']:.0f} s",
            f"{where}, PhotonLib said so: '{said}' Without the camera computer the robot gets no tags, so its place on "
            "the field comes from the wheels alone. Check the camera computer's power and its network cable, then that "
            "its PhotonVision page opens (its address, port 5800).",
            [{"sub": x["name"], "count": x["times"],
              "text": "PhotonLib: " + ("no PhotonVision camera computer was found" if x["kind"] == "none" else
                                       f"the camera {x['name']} didn't start" if x["kind"] == "started" else
                                       f"the camera computer for {x['name']} wasn't answering")
                      + f", for {x['span_s']:.0f} s."} for x in there])
    named = [c for c in cams if c["kind"] == "name" and c["span_s"] >= CAMERA_BOOT_S]
    if named:
        add("camera_name", "dslog-camera-name", "warn",
            f"PhotonVision has no camera named {_and([c['name'] for c in named])}",
            f"{where}, PhotonLib said so: 'PhotonVision coprocessor at path /photonvision/{named[0]['name']} not found on "
            "NetworkTables. Double check that your camera names match!' PhotonVision was running, with other cameras. "
            "Make the camera's name on its PhotonVision page exactly the name in the robot code, capitals and spaces "
            "included.",
            [{"sub": c["name"], "count": c["times"],
              "text": f"PhotonLib: PhotonVision has no camera named {c['name']}, for {c['span_s']:.0f} s."} for c in named])
    ver = next((c for c in cams if c["kind"] == "version"), None)
    if ver:
        add("camera_version", "dslog-camera-version", "warn",
            f"PhotonLib {ver['lib']} in the robot code doesn't match PhotonVision {ver['coprocessor']} on the camera computer",
            f"{where}, PhotonLib said its version does not match the coprocessor's. The two must be the same release, or "
            "the robot code can't read what the camera sends. Update whichever is older: PhotonVision on the camera "
            "computer (its Settings page), or PhotonLib in the robot code (its vendor file).",
            [{"sub": None, "count": ver["times"],
              "text": f"PhotonLib {ver['lib']} doesn't match PhotonVision {ver['coprocessor']}."}])
    rails = told.get("rails") or {}
    if rails:
        add("rio_rail", "dslog-rails", "warn",
            "The roboRIO's " + _and([f"{k} rail faulted {_n_times(v)}" for k, v in rails.items()]),
            f"{where}, the roboRIO told the Driver Station its own count of rail faults. A rail faults when what is "
            "plugged into the roboRIO's pins shorts or draws too much, and the roboRIO shuts that rail off: every sensor "
            "or servo on it stops. Look for a pinched or chafed sensor cable, a plug on backwards or off by a pin, or too "
            "many servos on the PWM pins.",
            [{"sub": k, "count": v, "text": f"The roboRIO counted {_n_times(v)} its {k} rail faulted."} for k, v in rails.items()])
    slow = told.get("ds_slow") or 0
    if slow >= DS_SLOW_MIN:
        add("ds_slow", "dslog-ds-slow", "warn", f"The Driver Station fell behind {_n_times(slow)}",
            f"{where}, it said so itself: 'Driver Station not keeping up with protocol rates'. The laptop sent the robot "
            "its packets late, so the sticks reach the robot late and it can stutter. Most often the laptop is busy (a "
            "dashboard with camera streams, a browser, an update) or saving power. Close what isn't needed, plug the "
            "laptop in, and watch the Driver Station's timing (the gear, View Timing).",
            [{"sub": None, "count": slow, "text": f"The Driver Station said it wasn't keeping up, {_n_times(slow)}."}])
    joy = [j for j in told.get("joystick") or [] if j["times"] >= JOYSTICK_MIN_S]
    if joy:
        what = _and([f"{j['what']} on port {j['port']}" for j in joy], 3)
        add("joystick", "dslog-joystick", "warn",
            f"The code read {what}, which no controller had, for about {joy[0]['times']} s",
            f"{where}, WPILib warned once a second: 'Joystick {joy[0]['what']} on port {joy[0]['port']} not available, "
            "check if controller is plugged in'. No controller was on that port, or the one there has fewer buttons or "
            "axes than the code reads, so whatever that button or axis drives never runs. On the Driver Station's USB "
            "tab, drag the controller to the port the code uses and press a button to see it light.",
            [{"sub": f"{j['what']} on port {j['port']}", "count": j["times"],
              "text": f"WPILib: the code read {j['what']} on port {j['port']}, which no controller had, for about {j['times']} s."}
             for j in joy])
    return out


# Decision 486: the roboRIO answers the Driver Station before the robot code does, and sends its battery
# reading with or without robot code. From there to the code's first report took 10 to 17 s in the 30 real
# starts measured. In one real session it never came: 260 s of the code setting up controllers that
# didn't answer, and the tool skipped the session because it "never heard the robot".
NO_CODE_S = 30.0                # the roboRIO answering this long with no robot code: the code isn't starting
TEST_FAST_S = (2.0, 4.0)        # a test's fast status frames begin this long before its samples, and end this long after
JUDGED_MIN_S = 10.0             # enabled this long: the link, the CPU and the bus are judged on that time alone (629)
LATE_ENABLED_S = 0.5            # enabled within this long before an overrun is told: the loop was driving (634)
OVERRUN_RATE_MIN_S = 60.0       # the robot code heard this long before overruns are given as so many a minute
RIO_VOLTS = 1.0                 # with no roboRIO the battery reads 0
_PROGRAM_START = "Robot program starting"


# Decision 493: the Driver Station logs the PDH's 24 channel currents every 20 ms. While current flows they
# never read the same for long (0.2 s at most in 48 real sessions). The same row for PDH_STUCK_S, with
# PDH_STUCK_A or more in a channel and the roboRIO still heard, is the roboRIO repeating the last report it
# got from the PDH: the PDH is off the CAN bus. In the one real case it stayed so for the rest of the session
# and all through the next.
PDH_STUCK_S = 2.0
PDH_STUCK_A = 2.0
PDH_HEARD = 10                  # this many different battery/CPU/CAN readings in the run: the roboRIO was heard
PDH_CAN_S = 1.0                 # the CAN bus load is read over this long before and after it stopped
PDH_WITH_S = 5.0                # controllers said to drop this soon after it went are the same break


def pdh_gone(log):
    """Decision 493: when the PDH stopped reporting on the CAN bus, from its readings going stuck. None when
    they never did, or the log can't say: no PDH rows, or no current flowing (a row of zeros repeats anyway).

    ``at_s``: when its readings stopped changing; ``length_s``: for how long; ``to_end``: still so when the
    log ends; ``from_start``: nothing else was read before it (it stopped before this log began); ``amps``:
    what the stuck row adds up to; ``times``: how often it happened; ``can_before`` and ``can_after``: the
    CAN bus load (%) over :data:`PDH_CAN_S` before and after, None when it was so from the start."""
    rows = log.get("pdh_amps") or []
    n, need, runs, i = len(rows), int(round(PDH_STUCK_S / PERIOD)), [], 0
    while i < n:
        r = rows[i]
        if not r or max(r) < PDH_STUCK_A:
            i += 1
            continue
        j = i + 1
        while j < n and rows[j] == r:
            j += 1
        if j - i >= need and len({(round(log["volts"][x], 3), round(log["cpu"][x], 3), round(log["can"][x], 3))
                                  for x in range(i, j)}) >= PDH_HEARD:
            runs.append((i, j))
        i = j
    if not runs:
        return None
    a, b = runs[0]
    start = not any(r and max(r) > 0 for r in rows[:a])
    k = int(round(PDH_CAN_S / PERIOD))
    pct = lambda xs: round(100 * sum(xs) / len(xs)) if xs else None  # noqa: E731
    return {"at_s": round(a * PERIOD, 1), "length_s": round((b - a) * PERIOD, 1), "to_end": b >= n - 2, "from_start": start,
            "amps": round(sum(rows[a])), "times": len(runs),
            "can_before": None if start else pct(log["can"][max(0, a - k):a]),
            "can_after": None if start else pct(log["can"][a:a + k])}


def pdh_gone_words(pg):
    """One sentence for when the PDH's readings went stuck."""
    if pg.get("from_start"):
        return (f"The PDH's readings never changed in this session ({pg['length_s']:g} s, stuck at {pg['amps']:g} A in "
                "all): it was off the CAN bus before the session began.")
    return (f"The PDH's readings stopped changing at {pg['at_s']:g} s "
            + ("and stayed stuck to the end of the session" if pg.get("to_end") else "and stayed stuck")
            + f" ({pg['length_s']:g} s): it was off the CAN bus."
            + (f" It happened {_n_times(pg['times'])}." if pg.get("times", 1) > 1 else ""))


# Decision 495: the other way round. The PDH's rows changing all through the seconds around a drop means the
# roboRIO kept getting its reports: the CAN cable from the roboRIO to the PDH was whole while those
# controllers were gone. A cable that opens long enough for a controller to be called gone (half a second)
# would leave the same row at least that long, and with current flowing none repeats past 0.24 s.
PDH_STAYED_S = 5.0              # the rows are looked at this long each side of when the drop was said
PDH_STAYED_RUN = 0.4            # no row repeats this long in it: the PDH was heard all through


def pdh_stayed(log, events):
    """Decision 495: the controllers the motor check said dropped while the PDH stayed on the bus, in the
    order they were said. One is left out when the log can't tell: the PDH's rows stood still somewhere in
    those seconds (no current flowing, the link down, or the PDH gone too), or the drop came within
    :data:`PDH_STAYED_S` of either end of the log."""
    rows, said = log.get("pdh_amps") or [], {}
    for t, text in events or ():
        for name in _CAN_GONE.findall(text or ""):
            said.setdefault(name.strip(), t)
    k, need, out = int(round(PDH_STAYED_S / PERIOD)), int(round(PDH_STAYED_RUN / PERIOD)), []
    for name, t in said.items():
        at = int(t / PERIOD)
        win = rows[at - k:at + k] if at >= k else []
        if len(win) < 2 * k or any(r is None for r in win):
            continue
        run = longest = 1
        for a, b in zip(win, win[1:]):
            run = run + 1 if a == b else 1
            longest = max(longest, run)
        if longest < need:
            out.append(name)
    return out


def pdh_with(s):
    """Decisions 493 and 494: the controllers the motor check said dropped as the PDH went off the bus (up to
    a second before it, or :data:`PDH_WITH_S` after): one break took them all. Empty when the PDH never went,
    or was off before the session began."""
    pg = s.get("pdh_gone")
    if not pg or pg.get("from_start"):
        return []
    return [g["name"] for g in (s.get("told") or {}).get("can_gone") or []
            if g.get("at_s") is not None and pg["at_s"] - 1 <= g["at_s"] <= pg["at_s"] + PDH_WITH_S]


def _pdh_checks(s, where, out):
    """Decision 493: the check for a PDH that went off the bus. Controllers the motor check said dropped in
    the same moment get a sentence too (in ``out``, the checks so far): the PDH has power whenever the
    roboRIO does, so what took them all was the CAN wiring and not their power. Decision 495: controllers
    that dropped while the PDH stayed get the opposite sentence."""
    pg = s.get("pdh_gone")
    kept = [n for n in s.get("pdh_stayed") or [] if n not in pdh_with(s)]
    for c in out if kept else []:
        if c["id"] == "dslog-can-gone":      # decision 495
            one = len(kept) == 1
            c["why"] += (f" The PDH stayed on the bus while {_and(kept)} {'was' if one else 'were'} gone: its readings kept "
                         "changing all through it. So the CAN cable from the roboRIO to the PDH was whole. If "
                         f"{'it sits' if one else 'they sit'} on that cable before the PDH, this was not the cable: look at "
                         f"{'its' if one else 'their'} power first. If {'it hangs' if one else 'they hang'} off a branch, "
                         "look at where the branch joins.")
    if not pg:
        return []
    if pg["from_start"]:
        title = "The PDH was off the CAN bus" + (" all session" if pg["to_end"] else " as the session began")
        seen = (f"read the same in every record from the start ({pg['length_s']:g} s), adding up to {pg['amps']:g} A: the last "
                "report the roboRIO got from the PDH, before this session began")
    else:
        title = (f"The PDH went off the CAN bus at {pg['at_s']:g} s "
                 + ("and stayed off" if pg["to_end"] else f"for {pg['length_s']:g} s")
                 + (f", {_n_times(pg['times'])} in all" if pg["times"] > 1 else ""))
        seen = (f"read the same from {pg['at_s']:g} s " + ("to the end of the session " if pg["to_end"] else "")
                + f"({pg['length_s']:g} s), adding up to {pg['amps']:g} A")
    why = (f"{where}, the PDH's 24 channel currents, which the Driver Station logs every 20 ms, {seen}. While current "
           "flows they never read the same for more than a fraction of a second: the roboRIO was repeating the last "
           "report it got. The PDH has power whenever the roboRIO does (it feeds it), so this is the CAN wiring: the "
           "PDH's own CAN plug, or a break in the chain between the roboRIO and it.")
    before, after = pg.get("can_before"), pg.get("can_after")
    if before and after is not None and before - after >= 10 and after <= 0.75 * before:
        why += f" The CAN bus load fell from {before}% to {after}% in the same second: other devices went with it."
    # Decision 497: controllers that didn't answer as the code set them up, with the PDH off the bus before the
    # session began. The PDH has power, so the bus is broken somewhere: most likely where they are too.
    if pg["from_start"] and (s.get("told") or {}).get("spark_config"):
        for c in out:
            if c["id"] in ("dslog-spark-config", "dslog-no-code"):
                c["why"] += (" The PDH was off the CAN bus " + ("all through this session" if pg["to_end"] else
                                                                "as this session began")
                             + " too (its own line here), and it has power whenever the roboRIO does: there is a break in "
                             "the CAN wiring, and these controllers are most likely past it with the PDH. Look for that "
                             "break before their power or their IDs.")
    for c in out if pdh_with(s) else []:
        if c["id"] == "dslog-can-gone":
            # With the PDH gone in the same moment it was the bus, whichever library said so.
            c["why"] = c["why"].replace(_NEWER_LIBRARY, "")
            c["why"] += (f" The PDH went off the bus with them, at {pg['at_s']:g} s (its own line here). The PDH has power "
                         "whenever the roboRIO does, so this was not the power to these controllers: it is one break in "
                         "the CAN wiring, between the devices that stayed on the bus and the ones that left it.")
    return [_check("dslog-pdh-gone", "warn", title, why)]


def starting(log, events=()):
    """Decision 486: ``(starting_s, no_code)``. ``starting_s``: how long the roboRIO answered before the
    robot code first reported (to the end of the session when it never did); None when no roboRIO did:
    the battery read nothing, or one number all that time, which is a simulator. ``no_code``
    ``{"s", "never", "starts"}`` when that was :data:`NO_CODE_S` or longer, else None: ``never`` when the
    code never reported at all, ``starts`` the times the messages say the robot program started."""
    conn, volts = log["connected"], log["volts"]
    first = next((i for i, c in enumerate(conn) if c), len(conn))
    there = [volts[i] for i in range(first) if volts[i] >= RIO_VOLTS]
    if len({round(v, 2) for v in there}) < 2:
        return None, None
    s = round(len(there) * PERIOD, 1)
    if s < NO_CODE_S:
        return s, None
    return s, {"s": s, "never": first == len(conn), "starts": sum(1 for _, t in events if t and _PROGRAM_START in t)}


def says_without_code(s):
    """Decision 486: whether a session where the robot code never reported still says something about the
    robot: a real roboRIO answered, and the code never finished starting or crashed as it started."""
    if not s or s.get("heard_s") or not s.get("starting_s"):
        return False
    return bool(s.get("no_code")) or any(c.get("starting") for c in (s.get("told") or {}).get("crashes") or [])


def summary(log, events=(), name="", tests=None):
    """What one session's link did: drops, trip time, packet loss, brownouts, CPU, and which links
    the Driver Station's own ping found bad. Decision 436: each drop also has what the log said in the
    second before it (``volts_before``, ``signal_before``, ``mbit_before``), and ``wifi`` is the Wi-Fi
    signal and bit rate through the session (:func:`link`). ``stalls``: each time the robot program
    stopped reporting while the roboRIO was still heard (``at_s``, ``length_s``, ``while_enabled``);
    ``stall_clues``: their rhythm and the robot's own timing (:func:`_stall_clues`); ``rio``: what the
    messages say about the roboRIO's storage (:func:`_storage`); ``team``: which robot it was, when the
    messages say (:func:`_team`); ``while_enabled``: the battery, CPU and CAN use over the enabled time,
    as histograms (:func:`_while_enabled`); ``told``: what the robot code and its libraries said in
    words (:func:`_told`, decision 476; :func:`_timeouts_seen`, decision 478; :func:`_estops_seen`,
    decision 479), left out when they said none of it. ``laptop``: the Driver Station's own reading of
    the laptop it runs on (:func:`_laptop`, decision 482), None without a minute of it. ``switched_off``:
    the times the brownout flag came on only as the robot was switched off (:func:`brownouts`, decision
    483): they are not in ``brownouts``, and what the voltage read then is not in ``min_volts``.
    ``said``: whether the session has its messages at all (decision 598). ``told["restarts"]``: the times the
    robot code had to start again with the robot being driven (dsjoin.restarts, decision 623).
    ``coming_up``: the short gaps as the link came up (:func:`link`, decision 484): they are not in ``drops``.
    ``starting_s`` and ``no_code``: how long the roboRIO answered before the robot code reported, and when
    that was longer than a start takes (:func:`starting`, decision 486). ``pdh_gone``: when the PDH's
    readings went stuck, which is the PDH off the CAN bus (:func:`pdh_gone`, decision 493). ``pdh_stayed``:
    the controllers said to drop while the PDH stayed on it (:func:`pdh_stayed`, decision 495).

    Decision 474: ``tests`` is when Sloth Tune's own tests ran (:func:`test_windows` when not given). A
    stall that came as one started or ended has ``"test"``, and is left out of ``stall_clues``."""
    conn = log["connected"]
    heard = [i for i, c in enumerate(conn) if c]
    first, last = (heard[0], heard[-1]) if heard else (0, -1)
    tests = test_windows() if tests is None else tests
    lk = link(log, tests=tests)
    clues = _name_rhythm(_stall_clues([x for x in lk["stalls"] if not x.get("test")], events), tests)
    drops = [{"at_s": x["t"], "length_s": x["s"], "while_enabled": x["enabled"], "volts_before": x["volts"],
              "signal_before": x["signal"], "mbit_before": x["mbit"]} for x in lk["drops"] if not x.get("up")]
    stalls = [dict({"at_s": x["t"], "length_s": x["s"], "while_enabled": x["enabled"]},
                   **({"test": x["test"]} if x.get("test") else {})) for x in lk["stalls"]]
    on = [i for i in range(first, last + 1) if conn[i]]
    # Decision 629: 20 quiet minutes in the queue made a match's slow link and full CPU read as fine.
    # Decision 631: nor are Sloth Tune's own tests driving. A test has the swerve's controllers report every 5 ms,
    # and the bus that ran 45% full in the sessions of December 2026 ran 76% full through them.
    began = float(log.get("start") or 0.0)
    ours = [(w[0] - began - TEST_FAST_S[0], w[1] - began + TEST_FAST_S[1]) for w in tests or ()
            if w[1] - began > -10 and w[0] - began < len(conn) * PERIOD + 10]
    alone = [i for i in on if not any(a <= i * PERIOD <= b for a, b in ours)] if ours else on
    judged = [i for i in alone if log["enabled"][i]]
    driving = len(judged) * PERIOD >= JUDGED_MIN_S
    judged = judged if driving else alone or on
    late = [t for t, text in events if text and _OVERRUN.match(text)]
    own_events = [(t, text) for t, text in events if not any(a <= t <= b for a, b in ours)]      # decision 632
    own_late = sum(1 for _, text in own_events if text and _OVERRUN.match(text))
    # Decision 634: a loop that runs late while disabled moves nothing.
    near = int(round(LATE_ENABLED_S / PERIOD))
    on_events = [(t, text) for t, text in own_events
                 if any(log["enabled"][max(0, int(t / PERIOD) - near):max(0, int(t / PERIOD) + 1)])]
    on_late = sum(1 for _, text in on_events if text and _OVERRUN.match(text)) if driving else None
    trip = [log["trip_ms"][i] for i in judged]
    loss = [log["loss"][i] for i in judged]
    brown, off = brownouts(log)
    # Decision 483: what the voltage read as the robot's power went is not the battery's lowest.
    going = {i for a, n in off for i in range(a - int(round(BROWN_GONE_S / PERIOD)), a + n)}
    volts = [log["volts"][i] for i in on if log["volts"][i] > 0 and i not in going]
    bad = Counter()
    for _, text in events:
        if "ping results" in text.lower():
            for part, addr, state in _PING.findall(text.split(":", 1)[-1]):
                if state.lower() == "bad":
                    bad[(part.strip() + (f" ({addr})" if addr else "")).strip()] += 1
    msgs = Counter(re.sub(r"\d+(\.\d+)?", "#", t)[:160] for _, t in events if t and "ping results" not in t.lower())
    starting_s, no_code = starting(log, events)
    told = _estops_seen(_timeouts_seen(_told(events), log, lk, events), log)
    _drops_cut(drops, told)
    if log.get("breaks"):
        from . import dsjoin
        again = dsjoin.restarts(log)
        told = dict(told or {}, restarts=again) if again else told
    return {"name": name, "duration_s": round(len(conn) * PERIOD, 1), "heard_s": round(len(on) * PERIOD, 1),
            "starting_s": starting_s, "no_code": no_code, "pdh_gone": pdh_gone(log), "pdh_stayed": pdh_stayed(log, events),
            "said": bool(events),
            "enabled_s": round(sum(log["enabled"]) * PERIOD, 1), "drops": drops, "stalls": stalls,
            "coming_up": sum(1 for x in lk["drops"] if x.get("up")),
            "trip_ms": {"median": _pct(trip, 0.5), "p95": _pct(trip, 0.95), "max": max(trip) if trip else None},
            "loss_pct": {"mean": round(100 * sum(loss) / len(loss), 1) if loss else None,
                         "p95": round(100 * _pct(loss, 0.95), 1) if loss else None},
            "brownouts": len(brown), "switched_off": len(off), "min_volts": round(min(volts), 2) if volts else None,
            "cpu_p95_pct": round(100 * _pct([log["cpu"][i] for i in judged], 0.95), 1) if on else None,
            "can_p95_pct": round(100 * _pct([log["can"][i] for i in judged], 0.95), 1) if on else None,
            "can_typical_pct": round(100 * _pct([log["can"][i] for i in judged], 0.5), 1) if on else None,
            "judged": "enabled" if driving else "all", "tests_out": len(ours),
            "overruns": own_late, "overruns_in_tests": len(late) - own_late, "alone_s": round(len(alone) * PERIOD, 1),
            "overruns_enabled": on_late, "judged_s": round(len(judged) * PERIOD, 1),
            "overrun_steps": _overrun_steps(on_events if on_late else own_events), "radio_fw": _radio_fw(events),
            "stall_clues": clues,
            "rio": _storage(events), "team": _team(events), "told": told,
            "while_enabled": _while_enabled(log, on), "laptop": _laptop(events),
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
            s["ended"] = when[f]
        if s:
            return s
    return None


def _latest_dslog(found):
    from . import dsjoin
    seen = set()
    for dslog, _ in found:
        try:
            written = os.path.getmtime(dslog)   # decision 682: when the session was last written
            dslog = dsjoin.head(dslog)      # decision 623: a log that carries on from another is part of it
            if dslog in seen:
                continue
            seen.add(dslog)
            log, events = dsjoin.read(dslog)
        except (OSError, ValueError, struct.error):
            continue
        s = summary(log, events, os.path.basename(dslog)[:-6])
        if not s["heard_s"] and not says_without_code(s):
            continue    # a session that never reached a robot says nothing about the link
        s["ended"] = written
        return s        # decision 486: one where the code never started says why the robot can't be enabled
    return None


_AS_OF = {}             # {(the session's file, the time): (what its files were or None, its lines)}: decision 687
AS_OF_DONE_S = 2.0      # a log that runs on this long past a time has all of its records up to that time


def checks_as_of(name, t, dirs=None):
    """Decision 687: what the session ``name`` (a summary's ``name``) had to say by unix time ``t``: the lines
    :func:`checks` gives, never aged, from its records and messages up to ``t`` alone.

    A fix marked done at ``t`` is not blamed for a line that reads the same here as in the whole session:
    nothing has been added to it since. [] when the session began after ``t``, had not reached a robot by
    then, or can't be read. The FIRST Driver Station's logs are not cut this way yet: [] for those too, so
    their lines count as they did."""
    from . import dsjoin
    path = next((f for f, _ in find_logs(dirs) if os.path.basename(f)[:-6] == name), None)
    if not path:
        return []
    key = (path, round(t, 1))
    hit = _AS_OF.get(key)
    if hit and hit[0] is None:
        return hit[1]        # the log ran on past that time when it was read: what it said by then is settled
    try:
        stamp = dsjoin.stamp(path)
        if hit and hit[0] == stamp:
            return hit[1]
        log, events = dsjoin.read(path)
        n = int((t - log["start"]) / PERIOD)
        done = len(log["connected"]) * PERIOD >= t - log["start"] + AS_OF_DONE_S
        out = []
        if n > 0:
            for k, vals in log.items():
                if isinstance(vals, list) and k != "breaks":
                    del vals[n:]
            events = [(at, x) for at, x in events if at <= n * PERIOD]
            log["breaks"] = [dict(b, to=b["to"] if b["to"] is not None and b["to"] < n else None)
                             for b in log.get("breaks") or [] if b["at"] < n]
            s = summary(log, events, name)
            out = _checks(s) if s["heard_s"] or says_without_code(s) else []
    except (OSError, ValueError, struct.error):
        return []
    if len(_AS_OF) >= 8:
        _AS_OF.clear()
    _AS_OF[key] = (None if done else stamp, out)
    return out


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
# * Decision 500 (its docs' LoggingKeys.md, its v2027.1.0-beta notes and AdvantageScope 27.0.0-beta-2's
#   own Driver Station layout, read December 28, 2026): CAN use of each bus
#   /Dscomm/Status/Resources/CanBusUtilizations (percent), the laptop's CPU and battery
#   /Dscomm/Status/DriverStation/DsCpuUtilization and DsBattery (percent, -1 = none), whether its pings
#   were answered /Dscomm/Status/DriverStation/Ping/Radio, Robot and Fms (from that beta on), and its
#   alerts /Dscomm/Alerts/{group}/{level}/{id}/active and text (level 0 error, 1 warning, 2 info).
#
# Not there, or not checked: packet loss as a share of packets (only a count of lost packets), Wi-Fi
# signal. None of this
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
FIRST_DS_LACKS = ["packet loss as a share of packets (it logs only a count)", "Wi-Fi signal"]
FIRST_DS_PINGS = (("Radio", "the robot's radio"), ("Robot", "the robot controller"), ("Fms", "FMS"))
PING_GAP_S = 2.0        # a drop shorter than this can end before a ping has had time to fail: nothing is said of it
PING_OFF_S = 1.0        # a ping that fails this close to the last time the robot was heard is it being switched off
_ALERT = re.compile(r"Alerts/([^/]+)/([012])/(.+)/active$")
ALERT_LEVELS = {"0": "error", "1": "warning", "2": "info"}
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
            d = wpilog.start_of(rec)
            if d is None:       # damaged: the rest is still read (decision 586)
                continue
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


def _first_ds_can(samples, heard):
    """The busiest CAN bus while the robot was heard: ``(its 95% use in percent, its number, its typical use)``, or
    three times None when the log has none. A SystemCore has several buses; one with nothing on it reads 0."""
    buses = {}
    for t, v in samples:
        if isinstance(v, (list, tuple)) and any(a <= t <= b for a, b in heard):
            for i, x in enumerate(v):
                if isinstance(x, (int, float)) and 0 <= x <= 100:
                    buses.setdefault(i, []).append(x)
    top = max(((_pct(xs, 0.95), -i) for i, xs in buses.items()), default=(0, 0))
    return (round(top[0], 1), -top[1], round(_pct(buses[-top[1]], 0.5), 1)) if top[0] else (None, None, None)


def _first_ds_laptop(cpu, batt, end):
    """:func:`_laptop`'s reading, from the FIRST Driver Station's own numbers; None in under a minute."""
    cpu = [v for _, v in cpu if isinstance(v, (int, float)) and 0 <= v <= 100]
    batt = [int(v) for _, v in batt if isinstance(v, (int, float)) and 0 <= v <= 100]
    if end < 60 or not (cpu or batt):
        return None
    return {"lines": max(len(cpu), len(batt)), "cpu_pct": int(round(sorted(cpu)[len(cpu) // 2])) if cpu else None,
            "battery": _battery_fell(batt)}


def _first_ds_pings(pings, heard):
    """``{link: times its ping stopped being answered}`` while the robot was heard. A link that never
    answered (FMS off the field) is not a link that failed, and the last failure as the robot is switched
    off is not one either."""
    out = {}
    for key, name in FIRST_DS_PINGS:
        vs = pings.get(key) or []
        n = sum(1 for (_, was), (t, now) in zip(vs, vs[1:]) if was and not now and heard
                and heard[0][0] <= t < heard[-1][1] - PING_OFF_S)
        if n:
            out[name] = n
    return out


def _drop_side(pings, a, b, end):
    """Which side of the robot's radio a dropped link broke on, by the pings during it: "radio" when the
    radio stopped answering too, "robot" when the radio answered all through it and the robot controller
    did not, else None (no pings, too short to tell, or they don't say)."""
    if b - a < PING_GAP_S:
        return None
    radio, robot = _steps(pings.get("Radio") or [], end), _steps(pings.get("Robot") or [], end)
    over = [v for x, y, v in radio if y > a and x < b + 1.0]
    if not over or not any(v for x, _, v in radio if x < a):
        return None         # this radio's ping never worked in this session: it says nothing
    if not all(over):
        return "radio"
    return "robot" if any(not v for x, y, v in robot if y > a and x < b) else None


def _first_ds_alerts(s, heard, end):
    """The Driver Station's own errors and warnings that were up while the robot was heard (or at any time,
    in a session that never heard it): ``[{"level", "group", "text", "times", "seconds", "at_s"}]``, errors
    first, then by how long."""
    spans, out = heard or [(0.0, end)], {}
    for key, vs in s.items():
        m = _ALERT.search(key) if key.startswith(_DSCOMM) else None
        if not m or m.group(2) == "2":
            continue
        texts, was = s.get(key[:-len("active")] + "text", []), False
        for a, b, v in _steps(vs, end):
            seen = [(max(a, x), min(b, y)) for x, y in spans if min(b, y) > max(a, x)] if v else []
            if seen:
                said = _at(texts, seen[-1][1]) or (texts[0][1] if texts else "") or m.group(3)
                d = out.setdefault((m.group(2), m.group(1), said), {"level": ALERT_LEVELS[m.group(2)], "group": m.group(1),
                                                                    "text": said, "times": 0, "seconds": 0.0,
                                                                    "at_s": round(seen[0][0], 1)})
                d["times"] += 0 if was else 1
                d["seconds"] += sum(y - x for x, y in seen)
            was = bool(v)
    for d in out.values():
        d["seconds"], d["times"] = round(d["seconds"], 1), max(1, d["times"])
    return sorted(out.values(), key=lambda d: (d["level"] != "error", -d["seconds"], d["text"]))


def _drop_side_words(drops):
    """Decision 500: the drops by which side of the robot's radio they broke on, in words; "" when no ping says."""
    radio, robot = (sum(1 for d in drops if d.get("side") == k) for k in ("radio", "robot"))
    out = ""
    if radio:
        out += (f" In {radio} of them the robot's radio stopped answering the Driver Station's pings too: look at the "
                "radio's power, and at the Wi-Fi.")
    if robot:
        out += (f" In {robot} of them the radio kept answering and the robot controller did not: look at the Ethernet "
                "cable between them, and at the robot controller's own power.")
    return out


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
    pings = {k: S(f"Status/DriverStation/Ping/{k}") for k, _ in FIRST_DS_PINGS}
    on = [(max(a, c), min(b, d)) for a, b, w in _steps(word, end) if isinstance(w, int) and w & STATUS_ENABLED
          for c, d in heard if min(b, d) > max(a, c)]
    driving = sum(b - a for a, b in on) >= JUDGED_MIN_S         # decision 629, as in summary()

    def judged(samples):
        """The samples from while the robot was enabled; all of them when that was short or has none."""
        return ([x for x in samples if any(a <= x[0] <= b for a, b in on)] if driving else []) or samples

    can, can_bus, can_mid = _first_ds_can(judged(S("Status/Resources/CanBusUtilizations")), heard)
    if can is None:
        lacks.append("CAN use")
    if not any(pings.values()):
        lacks.append("its own ping results")
    if heard:
        first, last = heard[0][0], heard[-1][1]
        for a, b, c in conn:
            if not c and a >= first and b <= last and b - a >= MIN_DROP * PERIOD:
                w = _at(word, a - 1e-6)
                drops.append({"at_s": round(a, 2), "length_s": round(b - a, 2),
                              "while_enabled": bool(isinstance(w, int) and w & STATUS_ENABLED)})
                side = _drop_side(pings, a, b, end)
                if side:
                    drops[-1]["side"] = side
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
    trip = [v / 1000 for _t, v in judged(S("Status/Timing/DirectRtt")) if isinstance(v, (int, float)) and v >= 0]
    cpu = [v for _t, v in judged(S("Status/Resources/CPU")) if isinstance(v, (int, float))]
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
            "can_p95_pct": can, "can_bus": can_bus, "can_typical_pct": can_mid, "judged": "enabled" if driving else "all",
            "laptop": _first_ds_laptop(S("Status/DriverStation/DsCpuUtilization"), S("Status/DriverStation/DsBattery"), end),
            "alerts": _first_ds_alerts(s, heard, end),
            "ping_bad": _first_ds_pings(pings, heard), "messages": msgs.most_common(8), "errors": errs.most_common(8), "crashes": crashes[:5],
            "console_lines": len(log["console"]), "lacks": lacks}


def first_ds_file_summary(path):
    """:func:`first_ds_summary` of one file, named by the file."""
    return first_ds_summary(read_first_ds(path), wpilog.stem(path))


# WPILib's "Loop time of 0.02s overrun", and the watchdog's own "CommandScheduler loop overrun".
# Only the message itself, not its stack trace or the Tracer's epoch list that quote it.
_OVERRUN = re.compile(r"\s*(loop time of [\d.]+ ?s overrun|commandscheduler loop overrun)", re.I)
CPU_FULL_PCT = 95     # the roboRIO's CPU at its 95% point: past this the code is waiting for it
CAN_BUSY_PCT = 70     # past this the bus delivers frames late (REV and WPILib both advise staying under it)


def _coming_up(s):
    """Decision 484: what the count of dropped links leaves out, in words; nothing when it left nothing out."""
    n = (s or {}).get("coming_up") or 0
    return (f" Not counted: {n} short gap{'s' if n != 1 else ''} in the first {LINK_UP_S:g} s after the robot was "
            "first heard, with the robot not enabled. That is the link coming up.") if n else ""


def _check(cid, level, title, why):
    return {"id": cid, "group": GROUP, "level": level, "title": title, "why": why}


def _no_code_checks(s, where):
    """Decision 486: the roboRIO answering with no robot code for longer than a start takes."""
    nc = s.get("no_code")
    if not nc:
        return []
    told = s.get("told") or {}
    cfg = told.get("spark_config") or []
    crashed = [c for c in told.get("crashes") or [] if c.get("starting")]
    if nc["never"]:
        title = f"The robot code never finished starting: {nc['s']:.0f} s of No Robot Code in the Driver Station's log"
        why = (f"{where}, the roboRIO answered the Driver Station for {nc['s']:.0f} s and the robot code never reported: "
               "the Driver Station showed No Robot Code, and the robot could not be enabled. A start takes about 15 s.")
    else:
        title = f"The robot code took {nc['s']:.0f} s to start in the Driver Station's log"
        why = (f"{where}, the roboRIO answered the Driver Station for {nc['s']:.0f} s before the robot code reported. A "
               "start takes about 15 s. Until the code reports, the Driver Station shows No Robot Code and the robot "
               "can't be enabled.")
    if (nc.get("starts") or 0) > 1:
        why += f" The robot program started {nc['starts']} times in that time: it stops as it starts, and is started again."
    if crashed:
        why += " It crashed as it started: the crash's own line here has the error."
    if cfg:
        why += (f" While it was starting, the robot's libraries said {_and([spark_name(d) for d in cfg])} didn't answer as "
                f"the code set {'it' if len(cfg) == 1 else 'them'} up. A controller that doesn't answer makes the code wait "
                "and try again for each setting it is sent, so controllers that are off the CAN bus can hold the start for "
                "minutes. Get them back on the bus (their status lights, their CAN plugs, their power), then restart the "
                "robot code.")
    if not (crashed or cfg):
        why += (" The Driver Station's messages don't say why. Watch its console as the code starts, or deploy again and "
                "read what the deploy prints: no code on the roboRIO, a start that waits for something, or a crash too "
                "early to be reported.")
    return [_check("dslog-no-code", "fail" if nc["never"] else "warn", title, why)]


def _held_start(s, out):
    """Decision 499: in a session where the robot code never finished starting, and did not crash as it
    started, the controllers that didn't answer as the code set them up are what the start was waiting
    for. Their line becomes a failure, so that Troubleshoot's "no robot code" opens on them and not on
    "deploy again". One that was only late once or twice (an "info" line) stays as it is."""
    nc, told = s.get("no_code"), s.get("told") or {}
    cfg = told.get("spark_config") or []
    if not (nc and nc["never"] and cfg) or any(c.get("starting") for c in told.get("crashes") or []):
        return
    for c in out:
        if c["id"] == "dslog-spark-config" and c["level"] == "warn":
            c["level"] = "fail"
            c["why"] += (" The robot code never finished starting in this session (its own line here), and a start "
                         f"waits for a controller that doesn't answer: get {'it' if len(cfg) == 1 else 'them'} back "
                         "on the bus before anything else.")


def ago_words(seconds):
    """"14 hours ago", "22 days ago"."""
    hours = seconds / 3600.0
    return f"{max(1, round(hours))} hours ago" if hours < 48 else f"{round(hours / 24)} days ago"


def aged(s, now=None):
    """Decision 682: how long ago the session ended, in words, when that is long enough ago that it is from an
    earlier day; "" for a recent one, and for one with no time (a file a person named is judged as it is)."""
    ended = (s or {}).get("ended")
    if not ended:
        return ""
    age = (time.time() if now is None else now) - ended
    return ago_words(age) if age > OLD_SESSION_S else ""


_THEN = {"fail": "warn", "ok": "info"}
SESSION = "the newest Driver Station session on this laptop that reached a robot"


def earlier(c, old, what=SESSION):
    """Decision 682: a check read from a session of an earlier day. What failed then is a warning to look at
    now, with its age in its title; what was fine then says nothing about now. ``then`` keeps the level it had,
    ``old`` the age in words. ``what`` names the log it was read from (decision 683: the match log too)."""
    return dict(c, level=_THEN.get(c["level"], c["level"]), title=f"{c['title']} ({old})", then=c["level"], old=old,
                why=c["why"] + f" This is from {what}, {old}. "
                "It says what happened then: the robot may have been changed since.")


def checks(s, now=None):
    """Checks from one session's summary, the network check's shape. A session from an earlier day (decision
    682) fails nothing and passes nothing: see :func:`earlier`."""
    if not s:
        return []
    old = aged(s, now)
    return [earlier(c, old) for c in _checks(s)] if old else _checks(s)


def _checks(s):
    out = []
    where = f"In the session {s['name']}" if s.get("name") else "In the last session"
    first = s.get("format") == FIRST_DS
    drops = s.get("drops") or []
    if drops:
        mid = [d for d in drops if d["while_enabled"]]
        hurt = [d for d in mid if felt(d)]
        longest = max(d["length_s"] for d in drops)
        out.append(_check("dslog-drops", "fail" if hurt else "warn",
                          f"The link to the robot dropped {len(drops)} time{'s' if len(drops) != 1 else ''} (longest {longest:g} s)"
                          + (f", {len(mid)} while enabled" if mid else ""),
                          f"{where}, the robot went quiet "
                          + ", ".join(f"at {d['at_s']:g} s" for d in drops[:5]) + ("..." if len(drops) > 5 else "")
                          + ". With no brownout at the same time, look for a loose radio power or Ethernet connection, "
                          "or the radio rebooting."
                          + ("" if hurt or not mid else f" {'The one' if len(mid) == 1 else 'Those'} while enabled "
                             f"{'was' if len(mid) == 1 else 'were'} too short to feel, and the roboRIO left the motors on: "
                             "a loose connection often begins like this.")
                          + (f" {longest:.0f} s is about as long as a radio takes to restart: look at its power first."
                             if longest >= RADIO_BACK_S else "") + _drop_volts(drops) + _drop_side_words(drops) + _coming_up(s)))
    elif not s.get("heard_s") and s.get("starting_s"):       # decision 486
        out.append(_check("dslog-drops", "info", "The Driver Station's log heard the roboRIO, never the robot code",
                          f"{where} the roboRIO answered for {s['starting_s']:g} s and the robot code never reported, so there "
                          "is no time with the robot connected to judge the link by."))
    elif not s.get("heard_s"):
        out.append(_check("dslog-drops", "info", "The Driver Station's log never heard the robot",
                          f"{where} there is no time with the robot connected, so it can't say how the link held."))
    elif s["heard_s"] < SHOWS_LINK_S:      # decision 685
        out.append(dict(_check("dslog-drops", "info", f"No dropped link in {s['heard_s']:g} s with the robot: too short to say it holds",
                               f"{where}: {s['heard_s']:g} s with the robot, none of it lost. A loose connection drops now and "
                               f"then, not at once, so under {SHOWS_LINK_S:g} s clears nothing. Drive for a minute or more, "
                               "then check again." + _coming_up(s)), thin=True))
    else:
        out.append(_check("dslog-drops", "ok", "No dropped link in the Driver Station's log",
                          f"{where}: {s['heard_s']:g} s with the robot, none of it lost." + _coming_up(s)))
    out += _no_code_checks(s, where)
    if s.get("brownouts"):
        out.append(_check("dslog-brownout", "fail", f"Browned out {s['brownouts']} time{'s' if s['brownouts'] != 1 else ''}"
                          + (f" (lowest {s['min_volts']:g} V)" if s.get("min_volts") else ""),
                          "The battery sagged far enough that the roboRIO cut the motors: a tired battery, a loose "
                          "battery lead, or too much current at once."))
    elif s.get("min_volts") is not None and (s.get("enabled_s") or 0) < SHOWS_LOAD_S:      # decision 685
        on = s.get("enabled_s") or 0
        out.append(dict(_check("dslog-brownout", "info",
                               "No brownout, but the robot was " + (f"enabled for only {on:g} s" if on else "never enabled")
                               + f" (lowest {s['min_volts']:g} V)",
                               "A battery sags when the motors pull on it. In this session they hardly did, so it does not "
                               "say the battery holds. Drive the robot, then check again."
                               + (" The roboRIO raised its brownout flag as the robot was switched off: that is its "
                                  "power going, not the battery sagging, and it is not counted."
                                  if s.get("switched_off") else "")), thin=True))
    elif s.get("min_volts") is not None:
        out.append(_check("dslog-brownout", "ok", f"No brownout (lowest {s['min_volts']:g} V)", "The battery held up."
                          + (" The roboRIO raised its brownout flag as the robot was switched off: that is its "
                             "power going, not the battery sagging, and it is not counted."
                             if s.get("switched_off") else "")))
    trip, loss = s.get("trip_ms") or {}, s.get("loss_pct") or {}
    then = " while enabled" if s.get("judged") == "enabled" else ""
    if trip.get("median") is not None:
        slow = trip["median"] > 20 or (trip.get("p95") or 0) > 50
        out.append(_check("dslog-trip", "warn" if slow else "ok",
                          f"Trip time {trip['median']:g} ms typically, {trip.get('p95'):g} ms at worst (95%){then}",
                          "Long trip times mean a slow or busy link: 2.4 GHz Wi-Fi in a busy building, or a weak "
                          "signal. Use a cable to the access point radio." if slow else "A quick link."))
    if loss.get("mean") is not None:
        lossy = loss["mean"] > 5 or (loss.get("p95") or 0) > 20
        out.append(_check("dslog-loss", "warn" if lossy else "ok",
                          f"Packet loss {loss['mean']:g}% on average, {loss.get('p95'):g}% at worst (95%){then}",
                          "Lost packets make the robot stutter and can drop the link: a busy or weak wireless link. "
                          "Use a cable to the access point radio." if lossy else "Few packets lost."))
    wifi = _wifi_check(s, where, drops)
    if wifi:
        out.append(wifi)
    if (s.get("cpu_p95_pct") or 0) > CPU_FULL_PCT:
        out.append(_check("dslog-cpu", "warn", f"The {'robot controller' if first else 'roboRIO'}'s CPU ran at {s['cpu_p95_pct']:g}%{then}",
                          "Robot code using all of the CPU misses its loops; the Driver Station can then report "
                          "lost communication even with a good link. Look for loops doing too much work."))
    # Decision 482: the laptop the Driver Station ran on. Never an "ok": plugged in says nothing of its settings.
    lap = laptop_battery(s, where)
    if lap:
        out.append(_check("dslog-laptop-battery", lap["level"], lap["title"], lap["why"]))
    busy_pct = (s.get("laptop") or {}).get("cpu_pct") or 0
    if busy_pct >= LAPTOP_BUSY_PCT:
        slow = (s.get("told") or {}).get("ds_slow") or 0
        out.append(_check("dslog-laptop-cpu", "warn",
                          f"The Driver Station laptop's CPU was at {busy_pct}% or more for half the session",
                          f"{where}, the Driver Station's own reading of its laptop's CPU{'' if first else ', taken every 10 s,'} was that high "
                          "half the time. A laptop that busy sends the robot its packets late, so the sticks reach "
                          "the robot late and it can stutter. "
                          + (f"The Driver Station said it was not keeping up {_n_times(slow)} in the same session. " if slow else "")
                          + "Close what driving doesn't need (a browser, camera streams, an update, a virus scan), "
                            "and plug the laptop in."))
    can = s.get("can_p95_pct")
    if can is not None:
        mid = s.get("can_typical_pct")
        mid = can if mid is None else mid
        busy, bursts = mid > CAN_BUSY_PCT, mid <= CAN_BUSY_PCT < can
        which = f"CAN bus {s['can_bus']}, the busiest," if s.get("can_bus") is not None else "The CAN bus"
        out.append(_check("dslog-can", "warn" if busy else "info" if bursts else "ok",
                          f"{which} was {mid:g}% busy typically, {can:g}% at worst (95%){then}",
                          f"Over {CAN_BUSY_PCT}% only in bursts. Sloth Tune's own tests do that: they have the swerve's "
                          "controllers report every 5 ms. The tests whose runs are saved here are left out; one that was "
                          "stopped, or run from another laptop, is not. If no test was run, look for what the code "
                          "does then." if bursts else
                          "A busy CAN bus delivers commands and readings late, so the robot lurches or stutters. "
                          "Slow the status frames the code never reads (REVLib's signals settings), and check "
                          "the bus for a bad joint that makes devices resend." if busy else "Room to spare on the CAN bus."))
    if s.get("overruns") is not None and (s["overruns"] or s.get("heard_s")):    # no code ran: nothing to keep (486)
        # Decision 634: with enough driving to judge, the loops that ran late in it are what counts.
        on = s.get("overruns_enabled")
        n = s["overruns"] if on is None else on
        # Decision 488: a count means little without how long the code ran, and Sloth Tune's own library
        # may have said the time was its own.
        ran = (s.get("alone_s", s.get("heard_s")) if on is None else s.get("judged_s")) or 0
        rate = 60.0 * n / ran if ran >= OVERRUN_RATE_MIN_S else 0.0
        tests = s.get("overruns_in_tests") or 0         # decision 632: a test's own work is not the robot code's
        aside = (f" {tests} more came during Sloth Tune's own tests and {'is' if tests == 1 else 'are'} not counted: that does not "
                 "happen in a match.") if tests else ""
        still = s["overruns"] - n
        if still:
            aside = (f" {still} {'more ' if n else ''}came while disabled, when nothing moves: starting up and reading a camera or an auto "
                     "often do that.") + aside
        driving = " while enabled" if on is not None else ""
        per = f" ({rate:.0f} a minute)" if rate >= 10 else f" ({rate:.1f} a minute)" if rate >= 0.1 else ""
        lib = (s.get("told") or {}).get("library_loop")
        ours = (f"Sloth Tune's own library said it took {lib['ms']:g} ms of each loop in this session (its own line "
                "here): start with that. What is left after it is the robot code's. " if lib else "")
        if (s.get("told") or {}).get("late_loops"):     # decision 489
            ours += ("Sloth Tune's library counted the late loops under whose time they were (its own line here): "
                     "that says where to look. ")
        # Decision 510: WPILib's own times name the part of the loop; without them, what it usually is.
        look = overrun_step_words(s.get("overrun_steps")) or (
            "Look for work that blocks the loop: a print or log line every loop, a camera or file read, or setting up a "
            "motor or an auto while enabled.")
        out.append(_check("dslog-overrun", "warn" if n else "ok",
                          f"The robot code overran its 20 ms loop {n} time{'s' if n != 1 else ''}{driving}{per}" if n
                          else f"The robot code kept its 20 ms loop{driving}",
                          "A loop that runs late sends the motors their commands late: the robot hesitates, then "
                          f"catches up. {ours}{look}{aside}" if n
                          else (f"No {'loop overrun messages from then' if on is not None else 'other loop overrun messages'} in the "
                                "Driver Station's log." + aside if tests or still
                                else "No loop overrun messages in the Driver Station's log.")))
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
    out += [dict(_check(f["id"], f["level"], f["title"], f["why"]), **({"devices": f["devices"]} if f.get("devices") else {}))
            for f in told_findings(s.get("told"), where)]
    _held_start(s, out)
    out += _pdh_checks(s, where, out)
    out += _storage_checks(s.get("rio"))
    if s.get("radio_fw"):
        out.append(_radio_fw_check(s["radio_fw"], where))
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
                          "Each is a link that answered, then stopped while the robot was connected: the radio is its power or "
                          "the Wi-Fi; the robot controller with the radio still answering is the Ethernet cable between them."
                          if first else "Which link failed: the DS radio (.4) is the access point side, the robot radio (.1) the "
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
    alerts = s.get("alerts") or []
    if alerts:
        said = "; ".join(f"{x['text'][:120]} ({x['level']}, {x['seconds']:g} s" + (f", {x['times']} times" if x["times"] > 1 else "")
                         + ")" for x in alerts[:5]) + ("; ..." if len(alerts) > 5 else "")
        out.append(_check("dslog-ds-alerts", "warn" if alerts[0]["level"] == "error" else "info",
                          f"The Driver Station raised {len(alerts)} alert{'s' if len(alerts) != 1 else ''}: {alerts[0]['text'][:80]}",
                          f"{where}, the FIRST Driver Station's own alerts"
                          + (" while the robot was connected" if s.get("heard_s") else "") + f": {said}."))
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
