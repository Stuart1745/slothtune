"""The read-only link (decision 124) against a NetworkTables server run here, publishing what a robot
without Sloth Tune's library publishes: YAGSL's telemetry, AdvantageKit's struct topics and inputs,
WPILib's FMSInfo. The topic names and types are the ones Peashooter's simulator publishes."""

import json
import os
import shutil
import socket
import struct
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

try:
    import ntcore
except ImportError:  # pragma: no cover
    ntcore = None

from slothtune import contract as C
from slothtune import monitor, standardnt

YAGSL = "/SmartDashboard/swerve/"
NAMES = ["frontleft", "frontright", "backleft", "backright"]


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipIf(ntcore is None, "pyntcore not installed")
class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="slothtune-nt-")
        self.port = free_port()
        self.server = ntcore.NetworkTableInstance.create()
        self.server.startServer(os.path.join(self.dir, "nt.json"), "127.0.0.1", 0, self.port)
        self.pubs = []
        client = ntcore.NetworkTableInstance.create()
        client.startClient4("test-readonly")
        client.setServer("127.0.0.1", self.port)
        self.link = standardnt.StandardLink(["127.0.0.1"], inst=client)

    def tearDown(self):
        self.link.close()
        self.pubs.clear()
        self.server.stopServer()
        ntcore.NetworkTableInstance.destroy(self.server)
        shutil.rmtree(self.dir, ignore_errors=True)

    def pub(self, kind, name, value):
        topic = {"double": self.server.getDoubleTopic, "bool": self.server.getBooleanTopic,
                 "int": self.server.getIntegerTopic, "str": self.server.getStringTopic,
                 "double[]": self.server.getDoubleArrayTopic}[kind](name)
        p = topic.publish()
        p.set(value)
        self.pubs.append(p)

    def raw(self, name, typ, data):
        p = self.server.getRawTopic(name).publish(typ)
        p.set(data)
        self.pubs.append(p)

    def settle(self, until, seconds=10.0):
        end = time.time() + seconds
        while time.time() < end:
            if until():
                return True
            time.sleep(0.05)
        return until()


class Yagsl(Base):
    def setUp(self):
        super().setUp()
        # Published in a different order than the drive's: the link puts them front-left first.
        for i, n in enumerate(reversed(NAMES)):
            m = YAGSL + "modules/" + n + "/"
            k = NAMES.index(n)
            self.pub("double", m + "Adjusted Absolute Encoder", 10.0 + k)
            self.pub("double", m + "Angle Setpoint", 12.0 + k)
            self.pub("double", m + "Raw Angle Encoder", 370.0 + k)
            self.pub("double", m + "Raw Absolute Encoder", 200.0 + k)
            self.pub("double", m + "Raw Drive Velocity", 1.5 + k)
            self.pub("double", m + "Speed Setpoint", 2.0)
            self.pub("double", m + "Raw Drive Encoder", 3.0 * k)
            self.pub("bool", m + "Absolute Encoder Read Issue", n == "backleft")
        self.pub("double[]", YAGSL + "wheelLocation", [12.0, 12.0, 12.0, -12.0, -12.0, 12.0, -12.0, -12.0])
        self.pub("double", YAGSL + "robotRotation", 33.0)
        self.pub("double", YAGSL + "maxSpeed", 4.1)
        self.pub("int", "/FMSInfo/FMSControlData", standardnt.CW_ENABLED | 32)
        self.assertTrue(self.settle(lambda: len(self.link.module_names()) == 4
                                    and self.link.val("/FMSInfo/FMSControlData") is not None
                                    and self.link.val(YAGSL + "modules/backright/Absolute Encoder Read Issue") is not None))

    def test_live_reads_yagsl_by_module(self):
        live = self.link.live()
        self.assertEqual(self.link.module_names(), NAMES)
        self.assertEqual(live["steer"], [10.0, 11.0, 12.0, 13.0])
        self.assertEqual(live["steer_sp"], [12.0, 13.0, 14.0, 15.0])
        self.assertEqual(live["steer_motor"], [370.0, 371.0, 372.0, 373.0])
        self.assertEqual(live["steer_raw"], [200.0, 201.0, 202.0, 203.0])
        self.assertEqual(live["v"], [1.5, 2.5, 3.5, 4.5])
        self.assertEqual(live["v_sp"], [2.0] * 4)
        self.assertEqual(live["pos"], [0.0, 3.0, 6.0, 9.0])
        self.assertEqual(live["abs_issue"], [0.0, 0.0, 1.0, 0.0])
        self.assertEqual(live["drive_volts"], [])   # YAGSL doesn't publish them: unknown, not zero
        self.assertEqual(live["heading"], 33.0)
        self.assertEqual(live["mode"], "TELEOP")
        self.assertIsNone(live["bus"])
        self.assertTrue(live["readonly"])
        self.assertIn("YAGSL", live["source"])
        self.assertIn("FMSInfo", live["source"])
        self.assertIsNotNone(live["t"])

    def test_robot_info(self):
        info = self.link.robot_info()
        self.assertEqual(info["modules"], NAMES)
        self.assertAlmostEqual(info["locations"][0][0], 0.3048)
        self.assertAlmostEqual(info["locations"][1][1], -0.3048)
        self.assertEqual(info["max_module_speed"], 4.1)
        self.assertTrue(info["readonly"])
        self.assertEqual(info["protocol"], 0)

    def test_project_order_wins(self):
        self.link.order = ["backright", "backleft", "frontright", "frontleft"]
        self.assertEqual(self.link.live()["steer"], [13.0, 12.0, 11.0, 10.0])

    def test_monitor_runs_on_it(self):
        now = [100.0]
        m = monitor.Monitor(40, clock=lambda: now[0])
        live = self.link.live()
        for _ in range(3):
            flags = m.update(live, self.link.module_names(), "UNSET")
            now[0] += 5.0
        self.assertIn(("absolute_read_issue", "backleft"), {(f["rule"], f["module"]) for f in flags})

    def test_sloth_tune_topics_never_read(self):
        self.pub("double[]", C.LIVE_STEER_DEG, [99.0] * 4)
        self.pub("int", C.PROTOCOL, C.PROTOCOL_VERSION)
        time.sleep(0.3)
        self.assertEqual(self.link.get("double[]", C.LIVE_STEER_DEG), [])
        self.assertFalse(self.link.has_harness())
        self.assertEqual(self.link.live()["steer"], [10.0, 11.0, 12.0, 13.0])


