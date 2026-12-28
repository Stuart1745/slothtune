"""Decision 538: the connection follows what the robot is running.

A robot that drops comes back on the same connection by itself, and always did. What didn't follow was the
robot's code changing meanwhile: a read-only connection stayed read-only after the library started, and a full
one stayed "full" when the code that came back had no library (deployed from the team's own project), with
every test button sending to nobody.
"""
import os
import time
import unittest
from unittest import mock

from slothtune import contract as C
from slothtune import link as L
from slothtune import server, standardnt
from slothtune.tests.test_closed_link_531 import free_port

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class Robot:
    """A stand-in robot: its NetworkTables server, with or without the library's first topics."""

    def __init__(self, port, library=True, boot=11, protocol=C.PROTOCOL_VERSION):
        self.inst = L.ntcore.NetworkTableInstance.create()
        self.inst.startServer("", "127.0.0.1", 0, port)
        self.pubs = []
        self.pub("int", "/FMSInfo/FMSControlData", 32)
        if library:
            self.library(boot, protocol)

    def pub(self, kind, name, value):
        p = {"int": self.inst.getIntegerTopic, "str": self.inst.getStringTopic}[kind](name).publish()
        p.set(value)
        self.pubs.append(p)

    def library(self, boot=11, protocol=C.PROTOCOL_VERSION):
        self.pub("int", C.BOOT_ID, boot)
        self.pub("int", C.PROTOCOL, protocol)

    def end(self):
        if self.inst is not None:
            [p.close() for p in self.pubs]
            self.inst.stopServer()
            L.ntcore.NetworkTableInstance.destroy(self.inst)
            self.inst = None


