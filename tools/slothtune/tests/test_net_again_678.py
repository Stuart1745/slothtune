"""Decision 678: "I did the fix" runs the network check again when the network check found the cause.

The walk is: fix it, test it again. For a cause the tool finds, the files, the live numbers, a new run and the
last deploy are all read again after the fix. The network check's answer was kept from its last run, so the
tool read the answer from before the fix and said the cause was still there."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose as D

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8")
PING = "Robot answers at 10.TE.AM.2"


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


class EvaluateTest(unittest.TestCase):
    def test_only_a_new_network_check_changes_what_it_found(self):
        """Why the page must run it again: evaluate() is handed the last run, whatever was fixed since."""
        before = {"checks": [{"id": "robot-ping", "level": "fail", "title": "No answer from the robot"}]}
        after = {"checks": [{"id": "robot-ping", "level": "ok", "title": "The robot answers"}]}
        was = {k["short"]: k for k in D.evaluate("no_comms", net=before)["checks"]}[PING]
        now = {k["short"]: k for k in D.evaluate("no_comms", net=after)["checks"]}[PING]
        self.assertEqual((was["auto_answer"], was["net"]), ("no", "said"))
        self.assertEqual((now.get("auto_answer"), now.get("suggest"), now["net"]), (None, "yes", "said"))


REDO = ("const did = [];\nlet current = { id: 'p', checks: JSON.parse(process.argv[1]) };\n"
        "const App = { checkNetworks: async () => { did.push('network check'); if (process.argv[2] === 'left') current = { id: 'other', checks: [] }; } };\n"
        "const recheck = i => did.push('check again ' + i);\n"
        "const caseSend = async () => null;\n"     # decision 687: the fix goes on the record first (its own test)
        + cut("  async function redoFix(i) {", '  // "I fixed it, check again": ask the robot and the files again')
        + "redoFix(1).then(() => console.log(JSON.stringify(did)));")


def redo(checks, how=""):
    out = subprocess.run(["node", "-e", REDO, json.dumps(checks), how], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class PageTest(unittest.TestCase):
    def test_a_cause_the_network_check_spoke_on_has_it_run_again_first(self):
        self.assertEqual(redo([{}, {"net": "said", "auto_answer": "no"}]), ["network check", "check again 1"])
        self.assertEqual(redo([{}, {"net": "said", "suggest": "no", "suggest_by": "net"}]), ["network check", "check again 1"],
                         "a warning a person agreed with is as old as the run that gave it")

    def test_any_other_cause_is_checked_again_as_before(self):
        for k in ({}, {"net": "quiet"}, {"net": "unrun"}, {"auto_answer": "no"}):
            self.assertEqual(redo([{"net": "said"}, k]), ["check again 1"], k)

    def test_a_person_who_left_the_problem_meanwhile_is_not_pulled_back(self):
        self.assertEqual(redo([{}, {"net": "said"}], "left"), ["network check"])


class WiringTest(unittest.TestCase):
    def test_the_button_does_it_and_says_so(self):
        # Decision 712: the button's press goes through didFix, which makes the buttons wait and then does this.
        self.assertIn('$$("[data-redo]", root).forEach(b => b.onclick = () => didFix(+b.dataset.redo));', JS)
        self.assertIn("    try { await redoFix(i); } finally {\n", JS.replace("\r\n", "\n"))
        self.assertIn('["I did the fix", netAgain ? "The network check runs again." : found ? "The tool checks it again." : "Test it again."]', JS)
        self.assertIn('    const netAgain = k.net === "said";\n', JS.replace("\r\n", "\n"))

    def test_a_file_fix_made_from_the_page_does_not_wait_for_it(self):
        paint = JS[JS.index("  function paint() {"):]
        self.assertEqual(paint.count(', "Fix: " + f.title)) recheck(i);'), 1)
        self.assertEqual(paint.count("}, title)) recheck(i);"), 1)


if __name__ == "__main__":
    unittest.main()
