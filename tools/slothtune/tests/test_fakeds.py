"""Decision 171: the fake Driver Station's packets and its drive-direction verdicts."""
import io
import json
import struct
import unittest
from contextlib import redirect_stdout
from unittest import mock

from slothtune import cli, fakeds
from slothtune.robotrepo import needs_robots


class PacketTest(unittest.TestCase):
    def test_the_header_says_enabled_teleop_and_the_station(self):
        p = fakeds.packet(0x1234, True, "red2")
        self.assertEqual(p[:6], bytes([0x12, 0x34, 0x01, 0x04, 0x00, 1]))
        self.assertEqual(fakeds.packet(1, False, "blue3", mode="auto")[3], 0x02)
        self.assertEqual(fakeds.packet(1, True, "blue", mode="test")[3], 0x05)

    def test_the_sticks_go_in_the_joystick_tag(self):
        p = fakeds.packet(1, True, "blue", {"ly": -1.0, "rx": 1.0, "lx": 0.5})
        tag = p[6:]
        self.assertEqual(tag[0], len(tag) - 1, "the tag's length byte")
        self.assertEqual(tag[1:3], bytes([0x0C, 6]), "joystick tag, six axes")
        axes = struct.unpack("6b", tag[3:9])
        self.assertEqual(axes, (64, -128, 0, 0, 127, 0))

    def test_values_past_full_stick_are_clamped(self):
        axes = struct.unpack("6b", fakeds.packet(1, True, "blue", {0: 3.0, 1: -9.0})[9:15])
        self.assertEqual(axes[:2], (127, -128))

    def test_it_only_ever_sends_to_this_laptop(self):
        self.assertEqual(fakeds.HOST, "127.0.0.1")
        sent = []
        with mock.patch("socket.socket") as s:
            s.return_value.sendto.side_effect = lambda data, addr: sent.append(addr)
            ds = fakeds.FakeDS()
            ds.send_for(0.05, enabled=True)
            ds.close()
        self.assertTrue(sent)
        self.assertEqual(set(sent), {("127.0.0.1", 1110)})


class JudgeTest(unittest.TestCase):
    def test_blue_drives_down_plus_x_and_turns_clockwise(self):
        rows = fakeds.judge("blue", (2.0, 0.0), (0.0, -0.6), -170.0)
        self.assertTrue(all(r["ok"] for r in rows), rows)

    def test_red_is_mirrored(self):
        rows = fakeds.judge("red", (-2.0, 0.0), (0.0, 0.6), -170.0)
        self.assertTrue(all(r["ok"] for r in rows), rows)
        bad = {r["check"]: r for r in fakeds.judge("red", (2.0, 0.0), (0.0, -0.6), -170.0)}
        self.assertFalse(bad["forward"]["ok"])
        self.assertIn("TOWARD", bad["forward"]["text"])
        self.assertIn("LEFT", bad["strafe"]["text"])

    def test_a_left_turn_or_no_rate_is_wrong(self):
        turn = {r["check"]: r for r in fakeds.judge("blue", (2, 0), (0, -1), 360.0)}["turn"]
        self.assertFalse(turn["ok"])
        self.assertIn("COUNTER-clockwise", turn["text"])
        self.assertFalse({r["check"]: r for r in fakeds.judge("blue", (2, 0), (0, -1), None)}["turn"]["ok"])

    def test_standing_still_is_not_ok(self):
        self.assertFalse(any(r["ok"] for r in fakeds.judge("blue", (0.0, 0.0), (0.0, 0.0), 0.0)))


class CliTest(unittest.TestCase):
    def run_cli(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["fakeds", "--json", *argv])
        return rc, json.loads(buf.getvalue())

    def test_it_asks_what_to_do(self):
        rc, d = self.run_cli()
        self.assertEqual((rc, d["code"]), (2, "BAD_ARGS"))

    def test_an_unknown_axis_is_refused(self):
        rc, d = self.run_cli("--enable", "--axis", "zz=1")
        self.assertEqual((rc, d["code"]), (2, "BAD_ARGS"))

    def test_red_driving_as_if_on_blue_gets_the_driver_relative_hint(self):
        res = [{"alliance": "blue", "ok": True, "checks": fakeds.judge("blue", (2, 0), (0, -1), -100)},
               {"alliance": "red", "ok": False, "checks": fakeds.judge("red", (2, 0), (0, -1), -100)}]
        with mock.patch.object(fakeds, "check", return_value=res):
            rc, d = self.run_cli("--check")
        self.assertEqual(rc, 1)
        self.assertIn("zeroed the gyro facing away", d["red_hint"])

    @needs_robots
    def test_robot_sim_ds_passes_the_property(self):
        p = cli.resolve_project("Examples")
        argv, _, _ = cli.robot_gradle(p, "sim", headless=True, ds=True)
        self.assertIn("-PsimDS", argv)
        self.assertNotIn("-PsimDS", cli.robot_gradle(p, "deploy", ds=True)[0], "never on a deploy")
        self.assertTrue(cli.sim_ds_ready(p), "our robots' build.gradle reads -PsimDS")


if __name__ == "__main__":
    unittest.main()
