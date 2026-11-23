"""WPILib packed structs, decoded from their own schemas (decision 125).

A robot publishes typed values such as ``struct:Pose2d`` and ``struct:SwerveModuleState[]`` (live
on NetworkTables, and in a ``.wpilog``), and beside them each struct's schema, as the text of
``/.schema/struct:<Name>`` (NetworkTables) or ``.schema/struct:<Name>`` (a data log). This reads the
schema and decodes the bytes, with nothing beyond the standard library: no robotpy-wpimath.

The format is WPILib's "Packed Struct Serialization Specification" 1.0
(allwpilib/wpiutil/doc/struct.adoc): members in schema order, little-endian, no alignment or
padding; types bool, char, int8-64, uint8-64, float/float32, double/float64, or another struct's
name (nested); fixed arrays ``type name[N]``; an enum spec before an integer type (the value is
kept as the number); bit-fields ``type name : N``, packed from the least significant bit,
adjacent fields of one integer width sharing a unit, a field that doesn't fit starting a new one, a
bool bit-field joining the integer unit just before it. A ``char`` array is a UTF-8 string, padded
with zero bytes.

A decoded struct is a dict of its members; an array of structs is a list of dicts.
"""

from __future__ import annotations

import re
import struct as _st

PRIM = {  # type: (struct format, size)
    "bool": ("?", 1), "char": ("c", 1),
    "int8": ("b", 1), "int16": ("h", 2), "int32": ("i", 4), "int64": ("q", 8),
    "uint8": ("B", 1), "uint16": ("H", 2), "uint32": ("I", 4), "uint64": ("Q", 8),
    "float": ("f", 4), "float32": ("f", 4), "double": ("d", 8), "float64": ("d", 8),
}
INTS = {"int8", "int16", "int32", "int64", "uint8", "uint16", "uint32", "uint64"}
SCHEMA_PREFIX = "struct:"


class SchemaError(ValueError):
    pass


def _parse(text):
    """A schema's members: [{"name", "type", "count" (None or N), "bits" (None or N), "enum"}]."""
    out = []
    for decl in text.split(";"):
        decl = decl.strip()
        if not decl:
            continue
        enum = None
        m = re.match(r"^(?:enum\s*)?\{([^}]*)\}\s*(.*)$", decl, re.S)
        if m:
            enum = {}
            for item in m.group(1).split(","):
                k, _, v = item.partition("=")
                if k.strip() and v.strip():
                    enum[int(v.strip(), 0)] = k.strip()
            decl = m.group(2).strip()
        m = re.match(r"^(\S+)\s+([^\s\[:]+)\s*(?:\[\s*(\d+)\s*\])?\s*(?::\s*(\d+))?$", decl)
        if not m:
            raise SchemaError(f"can't read the declaration {decl!r}")
        typ, name, count, bits = m.group(1), m.group(2), m.group(3), m.group(4)
        if bits is not None and (count is not None or (typ not in INTS and typ != "bool")):
            raise SchemaError(f"{decl!r}: a bit-field must be a single bool or integer")
        out.append({"name": name, "type": typ, "count": int(count) if count else None,
                    "bits": int(bits) if bits else None, "enum": enum})
    return out


