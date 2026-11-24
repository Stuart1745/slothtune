"""LED controllers on the Live tab (decisions 134-136): REV's Blinkin table read right, a strip's
colors, what the page is sent, the robot library's numbers agreeing with the tool's, and a try
round trip over NetworkTables against a robot played here."""

import os
import re
import shutil
import socket
import tempfile
import threading
import time
import unittest

try:
    import ntcore
except ImportError:  # pragma: no cover
    ntcore = None

from slothtune import contract as C
from slothtune import leds

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
JAVA = os.path.join(REPO, "common", "slothtune", "java", "frc", "lib", "slothtune")


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as fh:
        return fh.read()


class BlinkinTableTest(unittest.TestCase):
    def test_the_table_is_reves_hundred_patterns_in_order(self):
        p = leds.blinkin_patterns()
        self.assertEqual(len(p), 100)
        self.assertEqual([x["number"] for x in p], list(range(1, 101)))
        self.assertEqual([x["value"] for x in p], [f"{-0.99 + 0.02 * i:.2f}" for i in range(100)])
        by = {x["number"]: x["name"] for x in p}
        # Spot checks against REV-11-1105-LED-Patterns.pdf.
        self.assertEqual(by[1], "Rainbow, Rainbow Palette")
        self.assertEqual(by[29], "Color Waves, Party Palette")
        self.assertEqual(by[75], "Color 1 and Color 2, no blending (setup pattern)")
        self.assertEqual(by[79], "Hot Pink")
        self.assertEqual(by[100], "Black")
        for x in p:
            self.assertTrue(x["colors"], x)
            self.assertTrue(all(re.fullmatch(r"#[0-9a-f]{6}", c) for c in x["colors"]), x)

    def test_a_value_names_its_pattern(self):
        self.assertEqual(leds.blinkin("0.57")["name"], "Hot Pink")
        self.assertEqual(leds.blinkin(-0.43)["number"], 29)
        self.assertNotIn("between", leds.blinkin(0.57))
        self.assertEqual(leds.blinkin(0.575)["number"], 79, "the Blinkin takes the nearest pulse width")
        self.assertTrue(leds.blinkin(0.0).get("between"), "0 is between patterns 50 and 51")
        self.assertEqual(leds.blinkin(5)["number"], 100)
        self.assertIsNone(leds.blinkin(""))
        self.assertIsNone(leds.blinkin("nan"))

    def test_motion_follows_the_name(self):
        by = {x["name"]: x["motion"] for x in leds.blinkin_patterns()}
        self.assertEqual(by["Larson Scanner, Red"], "scan")
        self.assertEqual(by["Rainbow with Glitter"], "twinkle")
        self.assertEqual(by["Strobe, Gold"], "strobe")
        self.assertEqual(by["Hot Pink"], "still")

    def test_examples_lights_name_the_patterns_they_say(self):
        src = read(REPO, "Examples", "src", "main", "java", "frc", "robot", "Subsystems", "Lights.java")
        found = re.findall(r"BLINKIN_\w+ = (-?[\d.]+);\s*// (\d+): (.+)", src)
        self.assertGreaterEqual(len(found), 4)
        for value, number, name in found:
            p = leds.blinkin(value)
            self.assertEqual((p["number"], p["name"]), (int(number), name.strip()))


