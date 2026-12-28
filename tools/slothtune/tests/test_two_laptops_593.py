"""Decision 593: two laptops on one robot. A test follows the laptop that started it."""
import os
import re
import socket
import time
import unittest

from slothtune import contract as C
from slothtune import link as L
from slothtune import server

HERE = os.path.dirname(os.path.abspath(__file__))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipIf(L.ntcore is None, "pyntcore not installed")
class TwoLaptops(unittest.TestCase):
    def setUp(self):
        self.port, port = L.NT_PORT, free_port()
        self.srv = L.ntcore.NetworkTableInstance.create()
        self.srv.startServer("", "127.0.0.1", 0, port)
        self.boot = self.srv.getIntegerTopic(C.BOOT_ID).publish()
        self.boot.set(77)
        L.NT_PORT = port
        self.links = [L.RobotLink(["127.0.0.1"], client_name="slothtune-gui") for _ in range(2)]
        for lk in self.links:
            self.addCleanup(lk.close)
            self.assertTrue(lk.wait_connected(8))

    def tearDown(self):
        L.NT_PORT = self.port
        self.boot.close()
        self.srv.stopServer()

    def until(self, what, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if what():
                return True
            time.sleep(0.02)
        return False

    def test_each_writes_its_own_heartbeat_and_hold(self):
        a, b = self.links
        self.assertNotEqual(a.laptop, b.laptop)
        subs = {lk: (self.srv.getDoubleTopic(f"{C.CLIENT}{lk.laptop}/Heartbeat").subscribe(-1.0),
                     self.srv.getBooleanTopic(f"{C.CLIENT}{lk.laptop}/Deadman").subscribe(False)) for lk in self.links}
        # Decision 595: a command line has no hold of its own, and writes none: its test takes a page's.
        cli = L.RobotLink(["127.0.0.1"], client_name="slothtune-cli")
        self.addCleanup(cli.close)
        self.assertTrue(cli.wait_connected(8))
        cli_beat = self.srv.getDoubleTopic(f"{C.CLIENT}{cli.laptop}/Heartbeat").subscribe(-1.0)
        cli.start_heartbeat()
        self.assertTrue(self.until(lambda: cli_beat.get() > 3))
        self.assertFalse(self.srv.getBooleanTopic(f"{C.CLIENT}{cli.laptop}/Deadman").exists())
        for lk in self.links:
            lk.set_gui_deadman(False)
            lk.start_heartbeat()
        a.set_gui_deadman(True)
        self.assertTrue(self.until(lambda: subs[a][1].get() and subs[a][0].get() > 3 and subs[b][0].get() > 3))
        self.assertFalse(subs[b][1].get())
        a.stop_heartbeat()
        time.sleep(0.3)
        gone, there = subs[a][0].get(), subs[b][0].get()
        self.assertTrue(self.until(lambda: subs[b][0].get() > there + 3))
        self.assertEqual(subs[a][0].get(), gone, "the first laptop's own heartbeat stops with it")

    def test_a_command_says_whose_it_is_before_it_is_sent(self):
        sub = self.srv.getStringTopic(C.CMD_LAPTOP).subscribe("")
        num = self.srv.getIntegerTopic(C.CMD_SEQ).subscribe(0)
        seq = self.links[0]._send("spin")
        self.assertTrue(self.until(lambda: num.get() == seq))
        self.assertEqual(sub.get(), f"{self.links[0].laptop}:{seq}")
        # The robot takes only letters and digits as an id.
        java = open(os.path.join(HERE, "..", "..", "..", "common", "slothtune", "java", "frc", "lib", "slothtune",
                                 "OwnerLaptop.java"), encoding="utf-8").read()
        self.assertRegex(self.links[0].laptop, "^" + re.search(r'matches\("([^"]+)"\)', java).group(1) + "$")

    def test_the_page_is_told_who_is_there(self):
        self.assertEqual(self.links[0].laptops(), [], "an older library on the robot says nothing")
        pub = self.srv.getStringArrayTopic(C.STATUS_LAPTOPS).publish()
        self.addCleanup(pub.close)
        pub.set(["slothtune-gui@1 10.17.45.201", "slothtune-cli@1 10.17.45.202"])
        self.assertTrue(self.until(lambda: len(self.links[0].laptops()) == 2))
        self.assertEqual(self.links[0].laptops(), ["10.17.45.201", "10.17.45.202"])

    def test_a_second_laptop_keeps_where_the_first_one_said(self):
        # Decision 594: connecting said UNSET, which stopped the test the first laptop was running.
        a, b = self.links
        active = self.srv.getStringTopic(C.ENV_ACTIVE).publish()
        self.addCleanup(active.close)
        asked = self.srv.getStringTopic(C.ENV_MODE).subscribe("nothing")
        active.set("FIELD")
        a.start_heartbeat()
        self.assertTrue(self.until(lambda: b.environment()["active"] == "FIELD" and b.another_is_here()))
        s = server.Session()
        s.where_on_connect(b)
        self.assertEqual((s.where_said, s.where_kept["why"], s.where_asked["n"]), ("FIELD", "another", 0))
        b.flush()
        time.sleep(0.3)
        self.assertEqual(asked.get(), "nothing")
        # The first laptop gone, or only its page closed: the robot may have been moved, so ask.
        a.stop_heartbeat()
        time.sleep(0.3)
        s.where_on_connect(b)
        self.assertEqual((s.where_said, s.where_asked["n"]), ("UNSET", 1))
        self.assertTrue(self.until(lambda: asked.get() == "UNSET"))


if __name__ == "__main__":
    unittest.main()
