"""Decision 154, the 11-26 critique's map findings: ONE progress map (the Guide is a view of Day's list,
numbered as Day numbers it, with one place of its own on the bar), a stage bar whose buttons never
move, the stage and the header's button no longer both called Connect, a one-row header, a Day page
with one primary action, and the Guide's robot actions off while nothing is connected."""

import os
import re
import unittest

from slothtune import session, stages

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as fh:
        return fh.read()


class Rec:
    def __init__(self, states):
        self.states, self.path, self.data = states, "x.json", {"project": "Black team", "started": 0}

    def state(self, sid):
        return self.states.get(sid)


class TheGuideIsAViewOfDay(unittest.TestCase):
    def test_each_guide_step_carries_days_place(self):
        g = stages.guide_steps()
        self.assertEqual((g["health"]["short"], g["health"]["of"], [c["n"] for c in g["health"]["covers"]]),
                         ("Bring-up", 9, [3]))
        self.assertEqual([c["n"] for c in g["hand"]["covers"]], [4, 5, 6])
        self.assertEqual((g["sticks"]["short"], [c["n"] for c in g["sticks"]["covers"]]), ("Testing", [4]))
        # The numbers are Day's: a covered step's n is its place in Day's list for that stage.
        day = {s["id"]: s for st in stages.day(None)["stages"] for s in st["steps"]}
        for info in g.values():
            for c in info["covers"]:
                self.assertEqual(c["n"], day[c["id"]]["n"], c["id"])

    def test_days_next_says_its_place_in_days_words(self):
        n = stages.day(Rec({s.id: "pass" for s in session.STEPS[:6]}))["next"]
        self.assertEqual((n["stage_short"], n["n"], n["of"]), ("Bring-up", 1, 9))

    def test_the_guide_has_no_numbering_of_its_own(self):
        g = read("guide.js")
        self.assertNotIn("${i + 1}", g)
        self.assertNotIn("${idx + 1}. ", g)
        self.assertNotIn("Next: ${idx + 2}.", g)
        # Decision 161: the one ID, served (g.num), "Step 2.3 of Bring-up" (test_ux161_ids).
        self.assertIn('`${g.num.includes("–") ? "Steps" : "Step"} ${g.num} of ${g.short}`', g)
        # Its groups are Day's stages with Day's count.
        self.assertIn("· ${st.done} of ${st.of} done", g)
        self.assertNotIn("Step 14", read("tips.js"))

    def test_a_tools_step_is_numbered_as_the_pages_are(self):
        g = read("guide.js")
        # Decision 161: by the one ID, "2.1", not its place in its stage (decision 293: one page).
        self.assertIn("text: `Step ${s.day.num} of ${s.day.stage_short}`", g)
        self.assertIn('<span class="sid">${esc(d.num)}</span> ', g)


class TheBarNeverMoves(unittest.TestCase):
    def test_every_stage_button_comes_before_any_tools(self):
        nav = stages.nav_html()
        last_stage = max(m.start() for m in re.finditer(r'class="stage-b"', nav))
        first_tools = nav.index('class="stage-tools"')
        self.assertLess(last_stage, first_tools, "tools inserted among the stages push the later stages along")
        for div in re.findall(r'<div class="stage[^"]*"[^>]*>.*?</div>', nav):
            self.assertNotIn("stage-tools", div, "a stage's tools live after every stage, not inside it")
        self.assertGreater(nav.index('class="nav-util"'), nav.rindex('class="stage-tools"'))
        css = read("style.css")
        self.assertIn(".tabs .stage-tools:not(.open) { display: none; }", css)
        self.assertIn(".tabs .nav-util { margin-left: auto; }", css)

    def test_the_guide_has_one_home(self):
        nav = stages.nav_html()
        # Decision 438: the Guide's home is each stage's "Guide steps"; the bar's own first button is the
        # Checklist (the Pre-flight and Post-flight forms).
        self.assertEqual(nav.count('data-tab="guide"'), 0)
        self.assertEqual(nav.count('data-tab="match"'), 1)
        self.assertLess(nav.index('class="guide-b"'), nav.index('class="stage"'))
        # Decision 206: a stage the Guide walks lists it as "Guide steps" (282), opening it on that stage.
        for k in ("bringup", "tuning", "testing"):
            self.assertIn(("Guide steps", next(go for _, go, _ in stages.TOOLS[k] if "guide" in go), "stage.steps"), stages.bar_tools(k))
        self.assertEqual(nav.count("&quot;guide&quot;"), 3, "one Steps tool for each stage the Guide walks")
        self.assertNotIn(">Guide</button></span>", nav)
        # The order between tools still runs through it.
        self.assertEqual(stages.after("calibrate")["go"], {"guide": "steer-blocks"})

    def test_the_open_stage_and_tool_are_announced_and_scrolled_into_view(self):
        app = read("app.js")
        self.assertIn('const cur = b === own ? "page" : open && b === $(".stage-b", open)', app)
        self.assertIn('? "step" : null;', app)
        self.assertIn("bar.scrollLeft", app)
        self.assertIn('typeof Guide !== "undefined"', app)
        self.assertNotIn("window.Guide", app + read("guide.js"))