class StripAndPageTest(unittest.TestCase):
    def test_strip_colors(self):
        self.assertEqual(leds.strip_colors("ff0000" + "00FF00" + "zzzzzz" + "0000ff"), ["#ff0000", "#00ff00", "#0000ff"])
        self.assertEqual(leds.strip_colors(""), [])

    def test_describe_each_kind(self):
        out = leds.describe([
            {"name": "Blinkin", "kind": "BLINKIN", "info": "PWM 9", "code": "0.61", "shown": "-0.99", "try_left": 3.2},
            {"name": "Strip", "kind": "STRIP", "info": "2 LEDs", "code": "ff000000ff00", "shown": "ff000000ff00", "try_left": 0},
            {"name": "Other", "kind": "PANEL", "info": "I2C", "code": "hello", "shown": "hello", "try_left": 0},
        ])
        self.assertEqual(out[0]["code"]["pattern"]["name"], "Red")
        self.assertEqual(out[0]["shown"]["pattern"]["number"], 1)
        self.assertEqual(out[0]["try_left"], 3.2)
        self.assertEqual(out[1]["code"]["colors"], ["#ff0000", "#00ff00"])
        self.assertEqual(out[2]["code"], {"text": "hello"})
        self.assertEqual(leds.describe(None), [])

    def test_the_tool_and_the_robot_agree_on_the_numbers(self):
        board = read(JAVA, "LedBoard.java")
        self.assertEqual(float(re.search(r"MAX_TRY_S = ([\d.]+);", board).group(1)), C.LEDS_MAX_TRY_S)
        self.assertEqual(float(re.search(r"DEFAULT_TRY_S = ([\d.]+);", board).group(1)), leds.DEFAULT_TRY_S)
        device = read(JAVA, "LedDevice.java")
        for p, _ in leds.STRIP_TRIES:
            self.assertTrue(p.startswith("#") or f'"{p}"' in device, p)
        pats = leds.patterns()
        self.assertEqual((pats["max_s"], pats["default_s"], len(pats["blinkin"])), (15, 5, 100))

    def test_describe_the_kinds_that_report_back(self):
        out = leds.describe([
            {"name": "Glow", "kind": "PDH", "info": "CAN 1", "code": "on", "shown": "off",
             "reported": "ok|off", "try_left": 2},
            {"name": "Camera", "kind": "LIMELIGHT", "info": "NetworkTables limelight", "code": "off", "shown": "off",
             "reported": "bad|no answer: its heartbeat stopped", "try_left": 0},
            {"name": "Lights", "kind": "CONNECTORX", "info": "USB 1, zone main", "code": "00ff00", "shown": "00ff00",
             "reported": "ok|connected", "try_left": 0},
            {"name": "Old", "kind": "STRIP", "info": "1 LED", "code": "000000", "shown": "000000", "try_left": 0},
        ])
        self.assertEqual([d["style"] for d in out], ["switch", "camera", "strip", "strip"])
        self.assertEqual(out[0]["code"]["text"], "on")
        self.assertEqual(out[0]["reported"], {"ok": True, "text": "off"})
        self.assertEqual(out[1]["code"]["words"], "Off")
        self.assertEqual(out[1]["reported"]["ok"], False)
        self.assertEqual(out[2]["code"]["colors"], ["#00ff00"])
        self.assertEqual(out[2]["label"], "Lumyn ConnectorX")
        self.assertIsNone(out[3]["reported"], "robot code older than the topic, or a kind that can't report")
        self.assertEqual(leds.reported("plain words"), {"ok": True, "text": "plain words"})

    def test_switch_and_camera_tries_are_the_robots_words(self):
        device = read(JAVA, "LedDevice.java")
        pats = leds.patterns()
        self.assertEqual([p["pattern"] for p in pats["switch"]], ["on", "off"])
        words = re.search(r'WORDS = \{([^}]*)\}', device).group(1)
        self.assertEqual(re.findall(r'"(\w+)"', words), list(leds.CAMERA_MODES))
        self.assertEqual({p["pattern"] for p in pats["camera"]}, set(leds.CAMERA_MODES))
        for kind in leds.STYLE:
            self.assertIn(f'"{kind}"', device + read(REPO, "docs", "LEDS.md"), kind)

    def test_a_switch_the_simulator_cant_read_is_drawn_as_such(self):
        # WPILib's simulator ignores a PDH's switch and always reads it off: the robot sends "unread"
        # there, and the page says so instead of drawing it off.
        self.assertIn('NOT_READ = "unread"', read(JAVA, "LedDevice.java"))
        page = read(REPO, "tools", "slothtune", "web", "leds.js")
        self.assertIn('s.text === "unread"', page)
        self.assertIn("Not read in the simulator", page)
        out = leds.describe([{"name": "Under-glow", "kind": "PDH", "info": "CAN 1", "code": "unread",
                              "shown": "unread", "reported": "ok|not read: the simulator doesn't model the switch"}])
        self.assertEqual(out[0]["code"], {"text": "unread"})
        self.assertTrue(out[0]["reported"]["ok"])

    def test_connectorx_adapter_uses_lumyns_names(self):
        # The adapter in docs/LEDS.md was compiled against LumynLabs-java 2026.1.2 and 2026.2.0. These
        # are the names javap printed from those jars; the lower-case guesses it once used don't exist.
        doc = read(REPO, "docs", "LEDS.md")
        block = re.search(r"## Lumyn Labs ConnectorX \(adapter\).*?```java\n(.*?)```", doc, re.S).group(1)
        for name in ("import com.lumynlabs.connection.usb.USBPort;", "import com.lumynlabs.devices.ConnectorX;",
                     "import com.lumynlabs.domain.led.DirectLED;", "cx.Connect(USBPort.kUSB1)",
                     "cx.leds.createDirectLED(zoneId, count)", "zone.update(buffer)", "zone::update",
                     "zone.getZoneId()", "cx.IsConnected()"):
            self.assertIn(name, block)
        for guess in ("cx.connect(", "isConnected(", "directLed(", "UNVERIFIED"):
            self.assertNotIn(guess, block)

    def test_the_reported_topic_is_the_robots(self):
        topics = read(JAVA, "SlothTuneTopics.java")
        self.assertIn('LEDS_REPORTED = LEDS + "Reported"', topics)
        self.assertEqual(C.LEDS_REPORTED, C.LEDS + "Reported")

    def test_the_try_is_a_robot_write(self):
        from slothtune import standardnt
        self.assertIn("/api/leds/try", standardnt.ROBOT_WRITES)
        self.assertEqual(standardnt.StandardLink.leds(object.__new__(standardnt.StandardLink)), [])


