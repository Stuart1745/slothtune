"""WPILib packed structs (decision 125): the layouts a robot's swerve telemetry uses, packed by hand
with Python's struct module exactly as WPILib's spec lays them out, and the spec's harder corners
(bit-fields, enums, char strings, nested arrays, a schema the robot sends itself)."""

import math
import struct
import unittest

from slothtune import structs


def pack(fmt, *vals):
    return struct.pack("<" + fmt, *vals)


class Geometry(unittest.TestCase):
    def setUp(self):
        self.r = structs.registry()

    def test_sizes(self):
        self.assertEqual(self.r.size("Translation2d"), 16)
        self.assertEqual(self.r.size("Rotation2d"), 8)
        self.assertEqual(self.r.size("Pose2d"), 24)
        self.assertEqual(self.r.size("SwerveModuleState"), 16)
        self.assertEqual(self.r.size("Pose3d"), 56)

    def test_pose2d(self):
        got = self.r.decode("struct:Pose2d", pack("ddd", 1.5, -2.25, math.pi / 2))
        self.assertEqual(got, {"translation": {"x": 1.5, "y": -2.25}, "rotation": {"value": math.pi / 2}})

    def test_swerve_states_array(self):
        data = b"".join(pack("dd", s, a) for s, a in ((1.0, 0.1), (2.0, 0.2), (-3.0, 0.3), (4.0, -0.4)))
        got = self.r.decode("struct:SwerveModuleState[]", data)
        self.assertEqual([m["speed"] for m in got], [1.0, 2.0, -3.0, 4.0])
        self.assertEqual([m["angle"]["value"] for m in got], [0.1, 0.2, 0.3, -0.4])

    def test_empty_array(self):
        self.assertEqual(self.r.decode("struct:SwerveModuleState[]", b""), [])

    def test_ragged_array_refused(self):
        with self.assertRaises(structs.SchemaError):
            self.r.decode("struct:SwerveModuleState[]", b"\0" * 20)

    def test_short_value_refused(self):
        with self.assertRaises(structs.SchemaError):
            self.r.decode("struct:Pose2d", b"\0" * 16)

    def test_not_a_struct(self):
        with self.assertRaises(structs.SchemaError):
            self.r.decode("double[]", b"")
        self.assertFalse(self.r.can_decode("double"))
        self.assertTrue(self.r.can_decode("struct:Pose2d[]"))
        self.assertFalse(self.r.can_decode("struct:Nope"))


