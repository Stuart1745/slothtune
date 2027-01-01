"""Decision 764: what the robot flags while a check is being tested is said on that check's page.

Thirty-three checks say "Answer from: The robot, live" because the robot's own checks can flag what they ask
about: a wheel that turns opposite to its command, a module that drops off the CAN bus, a motor at stall. A
flag lasts as long as the fault does. The evidence was asked when the page opened, and again only when the
Troubleshoot tab was come back to: a wheel that ran backwards while it was driven, or a module that dropped
while its plug was wiggled, was flagged and gone again before the page ever asked. The robot saw the very
thing the check tests for, and the page said nothing.

Every reading of the robot (ten a second) is now looked at. A flag the check reads, raised while its Test
page is the walk's page (the Troubleshoot tab open or not), is kept until the walk leaves that page and is
said on it: "While this check was open, the robot flagged: Module frontleft: wheel is turning opposite to
its command. Press No if you agree, even if it is fine again now." The note is on the page hidden and its
words are written into it, so nothing is redrawn and a note being typed stays.

The page makes room for it. While the note shows, the line that says who can answer is gone (the robot has),
and so is a "looks fine, press Yes" from before the flag. A card that is still too tall by finger on a short
window keeps the first sentence of each line of its how-to. By finger at 1536 by 740, with the longest flag
twice on each of the 62 pages that can hold the note, no card scrolls inside.

Decision 767 gave that last step to every Test page with an answer said on it (what the robot, a test or the
files say of the check), after a long verdict of the Termination check put one card 12 px past its place."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from slothtune import diagnose as D, monitor as M

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")
TIPS = (WEB / "tips.js").read_text(encoding="utf-8")
START, END = "  let raised = new Map(), raisedKey = null;", "  // One question at a time (decision 118"
BLOCK = JS[JS.index(START):JS.index(END)]

WHEEL = {"id": "wheel_backwards", "checks": [{"auto": {"lint": ["x"]}}, {}, {"auto": {"monitor": ["drive_backwards"]}}]}
BACK = {"rule": "drive_backwards", "module": "frontleft", "text": "Module frontleft: wheel is turning opposite to its command."}
BACK2 = dict(BACK, module="backright", text="Module backright: wheel is turning opposite to its command.")
HOT = {"rule": "hot", "module": "frontleft", "text": "Module frontleft: a motor is over 70 °C."}
ON = lambda *flags: {"connected": True, "flags": list(flags)}  # noqa: E731

PAGE = """
const steps = JSON.parse(process.argv[1]);
let current = null, stepNow = null, trShown = true, folds = 0;
const noteEl = { hidden: true }, saidEl = { textContent: "" };
let dom = true;
const root = {};
const $ = sel => !dom ? null : sel === "#ts-raised" ? noteEl : sel === "[data-raised-said]" ? saidEl : null;
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
const fold = () => { folds++; };
BLOCK
const out = [];
for (const x of steps) {
  if ("current" in x) current = x.current;
  if ("step" in x) stepNow = x.step;
  if ("shown" in x) trShown = x.shown;
  if ("dom" in x) dom = x.dom;
  if (x.paint) { noteEl.hidden = true; saidEl.textContent = ""; }     // a redraw: the note starts hidden
  if ("live" in x) sawFlags(x.live);
  out.push({ kept: [...raised.keys()], key: raisedKey, hidden: noteEl.hidden, said: saidEl.textContent, folds,
             html: x.html ? raisedHtml(...x.html) : undefined, brief: x.brief ? raisedBrief(x.brief) : undefined });
}
console.log(JSON.stringify(out));
""".replace("BLOCK", BLOCK)


def run(*steps):
    out = subprocess.run(["node", "-e", PAGE, json.dumps(steps)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-800:]
    return json.loads(out.stdout)


AT = {"current": WHEEL, "step": ["test", 2]}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ThePage(unittest.TestCase):
    def test_a_flag_the_check_reads_is_said_and_stays_after_it_clears(self):
        seen, after = run(dict(AT, live=ON(BACK)), {"live": ON()})
        self.assertEqual((seen["hidden"], seen["said"]), (False, "Module frontleft: wheel is turning opposite to its command."))
        self.assertEqual(seen["folds"], 1, "the page is fitted again, not redrawn")
        self.assertEqual((after["hidden"], after["said"], after["kept"]), (False, seen["said"], ["drive_backwards|frontleft"]))
        self.assertEqual(after["folds"], 1, "nothing new: nothing touched")

    def test_the_rest_are_counted(self):
        one, two, three = run(dict(AT, live=ON(BACK)), {"live": ON(BACK, BACK2)},
                              {"live": ON(dict(BACK, module="backleft", text="Module backleft: wheel is turning opposite to its command."))})
        self.assertEqual(two["said"], "Module frontleft: wheel is turning opposite to its command, and 1 more flag.")
        self.assertEqual(three["said"], "Module frontleft: wheel is turning opposite to its command, and 2 more flags.")
        self.assertEqual(three["folds"], 3)

    def test_a_flag_the_check_does_not_read_is_not_its_evidence(self):
        got, = run(dict(AT, live=ON(HOT)))
        self.assertEqual((got["hidden"], got["kept"]), (True, []))

    def test_nothing_from_a_robot_that_is_not_connected_or_no_reading(self):
        got = run(dict(AT, live={"connected": False, "flags": [BACK]}), {"live": None}, {"live": {"connected": True}})
        self.assertEqual([x["kept"] for x in got], [[], [], []])

    def test_it_belongs_to_the_page_it_was_raised_on(self):
        got = run(dict(AT, live=ON(BACK)),
                  {"step": ["fix", 2], "live": ON(BACK)},             # answered No: the Fix step
                  {"step": ["again", 2], "paint": True, "live": ON()},          # the fix done: tested again, a clean start
                  {"live": ON(BACK2)},                                # and flagged again
                  {"step": ["test", 1], "paint": True, "live": ON(BACK)},       # another check, which reads no flags
                  {"current": None, "step": None, "live": ON(BACK)})  # back at the list
        self.assertEqual([x["key"] for x in got], ["wheel_backwards:2:test", None, "wheel_backwards:2:again",
                                                   "wheel_backwards:2:again", None, None])
        self.assertEqual([x["kept"] for x in got], [["drive_backwards|frontleft"], [], [], ["drive_backwards|backright"], [], []])
        self.assertEqual([x["hidden"] for x in got], [False, False, True, False, True, True])

    def test_other_pages_of_the_walk_keep_nothing(self):
        got = run({"current": WHEEL, "step": ["gone", 2], "live": ON(BACK)}, {"step": ["end", -1], "live": ON(BACK)},
                  {"step": ["test", 0], "live": ON(BACK)}, {"step": None, "live": ON(BACK)})
        self.assertEqual([x["kept"] for x in got], [[]] * 4)

    def test_it_is_kept_while_another_tab_is_open(self):
        # The check's own button opens the Live view, and that is where the robot is watched while it is driven.
        away, back = run(dict(AT, shown=False, dom=False, live=ON(BACK)), {"shown": True, "dom": True, "paint": True, "html": [WHEEL, 2, "test"]})
        self.assertEqual((away["kept"], away["folds"]), (["drive_backwards|frontleft"], 0))
        self.assertIn('id="ts-raised" data-tip="trouble.raised" data-quiet><span><b>While this check was open, the robot flagged:</b> '
                      '<span data-raised-said>Module frontleft: wheel is turning opposite to its command.</span> '
                      'Press No if you agree, even if it is fine again now.</span></div>', back["html"])

    def test_the_note_is_on_the_page_hidden_until_there_is_something_to_say(self):
        got = run(dict(AT, html=[WHEEL, 2, "test"]), {"html": [WHEEL, 1, "test"]}, {"html": [WHEEL, 0, "test"]},
                  {"live": ON(BACK), "html": [WHEEL, 2, "again"]})
        self.assertEqual(got[0]["html"], '<div class="ts-note warn" id="ts-raised" data-tip="trouble.raised" data-quiet hidden><span>'
                         '<b>While this check was open, the robot flagged:</b> <span data-raised-said></span> '
                         'Press No if you agree, even if it is fine again now.</span></div>')
        self.assertEqual([got[1]["html"], got[2]["html"]], ["", ""], "a check that reads no flags has no note")
        self.assertIn(" hidden>", got[3]["html"], "flagged on the Test page: not the Test again page's")

    def test_the_words_are_the_flags_without_its_guess_at_the_cause(self):
        said = {"Module frontleft: every motor controller went off the CAN bus together: a cable to that module is cut, crushed or unplugged.":
                "Module frontleft: every motor controller went off the CAN bus together",
                "The robot: gyro is not connected, still calibrating, or faulted.": "The robot: gyro is not connected, still calibrating, or faulted",
                "frontleft motor is hot: the motor guard has stepped in.": "frontleft motor is hot",
                "frontleft is stopped, but not where it is told to go.": "frontleft is stopped, but not where it is told to go"}
        got = run(*[{"brief": t} for t in said])
        self.assertEqual([x["brief"] for x in got], list(said.values()))

    def test_every_flag_a_check_reads_makes_a_short_line(self):
        rules = sorted({r for s in D.SYMPTOMS for c in s["checks"] for r in (c.get("auto") or {}).get("monitor") or []})
        self.assertEqual(len(rules), 20)
        got = run(*[{"brief": M.sentence(r, None if r == "gyro_problem" else "backright")} for r in rules])
        for r, x in zip(rules, got):
            self.assertLessEqual(len(x["brief"]), 100, (r, x["brief"]))
            self.assertFalse(x["brief"].endswith("."), r)


FOLD = """
const [tall, room, shown, fix, had, found] = JSON.parse(process.argv[1]);
const cls = new Set(had);
const node = { classList: { add: c => cls.add(c), remove: (...c) => c.forEach(x => cls.delete(x)) } };
// A card of `tall` px in `room` px: closer rows give 10, the how-to's second sentences 44.
const body = { clientHeight: room, get scrollHeight() { return tall - (cls.has("ts-fold-1") ? 10 : 0) - (cls.has("ts-told-tight") ? 44 : 0); } };
const said = shown === null ? null : { hidden: !shown };
const root = {};
const ANSWER = '.ts-note.ok[data-tip="trouble.found"], .ts-note.warn[data-tip="trouble.found"]';
const $ = sel => sel === ".ts-node" ? node : sel === ".ts-node-body" ? body : sel === "#ts-raised" ? said : sel === ".ts-fixit" ? (fix ? {} : null)
  : sel === ANSWER ? (found === true ? {} : null) : sel === '.ts-note[data-tip$="-before"]' ? (found === "before" ? {} : null) : null;
