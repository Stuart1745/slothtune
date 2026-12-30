"""Decision 712: "I did the fix" shows at once that it was pressed, and a late answer pulls nobody back.

The press puts the fix on the record and reads the robot and its files again (for some checks the networks
too). That takes from a moment to fifteen seconds, and until it came back the page looked as if nothing had
happened. A second press was a second fix on the record; its answer landed after the person's next step and
put the page back on the check they had just left. Found by walking every page: on a slow moment the walk
pressed twice, and a "Problem gone?" page went missing."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")


def cut(start, end):
    return JS[JS.index(start):JS.index(end)]


def node(src, *args):
    out = subprocess.run(["node", "-e", src, *args], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


# The page around didFix: paint() notes whether it drew this problem's buttons waiting; a fix's check ends
# when the test says, the way the test names: answered, nothing came back, or the person left.
PRESS = ("const did = [], how = process.argv[1], root = {}, said = { textContent: '' }, ends = [];\n"
         "let current = { id: 'p' }, redoing = null, waiting = false;\n"
         "const $ = sel => sel === '#ts-said' ? said : sel === '[data-redo][disabled]' ? (waiting ? {} : null) : null;\n"
         "const paint = () => { waiting = !!redoing && redoing.id === current.id;\n"
         "  did.push(waiting ? `paint: ${redoing.id} checking ${redoing.i}` : `paint: ${current.id} live`); };\n"
         "const redoFix = i => new Promise(r => { const id = current.id; did.push(`fix on the record ${id} ${i}`);\n"
         "  ends.push(() => { if (how === 'answered' && current && current.id === id) { redoing = null; paint(); } r(); }); });\n"
         + cut("  async function didFix(i) {", "  // Decision 678: what the network check said")
         + "(async () => {\n"
           "  const a = didFix(1); didFix(1); didFix(0);\n"
           "  did.push('said: ' + said.textContent);\n"
           "  if (how === 'left') current = null;\n"
           "  if (how === 'other') { current = { id: 'q' }; paint(); const b = didFix(1); ends[0](); await a; did.push('first ended'); ends[1](); await b; }\n"
           "  else { ends[0](); await a; }\n"
           "  did.push(redoing ? 'still checking' : 'checking nothing');\n"
           "  if (how === 'answered') { const b = didFix(2); ends[1](); await b; }\n"
           "  console.log(JSON.stringify(did));\n"
           "})();")

# The page around recheck: while the server is asked, the person does what the test names.
AGAIN = ("const did = [], how = process.argv[1], overs = new Set(), tries = {};\n"
         "let current = { id: 'p', checks: [{}, {}, {}] }, stepNow = ['fix', 1], caseNow = null, redoing = { id: 'p', i: 1 };\n"
         "let answers = ['yes', 'no', 'yes'], again = -1, goneAsk = -1;\n"
         "const caseSend = async () => null, deployAsks = () => {}, focusNow = () => {}, paint = () => did.push('paint');\n"
         "const App = { toast: t => did.push('toast: ' + t), api: async () => {\n"
         "  if (how === 'step') stepNow = ['test', 2];\n"
         "  if (how === 'list') current = null;\n"
         "  if (how === 'other') current = { id: 'q', checks: [] };\n"
         "  return how === 'down' ? null : { ev: { id: 'p', checks: [{}, {}, {}] } };\n"
         "} };\n"
         + cut("  async function recheck(i, stamped) {", "  // Decision 676: the two answers of")
         + "recheck(1, true).then(() => console.log(JSON.stringify({ did, again, answers, waits: !!redoing, on: current && current.id })));")

START = ["paint: p checking 1", "fix on the record p 1", "said: Checking again."]


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Press(unittest.TestCase):
    def test_the_buttons_wait_at_once_and_a_second_press_does_nothing(self):
        did = node(PRESS, "answered")
        self.assertEqual(did[:3], START, "drawn waiting before anything is asked; pressed three times, on the record once")
        self.assertEqual(did[3:5], ["paint: p live", "checking nothing"])

    def test_the_next_fix_is_taken_once_the_first_is_answered(self):
        self.assertEqual(node(PRESS, "answered")[5:], ["paint: p checking 2", "fix on the record p 2", "paint: p live"])

    def test_no_answer_came_back_and_the_buttons_are_live_again(self):
        self.assertEqual(node(PRESS, "nothing"), START + ["paint: p live", "checking nothing"])

    def test_a_person_who_left_meanwhile_gets_no_page_drawn_over_theirs(self):
        self.assertEqual(node(PRESS, "left"), START + ["checking nothing"])

    def test_a_check_still_running_for_a_problem_left_behind_holds_up_no_other(self):
        # The network check takes fifteen seconds. Another problem's fix, pressed meanwhile, is taken; and
        # the first one ending does not make the second's buttons live while it is still being checked.
        self.assertEqual(node(PRESS, "other")[3:],
                         ["paint: q live", "paint: q checking 1", "fix on the record q 1", "first ended", "paint: q live", "checking nothing"])


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class LateAnswer(unittest.TestCase):
    def test_the_person_still_on_the_fix_goes_on_to_test_again(self):
        r = node(AGAIN, "stay")
        self.assertEqual((r["did"], r["again"], r["answers"], r["waits"]), (["paint"], 1, ["yes", None, None], False))

    def test_the_person_went_on_to_another_step(self):
        r = node(AGAIN, "step")
        self.assertEqual((r["did"], r["again"], r["answers"]), ([], -1, ["yes", "no", "yes"]), "nothing drawn, nothing asked again")

    def test_the_person_went_back_to_the_list_or_opened_another_problem(self):
        self.assertEqual((node(AGAIN, "list")["did"], node(AGAIN, "list")["on"]), ([], None))
        self.assertEqual((node(AGAIN, "other")["did"], node(AGAIN, "other")["on"]), ([], "q"))

    def test_the_server_did_not_answer(self):
        r = node(AGAIN, "down")
        self.assertEqual((r["did"], r["again"]), (["toast: Couldn't check again."], -1))


class Page(unittest.TestCase):
    def test_the_press_goes_through_it_and_waits_for_the_answer(self):
        self.assertIn('$$("[data-redo]", root).forEach(b => b.onclick = () => didFix(+b.dataset.redo));', JS)
        self.assertIn("    if (!current || (redoing && redoing.id === current.id)) return;", JS)
        self.assertIn("    if (current && current.id === id) await recheck(i, true);\n", JS)

    def test_the_button_says_it_is_checking_and_both_wait(self):
        self.assertIn("    const busy = fixing && !!redoing && redoing.id === c.id && redoing.i === i;\n", JS)
        self.assertIn('busy ? (netAgain ? ["Checking the networks\\u2026", "About 15 seconds."] : ["Checking again\\u2026", "One moment."])', JS)
        self.assertIn('data-redo="${i}" data-tip="trouble.redo" data-quiet${busy ? \' disabled aria-busy="true"\' : ""}>'
                      '<span class="ts-a-t">${redoSays[0]}</span><span class="ts-a-d">${redoSays[1]}</span></button>', JS)
        for other in ('data-over="${i}" data-tip="trouble.over"', 'data-reopen="${i}" data-tip="trouble.unno"'):
            self.assertIn(other + ' data-quiet${busy ? " disabled" : ""}>', JS)

    def test_its_words_can_be_read_while_it_waits(self):
        # A disabled button is faint (.btn:disabled); this one carries the only sign that something is happening.
        self.assertIn('.ts-answer > .btn[aria-busy="true"] { opacity: 1; cursor: progress; }', CSS)

    def test_the_fix_stays_where_it_was_read(self):
        press = cut("  async function didFix(i) {", "  // Decision 678: what the network check said")
        self.assertIn("if (now && top) now.scrollTop = top;", press)
        self.assertIn("q.focus({ preventScroll: true });", press)

    def test_the_tip_says_so(self):
        self.assertIn("Reading them takes a moment, and the button says so while it waits.", TIPS)


if __name__ == "__main__":
    unittest.main()