@unittest.skipIf(L.ntcore is None, "pyntcore not installed")
class WithARobot(unittest.TestCase):
    def setUp(self):
        self.port, L.NT_PORT = L.NT_PORT, free_port()
        self.S = server.Session()
        self.S.last_poll = time.monotonic()
        self.patch = mock.patch.object(server, "S", self.S)
        self.patch.start()
        self.robot = None
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("SLOTHTUNE_READONLY", None)

    def tearDown(self):
        self.S.disconnect()
        self.until(lambda: not self.S.relinking, 12)
        self.patch.stop()
        if self.robot:
            self.robot.end()
        L.NT_PORT = self.port

    def until(self, what, seconds=15.0):
        end = time.time() + seconds
        while time.time() < end:
            if what():
                return True
            time.sleep(0.05)
        return bool(what())

    def connect(self, **robot):
        self.robot = Robot(L.NT_PORT, **robot)
        self.assertTrue(self.S.connect("host", "127.0.0.1"), self.S.connect_error)

    def comes_back(self, **robot):
        """The robot drops, and its code comes back as ``robot``."""
        link = self.S.link
        self.robot.end()
        self.assertTrue(self.until(lambda: not link.is_connected()))
        self.robot = Robot(L.NT_PORT, **robot)
        self.assertTrue(self.until(link.is_connected))
        time.sleep(0.5)
        return link

    def test_the_same_code_comes_back_on_the_same_connection(self):
        self.connect()
        link = self.comes_back(boot=12)
        self.assertTrue(self.until(lambda: link.get("int", C.BOOT_ID) == 12))
        self.assertEqual(self.S.misfit(), "")
        self.assertFalse(self.S.refit())
        self.assertIs(self.S.link, link)

    def test_a_library_that_starts_later_is_connected_to_in_full(self):
        self.connect(library=False)
        self.assertTrue(standardnt.is_readonly(self.S.link))
        self.assertFalse(self.S.refit())
        asked = self.S.where_asked["n"]
        self.robot.library()
        self.assertTrue(self.until(self.S.refit))
        self.assertTrue(self.until(lambda: self.S.relinked["n"] == 1))
        self.assertFalse(standardnt.is_readonly(self.S.link))
        self.assertEqual((self.S.relinked["why"], self.S.relinked["error"]), ("library", ""))
        self.assertEqual(self.S.where_asked["n"], asked + 1, "a person says again where the robot is")
        self.assertFalse(self.S.test_state["running"])

    def test_one_asked_to_be_read_only_stays_so(self):
        self.robot = Robot(L.NT_PORT)
        self.assertTrue(self.S.connect("host", "127.0.0.1", readonly=True))
        self.assertTrue(self.until(self.S.link.library_there))
        self.assertEqual(self.S.misfit(), "")

    def test_code_that_comes_back_without_the_library_makes_it_read_only_after_30_s(self):
        self.connect()
        self.comes_back(library=False)
        now = time.monotonic()
        self.assertEqual(self.S.misfit(now), "", "it may only be starting: 10 to 17 s on the real robots")
        self.assertEqual(self.S.misfit(now + 29), "")
        self.assertEqual(self.S.misfit(now + 31), "gone")
        with mock.patch.object(self.S, "NO_LIBRARY_S", 0.0):
            self.assertTrue(self.S.refit())
        self.assertTrue(self.until(lambda: self.S.relinked["n"] == 1))
        self.assertTrue(standardnt.is_readonly(self.S.link))
        self.assertEqual(standardnt.why(self.S.link), standardnt.READ_ONLY)
        self.assertEqual(self.S.relinked["why"], "gone")

    def test_a_slow_start_never_costs_the_connection(self):
        self.connect()
        link = self.comes_back(library=False)
        now = time.monotonic()
        self.S.misfit(now)
        self.robot.library(boot=12)
        self.assertTrue(self.until(lambda: link.get("int", C.PROTOCOL) == C.PROTOCOL_VERSION))
        self.assertEqual(self.S.misfit(now + 60), "")
        self.assertIsNone(self.S.no_library_since)

    def test_another_protocol_ends_it_with_the_reason(self):
        self.connect()
        self.comes_back(boot=12, protocol=C.PROTOCOL_VERSION + 1)
        self.assertTrue(self.until(self.S.refit))
        self.assertTrue(self.until(lambda: self.S.relinked["n"] == 1))
        self.assertIsNone(self.S.link)
        self.assertIsNone(self.S.wanted, "trying again can't change it")
        self.assertIn("different versions of Sloth Tune", self.S.relinked["error"])

    def test_never_during_a_test_or_a_tune(self):
        self.connect(library=False)
        self.robot.library()
        self.assertTrue(self.until(lambda: self.S.misfit() == "library"))
        self.S.test_state = {"running": True}
        self.assertFalse(self.S.refit())
        self.S.test_state = {"running": False}
        self.S.autotune = mock.Mock(state="paused")
        self.assertFalse(self.S.refit())
        self.S.autotune = None

    def test_disconnect_means_it(self):
        self.connect(library=False)
        self.S.disconnect()
        self.robot.library()
        self.assertEqual(self.S.misfit(), "")
        self.assertIsNone(self.S.wanted)

    def test_disconnect_while_it_is_connecting_again_wins(self):
        self.connect()
        how, wait = self.S.wanted, L.RobotLink.wait_connected

        def pressed(lk, timeout=6.0):
            got = wait(lk, timeout)
            self.S.disconnect()
            return got
        with mock.patch.object(L.RobotLink, "wait_connected", pressed):
            self.S._relink(how, "library")
        self.assertIsNone(self.S.link)
        self.assertEqual(self.S.relinked["n"], 0)

    def test_keep_trying_connects_when_the_robot_answers(self):
        """Decision 541."""
        with mock.patch.object(L.RobotLink, "wait_connected", lambda lk, timeout=6.0, w=L.RobotLink.wait_connected: w(lk, 0.5)):
            r = server.api_connect({"target": "host", "host": "127.0.0.1", "keep": True})
            self.assertEqual((r["ok"], r["trying"]), (True, True))
            self.assertTrue(server.api_state(None)["waiting"])
            time.sleep(1.5)
            self.assertIsNone(self.S.link)
            self.robot = Robot(L.NT_PORT)
            self.assertTrue(self.until(lambda: self.S.relinked["n"] == 1))
        self.assertEqual(self.S.relinked["why"], "waited")
        self.assertFalse(standardnt.is_readonly(self.S.link))
        self.assertTrue(self.until(lambda: not server.api_state(None)["waiting"]))

    def test_only_a_robot_that_did_not_answer_is_worth_trying_again(self):
        self.robot = Robot(L.NT_PORT, protocol=C.PROTOCOL_VERSION + 1)
        r = server.api_connect({"target": "host", "host": "127.0.0.1"})
        self.assertEqual((r["ok"], r["retry"]), (False, False))
        self.robot.end()
        with mock.patch.object(L.RobotLink, "wait_connected", lambda lk, timeout=6.0: False):
            r = server.api_connect({"target": "host", "host": "127.0.0.1"})
        self.assertEqual((r["ok"], r["retry"]), (False, True))
        self.assertIsNone(self.S.wanted)

    def test_stop_trying_stops(self):
        self.S.keep_trying("host", "127.0.0.1")
        time.sleep(0.5)     # in the middle of a try
        self.S.disconnect()
        self.assertTrue(self.until(lambda: not self.S.relinking, 12))
        self.assertEqual(self.S.relinked["n"], 0, "nothing to say: a person stopped it")
        self.assertFalse(self.S.waiting)
        self.robot = Robot(L.NT_PORT)
        time.sleep(1)
        self.assertIsNone(self.S.link)

    def test_a_connect_meanwhile_is_not_undone_by_the_old_try(self):
        self.S.keep_trying("host", "127.0.0.1")
        old = self.S.relinker
        self.S.keep_trying("host", "127.0.0.1")
        time.sleep(0.2)
        self.assertIsNot(self.S.relinker, old)
        with self.S.lock:
            self.robot = Robot(L.NT_PORT)
            self.assertTrue(self.S.connect("host", "127.0.0.1"))
        link = self.S.link
        self.assertTrue(self.until(lambda: not self.S.relinking, 12))
        self.assertIs(self.S.link, link)

    def test_it_ends_after_the_page_closes(self):
        self.S.keep_trying("host", "127.0.0.1")
        self.S.last_poll = time.monotonic() - 61
        self.assertTrue(self.until(lambda: not self.S.relinking, 12))

    def test_the_page_is_told_the_robot_dropped(self):
        self.connect()
        self.assertFalse(server.api_state(None)["lost"])
        self.robot.end()
        self.assertTrue(self.until(lambda: server.api_state(None)["lost"]))
        self.S.disconnect()
        self.assertFalse(server.api_state(None)["lost"])


class ThePage(unittest.TestCase):
    def test_it_says_each(self):
        with open(os.path.join(WEB, "app.js"), encoding="utf-8") as fh:
            app = fh.read()
        for part in ("· reconnecting`", "The robot is back: connected again.", "The robot runs a different version",
                     "library running now: connected in full."):
            self.assertIn(part, app)


if __name__ == "__main__":
    unittest.main()
