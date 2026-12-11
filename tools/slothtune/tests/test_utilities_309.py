"""Decision 309: the Utilities tab - team numbers, the robot controller, the radio, the WPILib tools."""

import json
import os
import shutil
import tempfile
import unittest

from slothtune import utilities as UT


class TeamNumbers(unittest.TestCase):
    def test_the_team_number_is_the_address(self):
        self.assertEqual(UT.address(1745, 2), "10.17.45.2")
        self.assertEqual(UT.address(254, 1), "10.2.54.1")
        self.assertEqual(UT.address(12345, 2), "10.123.45.2")
        self.assertEqual(UT.address(9990, 1), "10.99.90.1")

    def test_a_roborio_name_holds_its_team(self):
        self.assertEqual(UT.team_of_host("roboRIO-1745-FRC"), 1745)
        self.assertEqual(UT.team_of_host("roborio-9990-frc.local"), 9990)
        self.assertIsNone(UT.team_of_host("roboRIO-FRC"))
        self.assertIsNone(UT.team_of_host(""))

    def test_every_place_agrees(self):
        t = UT.team_numbers(project_team=1745, ds=1745, network=1745, controller=1745, radio=1745)
        self.assertTrue(t["match"])
        self.assertEqual(t["team"], 1745)
        self.assertEqual(t["differ"], [])

    def test_the_one_that_differs_is_named(self):
        # The Driver Station laptop Stuart tested on (12-10): set to 9990, on Peashooter (1745).
        t = UT.team_numbers(project_team=1745, ds=9990, network=1745, controller=1745, radio=1745)
        self.assertFalse(t["match"])
        self.assertEqual(t["differ"], ["Driver Station"])
        ds = next(r for r in t["rows"] if r["id"] == "ds")
        self.assertIn("Setup tab", ds["how"])
        code = next(r for r in t["rows"] if r["id"] == "code")
        self.assertIn("WPILib: Set Team Number", code["how"])

    def test_places_not_read_dont_count_against(self):
        t = UT.team_numbers(project_team=1745, ds=1745)
        self.assertTrue(t["match"])
        self.assertIsNone(next(r for r in t["rows"] if r["id"] == "radio")["ok"])

    def test_team_numbers_are_checked(self):
        self.assertEqual(UT.valid_team("1745"), 1745)
        for bad in ("", "0", "-3", "abc", "25600", None):
            self.assertIsNone(UT.valid_team(bad), bad)


class FakeSsh:
    ran = []

    def __init__(self, host):
        self.host = host

    def run(self, cmd, timeout=20.0):
        FakeSsh.ran.append(cmd)
        if "--get section=systemsettings" in cmd:
            return 0, "roboRIO-9990-FRC"
        if cmd.startswith("start-stop-daemon"):
            return 0, ""
        if "fw_printenv" in cmd:
            return 0, "0322ABCD"
        if "IMAGEVERSION" in cmd:
            return 0, "FRC_roboRIO_2026_v2.0"
        return 0, ""

    def close(self):
        pass


class Controller(unittest.TestCase):
    def setUp(self):
        FakeSsh.ran = []

    def test_the_commands_are_wpilibs_word_for_word(self):
        # allwpilib v2026.1.1, roborioteamnumbersetter/src/main/native/cpp/DeploySession.cpp
        self.assertEqual(UT.CMD_SET_TEAM.format(team=1745),
                         "/usr/local/natinst/bin/nirtcfg --file=/etc/natinst/share/ni-rt.ini --set "
                         "section=systemsettings,token=host_name,value=roboRIO-1745-FRC ; sync")
        self.assertEqual(UT.CMD_REBOOT, "sync ; shutdown -r now")
        self.assertIn("/sys/class/leds/nilrt:wifi:primary/brightness", UT.CMD_BLINK)

    def test_status_reads_the_name_and_its_team(self):
        s = UT.controller_status("172.22.11.2", ssh=FakeSsh)
        self.assertEqual((s["name"], s["team"], s["serial"]), ("roboRIO-9990-FRC", 9990, "0322ABCD"))
        self.assertTrue(s["web_server"])
        self.assertEqual(s["image"], "FRC_roboRIO_2026_v2.0")

    def test_setting_the_team_writes_the_name_and_says_reboot(self):
        r = UT.controller_action("172.22.11.2", "team", "1745", ssh=FakeSsh)
        self.assertTrue(r["ok"])
        self.assertIn("value=roboRIO-1745-FRC", FakeSsh.ran[0])
        self.assertIn("Reboot", r["message"])
        self.assertIn("10.17.45.2", r["message"])

    def test_a_bad_team_is_refused_before_signing_in(self):
        r = UT.controller_action("172.22.11.2", "team", "12a", ssh=FakeSsh)
        self.assertFalse(r["ok"])
        self.assertEqual(FakeSsh.ran, [])

    def test_unknown_actions_are_refused(self):
        self.assertFalse(UT.controller_action("172.22.11.2", "rm", ssh=FakeSsh)["ok"])
        self.assertEqual(FakeSsh.ran, [])

    def test_usb_is_looked_at_first(self):
        hosts = UT.controller_hosts([1745])
        self.assertEqual(hosts[0], "172.22.11.2")
        self.assertIn("roboRIO-1745-FRC.local", hosts)
        self.assertIn("10.17.45.2", hosts)
        self.assertEqual(UT.find_controller([1745], probe=lambda h, p, t: h == "10.17.45.2"), "10.17.45.2")
        self.assertIsNone(UT.find_controller([1745], probe=lambda h, p, t: False))


