"""Decision 531: a connection that ended never breaks the next one."""
import socket
import time
import unittest

from slothtune import contract as C
from slothtune import link as L


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipIf(L.ntcore is None, "pyntcore not installed")
class ClosedLink(unittest.TestCase):
    def setUp(self):
        self.port, port = L.NT_PORT, free_port()
        self.srv = L.ntcore.NetworkTableInstance.create()
        self.srv.startServer("", "127.0.0.1", 0, port)
        self.boot = self.srv.getIntegerTopic(C.BOOT_ID).publish()
        self.boot.set(77)
        L.NT_PORT = port

    def tearDown(self):
        L.NT_PORT = self.port
        self.boot.close()
        self.srv.stopServer()
        L.ntcore.NetworkTableInstance.destroy(self.srv)

    def reads(self, lk, want):
        end = time.time() + 5
        while lk.get("int", C.BOOT_ID) != want and time.time() < end:
            time.sleep(0.02)
        return lk.get("int", C.BOOT_ID)

    def test_the_next_connection_keeps_reading_when_the_old_one_is_freed(self):
        old = L.RobotLink(["127.0.0.1"])
        self.assertTrue(old.wait_connected(8))
        old.close()
        new = L.RobotLink(["127.0.0.1"])
        self.addCleanup(new.close)
        self.assertTrue(new.wait_connected(8))
        del old      # Python frees it only now, as when a request still held it
        self.assertEqual(new.get("int", C.BOOT_ID), 77)
        self.boot.set(78)
        self.srv.flush()
        self.assertEqual(self.reads(new, 78), 78)

    def test_a_closed_connection_reads_nothing_and_writes_nothing(self):
        old = L.RobotLink(["127.0.0.1"])
        self.assertTrue(old.wait_connected(8))
        old.close()
        old.close()
        new = L.RobotLink(["127.0.0.1"])
        self.addCleanup(new.close)
        self.assertTrue(new.wait_connected(8))
        self.assertFalse(old.is_connected())
        self.assertEqual(old.get("int", C.BOOT_ID), 0)
        old.put("int", C.CMD_SEQ, 5)
        old.flush()
        new.flush()
        time.sleep(0.4)
        self.assertFalse(self.srv.getTopic(C.CMD_SEQ).exists())

    def test_a_read_only_connection_ends_the_same_way(self):
        from slothtune import standardnt
        ro = standardnt.StandardLink(["127.0.0.1"])
        ro.close()
        ro.close()
        self.assertFalse(ro.is_connected())


if __name__ == "__main__":
    unittest.main()
