"""Decision 487: the library not answering is not the library not being there.

A robot's NetworkTables answer as soon as its program starts. Sloth Tune's library starts when the robot
code makes it: 10 to 17 s later on the real robots, and never in code that is stuck starting. Connecting
in between gave a read-only link that said "this robot code doesn't have Sloth Tune's library in it ...
deploy the robot with it", and went on saying it after the code had started.

In one real session the robot code spent 260 s setting up controllers that didn't answer, the Driver
Station showed No Robot Code, and this tool connected twice and said both times to deploy.

Now a read-only link says the library isn't running and the three reasons that can be, and it says when
the library has started.
"""

import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from slothtune import contract as C
from slothtune import link as L
from slothtune import monitor, standardnt
from slothtune.tests import test_standardnt as T

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class WhatItSays(T.Base):
    def started(self):
        self.pub("int", C.PROTOCOL, C.PROTOCOL_VERSION)
        self.assertTrue(self.settle(self.link.library_there))

    def test_no_library_running_is_three_things(self):
        self.assertFalse(self.link.library_there())
        said = standardnt.why(self.link)
        self.assertEqual(said, standardnt.READ_ONLY)
        self.assertTrue(said.startswith("Read-only: Sloth Tune's library isn't running in this robot's code"))
        for part in ("still starting", "stuck starting (the Driver Station shows No Robot Code)", "deployed without it",
                     "this says when the library is there"):
            self.assertIn(part, said)
        self.assertNotIn("doesn't have", said, "it may well have it")

    def test_it_says_when_the_library_has_started(self):
        self.started()
        said = standardnt.why(self.link)
        self.assertEqual(said, standardnt.READ_ONLY_NOW)
        self.assertIn("has started in the robot's code since this connected", said)
        self.assertIn("Disconnect and connect again", said)

    def test_the_librarys_other_topics_are_still_never_read(self):
        self.pub("double[]", C.LIVE_STEER_DEG, [99.0] * 4)
        self.started()
        self.assertEqual(self.link.get("int", C.PROTOCOL), 0)
        self.assertEqual(self.link.get("double[]", C.LIVE_STEER_DEG), [])
        self.assertFalse(self.link.has_harness(), "the link stays what it was until the person connects again")

    def test_a_link_asked_to_be_read_only_says_that(self):
        self.link.asked = True
        self.assertEqual(standardnt.why(self.link), standardnt.READ_ONLY_ASKED)
        self.started()
        self.assertEqual(standardnt.why(self.link), standardnt.READ_ONLY_ASKED, "the library was there all along")

    def test_a_full_link_says_nothing(self):
        self.assertEqual(standardnt.why(None), "")
        self.assertEqual(standardnt.why(mock.Mock(readonly=False)), "")


class ThePage(T.Base):
    """What the server tells the page, with the same robot the read-only link's own tests use."""

    def setUp(self):
        super().setUp()
        from slothtune import server
        from slothtune.preview.make import _Client
        self.S = server.S
        self.keep = (self.S.link, self.S.monitor, self.S.target)
        self.pub("double", T.YAGSL + "modules/frontleft/Adjusted Absolute Encoder", 5.0)
        self.pub("double", T.YAGSL + "modules/frontleft/Raw Drive Velocity", 0.0)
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

    def test_the_state_says_which(self):
        st = self.c.get("/api/state")
        self.assertEqual((st["readonly"], st["library_now"], st["readonly_why"]), (True, False, standardnt.READ_ONLY))
        self.pub("int", C.PROTOCOL, C.PROTOCOL_VERSION)
        self.assertTrue(self.settle(self.link.library_there))
        st = self.c.get("/api/state")
        self.assertEqual((st["readonly"], st["library_now"], st["readonly_why"]), (True, True, standardnt.READ_ONLY_NOW))

    def test_a_refused_write_says_the_same(self):
        path = "/api/deadman"
        self.assertIn(path, standardnt.ROBOT_WRITES)
        self.assertEqual(self.c.post(path, {"held": True})["error"], standardnt.READ_ONLY)
        self.pub("int", C.PROTOCOL, C.PROTOCOL_VERSION)
        self.assertTrue(self.settle(self.link.library_there))
        r = self.c.post(path, {"held": True})
        self.assertEqual((r["ok"], r["code"], r["error"]), (False, "READ_ONLY", standardnt.READ_ONLY_NOW))
        ok, said = self.S.start_test("drive_ff", None, {})
        self.assertEqual((ok, said), (False, standardnt.READ_ONLY_NOW))


class Connecting(unittest.TestCase):
    """Which read-only link was asked for and which was not."""

    def connect(self, harness, **how):
        from slothtune import server

        class Robot:
            hosts, inst = ["127.0.0.1"], None

            def __init__(self, hosts, client_name=""):
                pass

            def wait_connected(self, timeout):
                return True

            def has_harness(self):
                return harness

            def close(self):
                pass

        S = server.S
        keep = (S.link, S.target, S.connect_error)
        made = mock.Mock(readonly=True, asked=None)
        try:
            S.link = None
            with mock.patch.object(L, "RobotLink", Robot), mock.patch.object(server, "read_only_link", lambda lk, project: made):
                self.assertTrue(S.connect("host", "127.0.0.1", **how))
            return S.link
        finally:
            S.link, S.target, S.connect_error = keep

    @unittest.skipIf(L.ntcore is None, "pyntcore not installed")
    def test_no_library_yet_is_not_asked(self):
        self.assertIs(self.connect(False).asked, False)

    @unittest.skipIf(L.ntcore is None, "pyntcore not installed")
    def test_asked_is_asked_with_or_without_the_library(self):
        self.assertIs(self.connect(True, readonly=True).asked, True)
        self.assertIs(self.connect(False, readonly=True).asked, True)
        with mock.patch.dict(os.environ, {"SLOTHTUNE_READONLY": "1"}):
            self.assertIs(self.connect(True).asked, True)


class TheWords(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(WEB, name), encoding="utf-8") as fh:
            return fh.read()

    def test_the_page_says_why_as_it_connects_and_when_the_library_starts(self):
        app = self.read("app.js")
        self.assertIn("if (r.readonly && r.message) App.toast(r.message, 14000);", app)
        self.assertIn("if (libraryNow && !App.libraryNowSaid) App.toast(st.readonly_why, 14000);", app)

    def test_nothing_on_the_page_says_the_code_has_no_library(self):
        for name in ("app.js", "match.js", "tips.js"):
            text = self.read(name)
            self.assertNotIn("has no Sloth Tune library", text, name)
            self.assertNotIn("doesn't have Sloth Tune's library", text, name)


if __name__ == "__main__":
    unittest.main()