class FakeHttp:
    def __init__(self, code=200, text="{}"):
        self.code, self.text, self.calls = code, text, []

    def __call__(self, method, url, body=None, headers=None, timeout=4.0):
        self.calls.append((method, url, body, headers or {}))
        return self.code, self.text


STATUS = json.dumps({"mode": "TEAM_ROBOT_RADIO", "channel": 0, "teamNumber": 1745, "ssidSuffix": "",
                     "status": "ACTIVE", "version": "2.0.1"})


class Radio(unittest.TestCase):
    def test_status_is_read_from_its_own_page(self):
        h = FakeHttp(200, STATUS)
        s = UT.radio_status("192.168.69.1", http=h)
        self.assertTrue(s["ok"])
        self.assertEqual((s["team"], s["version"], s["mode"]), (1745, "2.0.1", "TEAM_ROBOT_RADIO"))
        self.assertEqual(h.calls[0][:2], ("GET", "http://192.168.69.1/status"))
        self.assertNotIn("Authorization", h.calls[0][3])

    def test_a_password_protected_radio_asks_for_it(self):
        s = UT.radio_status("192.168.69.1", http=FakeHttp(401, "not authorized"))
        self.assertTrue(s.get("locked"))
        h = FakeHttp(200, STATUS)
        UT.radio_status("192.168.69.1", password="pw", http=h)
        self.assertEqual(h.calls[0][3]["Authorization"], "Bearer pw")

    def test_its_ds_port_address_is_tried_first(self):
        self.assertEqual(UT.radio_hosts([1745])[:3], ["192.168.69.1", "radio.local", "10.17.45.1"])

    def test_the_radios_own_rules(self):
        ok = ("1745", "TEAM_ROBOT_RADIO", "", "abcd1234", "abcd1234")
        self.assertIsNone(UT.check_radio_config(*ok))
        self.assertIsNotNone(UT.check_radio_config("25500", *ok[1:]), "the radio stops at 25499")
        self.assertIsNotNone(UT.check_radio_config("1745", "ROBOT", "", "abcd1234", "abcd1234"))
        self.assertIsNotNone(UT.check_radio_config("1745", "TEAM_ROBOT_RADIO", "b-2", "abcd1234", "abcd1234"))
        self.assertIsNotNone(UT.check_radio_config("1745", "TEAM_ROBOT_RADIO", "toolongname", "abcd1234", "abcd1234"))
        self.assertIsNotNone(UT.check_radio_config("1745", "TEAM_ROBOT_RADIO", "", "short", "abcd1234"))
        self.assertIsNotNone(UT.check_radio_config("1745", "TEAM_ROBOT_RADIO", "", "abcd1234", "has-dash1"))

    def test_programming_sends_its_exact_keys(self):
        h = FakeHttp(202, "New configuration received")
        r = UT.radio_configure("192.168.69.1", "1745", "TEAM_ROBOT_RADIO", "b2", "Secret6Key", "Secret24Key", http=h)
        self.assertTrue(r["ok"])
        method, url, body, headers = h.calls[0]
        self.assertEqual((method, url), ("POST", "http://192.168.69.1/configuration"))
        self.assertEqual(json.loads(body), {"mode": "TEAM_ROBOT_RADIO", "channel": 0, "teamNumber": 1745,
                                            "ssidSuffix": "b2", "wpaKey6": "Secret6Key", "wpaKey24": "Secret24Key"})
        self.assertIn("1745-b2", r["message"])
        self.assertIn("FRC-1745-b2", r["message"])
        self.assertNotIn("Secret", r["message"], "the keys are never said back")

    def test_a_refusal_is_said(self):
        r = UT.radio_configure("192.168.69.1", "1745", "TEAM_ROBOT_RADIO", "", "abcd1234", "abcd1234",
                               http=FakeHttp(400, "HTTP request error 400: invalid team number"))
        self.assertFalse(r["ok"])
        self.assertIn("invalid team number", r["error"])

    def test_firmware_goes_with_its_checksum(self):
        h = FakeHttp(202, "New firmware received")
        data = b"firmware bytes"
        r = UT.radio_firmware("192.168.69.1", "radio-2.0.1.tar", data, http=h)
        self.assertTrue(r["ok"])
        self.assertIn("NOT unplug", r["message"])
        method, url, body, headers = h.calls[0]
        self.assertEqual((method, url), ("POST", "http://192.168.69.1/firmware"))
        self.assertTrue(headers["Content-Type"].startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="checksum"\r\n\r\n' + UT.sha256(data).encode(), body)
        self.assertIn(b'name="file"; filename="radio-2.0.1.tar"', body)
        self.assertIn(data, body)

    def test_a_typed_checksum_is_used_and_a_bad_one_refused(self):
        h = FakeHttp(202, "")
        UT.radio_firmware("192.168.69.1", "f", b"x", checksum="A" * 64, http=h)
        self.assertIn(b"a" * 64, h.calls[0][2], "lowercased, as the radio wants")
        self.assertFalse(UT.radio_firmware("192.168.69.1", "f", b"x", checksum="xyz", http=FakeHttp())["ok"])
        self.assertFalse(UT.radio_firmware("192.168.69.1", "f", b"", http=FakeHttp())["ok"])

    def test_ssids(self):
        self.assertEqual(UT.ssids(1745), ("1745", "FRC-1745"))
        self.assertEqual(UT.ssids(1745, "b2"), ("1745-b2", "FRC-1745-b2"))


class Tools(unittest.TestCase):
    def setUp(self):
        self.pub = tempfile.mkdtemp()
        tools = os.path.join(self.pub, "wpilib", "2026", "tools")
        os.makedirs(tools)
        for exe in ("glass.exe", "roborioteamnumbersetter.exe"):
            open(os.path.join(tools, exe), "w").close()

    def tearDown(self):
        shutil.rmtree(self.pub, ignore_errors=True)

    def test_the_installed_tools_are_found(self):
        names = [t["name"] for t in UT.tools("2026", public=self.pub)]
        self.assertIn("Glass", names)
        self.assertIn("roboRIO Team Number Setter", names)
        self.assertNotIn("SysId", names, "not installed here")

    def test_only_a_found_tool_starts(self):
        started = []
        r = UT.launch("Glass", "2026", public=self.pub, start=started.append)
        self.assertTrue(r["ok"])
        self.assertTrue(started[0].endswith("glass.exe"))
        self.assertFalse(UT.launch("C:/Windows/System32/cmd.exe", "2026", public=self.pub, start=started.append)["ok"])
        self.assertEqual(len(started), 1)


class Page(unittest.TestCase):
    def test_the_tab_is_in_the_utility_bar(self):
        from slothtune import stages

        self.assertIn(("Utilities", {"tab": "util"}, "tab.util"), stages.UTILITIES)
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
        with open(os.path.join(web, "index.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertIn('id="tab-util"', page)
        self.assertIn("utilities.js", page)

    def test_wifi_keys_are_never_kept(self):
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
        with open(os.path.join(web, "utilities.js"), encoding="utf-8") as fh:
            js = fh.read()
        for box in ("ut-r-k6", "ut-r-k24", "ut-r-pw"):
            self.assertRegex(js, rf'id="{box}" type="password"', f"{box} is a password box")
        self.assertNotIn("localStorage", js)


if __name__ == "__main__":
    unittest.main()