class AdvantageKit(Base):
    def setUp(self):
        super().setUp()
        self.raw("/AdvantageKit/.schema/struct:SwerveModuleState", "structschema", b"double speed;Rotation2d angle")
        self.raw("/AdvantageKit/.schema/struct:Rotation2d", "structschema", b"double value")
        states = b"".join(struct.pack("<dd", s, a) for s, a in ((1.0, 0.0), (-1.0, 1.5707963267948966),
                                                                    (0.5, 3.141592653589793), (0.0, -1.5707963267948966)))
        self.raw("/AdvantageKit/RealOutputs/SwerveStates/Measured", "struct:SwerveModuleState[]", states)
        self.raw("/AdvantageKit/RealOutputs/SwerveStates/Setpoints", "struct:SwerveModuleState[]", states)
        self.raw("/AdvantageKit/RealOutputs/Odometry/Robot", "struct:Pose2d", struct.pack("<ddd", 2.0, 2.5, 0.5))
        self.pub("bool", "/AdvantageKit/DriverStation/Enabled", True)
        self.pub("bool", "/AdvantageKit/DriverStation/Autonomous", True)
        self.pub("double", "/AdvantageKit/SystemStats/BatteryVoltage", 12.4)
        self.pub("double", "/AdvantageKit/PowerDistribution/Voltage", 12.3)
        self.pub("double[]", "/AdvantageKit/PowerDistribution/ChannelCurrent", [1.0, 2.0])
        for i, n in enumerate(NAMES):
            self.pub("double", f"/AdvantageKit/RealOutputs/Motors/{n} drive/AppliedVolts", 6.0 + i)
            self.pub("double", f"/AdvantageKit/RealOutputs/Motors/{n} drive/Amps", 20.0 + i)
            self.pub("str", f"/AdvantageKit/RealOutputs/Motors/{n} drive/Stage", "OK")
        self.link.order = list(NAMES)
        self.assertTrue(self.settle(lambda: len(self.link.module_names()) == 4
                                    and len(self.link.live()["drive_amps"]) == 4
                                    and self.link.val("/AdvantageKit/DriverStation/Autonomous") is not None
                                    and self.link.pose()))

    def test_struct_states_and_pose(self):
        live = self.link.live()
        self.assertEqual(self.link.module_names(), NAMES)
        self.assertEqual(live["v"], [1.0, -1.0, 0.5, 0.0])
        for got, want in zip(live["steer"], [0.0, 90.0, 180.0, -90.0]):
            self.assertAlmostEqual(got, want)
        self.assertEqual(live["steer_motor"], [])
        self.assertEqual(live["pose"][:2], [2.0, 2.5])
        self.assertAlmostEqual(live["pose"][2], 28.6478897565, places=6)
        self.assertAlmostEqual(live["heading"], 28.6478897565, places=6)   # no gyro topic: the pose's
        self.assertEqual(live["mode"], "AUTO")
        self.assertEqual(live["bus"], 12.4)
        self.assertEqual(live["pdh"], {"currents": [1.0, 2.0], "voltage": 12.3})
        self.assertEqual(live["drive_volts"], [6.0, 7.0, 8.0, 9.0])
        self.assertEqual(live["drive_amps"], [20.0, 21.0, 22.0, 23.0])
        self.assertEqual(live["steer_amps"], [])
        self.assertIn("AdvantageKit", live["source"])
        self.assertEqual(len(live["motors"]), 4)
        self.assertEqual(live["motors"][0]["stage"], "OK")

    def test_schemas_from_the_robot(self):
        self.link.live()
        self.assertEqual(self.link.registry.schemas["SwerveModuleState"], "double speed;Rotation2d angle")

    def test_no_project_names(self):
        self.link.order = []
        self.assertEqual(self.link.module_names(), ["module0", "module1", "module2", "module3"])


