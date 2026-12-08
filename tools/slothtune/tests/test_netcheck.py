"""The network check: the script's JSON, read the same way however PowerShell writes it."""

import json
import subprocess
import unittest

from slothtune import netcheck as N


def runner(payload, code=0, stderr=""):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, code, stdout=payload if isinstance(payload, str) else json.dumps(payload),
                                           stderr=stderr)
    run.calls = calls
    return run


class NetcheckTest(unittest.TestCase):
    def test_the_scripts_findings_come_through(self):
        r = runner({"ok": True, "team": 1745, "robot_adapter": "Wi-Fi 2", "internet_adapter": "Wi-Fi",
                    "vpn": "UID-VPN-71", "checks": [{"id": "claude", "level": "ok", "title": "Claude reachable", "why": "x"}]})
        out = N.run(1745, runner=r)
        self.assertTrue(out["ok"])
        self.assertEqual(out["checks"][0]["id"], "claude")
        self.assertIsNone(out["fix"])
        self.assertEqual(r.calls[0][-3:], ["-Team", "1745", "-Json"])

    def test_one_check_written_as_an_object_is_still_a_list(self):
        out = N.run(9990, runner=runner({"ok": False, "checks": {"id": "internet", "level": "fail", "title": "t", "why": "w"}}))
        self.assertEqual([c["id"] for c in out["checks"]], ["internet"])

    def test_a_robot_adapter_that_could_take_the_internet_gets_the_admin_command(self):
        out = N.run(9990, "Wi-Fi 2", runner=runner({"ok": False, "checks": [
            {"id": "robot-metric", "level": "fail", "title": "The internet can go to the robot's radio", "why": "w"}]}))
        self.assertIn("-Team 9990 -Fix", out["fix"])

    def test_no_json_is_an_error_not_a_crash(self):
        out = N.run(1745, runner=runner("Set-NetIPInterface : Access denied", stderr="boom"))
        self.assertFalse(out["ok"])
        self.assertIn("printed no result", out["error"])

    def test_the_command_line_has_it(self):
        from slothtune import cli
        a = cli.build_parser().parse_args(["netcheck", "--team", "9990", "--adapter", "Wi-Fi 2"])
        self.assertEqual((a.team, a.adapter), (9990, "Wi-Fi 2"))

    def test_the_script_stays_ascii_for_windows_powershell(self):
        # Windows PowerShell 5.1 reads a UTF-8 file without a byte-order mark as the local code page:
        # one em dash and the script no longer parses (the version before this one didn't).
        with open(N.SCRIPT, "rb") as fh:
            data = fh.read()
        bad = [i for i, b in enumerate(data) if b > 127]
        self.assertEqual(bad[:5], [], "non-ASCII bytes in robot_preflight.ps1")


class CameraCheckTest(unittest.TestCase):
    """The design's cameras answering on port 5800 (netcheck.camera_checks)."""

    def design(self, *cams):
        return {"network": {"cameras": list(cams)}}

    def test_no_camera_no_check(self):
        called = []
        self.assertEqual(N.camera_checks(1745, {"motors": []}, connect=called.append), [])
        self.assertEqual(called, [], "nothing tried, so nothing waited for")

    def test_the_usual_address_then_photonvision_local(self):
        tried = []

        def connect(host):
            tried.append(host)
            if host == "10.17.45.11":
                raise OSError("timed out")
            return {"version": "v2026.3.4", "hardware": "Luma P2"}
        c = N.camera_checks(1745, self.design({"name": "front"}), photonlib="v2026.3.4", connect=connect)
        self.assertEqual(tried, ["10.17.45.11", "photonvision.local"])
        self.assertEqual((c[0]["level"], c[0]["group"]), ("ok", "Radio and robot"))
        self.assertIn("photonvision.local:5800: PhotonVision v2026.3.4 on a Luma P2", c[0]["title"])

    def test_a_mismatch_and_a_silent_camera(self):
        def connect(host):
            if host == "10.17.45.12":
                raise ConnectionError("refused")
            return {"version": "v2026.3.3", "hardware": "Luma P2"}
        c = N.camera_checks(1745, self.design({"name": "front", "address": "10.17.45.11"}, {"name": "back", "address": "10.17.45.12"},
                                              {"name": "side"}), photonlib="v2026.3.4", connect=connect)
        self.assertEqual([x["level"] for x in c], ["fail", "warn", "warn"])
        self.assertIn("PhotonLib is v2026.3.4", c[0]["title"])
        self.assertIn("no PhotonVision at 10.17.45.12:5800", c[1]["title"])
        self.assertIn("no address", c[2]["title"])
        c = N.camera_checks(1745, self.design({"name": "front", "address": "10.17.45.11"}), photonlib="v2026.3.4",
                            compare=False, connect=connect)
        self.assertEqual(c[0]["level"], "ok", "the robot's own version check already says it")

    def test_against_a_stand_in_photonvision(self):
        from slothtune import photonfake
        fake = photonfake.FakePhoton(hardware="Luma P2")
        self.addCleanup(fake.close)
        from slothtune import photon

        def connect(host):
            p = photon.Photon("127.0.0.1", fake.port, timeout=2.0).connect()
            try:
                return p.hardware()
            finally:
                p.close()
        c = N.camera_checks(1745, self.design({"name": "front", "address": "127.0.0.1"}), photonlib="v2026.3.4", connect=connect)
        self.assertEqual(c[0]["level"], "ok", c)