class FakeLink:
    def __init__(self):
        self.sent = []

    def is_connected(self):
        return True

    def try_led(self, name, pattern, seconds):
        self.sent.append((name, pattern, seconds))
        return f"{name} shows {pattern} for {seconds:.0f} s, then goes back to the team's code."


class ServerTest(unittest.TestCase):
    def setUp(self):
        from slothtune import server
        self.server = server
        self.keep = server.S.link

    def tearDown(self):
        self.server.S.link = self.keep

    def test_try_clamps_the_time_and_says_what_the_robot_said(self):
        self.server.S.link = FakeLink()
        r = self.server.api_leds_try({"name": "Strip", "pattern": "walk", "seconds": 99})
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.server.S.link.sent, [("Strip", "walk", 15.0)])
        self.assertFalse(self.server.api_leds_try({"pattern": "walk"})["ok"])
        self.server.S.link = None
        self.assertFalse(self.server.api_leds_try({"name": "Strip", "pattern": "walk"})["ok"])

    def test_patterns(self):
        r = self.server.api_leds_patterns(None)
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["blinkin"]), 100)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipIf(ntcore is None, "pyntcore not installed")
class RoundTripTest(unittest.TestCase):
    """The link reads what LedBoard publishes and sends a try LedBoard answers: the robot's side is
    played here with the same topics."""

    def setUp(self):
        from slothtune import link as L
        self.L = L
        self.dir = tempfile.mkdtemp(prefix="slothtune-leds-")
        self.port = free_port()
        self.srv = ntcore.NetworkTableInstance.create()
        self.srv.startServer(os.path.join(self.dir, "nt.json"), "127.0.0.1", 0, self.port)
        s = self.srv
        self.pubs = [s.getIntegerTopic(C.BOOT_ID).publish()]
        self.pubs[0].set(77)
        for topic, value in ((C.LEDS_NAMES, ["Blinkin", "Strip"]), (C.LEDS_KINDS, ["BLINKIN", "STRIP"]),
                             (C.LEDS_INFO, ["PWM 9", "2 LEDs"]), (C.LEDS_CODE, ["0.61", "ff0000ff0000"]),
                             (C.LEDS_SHOWN, ["0.61", "ff0000ff0000"]), (C.LEDS_REPORTED, ["", "ok|connected"])):
            p = s.getStringArrayTopic(topic).publish()
            p.set(value)
            self.pubs.append(p)
        left = s.getDoubleArrayTopic(C.LEDS_TRY_LEFT).publish()
        left.set([0.0, 0.0])
        self.pubs.append(left)
        self.ack_seq = s.getIntegerTopic(C.LEDS_TRY_ACK_SEQ).publish()
        self.ack_msg = s.getStringTopic(C.LEDS_TRY_ACK_MESSAGE).publish()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.robot, daemon=True)
        self.thread.start()
        self.keep_port = L.NT_PORT
        L.NT_PORT = self.port
        self.link = L.RobotLink(["127.0.0.1"], client_name="test-leds")

    def robot(self):
        s = self.srv
        seq = s.getIntegerTopic(C.LEDS_TRY_SEQ).subscribe(0)
        boot = s.getIntegerTopic(C.LEDS_TRY_BOOT_ID).subscribe(0)
        name = s.getStringTopic(C.LEDS_TRY_NAME).subscribe("")
        pat = s.getStringTopic(C.LEDS_TRY_PATTERN).subscribe("")
        secs = s.getDoubleTopic(C.LEDS_TRY_SECONDS).subscribe(0)
        last = seq.get()
        while not self.stop.is_set():
            v = seq.get()
            if v != last:
                last = v
                self.ack_msg.set(f"boot {boot.get()}: {name.get()} shows {pat.get()} for {secs.get():.0f} s")
                self.ack_seq.set(v)
            time.sleep(0.01)

    def tearDown(self):
        self.stop.set()
        self.thread.join(2)
        self.link.close()
        self.L.NT_PORT = self.keep_port
        self.pubs.clear()
        self.srv.stopServer()
        ntcore.NetworkTableInstance.destroy(self.srv)
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_read_and_try(self):
        end = time.time() + 10
        while time.time() < end and len(self.link.leds()) < 2:
            time.sleep(0.05)
        got = self.link.leds()
        self.assertEqual([(d["name"], d["kind"], d["info"], d["code"]) for d in got],
                         [("Blinkin", "BLINKIN", "PWM 9", "0.61"), ("Strip", "STRIP", "2 LEDs", "ff0000ff0000")])
        self.assertEqual(leds.describe(got)[0]["code"]["pattern"]["name"], "Red")
        self.assertEqual([d["reported"] for d in got], ["", "ok|connected"])
        while time.time() < end and self.link.get("int", C.BOOT_ID) != 77:
            time.sleep(0.05)
        self.assertEqual(self.link.try_led("Blinkin", "0.57", 4), "boot 77: Blinkin shows 0.57 for 4 s")
