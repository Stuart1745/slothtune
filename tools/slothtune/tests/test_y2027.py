"""2027 beside 2026 (wpiyear.py and its users): a robot project on WPILib 2027 (SystemCore, the FIRST
Driver Station) is read without crashing and checked for its own year, while a 2026 one is checked
exactly as before. The fixtures are 2027-shaped: "2027_alpha7", wpilibYear, org.wpilib.GradleRIO,
the FIRST Driver Station's settings and its WPILOG, and /DriverStation/ControlWord's bits."""

import os
import struct
import tempfile
import unittest
import zipfile
from unittest import mock

from slothtune import dslog as D
from slothtune import installers as I
from slothtune import standardnt as N
from slothtune import station as ST
from slothtune import structs, versions, wpiyear as Y
from slothtune.tests.test_installers import FakeWeb, page, rel

Y27 = "2027_alpha7"


def project(root, name, prefs_year=None, settings=None, gradle=None, deps=()):
    p = os.path.join(root, name)
    os.makedirs(os.path.join(p, ".wpilib"))
    os.makedirs(os.path.join(p, "vendordeps"))
    if prefs_year is not None:
        with open(os.path.join(p, ".wpilib", "wpilib_preferences.json"), "w") as fh:
            fh.write('{"teamNumber": 1745, "projectYear": "%s"}' % prefs_year)
    if settings:
        with open(os.path.join(p, "settings.gradle"), "w") as fh:
            fh.write(settings)
    if gradle:
        with open(os.path.join(p, "build.gradle"), "w") as fh:
            fh.write(gradle)
    for fname, text in deps:
        with open(os.path.join(p, "vendordeps", fname), "w") as fh:
            fh.write(text)
    return p


GRADLE_27 = 'plugins {\n    id "java"\n    id "org.wpilib.GradleRIO" version "2027.0.0-alpha-7"\n}\n'
GRADLE_26 = 'plugins {\n    id "java"\n    id "edu.wpi.first.GradleRIO" version "2026.2.1"\n}\n'
SETTINGS_27 = "pluginManagement {\n    repositories {\n        String wpilibYear = '2027_alpha7'\n    }\n}\n"
REVLIB_27 = ('{"fileName": "REVLib.json", "name": "REVLib", "version": "2027.0.0-alpha-9", "wpilibYear": "2027_alpha7",'
             ' "jsonUrl": "https://pub/revlib27.json", "mavenUrls": ["https://m/"]}')


