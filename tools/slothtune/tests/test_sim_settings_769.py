"""Decision 769: with the simulator connected, "does every SPARK have the files' settings?" is not suggested Yes.

A simulated SPARK keeps every setting it is sent: that all eight have the files' settings there says nothing of
the robot's. Other settings than the files' still show: the simulator then runs other files than the ones open."""

import unittest
from unittest import mock

from slothtune import diagnose as D
from slothtune import server, sparkset
from slothtune.tests import test_spark_settings_555 as S


def ask(motors, hardware):
    live = D.live_checks({"mode": "DISABLED"}, settings=sparkset.compare(S.MODULES, motors, S.WANT), hardware=hardware)
    c = next(c for c in D.evaluate("pod_slow", live=live)["checks"] if c["short"] == D.SPARK_SETTINGS)
    return c.get("auto_answer") or c.get("suggest"), c.get("evidence")


def changed(*names):
    m = S.robot()
    for n in names:
        S.named(m, n)["kP"] = 0.02
    return m


class TheSimulator(unittest.TestCase):
    def test_fine_is_said_of_a_robot_only(self):
        self.assertEqual(ask(S.robot(), True)[0], "yes")
        self.assertEqual(ask(S.robot(), False), (None, None))

    def test_what_is_wrong_is_said_of_both(self):
        for hardware in (True, False):
            said, why = ask(changed("backleft steer"), hardware)
            self.assertEqual(said, "no")
            self.assertIn("backleft steer", why[0])
            self.assertEqual(ask(changed(*[f"{n} steer" for n in S.MODULES]), hardware)[0], "no")

    def test_the_server_says_which_it_is(self):
        class Link:
            is_connected = staticmethod(lambda: True)
            live = staticmethod(lambda: {"mode": "DISABLED", "motors": []})
            robot_info = staticmethod(lambda: {"modules": list(S.MODULES)})
        fine = sparkset.compare(S.MODULES, S.robot(), S.WANT)
        for target, says in (("robot", True), ("sim", False)):
            with mock.patch.object(server.S, "link", Link()), mock.patch.object(server.S, "target", target), \
                    mock.patch.object(server, "_spark_settings", lambda motors: fine):
                self.assertEqual("live-spark-settings" in {x["id"] for x in server._live_evidence()}, says, target)


if __name__ == "__main__":
    unittest.main()