FN
fold();
console.log(JSON.stringify([...cls].sort()));
""".replace("FN", JS[JS.index("  function fold() {"):JS.index('  window.addEventListener("resize", () => {')])


def folded(tall, room, shown, fix=False, had=(), found=False):
    out = subprocess.run(["node", "-e", FOLD, json.dumps([tall, room, shown, fix, list(had), found])], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-800:]
    return json.loads(out.stdout)


class TheRoom(unittest.TestCase):
    def test_while_the_note_shows_it_has_the_row_of_who_can_answer(self):
        self.assertIn('\n.ts-node:has(#ts-raised:not([hidden])) :is(.ts-from, .ts-note.ok) { display: none; }\n', CSS)
        # The hidden note takes nothing from the page.
        self.assertIn("\n[hidden] { display: none !important; }\n", CSS)

    def test_the_only_green_notes_of_a_check_page_are_the_ones_that_say_press_yes(self):
        green = re.findall(r'<div class="ts-note ok"[^>]*>.{0,400}', JS)
        self.assertEqual(len(green), 3)
        self.assertEqual(sum("Press Yes if you agree." in g for g in green), 2)
        self.assertEqual(sum("<b>What was wrong:</b>" in g for g in green), 1, "and the last page's, which holds no flag note")

    def test_the_how_to_keeps_its_first_sentences_on_a_card_still_too_tall(self):
        self.assertIn("\n.ts-node.ts-told-tight .ts-look-more { display: none; }\n", CSS)
        self.assertEqual(CSS.count("ts-told-tight"), 1)
        self.assertNotIn("ts-raised-tight", CSS + JS)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_only_while_the_note_shows_and_only_as_the_last_thing(self):
        self.assertEqual(folded(400, 400, True), [], "a card that fits is left as it was")
        self.assertEqual(folded(408, 400, True), ["ts-fold-1"], "closer rows were enough")
        self.assertEqual(folded(440, 400, True), ["ts-fold-1", "ts-fold-2", "ts-told-tight"])
        self.assertEqual(folded(440, 400, False), ["ts-fold-1", "ts-fold-2"], "the note is not showing: the how-to is whole")
        self.assertEqual(folded(440, 400, None), ["ts-fold-1", "ts-fold-2"], "a check that reads no flags")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_it_is_measured_afresh_each_time(self):
        # The flag's page was left for one that fits: the how-to is whole again. And it does not flip on a second pass.
        self.assertEqual(folded(400, 400, False, had=["ts-fold-1", "ts-told-tight"]), [])
        self.assertEqual(folded(440, 400, True, had=["ts-fold-1", "ts-fold-2", "ts-told-tight"]), ["ts-fold-1", "ts-fold-2", "ts-told-tight"])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_any_answer_said_on_a_test_page_gets_that_last_step(self):
        # Decision 767: what the robot, a test or the files say of the check, in the green or the orange box.
        self.assertEqual(folded(440, 400, None, found=True), ["ts-fold-1", "ts-fold-2", "ts-told-tight"])
        self.assertEqual(folded(440, 400, False, found=True), ["ts-fold-1", "ts-fold-2", "ts-told-tight"])
        # Decision 770: and a tool's result from before a fix, which names the fix and can be the longest of them.
        self.assertEqual(folded(440, 400, None, found="before"), ["ts-fold-1", "ts-fold-2", "ts-told-tight"])
        self.assertEqual(folded(408, 400, None, found=True), ["ts-fold-1"], "closer rows were enough")
        self.assertIn("""const told = (said && !said.hidden) || $('.ts-note.ok[data-tip="trouble.found"], .ts-note.warn[data-tip="trouble.found"]', body)
      || $('.ts-note[data-tip$="-before"]', body);""", JS)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_a_fix_page_keeps_its_own_levels(self):
        self.assertEqual(folded(470, 400, None, fix=True, found=True), ["ts-fold-1", "ts-fold-2", "ts-fold-3", "ts-fold-4"])
        self.assertIn('if (told && !$(".ts-fixit", body) && body.scrollHeight > body.clientHeight) node.classList.add("ts-told-tight");', JS)


class Wiring(unittest.TestCase):
    def test_thirty_three_checks_can_get_the_note(self):
        n = sum(1 for s in D.SYMPTOMS for c in s["checks"] if (c.get("auto") or {}).get("monitor"))
        self.assertEqual(n, 33)

    def test_every_reading_of_the_robot_is_looked_at_whichever_tab_is_open(self):
        on = JS[JS.index('  App.on("live", L => {'):]
        on = on[:on.index("\n  });\n")]
        self.assertTrue(on.startswith('  App.on("live", L => {\n    sawFlags(L);\n'), "before anything that depends on the tab")

    def test_only_the_test_and_test_again_pages_hold_it(self):
        self.assertEqual(JS.count("raisedHtml("), 2, "its definition and one use")
        self.assertIn('${fixing && !told ? "" : evidenceHtml(k, i)}${fixing ? "" : raisedHtml(c, i, retest ? "again" : "test")}', JS)

    def test_the_page_is_not_redrawn(self):
        self.assertNotIn("paint(", BLOCK, "a redraw would take a note being typed")
        self.assertIn("if (trShown) fold();", BLOCK)

    def test_it_has_its_tip(self):
        self.assertIn('"trouble.raised": ["The robot\'s own checks raised a flag this check reads, while the check was open."', TIPS)


if __name__ == "__main__":
    unittest.main()
