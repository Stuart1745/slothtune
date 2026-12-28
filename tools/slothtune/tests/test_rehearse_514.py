"""Decision 514: the simulator rehearsal (tools/dev/rehearse.py) leaves no test out without saying so."""
import re
import unittest
from pathlib import Path

from slothtune import contract as C

SRC = (Path(__file__).resolve().parents[2] / "dev" / "rehearse.py").read_text(encoding="utf-8")


class Rehearse(unittest.TestCase):
    def test_every_test_is_in_it_or_named_as_left_out(self):
        from slothtune import levels
        left = set(re.search(r"NOT_HERE = \(([^)]*)\)", SRC).group(1).replace('"', "").replace(" ", "").split(","))
        ran = set(re.findall(r'"([a-z_]+)"', SRC)) | set(levels.LEVELED) | set(levels.RAMPS)
        self.assertEqual(set(C.TESTS) - ran - left, set())
        self.assertLessEqual(left, set(C.TESTS))

    def test_the_tunes_never_save_among_the_apps_runs(self):
        # Decision 522: the throwaway folder is set before slothtune is imported, and checked before a tune starts.
        main = SRC[SRC.index("def main("):]
        self.assertLess(main.index('os.environ["SLOTHTUNE_DATA"] = tempfile.mkdtemp'), main.index("(tunes if a.tunes else tests)"))
        self.assertNotRegex(SRC, r"(?m)^(?:from|import) slothtune")
        body = SRC[SRC.index("def tunes("):SRC.index("def main(")]
        self.assertLess(body.index("not in runs.RUNS"), body.index("start(body)"))

    def test_a_mechanism_is_homed_after_everything_else(self):
        # Decision 532: nobody holds it at its end in a simulator, so homing it leaves its limits wrong.
        plan = SRC[SRC.index("def plan("):SRC.index("def simulator(")]
        self.assertLess(plan.index('"system_id"'), plan.index('"system_home"'))


if __name__ == "__main__":
    unittest.main()
