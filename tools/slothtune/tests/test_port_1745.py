"""Sloth Tune moved from port 5806 to 1745 (12-08): the new default, and the old port's two jobs
(send a bookmark on, hand the browser's saved choices to the new page)."""
import os
import socket
import unittest
import urllib.error
import urllib.request

from slothtune import cli, server

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class OldPortTest(unittest.TestCase):
    def setUp(self):
        self.saved = server.OLD_PORT
        server.OLD_PORT = free_port()
        self.old = server.legacy_port(1745)
        self.assertIsNotNone(self.old)
        self.base = f"http://127.0.0.1:{server.OLD_PORT}"

    def tearDown(self):
        self.old.shutdown()
        self.old.server_close()
        server.OLD_PORT = self.saved

    def test_a_bookmark_goes_to_the_new_address(self):
        opener = urllib.request.build_opener(NoRedirect)
        with self.assertRaises(urllib.error.HTTPError) as e:
            opener.open(self.base + "/")
        self.assertEqual(e.exception.code, 302)
        self.assertEqual(e.exception.headers["Location"], "http://127.0.0.1:1745/")

    def test_carry_hands_saved_choices_only_to_the_new_page(self):
        page = urllib.request.urlopen(self.base + "/carry").read().decode()
        self.assertIn("indexOf('slothtune.')===0", page)
        self.assertIn("'http://127.0.0.1:1745')", page)

    def test_no_api_on_the_old_port(self):
        req = urllib.request.Request(self.base + "/api/test/start", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        self.assertEqual(e.exception.code, 410)

    def test_busy_or_same_port_is_quietly_nothing(self):
        self.assertIsNone(server.legacy_port(server.OLD_PORT))
        self.assertIsNone(server.legacy_port(1745))   # the old port is already taken by setUp's


class DefaultTest(unittest.TestCase):
    def test_gui_defaults_to_1745(self):
        self.assertEqual(cli.build_parser().parse_args(["gui"]).port, 1745)
        with open(os.path.join(os.path.dirname(cli.__file__), "cli.py"), encoding="utf-8") as f:
            self.assertNotIn("5806", f.read())

    def test_carry_runs_before_the_tabs_read_their_choices(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertLess(html.index('src="loadcheck.js"'), html.index('src="carry.js"'))
        self.assertLess(html.index('src="carry.js"'), html.index('src="app.js"'))


if __name__ == "__main__":
    unittest.main()