class Registry:
    """Schemas by struct name, and the decoder that uses them."""

    def __init__(self):
        self.schemas = {}
        self._layouts = {}

    def add(self, name, schema):
        """Adds a schema: ``name`` is the struct's name, with or without "struct:" in front."""
        if isinstance(schema, (bytes, bytearray)):
            schema = bytes(schema).decode("utf-8")
        name = name.split("/")[-1]
        if name.startswith(SCHEMA_PREFIX):
            name = name[len(SCHEMA_PREFIX):]
        self.schemas[name] = schema
        self._layouts.clear()

    def add_entry(self, key, data):
        """Adds a schema from a NetworkTables topic or a log entry, if ``key`` is one
        (``/.schema/struct:Pose2d`` or ``.schema/struct:Pose2d``); says whether it was."""
        k = key.lstrip("/")
        if k.startswith(".schema/" + SCHEMA_PREFIX):
            self.add(k[len(".schema/"):], data)
            return True
        return False

    def _layout(self, name):
        if name in self._layouts:
            return self._layouts[name]
        if name not in self.schemas:
            raise SchemaError(f"no schema for struct {name}")
        self._layouts[name] = None   # a struct that contains itself
        try:
            self._layouts[name] = self._build(name, _parse(self.schemas[name]))
        except Exception:
            del self._layouts[name]
            raise
        return self._layouts[name]

    def _build(self, name, members):
        size, unit = 0, None   # the bit-field storage now open: [bytes, bits used, offset]
        layout = []
        for m in members:
            t = m["type"]
            if m["bits"] is not None:
                nbytes = 1 if t == "bool" else PRIM[t][1]
                if m["bits"] < 1 or m["bits"] > 8 * nbytes:
                    raise SchemaError(f"{name}.{m['name']}: {m['bits']} bits won't fit a {t}")
                # A bool joins whatever integer unit is open; an integer joins one of its own width.
                fits = unit is not None and unit[1] + m["bits"] <= 8 * unit[0]
                if not (fits and (t == "bool" or unit[0] == nbytes)):
                    unit = [nbytes, 0, size]
                    size += nbytes
                layout.append(dict(m, offset=unit[2], unit_bytes=unit[0], shift=unit[1]))
                unit[1] += m["bits"]
                continue
            unit = None
            n = m["count"] or 1
            if t in PRIM:
                one = PRIM[t][1]
            else:
                sub = self._layout(t)
                if sub is None:
                    raise SchemaError(f"struct {name} contains itself")
                one = sub["size"]
            layout.append(dict(m, offset=size, size=one))
            size += one * n
        return {"members": layout, "size": size}

    def size(self, name):
        return self._layout(name)["size"]

    def _decode_one(self, name, buf, at):
        out = {}
        for m in self._layout(name)["members"]:
            t = m["type"]
            if m["bits"] is not None:
                raw = int.from_bytes(buf[at + m["offset"]: at + m["offset"] + m["unit_bytes"]], "little")
                v = (raw >> m["shift"]) & ((1 << m["bits"]) - 1)
                if t == "bool":
                    v = bool(v)
                elif t.startswith("int") and v >= 1 << (m["bits"] - 1):
                    v -= 1 << m["bits"]
                out[m["name"]] = v
                continue
            n, off = m["count"], at + m["offset"]
            if t == "char":
                text = bytes(buf[off: off + (n or 1)]).split(b"\0", 1)[0]
                out[m["name"]] = text.decode("utf-8", "replace")
            elif t in PRIM:
                fmt, one = PRIM[t]
                vals = list(_st.unpack_from("<" + fmt * (n or 1), buf, off))
                out[m["name"]] = vals if n else vals[0]
            else:
                one = m["size"]
                vals = [self._decode_one(t, buf, off + k * one) for k in range(n or 1)]
                out[m["name"]] = vals if n else vals[0]
        return out

    def decode(self, type_str, data):
        """Decodes a value of type ``struct:Name`` (a dict) or ``struct:Name[]`` (a list of dicts)."""
        if not type_str.startswith(SCHEMA_PREFIX):
            raise SchemaError(f"{type_str} isn't a struct type")
        name = type_str[len(SCHEMA_PREFIX):]
        buf = bytes(data)
        if name.endswith("[]"):
            name = name[:-2]
            one = self.size(name)
            if one == 0 or len(buf) % one:
                raise SchemaError(f"{len(buf)} bytes isn't a whole number of {name} ({one} bytes each)")
            return [self._decode_one(name, buf, k * one) for k in range(len(buf) // one)]
        if len(buf) < self.size(name):
            raise SchemaError(f"{len(buf)} bytes is short of a {name} ({self.size(name)} bytes)")
        return self._decode_one(name, buf, 0)

    def can_decode(self, type_str):
        if not type_str.startswith(SCHEMA_PREFIX):
            return False
        try:
            self.size(type_str[len(SCHEMA_PREFIX):].removesuffix("[]"))
            return True
        except SchemaError:
            return False


# WPILib's own geometry and kinematics schemas, as wpimath publishes them: a log or a robot that
# leaves one out (an older AdvantageKit) still decodes. Units as WPILib keeps them: meters, radians,
# meters per second.
WPILIB = {
    "Translation2d": "double x;double y",
    "Rotation2d": "double value",
    "Pose2d": "Translation2d translation;Rotation2d rotation",
    "Twist2d": "double dx;double dy;double dtheta",
    "ChassisSpeeds": "double vx;double vy;double omega",
    "SwerveModuleState": "double speed;Rotation2d angle",
    "SwerveModulePosition": "double distance;Rotation2d angle",
    "Translation3d": "double x;double y;double z",
    "Quaternion": "double w;double x;double y;double z",
    "Rotation3d": "Quaternion q",
    "Pose3d": "Translation3d translation;Rotation3d rotation",
}


def registry():
    """A registry that knows WPILib's geometry and kinematics; the robot's own schemas add to it."""
    r = Registry()
    for name, schema in WPILIB.items():
        r.add(name, schema)
    return r