class RobotSchemas(unittest.TestCase):
    def test_schema_from_nt_topic_and_log_entry(self):
        r = structs.Registry()
        self.assertTrue(r.add_entry("/.schema/struct:Rotation2d", b"double value"))
        self.assertTrue(r.add_entry(".schema/struct:SwerveModuleState", "double speed;Rotation2d angle"))
        self.assertFalse(r.add_entry("/SmartDashboard/swerve/robotRotation", b""))
        self.assertFalse(r.add_entry("/.schema/proto:Pose2d", b""))
        got = r.decode("struct:SwerveModuleState", pack("dd", 2.5, 1.0))
        self.assertEqual(got, {"speed": 2.5, "angle": {"value": 1.0}})

    def test_missing_nested_schema(self):
        r = structs.Registry()
        r.add("Pair", "Thing a;Thing b")
        self.assertFalse(r.can_decode("struct:Pair"))
        r.add("Thing", "int16 v")   # it arrives later: the layout is worked out again
        self.assertEqual(r.decode("struct:Pair", pack("hh", -1, 7)), {"a": {"v": -1}, "b": {"v": 7}})

    def test_struct_that_contains_itself(self):
        r = structs.Registry()
        r.add("Loop", "int8 a;Loop b")
        with self.assertRaises(structs.SchemaError):
            r.size("Loop")
        with self.assertRaises(structs.SchemaError):   # and again: nothing half-built was kept
            r.size("Loop")

    def test_every_primitive_little_endian_no_padding(self):
        r = structs.Registry()
        r.add("All", "bool b;char c;int8 i8;uint8 u8;int16 i16;uint16 u16;int32 i32;uint32 u32;"
                     "int64 i64;uint64 u64;float f;float32 f32;double d;float64 f64")
        data = pack("?cbBhHiIqQffdd", True, b"Z", -5, 250, -300, 60000, -70000, 4000000000,
                    -(1 << 40), 1 << 63, 0.5, -0.25, 1e-3, -2e9)
        self.assertEqual(r.size("All"), len(data))
        got = r.decode("struct:All", data)
        self.assertEqual(got["b"], True)
        self.assertEqual(got["c"], "Z")
        self.assertEqual((got["i8"], got["u8"], got["i16"], got["u16"]), (-5, 250, -300, 60000))
        self.assertEqual((got["i32"], got["u32"], got["i64"], got["u64"]), (-70000, 4000000000, -(1 << 40), 1 << 63))
        self.assertEqual((got["f"], got["f32"], got["d"], got["f64"]), (0.5, -0.25, 1e-3, -2e9))

    def test_arrays_and_strings(self):
        r = structs.Registry()
        r.add("Named", "char name[8]; double v[3]; int16 one[1]")
        data = b"FL\0\0\0\0\0\0" + pack("ddd", 1, 2, 3) + pack("h", 9)
        self.assertEqual(r.decode("struct:Named", data), {"name": "FL", "v": [1.0, 2.0, 3.0], "one": [9]})
        full = b"frontrig" + pack("ddd", 0, 0, 0) + pack("h", 0)
        self.assertEqual(r.decode("struct:Named", full)["name"], "frontrig")

    def test_array_of_nested(self):
        r = structs.registry()
        r.add("Drive", "SwerveModuleState m[2]; uint8 n")
        data = pack("dddd", 1, 0.5, 2, -0.5) + bytes([2])
        got = r.decode("struct:Drive", data)
        self.assertEqual(got["m"][1], {"speed": 2.0, "angle": {"value": -0.5}})
        self.assertEqual(got["n"], 2)

    def test_enum_kept_as_its_number(self):
        r = structs.Registry()
        r.add("Mode", "enum {off=0, on=1, auto=2} int8 mode; {a=1,b=2} uint8 other")
        self.assertEqual(r.decode("struct:Mode", bytes([2, 1])), {"mode": 2, "other": 1})

    def test_bad_declaration(self):
        r = structs.Registry()
        r.add("Bad", "double")
        with self.assertRaises(structs.SchemaError):
            r.size("Bad")
        r.add("Bad2", "double x:3")
        with self.assertRaises(structs.SchemaError):
            r.size("Bad2")
        r.add("Bad3", "int8 x:9")
        with self.assertRaises(structs.SchemaError):
            r.size("Bad3")


class BitFields(unittest.TestCase):
    """The spec's packing: from the least significant bit, one unit per run of one width."""

    def test_same_type_shares_a_unit(self):
        r = structs.Registry()
        r.add("B", "uint8 a:3; uint8 b:4; uint8 c:2")   # c doesn't fit beside a and b: a new byte
        self.assertEqual(r.size("B"), 2)
        raw = 0b1_0110_101   # bit 7 is past b; a=5, b=6
        self.assertEqual(r.decode("struct:B", bytes([raw, 0b11])), {"a": 5, "b": 6, "c": 3})

    def test_signed_bit_field(self):
        r = structs.Registry()
        r.add("S", "int8 a:4; int8 b:4")
        self.assertEqual(r.decode("struct:S", bytes([0x7F])), {"a": -1, "b": 7})

    def test_bool_joins_the_integer_unit_before_it(self):
        r = structs.Registry()
        r.add("F", "uint16 a:10; bool on:1; bool fault:1")
        self.assertEqual(r.size("F"), 2)
        raw = (1 << 11) | 513
        self.assertEqual(r.decode("struct:F", raw.to_bytes(2, "little")), {"a": 513, "on": False, "fault": True})

    def test_bool_alone_opens_a_byte(self):
        r = structs.Registry()
        r.add("G", "double x; bool a:1; bool b:1")
        self.assertEqual(r.size("G"), 9)
        self.assertEqual(r.decode("struct:G", pack("d", 0) + bytes([2])), {"x": 0.0, "a": False, "b": True})

    def test_other_width_starts_a_new_unit(self):
        r = structs.Registry()
        r.add("W", "uint8 a:2; uint16 b:2; uint8 c:2")
        self.assertEqual(r.size("W"), 4)

    def test_a_plain_member_closes_the_unit(self):
        r = structs.Registry()
        r.add("P", "uint8 a:2; uint8 x; uint8 b:2")
        self.assertEqual(r.size("P"), 3)
        self.assertEqual(r.decode("struct:P", bytes([3, 200, 1])), {"a": 3, "x": 200, "b": 1})


if __name__ == "__main__":
    unittest.main()
