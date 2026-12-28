"""Decision 555: the settings each swerve SPARK says it has, against the robot's files.

A setting reaches a SPARK over CAN as the robot code starts. One that wasn't taken keeps its old value, so
one corner can run with another gain, limit or ramp than the other three while every file reads right. The
robot's library asks each SPARK for its settings once, at startup (SparkChannel.readSettings), and publishes
the answers. YAGSL 2026 hands the files' numbers to the SPARK unchanged, so they compare as they are. YAGSL
2027's files are in other units than the SPARK's: there each corner is compared with the other three only.
"""
KINDS = (("drive", "drive", "drive"), ("angle", "steer", "steering"))   # in the files, in a motor's name, in words
FILE_KEYS = ("kP", "kI", "kD", "iZone", "stallA", "rampS", "inverted")
ALIKE_KEYS = ("kP", "kI", "kD", "iZone", "stallA", "rampS", "idle", "sensor")
WORDS = {"kP": "P", "kI": "I", "kD": "D", "iZone": "I zone", "stallA": "current limit", "rampS": "ramp",
         "inverted": "inverted", "idle": "idle mode", "sensor": "sensor"}
UNITS = {"stallA": " A", "rampS": " s"}
ZERO_LEFT_OUT = ("iZone", "rampS")       # the library leaves these out when they are 0


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def _same(a, b):
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 2e-3 * max(abs(a), abs(b))       # a SPARK keeps a 32-bit number
    return a == b


def _say(key, v):
    text = f"{v:.4g}" if isinstance(v, float) else {"PrimaryEncoder": "the motor's encoder",
                                                    "AbsoluteEncoder": "the absolute encoder"}.get(v, str(v))
    return f"{WORDS[key]} {text}{UNITS.get(key, '')}"


def wanted(project):
    """What the files ask of each swerve SPARK: ``{"frontleft drive": {"kP": ...}}``. Empty for YAGSL 2027,
    whose files are in other units, and a setting the files don't give is left out."""
    if project is None or project.yagsl_year == 2027:
        return {}
    pidf, phys, out = project.pidf, project.phys, {}
    for name in project.module_names():
        module = project.module(name)
        for part, word, _ in KINDS:
            gains = pidf.get(part) or {}
            want = {k: _num(gains.get(f)) for k, f in (("kP", "p"), ("kI", "i"), ("kD", "d"), ("iZone", "iz"))}
            want["stallA"] = _num((phys.get("currentLimit") or {}).get(part))
            want["rampS"] = _num((phys.get("rampRate") or {}).get(part))
            flipped = (module.get("inverted") or {}).get(part)
            want["inverted"] = ("yes" if flipped else "no") if isinstance(flipped, bool) else None
            out[f"{name} {word}"] = {k: v for k, v in want.items() if v is not None}
    return out


def _has(motor):
    """What one SPARK said at startup, without what Sloth Tune changed live since, or what it may not have
    answered for (``unsure``, decision 556); None from one that said nothing. A SPARK off the CAN bus reads as
    zeros all through, and no working one has a current limit of 0."""
    s = motor.get("settings")
    if not isinstance(s, dict) or _num(s.get("kP")) is None or not _num(s.get("stallA")):
        return None
    s = dict({k: 0.0 for k in ZERO_LEFT_OUT}, **s)
    for k in f"{s.pop('live', '')},{s.pop('unsure', '')}".split(","):
        s.pop(k, None)
    return s


def compare(modules, motors, want=None):
    """``{"compared": SPARKs, "files": were files compared, "odd": [...], "all": [...]}``.

    ``odd``: SPARKs that differ while others of their kind don't, ``{"name", "can_id", "files", "others"}``: what it
    has and should have, in words, by what it was compared with. ``all``: settings on which every SPARK of a kind says the same other value than the files
    (``{"kind", "has", "want"}``): other files on the robot, or code that sets its own."""
    want, by_name = want or {}, {m.get("name"): m for m in motors or [] if m.get("name")}
    odd, every, compared = {}, [], 0
    for _, word, kind in KINDS:
        rows = {n: _has(by_name[n]) for n in (f"{m} {word}" for m in modules) if n in by_name}
        rows = {n: s for n, s in rows.items() if s}
        compared += len(rows)
        for key in dict.fromkeys(FILE_KEYS + ALIKE_KEYS):
            said = {n: s[key] for n, s in rows.items() if key in s}
            if len(said) < 2:
                continue
            values = list(said.values())
            alike = all(_same(v, values[0]) for v in values)
            asked = {n: want[n][key] for n in said if key in want.get(n, {})}
            if len(asked) == len(said):
                off = [n for n in said if not _same(said[n], asked[n])]
                if len(off) == len(said) and (alike or key == "inverted"):
                    every.append((kind, len(said), key, _say(key, said[off[0]]), _say(key, asked[off[0]])))
                    continue
                right, by = asked, "files"
            elif key in ALIKE_KEYS and len(said) >= 3 and not alike:
                usual = max(values, key=lambda v: sum(_same(v, x) for x in values))
                off = [n for n in said if not _same(said[n], usual)]
                if len(off) != 1:
                    continue                    # two and two: neither is the odd one
                right, by = dict.fromkeys(said, usual), "others"
            else:
                continue
            for n in off:
                row = odd.setdefault(n, {"name": n, "can_id": by_name[n].get("can_id"), "files": [], "others": []})
                row[by].append((_say(key, said[n]), _say(key, right[n])))
    kinds = {}
    for kind, count, key, has, asks in every:
        row = kinds.setdefault(kind, {"kind": kind, "count": count, "has": [], "want": []})
        if key == "inverted":
            has, asks = "the other direction", "inverted as each module file has it"
        row["has"].append(has)
        row["want"].append(asks)
    return {"compared": compared, "files": bool(want), "odd": list(odd.values()), "all": list(kinds.values())}


def lines(result):
    """The comparison as sentences, ``(level, text)``: "fail" for a SPARK on its own, "warn" for a whole kind."""
    out = []
    for r in result.get("odd") or []:
        at = f" (CAN ID {int(r['can_id'])})" if _num(r.get("can_id")) is not None else ""
        parts = [f"{', '.join(h for h, _ in r[by])} ({than} {', '.join(w for _, w in r[by])})"
                 for by, than in (("files", "the files say"), ("others", "the others have")) if r[by]]
        out.append(("fail", f"{r['name']}{at} says it has {' and '.join(parts)}"))
    for r in result.get("all") or []:
        out.append(("warn", f"All {r['count']} {r['kind']} SPARKs say they have {', '.join(r['has'])}; "
                            f"the files here say {', '.join(r['want'])}"))
    return out


def of_robot(project, motors):
    """compare() for the connected robot, or None when there is nothing to compare."""
    if project is None or not motors:
        return None
    result = compare(project.module_names(), motors, wanted(project))
    return result if result["compared"] else None