class YearTest(unittest.TestCase):
    def test_each_way_a_year_is_written(self):
        self.assertEqual((Y.number(Y27), Y.number("2026"), Y.number(2026), Y.number(None), Y.number("v2027.0.0-alpha-7")),
                         (2027, 2026, 2026, None, 2027))
        self.assertEqual((Y.systemcore(Y27), Y.systemcore("2026"), Y.systemcore("")), (True, False, None))
        self.assertEqual((Y.prerelease(Y27), Y.prerelease("2027.0.0-beta-2"), Y.prerelease("2026")), (("alpha", 7), ("beta", 2), None))
        self.assertEqual((Y.pretty(Y27), Y.pretty("2026")), ("2027 alpha 7", "2026"))
        self.assertEqual(Y.dep_year({"wpilibYear": Y27}), Y27)
        self.assertEqual(Y.dep_year({"frcYear": "2026"}), "2026")
        self.assertEqual(Y.gradlerio(GRADLE_27), ("org.wpilib", "2027.0.0-alpha-7"))
        self.assertEqual(Y.gradlerio(GRADLE_26), ("edu.wpi.first", "2026.2.1"))
        self.assertEqual(Y.test_mode(Y27), "Utility")
        self.assertEqual(Y.test_mode("2026"), "Test")
        self.assertIn("Utility", Y.test_mode(None))

    def test_the_project_says_its_year_three_ways(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(Y.of_project(project(d, "prefs", Y27)), Y27)
            self.assertEqual(Y.of_project(project(d, "settings", settings=SETTINGS_27)), Y27)
            self.assertEqual(Y.of_project(project(d, "gradle", gradle=GRADLE_27)), "2027")
            self.assertIsNone(Y.of_project(project(d, "nothing")))

    def test_wpilibs_folder_and_the_robots_parts(self):
        self.assertEqual(Y.install_dir(Y27, public=r"C:\Users\Public"), os.path.join(r"C:\Users\Public", "wpilib", Y27))
        self.assertEqual(Y.maven_platforms("2026"), ("linuxathena", "windowsx86-64"))
        self.assertEqual(Y.maven_platforms(Y27), ("linuxsystemcore", "windowsx86-64"))
        self.assertIn("linuxsystemcore", Y.maven_platforms(None))


class StationTest(unittest.TestCase):
    NI = {"installed": True, "version": "26.0.0.49166", "ini": True, "team": 1745}

    def by_id(self, checks):
        return {c["id"]: c for c in checks}

    def test_a_2027_year_no_longer_crashes_and_wants_the_first_ds(self):
        c = self.by_id(ST.driver_station(self.NI, 1745, Y27))
        self.assertEqual(c["ds-installed"]["level"], "warn")
        self.assertIn("FIRST Driver Station", c["ds-installed"]["why"])
        c = self.by_id(ST.driver_station({}, 1745, Y27, {"installed": True, "version": "2027.0.0-alpha-8",
                                                          "settings": True, "team": 9990, "image_tool": True}))
        self.assertEqual((c["ds-version"]["level"], c["ds-team"]["level"]), ("ok", "fail"))
        self.assertIn("Settings tab", c["ds-team"]["why"])
        self.assertIn("systemcore-tool", c)
        c = self.by_id(ST.driver_station({}, 1745, Y27, {"installed": True, "version": "2026.1.0", "settings": True, "team": 1745}))
        self.assertEqual((c["ds-version"]["level"], c["ds-team"]["level"]), ("fail", "ok"))

    def test_2026_unchanged_and_an_unknown_year_mentions_the_first_ds(self):
        self.assertEqual(ST.driver_station(self.NI, 1745, "2026", {"installed": True}),
                         ST.driver_station(self.NI, 1745, "2026"))
        self.assertIn("first-ds", self.by_id(ST.driver_station(self.NI, 1745, None, {"installed": True})))

    def test_no_firewall_rule_needed_on_2027(self):
        fw = {"profiles": {"Public": True}, "robot_profile": "Public", "ds_rules": []}
        self.assertEqual(ST.firewall(fw, True, Y27), [])
        self.assertEqual(ST.firewall(fw, True, "2026")[0]["level"], "fail")

    def test_robot_images_of_either_year(self):
        c = self.by_id(ST.robot_software("FRC_roboRIO2_2026_v1.2", "", Y27))
        self.assertEqual(c["robot-image"]["level"], "fail")
        c = self.by_id(ST.robot_software("limelightosr-2027.0.0-beta18", "", Y27))
        self.assertEqual(c["robot-image"]["level"], "ok")
        c = self.by_id(ST.robot_software("limelightosr-2027.0.0-beta18", "", "2026"))
        self.assertEqual(c["robot-image"]["level"], "fail")

    def test_accepted_images_from_either_gradlerio(self):
        with tempfile.TemporaryDirectory() as d:
            for group, gradle, ver in (("org.wpilib", GRADLE_27, "2027.0.0-alpha-7"), ("edu.wpi.first", GRADLE_26, "2026.2.1")):
                p = project(d, group, gradle=gradle)
                jar_dir = os.path.join(d, "home", ".gradle", "caches", "modules-2", "files-2.1", group, "GradleRIO", ver, "abc")
                os.makedirs(jar_dir)
                with zipfile.ZipFile(os.path.join(jar_dir, f"GradleRIO-{ver}.jar"), "w") as z:
                    z.writestr("x/WPIExtension.class", b"..2026_v1.2..")
                proj = type("P", (), {"path": p})()
                with mock.patch.object(ST.os.path, "expanduser", return_value=os.path.join(d, "home")):
                    self.assertEqual(ST.accepted_images(proj), ["2026_v1.2"], group)

    def test_the_whole_check_on_a_2027_project(self):
        out = {"checks": [], "facts": {"ds": {}, "first_ds": {"installed": True, "version": "2027.0.0-alpha-8",
                                                               "settings": True, "team": 1745}, "adapters": [], "firewall": {}}}
        ids = [c["id"] for c in ST.checks(out, 1745, Y27)]
        self.assertIn("ds-version", ids)


class VersionsTest(unittest.TestCase):
    def test_a_2027_vendordep_says_wpilibyear(self):
        with tempfile.TemporaryDirectory() as d:
            p = project(d, "r27", Y27, deps=[("REVLib.json", REVLIB_27)])
            self.assertEqual(versions.local(p)[0]["year"], Y27)

    def test_photonvision_by_the_years_number(self):
        r = [{"tag_name": "v2027.0.0", "prerelease": False, "assets": []}]
        self.assertEqual(versions.latest_photonvision(Y27, r)["version"], "v2027.0.0")


class InstallersTest(unittest.TestCase):
    def test_the_season_keeps_the_alpha(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(I.season([project(d, "a", Y27), project(d, "b", Y27), project(d, "c", "2026")]), Y27)

    def test_a_2027_alpha_project_takes_its_years_alphas(self):
        web = FakeWeb({"https://pub/revlib27.json": {"name": "REVLib", "version": "2027.0.0-alpha-10", "wpilibYear": Y27,
                                                     "jsonUrl": "https://pub/revlib27.json"}})
        robots = {"name": "REVLib", "version": "2027.0.0-alpha-9", "wpilibYear": Y27, "jsonUrl": "https://pub/revlib27.json"}
        chosen, why = I.choose_library(web, "REVLib", robots, Y27)
        self.assertEqual(chosen["version"], "2027.0.0-alpha-10")
        chosen, why = I.choose_library(web, "REVLib", dict(robots, version="2026.0.5", wpilibYear=None, frcYear="2026"), "2026")
        self.assertIn("another year", why)

    def test_wpilib_the_alpha_the_project_names(self):
        iso = "https://packages.wpilib.workers.dev/installer/v2027.0.0-alpha-7/WPILib_Windows-x64-2027.0.0-alpha-7.iso"
        web = FakeWeb({page("wpilibsuite/allwpilib"): [
            rel("v2027.0.0-alpha-8", pre=True, body="- [Windows (x64)](https://x/WPILib_Windows-x64-2027.0.0-alpha-8.iso)"),
            rel("v2027.0.0-alpha-7", pre=True, body=f"- [Windows (x64)]({iso}) (2.4 GB)"),
            rel("v2026.2.1", body="[Windows](https://packages.wpilib.workers.dev/installer/v2026.2.1/Win64/WPILib_Windows-2026.2.1.iso)")]},
            files={iso: b"iso"})
        self.assertEqual(I.wpilib(web, Y27)["url"], iso)
        self.assertEqual(I.wpilib(web, "2026")["version"], "2026.2.1")

    def test_the_first_ds_instead_of_ni_game_tools(self):
        web = FakeWeb({page(I.FIRST_DS): [rel("v2027.0.0-alpha-8", [("FirstDriverStation-win-x64-2027.0.0-alpha-8.exe", 9),
                                                                     ("FirstDriverStation-macOS-2027.0.0-alpha-8.pkg", 9)])]})
        item = I.first_ds(web, Y27)
        self.assertEqual((item["id"], item["file"]), ("first-ds", "FirstDriverStation-win-x64-2027.0.0-alpha-8.exe"))
        with mock.patch.object(I, "first_ds", return_value=dict(item, size=9)), \
                mock.patch.object(I, "game_tools", side_effect=AssertionError("NI's for a 2027 project")), \
                mock.patch.object(I, "libraries", return_value=[]), mock.patch.object(I, "_releases", return_value=[]), \
                mock.patch.object(I, "wpilib", side_effect=LookupError("x")), mock.patch.object(I, "rev_client", side_effect=LookupError("x")), \
                mock.patch.object(I, "rev_firmware", side_effect=LookupError("x")), mock.patch.object(I, "phoenix", side_effect=LookupError("x")), \
                mock.patch.object(I, "pathplanner", side_effect=LookupError("x")):
            cat = I.catalog(Y27, [], web)
        self.assertEqual([i["id"] for i in cat["items"]], ["first-ds"])
        self.assertTrue(any("Limelight Hardware Manager" in m["name"] for m in cat["missing"]))
        self.assertIn("27.x", I.firmware_note(Y27))
        self.assertEqual(I.firmware_note("2026"), I.FIRMWARE_2026)

    def test_the_vendor_libraries_go_in_wpilibs_2027_folder(self):
        self.assertIn(r"%PUBLIC%\wpilib\2027_alpha7", I.INSTALL_CMD.format(year=Y27))


# ------------------------------------------------------------------------- the FIRST Driver Station
def pb_varint(n):
    out = b""
    while True:
        b, n = n & 0x7F, n >> 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def pb(num, value):
    if isinstance(value, int):
        return pb_varint(num << 3) + pb_varint(value)
    value = value.encode() if isinstance(value, str) else value
    return pb_varint(num << 3 | 2) + pb_varint(len(value)) + value


def field(name, number, ftype, type_name=""):
    return pb(1, name) + pb(3, number) + pb(5, ftype) + (pb(6, type_name) if type_name else b"")


# A FileDescriptorProto for the console line, as the log carries it: package mrc.proto.
CONSOLE_SCHEMA = pb(1, "console.proto") + pb(2, "mrc.proto") + pb(4, pb(1, "ProtobufConsoleLineTimestamp")
                                                                   + pb(2, field("console_line", 1, 9))
                                                                   + pb(2, field("sequence_number", 2, 13)))


def first_ds_log(path):
    """A FIRST Driver Station session: heard at 1 s, enabled at 2 s, quiet 5-5.5 s while enabled,
    a brownout at 6 s, a crash at 7 s, gone at 9 s. Values logged on change, with the DS: prefix."""
    from wpiutil import DataLogWriter

    log = DataLogWriter(path)
    us = lambda t: int(t * 1e6) + 1  # noqa: E731
    e_udp = log.start("DS:/Dscomm/Status/Connection/UdpConnAddr", "int64", "", 1)
    e_word = log.start("DS:/Dscomm/Status/Robot/StatusWord", "int64", "", 1)
    e_bat = log.start("DS:/Dscomm/Status/Power/Battery", "double", "", 1)
    e_rtt = log.start("DS:/Dscomm/Status/Timing/DirectRtt", "int64", "", 1)
    e_cpu = log.start("DS:/Dscomm/Status/Resources/CPU", "double", "", 1)
    e_schema = log.start("DS:/.schema/proto:console.proto", "proto:FileDescriptorProto", "", 1)
    e_line = log.start("DS:/Dscomm/Console/ConsoleLine", "proto:mrc.proto.ProtobufConsoleLineTimestamp", "", 1)
    e_err = log.start("DS:/Dscomm/Console/ErrorInfo", "proto:mrc.proto.ProtobufErrorInfoTimestamp", "", 1)
    e_crash = log.start("DS:/Dscomm/Console/ProgramCrashInfo", "proto:mrc.proto.ProtobufProgramCrashInfoTimestamp", "", 1)
    log.appendRaw(e_schema, CONSOLE_SCHEMA, us(0))
    log.appendInteger(e_udp, 0, us(0))
    for t, v in ((1, 0x0A112D02), (5, 0), (5.5, 0x0A112D02), (9, 0)):
        log.appendInteger(e_udp, v, us(t))
    for t, v in ((1, 0x2), (2, 0x2 | 0x4), (6, 0x2 | 0x4 | 0x10), (6.2, 0x2 | 0x4), (8, 0x2)):
        log.appendInteger(e_word, v, us(t))
    for t, v in ((1, 12.6), (6, 6.4), (6.2, 12.1)):
        log.appendDouble(e_bat, v, us(t))
    for t, v in ((1, -1), (1.5, 3000), (3, 4000), (4, 5000)):
        log.appendInteger(e_rtt, v, us(t))
    log.appendDouble(e_cpu, 40.0, us(1))
    log.appendRaw(e_line, pb(1, "Robot program starting") + pb(2, 1), us(1.1))
    # Without its schema in the log: read by its text.
    log.appendRaw(e_err, pb(1, pb(1, "CAN: Message not found") + pb(2, "frc.robot.Robot.robotPeriodic")) + pb(2, 4), us(3))
    log.appendRaw(e_crash, pb(1, pb(1, "Unhandled exception: java.lang.NullPointerException") + pb(2, "at Robot.java:42")), us(7))
    log.flush()
    log.stop()


class FirstDsLogTest(unittest.TestCase):
    def test_protobuf_with_and_without_its_schema(self):
        sch = D.ProtoSchemas()
        sch.add(CONSOLE_SCHEMA)
        self.assertEqual(sch.decode("mrc.proto.ProtobufConsoleLineTimestamp", pb(1, "hello") + pb(2, 3)),
                         {"console_line": "hello", "sequence_number": 3})
        msg = D.ProtoSchemas().decode("x", pb(1, pb(1, "details here") + pb(2, "where")))
        self.assertEqual(D.message_text(msg), "details here")

    def test_a_session_read_into_the_same_checks(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "2027_01_09 10_00_00 FIRST_DS.wpilog")
            first_ds_log(path)
            self.assertEqual(D.find_first_ds_logs([d]), [path])
            s = D.latest_summary([d])
        self.assertEqual((s["format"], s["name"]), (D.FIRST_DS, "2027_01_09 10_00_00 FIRST_DS"))
        self.assertEqual(len(s["drops"]), 1)
        self.assertTrue(s["drops"][0]["while_enabled"])
        self.assertAlmostEqual(s["drops"][0]["length_s"], 0.5, places=2)
        self.assertEqual((s["brownouts"], s["min_volts"]), (1, 6.4))
        self.assertEqual(s["trip_ms"]["median"], 4.0)
        self.assertIsNone(s["loss_pct"]["mean"])
        self.assertEqual(s["errors"][0][1], 1)
        self.assertIn("NullPointerException", s["crashes"][0]["text"])
        c = {x["id"]: x for x in D.checks(s)}
        self.assertEqual((c["dslog-drops"]["level"], c["dslog-brownout"]["level"], c["dslog-crash"]["level"]),
                         ("fail", "fail", "fail"))
        self.assertIn("packet loss", c["dslog-format"]["why"])
        self.assertNotIn("dslog-loss", c)

    def test_the_newer_of_both_driver_stations(self):
        from slothtune.tests.test_dslog import dslog_bytes, session
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x FIRST_DS.wpilog")
            first_ds_log(path)
            ni = os.path.join(d, "2026_10_16 09_00_00 Fri.dslog")
            with open(ni, "wb") as fh:
                fh.write(dslog_bytes(session()))
            os.utime(path, (1_000_000, 1_000_000))
            self.assertEqual(D.latest_summary([d])["name"], "2026_10_16 09_00_00 Fri")
            os.utime(ni, (500_000, 500_000))
            self.assertEqual(D.latest_summary([d])["format"], D.FIRST_DS)


# ------------------------------------------------------------------------- /DriverStation/ControlWord
SCHEMA = ("uint64 opModeHash:56;enum{unknown=0,autonomous=1,teleoperated=2,utility=3} uint64 robotMode:2;"
          "bool enabled:1;bool eStop:1;bool fmsAttached:1;bool dsAttached:1;")


def word(mode, enabled=False, estop=False, fms=False, ds=True, op=0x1234):
    """The 64 bits, packed the way allwpilib's ControlWord.getNative() does."""
    return op | mode << 56 | enabled << 58 | estop << 59 | fms << 60 | ds << 61


class ControlWordTest(unittest.TestCase):
    def mode(self, value):
        fake = type("L", (), {"val": lambda self, name: None,
                              "control_word": lambda self: N.control_word(value)})()
        return N.StandardLink.mode(fake)

    def test_the_bits(self):
        for mode, name in ((1, "AUTO"), (2, "TELEOP"), (3, "UTILITY"), (0, "UNKNOWN")):
            self.assertEqual(self.mode(word(mode, enabled=True)), name)
        self.assertEqual(self.mode(word(3)), "DISABLED")
        self.assertEqual(self.mode(word(2, enabled=True, estop=True)), "ESTOP")
        self.assertEqual(self.mode(None), "UNKNOWN")
        cw = N.control_word(word(2, fms=True))
        self.assertEqual((cw["fms"], cw["ds"], cw["op_mode"]), (True, True, 0x1234))

    def test_raw_bytes_and_the_schemas_own_decoding_agree(self):
        reg = structs.registry()
        reg.add_entry("/.schema/struct:ControlWord", SCHEMA.encode())
        for w in (word(3, enabled=True), word(1, enabled=True, fms=True), word(2, estop=True)):
            raw = struct.pack("<Q", w)
            self.assertEqual(N.control_word(reg.decode("struct:ControlWord", raw)), N.control_word(raw))
            self.assertEqual(N.control_word(raw), N.control_word(w))

    def test_2026s_control_word_still_says_test(self):
        fake = type("L", (), {"val": lambda self, name: N.CW_ENABLED | N.CW_TEST if name == "/FMSInfo/FMSControlData" else None,
                              "control_word": lambda self: None})()
        self.assertEqual(N.StandardLink.mode(fake), "TEST")


if __name__ == "__main__":
    unittest.main()