class ConnectIsTheButton(unittest.TestCase):
    def test_one_word_one_thing(self):
        self.assertEqual(stages.SHORT["connect"], "Get connected")
        self.assertTrue(session.PHASES[0][1].startswith("1. Get connected:"))
        self.assertIn('id="connect" class="btn primary" data-tip="header.connect">Connect<', read("index.html"))
        self.assertNotIn("1 Connect", read("guide.js"))


class TheHeaderIsOneRow(unittest.TestCase):
    def test_connected_the_choice_gives_its_room_back(self):
        app = read("app.js")
        self.assertIn('setHidden($("#target"), on);', app)
        self.assertIn('<option value="robot">Robot</option>', read("index.html"))

    def test_only_calm_chips_tuck_away(self):
        app = read("app.js")
        tuck = re.search(r"const TUCK = \[(.*?)\]\];", app, re.S).group(1)
        self.assertEqual(re.findall(r'"([\w-]+-chip)"', tuck), ["tags-chip", "motors-chip", "battery-chip"])
        for safety in ("mode-chip", "env-chip", "bus-chip", "deadman-chip"):
            self.assertNotIn(safety, tuck)
        self.assertIn('id="more-chip"', read("index.html"))
        self.assertIn('"header.more"', read("tips.js"))
        self.assertIn(".chips > [data-tucked] { display: none; }", read("style.css"))

    def test_the_phone_header_is_two_rows(self):
        css = read("style.css")
        # Decision 160: 3 px gaps, so two 44 px rows (the chips are 44 px on a touch screen) stay 100 px.
        self.assertIn("grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto auto; gap: 4px 6px; padding: 3px 12px;", css)


class TodayHasOnePrimary(unittest.TestCase):
    def test_one_terminal_and_the_steps_tool_is_the_primary(self):
        g = read("guide.js")
        # Decision 293: Today (the session, Next, the terminal) over the step on screen. Next is quiet:
        # the step's own action (its tool, its run) is the one primary.
        today = g[g.index("  function today() {"):g.index("  // A person's mark is their own word")]
        self.assertEqual(today.count("terminal("), 1, "one From a terminal in Today")
        self.assertNotIn("btn primary", today)
        self.assertIn('<button class="btn" id="cl-next" data-tip="day.next">Next: ', today)
        # Decision 161: Mark done is quiet, under the pass condition, beside the tool's button.
        body = g[g.index("  function dayBody(d) {"):g.index("  function dayMount(box, d) {")]
        self.assertIn('<button class="btn small" data-cl-mark="pass"', body)
        self.assertIn('<button class="btn primary" data-cl-open', body)
        self.assertLess(body.index("<b>It passes when:</b>"), body.index("data-cl-open"))


class TheGuidesRobotActionsNeedARobot(unittest.TestCase):
    def test_off_with_the_reason_while_nothing_is_connected(self):
        g = read("guide.js")
        self.assertIn('id="g-run" data-needs-library data-robot', g)
        for b in ("g-hw", "g-hs", "g-hg", "g-off"):
            self.assertRegex(g, rf'id="{b}" data-needs-library data-robot')
        self.assertIn("Connect first (Connect, at the top of the page).", g)
        self.assertIn('$$("[data-robot]", root).forEach(b => {', g)
        self.assertIn("if (b.disabled !== off) b.disabled = off;", g)


if __name__ == "__main__":
    unittest.main()