class Writes(Base):
    def test_every_write_refuses(self):
        lk = self.link
        for call in (lambda: lk.put("double", "/x", 1.0), lambda: lk.put_retained("str", "/x", "a"),
                     lambda: lk.run_test("drive_ff"), lambda: lk.set_environment("BLOCKS"),
                     lambda: lk.set_gains({"Steer/kP": 1}), lambda: lk.set_system_gains({}),
                     lambda: lk.set_battery("7"), lambda: lk.start_heartbeat(), lambda: lk.set_gui_deadman(True),
                     lambda: lk.gyro_command("calibrate"), lambda: lk.override_motors(), lambda: lk.clear_sticky(),
                     lambda: lk.sim_enable(True)):
            with self.assertRaises(standardnt.ReadOnly) as e:
                call()
            self.assertEqual(e.exception.code, "READ_ONLY")
            self.assertIn("Sloth Tune's library", str(e.exception))
        lk.set_gui_deadman(False)   # letting go is never refused
        self.assertTrue(lk.abort()[0])
        self.assertEqual(lk.gains(), {})
        self.assertEqual(lk.status()["state"], "IDLE")


class Server(Base):
    """The page's side: Live and Run diagnostics answer, every action that writes is refused."""

    def setUp(self):
        super().setUp()
        from slothtune import server
        from slothtune.preview.make import _Client
        self.S = server.S
        self.keep = (self.S.link, self.S.monitor, self.S.target)
        self.pub("double", YAGSL + "modules/frontleft/Adjusted Absolute Encoder", 5.0)
        self.pub("double", YAGSL + "modules/frontleft/Raw Drive Velocity", 0.0)
        self.pub("int", "/FMSInfo/FMSControlData", 32)
        self.assertTrue(self.settle(lambda: self.link.module_names() == ["frontleft"]
                                    and self.link.val("/FMSInfo/FMSControlData") is not None))
        self.S.link, self.S.monitor, self.S.target = self.link, monitor.Monitor(40), "host"
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.c = _Client(f"http://127.0.0.1:{self.httpd.server_address[1]}", server.TOKEN)

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.S.link, self.S.monitor, self.S.target = self.keep
        super().tearDown()

    def test_live_and_state(self):
        r = self.c.get("/api/live")
        self.assertTrue(r["readonly"])
        self.assertEqual(r["live"]["steer"], [5.0])
        self.assertEqual(r["live"]["mode"], "DISABLED")
        st = self.c.get("/api/state")
        self.assertTrue(st["readonly"])
        self.assertIn("Sloth Tune's library", st["readonly_why"])
        self.assertEqual(st["gains"], {})

    def test_writes_refused(self):
        for path in sorted(standardnt.ROBOT_WRITES):
            r = self.c.post(path, {"test": "drive_ff", "mode": "BLOCKS", "id": "7", "on": True, "held": True})
            self.assertEqual((path, r.get("code")), (path, "READ_ONLY"))
            self.assertFalse(r["ok"])
        self.assertTrue(self.c.post("/api/abort", {})["ok"])

    def test_practice_autotune_runs_read_only(self):
        # A made-up practice model drives nothing on the robot, so read-only lets it start; a robot run
        # (and a continue of one) is still refused.
        from slothtune import server
        keep = server.S.autotune
        try:
            r = self.c.post("/api/autotune/start", {"loop": "steer", "target": "practice", "rounds": 1})
            self.assertNotEqual(r.get("code"), "READ_ONLY", r)
            self.assertTrue(r["ok"], r)
            self.assertEqual(server.S.autotune.target, "practice")
        finally:
            self.c.post("/api/autotune/stop", {})
            server.S.autotune = keep
        self.assertEqual(self.c.post("/api/autotune/start", {"loop": "steer", "target": "robot"}).get("code"), "READ_ONLY")
        self.assertTrue(server.practice_only("/api/systems/autotune/start", {"practice": True}))
        self.assertFalse(server.practice_only("/api/systems/autotune/start", {}))
        self.assertFalse(server.practice_only("/api/test", {"target": "practice", "practice": True}))

    def test_diagnostics_still_run(self):
        r = self.c.post("/api/diagnostics", {"skip_net": True})
        self.assertTrue(r["ok"])
        self.assertTrue(r["connected"])

    def test_every_write_route_is_listed(self):
        from slothtune import server
        for path in standardnt.ROBOT_WRITES:
            self.assertIn(path, server.POST)


class Page(unittest.TestCase):
    def test_page_lists_the_same_writes(self):
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "app.js")
        with open(web, encoding="utf-8") as fh:
            text = fh.read()
        block = text[text.index("const ROBOT_WRITES = ["):]
        block = block[block.index("[") : block.index("];") + 1]
        self.assertEqual(sorted(json.loads(block)), sorted(standardnt.ROBOT_WRITES))


if __name__ == "__main__":
    unittest.main()
