"""Decision 713: a problem being opened says so at once, and problems open one at a time.

A problem takes a third of a second to open, longer on a busy laptop: its checks are read against the
robot's files and logs first. Until then the list looked as if the press had missed. A second press was a
second open at the same moment: the page could end on one problem with the other's case the open one, and
the next answer went into the wrong record. Shown by holding the first answer back: the page showed the
motor problem while the record took an answer about the lights."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
JS = (WEB / "trouble.js").read_text(encoding="utf-8").replace("\r\n", "\n")
CSS = (WEB / "style.css").read_text(encoding="utf-8").replace("\r\n", "\n")


def node(src, *args):
    out = subprocess.run(["node", "-e", src, *args], capture_output=True, text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


# The list around open(): three cards and a link to the second problem. Opening a problem ends when the
# test says. The list is drawn again between steps, as showing the tab does. Timers are kept, not run.
PAGE = ("const did = [], how = process.argv[1], timers = [], ends = [];\n"
        "const mk = (k, v) => ({ dataset: { [k]: v }, busy: false, setAttribute(a, b) { if (a === 'aria-busy' && b === 'true') this.busy = true; } });\n"
        "const draw = () => [mk('id', 'a'), mk('id', 'b'), mk('id', 'c'), mk('open', 'b')];\n"
        "let list = draw(), opening = false;\n"
        "const root = { classList: { on: false,\n"
        "  add(c) { if (c === 'ts-opening' && !this.on) { this.on = true; did.push('tab waits'); } },\n"
        "  remove(c) { if (c === 'ts-opening' && this.on) { this.on = false; did.push('tab live'); } } } };\n"
        "const $$ = () => list;\n"
        "const setTimeout = (f, ms) => { timers.push({ f, ms, live: true }); return timers.length; };\n"
        "const clearTimeout = n => { if (n) timers[n - 1].live = false; };\n"
        "const openNow = (id, log) => new Promise((res, rej) => { did.push('asks for ' + id + (log ? ' from the logs' : ''));\n"
        "  ends.push(() => { did.push(id + ' answered'); how === 'fails' && id === 'a' ? rej(new Error('no')) : res(); }); });\n"
        "const marked = () => list.filter(b => b.busy).map(b => b.dataset.id || 'link ' + b.dataset.open).join(',') || 'none';\n"
        "const tick = () => new Promise(r => setImmediate(r));\n"
        "const again = () => { list = draw(); markOpening(); return marked(); };\n"
        + JS[JS.index("  let openLine = Promise.resolve(), openGuard = 0;"):JS.index("  async function openNow(id, log) {")]
        + "(async () => {\n"
          "  const a = open('a'), b = open('b', { check: 1 });\n"
          "  did.push('marked: ' + marked(), 'opening: ' + opening);\n"
          "  await tick();\n"
          "  did.push('asked: ' + ends.length, 'drawn again: ' + again());\n"
          "  if (how === 'never') { timers.filter(t => t.live).forEach(t => t.f()); did.push('opening: ' + opening);\n"
          "    console.log(JSON.stringify({ did, timers: timers.map(t => [t.ms, t.live]) })); return; }\n"
          "  ends[0](); await a.catch(() => did.push('a failed')); await tick();\n"
          "  did.push('asked: ' + ends.length, 'drawn again: ' + again(), 'opening: ' + opening);\n"
          "  ends[1](); await b;\n"
          "  did.push('drawn again: ' + again(), 'opening: ' + opening);\n"
          "  console.log(JSON.stringify({ did, timers: timers.map(t => [t.ms, t.live]) }));\n"
          "})();")

START = ["tab waits", "marked: a,b,link b", "opening: true", "asks for a", "asked: 1", "drawn again: a,b,link b"]


@unittest.skipIf(shutil.which("node") is None, "Node isn't installed")
class Opening(unittest.TestCase):
    def test_the_press_shows_before_anything_is_asked(self):
        did = node(PAGE, "two")["did"]
        self.assertEqual(did[:3], START[:3], "the tab waits and the cards pressed are marked in the press itself")
        self.assertLess(did.index("marked: a,b,link b"), did.index("asks for a"))

    def test_problems_open_one_at_a_time_in_the_order_pressed(self):
        did = node(PAGE, "two")["did"]
        self.assertEqual(did[:6], START, "the second is not asked for while the first is on its way")
        self.assertEqual(did[6:11], ["a answered", "asks for b from the logs", "asked: 2", "drawn again: b,link b", "opening: true"])

    def test_the_tab_is_live_again_only_when_the_last_one_is_open(self):
        r = node(PAGE, "two")
        self.assertEqual(r["did"][11:], ["b answered", "tab live", "drawn again: none", "opening: false"])
        self.assertEqual(r["did"].count("tab live"), 1)
        self.assertEqual(r["timers"], [[8000, False], [8000, False]], "no timer is left to fire later")

    def test_the_mark_is_put_back_when_the_list_is_drawn_again(self):
        # Showing the tab draws the list again, and that wiped the mark the moment it was made.
        lst = JS[JS.index("  function paintList() {"):JS.index("  function open(id, log) {")]
        wired = lst.index('$$(".symptom, [data-open]", root).forEach(b => b.onclick = () => open(b.dataset.id || b.dataset.open));')
        self.assertEqual(lst[wired:].split("\n")[1].strip(), "markOpening();")

    def test_one_that_fails_holds_up_none_behind_it(self):
        did = node(PAGE, "fails")["did"]
        self.assertEqual(did[6:9], ["a answered", "asks for b from the logs", "a failed"])
        self.assertEqual(did[-4:], ["b answered", "tab live", "drawn again: none", "opening: false"])

    def test_a_server_that_never_answers_locks_nobody_out(self):
        r = node(PAGE, "never")
        self.assertEqual(r["did"], START + ["tab live", "opening: true"])
        self.assertEqual(r["timers"], [[8000, False], [8000, True]], "one timer, started again by the last press")


class Look(unittest.TestCase):
    def test_the_tab_waits_and_the_one_pressed_is_marked(self):
        self.assertIn("#tab-trouble.ts-opening { pointer-events: none; }", CSS)
        self.assertIn('#tab-trouble.ts-opening :is(.symptom, .ts-pick-card)[aria-busy="true"] '
                      "{ border-color: var(--accent); box-shadow: inset var(--mark-w) 0 0 var(--accent); }", CSS)
        self.assertIn('#tab-trouble.ts-opening .linkbtn[aria-busy="true"]', CSS)

    def test_the_others_dim_only_when_it_takes_long_enough_to_notice(self):
        rule = next(x for x in CSS.split("\n") if x.startswith("#tab-trouble.ts-opening :is(.symptom, .ts-pick-card):not([aria-busy])"))
        self.assertIn("opacity: .55", rule)
        self.assertIn("transition: opacity .12s linear .2s", rule, "a fifth of a second passes first: a quick open never flickers")

    def test_every_way_into_a_problem_goes_through_the_line(self):
        # openNow is called from open() alone: nothing opens a problem beside the line.
        self.assertEqual(JS.count("openNow("), 2, "its definition, and the one call inside open()")
        self.assertIn("return (openLine = openLine.then(run, run));", JS)


if __name__ == "__main__":
    unittest.main()
