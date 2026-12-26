"""Decision 465: beside a problem's question, what the robot is doing: the last minute of its numbers,
its messages, and the newest match log's timeline."""
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"


class Panes(unittest.TestCase):
    def setUp(self):
        self.js = (WEB / "trouble.js").read_text(encoding="utf-8")
        self.css = (WEB / "style.css").read_text(encoding="utf-8")

    def part(self, a, b):
        return self.js[self.js.index(a):self.js.index(b)]

    def test_three_more_panes_share_the_place_beside_the_question(self):
        side = self.part('<section class="panel ts-side"', 'root.innerHTML = `<div class="ts-wrap">')
        for pane in ("live", "msgs", "match"):
            self.assertIn(f'sideOn("{pane}")}} data-tip="trouble.side-{pane}"', side)
            self.assertIn(f'data-ts-pane="{pane}" id="ts-{pane}"${{sideTab === "{pane}" ? "" : " hidden"}}', side)
        self.assertIn('if (k === "case") logEnd(); else sidePaint();', self.js)
        self.assertIn("paintCase(true);\n    sidePaint();", self.js.replace("\r\n", "\n"), "an answer repaints the page: the pane open is drawn again")

    def test_the_page_keeps_the_last_minute_and_keeps_it_when_the_robot_drops(self):
        self.assertIn("const TRAIL_S = 60;", self.js)
        keep = self.part("function keepLive(L)", "const SPARKS = [")
        self.assertIn("if (!liveNow) return;", keep, "nothing is thrown away when the robot goes: the minute before is what to read")
        self.assertIn("now - trail[0].t > TRAIL_S", keep)
        self.assertIn("Math.abs(wrap180(", keep, "a steering error across 180 is small, not 359")
        shown = self.part("function paintLivePane(force)", "async function loadSideMsgs()")
        self.assertIn("Not connected. These are the last numbers received, ${ago(now - end)}.", shown)
        self.assertIn("Connect to the robot: the last minute of its numbers draws here.", shown)

    def test_four_numbers_in_the_units_people_say(self):
        sparks = self.part("const SPARKS = [", "function sparkHtml(s, end)")
        for key in ('key: "bus"', 'key: "steer"', 'key: "drive"', 'key: "temp"'):
            self.assertIn(key, sparks)
        self.assertIn("U.speed(v, 1, true)", sparks, "speed is said in ft/s")
        self.assertEqual(sparks.count("sp: true"), 2, "the two errors need something the module was told")

    def test_a_disabled_robot_is_told_nothing_and_the_graph_says_so(self):
        spark = self.part("function sparkHtml(s, end)", "function paintLivePane(force)")
        self.assertIn('.mode === "DISABLED" ? " (disabled)" : ""', spark)
        self.assertIn("s.sp ? `told nothing ${when}${off}` : `no number ${when}`", spark)
        self.assertIn("Enable the robot or run the check's test", spark)

    def test_the_worst_line_is_inked_and_named_in_words(self):
        spark = self.part("function sparkHtml(s, end)", "function paintLivePane(force)")
        for part in ('class="w"', 'class="q"', "worst ${when}: ${nm(nowI)}", 'liveNow ? "now" : "at the last reading"', "in the last minute: ${s.word(far[w])}", 'role="img" aria-label="'):
            self.assertIn(part, spark)
        self.assertIn(".ts-spark path.q { stroke: var(--edge); stroke-width: 1; }", self.css)
        self.assertIn(".ts-spark path.w { stroke: var(--ink); stroke-width: 2; }", self.css)

    def test_a_flag_one_of_the_problems_checks_reads_is_marked(self):
        shown = self.part("function paintLivePane(force)", "async function loadSideMsgs()")
        self.assertIn("(k.auto || {}).monitor || []", shown)
        self.assertIn("a check here reads this", shown)
        self.assertIn("The live watch flags nothing now.", shown)

    def test_the_messages_are_the_first_pages_list(self):
        self.assertEqual((self.js.count("messagesHtml(r)"), self.js.count("messagesSrc(r)")), (3, 3), "one definition, two uses each")
        msgs = self.part("async function loadSideMsgs()", "async function loadSideMatch(again)")
        self.assertIn('App.api("/api/robotlog")', msgs)
        self.assertIn('m.ongoing && m.level === "error") ? " bad"', msgs, "the count on the button is marked while an error is still happening")

    def test_the_match_log_is_the_newest_logs_timeline(self):
        match = self.part("async function loadSideMatch(again)", "function sidePaint()")
        self.assertIn('App.api("/api/postmatch/activity?source=robot")', match)
        self.assertIn('Timeline.mount($(".tl-host", box), act, { key: "ts-tl" });', match)
        self.assertIn('data-match-again data-tip="trouble.match-again"', match)
        on_tab = self.part('App.on("tab"', 'App.on("saved"')
        self.assertIn("if (trShown) sideAct = null;", on_tab, "logs copied since the tab was left are read")


if __name__ == "__main__":
    unittest.main()
