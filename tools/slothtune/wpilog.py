"""Opening a robot's log, whichever year wrote it (decision 389).

AdvantageKit 2027 (read from its v27.0.0-beta-1 source) changes three things a reader sees:

* **The file.** ``.wpilogxz`` by default: an ordinary WPILOG inside one XZ stream. The robot is switched
  off, not shut down, so the stream usually has no end. What was written is read; the rest is lost.
* **The names.** ``DriverStation/Autonomous`` became one ``RobotMode``; each CAN bus has its own numbers
  under ``SystemStats/Network/CAN0``...; brownouts are ``Faults/Brownout``. :func:`old_names` gives them
  the 2026 names every check here reads, so no check quietly finds nothing.
* **The meaning.** Bus use is a percent, not a fraction; CAN errors count up since boot, where 2026's
  went back to 0 once the bus was quiet.

Record times are microseconds in both. (Only the *value* of ``/Timestamp`` became nanoseconds; nothing
here reads it.)
"""

from __future__ import annotations

import os

EXT = (".wpilog", ".wpilogxz")
MAX_BYTES = 2_000_000_000        # unpacked: a whole day's log is far under this
_CHUNK = 1 << 20
QUIET_S = 1.0                    # a CAN error is "now" for this long after it was counted
STATS, DS = "/SystemStats/", "/DriverStation/"


def is_log(name):
    return str(name or "").lower().endswith(EXT)


def stem(path):
    """A log's name without its folder or ending."""
    name = os.path.basename(path)
    end = next((e for e in sorted(EXT, key=len, reverse=True) if name.lower().endswith(e)), "")
    return name[:len(name) - len(end)] if end else name


def unpack(path):
    """A ``.wpilogxz``'s WPILOG bytes, and whether the file was cut short."""
    import lzma

    dec, out, size = lzma.LZMADecompressor(), [], 0
    with open(path, "rb") as fh:
        while not dec.eof:
            chunk = fh.read(_CHUNK)
            if not chunk:
                break
            try:
                got = dec.decompress(chunk)
            except lzma.LZMAError as e:
                if not out:
                    raise ValueError(f"{os.path.basename(path)} is not a compressed robot log ({e})") from None
                break
            size += len(got)
            if size > MAX_BYTES:
                raise ValueError(f"{os.path.basename(path)} unpacks to over {MAX_BYTES // 10 ** 9} GB: too big to read")
            out.append(got)
    return b"".join(out), not dec.eof


def open_reader(path):
    """``(DataLogReader, cut short)`` for either kind of file. ValueError when it isn't a robot log."""
    from wpiutil.log import DataLogReader

    cut = False
    if str(path).lower().endswith(".wpilogxz"):
        data, cut = unpack(path)
        reader = DataLogReader(data, os.path.basename(path)) if data else None
    else:
        reader = DataLogReader(path)
    if reader is None or not reader.isValid():
        raise ValueError(f"{path} is not a WPILOG file")
    return reader, cut


def start_of(rec):
    """A start record's data, or None when the record is damaged (decision 586): the rest of the log is
    still read. One flipped bit in 450 kB lost the whole match."""
    try:
        return rec.getStartData()
    except (TypeError, ValueError, UnicodeDecodeError):
        return None


def length(rec):
    """A record's length in the file: its data, and its header of one byte and three numbers, each as
    short as it can be written."""
    size, e, us = rec.getSize(), rec.getEntry(), rec.getTimestamp()
    return size + 1 + (e.bit_length() + 7 >> 3 or 1) + (size.bit_length() + 7 >> 3 or 1) + (us.bit_length() + 7 >> 3 or 1)


def unread(path, size):
    """How much of a plain log (0 to 1) lies past where the reader stopped, after records ``size`` bytes
    long in all (:func:`length`): 0 for one that is whole or was cut off mid-record, as a robot switched off leaves it.
    The reader stops at damage and says nothing: a 30 s log read as one of 16 s."""
    if str(path).lower().endswith(".wpilogxz"):
        return 0.0
    whole = os.path.getsize(path)
    left = whole - size - 12        # the file's own header; what is left of a cut record is small
    return left / whole if left > max(4096, 0.02 * whole) else 0.0


# ---------------------------------------------------------------------------- 2027's names, as 2026's

_SAME = {STATS + "Faults/Brownout": STATS + "BrownedOut", STATS + "CPU/Temperature": STATS + "CPUTempCelsius",
         STATS + "EpochTime": STATS + "EpochTimeMicros", DS + "GameData": DS + "GameSpecificMessage"}
_ERRORS = {"RX/Errors": "ReceiveErrorCount", "TX/Errors": "TransmitErrorCount"}
_COUNTS = {"TX/Dropped": "TxFullCount"}
_CAN = STATS + "Network/CAN"


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _merged(buses, join):
    """Several buses' series as one: ``join`` of every bus's latest value, each time one changes."""
    rows = sorted((t, i, v) for i, seq in enumerate(buses) for t, v in seq if _num(v))
    now, out = {}, []
    for t, i, v in rows:
        now[i] = v
        out.append((t, join(now.values())))
    return out


def _since_start(seq):
    """A count since boot, from 0 at the log's start."""
    first = next((v for _, v in seq if _num(v)), 0)
    return [(t, max(0, v - first)) for t, v in seq if _num(v)]


def _pulses(total):
    """A count that only goes up, as 2026's live error counter: up while errors come, 0 once quiet."""
    out, last, level, until = [], None, 0, None
    for t, v in total:
        if until is not None and t >= until:
            out.append((until, 0))
            level, until = 0, None
        if last is None:
            out.append((t, 0))
        elif v > last:
            level += v - last
            out.append((t, level))
            until = t + QUIET_S
        last = v
    if until is not None:
        out.append((until, 0))
    return out


def is_2027(series):
    """Whether AdvantageKit 2027 (a SystemCore's, or its simulator's) wrote the log."""
    kind = next((v for _, v in series.get("/RealMetadata/RuntimeType") or [] if isinstance(v, str)), "")
    return (kind.lower() == "systemcore" or DS + "RobotMode" in series
            or any(k.startswith(_CAN) for k in series))


def old_names(series):
    """Adds the 2026 names to a 2027 log's series, in place; its own names stay. A 2026 log is untouched.
    Returns whether it was a 2027 log."""
    if not is_2027(series):
        return False

    def put(key, seq):
        if seq and key not in series:
            series[key] = seq

    mode = series.get(DS + "RobotMode") or []
    put(DS + "Autonomous", [(t, str(v).upper() == "AUTONOMOUS") for t, v in mode])
    put(DS + "Test", [(t, str(v).upper() in ("UTILITY", "TEST")) for t, v in mode])
    for new, old in _SAME.items():
        put(old, series.get(new))
    buses = sorted({k[len(_CAN):].split("/", 1)[0] for k in series if k.startswith(_CAN)})

    def each(tail):
        return [series[f"{_CAN}{b}/{tail}"] for b in buses if series.get(f"{_CAN}{b}/{tail}")]

    put(STATS + "CANBus/Utilization", [(t, v / 100.0) for t, v in _merged(each("Utilization"), max)])
    for new, old in _ERRORS.items():
        put(STATS + "CANBus/" + old, _pulses(_merged([_since_start(s) for s in each(new)], sum)))
    for new, old in _COUNTS.items():
        put(STATS + "CANBus/" + old, _merged([_since_start(s) for s in each(new)], sum))
    down = series.get(STATS + "FaultCounts/CANBusDown")
    put(STATS + "CANBus/OffCount", _since_start(down) if down else None)
    return True
